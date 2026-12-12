"""OTT SDK：联邦注册表索引只读客户端（D1-part2）。

解析并列出注册表索引（``registry.json``）里的 hub，供客户端发现页
只读展示。本模块是“发现”层，不是“信任”层：

- 只读：解析、校验、排序、列出；不订阅、不写盘、不改任何信任状态。
  订阅仍走既有流程（``hub_client.subscribe`` + TOFU + 用户显式确认）。
- 签名判定：索引自带的 ``trust`` 签名按 manifest 同口径验签（去掉
  trust 后的 canonical JSON，见 ``ott_sdk.manifest``）；``trust.required``
  为 true 且签名无效/缺失时，整份索引拒绝（``fetch_registry_index``
  返回 None）。为 false 时照常展示，调用方凭 ``signature_status``
  标注“未签名”。
- 排序：active 在前，unmaintained 在后（降级展示）；suspended 默认
  不列出（除名只改索引、不删对方仓库，见 hub 仓 TAKEDOWN.md），调用
  方显式要求时才返回。
- 背书数（D3-part1，见 ``ott_sdk.endorsements``）：``RegistryHub.endorsements``
  是**验签通过**的背书数——背书人须为已列 hub、不许自背书、去重、目标指纹
  须与登记一致、签名须验过背书消息。伪造背书只记入
  ``endorsements_invalid``，不拒绝整份索引、不抬高展示数。背书人名单
  （D3-part2）：``RegistryHub.endorsed_by`` 是验签通过的背书人 repo_id
  （已排序），供发现页展示“由谁背书”；无效背书只有计数、没有名单。
- 抓取：默认标准库 urllib（10 秒超时、1 MB 上限），调用方可注入自己
  的抓取函数；任何抓取/解析失败一律返回 None，不向上传播。
- 认领（ADR-465）：索引顶层可选 ``claims``——注册表把 hub 的认领登记
  再发布为 ``(repo_id, source_id, claimed_by, since)``，客户端据此显示
  认领中间态（源被认领、但 manifest 的 ``rights.status`` 还没从
  ``unmaintained`` 改回 ``active`` 时显示“已认领”）。解析是严格口径
  （与 ipfs_cid 同款）：形状错、handle 非法、日期非法、repo_id 不是
  已列 hub、重复认领一律拒绝整份索引。``since`` 只验格式（合法日期），
  不验“不晚于今天”（客户端时钟可能有偏差，不晚于今天由 hub 发布时
  把关）。

校验口径与 hub 仓 ``tools/registry_check.py`` 一一对应（必填字段、
https manifest_url、64 位 hex 公钥指纹、128 位 hex 签名、状态枚举、
repo_id 去重），索引在发布时已过同一道门，客户端再验一遍是纵深防御。
"""

from __future__ import annotations

import re
import urllib.error
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date as _date

from .endorsements import summarize_endorsements
from .limits import (
    MAX_DESCRIPTION_CHARS,
    MAX_ENDORSEMENTS_PER_HUB,
    MAX_HUB_MIRRORS,
    MAX_NAME_CHARS,
    MAX_REGISTRY_CLAIMS,
    MAX_REGISTRY_HUBS,
    capped_tags,
    truncate_text,
)
from .http_body import FetchDeadline, read_limited, urlopen_with_redirect_policy
from .json_guard import bounded_json_loads
from .manifest import verify_manifest_signature
from .normalize import is_valid_ipfs_cid

REGISTRY_PROTOCOL = "ott-registry"
REGISTRY_VERSION = "1.0"
DEFAULT_REGISTRY_URL = "https://raw.githubusercontent.com/whynusn/ott-source-hub/main/registry/registry.json"
MAX_REGISTRY_BYTES = 1_000_000

REGISTRY_STATUSES: frozenset[str] = frozenset({"active", "suspended", "unmaintained"})

# 签名状态取值（RegistryIndex.signature_status 的全部合法值）。
SIGNATURE_STATUSES: frozenset[str] = frozenset(
    {"signed-valid", "signed-invalid", "unsigned"}
)

FetchJson = Callable[[str], dict | None]

# ADR-705：远端形状值域（防毒化封顶，非业务配额；与 ADR-704 manifest 同口径）。
MAX_IDENTITY_CHARS = 4096
MAX_URL_CHARS = 4096


def _has_surrogate(text: str) -> bool:
    return any(0xD800 <= ord(ch) <= 0xDFFF for ch in text)


