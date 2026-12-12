"""OTT SDK：TOFU 信任状态机纯核心（Phase 3b-part2）。

边界与 ott_sdk.manifest 相同，再收紧一格：仅标准库，无 Qt、
无应用配置、无网络、无日志、无 cryptography（验签本身不在此：
调用方先验签，再把 ``signature_valid`` 结论交给本机决策）。

本机原先散落在两处，语义现收敛于此，调用方只剩“决策→持久化”
的薄壳：
- manifest 验签判定：``RepoManifestCache._verify_trust``
  （integration/ott_repo_manifest.py，ADR-011 决策 12）；
- 用户显式确认/拒绝：``RuntimeConfig.confirm/reject_source_repo_trust``
  （config/runtime_config.py）。

状态（``SourceRepoEntry.trust_state`` 的全部合法取值）：
``verified``（已确认的固定公钥签名有效）、``pending``（有效签名但
待用户确认：首次固定、公钥变更、自身撤销）、``unverified``
（无签名信息，或用户拒绝后回到未验证）、``failed``（签名无效或
校验异常）。

判定（``TrustDecision.verdict``，``_accept_manifest`` 据此决定是否
替换缓存）：
``verified`` / ``unverified`` / ``failed`` 与三类 pending
``pending_new_key``（首次有效签名）、``pending_changed_key``
（固定公钥变更）、``pending_revoked``（manifest 声明撤销自身公钥，
签名仍须有效，防伪造降级），以及粘性 pending 本身 ``pending``。

不变式（自原实现逐条保留，改动任一条即改语义）：
- 无签名 → unverified，且不碰已固定公钥（下次有签名仍可评估）。
- 签名无效/校验异常 → failed，不进入 pending。
- 有效签名 + 撤销自身公钥 → pending（固定该公钥），撤销声明是
  已签名内容的一部分，故须先验签通过才生效。
- 有效签名 + 未固定公钥 → pending（固定该公钥），绝不自动 verified。
- 有效签名 + 公钥变更 → pending（固定新公钥），需重新确认。
- pending 粘性：同公钥刷新保持 pending，不得翻回 verified，且
  原实现不写盘（``changed=False``，调用方不得为此多一次持久化）。
- 用户确认仅对 ``pending + 已固定公钥`` 生效；拒绝仅对 pending
  生效（→ unverified 并清空固定公钥，订阅本身不删除，下次刷新
  重新评估再次进入 pending）。
"""

from __future__ import annotations

from dataclasses import dataclass

TRUST_STATES: frozenset[str] = frozenset(
    {"verified", "pending", "unverified", "failed"}
)

# 验签判定的全部 verdict 取值：三类终态 + 四类 pending。
TRUST_VERDICTS: frozenset[str] = frozenset(
    {
        "verified",
        "unverified",
        "failed",
        "pending",
        "pending_new_key",
        "pending_changed_key",
        "pending_revoked",
    }
)


def normalize_trust_state(value: object) -> str:
    """归一化信任状态：非法取值回到 ``unverified``。

    与 ``SourceRepoEntry.__post_init__`` 的校验口径一致。
    """
    if isinstance(value, str) and value in TRUST_STATES:
        return value
    return "unverified"


# ADR-724：直达面形状收口。公钥是身份字段：非空 str、不超界、无代理
# 字符才保留（整串拒绝不截断，截断造碰撞）；bool 只认真 bool——
# ``"false"`` / ``1`` / 容器一律按 False 计，假 bool 不得冒充验签结论。
MAX_PUBKEY_CHARS = 4096


def _clean_pubkey(value: object) -> str:
    if not isinstance(value, str):
        return ""
    text = value.strip()
    if not text or len(text) > MAX_PUBKEY_CHARS:
        return ""
    if any(0xD800 <= ord(ch) <= 0xDFFF for ch in text):
        return ""
    return text


def _bounded_repr(value: object) -> str:
    text = repr(value)
    return text if len(text) <= 128 else text[:128] + "…"


