"""OTT Core v1 client helpers.

This client owns protocol routing between the Service Profile (`/ott/v1`) and
the Static Profile. Caching and HTTP transport are injected by the caller
(``OttCachedFetcher`` in federation), keeping protocol routing decoupled from
the persistence model.
"""

from __future__ import annotations

from collections.abc import Callable
from urllib.parse import urlencode

from ..ott_sdk.client import (
    DEFAULT_STATIC_SEGMENT_SIZE,
    build_static_segment,
    profile_base_urls,
    profiles_to_try,
)
from ..ott_sdk.limits import MAX_INSTANCE_ENTRIES, MAX_INSTANCE_SOURCES
from ..utils.logger import log_warning
from .ott_normalization import (
    normalize_detail,
    normalize_segment,
    normalize_source,
    normalize_summary,
    redact_url,
    safe_int,
)

FetchJson = Callable[[str, str, str | None, int], dict | None]
FetchText = Callable[[str, str, str | None, int], str | None]


class OttClient:
    """Read-only OTT Core v1 client."""

    def __init__(
        self,
        primary_url: str,
        mirror_url: str,
        authority: str,
        fetch_json: FetchJson,
        fetch_text: FetchText,
        max_content_bytes: int,
        endpoint_profile: str | None = None,
        # ADR-463：仓库树目录 CID（manifest 声明）；有值时公开网关 base
        # 追加为最后的候选 base URL（见 ott_sdk.client.profile_base_urls）。
        ipfs_cid: str | None = None,
    ) -> None:
        self._primary_url = primary_url.rstrip("/")
        self._mirror_url = mirror_url.rstrip("/")
        self._authority = authority
        self._ipfs_cid = ipfs_cid
        self._fetch_json = fetch_json
        self._fetch_text = fetch_text
        self._max_content_bytes = max_content_bytes
        # 端点声明的 profile（manifest endpoints[].profile）："service" 仅走
        # Service Profile，"static" 仅走 Static Profile，None（未声明/兼容）两者都试。
        # 遵守声明可避免对 static-only 端点（如 file:// 内置源）无谓探测 service 路径。
        self._endpoint_profile = (
            endpoint_profile if endpoint_profile in ("service", "static") else None
        )

    def _profiles_to_try(self) -> tuple[str, ...]:
        return profiles_to_try(self._endpoint_profile)

    def list_entries(self) -> list[dict] | None:
        for base_url in self._profile_base_urls():
            if "service" in self._profiles_to_try():
                service = self._list_service_entries(base_url)
                if service is not None:
                    return service
            if "static" in self._profiles_to_try():
                static = self._list_static_entries(base_url)
                if static is not None:
                    return static
        return None

    def list_sources(self) -> list[dict] | None:
        for base_url in self._profile_base_urls():
            if "service" in self._profiles_to_try():
                service = self._list_service_sources(base_url)
                if service is not None:
                    return service
            if "static" in self._profiles_to_try():
                static = self._list_static_sources(base_url)
                if static is not None:
                    return static
        return None

    def get_entry(self, entry_id: str) -> dict | None:
        for base_url in self._profile_base_urls():
            if "service" in self._profiles_to_try():
                service = self._get_service_entry(base_url, entry_id)
                if service is not None:
                    return service
            if "static" in self._profiles_to_try():
                static = self._get_static_entry(base_url, entry_id)
                if static is not None:
                    return static
        return None

    def get_segment(
        self,
        entry_id: str,
        revision_id: str,
        segment_index: int,
        segment_size_hint: int = DEFAULT_STATIC_SEGMENT_SIZE,
    ) -> dict | None:
        for base_url in self._profile_base_urls():
            if "service" in self._profiles_to_try():
                service = self._get_service_segment(
                    base_url, entry_id, revision_id, segment_index
                )
                if service is not None:
                    return service
            if "static" in self._profiles_to_try():
                static = self._get_static_segment(
                    base_url,
                    entry_id,
                    revision_id,
                    segment_index,
                    segment_size_hint,
                )
                if static is not None:
                    return static
        return None

    def _profile_base_urls(self) -> list[str]:
        return profile_base_urls(self._primary_url, self._mirror_url, self._ipfs_cid)

    def _list_service_entries(self, base_url: str) -> list[dict] | None:
        result: list[dict] = []
        page = 1
        limit = 200
        max_pages = 20
        while page <= max_pages:
            query = urlencode({"page": page, "limit": limit})
            data = self._fetch_json(
                f"ott/service/entries/{page}",
                f"{base_url}/ott/v1/entries?{query}",
                None,
                self._max_content_bytes,
            )
            if data is None:
                # 任一页失败 → 整列表视为失败，不得把半截列表当完整结果
                log_warning(
                    f"[OttClient] 分页中断: {redact_url(base_url)} 第 {page} 页请求失败"
                )
                return None
            raw = data.get("entries", [])
            if not isinstance(raw, list):
                log_warning(
                    f"[OttClient] 分页响应非法: {redact_url(base_url)} 第 {page} 页 entries 非列表"
                )
                return None
            # ADR-670：与 ott_sdk.hub_client 同口径截断并停抓。
            for e in raw:
                if isinstance(e, dict):
                    result.append(normalize_summary(e, self._authority))
                    if len(result) >= MAX_INSTANCE_ENTRIES:
                        return result
            pages = safe_int(data.get("pages"), page)
            if page >= pages or not raw:
                break
            page += 1
        return result

    def _list_static_entries(self, base_url: str) -> list[dict] | None:
        data = self._fetch_json(
            "ott/static/entries",
            f"{base_url}/entries.json",
            None,
            self._max_content_bytes,
        )
        if data is None:
            return None
        raw = data.get("entries", [])
        if not isinstance(raw, list):
            return None
        result: list[dict] = []
        for e in raw:
            if isinstance(e, dict):
                result.append(normalize_summary(e, self._authority))
                if len(result) >= MAX_INSTANCE_ENTRIES:
                    break
        return result

    def _list_service_sources(self, base_url: str) -> list[dict] | None:
        data = self._fetch_json(
            "ott/service/sources",
            f"{base_url}/ott/v1/sources",
            None,
            self._max_content_bytes,
        )
        if data is None:
            return None
        raw = data.get("sources", [])
        if not isinstance(raw, list):
            return None
        result: list[dict] = []
        for e in raw:
            if isinstance(e, dict):
                result.append(normalize_source(e))
                if len(result) >= MAX_INSTANCE_SOURCES:
                    break
        return result

    def _list_static_sources(self, base_url: str) -> list[dict] | None:
        data = self._fetch_json(
            "ott/static/sources",
            f"{base_url}/sources.json",
            None,
            self._max_content_bytes,
        )
        if data is None:
            return None
        raw = data.get("sources", [])
        if not isinstance(raw, list):
            return None
        result: list[dict] = []
        for e in raw:
            if isinstance(e, dict):
                result.append(normalize_source(e))
                if len(result) >= MAX_INSTANCE_SOURCES:
                    break
        return result

    def _get_service_entry(self, base_url: str, entry_id: str) -> dict | None:
        # ADR-706：详情归一（error 信封/毒化字段按候选失败，
        # 继续试 static/下一端点，不再原样透传）。
        return normalize_detail(
            self._fetch_json(
                f"ott/service/entry/{entry_id}",
                f"{base_url}/ott/v1/entries/{entry_id}",
                None,
                self._max_content_bytes,
            ),
            self._authority,
        )

    def _get_static_entry(self, base_url: str, entry_id: str) -> dict | None:
        return normalize_detail(
            self._fetch_json(
                f"ott/static/entry/{entry_id}",
                f"{base_url}/entries/{entry_id}.json",
                None,
                self._max_content_bytes,
            ),
            self._authority,
        )

    def _get_service_segment(
        self, base_url: str, entry_id: str, revision_id: str, segment_index: int
    ) -> dict | None:
        return normalize_segment(
            self._fetch_json(
                f"ott/service/segments/{entry_id}/{revision_id}/{segment_index}",
                (
                    f"{base_url}/ott/v1/entries/{entry_id}"
                    f"/revisions/{revision_id}/segments/{segment_index}"
                ),
                None,
                self._max_content_bytes,
            ),
            entry_id,
            revision_id,
            segment_index,
        )

    def _get_static_segment(
        self,
        base_url: str,
        entry_id: str,
        revision_id: str,
        segment_index: int,
        segment_size_hint: int,
    ) -> dict | None:
        content = self._fetch_text(
            f"ott/static/segments/{entry_id}/{revision_id}/{segment_index}",
            f"{base_url}/segments/{revision_id}/{segment_index}.txt",
            None,
            self._max_content_bytes,
        )
        if not isinstance(content, str):
            return None
        return build_static_segment(
            entry_id, revision_id, segment_index, segment_size_hint, content
        )
