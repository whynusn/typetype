"""OTT SDK TOFU 信任状态机纯核心测试（Phase 3b-part2）。

本测试只引 ott_sdk.trust：决策不得依赖 Qt、应用配置、网络、
日志与验签实现——验签结论由调用方以 ``signature_valid`` 传入。
断言逐条对应 ott_sdk.trust 模块文档中的不变式，以及原
``RepoManifestCache._verify_trust`` / ``RuntimeConfig`` 确认拒绝
方法的行为（见 tests/test_ott_repo_manifest.py 的集成覆盖）。
"""

from src.backend.ott_sdk.trust import (
    TRUST_STATES,
    TrustDecision,
    decide_manifest_trust,
    decide_user_confirm,
    decide_user_reject,
    normalize_trust_state,
)

PIN_OLD = "ed25519:aaaa"
PIN_NEW = "ed25519:bbbb"


def _manifest(**overrides):
    kwargs = {
        "current_state": "unverified",
        "pinned_pubkey": "",
        "has_signature": True,
        "signature_valid": True,
        "pubkey": PIN_NEW,
        "pubkey_revoked": False,
    }
    kwargs.update(overrides)
    return decide_manifest_trust(**kwargs)


def test_trust_states_are_the_four_entry_states():
    assert TRUST_STATES == {"verified", "pending", "unverified", "failed"}


def test_normalize_rejects_unknown_state():
    assert normalize_trust_state("bogus") == "unverified"
    assert normalize_trust_state("") == "unverified"
    assert normalize_trust_state(None) == "unverified"
    assert normalize_trust_state("pending") == "pending"


def test_unsigned_manifest_is_unverified_and_keeps_pin():
    d = _manifest(
        current_state="verified",
        pinned_pubkey=PIN_OLD,
        has_signature=False,
        signature_valid=False,
    )
    assert d == TrustDecision("unverified", "unverified", PIN_OLD, True)


def test_invalid_signature_is_failed_not_pending():
    d = _manifest(signature_valid=False)
    assert d == TrustDecision("failed", "failed", "", True)
    # 已固定公钥的仓库签名失效同样 failed，且不碰固定值。
    d = _manifest(
        current_state="verified", pinned_pubkey=PIN_OLD, signature_valid=False
    )
    assert d == TrustDecision("failed", "failed", PIN_OLD, True)


def test_first_valid_signature_is_pending_not_verified():
    d = _manifest()
    assert d == TrustDecision("pending_new_key", "pending", PIN_NEW, True)


def test_changed_pubkey_is_pending_with_new_pin():
    d = _manifest(current_state="verified", pinned_pubkey=PIN_OLD)
    assert d == TrustDecision("pending_changed_key", "pending", PIN_NEW, True)


def test_revoked_pubkey_is_pending_even_when_pinned_matches():
    d = _manifest(current_state="verified", pinned_pubkey=PIN_NEW, pubkey_revoked=True)
    assert d == TrustDecision("pending_revoked", "pending", PIN_NEW, True)


def test_pending_sticky_same_key_does_not_persist():
    """pending 粘性：同公钥刷新保持 pending，且 changed=False（不写盘）。"""
    d = _manifest(current_state="pending", pinned_pubkey=PIN_NEW)
    assert d == TrustDecision("pending", "pending", PIN_NEW, False)


def test_verified_same_key_stays_verified():
    d = _manifest(current_state="verified", pinned_pubkey=PIN_NEW)
    assert d == TrustDecision("verified", "verified", PIN_NEW, True)


def test_unverified_with_matching_pin_recovers_to_verified():
    """原 _verify_trust 仅 pending 粘性特殊处理：其余同钥匙状态均 verified。"""
    d = _manifest(current_state="unverified", pinned_pubkey=PIN_NEW)
    assert d.verdict == "verified"
    assert d.next_state == "verified"


def test_failed_state_with_valid_matching_key_recovers_to_verified():
    d = _manifest(current_state="failed", pinned_pubkey=PIN_NEW)
    assert d == TrustDecision("verified", "verified", PIN_NEW, True)


def test_revoked_flag_ignored_when_signature_invalid():
    """撤销声明须已签名才生效：无效签名时 verdict 仍是 failed。"""
    d = _manifest(signature_valid=False, pubkey_revoked=True)
    assert d.verdict == "failed"


def test_user_confirm_only_pending_with_pin():
    assert decide_user_confirm(
        current_state="pending", pinned_pubkey=PIN_NEW
    ) == TrustDecision("verified", "verified", PIN_NEW, True)
    # pending 但无固定公钥：不改变、不写盘。
    assert decide_user_confirm(
        current_state="pending", pinned_pubkey=""
    ) == TrustDecision("pending", "pending", "", False)
    # 非 pending：不改变。
    assert decide_user_confirm(
        current_state="verified", pinned_pubkey=PIN_NEW
    ) == TrustDecision("verified", "verified", PIN_NEW, False)
    assert decide_user_confirm(
        current_state="unverified", pinned_pubkey=""
    ) == TrustDecision("unverified", "unverified", "", False)


def test_user_reject_only_pending_and_clears_pin():
    assert decide_user_reject(
        current_state="pending", pinned_pubkey=PIN_NEW
    ) == TrustDecision("unverified", "unverified", "", True)
    # 非 pending：不改变、不清空。
    assert decide_user_reject(
        current_state="verified", pinned_pubkey=PIN_NEW
    ) == TrustDecision("verified", "verified", PIN_NEW, False)
    assert decide_user_reject(
        current_state="unverified", pinned_pubkey=""
    ) == TrustDecision("unverified", "unverified", "", False)