def _identity(value: object) -> str:
    """身份字段：非空 str 且不超界才保留（超界回空，不截断防碰撞）。

    ADR-724：strip 后保留（``" h1 "`` 与 ``"h1"`` 此前是两个
    身份、去重绕过）；代理字符整串拒绝。
    """
    if not isinstance(value, str):
        return ""
    text = value.strip()
    if not text or len(text) > MAX_IDENTITY_CHARS or _has_surrogate(text):
        return ""
    return text


def _text(value: object, max_chars: int, fallback: str = "") -> str:
    """展示文本只认 str（容器不 str() 垃圾化），截断到上限。

    ADR-724：代理字符替换为 U+FFFD，不原样驻留下游编码裸崩。
    """
    if not isinstance(value, str) or not value:
        return fallback
    text = truncate_text(value, max_chars)
    if _has_surrogate(text):
        text = "".join("\ufffd" if 0xD800 <= ord(ch) <= 0xDFFF else ch for ch in text)
    return text


MAX_COUNT = 10**9


def _clean_count(value: object) -> int:
    """计数只认非 bool int，钳 [0, MAX_COUNT]（假计数不冒充）。"""
    if isinstance(value, bool) or not isinstance(value, int):
        return 0
    return min(max(value, 0), MAX_COUNT)


def _clean_str_tuple(value: object, cap: int) -> tuple[str, ...]:
    """字符串元组清洗：只认 list/tuple（str 不逐字拆、dict 不取键）。"""
    if not isinstance(value, (list, tuple)):
        return ()
    result: list[str] = []
    for item in value:
        text = _identity(item)
        if text:
            result.append(text)
            if len(result) >= cap:
                break
    return tuple(result)


def _bounded_echo(value: object) -> str:
    text = repr(value)
    return text if len(text) <= 128 else text[:128] + "…"


def _bool_flag(value: object) -> bool:
    """布尔标志只认明确形态：bool("false") 为 True 会反转 trust.required。"""
    if isinstance(value, bool):
        return value
    if isinstance(value, int) and value in (0, 1):
        return bool(value)
    if isinstance(value, str):
        return value.strip().lower() in ("true", "1")
    return False


class RegistryError(ValueError):
    """注册表索引形状非法（字段缺失、格式错误、repo_id 重复等）。"""


def _clean_tags_tuple(value: object) -> tuple[str, ...]:
    """tags/languages 清洗：list/tuple 里的展示串，截断封顶。"""
    if not isinstance(value, (list, tuple)):
        return ()
    result: list[str] = []
    for item in value:
        if isinstance(item, str) and item.strip():
            result.append(_text(item, 128))
            if len(result) >= 64:
                break
    return tuple(result)


def _is_https_url(value: object) -> bool:
    # ADR-724：空白/控制/代理字符与空 host 整串拒绝（此前
    # "https://exa mple.com/\ud800" 照常登记、抓取层裸崩）。
    if not isinstance(value, str):
        return False
    if not value.startswith("https://") or not (
        len("https://") < len(value) <= MAX_URL_CHARS
    ):
        return False
    if _has_surrogate(value) or any(
        ch.isspace() or ord(ch) < 0x20 or ord(ch) == 0x7F for ch in value
    ):
        return False
    host = value[len("https://") :].split("/")[0].split("?")[0].split("#")[0]
    return bool(host) and "@" not in host


def _is_hex(value: object, length: int) -> bool:
    return (
        isinstance(value, str)
        and len(value) == length
        and all(c in "0123456789abcdef" for c in value)
    )


