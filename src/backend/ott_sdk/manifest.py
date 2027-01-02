"""OTT SDK：manifest 纯核心（Phase 3b-part1）。

边界：纯 Python，无 Qt、无应用配置、无网络、无日志。依赖仅标准库 +
cryptography（Ed25519 验签）。本包可被第三方客户端直接引用；
typetype 内部通过 integration.ott_repo_manifest 的薄转发继续使用，
待后续批次再收敛调用方。

内容：manifest 校验与归一化（validate_repo_manifest）、canonical
JSON 哈希（manifest_hash）、Ed25519 签名校验
（verify_manifest_signature，签名对象为剔除 trust 字段的 canonical
JSON，与生产方签发口径一致）。
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from .limits import (
    MAX_CLIENT_FEATURES,
    MAX_DESCRIPTION_CHARS,
    MAX_LABEL_CHARS,
    MAX_MANIFEST_MIRRORS,
    MAX_MANIFEST_REVOCATIONS,
    MAX_MANIFEST_SOURCES,
    MAX_NAME_CHARS,
    MAX_PERMISSION_ENTRIES,
    MAX_SOURCE_ENDPOINTS,
    MAX_TAG_CHARS,
    capped_tags,
    truncate_text,
)
from .normalize import is_valid_ipfs_cid

# D6 源级 rights 取值（与 open-typing-texts spec/schemas/ott-repo.schema.json
# $defs.sourceRights 同源；客户端侧宽容归一化，非法值回退缺省而非丢源）
# ADR-462（ADR-009 part2）：加 "unmaintained"——无人认领的源继续服务、
# 降级展示（hub 仓 tools/hub.py 的 RIGHTS_STATUSES 同款）。
RIGHTS_LICENSES = frozenset(
    {
        "CC0",
        "public-domain",
        "CC-BY",
        "CC-BY-SA",
        "original",
        "mixed",
        "unknown",
    }
)
RIGHTS_STATUSES = frozenset({"active", "disputed", "taken-down", "unmaintained"})

# ADR-704：远端形状值域（防毒化封顶，非业务配额）。
MAX_PRIORITY = 10**6
MAX_MANIFEST_COUNT = 10**15
MAX_IDENTITY_CHARS = 4096
MAX_URL_CHARS = 4096
MAX_TRUST_CHARS = 4096


def _priority(value: object) -> int:
    """priority 单点：只认非 bool int / 整值有限 float / ASCII 数字串。

    此前 mirror 用 ``str(v).isdigit()`` 守卫后裸 ``int()``：上标数字
    "²" isdigit 为真却 int 抛 ValueError、5000 位数字串撞转换上限，
    一份毒化 manifest 让联邦构建整体崩且毒化缓存每次读重崩。
    非法回 1，合法钳 [1, MAX_PRIORITY]。
    """
    if isinstance(value, bool):
        return 1
    if isinstance(value, int):
        return min(max(value, 1), MAX_PRIORITY)
    if isinstance(value, float):
        if value != value or value in (float("inf"), float("-inf")):
            return 1
        return min(max(int(value), 1), MAX_PRIORITY)
    if isinstance(value, str):
        text = value.strip()
        if text and all("0" <= c <= "9" for c in text):
            if len(text) > 7:
                return MAX_PRIORITY
            return min(max(int(text), 1), MAX_PRIORITY)
    return 1


def _bool_flag(value: object, default: bool) -> bool:
    """布尔标志单点：只认 bool 与明确形态，容器/垃圾回 default。

    ``bool("false")`` 为 True——停用源/免凭据声明被字符串形态反转。
    """
    if isinstance(value, bool):
        return value
    if isinstance(value, int) and value in (0, 1):
        return bool(value)
    if isinstance(value, str):
        text = value.strip().lower()
        if text in ("true", "1"):
            return True
        if text in ("false", "0"):
            return False
    return default


def _has_surrogate(text: str) -> bool:
    return any(0xD800 <= ord(ch) <= 0xDFFF for ch in text)


def _clean_display(text: str) -> str:
    """展示文本代理字符替换为 U+FFFD（ADR-724：原样驻留下游
    utf-8 编码裸崩；展示字段替换不造身份碰撞）。"""
    if not _has_surrogate(text):
        return text
    return "".join("\ufffd" if 0xD800 <= ord(ch) <= 0xDFFF else ch for ch in text)


def _text(value: object, max_chars: int, fallback: str = "") -> str:
    """展示文本只认 str（容器不 str() 垃圾化），截断到上限。"""
    if not isinstance(value, str) or not value:
        return fallback
    return _clean_display(truncate_text(value, max_chars))


def _identity(value: object, max_chars: int = MAX_IDENTITY_CHARS) -> str:
    """身份字段：非空 str 且不超界才保留（超界回空，不截断防碰撞）。

    ADR-724：代理字符整串拒绝（身份不可替换清洗，替换造碰撞；
    原样保留下游编码裸崩）。
    """
    if not isinstance(value, str):
        return ""
    text = value.strip()
    if not text or len(text) > max_chars or _has_surrogate(text):
        return ""
    return text


def _url(value: object) -> str:
    return _identity(value, MAX_URL_CHARS)


def repo_cache_key(url: str) -> str:
    """派生 repo URL 对应的缓存文件名键。

    ADR-724：url 是身份字段，非 str / 代理字符整串拒绝抛
    ValueError——回退固定键会让毒化 URL 与真实 repo 撞缓存，
    原样 encode 则裸崩 AttributeError/UnicodeEncodeError。
    """
    if not isinstance(url, str) or _has_surrogate(url):
        raise ValueError("repo url must be a string without surrogates")
    digest = hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]
    return f"repo-{digest}"


# ADR-724：canonical JSON 直达面界限（防毒化物化，非业务配额；
# 合法 manifest 字节上限 8 MiB，节点/深度远在界内）。
_MAX_CANONICAL_NODES = 1_000_000
_MAX_CANONICAL_DEPTH = 128


def _canonical_bytes(value: object) -> bytes | None:
    """严格 canonical JSON 字节；毒化形状回 None（不裸崩）。

    只认 JSON 形状：dict（键须 str——int 键与 str 键 canonical
    碰撞）、list/tuple、str（无代理）、bool/None、有限 float、
    有界 int（巨数不物化成十进制串）。NaN/inf 此前产出非 JSON
    canonical 照常出 hash/验签，fail-closed 拒绝。
    """
    nodes = 0
    stack: list[tuple[object, int]] = [(value, 0)]
    while stack:
        item, depth = stack.pop()
        nodes += 1
        if nodes > _MAX_CANONICAL_NODES or depth > _MAX_CANONICAL_DEPTH:
            return None
        if isinstance(item, dict):
            for key, sub in item.items():
                if not isinstance(key, str) or _has_surrogate(key):
                    return None
                stack.append((sub, depth + 1))
        elif isinstance(item, (list, tuple)):
            stack.extend((sub, depth + 1) for sub in item)
        elif isinstance(item, str):
            if _has_surrogate(item):
                return None
        elif isinstance(item, bool) or item is None:
            continue
        elif isinstance(item, int):
            if item.bit_length() > 14285:  # 约 4300 位十进制转换上限
                return None
        elif isinstance(item, float):
            if item != item or item in (float("inf"), float("-inf")):
                return None
        else:
            return None
    try:
        canonical = json.dumps(
            value,
            sort_keys=True,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        )
        return canonical.encode("utf-8")
    except (TypeError, ValueError, RecursionError):
        return None


def manifest_hash(manifest: dict) -> str:
    """manifest 的 sha256（canonical JSON），用作 TUF-lite snapshot 链参照。

    canonical 形式与签名校验一致：sort_keys + ensure_ascii=False + compact
    separators。链式设计（ADR-011 Phase 3.6）：下一版 manifest 的
    ``snapshot_hash`` 必须等于当前已接受 manifest 的此 hash。

    ADR-724：非 dict / 毒化形状整串拒绝抛 ValueError（无失败
    通道时不产出冒充 hash，也不裸崩 TypeError/RecursionError）。
    """
    if not isinstance(manifest, dict):
        raise ValueError("manifest must be an object")
    canonical = _canonical_bytes(manifest)
    if canonical is None:
        raise ValueError("manifest is not canonical-JSON shaped")
    return "sha256:" + hashlib.sha256(canonical).hexdigest()


def _normalize_snapshot_hash(value: str) -> str:
    """归一化 snapshot_hash 用于比较：容忍可选 ``sha256:`` 前缀、大小写。

    生产方与客户端前缀格式不一致时不应误判回滚，故比较前剥离前缀。
    ADR-724：非 str / 超长 / 代理回空串（比较两侧同毒化时
    空串相等不误判回滚，调用方另有形状门）。
    """
    if not isinstance(value, str) or len(value) > MAX_IDENTITY_CHARS:
        return ""
    if _has_surrogate(value):
        return ""
    return value.removeprefix("sha256:").strip().lower()


def _normalize_revocations(value: Any) -> list[dict]:
    """归一化 revocations 列表（ADR-011 Phase 2.7）。

    条目为 dict，可含 ``content_hash``（内容级撤销 → 本地屏蔽）与
    ``pubkey``（key 级撤销 → 信任降级）字段；非法/空条目丢弃。
    """
    if not isinstance(value, list):
        return []
    result: list[dict] = []
    for item in value:
        if not isinstance(item, dict):
            continue
        entry: dict = {}
        ch = _identity(item.get("content_hash"))
        if ch:
            entry["content_hash"] = ch
        pk = _identity(item.get("pubkey"), MAX_TRUST_CHARS)
        if pk:
            entry["pubkey"] = pk
        if entry:
            result.append(entry)
    return result


def validate_repo_manifest(data: Any) -> dict | None:
    """校验并归一化一份 Repo Manifest。

    通过返回 dict（可能补全默认字段），失败返回 None。
    校验规则遵循 repo-manifest-spec.md §Field rules。
    """
    if not isinstance(data, dict):
        return None
    for required in ("protocol", "version", "type", "repo_id", "name"):
        if not isinstance(data.get(required), str) or not data[required].strip():
            return None
    if data["protocol"] != "ott-repo":
        return None
    if data["type"] not in ("repository", "directory"):
        return None
    # ADR-704：身份字段超界整份拒绝（截断造碰撞，见 ADR-670 口径）。
    if not _identity(data["repo_id"]) or not _identity(data["version"], 64):
        return None

    mirrors = data.get("mirrors")
    if not isinstance(mirrors, list) or not mirrors:
        return None
    # ADR-670：集合上限——超限整份拒绝（截断静默丢镜像/源/撤销）。
    if len(mirrors) > MAX_MANIFEST_MIRRORS:
        return None
    raw_sources = data.get("sources")
    if isinstance(raw_sources, list) and len(raw_sources) > MAX_MANIFEST_SOURCES:
        return None
    raw_revocations = data.get("revocations")
    if (
        isinstance(raw_revocations, list)
        and len(raw_revocations) > MAX_MANIFEST_REVOCATIONS
    ):
        return None
    normalized_mirrors = []
    for m in mirrors:
        if not isinstance(m, dict):
            continue
        m_url = _url(m.get("url"))
        if not m_url:
            continue
        normalized_mirrors.append(
            {"url": m_url.rstrip("/"), "priority": _priority(m.get("priority", 1))}
        )
    if not normalized_mirrors:
        return None

    # ADR-463：IPFS 第四镜像通道——仓库树目录 CID（可选）。非法 CID 只丢弃
    # 该字段（防御性回退，与 rights.status 非法回 active 同款口径），不拒
    # 绝整个 manifest：坏 CID 只是通道不可用，不是信任违规。缺失/非法时
    # 键本身不出现——归一化输出必须符合 open-typing-texts 正式 schema，
    # 其 ipfs_cid pattern 不接受空串（跨仓对齐测试锁死）。
    raw_cid = data.get("ipfs_cid")
    ipfs_cid = (
        raw_cid.strip()
        if isinstance(raw_cid, str) and is_valid_ipfs_cid(raw_cid.strip())
        else ""
    )

    sources = data.get("sources")
    if not isinstance(sources, list):
        sources = []
    normalized_sources = [_normalize_source(s) for s in sources if isinstance(s, dict)]
    normalized_sources = [s for s in normalized_sources if s is not None]

    trust = data.get("trust")
    normalized_trust: dict = {}
    if isinstance(trust, dict):
        sig = _identity(trust.get("signature"), MAX_TRUST_CHARS)
        if sig:
            normalized_trust["signature"] = sig
        pubkey = _identity(trust.get("pubkey"), MAX_TRUST_CHARS)
        if pubkey:
            normalized_trust["pubkey"] = pubkey
        normalized_trust["required"] = _bool_flag(trust.get("required"), False)

    requires = data.get("requires")
    normalized_requires: dict = {}
    if isinstance(requires, dict):
        ott_core = _identity(requires.get("ott_core"), 128)
        if ott_core:
            normalized_requires["ott_core"] = ott_core
        feats = requires.get("client_features")
        if isinstance(feats, list):
            normalized_requires["client_features"] = [
                _clean_display(truncate_text(f, MAX_TAG_CHARS))
                for f in feats[:MAX_CLIENT_FEATURES]
                if isinstance(f, str)
            ]

    normalized = {
        "protocol": "ott-repo",
        "version": str(data["version"]).strip(),
        "type": data["type"],
        "repo_id": str(data["repo_id"]).strip(),
        "name": _clean_display(
            truncate_text(str(data["name"]).strip(), MAX_NAME_CHARS)
        ),
        "description": _text(data.get("description"), MAX_DESCRIPTION_CHARS),
        "maintainer": _normalize_maintainer(data.get("maintainer")),
        "license": _text(data.get("license"), MAX_LABEL_CHARS),
        "updated_at": _text(data.get("updated_at"), 128),
        # 可选：该订阅源声明的文本条目上限（缺失/非正/bool = 0 = 无上限）
        "max_entries": (
            min(data["max_entries"], MAX_MANIFEST_COUNT)
            if isinstance(data.get("max_entries"), int)
            and not isinstance(data.get("max_entries"), bool)
            and data["max_entries"] > 0
            else 0
        ),
        "mirrors": normalized_mirrors,
        "trust": normalized_trust,
        "requires": normalized_requires,
        "sources": normalized_sources,
        # ADR-011 Phase 2.7/3.6：TUF-lite 与撤销字段（可选，缺失即旧行为）
        "revocations": _normalize_revocations(data.get("revocations")),
        "expires_at": _text(data.get("expires_at"), 128),
        "snapshot_hash": _identity(data.get("snapshot_hash")),
    }
    # ADR-463：IPFS 目录 CID 只在合法时出现（缺失/非法 = 该仓无第四通道，
    # 键不出现；空串通不过正式 schema 的 pattern）。
    if ipfs_cid:
        normalized["ipfs_cid"] = ipfs_cid
    return normalized


def _normalize_maintainer(value: Any) -> dict:
    if not isinstance(value, dict):
        return {}
    name = value.get("name")
    homepage = _url(value.get("homepage"))
    result = {}
    if isinstance(name, str) and name.strip():
        result["name"] = _clean_display(truncate_text(name.strip(), MAX_NAME_CHARS))
    if homepage:
        result["homepage"] = homepage
    return result


def _normalize_script_permissions(value: Any) -> dict:
    """归一化脚本源 permissions：仅保留 network/secrets 的非空字符串列表。"""
    if not isinstance(value, dict):
        return {}
    result: dict = {}
    network = value.get("network")
    if isinstance(network, list):
        result["network"] = [
            h.strip() for h in network[:MAX_PERMISSION_ENTRIES] if _identity(h)
        ]
    secrets = value.get("secrets")
    if isinstance(secrets, list):
        result["secrets"] = [
            s.strip() for s in secrets[:MAX_PERMISSION_ENTRIES] if _identity(s)
        ]
    return result


def _normalize_source_rights(value: Any) -> dict:
    """归一化源级 rights（D6）：license / provenance / status 治理元数据。

    客户端侧宽容口径（与 hub build 的严格报错不同）：rights 不是 dict
    时按缺失计；非法 license/status 回退缺省，不丢整条源；
    provenance 非空字符串保留、超 200 字截断（schema maxLength）。
    缺 rights 即 license ``"unknown"`` + status ``"active"``
    （D6-part1 语义：许可未确立、正常服务）。
    """
    rights: dict = {"license": "unknown", "status": "active"}
    if not isinstance(value, dict):
        return rights
    license_ = value.get("license")
    if isinstance(license_, str) and license_ in RIGHTS_LICENSES:
        rights["license"] = license_
    provenance = value.get("provenance")
    if isinstance(provenance, str) and provenance.strip():
        rights["provenance"] = _clean_display(provenance.strip()[:200])
    status = value.get("status")
    if isinstance(status, str) and status in RIGHTS_STATUSES:
        rights["status"] = status
    return rights


def _normalize_script_rights(value: Any) -> dict:
    """归一化脚本源 rights：仅保留正整数 min_api_level。

    license / provenance / status 见 ``_normalize_source_rights``，
    调用方合并两者（ott-script 的 rights 同时承载两者）。
    """
    if not isinstance(value, dict):
        return {}
    result: dict = {}
    level = value.get("min_api_level")
    if isinstance(level, int) and not isinstance(level, bool) and level > 0:
        result["min_api_level"] = min(level, MAX_PRIORITY)
    return result


def _normalize_source(source: dict) -> dict | None:
    """归一化 manifest 中的一条 source 条目。"""
    kind = source.get("type")
    if kind not in (
        "ott-instance",
        "ott-rule",
        "ott-bridge",
        "ott-script",
        "repository-ref",
    ):
        return None

    if kind == "repository-ref":
        url = _url(source.get("url"))
        if not url:
            return None
        return {
            "type": kind,
            "url": url.rstrip("/"),
            "label": _text(source.get("label"), MAX_LABEL_CHARS),
            "tags": _normalize_tags(source.get("tags")),
            # D6：directory 引用也可声明 rights（展示用，不参与门禁）
            "rights": _normalize_source_rights(source.get("rights")),
        }

    if kind == "ott-script":
        url = _url(source.get("url"))
        if not url:
            return None
        return _with_source_id(
            {
                "type": kind,
                "url": url,
                "label": _text(source.get("label"), MAX_LABEL_CHARS),
                "checksum": _identity(source.get("checksum")),
                "tags": _normalize_tags(source.get("tags")),
                "default_enabled": _bool_flag(
                    source.get("default_enabled", True), True
                ),
                # ADR-011 Phase 2.2/2.6：脚本源权限与 API level（运行时强制）
                "permissions": _normalize_script_permissions(source.get("permissions")),
                # D6：min_api_level 与源级治理 rights 合并在同一 rights 对象
                "rights": {
                    **_normalize_source_rights(source.get("rights")),
                    **_normalize_script_rights(source.get("rights")),
                },
            },
            source,
        )

    if kind == "ott-instance":
        authority = _identity(source.get("authority"))
        if not authority:
            return None
        endpoints = source.get("endpoints")
        norm_endpoints = _normalize_endpoints(endpoints)
        if not norm_endpoints:
            # 无有效端点时，用 source 内声明的 mirrors 不可用；标记空
            return None
        return _with_source_id(
            {
                "type": kind,
                "authority": authority,
                "label": _text(source.get("label"), MAX_LABEL_CHARS, authority),
                "endpoints": norm_endpoints,
                "tags": _normalize_tags(source.get("tags")),
                "default_enabled": _bool_flag(
                    source.get("default_enabled", True), True
                ),
                "rights": _normalize_source_rights(source.get("rights")),
            },
            source,
        )

    if kind == "ott-rule":
        rule_id = _identity(source.get("rule_id"))
        if not rule_id:
            return None
        return _with_source_id(
            {
                "type": kind,
                "rule_id": rule_id,
                "label": _text(source.get("label"), MAX_LABEL_CHARS, rule_id),
                "rule": _copy_rule(source.get("rule")),
                "tags": _normalize_tags(source.get("tags")),
                "default_enabled": _bool_flag(
                    source.get("default_enabled", True), True
                ),
                "rights": _normalize_source_rights(source.get("rights")),
            },
            source,
        )

    if kind == "ott-bridge":
        bridge_kind = _identity(source.get("bridge_kind"), 128)
        if not bridge_kind:
            return None
        endpoint = _url(source.get("endpoint"))
        if not endpoint:
            return None
        return _with_source_id(
            {
                "type": kind,
                "bridge_kind": bridge_kind,
                "endpoint": endpoint.rstrip("/"),
                "label": _text(source.get("label"), MAX_LABEL_CHARS, bridge_kind),
                "requires_credentials": _bool_flag(
                    source.get("requires_credentials", False), False
                ),
                "tags": _normalize_tags(source.get("tags")),
                "default_enabled": _bool_flag(
                    source.get("default_enabled", True), True
                ),
                "rights": _normalize_source_rights(source.get("rights")),
            },
            source,
        )

    return None  # pragma: no cover - ADR-550 已证不可达


def _normalize_endpoints(endpoints: Any) -> list[dict]:
    if not isinstance(endpoints, list):
        return []
    result = []
    for ep in endpoints:
        if not isinstance(ep, dict):
            continue
        url = _url(ep.get("url"))
        if not url:
            continue
        profile = ep.get("profile")
        if profile not in ("static", "service"):
            profile = "static"
        result.append(
            {
                "url": url.rstrip("/"),
                "profile": profile,
                "priority": _priority(ep.get("priority", 1)),
            }
        )
    # ADR-670：按 priority 排序后截断，保留最高优先级端点；
    # 端点逐个 failover 试探，无上限即无界试探次数。
    return sorted(result, key=lambda e: e["priority"])[:MAX_SOURCE_ENDPOINTS]


def _normalize_tags(tags: Any) -> list[str]:
    # ADR-724：tags 是展示字段，代理字符替换（capped_tags 在
    # limits.py 不在本片文件集，出口处清洗）。
    return [_clean_display(tag) for tag in capped_tags(tags)]


def _copy_rule(value: object) -> dict:
    """rule 内嵌对象有界深拷贝（ADR-724：断别名）。

    此前归一化结果与输入 dict 同对象：调用方事后改输入即改
    已校验 manifest（毒化驻留）。只认 JSON 形状（dict 键须 str、
    list、str/bool/None/有限数），节点/深度/字符串总量封顶；
    任一毒化整条 rule 回 {}（fail-closed，空 rule 不执行），
    不部分拷贝产出残缺规则。
    """
    if not isinstance(value, dict):
        return {}
    nodes = 0
    chars = 0
    # 迭代拷贝：(源, 目标容器, 键/下标, 深度)
    root: dict = {}
    stack: list[tuple[object, object, object, int]] = [(value, root, None, 0)]
    while stack:
        item, parent, key, depth = stack.pop()
        nodes += 1
        if nodes > 100_000 or depth > 64:
            return {}
        if isinstance(item, dict):
            copied: dict = {}
            for sub_key, sub in item.items():
                if not isinstance(sub_key, str) or _has_surrogate(sub_key):
                    return {}
                stack.append((sub, copied, sub_key, depth + 1))
            copied_value: object = copied
        elif isinstance(item, list):
            copied_list: list = [None] * len(item)
            for i, sub in enumerate(item):
                stack.append((sub, copied_list, i, depth + 1))
            copied_value = copied_list
        elif isinstance(item, str):
            if _has_surrogate(item):
                return {}
            chars += len(item)
            if chars > 4_000_000:
                return {}
            copied_value = item
        elif isinstance(item, bool) or item is None:
            copied_value = item
        elif isinstance(item, int):
            if item.bit_length() > 14285:
                return {}
            copied_value = item
        elif isinstance(item, float):
            if item != item or item in (float("inf"), float("-inf")):
                return {}
            copied_value = item
        else:
            return {}
        if parent is root and key is None:
            root = copied_value  # type: ignore[assignment]
        elif isinstance(parent, dict):
            parent[key] = copied_value  # type: ignore[index]
        else:
            parent[key] = copied_value  # type: ignore[index]
    return root


def _with_source_id(result: dict, source: dict) -> dict:
    """归一化结果带上源的 hub 内稳定 id（ADR-465：认领键）。

    只在 `source_id` 为非空字符串时出现该键（空串通不过正式 schema 的
    minLength，与顶层 `ipfs_cid` 的条件出现同款口径）；非法/缺失即该源
    无法匹配任何认领，不拒整条源。
    """
    sid = _identity(source.get("source_id"))
    if sid:
        result["source_id"] = sid
    return result


def verify_manifest_signature(manifest: dict, pubkey_str: str, signature: str) -> bool:
    """验证 ed25519 签名。

    pubkey 格式: "ed25519:<hex>" 或裸 hex；签名格式同。
    签名对象为剔除 trust 字段的 manifest 的 canonical JSON。
    任何格式错误均返回 False，不抛异常。

    ADR-724：直达毒化一律 fail-closed 回 False——manifest 非
    dict、pubkey/signature 非 str、hex 非恰长（公钥 64 / 签名
    128，含空格/尾换行的 fromhex 宽容形态不认）、canonical
    形状毒化（NaN/inf/代理/巨数/非 str 键/深嵌套）均不验、
    不裸崩。合法签名口径逐字保留。
    """
    if not isinstance(manifest, dict):
        return False
    pubkey_hex = _strip_key_prefix(pubkey_str, 64)
    sig_hex = _strip_key_prefix(signature, 128)
    if pubkey_hex is None or sig_hex is None:
        return False
    canonical = {k: v for k, v in manifest.items() if k != "trust"}
    canonical_bytes = _canonical_bytes(canonical)
    if canonical_bytes is None:
        return False
    try:
        key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(pubkey_hex))
        key.verify(bytes.fromhex(sig_hex), canonical_bytes)
        return True
    except (InvalidSignature, ValueError):
        return False


def _strip_key_prefix(value: object, hex_len: int) -> str | None:
    """``ed25519:<hex>`` / 裸 hex → 恰长 hex 串；毒化回 None。"""
    if not isinstance(value, str) or len(value) > hex_len + 32:
        return None
    text = value.strip()
    if ":" in text:
        prefix, _, text = text.partition(":")
        if not prefix or len(prefix) > 16:
            return None
        text = text.strip()
    if len(text) != hex_len or any(ch not in "0123456789abcdefABCDEF" for ch in text):
        return None
    return text
