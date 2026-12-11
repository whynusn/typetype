"""OTT SDK：注册表背书验签纯核心（D3-part1，ADR-418）。

背书是零服务器 Web of Trust 的最小形态：一个 hub 的维护者用自己的私钥
对另一个 hub 的 ``(repo_id, 公钥指纹)`` 签名。签名消息是这两个字段的
canonical JSON——与 hub 仓 ``tools/registry_endorse.py`` 的
``endorsement_message`` 逐字节相同，两端在测试里钉死同一串字节。

验签规则（与 hub 仓签发/聚合端同一套，见该仓 ADR-003）：

- 背书人必须是注册表已列的 hub（公钥取自注册表登记，不另行带外取 key）；
- 不许自背书；
- 同一目标每个背书人只计一份（重复的第二份无效）；
- 目标指纹必须与注册表登记一致——目标换了 key，旧背书自动失效，不继承；
- 签名必须验过背书消息。

本模块是纯核心：无 Qt、无网络、无配置、无日志。验签失败只产生计数与
原因，不抛异常、不拒绝整份索引——一份伪造背书只让自己不计入，绝不拖垮
整份注册表的展示（与 ``trust.required`` 整份拒绝的注册表签名是两回事：
注册表签名坏了是索引本身不可信，背书坏了只是某条推荐信号不可信）。

``RegistryHub.endorsements``（见 ``ott_sdk.registry``）自本轮起是**验签通过
的背书数**，不再是数组长度；原始条数与无效条数另见
``endorsements_raw`` / ``endorsements_invalid``。
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from .limits import MAX_ENDORSEMENTS_PER_HUB

_HEX64 = re.compile(r"^[0-9a-f]{64}$")
_HEX128 = re.compile(r"^[0-9a-f]{128}$")


def _endorser_label(endorser: str) -> str:
    """problems 文案里的背书人标签有界（ADR-706）。

    endorser 是远端字符串，十万字原样 repr 进 problems 会让
    汇总对象无界膨胀；截到 128 字加省略号，计数口径不变。
    """
    shown = endorser if len(endorser) <= 128 else endorser[:128] + "…"
    return repr(shown)


def endorsement_message_bytes(
    target_repo_id: str, target_pubkey_fingerprint: str
) -> bytes:
    """背书签名消息：canonical JSON 的 (repo_id, 指纹) 二元组。

    与 hub 仓 ``registry_endorse.endorsement_message`` 逐字节相同；
    两端测试钉死同一串字节，一端改口径另一端即红。
    """
    payload = {
        "target_pubkey_fingerprint": target_pubkey_fingerprint,
        "target_repo_id": target_repo_id,
    }
    return json.dumps(
        payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")


def verify_endorsement_signature(
    pubkey_hex: str,
    signature_hex: str,
    target_repo_id: str,
    target_pubkey_fingerprint: str,
) -> bool:
    """验一张背书签名；任何格式/验签错误都返回 False，不抛异常。"""
    if not _HEX64.match(pubkey_hex or "") or not _HEX128.match(signature_hex or ""):
        return False
    try:
        key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(pubkey_hex))
        key.verify(
            bytes.fromhex(signature_hex),
            endorsement_message_bytes(target_repo_id, target_pubkey_fingerprint),
        )
        return True
    except (InvalidSignature, ValueError):
        return False


def verify_endorsement(
    entry: object,
    *,
    target_repo_id: str,
    target_pubkey_fingerprint: str,
    fingerprints_by_repo_id: dict[str, str],
) -> str | None:
    """验一条背书；None 表示有效，否则返回原因。

    ``entry`` 是注册表里某 hub 的 ``endorsements`` 数组元素
    （``endorser_repo_id`` + ``signature`` + 可选 ``signed_at``；目标由
    外层 hub 决定，不在条目里重复）。规则顺序与 hub 仓一致：先形状、
    再身份（已知背书人、非自背书）、再绑定（指纹须与登记一致）、最后验签。
    """
    if not isinstance(entry, dict):
        return "not an object"
    endorser = entry.get("endorser_repo_id")
    if not isinstance(endorser, str) or not endorser:
        return "endorser_repo_id missing"
    if len(endorser) > 4096:  # ADR-706：身份界与 ADR-705 同口径
        return f"endorser {_endorser_label(endorser)}: endorser_repo_id too long"
    signature = entry.get("signature")
    if not isinstance(signature, str) or not _HEX128.match(signature):
        return f"endorser {_endorser_label(endorser)}: signature must be 128 lowercase hex chars"
    if endorser == target_repo_id:
        return f"endorser {_endorser_label(endorser)}: self-endorsement is not allowed"
    endorser_pubkey = fingerprints_by_repo_id.get(endorser)
    if endorser_pubkey is None:
        return f"endorser {_endorser_label(endorser)}: not a hub listed in the registry"
    if not verify_endorsement_signature(
        endorser_pubkey, signature, target_repo_id, target_pubkey_fingerprint
    ):
        return f"endorser {_endorser_label(endorser)}: signature does not verify"
    return None


@dataclass(frozen=True)
class EndorsementSummary:
    """一条 hub 的背书汇总：只计验签通过的，伪造的只留计数与原因。"""

    verified_endorsers: tuple[str, ...] = ()
    invalid: int = 0
    problems: tuple[str, ...] = ()

    @property
    def verified_count(self) -> int:
        return len(self.verified_endorsers)


def summarize_endorsements(
    endorsements: object,
    *,
    target_repo_id: str,
    target_pubkey_fingerprint: str,
    fingerprints_by_repo_id: dict[str, str],
) -> EndorsementSummary:
    """汇总一条 hub 的背书数组：验签通过的记名，无效的只计数与留原因。

    同一背书人出现两次时，第一份有效则计入，第二份记为重复无效；第一份
    本就无效时，第二份仍按自身验（不因“已见过”而跳过验签——重复判定只
    针对已计入的背书人）。
    """
    if not isinstance(endorsements, list):
        return EndorsementSummary()
    # ADR-670：只验前 MAX_ENDORSEMENTS_PER_HUB 条，超限计无效
    # 不验签——背书洪泛不放大 Ed25519 验签 CPU，也不拒绝整份索引。
    excess = max(0, len(endorsements) - MAX_ENDORSEMENTS_PER_HUB)
    if excess:
        endorsements = endorsements[:MAX_ENDORSEMENTS_PER_HUB]
    verified: list[str] = []
    seen: set[str] = set()
    invalid = 0
    problems: list[str] = []
    for entry in endorsements:
        endorser = entry.get("endorser_repo_id") if isinstance(entry, dict) else None
        if isinstance(endorser, str) and endorser in seen:
            invalid += 1
            problems.append(
                f"endorser {_endorser_label(endorser)}: duplicate endorsement ignored"
            )
            continue
        error = verify_endorsement(
            entry,
            target_repo_id=target_repo_id,
            target_pubkey_fingerprint=target_pubkey_fingerprint,
            fingerprints_by_repo_id=fingerprints_by_repo_id,
        )
        if error is not None:
            invalid += 1
            problems.append(error)
            continue
        assert isinstance(endorser, str)
        seen.add(endorser)
        verified.append(endorser)
    if excess:
        invalid += excess
        problems.append(f"{excess} endorsements over limit ignored")
    return EndorsementSummary(
        verified_endorsers=tuple(sorted(verified)),
        invalid=invalid,
        problems=tuple(problems),
    )