@dataclass(frozen=True)
class RegistryHub:
    """注册表里的一条 hub（只读快照，不含任何信任判定）。"""

    repo_id: str
    name: str
    manifest_url: str
    pubkey_fingerprint: str
    status: str
    description: str = ""
    tags: tuple[str, ...] = ()
    languages: tuple[str, ...] = ()
    mirrors: tuple[str, ...] = ()
    # ADR-463：IPFS 第四镜像通道——该 hub 仓库树的目录 CID（可选，None =
    # 未声明）。客户端据此经公开网关取 manifest 与条目；CID 由维护者
    # pin 后写入，客户端只读、不 mint、不验证 pin 状态。
    ipfs_cid: str | None = None
    # endorsements = 验签通过的背书数（D3-part1，见 ott_sdk.endorsements）：
    # 伪造/未知背书人/自背书/重复/指纹过期一律不计入，只留在
    # endorsements_raw / endorsements_invalid 里供复核。客户端展示用
    # 这个数——“被 N 个 hub 背书”里的 N 必须是验过的 N。
    # endorsed_by（D3-part2）：验签通过的背书人 repo_id（已排序），供发现页
    # 展示“由谁背书”；无效背书只有计数，没有名单（不给伪造者曝光位）。
    endorsements: int = 0
    endorsements_raw: int = 0
    endorsements_invalid: int = 0
    endorsed_by: tuple[str, ...] = ()
    maintainer_name: str = ""

    def __post_init__(self) -> None:
        # ADR-724：直达构造毒化不驻留。身份整串拒绝回空、展示
        # 截断、容器只认 list/tuple（str 不逐字拆、dict 不取键）、
        # 计数只认非 bool int 钳界；未知 status 降级 unmaintained
        # （不冒充 active，list_hubs 仍列出降级展示）。
        repo_id = _identity(self.repo_id)
        object.__setattr__(self, "repo_id", repo_id)
        object.__setattr__(self, "name", _text(self.name, MAX_NAME_CHARS, repo_id))
        object.__setattr__(
            self,
            "manifest_url",
            self.manifest_url if _is_https_url(self.manifest_url) else "",
        )
        object.__setattr__(
            self,
            "pubkey_fingerprint",
            self.pubkey_fingerprint if _is_hex(self.pubkey_fingerprint, 64) else "",
        )
        object.__setattr__(
            self,
            "status",
            self.status
            if isinstance(self.status, str) and self.status in REGISTRY_STATUSES
            else "unmaintained",
        )
        object.__setattr__(
            self, "description", _text(self.description, MAX_DESCRIPTION_CHARS)
        )
        object.__setattr__(self, "tags", _clean_tags_tuple(self.tags))
        object.__setattr__(self, "languages", _clean_tags_tuple(self.languages))
        mirrors = (
            tuple(m for m in self.mirrors if _is_https_url(m))[:MAX_HUB_MIRRORS]
            if isinstance(self.mirrors, (list, tuple))
            else ()
        )
        object.__setattr__(self, "mirrors", mirrors)
        object.__setattr__(
            self,
            "ipfs_cid",
            self.ipfs_cid
            if isinstance(self.ipfs_cid, str) and is_valid_ipfs_cid(self.ipfs_cid)
            else None,
        )
        object.__setattr__(self, "endorsements", _clean_count(self.endorsements))
        object.__setattr__(
            self, "endorsements_raw", _clean_count(self.endorsements_raw)
        )
        object.__setattr__(
            self, "endorsements_invalid", _clean_count(self.endorsements_invalid)
        )
        object.__setattr__(
            self,
            "endorsed_by",
            _clean_str_tuple(self.endorsed_by, MAX_ENDORSEMENTS_PER_HUB),
        )
        object.__setattr__(
            self, "maintainer_name", _text(self.maintainer_name, MAX_NAME_CHARS)
        )


@dataclass(frozen=True)
class RegistryClaim:
    """注册表里的一条源认领（ADR-465：认领中间态发布通道）。

    ``(repo_id, source_id)`` 定位 manifest 里的一条源；``claimed_by`` 是
    认领人的 GitHub handle；``since`` 是认领日期（YYYY-MM-DD）。单一事实
    源是 hub 仓的 ``claims.json``，注册表只是再发布；``note``（内部备注）
    不进注册表。
    """

    repo_id: str
    source_id: str
    claimed_by: str
    since: str

    def __post_init__(self) -> None:
        # ADR-724：直达构造毒化不驻留（身份整串拒绝回空、handle
        # 与日期形状非法回空；find_claim 只认清洗后仍完整的认领）。
        object.__setattr__(self, "repo_id", _identity(self.repo_id))
        object.__setattr__(self, "source_id", _identity(self.source_id))
        object.__setattr__(
            self,
            "claimed_by",
            self.claimed_by
            if isinstance(self.claimed_by, str)
            and _CLAIM_HANDLE_RE.fullmatch(self.claimed_by)
            else "",
        )
        since = ""
        if isinstance(self.since, str) and len(self.since) == 10:
            try:
                if _date.fromisoformat(self.since).isoformat() == self.since:
                    since = self.since
            except ValueError:
                since = ""
        object.__setattr__(self, "since", since)


def _clean_hub(value: object) -> RegistryHub:
    """一条 hub 重构清洗（构造后直写毒化在消费面同样不驻留）。"""
    if not isinstance(value, RegistryHub):
        return RegistryHub(
            repo_id="",
            name="",
            manifest_url="",
            pubkey_fingerprint="",
            status="suspended",
        )
    return RegistryHub(
        repo_id=value.repo_id,
        name=value.name,
        manifest_url=value.manifest_url,
        pubkey_fingerprint=value.pubkey_fingerprint,
        status=value.status,
        description=value.description,
        tags=value.tags,
        languages=value.languages,
        mirrors=value.mirrors,
        ipfs_cid=value.ipfs_cid,
        endorsements=value.endorsements,
        endorsements_raw=value.endorsements_raw,
        endorsements_invalid=value.endorsements_invalid,
        endorsed_by=value.endorsed_by,
        maintainer_name=value.maintainer_name,
    )


