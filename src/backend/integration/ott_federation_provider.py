"""OTT 联邦目录聚合层（OTT Repo 控制面）。

职责：
- 从所有已启用订阅的 Repo Manifest 中提取 ott-instance / ott-rule 源
- 为每个 instance 建立按 authority 命名的客户端（按 endpoint priority + 健康度 failover）
- 为每个 rule 建立 _RuleClient（调用 L1 解释器执行声明式规则）
- 聚合所有 instance + rule 的 entries，按 authority 命名空间隔离
- 按 authority 路由 entry detail / segment 请求到对应客户端

明确不做：
- 不重复实现 OTT Core v1 协议细节（由 OttClient 承载）
- 不替换现有单实例 OttTextProvider（向后兼容，旧路径仍可用）
"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import TYPE_CHECKING, Any

import httpx

from ..config.runtime_config import RuntimeConfig, SourceRepoEntry
from ..ott_sdk.federation import (
    declared_refresh_policy,
    declared_script_api_level,
    declared_script_network,
    declared_script_secrets,
)
from ..utils.http_body import fetch_limited
from ..utils.logger import log_info, log_warning
from ..utils.safe_json import bounded_json_loads
from ..utils.text_normalize import snap_boundary
from .ott_cached_fetcher import OttCachedFetcher
from .ott_normalization import _bridge_authority, _script_authority, redact_url
from .ott_client import DEFAULT_STATIC_SEGMENT_SIZE, OttClient, FetchJson, FetchText
from .ott_repo_manifest import RepoManifestCache, repo_cache_key
from .ott_rule_interpreter import CLIENT_API_LEVEL, OttRuleInterpreter
from .ott_script_client import ScriptCache, ScriptSandbox

if TYPE_CHECKING:
    from ..ports.async_executor import AsyncExecutor
    from ..ports.token_store import TokenStore
    from .smart_router import SmartRouteSelector


# 客户端能力协商与 requires 判定已抽至 ott_sdk.federation
# （Phase 3b-part15）：本模块只留旧私有名的薄转发，供旧测试与
# 内部调用方直引；实现、常量与返回文案均以 ott_sdk 为准。
from ..ott_sdk.federation import (
    CLIENT_FEATURES,  # noqa: F401 - 从本模块重导出，供旧测试导入
    CLIENT_OTT_CORE_VERSION,  # noqa: F401 - 从本模块重导出，供旧测试导入
    aggregate_materialized,
    apply_repo_meta,
    authorities_of_repo as _sdk_authorities_of_repo,
    blocked_content_hashes,
    authority_repo_urls as _sdk_authority_repo_urls,
    compare_versions,
    decorate_entries,
    decorate_source_entries,
    endpoint_profiles,
    finalize_entries,
    find_entry_by_id,
    instance_cache_suffix,
    is_blocked_detail,
    merge_instance_endpoints,
    normalize_bridge_response,
    order_endpoint_urls,
    preview_manifest_summary,
    preview_repository_refs,
    repo_id_of_url as _sdk_repo_id_of_url,
    repo_incompatibility,
    repo_summary,
    rule_authority,
    satisfies_ott_core,
    slice_local_segment,
    sort_endpoints_by_priority,
)

_compare_versions = compare_versions
_satisfies_ott_core = satisfies_ott_core
_repo_incompatibility = repo_incompatibility


class _InstanceClient:
    """单个 ott-instance 的客户端封装。

    endpoints 按 priority 排序；健康度用近期失败次数做指数退避，
    连续失败的端点排在健康端点之后。
    """

    def __init__(
        self,
        authority: str,
        endpoints: list[dict],
        cache: OttCachedFetcher,
        max_content_bytes: int,
        # ADR-463：所属仓库 manifest 声明的仓库树目录 CID（无声明为 None）；
        # 有值时 OttClient 把公开网关 base 追加为最后的候选 base URL，
        # 条目抓取的 fetch 回调也把 CID 传给 fetcher 做网关降级。
        ipfs_cid: str | None = None,
    ) -> None:
        self.authority = authority
        self._endpoints = sort_endpoints_by_priority(endpoints)
        self._cache = cache
        self._max_content_bytes = max_content_bytes
        self._ipfs_cid = ipfs_cid
        self._failure_counts: dict[str, int] = {}
        self._lock = threading.Lock()
        # endpoint 声明 profile（service/static）：OttClient 只探测声明 profile，
        # 不再对 static 端点先打 service 路径（ADR-009 边界语义）
        # 排序与 profile 映射实现见 ott_sdk.federation（Phase 3b-part23）。
        self._profiles = endpoint_profiles(self._endpoints)

    def _ordered_urls(self) -> list[str]:
        """按健康度排序的端点 URL：健康端点优先，同健康度按 priority。

        排序计算见 ott_sdk.federation.order_endpoint_urls；失败计数
        快照在锁内取，排序在锁外做（与原实现相同的锁语义）。
        """
        with self._lock:
            failure_counts = dict(self._failure_counts)
        return order_endpoint_urls(self._endpoints, failure_counts)

    def _record_success(self, url: str) -> None:
        with self._lock:
            self._failure_counts.pop(url, None)

    def _record_failure(self, url: str) -> None:
        with self._lock:
            self._failure_counts[url] = self._failure_counts.get(url, 0) + 1

    def _make_fetch_json(self, force: bool = False) -> FetchJson:
        def fetch(
            cache_key: str, fetch_url: str, mirror_url: str | None, max_bytes: int
        ) -> dict | None:
            return self._cache.fetch_json_with_cache(
                cache_key,
                fetch_url,
                mirror_url,
                max_bytes,
                force=force,
                ipfs_cid=self._ipfs_cid,
            )

        return fetch

    def _make_fetch_text(self, force: bool = False) -> FetchText:
        def fetch(
            cache_key: str, fetch_url: str, mirror_url: str | None, max_bytes: int
        ) -> str | None:
            return self._cache.fetch_text_with_cache(
                cache_key,
                fetch_url,
                mirror_url,
                max_bytes,
                force=force,
                ipfs_cid=self._ipfs_cid,
            )

        return fetch

    def _client_for(self, url: str, force: bool = False) -> OttClient:
        return OttClient(
            primary_url=url,
            mirror_url="",
            authority=self.authority,
            fetch_json=self._make_fetch_json(force=force),
            fetch_text=self._make_fetch_text(force=force),
            max_content_bytes=self._max_content_bytes,
            endpoint_profile=self._profiles.get(url),
            ipfs_cid=self._ipfs_cid,
        )

    def list_entries(self) -> list[dict] | None:
        """物化条目列表：总是绕过本地文件缓存直连端点。

        "何时该抓"由上层 SnapshotCatalogService 按 RefreshPolicy 决定
        （ADR-016 阶段 B1），本层不再叠一层 TTL；文件缓存只服务条目详情 /
        分段等正文读取。
        """
        for url in self._ordered_urls():
            client = self._client_for(url, force=True)
            try:
                entries = client.list_entries()
            except Exception as e:
                log_warning(
                    f"[Federation] list_entries 异常 {self.authority}@{redact_url(url)}: {e}"
                )
                self._record_failure(url)
                continue
            if entries is not None:
                self._record_success(url)
                return entries
            self._record_failure(url)
        return None

    def list_sources(self) -> list[dict] | None:
        for url in self._ordered_urls():
            client = self._client_for(url)
            try:
                sources = client.list_sources()
            except Exception as e:
                log_warning(
                    f"[Federation] list_sources 异常 {self.authority}@{redact_url(url)}: {e}"
                )
                self._record_failure(url)
                continue
            if sources is not None:
                self._record_success(url)
                return sources
            self._record_failure(url)
        return None

    def get_entry(self, entry_id: str) -> dict | None:
        for url in self._ordered_urls():
            client = self._client_for(url)
            try:
                detail = client.get_entry(entry_id)
            except Exception as e:
                log_warning(
                    f"[Federation] get_entry 异常 {self.authority}@{redact_url(url)}: {e}"
                )
                self._record_failure(url)
                continue
            if detail is not None:
                self._record_success(url)
                return detail
            self._record_failure(url)
        return None

    def get_segment(
        self,
        entry_id: str,
        revision_id: str,
        segment_index: int,
        segment_size: int = 1000,
    ) -> dict | None:
        for url in self._ordered_urls():
            client = self._client_for(url)
            try:
                seg = client.get_segment(
                    entry_id,
                    revision_id,
                    segment_index,
                    segment_size,
                )
            except Exception as e:
                log_warning(
                    f"[Federation] get_segment 异常 {self.authority}@{redact_url(url)}: {e}"
                )
                self._record_failure(url)
                continue
            if seg is not None:
                self._record_success(url)
                return seg
            self._record_failure(url)
        return None


class _SourceClientBase:
    """_RuleClient / _ScriptClient 公共实现：按 entry_id 查询与内容分段。

    list_entries 由子类实现；get_entry / get_segment 基于其输出工作。
    """

    def get_entry(self, entry_id: str) -> dict | None:
        """按 entry_id 从客户端产出中查找单条。

        薄壳：查找纯实现见 ott_sdk.federation.find_entry_by_id
        （Phase 3b-part40）；本方法只剩 list_entries 调用，
        None 产出（源不可用）与未命中均返回 None 的口径
        由纯函数承载。
        """
        return find_entry_by_id(self.list_entries(), entry_id)

    def get_segment(
        self,
        entry_id: str,
        revision_id: str,
        segment_index: int,
        segment_size: int = DEFAULT_STATIC_SEGMENT_SIZE,
    ) -> dict | None:
        """获取单条 entry 的内容分段（客户端本地切片）。

        薄壳：切片纯实现见 ott_sdk.federation.slice_local_segment
        （Phase 3b-part35）；本方法只剩按 entry_id 取条目与
        content 字段读取，空条目 / 空内容 / 空分段均返回 None。
        """
        entry = self.get_entry(entry_id)
        if entry is None:
            return None
        return slice_local_segment(
            entry.get("content", ""),
            entry_id,
            revision_id,
            segment_index,
            segment_size,
            # ADR-659：段界吸附到字素簇界，不切散组合符/ZWJ 序列
            snap_boundary=snap_boundary,
        )


class _RuleClient(_SourceClientBase):
    """单个 ott-rule 的客户端封装。

    调用 L1 解释器执行声明式规则，产出标准化 entry 列表。
    authority = ``rule:{repo_id}:{rule_id}``（repo_id 为空时回退
    ``rule:{rule_id}``），与 ott-instance 命名空间隔离。
    """

    def __init__(
        self,
        rule_id: str,
        rule: dict,
        interpreter: OttRuleInterpreter,
        authority: str = "",
    ) -> None:
        self.rule_id = rule_id
        self._rule = rule
        self._interpreter = interpreter
        # authority 格式见 ott_sdk.federation.rule_authority
        # （上游规范：rule:{repo_id}:{rule_id}，repo_id 为空回退 rule:{rule_id}）
        self.authority = authority or rule_authority("", rule_id)

    def list_entries(self) -> list[dict] | None:
        try:
            # 契约 C2：非空 authority 时解释器负责 entry 的 authority/source_key，
            # 客户端不再事后补丁
            entries = self._interpreter.list_entries(
                self._rule, self.rule_id, authority=self.authority
            )
        except Exception as e:
            log_warning(f"[Federation] rule 执行异常 {self.rule_id}: {e}")
            return None
        if entries is None:
            # 解释器契约：网络不可达/抓取失败 → None（区别于「成功但 0 条」），
            # 上层据此把该 rule 源计入刷新失败并明确提示。
            return None
        if not entries:
            return []
        return entries


class _ScriptClient(_SourceClientBase):
    """单个 ott-script 的客户端封装。

    下载脚本 → AST 安全检查 → 沙箱执行 → 产出标准化 entry 列表。
    authority = ``script:{sha256(url)[:12]}``（按 URL 指纹隔离）。
    secret_names 来自 manifest 的 permissions.secrets 声明（信任边界）：
    仅声明的凭据名会传给 ScriptSandbox 注入，脚本无法自行请求任意凭据。
    checksum 来自 manifest source 的 checksum 字段，非空时按契约 C1
    交给 ScriptCache 校验脚本字节 sha256。
    """

    def __init__(
        self,
        url: str,
        label: str,
        script_cache: ScriptCache,
        sandbox: ScriptSandbox,
        secret_names: list[str] | None = None,
        network_allowlist: list[str] | None = None,
        min_api_level: int | None = None,
        checksum: str = "",
    ) -> None:
        self.url = url
        self.label = label
        self.authority = _script_authority(url)
        self._cache = script_cache
        self._sandbox = sandbox
        self._secret_names = list(secret_names) if secret_names else []
        self._network_allowlist = list(network_allowlist) if network_allowlist else []
        self._min_api_level = min_api_level
        self._checksum = checksum

    def list_entries(self) -> list[dict] | None:
        # 契约 C1：checksum 非空时交给 ScriptCache 校验脚本字节 sha256
        if self._checksum:
            source = self._cache.get_script(self.url, expected_checksum=self._checksum)
        else:
            source = self._cache.get_script(self.url)
        if source is None:
            log_warning(f"[Federation] script 下载失败: {redact_url(self.url)}")
            return None
        try:
            entries = self._sandbox.execute_strict(
                source,
                self.url,
                secret_names=self._secret_names or None,
                network_allowlist=self._network_allowlist or None,
                min_api_level=self._min_api_level,
            )
        except Exception as e:
            log_warning(f"[Federation] script 执行异常 {redact_url(self.url)}: {e}")
            return None
        if entries is None:
            # 执行层失败（脚本内网络不可达/超时/非零退出）→ 源不可用，
            # 上层据此计入刷新失败并明确提示（区别于「成功但 0 条」）。
            log_warning(f"[Federation] script 执行失败: {redact_url(self.url)}")
            return None
        if not entries:
            return []
        # 装饰纯实现见 ott_sdk.federation.decorate_source_entries
        # （Phase 3b-part36）；下载 / 沙箱执行仍在调用方。
        decorate_source_entries(entries, self.authority, self.label, "脚本源")
        return entries


class _BridgeClient(_SourceClientBase):
    """单个 ott-bridge 的客户端封装。

    首个内置桥协议为 ``generic-http``（无凭据 GET endpoint → JSON entry）。
    对 endpoint 发 GET 请求，按协议契约解析响应为标准化 entry 列表。
    authority = ``bridge:{sha256(endpoint)[:12]}``（endpoint 指纹隔离）。
    未知 bridge_kind / 需凭据的桥按协议契约跳过（客户端不应猜测 wire format）。
    """

    def __init__(
        self,
        bridge_kind: str,
        endpoint: str,
        label: str,
        http_client: httpx.Client,
        max_content_bytes: int = 0,
    ) -> None:
        self.bridge_kind = bridge_kind
        self.endpoint = endpoint
        self.label = label
        self.authority = _bridge_authority(endpoint)
        self._http_client = http_client
        self._max_content_bytes = max_content_bytes

    def list_entries(self) -> list[dict] | None:
        if self.bridge_kind != "generic-http":
            log_warning(
                f"[Federation] bridge_kind {self.bridge_kind!r} 未实现，跳过: "
                f"{redact_url(self.endpoint)}"
            )
            return None
        try:
            data = self._fetch_generic_http()
        except Exception as e:
            log_warning(f"[Federation] bridge 请求异常 {self.authority}: {e}")
            return None
        entries = self._normalize_bridge_response(data)
        if not entries:
            return []
        # 装饰纯实现见 ott_sdk.federation.decorate_source_entries
        # （Phase 3b-part36，与 _ScriptClient 共用同一纯函数）；
        # 网络请求与响应归一化仍在调用方。
        decorate_source_entries(entries, self.authority, self.label, "桥接源")
        return entries

    def _fetch_generic_http(self) -> Any:
        """GET endpoint 并返回解析后的 JSON 数据。

        仅 http(s) endpoint；响应 JSON 需为 object（单条或 {"entries": [...]}）。
        """
        url = self.endpoint
        if not isinstance(url, str) or not url.startswith(("http://", "https://")):
            raise ValueError(f"非 http(s) bridge endpoint: {redact_url(url)}")
        # ADR-663：桥接响应流式上限（条目多时给 16 MiB 地板）。
        resp = fetch_limited(
            self._http_client,
            "GET",
            url,
            max(self._max_content_bytes, 16 * 1024 * 1024),
        )
        resp.raise_for_status()
        data = bounded_json_loads(resp.content)
        if not isinstance(data, dict):
            raise ValueError("generic-http 响应必须是 JSON object")
        return data

    def _normalize_bridge_response(self, data: dict) -> list[dict]:
        """按 generic-http 契约把响应归一化为 entry 列表（薄转发）。

        实现见 ott_sdk.federation.normalize_bridge_response
        （Phase 3b-part22）；网络与 authority 注入仍在调用方。
        """
        return normalize_bridge_response(data, self._max_content_bytes)


# 脚本声明提取与刷新策略映射已抽至 ott_sdk.federation
# （Phase 3b-part15）：本模块只留旧私有名的薄转发（导入见文件顶部）。
_declared_script_secrets = declared_script_secrets
_declared_script_network = declared_script_network
_declared_script_api_level = declared_script_api_level
_declared_refresh_policy = declared_refresh_policy


# 联邦客户端类型 → 条目私有 _source_type（ott_sdk.refresh_policy.source_type_of 消费，
# ott-instance → static，rule/script/bridge → on_demand）。客户端/上游可在条目中
# 自行注入 _source_type（尊重其值），此表仅作聚合时的兜底补全。
_SOURCE_TYPE_OF_CLIENT: dict[type, str] = {
    _InstanceClient: "ott-instance",
    _RuleClient: "ott-rule",
    _ScriptClient: "ott-script",
    _BridgeClient: "ott-bridge",
}


class OttFederationProvider:
    """OTT 联邦目录聚合层。

    聚合所有已启用订阅中的 ott-instance 源，按 authority 命名空间
    隔离条目，提供统一查询入口。
    """

    def __init__(
        self,
        runtime_config: RuntimeConfig,
        manifest_cache: RepoManifestCache,
        max_content_bytes: int = 1_048_576,
        token_store: TokenStore | None = None,
        async_executor: AsyncExecutor | None = None,
        router: "SmartRouteSelector | None" = None,
    ) -> None:
        self._runtime_config = runtime_config
        self._manifest_cache = manifest_cache
        self._max_content_bytes = max_content_bytes
        self._token_store = token_store
        self._async_executor = async_executor
        # 智能路由（None = 各 fetcher 保持固定 failover，兼容旧调用）
        self._router = router
        if async_executor is None:
            log_warning(
                "[Federation] 未注入 async_executor，instance 缓存 stale 刷新禁用"
            )
        # 最近一次物化的成功/失败 authority（list_all_entries / refresh_source
        # 更新；供上层区分「刷新真的成功了」与「回退缓存快照」）
        self._last_list_ok: list[str] = []
        self._last_list_failed: list[str] = []
        self._clients_cache: (
            dict[str, _InstanceClient | _RuleClient | _ScriptClient] | None
        ) = None
        self._clients_cache_signature: tuple[object, ...] | None = None
        # authority → 所属订阅源元信息（随 clients 缓存一起重建/失效）：
        # 动态分组键 —— 条目属于哪个订阅源就归入哪个源组（不硬编码）
        self._authority_meta: dict[str, dict] = {}
        # D6：当前 manifest 中被标记 taken-down 的源 authority（随 clients
        # 缓存一起重建/失效；不含仍有活跃客户端的 authority，见
        # taken_down_authorities()）
        self._taken_down_authorities: set[str] = set()
        self._shared_client: httpx.Client | None = None

    @property
    def last_list_ok(self) -> list[str]:
        """最近一次物化成功的 authority（ADR-487：供 RegistryAdapter 的
        无 catalog 兜底分支读物化统计，不再直读私有属性；返回副本）。"""
        return list(self._last_list_ok)

    @property
    def last_list_failed(self) -> list[str]:
        """最近一次物化失败的 authority（ADR-487，同上）。"""
        return list(self._last_list_failed)

    # ------------------------------------------------------------------
    # 内部：从 manifest 构建 authority → _InstanceClient 映射
    # ------------------------------------------------------------------

    def _build_clients(
        self,
    ) -> dict[str, _InstanceClient | _RuleClient | _ScriptClient | _BridgeClient]:
        """遍历所有已启用订阅，提取 ott-instance / ott-rule / ott-bridge / ott-script，按 authority 建客户端。"""
        signature = self._clients_signature()
        if (
            self._clients_cache is not None
            and signature == self._clients_cache_signature
        ):
            return self._clients_cache
        clients: dict[
            str, _InstanceClient | _RuleClient | _ScriptClient | _BridgeClient
        ] = {}
        self._authority_meta = {}
        self._taken_down_authorities = set()
        # 复用同一个解释器/沙箱实例（内部无状态）
        interpreter = OttRuleInterpreter(
            http_client=self._shared_http_client(),
            max_bytes=self._max_content_bytes,
            api_level=CLIENT_API_LEVEL,
        )
        script_cache = ScriptCache(
            cache_dir=self._script_cache_dir(),
            http_client=self._shared_http_client(),
            enabled=self._runtime_config.ott.scripts_enabled,
            ttl_seconds=self._runtime_config.ott.cache_ttl_seconds,
            router=self._router,
        )
        sandbox = ScriptSandbox(
            enabled=self._runtime_config.ott.scripts_enabled,
            token_store=self._token_store,
        )

        for repo in self._runtime_config.source_repos.enabled_repos:
            manifest = self._manifest_for(repo)
            if manifest is None:
                continue
            reason = _repo_incompatibility(manifest)
            if reason is not None:
                log_warning(
                    f"[Federation] 仓库不兼容跳过: {redact_url(repo.url)} — {reason}"
                )
                continue
            repo_id = manifest.get("repo_id", "")
            repo_meta = {
                "repo_id": repo_id,
                "repo_name": manifest.get("name", ""),
                "repo_url": repo.url,
                "repo_max_entries": manifest.get("max_entries", 0),
                "repo_trust_state": repo.trust_state,
            }
            for source in manifest.get("sources", []):
                if not source.get("default_enabled", True):
                    continue
                source_type = source.get("type")
                authority: str | None = None
                # source 级元信息：显示名（manifest 声明的 label，不硬编码）+
                # 类型，供 UI 按源（authority）分组展示
                source_meta = {
                    "source_label": str(source.get("label", "") or ""),
                    "source_type": source_type or "",
                    "refresh_policy": _declared_refresh_policy(source),
                    # ADR-465：hub 内源稳定 id（认领匹配键）。rule 源无
                    # source_id 时回退 rule_id（同一命名空间）；其余类型无
                    # 回退——manifest 未声明即无法匹配认领。
                    "source_id": (
                        str(source.get("source_id") or "")
                        or (
                            str(source.get("rule_id") or "")
                            if source_type == "ott-rule"
                            else ""
                        )
                    ),
                }
                # D6：源级 rights（manifest 已由 RepoManifestCache 归一化；
                # 此处只做防御性取值，非法 status 一律按 active 计）
                raw_rights = source.get("rights")
                rights = raw_rights if isinstance(raw_rights, dict) else {}
                license_ = rights.get("license")
                status = rights.get("status")
                provenance = rights.get("provenance")
                source_meta["rights"] = {
                    "license": (
                        license_
                        if isinstance(license_, str) and license_
                        else "unknown"
                    ),
                    "provenance": (
                        provenance if isinstance(provenance, str) and provenance else ""
                    ),
                    "status": (
                        status
                        if status
                        in ("active", "disputed", "taken-down", "unmaintained")
                        else "active"
                    ),
                }
                if source_meta["rights"]["status"] == "taken-down":
                    # D6：已下架源不建客户端、不服务条目（get_entry /
                    # get_segment 随客户端缺失返回 None）；快照本地保留
                    # 备审计，隐藏逻辑在 catalog 侧（不删除）。
                    key = self._taken_down_key(source, repo_id)
                    if key:
                        self._taken_down_authorities.add(key)
                    log_warning(
                        f"[Federation] 源已下架，跳过: "
                        f"{source.get('label') or source_type} "
                        f"({redact_url(repo.url)})"
                    )
                    continue
                if source_type == "ott-instance":
                    authority = self._build_instance_client(
                        clients,
                        source,
                        # ADR-463：manifest 归一化后的 ipfs_cid（无声明时键不出现）。
                        ipfs_cid=manifest.get("ipfs_cid") or None,
                    )
                elif source_type == "ott-rule":
                    authority = self._build_rule_client(
                        clients, source, interpreter, repo_id
                    )
                elif source_type == "ott-script":
                    if repo.trust_state != "verified":
                        log_warning(
                            f"[Federation] 仓库未验证，跳过 L3 脚本: "
                            f"{redact_url(repo.url)}"
                        )
                        continue
                    authority = self._build_script_client(
                        clients,
                        source,
                        script_cache,
                        sandbox,
                    )
                elif source_type == "ott-bridge":
                    authority = self._build_bridge_client(
                        clients,
                        source,
                        self._shared_http_client(),
                    )
                if authority:
                    meta = {**repo_meta, **source_meta}
                    # 同 authority 冲突（跨 repo 同名等）：保留先构建者的归属，
                    # 避免后构建者覆盖导致分组键错乱（manifest 冲突场景降级）
                    self._authority_meta.setdefault(authority, meta)
        self._clients_cache = clients
        self._clients_cache_signature = self._clients_signature()
        return clients

    def _shared_http_client(self) -> httpx.Client:
        if self._shared_client is None:
            self._shared_client = httpx.Client(
                timeout=10.0, trust_env=False, follow_redirects=False
            )
        return self._shared_client

    def close(self) -> None:
        """关闭共享 HTTP client（幂等；从未创建时安全无操作）。"""
        if self._shared_client is not None:
            self._shared_client.close()
            self._shared_client = None

    def _clients_signature(self) -> tuple[object, ...]:
        signature: list[object] = []
        for repo in self._runtime_config.source_repos.repos:
            mtime = 0.0
            try:
                mtime = (
                    self._manifest_cache.cache_path(repo_cache_key(repo.url))
                    .stat()
                    .st_mtime
                )
            except OSError:
                pass
            # trust_state 必须入签名：仓库从 verified 降级为 pending（公钥轮换 /
            # revocations）时，即使 url/enabled/mtime 不变也要触发 clients 重建，
            # 否则旧 _ScriptClient（含 L3 脚本执行能力）会被继续复用。
            signature.append((repo.url, repo.enabled, repo.trust_state, mtime))
        signature.append(self._runtime_config.ott.scripts_enabled)
        return tuple(signature)

    def _blocked_content_hashes(self) -> set[str]:
        """屏蔽 content_hash 集（供 _finalize / get_entry / get_segment 共用）。

        薄壳：过滤纯实现见 ott_sdk.federation.blocked_content_hashes
        （Phase 3b-part31）；本方法只剩配置值读取。
        """
        return blocked_content_hashes(
            getattr(self._runtime_config, "blocked_content_hashes", None)
        )

    def _manifest_for(self, repo: SourceRepoEntry) -> dict | None:
        """本地内置订阅直读 manifest，远程订阅走缓存。"""
        if repo.url.startswith("file://"):
            return self._manifest_cache.load_local_manifest(repo)
        return self._manifest_cache.get_manifest(repo)

    def _script_cache_dir(self) -> Path:
        from ..config.app_paths import registry_cache_dir

        return registry_cache_dir() / "scripts"

    def _build_instance_client(
        self,
        clients: dict[str, _InstanceClient | _RuleClient | _ScriptClient],
        source: dict,
        ipfs_cid: str | None = None,
    ) -> str | None:
        authority = source.get("authority", "")
        endpoints = source.get("endpoints", [])
        if not authority or not endpoints:
            return None
        existing = clients.get(authority)
        if existing:
            if not isinstance(existing, _InstanceClient):
                return None  # authority 类型冲突，跳过
            # 合并纯实现见 ott_sdk.federation.merge_instance_endpoints
            # （Phase 3b-part37）；客户端构造与缓存读写仍在调用方。
            merged_endpoints, new_profiles = merge_instance_endpoints(
                existing._endpoints, endpoints
            )
            existing._endpoints[:] = merged_endpoints
            existing._profiles.update(new_profiles)
            return authority
        cache_dir = self._instance_cache_dir(authority)
        # ADR-749：实例缓存根不可写时不拖崩联邦刷新，无缓存运行。
        try:
            cache_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        except OSError:
            pass
        cache = OttCachedFetcher(
            config=self._runtime_config.ott,
            cache_dir=cache_dir,
            http_client=self._shared_http_client(),
            async_executor=self._async_executor,
            router=self._router,
            # ADR-667：全部实例共享 instances/ 总量配额（递归淘汰）。
            quota_root=cache_dir.parent,
        )
        clients[authority] = _InstanceClient(
            authority=authority,
            endpoints=endpoints,
            cache=cache,
            max_content_bytes=self._max_content_bytes,
            ipfs_cid=ipfs_cid,
        )
        return authority

    @staticmethod
    def _taken_down_key(source: dict, repo_id: str) -> str:
        """推导一条 taken-down 源的 authority 键（不建客户端）。

        命名口径与各 _build_*_client 一致（instance 用 authority、
        rule 用 rule:{repo_id}:{rule_id}、script/bridge 用 URL/endpoint
        指纹）；repository-ref 无 authority，返回 ""。
        """
        source_type = source.get("type")
        if source_type == "ott-instance":
            authority = source.get("authority", "")
            return authority if isinstance(authority, str) else ""
        if source_type == "ott-rule":
            rule_id = source.get("rule_id", "")
            return (
                rule_authority(repo_id, rule_id)
                if isinstance(rule_id, str) and rule_id
                else ""
            )
        if source_type == "ott-script":
            url = source.get("url", "")
            return _script_authority(url) if isinstance(url, str) and url else ""
        if source_type == "ott-bridge":
            endpoint = source.get("endpoint", "")
            return (
                _bridge_authority(endpoint)
                if isinstance(endpoint, str) and endpoint
                else ""
            )
        return ""

    @staticmethod
    def _build_rule_client(
        clients: dict[str, _InstanceClient | _RuleClient | _ScriptClient],
        source: dict,
        interpreter: OttRuleInterpreter,
        repo_id: str = "",
    ) -> str | None:
        rule_id = source.get("rule_id", "")
        rule = source.get("rule")
        if not rule_id or not isinstance(rule, dict):
            return None
        # 上游规范见 ott_sdk.federation.rule_authority
        # （rule:{repo_id}:{rule_id}，含 repo_id 命名空间，防跨 repo 冲突）
        authority = rule_authority(repo_id, rule_id)
        if authority in clients:
            return None  # 同名 rule 已存在
        clients[authority] = _RuleClient(
            rule_id=rule_id,
            rule=rule,
            interpreter=interpreter,
            authority=authority,
        )
        return authority

    @staticmethod
    def _build_script_client(
        clients: dict[str, _InstanceClient | _RuleClient | _ScriptClient],
        source: dict,
        script_cache: ScriptCache,
        sandbox: ScriptSandbox,
    ) -> str | None:
        url = source.get("url", "")
        if not url:
            return None
        label = source.get("label", "")
        # 用 URL 指纹作 authority key（避免重复下载同脚本，防跨脚本 entry_id 冲突）
        key = _script_authority(url)
        if key in clients:
            return None
        clients[key] = _ScriptClient(
            url=url,
            label=label,
            script_cache=script_cache,
            sandbox=sandbox,
            secret_names=_declared_script_secrets(source),
            network_allowlist=_declared_script_network(source),
            min_api_level=_declared_script_api_level(source),
            checksum=source.get("checksum", ""),
        )
        return key

    @staticmethod
    def _build_bridge_client(
        clients: dict[
            str, _InstanceClient | _RuleClient | _ScriptClient | _BridgeClient
        ],
        source: dict,
        http_client: httpx.Client,
    ) -> str | None:
        bridge_kind = source.get("bridge_kind", "")
        endpoint = source.get("endpoint", "")
        if not bridge_kind or not endpoint:
            return None
        label = source.get("label", "")
        # 用 endpoint 指纹作 authority key（防跨 bridge 源 entry_id 冲突）
        key = _bridge_authority(endpoint)
        if key in clients:
            return None
        clients[key] = _BridgeClient(
            bridge_kind=bridge_kind,
            endpoint=endpoint,
            label=label,
            http_client=http_client,
        )
        return key

    def _instance_cache_dir(self, authority: str) -> Path:
        """实例缓存目录：registry_cache_dir()/instances/<指纹后缀>。

        薄壳：指纹纯实现见 ott_sdk.federation.instance_cache_suffix
        （Phase 3b-part41）；目录拼接与 registry_cache_dir 读取
        仍在本方法。
        """
        from ..config.app_paths import registry_cache_dir

        return registry_cache_dir() / "instances" / instance_cache_suffix(authority)

    # ------------------------------------------------------------------
    # 公共查询接口
    # ------------------------------------------------------------------

    def list_authorities(self) -> list[str]:
        """当前全部已启用源的 authority（按构建顺序）。

        taken-down 的源不在其中（不建客户端、不服务）。
        """
        return list(self._build_clients().keys())

    def taken_down_authorities(self) -> set[str]:
        """当前 manifest 中被标记 taken-down 的源 authority 集。

        供 catalog 隐藏其已落盘快照（保留本地备审计，不删除）。
        同 authority 跨仓冲突时活跃源优先：已有活跃客户端的
        authority 不计入（该源仍在另一订阅下正常服务）。
        """
        self._build_clients()
        return set(self._taken_down_authorities) - set(self._clients_cache or {})

    def materialize(self, authority: str) -> list[dict] | None:
        """物化单个源：直连抓取 / 执行一次，返回装饰后的条目。

        无缓存、无 TTL（ADR-016 阶段 B1：条目只在快照层持久化，"何时该抓"
        只由 SnapshotCatalogService 按 RefreshPolicy 决定）。返回 None 表示
        源不可用（未知 authority / 网络不可达 / 执行失败），区别于"成功但 0 条"。
        """
        clients = self._build_clients()
        client = clients.get(authority)
        if client is None:
            return None
        log_info(f"[Federation] materialize {authority} ({type(client).__name__})")
        try:
            entries = client.list_entries()
        except Exception as e:
            log_warning(f"[Federation] materialize 异常 {authority}: {e}")
            return None
        if entries is None:
            # client 契约：None = 源不可用（异常已被 client 内部捕获）
            return None
        if not entries:
            return []
        self._decorate_with_repo_meta(client, authority, entries)
        return self._finalize(entries)

    def refresh_source(self, authority: str) -> list[dict]:
        """单源物化（兼容入口）：同 materialize，并更新 last_list_ok/failed。

        薄壳：分类与聚合纯实现见 ott_sdk.federation.aggregate_materialized
        （Phase 3b-part38）；本方法只剩 materialize 调用与结果记账。
        单源时聚合结果即 materialize 的条目（None 时为空列表）。
        """
        ok, failed, entries = aggregate_materialized(
            [(authority, self.materialize(authority))]
        )
        self._last_list_ok, self._last_list_failed = ok, failed
        return entries

    def list_all_entries(self) -> list[dict]:
        """物化全部源并聚合（无 catalog 装配时的兜底路径）。

        每次调用后更新 ``last_list_ok`` / ``last_list_failed``。

        薄壳：分类与聚合纯实现见 ott_sdk.federation.aggregate_materialized
        （Phase 3b-part38）；本方法只剩逐源 materialize 调用、聚合后
        的 _finalize 与结果记账。
        """
        ok, failed, all_entries = aggregate_materialized(
            (authority, self.materialize(authority))
            for authority in self.list_authorities()
        )
        self._last_list_ok, self._last_list_failed = ok, failed
        return self._finalize(all_entries)

    @staticmethod
    def _decorate_entries(client: object, authority: str, entries: list[dict]) -> None:
        """为单个 client 产出的条目补 authority / _source_type（原地修改）。

        薄壳：纯实现见 ott_sdk.federation.decorate_entries
        （Phase 3b-part27）；_repo_* 归属字段由实例包装
        （_decorate_with_repo_meta）注入，本方法保持纯静态。
        """
        decorate_entries(entries, authority, _SOURCE_TYPE_OF_CLIENT.get(type(client)))

    def _decorate_with_repo_meta(
        self, client: object, authority: str, entries: list[dict]
    ) -> None:
        """_decorate_entries + 注入所属订阅源/源元信息（动态分组键，不硬编码）。

        薄壳：归属注入纯实现见 ott_sdk.federation.apply_repo_meta
        （Phase 3b-part28）；本方法只剩 _decorate_entries 转发与
        _authority_meta 读取。注入 _repo_*（订阅源级归属：分组标识/
        管理/上限）与 _source_label（源级显示名，manifest source.label
        声明；UI 按 authority 分组展示）。
        """
        self._decorate_entries(client, authority, entries)
        apply_repo_meta(entries, self._authority_meta.get(authority, {}))

    def authorities_of_repo(self, repo_id: str) -> list[str]:
        """该订阅源（repo_id）下的全部 authority（供 repo 级刷新/清理快照）。

        薄壳：过滤纯实现见 ott_sdk.federation.authorities_of_repo
        （Phase 3b-part30）；本方法只剩客户端构建与快照传入。
        """
        self._build_clients()
        return _sdk_authorities_of_repo(self._authority_meta, repo_id)

    def authority_repo_urls(self) -> dict[str, str]:
        """authority → 所属订阅 url（只含当前已启用、已成功解析的源）。

        薄壳：映射纯实现见 ott_sdk.federation.authority_repo_urls
        （Phase 3b-part30）；本方法只剩客户端构建与快照传入。
        """
        self._build_clients()
        return _sdk_authority_repo_urls(self._authority_meta)

    def repo_id_of_url(self, url: str) -> str:
        """订阅 url → repo_id（删除订阅时定位其快照归属）。

        薄壳：反查纯实现见 ott_sdk.federation.repo_id_of_url
        （Phase 3b-part30）；本方法只剩客户端构建与快照传入。
        """
        self._build_clients()
        return _sdk_repo_id_of_url(self._authority_meta, url)

    def _finalize(self, entries: list[dict]) -> list[dict]:
        """去重 + 屏蔽 content_hash 过滤（list_all_entries / refresh_source 共用）。

        薄壳：纯实现见 ott_sdk.federation.finalize_entries
        （Phase 3b-part27）；本方法只剩屏蔽集读取。
        """
        return finalize_entries(entries, self._blocked_content_hashes())

    def get_entry(self, authority: str, entry_id: str) -> dict | None:
        clients = self._build_clients()
        client = clients.get(authority)
        if client is None:
            return None
        detail = client.get_entry(entry_id)
        if detail is None:
            return None
        # 屏蔽判定纯实现见 ott_sdk.federation.is_blocked_detail
        # （Phase 3b-part39）；屏蔽集读取仍在本方法。
        if is_blocked_detail(detail, self._blocked_content_hashes()):
            return None
        return detail

    def get_segment(
        self,
        authority: str,
        entry_id: str,
        revision_id: str,
        segment_index: int,
        segment_size: int = DEFAULT_STATIC_SEGMENT_SIZE,
    ) -> dict | None:
        clients = self._build_clients()
        client = clients.get(authority)
        if client is None:
            return None
        seg = client.get_segment(entry_id, revision_id, segment_index, segment_size)
        if seg is None:
            return None
        # 对齐 get_entry：content_hash 在屏蔽清单 → 视为不存在；
        # 屏蔽判定纯实现见 ott_sdk.federation.is_blocked_detail
        # （Phase 3b-part39），屏蔽集读取仍在本方法。
        if is_blocked_detail(seg, self._blocked_content_hashes()):
            return None
        return seg

    def preview_manifest(self, url: str) -> dict:
        """拉取并预览一个 manifest（不加入订阅）。

        供「添加订阅」弹窗识别 repository / directory：directory 返回
        repository-ref 列表供用户显式选择添加；失败返回带 error 的摘要。
        """
        url = (url or "").strip().rstrip("/")
        if not url:
            return {"url": "", "error": "地址不能为空"}
        try:
            repo = SourceRepoEntry(url=url, enabled=True)
            manifest = self._manifest_for(repo)
        except Exception as e:
            log_warning(f"[Federation] 预览 manifest 失败 {redact_url(url)}: {e}")
            manifest = None
        if manifest is None:
            return {"url": url, "error": "加载失败（网络不可达、校验失败或 URL 非法）"}
        # repository-ref 摘要提取与预览摘要组装纯实现见
        # ott_sdk.federation.preview_repository_refs（Phase 3b-part32）
        # 与 .preview_manifest_summary（Phase 3b-part33），本方法
        # 只剩 URL 清洗与 manifest 拉取。
        refs = preview_repository_refs(manifest)
        return preview_manifest_summary(manifest, url, refs)

    def list_repos(self) -> list[dict]:
        """返回订阅及其 manifest 摘要（供 UI 订阅管理使用）。

        disabled 订阅不拉取 manifest（零网络），仅用本地 repo 元数据
        标注 enabled=false。
        """
        result: list[dict] = []
        for repo in self._runtime_config.source_repos.repos:
            if not repo.url:
                continue
            # 摘要组装纯实现见 ott_sdk.federation.repo_summary
            # （Phase 3b-part34），本方法只剩订阅遍历、空 url 跳过与
            # manifest 拉取（disabled 订阅零网络，不拉取 manifest）。
            manifest = self._manifest_for(repo) if repo.enabled else None
            result.append(
                repo_summary(
                    repo.url,
                    repo.enabled,
                    repo.trust_state,
                    repo.added_at,
                    manifest,
                    pinned_ref=repo.pinned_ref,
                )
            )
        return result