@dataclass(frozen=True)
class TrustDecision:
    """一次 TOFU 转移的纯决策（不含持久化与日志）。

    ``verdict``：验签判定（manifest 决策）或结果状态（用户决策，
    未变化时等于当前状态）；``next_state`` / ``next_pinned_pubkey``
    为转移后的状态与固定公钥；``changed`` 为 False 时调用方不得
    写盘（目前仅 pending 粘性一例：状态与公钥均未变）。
    """

    verdict: str
    next_state: str
    next_pinned_pubkey: str
    changed: bool

    def __post_init__(self) -> None:
        # verdict 取值集以 TRUST_VERDICTS 为单一事实源（ADR-646）：
        # 用户决策的 verdict 是结果状态（TRUST_STATES 子集），
        # manifest 决策另有四类 pending，合集即 TRUST_VERDICTS。
        # ADR-724：容器 verdict 对 frozenset 做 in 判定抛 TypeError，
        # 先验 str 再判集，异常回显有界；verdict 与 next_state 必须
        # 自洽（verified 判定不得配 failed 状态之类直达拼装），
        # verified 必须带已固定公钥；changed 只认真 True。
        if not isinstance(self.verdict, str) or self.verdict not in TRUST_VERDICTS:
            raise ValueError(f"unknown trust verdict: {_bounded_repr(self.verdict)}")
        if not isinstance(self.next_state, str) or self.next_state not in TRUST_STATES:
            raise ValueError(f"unknown trust state: {_bounded_repr(self.next_state)}")
        expected_state = (
            "pending" if self.verdict.startswith("pending") else self.verdict
        )
        if self.next_state != expected_state:
            raise ValueError(
                f"trust verdict {self.verdict!r} requires state {expected_state!r}"
            )
        pinned = _clean_pubkey(self.next_pinned_pubkey)
        if self.next_state == "verified" and not pinned:
            raise ValueError("verified trust decision requires a pinned pubkey")
        object.__setattr__(self, "next_pinned_pubkey", pinned)
        object.__setattr__(self, "changed", self.changed is True)


def decide_manifest_trust(
    *,
    current_state: str,
    pinned_pubkey: str,
    has_signature: bool,
    signature_valid: bool,
    pubkey: str,
    pubkey_revoked: bool,
) -> TrustDecision:
    """由一次 manifest 验签结论决策 TOFU 转移。

    调用方职责：``has_signature`` 为“签名与公钥均齐全”；
    ``signature_valid`` 为剔除 trust 字段后 canonical Ed25519
    验签结论（校验异常同样记为 False，调用方自行记日志）；
    ``pubkey_revoked`` 仅在 ``signature_valid`` 为真时才有意义
    （撤销声明须已签名才生效），无效签名时本函数不读它。
    顺序即原 ``_verify_trust`` 顺序，不可调换：无签名 →
    无效签名 → 自身撤销 → 首次固定 → 公钥变更 → pending 粘性 →
    verified。
    """
    current = normalize_trust_state(current_state)
    pinned = _clean_pubkey(pinned_pubkey)
    candidate = _clean_pubkey(pubkey)

    # ADR-724：三开关只认真 bool。``signature_valid="false"`` 此前
    # truthy 直达 verified；``pubkey_revoked="false"`` 冒充撤销声明。
    if has_signature is not True:
        # 无签名信息 → 未验证；固定公钥原样保留。
        return TrustDecision("unverified", "unverified", pinned, True)

    if signature_valid is not True:
        # 签名无效或校验异常 → failed，不进入 pending。
        return TrustDecision("failed", "failed", pinned, True)

    if not candidate:
        # 声称有签名且验过、却拿不出可固定公钥（空/超长/代理/容器）：
        # fail-closed，不进 pending 固定空公钥。
        return TrustDecision("failed", "failed", pinned, True)

    if pubkey_revoked is True:
        return TrustDecision("pending_revoked", "pending", candidate, True)

    if not pinned:
        # 首次有效签名：固定公钥，进入 pending，绝不自动 verified。
        return TrustDecision("pending_new_key", "pending", candidate, True)

    if pinned != candidate:
        # 公钥变更：固定新公钥，回到 pending 重新确认。
        return TrustDecision("pending_changed_key", "pending", candidate, True)

    if current == "pending":
        # pending 粘性：同公钥刷新保持 pending，原实现不写盘。
        return TrustDecision("pending", "pending", pinned, False)

    return TrustDecision("verified", "verified", pinned, True)


def decide_user_confirm(*, current_state: str, pinned_pubkey: str) -> TrustDecision:
    """用户显式确认信任（TOFU pending → verified）。

    仅 ``pending + 已固定公钥`` 生效；其余状态一律不变
    （``changed=False``，调用方不得写盘或记确认日志）。
    """
    current = normalize_trust_state(current_state)
    pinned = _clean_pubkey(pinned_pubkey)
    if current == "verified" and not pinned:
        # verified 却无可固定公钥是毒化驻留：降级 unverified，不冒充已验证。
        current = "unverified"
    if current == "pending" and pinned:
        return TrustDecision("verified", "verified", pinned, True)
    return TrustDecision(current, current, pinned, False)


def decide_user_reject(*, current_state: str, pinned_pubkey: str) -> TrustDecision:
    """用户显式拒绝信任（pending → unverified，清空固定公钥）。

    仅 pending 生效；订阅本身不删除，下次刷新重新评估后可
    再次进入 pending。其余状态一律不变。
    """
    current = normalize_trust_state(current_state)
    pinned = _clean_pubkey(pinned_pubkey)
    if current == "verified" and not pinned:
        current = "unverified"
    if current == "pending":
        return TrustDecision("unverified", "unverified", "", True)
    return TrustDecision(current, current, pinned, False)