def _clean_hubs(value: object) -> tuple[RegistryHub, ...]:
    if not isinstance(value, (list, tuple)):
        return ()
    return tuple(
        _clean_hub(item)
        for item in value[:MAX_REGISTRY_HUBS]
        if isinstance(item, RegistryHub)
    )


def _clean_claim(value: object) -> RegistryClaim:
    if not isinstance(value, RegistryClaim):
        return RegistryClaim(repo_id="", source_id="", claimed_by="", since="")
    return RegistryClaim(
        repo_id=value.repo_id,
        source_id=value.source_id,
        claimed_by=value.claimed_by,
        since=value.since,
    )


def _clean_claims(value: object) -> tuple[RegistryClaim, ...]:
    if not isinstance(value, (list, tuple)):
        return ()
    return tuple(
        _clean_claim(item)
        for item in value[:MAX_REGISTRY_CLAIMS]
        if isinstance(item, RegistryClaim)
    )


def _clean_index(value: object) -> RegistryIndex:
    """索引重构清洗：非索引回空形状（trust 不冒充、签名 unsigned）。"""
    if not isinstance(value, RegistryIndex):
        return RegistryIndex(
            registry_id="",
            name="",
            updated_at="",
            hubs=(),
            trust_required=False,
            signature_status="unsigned",
            claims=(),
        )
    status = (
        value.signature_status
        if isinstance(value.signature_status, str)
        and value.signature_status in SIGNATURE_STATUSES
        else "unsigned"
    )
    return RegistryIndex(
        registry_id=value.registry_id,
        name=value.name,
        updated_at=value.updated_at,
        hubs=value.hubs,
        trust_required=value.trust_required,
        signature_status=status,
        claims=value.claims,
    )


@dataclass(frozen=True)
class RegistryIndex:
    """一份解析通过的注册表索引。"""

    registry_id: str
    name: str
    updated_at: str
    hubs: tuple[RegistryHub, ...]
    trust_required: bool
    signature_status: str
    # ADR-465：源认领（可选，缺失 = 该注册表不发布认领，旧索引保持兼容）。
    claims: tuple[RegistryClaim, ...] = ()

    def __post_init__(self) -> None:
        # signature_status 取值集以 SIGNATURE_STATUSES 为单一事实源（ADR-646）。
        if not isinstance(self.signature_status, str) or (
            self.signature_status not in SIGNATURE_STATUSES
        ):
            raise RegistryError(
                f"signature_status must be one of {sorted(SIGNATURE_STATUSES)}"
            )
        # ADR-724：直达构造毒化不驻留。trust_required 只认真 True
        # （"false" 此前 truthy 冒充强制验签/或反之驻留展示）；
        # hubs/claims 只认 list/tuple 里的同类实例并逐条重构清洗
        # （str 不逐字拆、dict 不取键、别名拷贝断开），封顶。
        registry_id = _identity(self.registry_id)
        object.__setattr__(self, "registry_id", registry_id)
        object.__setattr__(self, "name", _text(self.name, MAX_NAME_CHARS, registry_id))
        object.__setattr__(self, "updated_at", _text(self.updated_at, 128))
        object.__setattr__(self, "hubs", _clean_hubs(self.hubs))
        object.__setattr__(self, "trust_required", self.trust_required is True)
        object.__setattr__(self, "claims", _clean_claims(self.claims))


