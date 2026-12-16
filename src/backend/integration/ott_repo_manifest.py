"""OTT Repo manifest fetch + cache（控制面）。

复用 ott_cached_fetcher.py 的五层决策树模式：
    cache hit → fresh → return
    cache hit → stale → return cached + 后台刷新
    cache miss → fetch → write cache → return
    网络成功 → 原子写
    离线兜底 → 返回缓存（无视 TTL）

缓存键按 repo URL 派生（sha256 前 16 hex），TTL 取自订阅的
refresh_ttl_seconds。后台刷新走 AsyncExecutor + InflightKeys 在途去重（ADR-675）。
"""

from __future__ import annotations

import json
import os
import time
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING

import httpx

from ..config.runtime_config import RuntimeConfig, SourceRepoEntry
from ..utils.atomic_write import atomic_write_text
from ..utils.cache_quota import (
    FETCHER_CACHE_MAX_BYTES,
    FETCHER_CACHE_MAX_FILES,
    maybe_prune_cache,
)
from ..utils.file_read import open_regular_file, read_text_limited
from ..utils.inflight import InflightKeys
from ..utils.http_body import fetch_limited
from ..utils.safe_json import bounded_json_load, bounded_json_loads
from ..utils.logger import log_info, log_warning
from .ott_normalization import (
    ipfs_gateway_urls,
    ipfs_path_from_github_url,
    local_path_from_file_uri,
    redact_url,
    to_jsdelivr_url,
)

if TYPE_CHECKING:
    from ..ports.async_executor import AsyncExecutor
    from .smart_router import SmartRouteSelector


from ..ott_sdk.cache_expiry import is_cache_expired, manifest_expired
from ..ott_sdk.manifest import (
    _normalize_snapshot_hash,
    manifest_hash,
    repo_cache_key,
    validate_repo_manifest,
    verify_manifest_signature,
)
from ..ott_sdk.pinning import effective_manifest_url
from ..ott_sdk.trust import decide_manifest_trust

__all__ = [
    "RepoManifestCache",
    "_normalize_snapshot_hash",
    "manifest_hash",
    "repo_cache_key",
    "validate_repo_manifest",
    "verify_manifest_signature",
]

# ADR-663：远程 / 本地 manifest 体量上限（大仓余量，防全量进内存）。
_MANIFEST_MAX_BYTES = 8 * 1024 * 1024


