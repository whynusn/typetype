"""OTT Repo 联邦目录适配层（OTT Repo 控制面）。

职责：
- 封装联邦聚合端口（RegistryFederationProvider，ADR-487）+
  manifest 缓存端口（RepoManifestCache，ADR-488）+
  注册表抓取端口（RegistryFetcher，ADR-488），提供订阅管理接口
- 暴露订阅列表（含 manifest 摘要）供 UI 展示
- 管理订阅的增删改、启用/禁用、手动刷新
- 加载联邦聚合的全部条目（ OttTextProvider 的入口点）
- 拉取联邦注册表索引供发现页只读展示（D1-part2：只列出、不订阅）

所有耗时操作（manifest 拉取、订阅列表含加载态）均走后台 Worker。
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, Any

from PySide6.QtCore import QObject, QThreadPool, QTimer, Signal, Slot

from ...application.exception_handler import GlobalExceptionHandler
from ...ott_sdk.normalize import (
    is_valid_ipfs_cid,
    normalize_repo_subscription_url,
)
from ...ott_sdk.registry import (
    DEFAULT_REGISTRY_URL,
    MAX_REGISTRY_BYTES,
    fetch_registry_index,
    registry_index_to_dict,
)
from ...utils.logger import log_info, log_warning
from ...utils.safe_numbers import clean_bounded_text, clean_identity_text
from ...workers.base_worker import WorkerReleaseProxy, retain_worker

if TYPE_CHECKING:
    from ...config.runtime_config import RuntimeConfig
    from ...ports.registry_federation_provider import RegistryFederationProvider
    from ...ports.registry_fetcher import RegistryFetcher
    from ...ports.repo_manifest_cache import RepoManifestCache
    from ...application.services.snapshot_catalog_service import SnapshotCatalogService
    from ...workers.base_worker import BaseWorker

# 条目物化/刷新硬超时（秒）：旧实现曾用 15s QTimer 兜底，重构时丢失——
# 网络请求虽然各有 timeout，但一个 worker 任务串行多请求/多页/脚本+条目
# 总时长可能很长，且某环节 hang（DNS 挂起等）时无兜底会导致 worker 永不
# 完成、loading/动画永转。超时只清理状态并提示，不等待 worker 线程。
_ENTRIES_REFRESH_TIMEOUT_S = 45

# ADR-716：直达面有界口径。URL/authority/repo_id 身份 ≤4096
# （与 config _MAX_URL_CHARS / view-state 键长一致）整串拒绝不
# 截断；ref ≤128（pinning 口径）；失败消息展示截断 512；
# 回包集合封顶（repos/ok/failed 500、entries 与模型同量级）。
_MAX_IDENTITY_CHARS = 4096
_MAX_REF_CHARS = 128
_MAX_MESSAGE_CHARS = 512
_MAX_REPOS = 500
_MAX_ENTRIES = 20_000


def _deep_copy(value: Any) -> Any:
    """plain 容器深拷贝（ADR-722）：断 getter/缓存/emit 嵌套别名。

    dict/list/set 迭代复制（毒化深嵌套不递归爆栈、循环引用经
    memo 保持拓扑）；tuple/frozenset 逐元素复制；bytearray 复制；
    其余对象原样返回。合法 JSON 形数据逐字不变。
    """
    if isinstance(value, bytearray):
        return bytearray(value)
    if isinstance(value, tuple):
        return tuple(_deep_copy(item) for item in value)
    if isinstance(value, frozenset):
        return frozenset(_deep_copy(item) for item in value)
    if not isinstance(value, (dict, list, set)):
        return value
    memo: dict[int, tuple[Any, Any]] = {}
    stack: list[Any] = [value]
    while stack:
        current = stack.pop()
        if id(current) in memo:
            continue
        copied: Any = (
            {}
            if isinstance(current, dict)
            else []
            if isinstance(current, list)
            else set()
        )
        memo[id(current)] = (current, copied)
        children = (
            list(current.keys()) + list(current.values())
            if isinstance(current, dict)
            else list(current)
        )
        stack.extend(
            child for child in children if isinstance(child, (dict, list, set))
        )

    def _resolve(child: Any) -> Any:
        if isinstance(child, (dict, list, set)):
            return memo[id(child)][1]
        return _deep_copy(child)

    for source, copied in memo.values():
        if isinstance(source, dict):
            for key, item in source.items():
                copied[_resolve(key)] = _resolve(item)
        elif isinstance(source, list):
            copied.extend(_resolve(item) for item in source)
        else:
            copied.update(_resolve(item) for item in source)
    return memo[id(value)][1]


def _clean_url(value: object) -> str:
    """订阅 URL 规整+清洗：非 str/空/超长回空串（无身份）。"""
    if not isinstance(value, str):
        return ""
    return clean_identity_text(value.strip().rstrip("/"), _MAX_IDENTITY_CHARS)


def _is_http_url(url: str) -> bool:
    """add/preview 语义校验（ADR-716）：QML 容器经 Qt 转成
    "[object Object]"/"x,y" 等合法 str，类型检查挡不住——
    只认 http(s)://host 形态，非法不起 worker、不写配置。"""
    for scheme in ("https://", "http://"):
        if url.startswith(scheme):
            host = url[len(scheme) :].split("/", 1)[0]
            return bool(host) and not any(c.isspace() for c in url)
    return False


def _clean_message(value: object, fallback: str) -> str:
    return clean_bounded_text(value, _MAX_MESSAGE_CHARS) or fallback


def _clean_dict_list(value: object, cap: int) -> list[dict]:
    # ADR-722：条目深拷贝，worker/catalog 嵌套别名不进缓存与 emit。
    if not isinstance(value, list):
        return []
    return [_deep_copy(item) for item in value[:cap] if isinstance(item, dict)]


def _clean_name_list(value: object) -> list[str]:
    if not isinstance(value, list):
        return []
    return [
        name
        for name in value[:_MAX_REPOS]
        if clean_identity_text(name, _MAX_IDENTITY_CHARS)
    ]