def _parse_hub(data: object, index: int) -> tuple[RegistryHub, list[dict], int]:
    """解析一条 hub：形状校验 + 原始背书列表（验签在第二遍做）。

    背书验签需要全索引的指纹表（背书人必须是已列 hub），所以本函数只做
    形状校验并原样带回背书列表；``parse_registry_index`` 建好指纹表后
    再调 ``summarize_endorsements`` 填 ``endorsements`` 三字段。
    """
    if not isinstance(data, dict):
        raise RegistryError(f"hubs[{index}]: not an object")
    for field in ("repo_id", "name", "manifest_url", "pubkey_fingerprint", "status"):
        if field not in data:
            raise RegistryError(f"hubs[{index}]: missing required field {field!r}")
    if not _is_https_url(data.get("manifest_url")):
        raise RegistryError(f"hubs[{index}]: manifest_url must be an https URL")
    if not _is_hex(data.get("pubkey_fingerprint"), 64):
        raise RegistryError(
            f"hubs[{index}]: pubkey_fingerprint must be 64 lowercase hex chars"
        )
    repo_id = _identity(data.get("repo_id"))
    if not repo_id:
        raise RegistryError(
            f"hubs[{index}]: repo_id must be a non-empty string "
            f"of at most {MAX_IDENTITY_CHARS} chars"
        )
    status = data.get("status")
    # ADR-705：容器 status 对 frozenset 做 in 判定抛 TypeError（unhashable），
    # 穿透 fetch_registry_index 只捕 RegistryError 的兜底打崩发现页。
    if not isinstance(status, str) or status not in REGISTRY_STATUSES:
        raise RegistryError(
            f"hubs[{index}]: status must be one of {sorted(REGISTRY_STATUSES)}"
        )
    mirrors = data.get("mirrors", [])
    # ADR-724：先界后扫，巨型 mirrors 列表不全量 any 扫描。
    if not isinstance(mirrors, list):
        raise RegistryError(f"hubs[{index}]: mirrors must be https URLs")
    if len(mirrors) > MAX_HUB_MIRRORS:
        raise RegistryError(f"hubs[{index}]: too many mirrors")
    if any(not _is_https_url(m) for m in mirrors):
        raise RegistryError(f"hubs[{index}]: mirrors must be https URLs")
    # ADR-463：ipfs_cid 可选；一旦声明必须是合法 CID（注册表解析是严格
    # 口径，与 mirrors/status 一致，坏值拒绝整份索引）。
    ipfs_cid = data.get("ipfs_cid")
    if ipfs_cid is not None and (
        not isinstance(ipfs_cid, str) or not is_valid_ipfs_cid(ipfs_cid)
    ):
        raise RegistryError(f"hubs[{index}]: ipfs_cid is not a valid IPFS CID")
    endorsements = data.get("endorsements", [])
    if not isinstance(endorsements, list):
        raise RegistryError(f"hubs[{index}]: endorsements must be a list")
    # ADR-670：超限背书不做形状检查、不验签，summarize 计无效。
    for j, end in enumerate(endorsements[:MAX_ENDORSEMENTS_PER_HUB]):
        if (
            not isinstance(end, dict)
            or "endorser_repo_id" not in end
            or "signature" not in end
        ):
            raise RegistryError(
                f"hubs[{index}] endorsements[{j}]: needs endorser_repo_id and signature"
            )
        if not _is_hex(end["signature"], 128):
            raise RegistryError(
                f"hubs[{index}] endorsements[{j}]: signature must be 128 lowercase hex chars"
            )
    maintainer = data.get("maintainer", {})
    if not isinstance(maintainer, dict):
        raise RegistryError(f"hubs[{index}]: maintainer must be an object")
    return (
        RegistryHub(
            repo_id=repo_id,
            name=_text(data.get("name"), MAX_NAME_CHARS, repo_id),
            manifest_url=str(data["manifest_url"]),
            pubkey_fingerprint=str(data["pubkey_fingerprint"]),
            status=status,
            description=_text(data.get("description"), MAX_DESCRIPTION_CHARS),
            tags=tuple(capped_tags(data.get("tags"))),
            languages=tuple(capped_tags(data.get("languages"))),
            mirrors=tuple(str(m) for m in mirrors),
            ipfs_cid=str(ipfs_cid) if isinstance(ipfs_cid, str) else None,
            maintainer_name=_text(maintainer.get("name"), MAX_NAME_CHARS),
        ),
        # ADR-724：只拷贝封顶内背书（超限只记总数计无效，
        # 不把巨型列表全量 dict 拷贝物化）。
        [dict(end) for end in endorsements[:MAX_ENDORSEMENTS_PER_HUB]],
        len(endorsements),
    )


def signature_status(data: dict) -> str:
    """判定一份索引字典的签名状态（不抛异常，形状错误也只返回状态）。

    ``signed-valid`` / ``signed-invalid`` / ``unsigned``。验签口径与
    manifest 一致：去掉 trust 后的 canonical JSON。
    ADR-724：非 dict 直达回 ``unsigned``，不裸崩。
    """
    if not isinstance(data, dict):
        return "unsigned"
    trust = data.get("trust")
    if not isinstance(trust, dict):
        return "unsigned"
    pubkey = trust.get("pubkey")
    sig = trust.get("signature")
    if not pubkey or not sig:
        return "unsigned"
    if not isinstance(pubkey, str) or not isinstance(sig, str):
        return "signed-invalid"
    try:
        valid = verify_manifest_signature(data, pubkey, sig)
    except Exception:
        return "signed-invalid"
    return "signed-valid" if valid else "signed-invalid"


