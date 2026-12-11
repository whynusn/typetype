"""OTT SDK：组装式订阅客户端（Phase 3b-part50，3b 收尾）。

把此前各批的纯核心组装成第三方可直接用的客户端，不再只是一堆
散件：订阅一份 Repo Manifest → 验签 + TOFU 信任判定 → 枚举源 →
对 ott-instance 源拉取条目 / 详情 / 分段。

边界与 ott_sdk 其余模块相同，再放宽一格：本模块是“组装层”，
故含传输（默认用标准库 urllib 的 fetch_json / fetch_text，调用方
可注入自己的抓取函数；无 httpx、无 Qt、无应用配置、无日志、
无缓存、无后台刷新）。验签口径沿用 integration 的教训：验签
对象必须是网络原始 manifest dict，归一化后的 dict 会改 canonical
字节、验签必失败，故 subscribe 内部同时保留原始与归一化两份。

有意保留的口径（与 integration/ott_client.py、ott_federation_provider.py
的 _InstanceClient 一致，勿“修正”）：
- Service Profile 分页：limit 200、最多 20 页，任一页失败则该次
  尝试整体返回 None（不得把半截列表当完整结果），随后按
  profile / 端点顺序继续尝试下一个候选；
- Static Profile：entries.json / sources.json / entries/{id}.json /
  segments/{revision}/{index}.txt，响应非列表即失败；
- 端点按 priority 升序尝试，endpoint 声明 profile 决定试探顺序
  （service 只试 service，static 只试 static，未声明两者都试）；
- 信任判定不阻塞订阅本身：签名 failed / pending 时订阅仍返回，
  调用方凭 trust_decision.verdict 决定是否展示、是否执行 L3 脚本
  （应用层沿用旧口径：L3 脚本仅 verified 仓库可执行；本模块不
  执行任何 rule / bridge / script 源，只枚举它们）；
- requires 不兼容的仓库：订阅仍返回，但 instances() 为空，
  incompatibility 载明原因（与联邦层“不兼容仓库整体跳过”一致）；
- 抓取函数抛异常一律按失败计、继续尝试下一个候选，不向上传播。
"""

from __future__ import annotations

import urllib.error
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urlencode

from .client import (
    DEFAULT_STATIC_SEGMENT_SIZE,
    build_static_segment,
    profiles_to_try,
)
from .federation import (
    endpoint_profiles,
    repo_incompatibility,
    sort_endpoints_by_priority,
)
from .http_body import FetchDeadline, read_limited, urlopen_with_redirect_policy
from .json_guard import bounded_json_loads
from .limits import MAX_INSTANCE_ENTRIES, MAX_INSTANCE_SOURCES
from .manifest import validate_repo_manifest, verify_manifest_signature
from .normalize import (
    local_path_from_file_uri,
    normalize_detail,
    normalize_segment,
    normalize_source,
    normalize_summary,
    safe_int,
)
from .trust import TrustDecision, decide_manifest_trust

FetchJson = Callable[[str], dict | None]
FetchText = Callable[[str], str | None]

_LOCAL_MANIFEST_MAX_BYTES = 8 * 1024 * 1024  # ADR-664
_SERVICE_PAGE_LIMIT = 200
_SERVICE_MAX_PAGES = 20


def _fetch_bytes(url: str, max_content_bytes: int) -> bytes | None:
    """默认抓取字节：file:// 显式本地读，其余 http(s) 受控重定向。

    file:// 起始 URL 是本地静态实例的既有形态（mini-client
    夹具、本地仓 endpoint，集成层 cached fetcher 同口径），
    显式走本地有界读；服务器 302 跳 file:// 仍被重定向
    策略拒绝（ADR-665）——区别在起始 URL 由订阅配置给出、
    跳转目标由服务器给出。
    """
    try:
        if isinstance(url, str) and url.startswith("file://"):
            path = local_path_from_file_uri(url)
            with path.open("rb") as fh:
                return read_limited(fh, max_content_bytes)
        # ADR-666：连接/重定向/读体共享 30s 总时长预算，
        # 空闲 timeout 收紧到剩余内，滴流不能无限占用。
        deadline = FetchDeadline()
        with urlopen_with_redirect_policy(
            url, timeout=min(10.0, max(deadline.remaining(), 0.001))
        ) as response:
            # ADR-663/665：有界读 + 受控重定向（不降级/不跳私网/file://）。
            return read_limited(response, max_content_bytes, deadline=deadline)
    except (OSError, ValueError, urllib.error.URLError):
        return None