class RepoManifestCache:
    """OTT Repo manifest 拉取与缓存组件。

    每个订阅 URL 独立缓存，TTL 取自订阅设置。
    """

    def __init__(
        self,
        cache_dir: Path,
        http_client: httpx.Client,
        async_executor: "AsyncExecutor | None",
        runtime_config: "RuntimeConfig | None" = None,
        router: "SmartRouteSelector | None" = None,
    ) -> None:
        self._cache_dir = cache_dir
        # ADR-749：缓存根不可写不得拖崩启动——构造期不建目录
        # 也无妨，写缓存路径自带 mkdir+OSError 降级（无缓存
        # 运行，manifest 每次现拉）。
        try:
            self._cache_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        except OSError:
            pass
        self._client = http_client
        self._async_executor = async_executor
        self._runtime_config = runtime_config
        # 智能路由：None = 保持固定 failover（主 → jsDelivr/mirrors），兼容旧调用
        self._router = router
        # ADR-675：在途集合单点去重（旧 dict[Lock] 的 release/pop
        # 两步非原子，可被交错击穿成同 key 双刷新）
        self._refresh_inflight = InflightKeys()

    def get_manifest(self, repo: SourceRepoEntry) -> dict | None:
        """获取 manifest：fresh 命中直接返回；stale 命中返回缓存并触发后台刷新。

        D2 钉扎（ADR-416）：拉取地址与缓存键均按钉扎后的 effective URL
        派生——同一订阅的不同钉扎各占一个缓存槽，互不污染；钉扎的
        回滚参照只看本钉扎槽的缓存（见 _snapshot_reference_hash）。
        """
        if not repo.url:
            return None
        cache_key = repo_cache_key(self._effective_url(repo))
        cached = self._read_validated_cache(cache_key)
        if cached is not None:
            # TTL 过期或 manifest 自身 expires_at 过期（TUF-lite）都算 stale：
            # 返回缓存 + 后台刷新（stale-while-revalidate，不硬失败）。
            if not self._is_expired(
                cache_key, repo.refresh_ttl_seconds
            ) and not self._manifest_expired(cached):
                return cached
            self._maybe_refresh(cache_key, repo)
            return cached

        return self._fetch_and_cache(cache_key, repo)

    def load_local_manifest(self, repo: SourceRepoEntry) -> dict | None:
        """file:// 订阅直接读取本地 manifest，绕过缓存（本地文件即最新源）。"""
        if not repo.url.startswith("file://"):
            return self.get_manifest(repo)
        data = self._fetch_local_manifest(repo.url)
        if data is None:
            return None
        return validate_repo_manifest(data)

    def refresh_manifest(self, repo: SourceRepoEntry) -> dict | None:
        """强制刷新 manifest（忽略缓存）。"""
        if not repo.url:
            return None
        cache_key = repo_cache_key(self._effective_url(repo))
        return self._fetch_and_cache(cache_key, repo)

    @staticmethod
    def _effective_url(repo: SourceRepoEntry) -> str:
        """订阅实际拉取的 manifest URL（钉扎后地址，否则原地址）。"""
        return effective_manifest_url(repo.url, repo.pinned_ref)

    @staticmethod
    def _effective_etag(repo: SourceRepoEntry) -> str:
        """条件请求用的 etag：钉扎时 etag 属于旧地址的响应，不得复用。"""
        return "" if repo.pinned_ref else repo.etag

    def _fetch_and_cache(self, cache_key: str, repo: SourceRepoEntry) -> dict | None:
        data, etag = self._fetch_manifest_with_mirrors(repo, cache_key)
        if data is None:
            # 网络失败：离线兜底返回缓存（无视 TTL）
            return self._read_validated_cache(cache_key)
        _, served = self._accept_manifest(cache_key, repo, data, etag)
        return served

    def _accept_manifest(
        self, cache_key: str, repo: SourceRepoEntry, data: dict, etag: str
    ) -> tuple[bool, dict | None]:
        """校验 + TUF-lite 检查 + 先验签后落盘 + 撤销/信任更新。

        ADR-011 Phase 2.7/3.6 语义（链式 snapshot 设计）：
        - 校验失败 / expires_at 过期 / snapshot_hash 回滚 → 拒绝新 manifest，
          回退旧缓存（服务 stale），不替换缓存；
        - 先验签后落盘：签名 failed、首次有效签名（待 UI 确认）、公钥变更
          （待重新确认）、key 级撤销、pending 粘性 → 拒绝替换缓存，回退旧
          缓存（TOFU 未确认的内容不服务，订阅即信任边界）；
        - 只有被接受且签名验证通过的 manifest 才应用 revocations（撤销清单
          仅来自签名生效的 manifest，防伪造屏蔽投毒）；无签名 manifest
          （unverified）接受但不应用 revocations；
        - 验签与 snapshot 链参照均以网络原始 dict 为口径：canonical 字节必须
          与生产方签名/快照链一致（归一化重构会改变字节导致验签必失败），
          缓存存储原始内容，读取时再归一化；
        - last_snapshot_hash 恒记录最近一次被接受 manifest 的原始 hash。

        Returns:
            (True, new_manifest)  新 manifest 已接受；
            (False, served)      被拒绝，served 为回退的旧缓存（可为 None）。
        """
        validated = validate_repo_manifest(data)
        if validated is None:
            log_warning(f"[RepoManifest] manifest 校验失败: {redact_url(repo.url)}")
            return False, self._read_validated_cache(cache_key)
        if self._manifest_expired(validated):
            # 过期内容不得作为 fresh 使用：保留旧缓存
            log_warning(
                f"[RepoManifest] manifest 已过期(expires_at)，保留旧缓存: "
                f"{redact_url(repo.url)}"
            )
            return False, self._read_validated_cache(cache_key)
        if self._check_snapshot_rollback(cache_key, repo, validated):
            log_warning(
                f"[RepoManifest] snapshot 回滚检测，拒绝替换缓存: "
                f"{redact_url(repo.url)}"
            )
            return False, self._read_validated_cache(cache_key)
        # 先验签后落盘：信任判定未达接受条件一律拒绝替换缓存（服务旧缓存）
        trust_result = self._verify_trust(data, repo)
        if trust_result not in ("verified", "unverified"):
            log_warning(
                f"[RepoManifest] 信任判定 {trust_result}，拒绝替换缓存: "
                f"{redact_url(repo.url)}"
            )
            return False, self._read_validated_cache(cache_key)
        # 接受：缓存网络原始内容（字节口径与生产方一致），推进链参照。
        # D2 钉扎：钉扎槽的 etag / 快照参照属于钉扎地址，不写入订阅的
        # 全局字段（否则解钉后 etag 误发给原地址、快照链串槽）。
        self._write_cache(cache_key, data)
        if self._runtime_config is not None and not repo.pinned_ref:
            self._runtime_config.update_source_repo_refresh(
                repo.url,
                etag=etag,
                last_snapshot_hash=manifest_hash(data),
            )
        if trust_result == "verified":
            self._apply_revocations(validated)
        return True, validated

    def _fetch_manifest_with_mirrors(
        self, repo: SourceRepoEntry, cache_key: str
    ) -> tuple[dict | None, str]:
        effective_url = self._effective_url(repo)
        effective_etag = self._effective_etag(repo)
        if self._router is not None:
            return self._fetch_manifest_routed(repo, cache_key)
        data, etag = self._fetch_manifest(effective_url, cache_key, effective_etag)
        if data is not None:
            return data, etag
        cached = self._read_validated_cache(cache_key)
        if not cached:
            # 首次拉取失败（无缓存可镜像）：尝试 jsDelivr CDN 降级，
            # 兜底 GitHub raw 直连超时（2026-08-13 实测）。钉扎地址的
            # jsDelivr 映射自带钉扎 ref（cdn.jsdelivr.net/gh/...@ref/...）。
            fallback = to_jsdelivr_url(effective_url)
            if fallback:
                data, etag = self._fetch_manifest(fallback, cache_key, effective_etag)
                if data is not None:
                    log_info(
                        f"[RepoManifest] 主地址失败，jsDelivr CDN 命中: "
                        f"{redact_url(fallback)}"
                    )
                    return data, etag
            # ADR-464：首次拉取的最后降级——订阅携带的注册表 CID（订阅时
            # 从注册表 hub 带进客户端；无 CID 时不碰网关）。仓内路径由
            # effective URL 派生，网关永远在最后。
            return self._try_ipfs_gateways(
                repo, cache_key, effective_url, effective_etag, repo.ipfs_cid
            )
        for mirror in cached.get("mirrors", []):
            if not isinstance(mirror, dict):
                continue
            url = str(mirror.get("url") or "")
            if (
                not url.startswith(("http://", "https://"))
                or url == repo.url
                or url == effective_url
            ):
                continue
            data, etag = self._fetch_manifest(url, cache_key, effective_etag)
            if data is not None:
                log_info(f"[RepoManifest] 主地址失败，镜像命中: {redact_url(url)}")
                return data, etag
        # ADR-463/464：IPFS 网关最后降级——CID 优先用已缓存 manifest 声明
        # 的（最新鲜，与该 manifest 内容同一棵树）；manifest 未声明时退
        # 到订阅携带的注册表 CID。仓内路径由 effective URL 派生。
        cached_cid = (cached.get("ipfs_cid") or "") or repo.ipfs_cid
        return self._try_ipfs_gateways(
            repo, cache_key, effective_url, effective_etag, cached_cid
        )

    def _try_ipfs_gateways(
        self,
        repo: SourceRepoEntry,
        cache_key: str,
        effective_url: str,
        effective_etag: str,
        cid: str,
    ) -> tuple[dict | None, str]:
        """按网关顺序逐个尝试 IPFS 拉取（ADR-463/464 共用）。

        ``cid`` 为空或仓内路径不可派生（非 GitHub 形 URL）时不发任何请求，
        返回 ``(None, "")``。首个成功即止。
        """
        if not cid:
            return None, ""
        path = ipfs_path_from_github_url(effective_url)
        if path is None:
            return None, ""
        for gateway_url in ipfs_gateway_urls(cid, path):
            if gateway_url in (repo.url, effective_url):
                continue
            data, etag = self._fetch_manifest(gateway_url, cache_key, effective_etag)
            if data is not None:
                log_info(
                    "[RepoManifest] 主地址失败，IPFS 网关命中: "
                    f"{redact_url(gateway_url)}"
                )
                return data, etag
        return None, ""

    def _fetch_manifest_routed(
        self, repo: SourceRepoEntry, cache_key: str
    ) -> tuple[dict | None, str]:
        """智能路由版 manifest 拉取：候选 = 原始 + jsDelivr + 已缓存镜像 +
        IPFS 网关（已缓存 manifest 声明 ipfs_cid，或订阅携带的注册表 CID），
        按实时延迟/连通性排序逐个尝试（记录回写统计）。file:// 直读本地。
        钉扎时候选以钉扎后的 effective URL 派生。"""
        if repo.url.startswith("file://"):
            return self._fetch_manifest(repo.url, cache_key, repo.etag)
        effective_url = self._effective_url(repo)
        effective_etag = self._effective_etag(repo)
        cached = self._read_validated_cache(cache_key)
        mirrors: list[str] = []
        if cached:
            for mirror in cached.get("mirrors", []):
                if not isinstance(mirror, dict):
                    continue
                url = str(mirror.get("url") or "")
                if url.startswith(("http://", "https://")) and url != repo.url:
                    mirrors.append(url)
        candidates = self._router.ordered_candidates(
            effective_url,
            mirrors=mirrors or None,
            # ADR-463/464：CID 优先用已缓存 manifest 声明的；首次拉取
            # （尚无缓存）或 manifest 未声明时退到订阅携带的注册表 CID。
            ipfs_cid=(cached.get("ipfs_cid") if cached else None)
            or repo.ipfs_cid
            or None,
        )
        for url in candidates:
            t0 = time.monotonic()
            data, etag = self._fetch_manifest(url, cache_key, effective_etag)
            self._router.record(url, ok=data is not None, latency=time.monotonic() - t0)
            if data is not None:
                log_info(
                    f"[RepoManifest] 智能路由命中: {redact_url(url)}"
                    + (
                        f"（主地址 {redact_url(effective_url)}）"
                        if url != effective_url
                        else ""
                    )
                )
                return data, etag
        return None, ""

    def _fetch_manifest(
        self, url: str, cache_key: str = "", etag: str = ""
    ) -> tuple[dict | None, str]:
        # 支持 file:// 协议读取本地文件（内置 fallback manifest）
        if url.startswith("file://"):
            return self._fetch_local_manifest(url), ""
        headers = {"If-None-Match": etag} if etag else {}
        try:
            # ADR-663：manifest 流式上限 8 MiB（大仓余量），超限按
            # 解析失败吸收（ResponseTooLargeError 是 ValueError）。
            response = fetch_limited(
                self._client, "GET", url, _MANIFEST_MAX_BYTES, headers=headers
            )
            if response.status_code == 304:
                if cache_key:
                    self._touch_cache(cache_key)
                    return self._read_cache(cache_key), ""
                return None, ""
            response.raise_for_status()
            data = bounded_json_loads(response.content)
        except httpx.HTTPError as e:
            log_warning(f"[RepoManifest] HTTP 请求失败: {redact_url(url)} — {e}")
            return None, ""
        except (ValueError, TypeError, OSError) as e:
            log_warning(f"[RepoManifest] 响应解析失败: {redact_url(url)} — {e}")
            return None, ""
        return (data if isinstance(data, dict) else None), str(
            response.headers.get("etag", "")
        )

    @staticmethod
    def _fetch_local_manifest(url: str) -> dict | None:
        """从 file:// URL 读取本地 manifest。"""
        try:
            path = local_path_from_file_uri(url)
            if not path.exists():
                log_warning(f"[RepoManifest] 本地文件不存在: {path}")
                return None
            if path.stat().st_size > _MANIFEST_MAX_BYTES:
                log_warning(f"[RepoManifest] 本地 manifest 超限: {redact_url(url)}")
                return None
            data = bounded_json_loads(read_text_limited(path, _MANIFEST_MAX_BYTES))
        except (OSError, ValueError, TypeError) as e:
            log_warning(f"[RepoManifest] 本地文件读取失败: {redact_url(url)} — {e}")
            return None
        if not isinstance(data, dict):
            return None
        # 替换内置路径占位符 __BUILTIN_DIR__
        return RepoManifestCache._resolve_builtin_paths(data, path.parent)

    @staticmethod
    def _resolve_builtin_paths(data: dict, base_dir: Path) -> dict:
        """将 manifest 中的 __BUILTIN_DIR__ 占位符替换为实际路径。"""
        import copy

        result = copy.deepcopy(data)
        str_data = json.dumps(result)
        if "__BUILTIN_DIR__" in str_data:
            replacement = base_dir.as_posix()
            if not replacement.startswith("/"):
                replacement = "/" + replacement
            str_data = str_data.replace("__BUILTIN_DIR__", replacement)
            return bounded_json_loads(str_data)
        return result

    def _maybe_refresh(self, cache_key: str, repo: SourceRepoEntry) -> None:
        lock = self._acquire_refresh_lock(cache_key)
        if lock is None:
            return

        def refresh() -> None:
            try:
                data, etag = self._fetch_manifest_with_mirrors(repo, cache_key)
                if data is not None:
                    accepted, _ = self._accept_manifest(cache_key, repo, data, etag)
                    if accepted:
                        log_info(f"[RepoManifest] 后台刷新成功: {redact_url(repo.url)}")
                    else:
                        log_warning(
                            f"[RepoManifest] 后台刷新被拒(校验/过期/回滚/信任待确认)，"
                            f"保留旧缓存: {redact_url(repo.url)}"
                        )
                else:
                    log_warning(
                        f"[RepoManifest] 后台刷新网络失败: {redact_url(repo.url)}"
                    )
            finally:
                self._release_refresh_lock(cache_key, lock)

        self._submit_refresh(refresh, cache_key)

    def _submit_refresh(self, refresh: Callable[[], None], cache_key: str) -> None:
        if self._async_executor is None:
            self._refresh_inflight.release(cache_key)
            return
        try:
            self._async_executor.submit(refresh)
        except Exception:
            # ADR-675：submit 失败必须摘除在途登记，否则该 key
            # 本会话永不再刷新；异常不穿透到 stale 缓存读路径
            # （调用方本应拿到旧值），只留痕。
            self._refresh_inflight.release(cache_key)
            log_warning(f"后台刷新提交失败: {cache_key}")

    def _acquire_refresh_lock(self, cache_key: str) -> object | None:
        if self._async_executor is None:
            return None
        if not self._refresh_inflight.try_acquire(cache_key):
            return None
        return object()  # 在途登记令牌（真相在 InflightKeys 集合里）

    def _release_refresh_lock(self, cache_key: str, lock: object) -> None:
        self._refresh_inflight.release(cache_key)

    def cache_path(self, cache_key: str) -> Path:
        return self._cache_dir / f"{cache_key}.json"

    def _read_cache(self, cache_key: str) -> dict | None:
        path = self.cache_path(cache_key)
        try:
            if not path.exists():
                return None
            with open_regular_file(path, encoding="utf-8") as f:
                data = bounded_json_load(f)
        except (OSError, json.JSONDecodeError):
            return None
        return data if isinstance(data, dict) else None

    def _read_validated_cache(self, cache_key: str) -> dict | None:
        """读缓存并归一化；校验失败视为无缓存（返回 None）。

        缓存存储网络原始内容（与生产方签名/快照链口径一致），所有对外
        消费点必须经此归一化后再使用。
        """
        cached = self._read_cache(cache_key)
        if cached is None:
            return None
        return validate_repo_manifest(cached)

    def _write_cache(self, cache_key: str, data: dict) -> None:
        path = self.cache_path(cache_key)
        try:
            path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            atomic_write_text(
                path, json.dumps(data, ensure_ascii=False, indent=2), mode=0o600
            )
        except OSError:
            return
        # ADR-667：退订/换源留下的旧 manifest 键靠总量配额淘汰；
        # 防回滚参照已持久化在订阅条目，淘汰缓存只触发重抓。
        maybe_prune_cache(
            self._cache_dir,
            suffixes={".json"},
            max_bytes=FETCHER_CACHE_MAX_BYTES,
            max_files=FETCHER_CACHE_MAX_FILES,
            protect=path,
        )

    def _touch_cache(self, cache_key: str) -> None:
        path = self.cache_path(cache_key)
        try:
            if path.exists():
                now = time.time()
                os.utime(path, (now, now))
        except OSError:
            pass

    def _is_expired(self, cache_key: str, ttl_seconds: int) -> bool:
        path = self.cache_path(cache_key)
        try:
            if not path.exists():
                return True
            mtime = path.stat().st_mtime
        except OSError:
            return True
        # TTL 过期判定已抽至 ott_sdk.cache_expiry（Phase 3b-part48）：
        # 本方法只剩缓存文件缺失 / stat 失败时视为过期的磁盘兜底。
        return is_cache_expired(mtime, time.time(), ttl_seconds)

    @staticmethod
    def _manifest_expired(manifest: dict) -> bool:
        """TUF-lite（ADR-011 Phase 3.6）：manifest 自身 expires_at 是否已过。

        判定已抽至 ott_sdk.cache_expiry.manifest_expired
        （Phase 3b-part48）：缺失 → 无过期、解析失败 → 无过期、
        无时区按 UTC 解释、恰到期不算过期；本方法只剩薄壳。
        """
        return manifest_expired(manifest, datetime.now(timezone.utc))

    def _check_snapshot_rollback(
        self, cache_key: str, repo: SourceRepoEntry, incoming: dict
    ) -> bool:
        """TUF-lite 防回滚检查：incoming.snapshot_hash 必须等于当前已接受
        manifest 的 hash（链式设计）。

        返回 True = 回滚检测（调用方拒绝替换缓存）。任一缺失（incoming 无
        snapshot_hash，或尚无参照 = 首次拉取）→ 不检查（可选语义）。
        """
        incoming_hash = str(incoming.get("snapshot_hash") or "").strip()
        if not incoming_hash:
            return False
        reference = self._snapshot_reference_hash(cache_key, repo)
        if not reference:
            return False
        return _normalize_snapshot_hash(incoming_hash) != _normalize_snapshot_hash(
            reference
        )

    def _snapshot_reference_hash(self, cache_key: str, repo: SourceRepoEntry) -> str:
        """当前已接受 manifest 的 hash（防回滚参照）。

        优先 repo.last_snapshot_hash（持久化，跨缓存清空存活）；为空且缓存
        存在时从缓存回填计算（升级兼容：老缓存无该字段）。两者皆空 → 无参照。
        D2 钉扎：钉扎槽的链参照只看本钉扎槽的缓存——全局
        last_snapshot_hash 属于未钉扎地址，钉扎后沿用它会把“钉回旧
        tag”误判为回滚；钉扎时 _accept_manifest 也不写该字段。
        """
        if repo.pinned_ref:
            cached = self._read_cache(cache_key)
            if cached is not None:
                return manifest_hash(cached)
            return ""
        if repo.last_snapshot_hash:
            return repo.last_snapshot_hash
        cached = self._read_cache(cache_key)
        if cached is not None:
            return manifest_hash(cached)
        return ""

    def _apply_revocations(self, manifest: dict) -> None:
        """ADR-011 Phase 2.7：把 manifest revocations[] 的 content_hash
        并入本地屏蔽清单（add_blocked_content_hash 去重 + 持久化）。"""
        if self._runtime_config is None:
            return
        for entry in manifest.get("revocations", []):
            if isinstance(entry, dict):
                ch = entry.get("content_hash")
                if isinstance(ch, str) and ch:
                    self._runtime_config.add_blocked_content_hash(ch)

    @staticmethod
    def _manifest_revokes_pubkey(manifest: dict, pubkey: str) -> bool:
        """ADR-011 Phase 2.7：manifest 是否声明撤销自身公钥（key 级撤销）。

        单公钥模型：revocations[] 中 pubkey 与 manifest 自身 trust.pubkey
        相等即视为"该 key 不再可信" → 信任降级，等待用户重新确认。
        """
        if not pubkey:
            return False
        for entry in manifest.get("revocations", []):
            if isinstance(entry, dict) and entry.get("pubkey") == pubkey:
                return True
        return False

    def clear_cache(self, url: str | None = None, pinned_ref: str = "") -> None:
        """清除缓存。url 为 None 全部清除，否则只清除指定 repo。

        钉扎订阅的缓存键按钉扎后地址派生：传 pinned_ref 时连同钉扎槽
        一并清除（删除订阅时 adapter 负责传入当前钉扎值）。
        """
        import shutil

        try:
            if url is None:
                if self._cache_dir.exists():
                    shutil.rmtree(self._cache_dir)
                    self._cache_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
            else:
                keys = {repo_cache_key(url)}
                if pinned_ref:
                    keys.add(repo_cache_key(effective_manifest_url(url, pinned_ref)))
                for key in keys:
                    path = self.cache_path(key)
                    if path.exists():
                        path.unlink()
        except OSError:
            log_warning("[RepoManifest] 清除缓存失败")

    def _verify_trust(self, manifest: dict, repo: SourceRepoEntry) -> str:
        """校验 manifest 签名并更新 repo.trust_state（TOFU），返回信任判定。

        ADR-011 决策 12：TOFU 首次信任必须 UI 显式确认。签名有效但
        未固定公钥（首次）或公钥发生变更时，进入 pending 状态等待用户
        确认/拒绝，不再自动 verified；pending 在刷新间保持粘性。

        manifest 必须是网络原始 dict（未归一化）——签名 canonical 以
        生产方签发的原始字节为准，归一化重构会改变字节导致误判。

        返回判定（_accept_manifest 据此决定是否替换缓存）：
        - "verified"：签名有效且固定公钥匹配（已确认）
        - "unverified"：无签名信息（老仓库兼容，接受但不应用 revocations）
        - "pending_new_key" / "pending_changed_key" / "pending_revoked" /
          "pending"：待用户确认（一律拒绝替换缓存）
        - "failed"：签名无效或校验异常（拒绝替换缓存）
        """
        if self._runtime_config is None:
            return "unverified"
        trust = manifest.get("trust") or {}
        signature = trust.get("signature", "")
        pubkey = trust.get("pubkey", "")

        # 转移决策委托 ott_sdk.trust（Phase 3b-part2）；本方法只剩
        # 验签、撤销检查、持久化与日志薄壳，分支顺序与原实现一致。
        has_signature = bool(signature and pubkey)
        signature_valid = False
        if has_signature:
            try:
                signature_valid = self._verify_ed25519_signature(
                    manifest, pubkey, signature
                )
            except Exception as e:
                log_warning(
                    f"[RepoManifest] 签名校验异常: {redact_url(repo.url)} — {e}"
                )
        # ADR-011 Phase 2.7：manifest 声明撤销自身公钥 → 信任降级 pending，
        # 用户重新确认/拒绝（决策 12）。签名仍须有效：撤销声明是已签名内容
        # 的一部分，防伪造降级攻击。固定公钥保留，仓库停发撤销声明后下一轮
        # 刷新即恢复正常；key 实际轮换时走 pin 变更路径。
        pubkey_revoked = bool(
            has_signature
            and signature_valid
            and self._manifest_revokes_pubkey(manifest, pubkey)
        )
        decision = decide_manifest_trust(
            current_state=repo.trust_state,
            pinned_pubkey=repo.pinned_pubkey,
            has_signature=has_signature,
            signature_valid=signature_valid,
            pubkey=pubkey,
            pubkey_revoked=pubkey_revoked,
        )
        if decision.changed:
            # 固定公钥变化时才传 pinned_pubkey（无签名/失败/已验证时
            # 原实现不传 pin，固定值原样保留）；pending 粘性时
            # changed=False，本分支不执行、不写盘。
            if decision.next_pinned_pubkey != repo.pinned_pubkey:
                self._runtime_config.set_source_repo_trust(
                    repo.url,
                    decision.next_state,
                    pinned_pubkey=decision.next_pinned_pubkey,
                )
            else:
                self._runtime_config.set_source_repo_trust(
                    repo.url, decision.next_state
                )
        if decision.verdict == "pending_revoked":
            log_warning(
                f"[RepoManifest] 仓库公钥被自身撤销，信任降级待确认: "
                f"{redact_url(repo.url)}"
            )
        elif decision.verdict == "pending_new_key":
            log_info(f"[RepoManifest] 首次有效签名，待用户确认: {redact_url(repo.url)}")
        elif decision.verdict == "pending_changed_key":
            log_warning(f"[RepoManifest] 公钥变更，待用户确认: {redact_url(repo.url)}")
        return decision.verdict

    def _verify_ed25519_signature(
        self, manifest: dict, pubkey_str: str, signature: str
    ) -> bool:
        """验证 ed25519 签名（委托 ott_sdk.manifest，语义不变）。"""
        return verify_manifest_signature(manifest, pubkey_str, signature)