_CLAIM_HANDLE_RE = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?")


def _parse_claims(data: object, repo_ids: set[str]) -> tuple[RegistryClaim, ...]:
    """解析顶层 claims（ADR-465，严格口径）。

    claims 缺失 = 不发布认领（旧索引兼容）；一旦出现就全量校验：每条须
    为对象、四字段齐全且为非空字符串、无多余键；claimed_by 须为合法
    GitHub handle；since 须为合法 YYYY-MM-DD 日期（只验格式，不验未来，
    见模块 docstring）；repo_id 必须是已列 hub；同一 (repo_id, source_id)
    只许一条。任一非法即 raise RegistryError（整份索引拒绝，与
    ipfs_cid 同款严格口径）。
    """
    claims = data.get("claims") if isinstance(data, dict) else None
    if claims is None:
        return ()
    if not isinstance(claims, list):
        raise RegistryError("claims must be a list")
    if len(claims) > MAX_REGISTRY_CLAIMS:
        raise RegistryError("too many claims")
    seen: set[tuple[str, str]] = set()
    parsed: list[RegistryClaim] = []
    for i, claim in enumerate(claims):
        prefix = f"claims[{i}]"
        if not isinstance(claim, dict):
            raise RegistryError(f"{prefix}: not an object")
        # ADR-724：混合类型键 sorted 裸崩 TypeError、巨型键名
        # 回显无界——只报个数与有界样本。
        extra = [
            key
            for key in claim
            if key not in ("repo_id", "source_id", "claimed_by", "since")
        ]
        if extra:
            raise RegistryError(
                f"{prefix}: unknown fields {_bounded_echo(extra[:4])}"
                f" ({len(extra)} total)"
            )
        for field in ("repo_id", "source_id", "claimed_by", "since"):
            if field not in claim:
                raise RegistryError(f"{prefix}: missing required field {field!r}")
            if not isinstance(claim[field], str) or not claim[field]:
                raise RegistryError(f"{prefix}: {field} must be a non-empty string")
        if len(claim["source_id"]) > MAX_IDENTITY_CHARS or _has_surrogate(
            claim["source_id"]
        ):
            raise RegistryError(
                f"{prefix}: source_id exceeds {MAX_IDENTITY_CHARS} chars"
            )
        if claim["repo_id"] not in repo_ids:
            raise RegistryError(
                f"{prefix}: repo_id {_bounded_echo(claim['repo_id'])}"
                " is not a listed hub"
            )
        key = (claim["repo_id"], claim["source_id"])
        if key in seen:
            raise RegistryError(f"{prefix}: duplicate claim for {_bounded_echo(key)}")
        seen.add(key)
        if not _CLAIM_HANDLE_RE.fullmatch(claim["claimed_by"]):
            raise RegistryError(
                f"{prefix}: claimed_by {_bounded_echo(claim['claimed_by'])}"
                " is not a valid GitHub handle"
            )
        since = claim["since"]
        try:
            parsed_date = _date.fromisoformat(since)
        except ValueError:
            raise RegistryError(
                f"{prefix}: since {_bounded_echo(since)} is not a valid date"
            ) from None
        if since != parsed_date.isoformat():
            raise RegistryError(
                f"{prefix}: since must be YYYY-MM-DD: {_bounded_echo(since)}"
            )
        parsed.append(
            RegistryClaim(
                repo_id=claim["repo_id"],
                source_id=claim["source_id"],
                claimed_by=claim["claimed_by"],
                since=since,
            )
        )
    return tuple(parsed)


def find_claim(
    index: RegistryIndex, repo_id: str, source_id: str
) -> RegistryClaim | None:
    """查一条源的认领（ADR-465）：按 (repo_id, source_id) 匹配，未认领返回 None。

    ADR-724：身份参数毒化（非 str/超长/代理/空白填充）回 None；
    索引与认领在消费面重构清洗，构造后直写毒化不冒充认领。
    """
    clean_repo = _identity(repo_id)
    clean_source = _identity(source_id)
    if not clean_repo or not clean_source:
        return None
    if clean_repo != repo_id or clean_source != source_id:
        return None
    for claim in _clean_index(index).claims:
        if claim.repo_id == clean_repo and claim.source_id == clean_source:
            return claim
    return None