def default_fetch_json(max_content_bytes: int = 0) -> FetchJson:
    def fetch(url: str) -> dict | None:
        raw = _fetch_bytes(url, max_content_bytes)
        if raw is None:
            return None
        try:
            data = bounded_json_loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return None
        return data if isinstance(data, dict) else None

    return fetch


def default_fetch_text(max_content_bytes: int = 0) -> FetchText:
    def fetch(url: str) -> str | None:
        raw = _fetch_bytes(url, max_content_bytes)
        if raw is None:
            return None
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            return None

    return fetch


class HubSubscription:
    """一次成功的 manifest 订阅：归一化 manifest + 信任判定 + 源客户端。"""

    def __init__(
        self,
        url: str,
        manifest: dict,
        trust_decision: TrustDecision,
        signature_valid: bool,
        fetch_json: FetchJson,
        fetch_text: FetchText,
    ) -> None:
        self.url = url
        self.manifest = manifest
        self.trust_decision = trust_decision
        self.signature_valid = signature_valid
        self.incompatibility = repo_incompatibility(manifest)
        self._fetch_json = fetch_json
        self._fetch_text = fetch_text

    @property
    def repo_id(self) -> str:
        return str(self.manifest.get("repo_id", ""))

    @property
    def name(self) -> str:
        return str(self.manifest.get("name", ""))

    def sources(self) -> list[dict]:
        """归一化后的全部源（含 default_enabled=False 的源，不做过滤）。"""
        sources = self.manifest.get("sources", [])
        return list(sources) if isinstance(sources, list) else []

    def instances(self) -> list[InstanceClient]:
        """已启用 ott-instance 源的客户端；不兼容仓库返回空列表。"""
        if self.incompatibility is not None:
            return []
        result: list[InstanceClient] = []
        for source in self.sources():
            if source.get("type") != "ott-instance":
                continue
            if not source.get("default_enabled", True):
                continue
            authority = source.get("authority", "")
            endpoints = source.get("endpoints", [])
            if not authority or not endpoints:
                continue
            result.append(
                InstanceClient(
                    authority=str(authority),
                    endpoints=list(endpoints),
                    fetch_json=self._fetch_json,
                    fetch_text=self._fetch_text,
                )
            )
        return result

    def instance(self, authority: str) -> InstanceClient | None:
        for client in self.instances():
            if client.authority == authority:
                return client
        return None


def _capped_sources(raw: list) -> list[dict]:
    """源列表截断到上限（ADR-670），非 dict 跳过不占名额。"""
    result: list[dict] = []
    for e in raw:
        if isinstance(e, dict):
            result.append(normalize_source(e))
            if len(result) >= MAX_INSTANCE_SOURCES:
                break
    return result


