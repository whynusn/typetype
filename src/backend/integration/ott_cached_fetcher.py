from __future__ import annotations

import json
import time
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

import httpx

from ..config.runtime_config import OttConfig
from ..ott_sdk.cache_expiry import is_cache_expired
from ..utils.atomic_write import atomic_write_text
from ..utils.cache_quota import (
    FETCHER_CACHE_MAX_BYTES,
    FETCHER_CACHE_MAX_FILES,
    maybe_prune_cache,
)
from ..utils.file_read import (
    open_regular_file,
    read_text_limited,
    read_text_prefix,
)
from ..utils.inflight import InflightKeys
from ..utils.http_body import (
    DEFAULT_MAX_RESPONSE_BYTES,
    FetchDeadline,
    ResponseTooLargeError,
    fetch_limited,
)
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


class OttCachedFetcher:
    def __init__(
        self,
        config: OttConfig,
        cache_dir: Path,
        http_client: httpx.Client,
        async_executor: AsyncExecutor | None,
        router: "SmartRouteSelector | None" = None,
        quota_root: Path | None = None,
    ) -> None:
        self._config = config
        self._cache_dir = cache_dir
        self._client = http_client
        self._async_executor = async_executor
        # 智能路由：None = 保持固定 failover（原始 → jsDelivr），兼容旧调用
        self._router = router
        # ADR-667：配额根缺省为自身目录；联邦实例面传 instances/
        # 父目录递归配额，防多 authority 各占一份配额总量无界。
        self._quota_root = quota_root if quota_root is not None else cache_dir
        # ADR-675：在途集合单点去重（旧 dict[Lock] 的 release/pop
        # 两步非原子，可被交错击穿成同 key 双刷新）
        self._refresh_inflight = InflightKeys()

    def fetch_json_with_cache(
        self,
        cache_key: str,
        url: str,
        mirror_url: str | None = None,
        max_bytes: int = 0,
        force: bool = False,
        # ADR-463：仓库树目录 CID；有值时 IPFS 公开网关作为最后的候选
        # （主 → jsDelivr → 显式镜像 → IPFS 网关）。
        ipfs_cid: str | None = None,
    ) -> dict | None:
        mirrors = [mirror_url] if mirror_url else None
        if force:
            # 手动刷新：绕过缓存读，直接拉取并写回（失败不读旧缓存）
            data = self._fetch_json(
                url, max_bytes=max_bytes, mirrors=mirrors, ipfs_cid=ipfs_cid
            )
            if data is not None:
                self.write_cache(cache_key, data)
            return data
        cached = self.read_cache(cache_key)
        if cached is not None:
            if not self.is_cache_expired(cache_key):
                return cached
            self._maybe_refresh_json(cache_key, url, mirrors, max_bytes, ipfs_cid)
            return cached

        data = self._fetch_json(
            url, max_bytes=max_bytes, mirrors=mirrors, ipfs_cid=ipfs_cid
        )
        if data is not None:
            self.write_cache(cache_key, data)
            return data
        return None

    def fetch_text_with_cache(
        self,
        cache_key: str,
        url: str,
        mirror_url: str | None = None,
        max_bytes: int = 0,
        force: bool = False,
        # ADR-463：仓库树目录 CID；有值时 IPFS 公开网关作为最后的候选。
        ipfs_cid: str | None = None,
    ) -> str | None:
        mirrors = [mirror_url] if mirror_url else None
        if force:
            # 手动刷新：绕过缓存读，直接拉取并写回（失败不读旧缓存）
            content = self._fetch_text(
                url, max_bytes=max_bytes, mirrors=mirrors, ipfs_cid=ipfs_cid
            )
            if content is not None:
                self.write_cache(cache_key, {"content": content})
            return content
        cached = self.read_cache(cache_key)
        if cached is not None and isinstance(cached.get("content"), str):
            if not self.is_cache_expired(cache_key):
                return str(cached["content"])
            self._maybe_refresh_text(cache_key, url, mirrors, max_bytes, ipfs_cid)
            return str(cached["content"])

        content = self._fetch_text(
            url, max_bytes=max_bytes, mirrors=mirrors, ipfs_cid=ipfs_cid
        )
        if content is not None:
            self.write_cache(cache_key, {"content": content})
            return content
        return None

    def _maybe_refresh_json(
        self,
        cache_key: str,
        url: str,
        mirrors: list[str] | None,
        max_bytes: int,
        ipfs_cid: str | None = None,
    ) -> None:
        lock = self._acquire_refresh_lock(cache_key)
        if lock is None:
            return

        def refresh() -> None:
            try:
                data = self._fetch_json(
                    url, max_bytes=max_bytes, mirrors=mirrors, ipfs_cid=ipfs_cid
                )
                if data is not None:
                    self.write_cache(cache_key, data)
                    log_info(f"[OttCachedFetcher] 后台刷新成功: {cache_key}")
                else:
                    log_warning(f"[OttCachedFetcher] 后台刷新失败: {cache_key}")
            finally:
                self._release_refresh_lock(cache_key, lock)

        self._submit_refresh(refresh, cache_key)

    def _maybe_refresh_text(
        self,
        cache_key: str,
        url: str,
        mirrors: list[str] | None,
        max_bytes: int,
        ipfs_cid: str | None = None,
    ) -> None:
        lock = self._acquire_refresh_lock(cache_key)
        if lock is None:
            return

        def refresh() -> None:
            try:
                content = self._fetch_text(
                    url, max_bytes=max_bytes, mirrors=mirrors, ipfs_cid=ipfs_cid
                )
                if content is not None:
                    self.write_cache(cache_key, {"content": content})
                    log_info(f"[OttCachedFetcher] 后台刷新成功: {cache_key}")
                else:
                    log_warning(f"[OttCachedFetcher] 后台刷新失败: {cache_key}")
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

    def _ipfs_candidates(self, url: str, ipfs_cid: str | None) -> list[str]:
        """ADR-463：主 URL 派生的 IPFS 网关候选（最后的降级）。

        仓内路径只从 GitHub raw / jsDelivr 形主 URL 派生；派生不出
        （Pages 等）或 CID 非法时返回 []，不猜映射。
        """
        if not ipfs_cid:
            return []
        path = ipfs_path_from_github_url(url)
        if path is None:
            return []
        return ipfs_gateway_urls(ipfs_cid, path)

    def _fetch_json(
        self,
        url: str,
        max_bytes: int = 0,
        mirrors: list[str] | None = None,
        ipfs_cid: str | None = None,
    ) -> dict | None:
        """拉取 JSON。配置了智能路由时按实时延迟/连通性选路（原始/CDN/
        前缀镜像/显式镜像/IPFS 网关），否则保持固定 failover（主地址 →
        jsDelivr → 显式镜像 → IPFS 网关）。"""
        if url.startswith("file://"):
            return self._read_local_json(url, max_bytes=max_bytes)
        # ADR-666：多候选 failover 共享 120s 操作总预算，
        # 单候选 ≤30s（fetch_limited 默认）；预算耗尽即停，
        # 不再逐个候选滴流占用 worker。
        budget = FetchDeadline(120.0)
        if self._router is None:
            # 兼容路径（无智能路由）：主 → jsDelivr(主) → 显式镜像 →
            # jsDelivr(镜像) → IPFS 网关（主 URL 派生），保持固定 failover
            # 原语义，IPFS 只追加在最后。
            for candidate in [url, *(mirrors or [])]:
                data = self._fetch_json_once(
                    candidate, max_bytes=max_bytes, budget=budget
                )
                if data is not None:
                    return data
                fallback = to_jsdelivr_url(candidate)
                if fallback:
                    log_warning(
                        f"[OttCachedFetcher] 主地址失败，jsDelivr CDN 降级: "
                        f"{redact_url(candidate)} → {redact_url(fallback)}"
                    )
                    data = self._fetch_json_once(
                        fallback, max_bytes=max_bytes, budget=budget
                    )
                    if data is not None:
                        return data
            for gateway_url in self._ipfs_candidates(url, ipfs_cid):
                log_warning(
                    f"[OttCachedFetcher] 镜像均失败，IPFS 网关降级: "
                    f"{redact_url(gateway_url)}"
                )
                data = self._fetch_json_once(
                    gateway_url, max_bytes=max_bytes, budget=budget
                )
                if data is not None:
                    return data
            return None
        candidates = self._router.ordered_candidates(
            url, mirrors=mirrors, ipfs_cid=ipfs_cid
        )
        for candidate in candidates:
            t0 = time.monotonic()
            data = self._fetch_json_once(candidate, max_bytes=max_bytes, budget=budget)
            self._router.record(
                candidate, ok=data is not None, latency=time.monotonic() - t0
            )
            if data is not None:
                return data
        return None

    def _fetch_json_once(
        self, url: str, max_bytes: int = 0, budget: FetchDeadline | None = None
    ) -> dict | None:
        try:
            # ADR-663：流式边读边停，超限不全量进内存。
            if budget is not None and budget.remaining() <= 0:
                return None
            response = fetch_limited(
                self._client,
                "GET",
                url,
                max_bytes,
                deadline_s=min(30.0, budget.remaining()) if budget else None,
            )
            response.raise_for_status()
            data = bounded_json_loads(response.content)
        except ResponseTooLargeError as e:
            log_warning(
                f"[OttCachedFetcher] 响应体超限: {redact_url(url)} "
                f"({e.observed} > {e.limit})"
            )
            return None
        except httpx.HTTPError as e:
            log_warning(f"[OttCachedFetcher] HTTP 请求失败: {redact_url(url)} — {e}")
            return None
        except (ValueError, TypeError, OSError) as e:
            log_warning(f"[OttCachedFetcher] 响应解析失败: {redact_url(url)} — {e}")
            return None
        return data if isinstance(data, dict) else None

    def _fetch_text(
        self,
        url: str,
        max_bytes: int = 0,
        mirrors: list[str] | None = None,
        ipfs_cid: str | None = None,
    ) -> str | None:
        """拉取文本，路由策略同 _fetch_json（智能选路 / 固定 jsDelivr 降级
        / IPFS 网关最后降级）。"""
        if url.startswith("file://"):
            return self._read_local_text(url, max_bytes=max_bytes)
        budget = FetchDeadline(120.0)  # ADR-666 操作总预算，同 _fetch_json
        if self._router is None:
            # 兼容路径（无智能路由）：主 → jsDelivr(主) → 显式镜像 →
            # jsDelivr(镜像) → IPFS 网关（主 URL 派生），保持固定 failover
            # 原语义，IPFS 只追加在最后。
            for candidate in [url, *(mirrors or [])]:
                content = self._fetch_text_once(
                    candidate, max_bytes=max_bytes, budget=budget
                )
                if content is not None:
                    return content
                fallback = to_jsdelivr_url(candidate)
                if fallback:
                    log_warning(
                        f"[OttCachedFetcher] 主地址失败，jsDelivr CDN 降级: "
                        f"{redact_url(candidate)} → {redact_url(fallback)}"
                    )
                    content = self._fetch_text_once(
                        fallback, max_bytes=max_bytes, budget=budget
                    )
                    if content is not None:
                        return content
            for gateway_url in self._ipfs_candidates(url, ipfs_cid):
                log_warning(
                    f"[OttCachedFetcher] 镜像均失败，IPFS 网关降级: "
                    f"{redact_url(gateway_url)}"
                )
                content = self._fetch_text_once(
                    gateway_url, max_bytes=max_bytes, budget=budget
                )
                if content is not None:
                    return content
            return None
        candidates = self._router.ordered_candidates(
            url, mirrors=mirrors, ipfs_cid=ipfs_cid
        )
        for candidate in candidates:
            t0 = time.monotonic()
            content = self._fetch_text_once(
                candidate, max_bytes=max_bytes, budget=budget
            )
            self._router.record(
                candidate, ok=content is not None, latency=time.monotonic() - t0
            )
            if content is not None:
                return content
        return None

    def _fetch_text_once(
        self, url: str, max_bytes: int = 0, budget: FetchDeadline | None = None
    ) -> str | None:
        try:
            # ADR-663：流式边读边停，超限不全量进内存。
            if budget is not None and budget.remaining() <= 0:
                return None
            response = fetch_limited(
                self._client,
                "GET",
                url,
                max_bytes,
                deadline_s=min(30.0, budget.remaining()) if budget else None,
            )
            response.raise_for_status()
        except ResponseTooLargeError as e:
            log_warning(
                f"[OttCachedFetcher] 响应体超限: {redact_url(url)} "
                f"({e.observed} > {e.limit})"
            )
            return None
        except httpx.HTTPError as e:
            log_warning(f"[OttCachedFetcher] HTTP 请求失败: {redact_url(url)} — {e}")
            return None
        except (ValueError, TypeError, OSError) as e:
            # ADR-759：与 _fetch_json_once 同口径——fetch_limited
            # 的 url 非法 ValueError 此前在文本路径裸崩。
            log_warning(f"[OttCachedFetcher] 响应解析失败: {redact_url(url)} — {e}")
            return None
        return response.text

    @staticmethod
    def _read_local_json(url: str, max_bytes: int = 0) -> dict | None:
        try:
            path = local_path_from_file_uri(url)
            if not path.exists():
                return None
            # ADR-664：与远程同口径——未给上限回落 16 MiB，
            # file:// 不再是无上限后门；有界读边读边停。
            limit = max_bytes if max_bytes > 0 else DEFAULT_MAX_RESPONSE_BYTES
            data = bounded_json_loads(read_text_limited(path, limit))
        except (OSError, ValueError, TypeError):
            return None
        return data if isinstance(data, dict) else None

    @staticmethod
    def _read_local_text(url: str, max_bytes: int = 0) -> str | None:
        try:
            path = local_path_from_file_uri(url)
            if not path.exists():
                return None
            # ADR-664：截断语义保留，但增量解码读够即停，
            # 不再先全量读再切片；未给上限同样封顶。
            text = read_text_prefix(path, max_bytes)
        except (OSError, ValueError):
            return None
        return text

    def cache_path(self, cache_key: str) -> Path:
        return self._cache_dir / f"{cache_key}.json"

    def clear_cache(self) -> None:
        import shutil

        try:
            if self._cache_dir.exists():
                shutil.rmtree(self._cache_dir)
                self._cache_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        except OSError:
            log_warning("[OttCachedFetcher] 清除缓存失败")

    def read_cache(self, cache_key: str) -> dict | None:
        path = self.cache_path(cache_key)
        try:
            if not path.exists():
                return None
            with open_regular_file(path, encoding="utf-8") as f:
                data = bounded_json_load(f)
        except (OSError, json.JSONDecodeError):
            return None
        return data if isinstance(data, dict) else None

    def write_cache(self, cache_key: str, data: dict) -> None:
        path = self.cache_path(cache_key)
        try:
            path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            atomic_write_text(
                path, json.dumps(data, ensure_ascii=False, indent=2), mode=0o600
            )
        except OSError:
            return
        # ADR-667：写后总量配额淘汰（节流 + 宽限 + 保护刚写文件）。
        maybe_prune_cache(
            self._quota_root,
            suffixes={".json"},
            max_bytes=FETCHER_CACHE_MAX_BYTES,
            max_files=FETCHER_CACHE_MAX_FILES,
            protect=path,
            recursive=self._quota_root != self._cache_dir,
        )

    def is_cache_expired(self, cache_key: str) -> bool:
        path = self.cache_path(cache_key)
        try:
            if not path.exists():
                return True
            mtime = path.stat().st_mtime
        except OSError:
            return True
        # TTL 过期判定已抽至 ott_sdk.cache_expiry（Phase 3b-part48）：
        # 本方法只剩缓存文件缺失 / stat 失败时视为过期的磁盘兜底。
        return is_cache_expired(mtime, time.time(), self._config.cache_ttl_seconds)