def parse_registry_index(data: object) -> RegistryIndex:
    """解析并校验一份注册表索引字典；非法时 raise RegistryError。"""
    if not isinstance(data, dict):
        raise RegistryError("registry root: not an object")
    for field in (
        "protocol",
        "version",
        "type",
        "registry_id",
        "name",
        "updated_at",
        "hubs",
    ):
        if field not in data:
            raise RegistryError(f"missing required field {field!r}")
    if data.get("protocol") != REGISTRY_PROTOCOL:
        raise RegistryError("protocol must be 'ott-registry'")
    if data.get("version") != REGISTRY_VERSION:
        raise RegistryError("version must be '1.0'")
    if data.get("type") != "registry":
        raise RegistryError("type must be 'registry'")
    hubs = data.get("hubs")
    if not isinstance(hubs, list) or not hubs:
        raise RegistryError("hubs must be a non-empty list")
    if len(hubs) > MAX_REGISTRY_HUBS:
        raise RegistryError("too many hubs")
    seen: set[str] = set()
    parsed: list[RegistryHub] = []
    raw_endorsements: list[tuple[list[dict], int]] = []
    for i, hub in enumerate(hubs):
        entry, raw, raw_total = _parse_hub(hub, i)
        if entry.repo_id in seen:
            raise RegistryError(
                f"hubs[{i}]: duplicate repo_id {_bounded_echo(entry.repo_id)}"
            )
        seen.add(entry.repo_id)
        parsed.append(entry)
        raw_endorsements.append((raw, raw_total))
    # 第二遍：背书验签（D3-part1）。背书人必须是已列 hub，验签要全索引
    # 的指纹表；验不过的只记无效数，不拒绝整份索引。
    fingerprints = {h.repo_id: h.pubkey_fingerprint for h in parsed}
    verified: list[RegistryHub] = []
    for entry, (raw, raw_total) in zip(parsed, raw_endorsements):
        summary = summarize_endorsements(
            raw,
            target_repo_id=entry.repo_id,
            target_pubkey_fingerprint=entry.pubkey_fingerprint,
            fingerprints_by_repo_id=fingerprints,
        )
        verified.append(
            RegistryHub(
                repo_id=entry.repo_id,
                name=entry.name,
                manifest_url=entry.manifest_url,
                pubkey_fingerprint=entry.pubkey_fingerprint,
                status=entry.status,
                description=entry.description,
                tags=entry.tags,
                languages=entry.languages,
                mirrors=entry.mirrors,
                ipfs_cid=entry.ipfs_cid,
                endorsements=summary.verified_count,
                endorsements_raw=raw_total,
                # 超限部分未物化拷贝，计无效（ADR-670 口径不变）。
                endorsements_invalid=summary.invalid
                + max(0, raw_total - MAX_ENDORSEMENTS_PER_HUB),
                endorsed_by=summary.verified_endorsers,
                maintainer_name=entry.maintainer_name,
            )
        )
    parsed = verified
    trust = data.get("trust")
    trust_required = False
    if trust is not None:
        if not isinstance(trust, dict):
            raise RegistryError("trust must be an object")
        pubkey = trust.get("pubkey")
        if pubkey is not None and not _is_hex(pubkey, 64):
            raise RegistryError("trust.pubkey must be 64 lowercase hex chars")
        sig = trust.get("signature")
        if sig is not None and not _is_hex(sig, 128):
            raise RegistryError("trust.signature must be 128 lowercase hex chars")
        trust_required = _bool_flag(trust.get("required", False))
        if trust_required and not (pubkey and sig):
            raise RegistryError(
                "trust.required is true but pubkey/signature is missing"
            )
    registry_id = _identity(data.get("registry_id"))
    if not registry_id:
        raise RegistryError(
            f"registry_id must be a non-empty string "
            f"of at most {MAX_IDENTITY_CHARS} chars"
        )
    return RegistryIndex(
        registry_id=registry_id,
        name=_text(data.get("name"), MAX_NAME_CHARS, registry_id),
        updated_at=_text(data.get("updated_at"), 128),
        hubs=tuple(parsed),
        trust_required=trust_required,
        signature_status=signature_status(data),
        # ADR-465：claims 在 hub 列表解析之后验（repo_id 须是已列 hub）。
        claims=_parse_claims(data, {h.repo_id for h in parsed}),
    )


