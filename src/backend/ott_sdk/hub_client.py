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

import errno
import os
import stat
import urllib.error
from collections.abc import Callable
from pathlib import Path
from urllib.parse import quote, urlencode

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
    clean_identity,
    clean_text,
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


def _open_regular_file(path: Path):
    """只读打开普通文件（ADR-747，与 utils.file_read 同口径内联）。

    file:// 订阅可指向任意本地路径：FIFO 打开即阻塞挂死，
    字符设备同理。O_NONBLOCK 打开 + fstat 验普通文件，
    非普通文件抛 OSError，调用方既有失败吸收原样生效。
    ott_sdk 零依赖，不能导入 utils.file_read，故内联。
    """
    flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0)
    flags |= getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_BINARY", 0)
    fd = os.open(path, flags)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise OSError(errno.EINVAL, "不是普通文件", str(path))
    except BaseException:
        os.close(fd)
        raise
    return os.fdopen(fd, "rb")


_SERVICE_PAGE_LIMIT = 200
_SERVICE_MAX_PAGES = 20

# ADR-724：直达面形状口径（校验在派发之前、回包非 dict/list
# 不冒充、身份整串拒绝、计数钳界、拷贝断别名、构造后直写
# 毒化在读侧再验）。
_MAX_CONTENT_BYTES = 64 * 1024 * 1024
_MAX_SEGMENT_INDEX = 10**9
_MAX_SCAN_ITEMS = 100_000


def _identity(value: object) -> str:
    clean = clean_identity(value)
    if "\x00" in clean or any(0xD800 <= ord(ch) <= 0xDFFF for ch in clean):
        return ""
    return clean


def _clean_max_bytes(value: object) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
        return 0
    return min(value, _MAX_CONTENT_BYTES)


def _bounded_copy(value: object, depth: int = 0) -> object:
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, str):
        return clean_text(value, 1024 * 1024)
    if isinstance(value, int):
        return value if abs(value) <= 10**18 else None
    if isinstance(value, float):
        return value if value == value and abs(value) != float("inf") else None
    if depth >= 8:
        return None
    if isinstance(value, dict):
        result: dict[str, object] = {}
        for key, item in value.items():
            if len(result) >= 1000:
                break
            if isinstance(key, str) and len(key) <= 4096:
                result[key] = _bounded_copy(item, depth + 1)
        return result
    if isinstance(value, (list, tuple)):
        return [_bounded_copy(item, depth + 1) for item in value[:1000]]
    return None


def _clean_manifest(value: object) -> dict:
    if not isinstance(value, dict):
        return {}
    result: dict = {}
    for key, item in value.items():
        if len(result) >= 1000:
            break
        if not isinstance(key, str) or len(key) > 4096:
            continue
        if key == "sources" and isinstance(item, list):
            result[key] = [_bounded_copy(source) for source in item[:10_000]]
        else:
            result[key] = _bounded_copy(item)
    return result


def _clean_endpoints(value: object) -> list[dict]:
    if isinstance(value, (str, bytes, dict)) or value is None:
        return []
    try:
        items = list(value)[:_MAX_SCAN_ITEMS]  # type: ignore[arg-type]
    except TypeError:
        return []
    endpoints = []
    for item in items:
        if not isinstance(item, dict):
            continue
        url = _identity(item.get("url", ""))
        if not url:
            continue
        endpoint = dict(item)
        endpoint["url"] = url
        endpoints.append(endpoint)
        if len(endpoints) >= 16:
            break
    return sort_endpoints_by_priority(endpoints)


def _fetch_bytes(url: str, max_content_bytes: int) -> bytes | None:
    """默认抓取字节：file:// 显式本地读，其余 http(s) 受控重定向。

    file:// 起始 URL 是本地静态实例的既有形态（mini-client
    夹具、本地仓 endpoint，集成层 cached fetcher 同口径），
    显式走本地有界读；服务器 302 跳 file:// 仍被重定向
    策略拒绝（ADR-665）——区别在起始 URL 由订阅配置给出、
    跳转目标由服务器给出。
    """
    clean_url = _identity(url)
    if not clean_url:
        return None
    url = clean_url
    max_content_bytes = _clean_max_bytes(max_content_bytes)
    try:
        if url.startswith("file://"):
            path = local_path_from_file_uri(url)
            with _open_regular_file(path) as fh:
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
    clean_max = _clean_max_bytes(max_content_bytes)

    def fetch(url: str) -> dict | None:
        raw = _fetch_bytes(url, clean_max)
        if raw is None:
            return None
        try:
            data = bounded_json_loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return None
        return data if isinstance(data, dict) else None

    return fetch