class InstanceClient:
    """单个 ott-instance 的 OTT Core v1 客户端（路由口径见模块 docstring）。"""

    def __init__(
        self,
        authority: str,
        endpoints: list[dict],
        fetch_json: FetchJson,
        fetch_text: FetchText,
    ) -> None:
        self.authority = authority
        self._endpoints = sort_endpoints_by_priority(endpoints)
        self._profiles = endpoint_profiles(self._endpoints)
        self._fetch_json = fetch_json
        self._fetch_text = fetch_text

    def _ordered_urls(self) -> list[str]:
        return [str(e.get("url", "")) for e in self._endpoints if e.get("url")]

    def list_entries(self) -> list[dict] | None:
        for base_url in self._ordered_urls():
            for profile in profiles_to_try(self._profiles.get(base_url)):
                try:
                    entries = (
                        self._list_service_entries(base_url)
                        if profile == "service"
                        else self._list_static_entries(base_url)
                    )
                except Exception:  # noqa: BLE001 - 抓取函数任何异常均按候选失败计，继续试下一个候选
                    entries = None
                if entries is not None:
                    return entries
        return None

    def list_sources(self) -> list[dict] | None:
        for base_url in self._ordered_urls():
            for profile in profiles_to_try(self._profiles.get(base_url)):
                try:
                    sources = (
                        self._list_service_sources(base_url)
                        if profile == "service"
                        else self._list_static_sources(base_url)
                    )
                except Exception:  # noqa: BLE001 - 抓取函数任何异常均按候选失败计，继续试下一个候选
                    sources = None
                if sources is not None:
                    return sources
        return None

    def get_entry(self, entry_id: str) -> dict | None:
        for base_url in self._ordered_urls():
            for profile in profiles_to_try(self._profiles.get(base_url)):
                try:
                    detail = (
                        self._get_service_entry(base_url, entry_id)
                        if profile == "service"
                        else self._get_static_entry(base_url, entry_id)
                    )
                except Exception:  # noqa: BLE001 - 抓取函数任何异常均按候选失败计，继续试下一个候选
                    detail = None
                if detail is not None:
                    return detail
        return None

    def get_segment(
        self,
        entry_id: str,
        revision_id: str,
        segment_index: int,
        segment_size_hint: int = DEFAULT_STATIC_SEGMENT_SIZE,
    ) -> dict | None:
        for base_url in self._ordered_urls():
            for profile in profiles_to_try(self._profiles.get(base_url)):
                try:
                    segment = (
                        self._get_service_segment(
                            base_url, entry_id, revision_id, segment_index
                        )
                        if profile == "service"
                        else self._get_static_segment(
                            base_url,
                            entry_id,
                            revision_id,
                            segment_index,
                            segment_size_hint,
                        )
                    )
                except Exception:  # noqa: BLE001 - 抓取函数任何异常均按候选失败计，继续试下一个候选
                    segment = None
                if segment is not None:
                    return segment
        return None

    def _list_service_entries(self, base_url: str) -> list[dict] | None:
        result: list[dict] = []
        page = 1
        # ADR-666：分页共享操作总预算（单页抓取 30s 上限
        # 在默认 fetch 内）；注入的 fetch 函数无法中途打断，
        # 至少页间检查，20 页滴流不再叠加成 10 分钟占用。
        budget = FetchDeadline(120.0)
        while page <= _SERVICE_MAX_PAGES:
            if budget.expired:
                return None
            query = urlencode({"page": page, "limit": _SERVICE_PAGE_LIMIT})
            data = self._fetch_json(f"{base_url}/ott/v1/entries?{query}")
            if data is None:
                return None
            raw = data.get("entries", [])
            if not isinstance(raw, list):
                return None
            # ADR-670：服务端无视 limit 时单页可回任意多条；
            # 收集到上限即截断并停抓后续页（不再放大带宽/CPU）。
            for e in raw:
                if isinstance(e, dict):
                    result.append(normalize_summary(e, self.authority))
                    if len(result) >= MAX_INSTANCE_ENTRIES:
                        return result
            pages = safe_int(data.get("pages"), page)
            if page >= pages or not raw:
                break
            page += 1
        return result

    def _list_static_entries(self, base_url: str) -> list[dict] | None:
        data = self._fetch_json(f"{base_url}/entries.json")
        if data is None:
            return None
        raw = data.get("entries", [])
        if not isinstance(raw, list):
            return None
        result: list[dict] = []
        for e in raw:
            if isinstance(e, dict):
                result.append(normalize_summary(e, self.authority))
                if len(result) >= MAX_INSTANCE_ENTRIES:
                    break
        return result

    def _list_service_sources(self, base_url: str) -> list[dict] | None:
        data = self._fetch_json(f"{base_url}/ott/v1/sources")
        if data is None:
            return None
        raw = data.get("sources", [])
        if not isinstance(raw, list):
            return None
        return _capped_sources(raw)

    def _list_static_sources(self, base_url: str) -> list[dict] | None:
        data = self._fetch_json(f"{base_url}/sources.json")
        if data is None:
            return None
        raw = data.get("sources", [])
        if not isinstance(raw, list):
            return None
        return _capped_sources(raw)

    def _get_service_entry(self, base_url: str, entry_id: str) -> dict | None:
        # ADR-706：与 integration OttClient 同口径归一。
        return normalize_detail(
            self._fetch_json(f"{base_url}/ott/v1/entries/{entry_id}"), self.authority
        )

    def _get_static_entry(self, base_url: str, entry_id: str) -> dict | None:
        return normalize_detail(
            self._fetch_json(f"{base_url}/entries/{entry_id}.json"), self.authority
        )

    def _get_service_segment(
        self, base_url: str, entry_id: str, revision_id: str, segment_index: int
    ) -> dict | None:
        return normalize_segment(
            self._fetch_json(
                f"{base_url}/ott/v1/entries/{entry_id}/revisions/{revision_id}/segments/{segment_index}"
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
            f"{base_url}/segments/{revision_id}/{segment_index}.txt"
        )
        if not isinstance(content, str):
            return None
        return build_static_segment(
            entry_id, revision_id, segment_index, segment_size_hint, content
        )


def _load_raw_manifest(repo_url: str, fetch_json: FetchJson) -> dict | None:
    if repo_url.startswith("file://"):
        try:
            path: Path = local_path_from_file_uri(repo_url)
            # ADR-664：file:// manifest 与远程同上限（8 MiB，
            # 与 ott_repo_manifest._MANIFEST_MAX_BYTES 同值内联；
            # ott_sdk 零依赖不能导入 utils.file_read）。只读
            # 上限+1 字节，超限按订阅失败吸收。
            with path.open("rb") as f:
                raw = f.read(_LOCAL_MANIFEST_MAX_BYTES + 1)
            if len(raw) > _LOCAL_MANIFEST_MAX_BYTES:
                return None
            data = bounded_json_loads(raw)
        except (OSError, ValueError):
            return None
        return data if isinstance(data, dict) else None
    try:
        return fetch_json(repo_url)
    except Exception:  # noqa: BLE001 - 注入抓取函数任何异常均按订阅失败计
        return None


def subscribe(
    repo_url: str,
    *,
    fetch_json: FetchJson | None = None,
    fetch_text: FetchText | None = None,
    max_content_bytes: int = 0,
    pinned_pubkey: str = "",
    current_trust_state: str = "unverified",
) -> HubSubscription | None:
    """订阅一份 Repo Manifest，失败（取不到 / 校验不过）返回 None。

    file:// 直接读本地文件；其余 URL 走 fetch_json（默认标准库
    urllib）。信任判定用原始 manifest 验签，归一化 manifest 只用于
    后续枚举；调用方自行持久化 pinned_pubkey / trust_state（本模块
    不写盘，pending 粘性时不得多一次写盘，见 ott_sdk.trust）。
    """
    json_fetcher = fetch_json or default_fetch_json(max_content_bytes)
    text_fetcher = fetch_text or default_fetch_text(max_content_bytes)
    raw = _load_raw_manifest(repo_url, json_fetcher)
    if raw is None:
        return None
    manifest = validate_repo_manifest(raw)
    if manifest is None:
        return None
    trust = raw.get("trust") if isinstance(raw.get("trust"), dict) else {}
    pubkey = trust.get("pubkey", "") if isinstance(trust.get("pubkey"), str) else ""
    signature = (
        trust.get("signature", "") if isinstance(trust.get("signature"), str) else ""
    )
    has_signature = bool(pubkey and signature)
    signature_valid = (
        verify_manifest_signature(raw, pubkey, signature) if has_signature else False
    )
    revocations = manifest.get("revocations", [])
    pubkey_revoked = bool(
        has_signature
        and signature_valid
        and isinstance(revocations, list)
        and any(isinstance(r, dict) and r.get("pubkey") == pubkey for r in revocations)
    )
    decision = decide_manifest_trust(
        current_state=current_trust_state,
        pinned_pubkey=pinned_pubkey,
        has_signature=has_signature,
        signature_valid=signature_valid,
        pubkey=pubkey,
        pubkey_revoked=pubkey_revoked,
    )
    return HubSubscription(
        url=repo_url,
        manifest=manifest,
        trust_decision=decision,
        signature_valid=signature_valid,
        fetch_json=json_fetcher,
        fetch_text=text_fetcher,
    )


__all__ = [
    "FetchJson",
    "FetchText",
    "HubSubscription",
    "InstanceClient",
    "default_fetch_json",
    "default_fetch_text",
    "subscribe",
]