class RegistryAdapter(QObject):
    """OTT Repo 联邦目录适配层。"""

    # 信号
    reposChanged = Signal(list)  # list of repo summary dicts
    reposLoadFailed = Signal(str)
    # 预览 manifest 的返回摘要 dict（见 preview_manifest_summary）。
    # 必须是 Signal(dict)：Signal(object) 发出的 dict 在 QML 侧读不到
    # 任何键（_preview.type / .repositories 均为 undefined，
    # Object.keys 为空，目录行永不渲染；ADR-436）。QVariantMap 到 QML
    # 是原生 JS 对象，与 reposChanged = Signal(list) 的口径一致。
    repoManifestPreviewed = Signal(dict)
    # 订阅物化失败（HCI H1，ADR-425）：_materialize_repo_async 的失败
    # 分支除记日志外另发此信号，带订阅 URL 供发现页/目录直加行内展示
    # “订阅失败 + 重试”；成功不另发信号（reposChanged / entriesLoaded
    # 已覆盖），口径不改。
    repoMaterializeFailed = Signal(str, str)  # (url, message)

    entriesLoaded = Signal(list)  # list of entry dicts
    entriesLoadFailed = Signal(str)
    entriesLoadingChanged = Signal()
    # 联邦注册表索引（发现页只读展示，D1-part2）：payload 为
    # ott_sdk.registry.registry_index_to_dict() 的 plain dict。
    # 必须是 Signal(dict)：Signal(object) 的 dict 在 QML 侧不可读
    # （payload.name / .hubs 均为 undefined，发现页空列表；ADR-436）。
    registryIndexLoaded = Signal(dict)
    registryIndexFailed = Signal(str)
    refreshingAuthorityChanged = Signal()  # 源（authority）级刷新进行中（组头动画）
    refreshingAuthoritiesChanged = Signal()  # 并发源级刷新集合变化
    # (authority, status dict)：必须是 Signal(str, dict)——object 参数
    # 的 dict 在 QML 侧不可读，源详情的 _status.state / .last_error 与
    # 载文页的 status.state === "failed" 判定会恒为 undefined（ADR-436）。
    sourceStatusChanged = Signal(str, dict)  # (authority, status dict)

    def __init__(
        self,
        federation: "RegistryFederationProvider",
        manifest_cache: "RepoManifestCache",
        runtime_config: "RuntimeConfig | None" = None,
        catalog: "SnapshotCatalogService | None" = None,
        registry_url: str | None = None,
        registry_fetcher: "RegistryFetcher | None" = None,
    ) -> None:
        super().__init__()
        self._federation = federation
        self._manifest_cache = manifest_cache
        # 订阅配置由 container.py 直接注入本适配器持有，
        # 不穿透 federation 的私有字段（ott_federation_provider 禁改）。
        self._runtime_config = runtime_config
        # 联邦注册表索引（发现页只读展示，D1-part2）：URL 固定为官方注册表，
        # 抓取默认走注入的 RegistryFetcher（缓存层，不直打网络）；未注入时
        # 回退 ott_sdk.registry 的标准库抓取（测试/CLI 环境）。
        cleaned_registry_url = _clean_url(registry_url)
        self._registry_url = (
            cleaned_registry_url
            if _is_http_url(cleaned_registry_url)
            else DEFAULT_REGISTRY_URL
        )
        self._registry_fetcher = registry_fetcher
        self._registry_loading = False
        self._registry_cache: dict | None = None
        # 动态源快照目录（SnapshotCatalogService）：快照优先载入 + 单源刷新
        self._catalog = catalog
        self._thread_pool = QThreadPool.globalInstance()
        self._repos_loading = False
        # ADR-1129：加载中到达的刷新请求不吞——记 pending，
        # 本轮回包后补刷一次，变更（钉扎/启停/信任）不丢摘要。
        self._repos_refresh_pending = False
        self._repos_cache: list[dict] = []
        self._entries_loading = False
        self._entries_revalidating = False
        self._refreshing_repo = ""
        self._refreshing_authority = ""
        # 并发源级刷新集合：每个 authority 一份动画，不再被后点者覆盖。
        # 插入顺序即用户点击顺序；singular 属性保留最后者（兼容旧 QML）。
        self._refreshing_authorities: list[str] = []
        self._refreshing_authority_seqs: dict[str, int] = {}
        # 并发刷新序号：成功/失败回调用序号守卫，旧 worker 晚完成时不会
        # 清除新一次刷新的组头动画标记（单值标记，后者覆盖前者）。
        self._refresh_seq = 0
        self._refreshing_repo_seq = 0
        # 进行中的 worker 必须持有引用：QRunnable 交给 QThreadPool 后
        # Python wrapper（及其 WorkerSignals QObject）若被 GC，跨线程排队
        # 信号可能丢失（成功清标记的 lambda 不再执行 → 动画永转，实测）。
        self._active_workers: set["BaseWorker"] = set()
        self._release_proxies: dict[int, WorkerReleaseProxy] = {}
        # 手动刷新与后台 revalidate 各自独立硬超时：单发 QTimer 互不干扰，
        # 避免「源级刷新成功后，残留的 revalidate 定时器到点误报超时」。
        self._refresh_timer = QTimer(self)
        self._refresh_timer.setSingleShot(True)
        self._refresh_timer.timeout.connect(self._on_refresh_timeout)
        self._revalidate_timer = QTimer(self)
        self._revalidate_timer.setSingleShot(True)
        self._revalidate_timer.timeout.connect(self._on_revalidate_timeout)

    # ------------------------------------------------------------------
    # 订阅管理
    # ------------------------------------------------------------------

    @Slot(result=list)
    def getRepos(self) -> list[dict]:
        """返回最近一次后台加载的订阅摘要，不在 UI 调用栈执行网络。

        ADR-722：深拷贝，条目嵌套 mutate 不污染缓存。
        """
        return _clean_dict_list(self._repos_cache, _MAX_REPOS)

    @Slot(str, result="QVariantMap")
    def previewRepoManifest(self, url: str) -> dict:
        """预览 manifest（不订阅），结果通过 repoManifestPreviewed 异步返回。

        ADR-850：GitHub 仓库主页/clone/blob 地址先转 raw
        manifest 地址再预览，与 addRepo 同口径——预览看到的
        就是将要订阅的地址。
        """
        url = normalize_repo_subscription_url(_clean_url(url))
        if not _is_http_url(url):
            error = "订阅地址不能为空" if not url else "订阅地址不合法"
            self.repoManifestPreviewed.emit({"url": url, "error": error})
            return {"url": url, "pending": False, "error": error}

        from ...workers.base_worker import BaseWorker

        worker = BaseWorker(
            task=lambda: self._federation.preview_manifest(url),
            error_prefix="预览失败",
        )
        worker.signals.succeeded.connect(
            lambda result: self.repoManifestPreviewed.emit(
                self._clean_preview_result(result, url)
            )
        )
        worker.signals.failed.connect(
            lambda message: self.repoManifestPreviewed.emit(
                {"url": url, "error": _clean_message(message, "预览失败")}
            )
        )
        self._start_worker(worker)
        return {"url": url, "pending": True}

    @Slot(str)
    def addRepo(self, url: str) -> None:
        """添加一条订阅并刷新列表。

        ADR-464：订阅时把注册表 hub 的 ``ipfs_cid`` 随订阅带进客户端——
        从最近一次加载的注册表索引缓存中按 manifest_url 查该 hub 声明的
        CID（未加载过索引 / 该 hub 未声明 / 手动输入地址时为空串，首次
        manifest 拉取即无 IPFS 候选，与 ADR-463 之前一致）。
        """
        # ADR-850：GitHub 仓库主页/clone/blob 地址转 raw
        # manifest 地址后入库，订阅身份即规范形（去重/钉扎/
        # jsDelivr 降级都按规范形走）。
        url = normalize_repo_subscription_url(_clean_url(url))
        if not _is_http_url(url):
            self.reposLoadFailed.emit(
                "订阅地址不能为空" if not url else "订阅地址不合法"
            )
            return
        if self._runtime_config is None:
            # 未注入 runtime_config：无法持久化，必须显式失败而不是静默 no-op
            self.reposLoadFailed.emit("配置系统未就绪，无法添加订阅")
            log_warning("[RegistryAdapter] addRepo 失败：runtime_config 未注入")
            return
        try:
            self._runtime_config.add_source_repo(
                url, ipfs_cid=self._registry_hub_ipfs_cid(url)
            )
            log_info(f"[RegistryAdapter] 添加订阅: {url}")
            self.refreshRepos()
            # 添加即物化：不让用户看到「添加成功」却找不到新源
            self._materialize_repo_async(url)
        except Exception as e:
            self.reposLoadFailed.emit(
                f"添加订阅失败：{GlobalExceptionHandler.handle(e)}"
            )

    @staticmethod
    def _clean_preview_result(result: object, url: str) -> dict:
        """预览回包清洗（ADR-716）：非 dict 回 error dict；
        url/error 展示字段有界，不把十万字整串发 QML。"""
        if not isinstance(result, dict):
            return {"url": url, "error": "预览失败"}
        cleaned = _deep_copy(result)
        cleaned["url"] = _clean_url(cleaned.get("url")) or url
        if "error" in cleaned:
            cleaned["error"] = _clean_message(cleaned.get("error"), "预览失败")
        return cleaned

    def _registry_hub_ipfs_cid(self, url: str) -> str:
        """从注册表索引缓存中查某 hub 声明的 IPFS CID（ADR-464）。

        按 ``manifest_url`` 精确匹配（末尾斜杠已规整）；缓存缺失、hub
        未声明、CID 非法时一律返回空串（调用方按“无 CID”处理）。
        """
        cache = self._registry_cache
        if not isinstance(cache, dict):
            return ""
        hubs = cache.get("hubs")
        if not isinstance(hubs, list):
            return ""
        for hub in hubs:
            if not isinstance(hub, dict):
                continue
            manifest_url = hub.get("manifest_url")
            if not isinstance(manifest_url, str):
                continue
            if manifest_url.strip().rstrip("/") != url:
                continue
            cid = hub.get("ipfs_cid")
            if isinstance(cid, str) and is_valid_ipfs_cid(cid):
                return cid
            return ""
        return ""

    @Slot(str, str)
    def setRepoPinnedRef(self, url: str, ref: str) -> None:
        """设置/清除一条订阅的 tag 钉扎（D2，ADR-416）并刷新列表。

        空 ref = 清除钉扎；非法 ref 或 URL 形态不支持钉扎时
        set_source_repo_pinned_ref 返回 False，报失败不刷新。
        钉扎变更后强制重拉该订阅（新地址即新缓存槽）。
        """
        url = _clean_url(url)
        # ADR-716：ref 非 str 不得清钉——只有空串清钉；超长整串拒绝。
        if not url or not isinstance(ref, str) or len(ref) > _MAX_REF_CHARS:
            self.reposLoadFailed.emit(
                "无法设置钉扎：订阅不存在、钉扎值非法，或该订阅地址不支持钉扎"
                "（仅 raw.githubusercontent.com 地址可钉扎）"
            )
            return
        try:
            ok = (
                self._runtime_config.set_source_repo_pinned_ref(url, ref)
                if self._runtime_config is not None
                else False
            )
            if not ok:
                self.reposLoadFailed.emit(
                    "无法设置钉扎：订阅不存在、钉扎值非法，或该订阅地址不支持钉扎"
                    "（仅 raw.githubusercontent.com 地址可钉扎）"
                )
                return
            log_info(f"[RegistryAdapter] 设置订阅钉扎: {url} -> {ref or '（清除）'}")  # noqa: E501
            # ADR-1129：钉扎是本地配置，写盘即生效——同步回写缓存
            # 摘要并 emit，弹窗的已钉扎状态/清除按钮不等联网摘要
            # 回包（慢网/加载中竞态下回包可能不带新钉扎值）。
            patched = False
            for entry in self._repos_cache:
                if isinstance(entry, dict) and entry.get("url") == url:
                    entry["pinned_ref"] = ref
                    patched = True
            if patched:
                self.reposChanged.emit(_deep_copy(self._repos_cache))
            self.refreshRepos()
            self._materialize_repo_async(url)
        except Exception as e:
            self.reposLoadFailed.emit(
                f"设置钉扎失败：{GlobalExceptionHandler.handle(e)}"
            )

    def _repo_missing(self, url: str) -> bool:
        repos = getattr(
            getattr(self._runtime_config, "source_repos", None), "repos", None
        )
        # ADR-716：repos 形状非法按缺失计（fail-closed，不绕过
        # 存在性检查走写路径）。
        if not isinstance(repos, list):
            return True
        return all(getattr(repo, "url", None) != url for repo in repos)

    @Slot(str)
    def removeRepo(self, url: str) -> None:
        """移除一条订阅（连带清理其快照残留）并刷新列表。"""
        url = _clean_url(url)
        if not url:
            self.reposLoadFailed.emit("移除订阅失败：订阅不存在")
            return
        try:
            # 先取该订阅的 repo_id（clients 缓存此刻仍含该 repo 的归属映射），
            # 再移除配置；随后清理其全部 authority 的快照目录（防孤儿残留）。
            repo_id = (
                self._federation.repo_id_of_url(url)
                if self._catalog is not None
                else ""
            )
            pinned_ref = ""
            if self._runtime_config is not None:
                for repo in self._runtime_config.source_repos.repos:
                    if repo.url == url:
                        pinned_ref = clean_identity_text(
                            repo.pinned_ref, _MAX_REF_CHARS
                        )
                        break
            if self._runtime_config is None:
                # ADR-636：配置未就绪显式失败，不刷新冒充删除成功。
                self.reposLoadFailed.emit("配置系统未就绪，无法移除订阅")
                return
            if self._repo_missing(url):
                self.reposLoadFailed.emit("移除订阅失败：订阅不存在")
                return
            removed = self._runtime_config.remove_source_repo(url)
            if not removed:
                # ADR-636：订阅不存在（返回 False）报失败，不刷新冒充成功。
                self.reposLoadFailed.emit("移除订阅失败：订阅不存在")
                return
            self._manifest_cache.clear_cache(url, pinned_ref=pinned_ref)
            if self._catalog is not None:
                # 按快照归属清理（禁用后再删除时 repo_id 反查为空也能清干净）
                self._catalog.remove_repo(repo_id, url)
            # 条目视图同步：删除后立即重发当前快照列表（该源条目已清）
            if self._catalog is not None:
                try:
                    self.entriesLoaded.emit(
                        self._annotate_claims(
                            _clean_dict_list(self._catalog.list_cached(), _MAX_ENTRIES)
                        )
                    )
                except Exception:
                    pass
            log_info(f"[RegistryAdapter] 移除订阅: {url}")
            self.refreshRepos()
        except Exception as e:
            self.reposLoadFailed.emit(
                f"移除订阅失败：{GlobalExceptionHandler.handle(e)}"
            )

    @Slot(str, bool)
    def setRepoEnabled(self, url: str, enabled: bool) -> None:
        """启用/禁用一条订阅并刷新列表。"""
        url = _clean_url(url)
        # ADR-716：enabled 只认真 bool（"false" 不得启用+物化）。
        if not url or not isinstance(enabled, bool):
            self.reposLoadFailed.emit("更新订阅失败：配置未就绪或订阅不存在")
            return
        try:
            if self._runtime_config is None or self._repo_missing(url):
                # ADR-636：写不进配置时报失败，开关由 QML 回滚，
                # 不再刷新/物化冒充更新成功。
                self.reposLoadFailed.emit("更新订阅失败：配置未就绪或订阅不存在")
                return
            self._runtime_config.set_source_repo_enabled(url, enabled)
            self.refreshRepos()
            if enabled:
                self._materialize_repo_async(url)
            else:
                self._emit_cached_entries()  # 禁用即从视图隐藏（快照保留）
        except Exception as e:
            self.reposLoadFailed.emit(
                f"更新订阅失败：{GlobalExceptionHandler.handle(e)}"
            )

    @Slot(str)
    def confirmRepoTrust(self, url: str) -> None:
        """用户确认信任订阅（TOFU pending → verified）并刷新列表。"""
        url = _clean_url(url)
        try:
            if self._runtime_config is None or self._repo_missing(url):
                self.reposLoadFailed.emit("确认信任失败：配置未就绪或订阅不存在")
                return
            self._runtime_config.confirm_source_repo_trust(url)
            log_info(f"[RegistryAdapter] 确认信任订阅: {url}")
            self.refreshRepos()
            self._materialize_repo_async(url)  # 信任后 L3 脚本源才参与聚合
        except Exception as e:
            self.reposLoadFailed.emit(
                f"确认信任失败：{GlobalExceptionHandler.handle(e)}"
            )

    @Slot(str)
    def rejectRepoTrust(self, url: str) -> None:
        """用户拒绝信任订阅（TOFU pending → unverified，清空固定公钥）并刷新列表。"""
        url = _clean_url(url)
        try:
            if self._runtime_config is None or self._repo_missing(url):
                self.reposLoadFailed.emit("拒绝信任失败：配置未就绪或订阅不存在")
                return
            self._runtime_config.reject_source_repo_trust(url)
            log_info(f"[RegistryAdapter] 拒绝信任订阅: {url}")
            self.refreshRepos()
            self._emit_cached_entries()  # 脚本源快照随信任撤销隐藏
        except Exception as e:
            self.reposLoadFailed.emit(
                f"拒绝信任失败：{GlobalExceptionHandler.handle(e)}"
            )

    def _emit_cached_entries(self) -> None:
        if self._catalog is None:
            return
        try:
            # ADR-722：先清洗深拷贝再 annotate，catalog 别名不外泄。
            self.entriesLoaded.emit(
                self._annotate_claims(
                    _clean_dict_list(self._catalog.list_cached(), _MAX_ENTRIES)
                )
            )
        except Exception as e:
            log_warning(f"[RegistryAdapter] 读取快照失败: {e}")

    def _materialize_repo_async(self, url: str) -> None:
        """后台物化单个订阅并原地更新列表（不置列表级 loading）。"""
        if self._catalog is None or not url:
            return
        catalog = self._catalog

        from ...workers.base_worker import BaseWorker

        worker = BaseWorker(
            task=lambda: catalog.refresh_repo_url(url),
            error_prefix="物化订阅失败",
        )
        worker.signals.succeeded.connect(
            lambda entries: self.entriesLoaded.emit(
                self._annotate_claims(_clean_dict_list(entries, _MAX_ENTRIES))
            )
        )
        # HCI H1（ADR-425）：物化失败除记日志外另发带 URL 的失败信号，
        # 供订阅发起方行内展示“订阅失败 + 重试”；单连接内完成（不拆
        # 第二个 succeeded/failed 连接，防跨线程信号分发丢槽）。
        worker.signals.failed.connect(
            lambda message, url=url: (
                log_warning(
                    f"[RegistryAdapter] {_clean_message(message, '物化订阅失败')}"
                ),
                self.repoMaterializeFailed.emit(
                    url, _clean_message(message, "物化订阅失败")
                ),
            )
        )
        self._start_worker(worker)

    @Slot(str)
    def refreshRepo(self, url: str) -> None:
        """强制刷新单条订阅的 manifest 并刷新列表。"""
        url = _clean_url(url)
        if not url:
            self.reposLoadFailed.emit("订阅地址不能为空")
            return
        if self._runtime_config is not None and self._repo_missing(url):
            # ADR-716：未知订阅不空转 worker（短垃圾串同款）。
            self.reposLoadFailed.emit("刷新订阅失败：订阅不存在")
            return
        self._set_repos_loading(True)

        def _refresh() -> list[dict]:
            repos = (
                self._runtime_config.source_repos.repos if self._runtime_config else []
            )
            for repo in repos:
                if repo.url == url:
                    self._manifest_cache.refresh_manifest(repo)
                    break
            return self._federation.list_repos()

        from ...workers.base_worker import BaseWorker

        worker = BaseWorker(task=_refresh, error_prefix="刷新订阅失败")
        worker.signals.succeeded.connect(self._on_repos_loaded)
        worker.signals.failed.connect(self._on_repos_load_failed)
        self._start_worker(worker)

    @Slot()
    def refreshRepos(self) -> None:
        """重新加载所有订阅的 manifest 摘要（后台）。"""
        if self._repos_loading:
            # ADR-1129：不吞请求——在飞摘要可能读的是变更前配置，
            # 记 pending，本轮回包（成败）后补刷一次。
            self._repos_refresh_pending = True
            return
        self._set_repos_loading(True)

        def _load() -> list[dict]:
            return self._federation.list_repos()

        from ...workers.base_worker import BaseWorker

        worker = BaseWorker(task=_load, error_prefix="加载订阅列表失败")
        worker.signals.succeeded.connect(self._on_repos_loaded)
        worker.signals.failed.connect(self._on_repos_load_failed)
        self._start_worker(worker)

    def _on_repos_loaded(self, repos: list[dict]) -> None:
        self._set_repos_loading(False)
        # ADR-716：回包只认 dict 列表（dict 键列表/十万字单字
        # 列表不得驻留缓存与 emit）。
        self._repos_cache = _clean_dict_list(repos, _MAX_REPOS)
        # ADR-722：emit 深拷贝，接收方 mutate 不污染缓存。
        self.reposChanged.emit(_deep_copy(self._repos_cache))
        self._drain_repos_refresh_pending()

    def _on_repos_load_failed(self, message: str) -> None:
        self._set_repos_loading(False)
        self.reposLoadFailed.emit(_clean_message(message, "加载订阅列表失败"))
        self._drain_repos_refresh_pending()

    def _drain_repos_refresh_pending(self) -> None:
        """ADR-1129：补刷加载中被记下的刷新请求（只补一次）。"""
        if getattr(self, "_repos_refresh_pending", False):
            self._repos_refresh_pending = False
            self.refreshRepos()

    def _set_repos_loading(self, loading: bool) -> None:
        self._repos_loading = loading

    @property
    def repos_loading(self) -> bool:
        return getattr(self, "_repos_loading", False) is True

    # ------------------------------------------------------------------
    # 注册表发现页（D1-part2：只读展示，不订阅）
    # ------------------------------------------------------------------
    # 发现页只读拉取注册表索引（ott_sdk.registry 校验 + 验签口径）：
    # 抓取走注入的 RegistryFetcher（缓存层：命中直接返回、过期先给旧值
    # 后台刷新、force 才绕过缓存读），未注入时回退标准库直抓（测试用）。
    # 索引 trust.required=true 且签名无效/缺失时整份拒绝（加载失败）；
    # 未签名时照常展示，payload 的 signature_status 标注 "unsigned"。
    # 本节不写任何订阅：用户在发现页点“订阅”仍走既有 addRepo 流程
    # （manifest 验签 + TOFU + 显式确认）。

    @Slot(result=object)
    def getRegistryIndex(self) -> dict:
        """返回最近一次加载的注册表索引 payload，未加载过为空 dict。

        ADR-722：深拷贝（嵌套 hubs/claims mutate 不污染缓存）；
        缓存非 dict 回空。
        """
        if not isinstance(self._registry_cache, dict):
            return {}
        return _deep_copy(self._registry_cache)

    @Slot(bool)
    def refreshRegistryIndex(self, force: bool = False) -> None:
        """后台拉取注册表索引（发现页打开 / 手动刷新时调用）。"""
        if self._registry_loading:
            return
        force = force is True  # ADR-716：只认真 bool 绕缓存
        self._set_registry_loading(True)
        fetcher = self._registry_fetcher
        url = self._registry_url

        def _load() -> dict:
            if fetcher is not None:
                fetch_json = lambda u: fetcher.fetch_json_with_cache(  # noqa: E731
                    "registry-index", u, max_bytes=MAX_REGISTRY_BYTES, force=force
                )
            else:
                fetch_json = None
            index = fetch_registry_index(url, fetch_json=fetch_json)
            if index is None:
                raise ValueError(
                    "注册表索引加载失败（网络不可达、索引无效或签名不通过）"
                )
            return registry_index_to_dict(index)

        from ...workers.base_worker import BaseWorker

        worker = BaseWorker(task=_load, error_prefix="加载注册表索引失败")
        worker.signals.succeeded.connect(self._on_registry_index_loaded)
        worker.signals.failed.connect(self._on_registry_index_failed)
        self._start_worker(worker)

    def _on_registry_index_loaded(self, payload: dict) -> None:
        self._set_registry_loading(False)
        if not isinstance(payload, dict):
            # ADR-716：回包非 dict 按加载失败（旧实现 dict(payload) 裸崩）。
            self.registryIndexFailed.emit("注册表索引加载失败（索引无效）")
            return
        # ADR-722：缓存与 emit 各一份深拷贝，互不别名、与回包断开。
        self._registry_cache = _deep_copy(payload)
        self.registryIndexLoaded.emit(_deep_copy(payload))
        # ADR-464：索引刷新后，把已订阅 hub 声明的更新 CID 同步进订阅
        # （订阅时携带的 CID 会随上游 re-pin 变旧；注册表是 CID 的权威
        # 来源，索引本身已过 ott_sdk.registry 的严格校验 + 签名口径）。
        # 只更新“已订阅且 CID 变了”的条目；hub 未声明 CID 时不清除已存
        # 值（pin 可能仍在，只是注册表暂未声明）。
        self._sync_subscribed_ipfs_cids(payload)
        # ADR-465：索引带来认领信息，已显示的条目须重发一次（带上
        # _claimed_by），否则“已认领”徽章要等下次刷新才出现。_emit_cached_entries
        # 自带 catalog 为空守卫；发现页打开时即触发，订阅→发现→文库是主流程。
        self._emit_cached_entries()

    def _claims_lookup(self) -> dict[tuple[str, str], str]:
        """(repo_id, source_id) → claimed_by（ADR-465）。

        取自最近一次加载的注册表索引缓存；未加载过索引、claims 缺失或
        形状非法时为空——条目按无认领显示（机会性边界，与 ADR-464 的 CID
        同步同款：只在发现页加载索引后生效，不引入新的后台拉取）。
        """
        cache = self._registry_cache
        if not isinstance(cache, dict):
            return {}
        claims = cache.get("claims")
        if not isinstance(claims, list):
            return {}
        lookup: dict[tuple[str, str], str] = {}
        for claim in claims:
            if not isinstance(claim, dict):
                continue
            repo_id = claim.get("repo_id")
            source_id = claim.get("source_id")
            claimed_by = claim.get("claimed_by")
            if not (
                clean_identity_text(repo_id, _MAX_IDENTITY_CHARS)
                and clean_identity_text(source_id, _MAX_IDENTITY_CHARS)
                and isinstance(claimed_by, str)
                and claimed_by
            ):
                continue
            lookup.setdefault((repo_id, source_id), clean_bounded_text(claimed_by, 128))
        return lookup

    def _annotate_claims(self, entries: list[dict]) -> list[dict]:
        """为条目注上认领人（ADR-465）。

        返回浅拷贝后的新列表（不改 federation / catalog 持有的原 dict，
        避免派生字段污染快照存储）；匹配 (repo_id, source_id) 的条目多一
        个 ``_claimed_by``。QML 只在 rights.status == unmaintained 时改
        显示“已认领”，其余状态不受影响；未匹配到的条目不写该键（旧快照
        无该字段时按无认领计）。
        """
        lookup = self._claims_lookup()
        if not lookup:
            if (
                isinstance(entries, list)
                and len(entries) <= _MAX_ENTRIES
                and all(isinstance(e, dict) for e in entries)
            ):
                return entries
            return _clean_dict_list(entries, _MAX_ENTRIES)
        entries = _clean_dict_list(entries, _MAX_ENTRIES)
        annotated: list[dict] = []
        for entry in entries:
            repo_id = entry.get("_repo_id", "")
            source_id = entry.get("_source_id", "")
            if not (
                clean_identity_text(repo_id, _MAX_IDENTITY_CHARS)
                and clean_identity_text(source_id, _MAX_IDENTITY_CHARS)
            ):
                annotated.append(entry)
                continue
            claimed_by = lookup.get((repo_id, source_id))
            if claimed_by:
                entry = dict(entry)
                entry["_claimed_by"] = claimed_by
            annotated.append(entry)
        return annotated

    def _sync_subscribed_ipfs_cids(self, payload: dict) -> None:
        """按注册表索引同步已订阅 hub 的 ipfs_cid（ADR-464）。"""
        if self._runtime_config is None:
            return
        hubs = payload.get("hubs") if isinstance(payload, dict) else None
        if not isinstance(hubs, list):
            return
        for hub in hubs:
            if not isinstance(hub, dict):
                continue
            manifest_url = hub.get("manifest_url")
            cid = hub.get("ipfs_cid")
            if not isinstance(manifest_url, str) or not manifest_url.strip():
                continue
            if not isinstance(cid, str) or not is_valid_ipfs_cid(cid):
                continue
            self._runtime_config.set_source_repo_ipfs_cid(
                manifest_url.strip().rstrip("/"), cid
            )

    def _on_registry_index_failed(self, message: str) -> None:
        self._set_registry_loading(False)
        self.registryIndexFailed.emit(_clean_message(message, "加载注册表索引失败"))

    def _set_registry_loading(self, loading: bool) -> None:
        # ADR-640：只作内部防重入标志，不再发信号——发现页自管
        # _loading，成败由 registryIndexLoaded/Failed 回包落定。
        self._registry_loading = loading

    @property
    def registry_loading(self) -> bool:
        return getattr(self, "_registry_loading", False) is True

    # ------------------------------------------------------------------
    # 条目加载（进入开源文库：视图永远 = 当前快照存储，零网络）
    # ------------------------------------------------------------------

    @Slot()
    def loadFederatedEntries(self) -> None:
        """进入开源文库：同步显示当前全部已存快照（零网络、不白屏），
        随后后台重新物化过期源并原地更新列表。

        视图永远等于当前快照存储（每次查看都成立，非仅首屏）；存储新鲜度
        由后台 revalidate + RefreshScheduler + 过期/prune 机制维护，手动
        刷新（refreshAllSources / refreshSource）才强制换新。
        """
        # 1) 立即显示当前已存快照（无论何时查看都是「当前所有已存储快照」）
        try:
            if self._catalog is not None:
                entries = self._catalog.list_cached()
            else:
                entries = self._federation.list_all_entries()
        except Exception as e:
            log_warning(f"[RegistryAdapter] loadFederatedEntries 失败: {e}")
            self._on_entries_load_failed("读取缓存条目失败")
            return
        self._on_entries_loaded(entries or [])
        # 2) 后台非强制重新物化（仅 TTL 过期源重抓），完成后原地更新
        self._revalidate_entries()

    def _revalidate_entries(self) -> None:
        """后台重新物化过期源并原地更新列表（不置 loading、不白屏）。"""
        if self._entries_revalidating:
            return
        self._entries_revalidating = True
        self._start_revalidate_timeout()  # 后台超时静默（保持快照视图）

        def _load() -> list[dict]:
            if self._catalog is not None:
                return self._catalog.refresh_and_list_all()
            return self._federation.list_all_entries()

        from ...workers.base_worker import BaseWorker

        worker = BaseWorker(task=_load, error_prefix="后台刷新条目失败")
        worker.signals.succeeded.connect(self._on_entries_revalidated)
        worker.signals.failed.connect(self._on_entries_revalidate_failed)
        self._start_worker(worker)

    def _on_entries_revalidated(self, entries: list[dict]) -> None:
        self._entries_revalidating = False
        # 原地更新为最新存储（快照视图已显示，不置 loading、不白屏）
        self.entriesLoaded.emit(
            self._annotate_claims(_clean_dict_list(entries, _MAX_ENTRIES))
        )
        self._stop_revalidate_timeout_if_idle()

    def _on_entries_revalidate_failed(self, message: str) -> None:
        # 后台刷新失败不影响已显示的快照视图（保持当前存储），只记日志
        self._entries_revalidating = False
        log_warning(
            f"[RegistryAdapter] 后台条目刷新失败: "
            f"{_clean_message(message, '后台刷新条目失败')}"
        )
        self._stop_revalidate_timeout_if_idle()

    def _on_entries_loaded(self, entries: list[dict]) -> None:
        self._set_entries_loading(False)
        self.entriesLoaded.emit(
            self._annotate_claims(_clean_dict_list(entries, _MAX_ENTRIES))
        )
        self._stop_refresh_timeout_if_idle()

    def _on_entries_load_failed(self, message: str) -> None:
        self._set_entries_loading(False)
        self.entriesLoadFailed.emit(_clean_message(message, "加载条目失败"))
        self._stop_refresh_timeout_if_idle()

    # ------------------------------------------------------------------
    # Worker 生命周期（关键陷阱）：QRunnable 交给 QThreadPool 后必须继续
    # 持有 Python wrapper 引用，否则 wrapper（连同 WorkerSignals QObject）
    # 可能被 GC，跨线程排队的 succeeded/failed 信号会随机丢失——表现为
    # 「刷新成功文本已更新，但清标记的 lambda 没执行，动画永转」。
    # ------------------------------------------------------------------

    def _start_worker(self, worker: "BaseWorker") -> None:
        """持有引用地启动 worker；finished 后释放（跨线程信号交付完毕）。"""
        worker.setAutoDelete(False)
        self._active_workers.add(worker)
        proxy = WorkerReleaseProxy(self, worker, self._release_worker)
        self._release_proxies[id(worker)] = proxy
        worker.signals.finished.connect(proxy.release)
        retain_worker(worker)
        self._thread_pool.start(worker)

    def _release_worker(self, worker: "BaseWorker") -> None:
        self._active_workers.discard(worker)
        self._release_proxies.pop(id(worker), None)

    def _next_refresh_seq(self) -> int:
        """并发刷新序号：晚完成的前一次刷新不得清除新一轮刷新的标记。"""
        self._refresh_seq += 1
        return self._refresh_seq

    def _clear_refreshing_repo_if(self, seq: int) -> None:
        if self._refreshing_repo_seq == seq:
            self._set_refreshing_repo("")

    def _clear_refreshing_authority_if(self, authority: str, seq: int) -> None:
        self._end_refreshing_authority(authority, seq)

    # ------------------------------------------------------------------
    # 刷新硬超时兜底（2026-08-14 恢复）：worker 卡死（网络 hang 等）时
    # 只清理状态 + 提示，不等待 worker 线程；worker 之后完成仍会正常
    # 重发列表（无害）。手动刷新与后台 revalidate 使用两个独立定时器：
    # 手动操作完成/失败即停表；陈旧超时经状态检查直接忽略。
    # ------------------------------------------------------------------

    def _start_refresh_timeout(self) -> None:
        """启动（重启）手动条目物化/刷新硬超时（loading/组头动画兜底）。"""
        self._refresh_timer.start(_ENTRIES_REFRESH_TIMEOUT_S * 1000)

    def _stop_refresh_timeout_if_idle(self) -> None:
        """所有手动刷新状态都已清空 → 停止超时表（防止陈旧超时误报）。"""
        if (
            not self._entries_loading
            and not self._refreshing_repo
            and not self._refreshing_authorities
        ):
            self._refresh_timer.stop()

    def _start_revalidate_timeout(self) -> None:
        """启动后台 revalidate 硬超时（静默清理，不发错误信号）。"""
        self._revalidate_timer.start(_ENTRIES_REFRESH_TIMEOUT_S * 1000)

    def _stop_revalidate_timeout_if_idle(self) -> None:
        if not self._entries_revalidating:
            self._revalidate_timer.stop()

    def _on_refresh_timeout(self) -> None:
        # 手动刷新操作均已结束 → 本超时是陈旧定时器（worker 提前完成）→ 忽略
        if (
            not self._entries_loading
            and not self._refreshing_repo
            and not self._refreshing_authorities
        ):
            return
        log_warning(
            f"[RegistryAdapter] 条目刷新超时（>{_ENTRIES_REFRESH_TIMEOUT_S}s），已清理状态"
        )
        self._set_refreshing_repo("")
        self._clear_all_refreshing_authorities()
        self._set_entries_loading(False)
        self.entriesLoadFailed.emit("刷新超时，请检查网络")

    def _on_revalidate_timeout(self) -> None:
        # 后台 revalidate 超时：静默清理状态（保持已显示的快照视图）
        if not self._entries_revalidating:
            return
        log_warning(
            f"[RegistryAdapter] 后台条目刷新超时"
            f"（>{_ENTRIES_REFRESH_TIMEOUT_S}s），保持快照视图"
        )
        self._entries_revalidating = False

    def _set_entries_loading(self, loading: bool) -> None:
        if self._entries_loading != loading:
            self._entries_loading = loading
            self.entriesLoadingChanged.emit()

    @property
    def entries_loading(self) -> bool:
        return getattr(self, "_entries_loading", False) is True

    def _set_refreshing_repo(self, repo_id: str) -> None:
        repo_id = clean_identity_text(repo_id, _MAX_IDENTITY_CHARS)
        """标记正在刷新的订阅源（repo_id；空串 = 无）——刷新防重入/超时守卫读它。

        单值即可：并发刷新时后点者覆盖前者标记（前者的 worker 仍会
        完成并重发列表），不做集合管理。组头动画由源级
        refreshing_authorities 驱动，repo 级不再发信号（ADR-642）。
        """
        self._refreshing_repo = repo_id

    @property
    def refreshing_repo(self) -> str:
        """当前正在刷新的订阅源 repo_id（'' = 无）。"""
        return clean_identity_text(
            getattr(self, "_refreshing_repo", ""), _MAX_IDENTITY_CHARS
        )

    def _begin_refreshing_authority(self, authority: str, seq: int) -> None:
        """把一个 authority 加入并发刷新集合并设为 singular 最新值。"""
        authority = clean_identity_text(authority, _MAX_IDENTITY_CHARS)
        if not authority:
            return
        changed = False
        if authority not in self._refreshing_authorities:
            self._refreshing_authorities.append(authority)
            changed = True
        self._refreshing_authority_seqs[authority] = seq
        if self._refreshing_authority != authority:
            self._refreshing_authority = authority
            self.refreshingAuthorityChanged.emit()
        if changed:
            self.refreshingAuthoritiesChanged.emit()

    def _end_refreshing_authority(self, authority: str, seq: int) -> None:
        """序号匹配才移除（旧 worker 晚完成不清新一轮动画）。"""
        authority = clean_identity_text(authority, _MAX_IDENTITY_CHARS)
        if not authority or authority not in self._refreshing_authorities:
            return
        if self._refreshing_authority_seqs.get(authority) != seq:
            return
        self._refreshing_authority_seqs.pop(authority, None)
        self._refreshing_authorities.remove(authority)
        self.refreshingAuthoritiesChanged.emit()
        self._refreshing_authority = (
            self._refreshing_authorities[-1] if self._refreshing_authorities else ""
        )
        self.refreshingAuthorityChanged.emit()

    def _clear_all_refreshing_authorities(self) -> None:
        if not self._refreshing_authorities and not self._refreshing_authority:
            return
        self._refreshing_authorities.clear()
        self._refreshing_authority_seqs.clear()
        self._refreshing_authority = ""
        self.refreshingAuthoritiesChanged.emit()
        self.refreshingAuthorityChanged.emit()

    @property
    def refreshing_authority(self) -> str:
        """最近一个正在刷新的源 authority（'' = 无；兼容旧绑定）。"""
        return clean_identity_text(
            getattr(self, "_refreshing_authority", ""), _MAX_IDENTITY_CHARS
        )

    @property
    def refreshing_authorities(self) -> list[str]:
        """所有正在刷新的源 authority 列表（并发动画各播一份）。

        ADR-722：拷贝 + 身份清洗，驻留毒化不回显。
        """
        authorities = getattr(self, "_refreshing_authorities", None)
        if not isinstance(authorities, list):
            return []
        return [
            authority
            for authority in authorities[:_MAX_REPOS]
            if clean_identity_text(authority, _MAX_IDENTITY_CHARS)
        ]

    # ------------------------------------------------------------------
    # 源（authority）级刷新：组头按源粒度换新（条目按 _authority 动态归组）
    # ------------------------------------------------------------------

    @Slot(str)
    def refreshSourceEntries(self, authority: str) -> None:
        """源（authority）级强制刷新并重发条目列表。

        只物化该 authority 一个源，其他源零调用；不置列表级 loading，
        只标记 refreshing_authority 供对应源组头播放一份动画；列表保持
        可交互。刷新完成后检查物化统计：全部失败 → 明确报错（当前显示
        缓存快照），部分失败 → 日志提示。
        """
        authority = clean_identity_text(authority, _MAX_IDENTITY_CHARS)
        if not authority:
            return
        if self._catalog is None:
            # 无 catalog（未装配）：退化为普通全量加载（列表级 loading）
            self._set_entries_loading(True)
            self._start_refresh_timeout()

            def _plain() -> list[dict]:
                return self._federation.refresh_source(authority)

            from ...workers.base_worker import BaseWorker

            worker = BaseWorker(task=_plain, error_prefix="刷新文本源失败")
            worker.signals.succeeded.connect(self._on_entries_loaded)
            worker.signals.failed.connect(self._on_entries_load_failed)
            self._start_worker(worker)
            return
        seq = self._next_refresh_seq()
        self._begin_refreshing_authority(authority, seq)
        self._start_refresh_timeout()

        def _refresh() -> dict:
            self._catalog.refresh_source(authority)
            return {
                "entries": self._catalog.list_cached(),
                "ok": list(self._catalog.last_refresh_ok),
                "failed": list(self._catalog.last_refresh_failed),
            }

        from ...workers.base_worker import BaseWorker

        worker = BaseWorker(task=_refresh, error_prefix="刷新文本源失败")
        worker.signals.succeeded.connect(
            lambda result, seq=seq, authority=authority: (
                self._on_source_entries_refreshed(seq, authority, result)
            )
        )
        worker.signals.failed.connect(
            lambda message, seq=seq, authority=authority: (
                self._on_source_entries_refresh_failed(seq, authority, message)
            )
        )
        self._start_worker(worker)

    def _on_source_entries_refreshed(
        self, seq: int, authority: str, result: dict
    ) -> None:
        """源级刷新成功：重发列表 + 源状态 + 按序号清组头动画标记。

        单个连接处理（不把「清标记」拆成第二个 succeeded 连接）：首槽内
        嵌套发射 entriesLoaded 时，PySide6 对同一信号后续连接的分发存在
        丢连接竞态；拆成两个连接会随机丢「清标记」槽 → 动画永转。
        """
        try:
            self._on_entries_refreshed(result, authority=authority)
        finally:
            self._clear_refreshing_authority_if(authority, seq)
            self._stop_refresh_timeout_if_idle()

    def _on_source_entries_refresh_failed(
        self, seq: int, authority: str, message: str
    ) -> None:
        """源级刷新失败：只发源状态（不盖整列表）+ 按序号清动画标记。"""
        try:
            self._set_entries_loading(False)
            self.sourceStatusChanged.emit(
                clean_identity_text(authority, _MAX_IDENTITY_CHARS),
                {
                    "state": "failed",
                    "message": _clean_message(message, "刷新文本源失败"),
                    "checked_at": time.time(),
                },
            )
        finally:
            self._clear_refreshing_authority_if(authority, seq)
            self._stop_refresh_timeout_if_idle()

    # ------------------------------------------------------------------
    # 订阅源（repo）级刷新（旧粒度，QML 已改源级；保留后端能力）
    # ------------------------------------------------------------------

    @Slot(str)
    def refreshRepoEntries(self, repo_id: str) -> None:
        """订阅源（repo）级强制刷新并重发条目列表。

        按组件层级作用域：repo 刷新**不置列表级 loading**（不覆盖整列表
        动画），只标记 refreshing_repo 供对应源组头播放一份动画；列表
        保持可交互，其他源组可继续点击。
        """
        repo_id = clean_identity_text(repo_id, _MAX_IDENTITY_CHARS)
        if not repo_id:
            return
        if self._catalog is None:
            # 无 catalog（未装配）：退化为普通全量加载（列表级 loading）
            self._set_entries_loading(True)
            self._start_refresh_timeout()

            def _plain() -> list[dict]:
                return self._federation.list_all_entries()

            from ...workers.base_worker import BaseWorker

            worker = BaseWorker(task=_plain, error_prefix="刷新文本源失败")
            worker.signals.succeeded.connect(self._on_entries_loaded)
            worker.signals.failed.connect(self._on_entries_load_failed)
            self._start_worker(worker)
            return
        seq = self._next_refresh_seq()
        self._refreshing_repo_seq = seq
        self._set_refreshing_repo(repo_id)
        self._start_refresh_timeout()

        def _refresh() -> list[dict]:
            # 只物化该 repo 下的全部 authority（federation.authorities_of_repo），
            # 其他 repo 零调用；视图 = 当前全部已存快照（list_cached 纯读，
            # 绝不走 refresh_and_list_all——那会重物化其他 repo 并重置 freshness）。
            self._catalog.refresh_repo(repo_id)
            return self._catalog.list_cached()

        from ...workers.base_worker import BaseWorker

        worker = BaseWorker(task=_refresh, error_prefix="刷新文本源失败")
        worker.signals.succeeded.connect(
            lambda entries, seq=seq: self._on_repo_entries_refreshed(seq, entries)
        )
        worker.signals.failed.connect(
            lambda message, seq=seq: self._on_repo_entries_refresh_failed(seq, message)
        )
        self._start_worker(worker)

    def _on_repo_entries_refreshed(self, seq: int, entries: list[dict]) -> None:
        """repo 级刷新成功：重发列表 + 按序号清组头动画标记（不拆连接）。"""
        try:
            self._on_entries_loaded(entries)
        finally:
            self._clear_refreshing_repo_if(seq)
            self._stop_refresh_timeout_if_idle()

    def _on_repo_entries_refresh_failed(self, seq: int, message: str) -> None:
        """repo 级刷新失败：报错 + 按序号清组头动画标记（不拆连接）。"""
        try:
            self._on_entries_load_failed(message)
        finally:
            self._clear_refreshing_repo_if(seq)
            self._stop_refresh_timeout_if_idle()

    @Slot()
    def refreshAllSources(self) -> None:
        """全部源强制刷新（随机源抽新 + 静态源换新）并重发条目列表。

        完成后检查物化统计：全部失败 → 明确报错（当前显示的是缓存快照，
        刷新并未成功）；部分失败 → 日志提示。
        """
        if self._entries_loading:
            return
        # 列表级刷新接管一切：清除可能残留的源组头动画标记
        self._set_refreshing_repo("")
        self._clear_all_refreshing_authorities()
        self._set_entries_loading(True)
        self._start_refresh_timeout()

        def _refresh() -> dict:
            if self._catalog is not None:
                entries = self._catalog.refresh_and_list_all(force=True)
                return {
                    "entries": entries,
                    "ok": list(self._catalog.last_refresh_ok),
                    "failed": list(self._catalog.last_refresh_failed),
                }
            return {
                "entries": self._federation.list_all_entries(),
                "ok": list(self._federation.last_list_ok),
                "failed": list(self._federation.last_list_failed),
            }

        from ...workers.base_worker import BaseWorker

        worker = BaseWorker(task=_refresh, error_prefix="刷新全部文本源失败")
        worker.signals.succeeded.connect(self._on_entries_refreshed)
        worker.signals.failed.connect(self._on_entries_load_failed)
        self._start_worker(worker)

    def _on_entries_refreshed(self, result: dict, *, authority: str = "") -> None:
        """手动刷新（源级/全部）完成：重发列表 + 按作用域失败反馈。

        断网/源不可用时物化失败但视图仍等于缓存快照（不收缩语义）——
        必须明确告知用户刷新未成功，否则会被误认为刷新成功。
        authority 非空 = 源级刷新：失败只发 sourceStatusChanged，
        **不发射全局 entriesLoadFailed**（否则 QML 会用错误页盖掉整列表）。
        """
        if not isinstance(result, dict):
            # ADR-716：回包非 dict 按刷新失败（保快照视图不清空）。
            self._set_entries_loading(False)
            self._stop_refresh_timeout_if_idle()
            message = "刷新失败（网络不可达或源不可用），当前显示的是缓存快照"
            authority = clean_identity_text(authority, _MAX_IDENTITY_CHARS)
            if authority:
                self.sourceStatusChanged.emit(
                    authority,
                    {"state": "failed", "checked_at": time.time(), "message": message},
                )
            else:
                self.entriesLoadFailed.emit(message)
            return
        entries = _clean_dict_list(result.get("entries"), _MAX_ENTRIES)
        ok = _clean_name_list(result.get("ok"))
        failed = _clean_name_list(result.get("failed"))
        self._set_entries_loading(False)
        self.entriesLoaded.emit(self._annotate_claims(entries))
        self._stop_refresh_timeout_if_idle()
        now = time.time()
        for name in ok:
            self.sourceStatusChanged.emit(
                name, {"state": "ok", "checked_at": now, "message": ""}
            )
        if not failed:
            return
        message = "刷新失败（网络不可达或源不可用），当前显示的是缓存快照"
        for name in failed:
            self.sourceStatusChanged.emit(
                name, {"state": "failed", "checked_at": now, "message": message}
            )
        if authority:
            # 源级作用域：错误只留在该源组头，列表保持可交互
            return
        if not ok:
            self.entriesLoadFailed.emit(message)
        else:
            log_warning(
                f"[RegistryAdapter] 部分源刷新失败: {', '.join(failed)}，"
                f"成功: {', '.join(ok) or '无'}"
            )

    @property
    def catalog(self) -> "SnapshotCatalogService | None":
        return self._catalog

    def flush_pending_status(self) -> bool:
        """退出前重试暂存的源状态落盘（ADR-685）。

        ADR-722：只认真 True；catalog 抛错/缺方法按未落盘计。
        """
        if self._catalog is None:
            return True
        flush = getattr(self._catalog, "flush_pending_status", None)
        if not callable(flush):
            return False
        try:
            return flush() is True
        except Exception:
            return False

    @property
    def source_statuses(self) -> dict:
        """per-authority 源健康状态（持久化快照；供 QML 初始化源组芯片）。"""
        if self._catalog is None:
            return {}
        try:
            statuses = self._catalog.list_source_statuses()
            if not isinstance(statuses, dict):
                return {}
            # ADR-722：值深拷贝（嵌套 mutate 不污染 catalog），
            # message/last_error 展示截断 512、单状态键数封顶。
            cleaned: dict[str, dict] = {}
            for key, value in list(statuses.items())[:_MAX_REPOS]:
                if not clean_identity_text(key, _MAX_IDENTITY_CHARS):
                    continue
                if not isinstance(value, dict):
                    continue
                status = _deep_copy(dict(list(value.items())[:128]))
                for field in ("message", "last_error"):
                    if field in status:
                        status[field] = clean_bounded_text(
                            status[field], _MAX_MESSAGE_CHARS
                        )
                cleaned[key] = status
            return cleaned
        except Exception as e:
            log_warning(f"[RegistryAdapter] 读取源状态失败: {e}")
            return {}