def default_fetch_text(max_content_bytes: int = 0) -> FetchText:
    clean_max = _clean_max_bytes(max_content_bytes)

    def fetch(url: str) -> str | None:
        raw = _fetch_bytes(url, clean_max)
        if raw is None:
            return None
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            return None

    return fetch


class HubSubscription:
    """一次成功的 manifest 订阅：归一化 manifest + 信任判定 + 源客户端。

    ADR-724：构造即清洗拷贝（manifest 别名断开、url/signature
    只认真形状、fetch 非 callable 回默认）；构造后直写毒化在
    读侧再验（repo_id/name/sources/instances 不裸崩不冒充）。
    """

    def __init__(
        self,
        url: str,
        manifest: dict,
        trust_decision: TrustDecision,
        signature_valid: bool,
        fetch_json: FetchJson,
        fetch_text: FetchText,
    ) -> None:
        self.url = _identity(url)
        self.manifest = _clean_manifest(manifest)
        self.trust_decision = trust_decision
        self.signature_valid = signature_valid is True
        self.incompatibility = repo_incompatibility(self.manifest)
        self._fetch_json = fetch_json if callable(fetch_json) else default_fetch_json()
        self._fetch_text = fetch_text if callable(fetch_text) else default_fetch_text()

    def _clean_manifest_now(self) -> dict:
        return _clean_manifest(getattr(self, "manifest", None))

    @property
    def repo_id(self) -> str:
        return _identity(self._clean_manifest_now().get("repo_id", ""))

    @property
    def name(self) -> str:
        return clean_text(self._clean_manifest_now().get("name", ""), 512)

    def sources(self) -> list[dict]:
        """归一化后的全部源（含 default_enabled=False 的源，不做过滤）。"""
        sources = self._clean_manifest_now().get("sources", [])
        if not isinstance(sources, list):
            return []
        return [
            copied
            for source in sources[:_MAX_SCAN_ITEMS]
            if isinstance(source, dict)
            and isinstance((copied := _bounded_copy(source)), dict)
        ]

    def instances(self) -> list[InstanceClient]:
        """已启用 ott-instance 源的客户端；不兼容仓库返回空列表。"""
        manifest = self._clean_manifest_now()
        if repo_incompatibility(manifest) is not None:
            return []
        fetch_json = (
            _fj
            if callable(_fj := getattr(self, "_fetch_json", None))
            else default_fetch_json()
        )
        fetch_text = (
            _ft
            if callable(_ft := getattr(self, "_fetch_text", None))
            else default_fetch_text()
        )
        result: list[InstanceClient] = []
        for source in self.sources():
            if source.get("type") != "ott-instance":
                continue
            # default_enabled 只认真 True/缺省；"false" 等毒化值不启用
            if source.get("default_enabled", True) is not True:
                continue
            authority = _identity(source.get("authority", ""))
            endpoints = _clean_endpoints(source.get("endpoints", []))
            if not authority or not endpoints:
                continue
            result.append(
                InstanceClient(
                    authority=authority,
                    endpoints=endpoints,
                    fetch_json=fetch_json,
                    fetch_text=fetch_text,
                )
            )
        return result

    def instance(self, authority: str) -> InstanceClient | None:
        clean = _identity(authority)
        if not clean:
            return None
        for client in self.instances():
            if client.authority == clean:
                return client
        return None


def _capped_sources(raw: list) -> list[dict]:
    """源列表截断到上限（ADR-670），非 dict 跳过不占名额。"""
    result: list[dict] = []
    for e in raw[:_MAX_SCAN_ITEMS]:
        if isinstance(e, dict):
            result.append(normalize_source(e))
            if len(result) >= MAX_INSTANCE_SOURCES:
                break
    return result