def list_hubs(
    index: RegistryIndex, *, include_suspended: bool = False
) -> list[RegistryHub]:
    """列出可展示的 hub：active 在前，unmaintained 在后。

    suspended 默认不列出（除名只改索引，客户端隐藏并提示已订阅用户复核）；
    ``include_suspended=True`` 时排在最后，仅供复核/审计用。

    ADR-724：include_suspended 只认真 True（"false" 此前 truthy
    把除名 hub 列出）；索引消费面重构清洗。
    """
    rank = {"active": 0, "unmaintained": 1, "suspended": 2}
    include = include_suspended is True
    hubs = [h for h in _clean_index(index).hubs if include or h.status != "suspended"]
    return sorted(hubs, key=lambda h: (rank.get(h.status, 3), h.repo_id))


def registry_claim_to_dict(claim: RegistryClaim) -> dict:
    """一条认领 → QML/JSON 可用的 plain dict（只读快照）。"""
    claim = _clean_claim(claim)
    return {
        "repo_id": claim.repo_id,
        "source_id": claim.source_id,
        "claimed_by": claim.claimed_by,
        "since": claim.since,
    }


def registry_hub_to_dict(hub: RegistryHub) -> dict:
    """hub → QML/JSON 可用的 plain dict（只读快照，不含信任判定）。"""
    hub = _clean_hub(hub)
    return {
        "repo_id": hub.repo_id,
        "name": hub.name,
        "manifest_url": hub.manifest_url,
        "pubkey_fingerprint": hub.pubkey_fingerprint,
        "status": hub.status,
        "description": hub.description,
        "tags": list(hub.tags),
        "languages": list(hub.languages),
        "mirrors": list(hub.mirrors),
        "ipfs_cid": hub.ipfs_cid,
        "endorsements": hub.endorsements,
        "endorsements_raw": hub.endorsements_raw,
        "endorsements_invalid": hub.endorsements_invalid,
        "endorsed_by": list(hub.endorsed_by),
        "maintainer": hub.maintainer_name,
    }


def registry_index_to_dict(index: RegistryIndex) -> dict:
    """索引 → QML/JSON 可用的 plain dict（含签名状态、hub 列表与认领）。"""
    index = _clean_index(index)
    return {
        "registry_id": index.registry_id,
        "name": index.name,
        "updated_at": index.updated_at,
        "trust_required": index.trust_required,
        "signature_status": index.signature_status,
        "hubs": [registry_hub_to_dict(h) for h in list_hubs(index)],
        "claims": [registry_claim_to_dict(c) for c in index.claims],
    }


def default_fetch_registry_json(url: str) -> dict | None:
    """默认抓取：标准库 urllib，10 秒超时、1 MB 上限、受控重定向
    （ADR-665：不降级、不跳私网/file://）；失败返回 None。

    ADR-724：url 毒化（非 str/超长/代理/空白）在派发前回 None。
    """
    if (
        not isinstance(url, str)
        or not url
        or len(url) > MAX_URL_CHARS
        or _has_surrogate(url)
        or any(ch.isspace() or ord(ch) < 0x20 for ch in url)
    ):
        return None
    try:
        # ADR-666：连接/重定向/读体共享总时长预算。
        deadline = FetchDeadline()
        with urlopen_with_redirect_policy(
            url, timeout=min(10.0, max(deadline.remaining(), 0.001))
        ) as response:
            # ADR-663：有界读，1 MB 上限边读边停。
            raw = read_limited(response, MAX_REGISTRY_BYTES, deadline=deadline)
    except (OSError, ValueError, urllib.error.URLError):
        return None
    if raw is None:
        return None
    try:
        data = bounded_json_loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None
    return data if isinstance(data, dict) else None


def fetch_registry_index(
    url: str = DEFAULT_REGISTRY_URL,
    fetch_json: FetchJson | None = None,
) -> RegistryIndex | None:
    """拉取并解析一份注册表索引；任何失败返回 None。

    ``trust.required`` 为 true 且签名无效/缺失时整份拒绝（返回 None）；
    为 false 时接受并由 ``signature_status`` 标注签名状态，调用方展示。
    """
    # ADR-724：校验在派发之前——url 毒化不进抓取函数，
    # fetch_json 非 callable 不冒充默认抓取。
    if (
        not isinstance(url, str)
        or not url
        or len(url) > MAX_URL_CHARS
        or _has_surrogate(url)
    ):
        return None
    if fetch_json is not None and not callable(fetch_json):
        return None
    fetch = fetch_json or default_fetch_registry_json
    try:
        data = fetch(url)
    except Exception:
        return None
    if not isinstance(data, dict):
        return None
    try:
        index = parse_registry_index(data)
    except RegistryError:
        return None
    if index.trust_required and index.signature_status != "signed-valid":
        return None
    return index