class InstanceClient:
    """单个 ott-instance 的 OTT Core v1 客户端（路由口径见模块 docstring）。

    ADR-724：构造即清洗（authority 身份、endpoints 拷贝+封顶、
    fetch 非 callable 回默认）；构造后直写毒化在派发前再验，
    entry/revision/index 校验在抓取派发之前（路径段 quote
    防 ``../``/``?`` 注入），校验失败不派发。
    """

    def __init__(
        self,
        authority: str,
        endpoints: list[dict],
        fetch_json: FetchJson,
        fetch_text: FetchText,
    ) -> None:
        self.authority = _identity(authority)
        self._endpoints = _clean_endpoints(endpoints)
        self._profiles = endpoint_profiles(self._endpoints)
        self._fetch_json = fetch_json if callable(fetch_json) else default_fetch_json()
        self._fetch_text = fetch_text if callable(fetch_text) else default_fetch_text()

    def _clean_authority(self) -> str:
        return _identity(getattr(self, "authority", ""))

    def _clean_endpoints_now(self) -> list[dict]:
        return _clean_endpoints(getattr(self, "_endpoints", None))

    def _fetchers(self) -> tuple[FetchJson, FetchText]:
        fetch_json = (
            _fj
            if callable(_fj := getattr(self, "_fetch_json", None))
            else default_fetch_json()
        )
        fetch_text = (
            _ft
            if callable(_ft := getattr(self, "_fetch_text", None))
            else default_fetch_text()
        )
        return fetch_json, fetch_text

    def _ordered_urls(self) -> list[str]:
        return [e["url"] for e in self._clean_endpoints_now()]

    def _profiles_now(self) -> dict[str, str | None]:
        profiles = getattr(self, "_profiles", None)
        if not isinstance(profiles, dict):
            return endpoint_profiles(self._clean_endpoints_now())
        return {
            url: profile if profile in ("service", "static") else None
            for raw_url, profile in list(profiles.items())[:_MAX_SCAN_ITEMS]
            if (url := _identity(raw_url))
        }

    def list_entries(self) -> list[dict] | None:
        if not self._clean_authority():
            return None
        profiles = self._profiles_now()
        for base_url in self._ordered_urls():
            for profile in profiles_to_try(profiles.get(base_url)):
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
        if not self._clean_authority():
            return None
        profiles = self._profiles_now()
        for base_url in self._ordered_urls():
            for profile in profiles_to_try(profiles.get(base_url)):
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
        clean_id = _identity(entry_id)
        if not clean_id or not self._clean_authority():
            return None
        profiles = self._profiles_now()
        for base_url in self._ordered_urls():
            for profile in profiles_to_try(profiles.get(base_url)):
                try:
                    detail = (
                        self._get_service_entry(base_url, clean_id)
                        if profile == "service"
                        else self._get_static_entry(base_url, clean_id)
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
        clean_entry = _identity(entry_id)
        clean_revision = _identity(revision_id)
        if not clean_entry or not clean_revision or not self._clean_authority():
            return None
        if (
            not isinstance(segment_index, int)
            or isinstance(segment_index, bool)
            or not 1 <= segment_index <= _MAX_SEGMENT_INDEX
        ):
            return None
        clean_hint = (
            min(max(segment_size_hint, 1), 16 * 1024 * 1024)
            if isinstance(segment_size_hint, int)
            and not isinstance(segment_size_hint, bool)
            else DEFAULT_STATIC_SEGMENT_SIZE
        )
        profiles = self._profiles_now()
        for base_url in self._ordered_urls():
            for profile in profiles_to_try(profiles.get(base_url)):
                try:
                    segment = (
                        self._get_service_segment(
                            base_url, clean_entry, clean_revision, segment_index
                        )
                        if profile == "service"
                        else self._get_static_segment(
                            base_url,
                            clean_entry,
                            clean_revision,
                            segment_index,
                            clean_hint,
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
            data = self._fetchers()[0](f"{base_url}/ott/v1/entries?{query}")
            if not isinstance(data, dict):
                return None
            raw = data.get("entries", [])
            if not isinstance(raw, list):
                return None
            # ADR-670：服务端无视 limit 时单页可回任意多条；
            # 收集到上限即截断并停抓后续页（不再放大带宽/CPU）。
            for e in raw[:_MAX_SCAN_ITEMS]:
                if isinstance(e, dict):
                    result.append(normalize_summary(e, self._clean_authority()))
                    if len(result) >= MAX_INSTANCE_ENTRIES:
                        return result
            pages = safe_int(data.get("pages"), page)
            if page >= pages or not raw:
                break
            page += 1
        return result

    def _list_static_entries(self, base_url: str) -> list[dict] | None:
        data = self._fetchers()[0](f"{base_url}/entries.json")
        if not isinstance(data, dict):
            return None
        raw = data.get("entries", [])
        if not isinstance(raw, list):
            return None
        result: list[dict] = []
        for e in raw[:_MAX_SCAN_ITEMS]:
            if isinstance(e, dict):
                result.append(normalize_summary(e, self._clean_authority()))
                if len(result) >= MAX_INSTANCE_ENTRIES:
                    break
        return result

    def _list_service_sources(self, base_url: str) -> list[dict] | None:
        data = self._fetchers()[0](f"{base_url}/ott/v1/sources")
        if not isinstance(data, dict):
            return None
        raw = data.get("sources", [])
        if not isinstance(raw, list):
            return None
        return _capped_sources(raw)

    def _list_static_sources(self, base_url: str) -> list[dict] | None:
        data = self._fetchers()[0](f"{base_url}/sources.json")
        if not isinstance(data, dict):
            return None
        raw = data.get("sources", [])
        if not isinstance(raw, list):
            return None
        return _capped_sources(raw)

    def _get_service_entry(self, base_url: str, entry_id: str) -> dict | None:
        # ADR-706：与 integration OttClient 同口径归一。
        return normalize_detail(
            self._fetchers()[0](
                f"{base_url}/ott/v1/entries/{quote(entry_id, safe='')}"
            ),
            self._clean_authority(),
        )

    def _get_static_entry(self, base_url: str, entry_id: str) -> dict | None:
        return normalize_detail(
            self._fetchers()[0](f"{base_url}/entries/{quote(entry_id, safe='')}.json"),
            self._clean_authority(),
        )

    def _get_service_segment(
        self, base_url: str, entry_id: str, revision_id: str, segment_index: int
    ) -> dict | None:
        return normalize_segment(
            self._fetchers()[0](
                f"{base_url}/ott/v1/entries/{quote(entry_id, safe='')}"
                f"/revisions/{quote(revision_id, safe='')}"
                f"/segments/{segment_index}"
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
        content = self._fetchers()[1](
            f"{base_url}/segments/{quote(revision_id, safe='')}/{segment_index}.txt"
        )
        if not isinstance(content, str) or len(content) > 16 * 1024 * 1024:
            return None
        return build_static_segment(
            entry_id, revision_id, segment_index, segment_size_hint, content
        )


def _load_raw_manifest(repo_url: str, fetch_json: FetchJson) -> dict | None:
    if not _identity(repo_url) or not callable(fetch_json):
        return None
    if repo_url.startswith("file://"):
        try:
            path: Path = local_path_from_file_uri(repo_url)
            # ADR-664：file:// manifest 与远程同上限（8 MiB，
            # 与 ott_repo_manifest._MANIFEST_MAX_BYTES 同值内联；
            # ott_sdk 零依赖不能导入 utils.file_read）。只读
            # 上限+1 字节，超限按订阅失败吸收。
            with _open_regular_file(path) as f:
                raw = f.read(_LOCAL_MANIFEST_MAX_BYTES + 1)
            if len(raw) > _LOCAL_MANIFEST_MAX_BYTES:
                return None
            data = bounded_json_loads(raw)
        except (OSError, ValueError):
            return None
        return data if isinstance(data, dict) else None
    try:
        data = fetch_json(repo_url)
    except Exception:  # noqa: BLE001 - 注入抓取函数任何异常均按订阅失败计
        return None
    return data if isinstance(data, dict) else None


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
    # ADR-724：校验在派发之前——url/抓取函数/上限/信任参数
    # 毒化不派发、不冒充（显式传入非 callable 不静默换默认联网）。
    clean_url = _identity(repo_url)
    if not clean_url:
        return None
    if fetch_json is not None and not callable(fetch_json):
        return None
    if fetch_text is not None and not callable(fetch_text):
        return None
    clean_max = _clean_max_bytes(max_content_bytes)
    json_fetcher = fetch_json or default_fetch_json(clean_max)
    text_fetcher = fetch_text or default_fetch_text(clean_max)
    raw = _load_raw_manifest(clean_url, json_fetcher)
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
        and any(
            isinstance(r, dict) and r.get("pubkey") == pubkey
            for r in revocations[:_MAX_SCAN_ITEMS]
        )
    )
    decision = decide_manifest_trust(
        current_state=_identity(current_trust_state) or "unverified",
        pinned_pubkey=_identity(pinned_pubkey),
        has_signature=has_signature,
        signature_valid=signature_valid,
        pubkey=pubkey,
        pubkey_revoked=pubkey_revoked,
    )
    return HubSubscription(
        url=clean_url,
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
