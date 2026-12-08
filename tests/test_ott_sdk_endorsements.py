"""OTT SDK 背书验签纯核心测试（D3-part1）。

覆盖：签名消息逐字节钉死（与 hub 仓 registry_endorse 同口径，两端互查）、
真密钥签发/篡改/错 key/ malformed 拒绝、验签规则（未知背书人/自背书/
重复/过期指纹）、汇总计数，以及 parse_registry_index 集成（已验背书数
进 RegistryHub.endorsements，伪造的不计入）。
"""

import importlib.util
import json
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from src.backend.ott_sdk.endorsements import (
    endorsement_message_bytes,
    summarize_endorsements,
    verify_endorsement,
    verify_endorsement_signature,
)
from src.backend.ott_sdk.registry import list_hubs, parse_registry_index

HUB_ROOT = Path(__file__).resolve().parents[1].parent / "ott-source-hub"
HUB_ENDORSE_TOOL = HUB_ROOT / "tools" / "registry_endorse.py"


def _keypair() -> tuple[Ed25519PrivateKey, str]:
    key = Ed25519PrivateKey.generate()
    return key, key.public_key().public_bytes_raw().hex()


def _sign(key: Ed25519PrivateKey, target_repo_id: str, target_fp: str) -> str:
    return key.sign(endorsement_message_bytes(target_repo_id, target_fp)).hex()


def test_message_bytes_are_pinned_canonical_json():
    msg = endorsement_message_bytes("io.example.hub-b", "a" * 64)
    assert msg == (
        b'{"target_pubkey_fingerprint":"'
        + b"a" * 64
        + b'","target_repo_id":"io.example.hub-b"}'
    )
    assert json.loads(msg) == {
        "target_pubkey_fingerprint": "a" * 64,
        "target_repo_id": "io.example.hub-b",
    }


@pytest.mark.skipif(
    not HUB_ENDORSE_TOOL.is_file(),
    reason="ott-source-hub repo not found adjacent to typetype",
)
def test_message_bytes_match_hub_side_tool():
    """两端签名消息逐字节相同：hub 仓改口径，这里即红。"""
    spec = importlib.util.spec_from_file_location("registry_endorse", HUB_ENDORSE_TOOL)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    for repo_id, fp in (
        ("io.example.hub-b", "a" * 64),
        ("io.github.whynusn.ott-source-hub", "f" * 64),
        ("io.example.hub-x", "0123456789abcdef" * 4),
    ):
        assert module.endorsement_message(repo_id, fp) == endorsement_message_bytes(
            repo_id, fp
        )


def test_verify_signature_accepts_real_key_and_rejects_forgery():
    key_a, pub_a = _keypair()
    _key_b, pub_b = _keypair()
    sig = _sign(key_a, "io.example.hub-b", pub_b)
    assert verify_endorsement_signature(pub_a, sig, "io.example.hub-b", pub_b) is True
    # 篡改消息（目标指纹换了）→ 拒绝。
    assert (
        verify_endorsement_signature(pub_a, sig, "io.example.hub-b", "0" * 64) is False
    )
    # 错 key（用 B 的公钥验 A 的签名）→ 拒绝。
    assert verify_endorsement_signature(pub_b, sig, "io.example.hub-b", pub_b) is False
    # 格式错误一律 False，不抛异常。
    assert verify_endorsement_signature(pub_a, "zz", "io.example.hub-b", pub_b) is False
    assert verify_endorsement_signature("zz", sig, "io.example.hub-b", pub_b) is False
    assert verify_endorsement_signature("", "", "io.example.hub-b", pub_b) is False


def test_verify_endorsement_rules():
    key_a, pub_a = _keypair()
    _key_b, pub_b = _keypair()
    fingerprints = {"io.example.hub-a": pub_a, "io.example.hub-b": pub_b}
    good = {
        "endorser_repo_id": "io.example.hub-a",
        "signature": _sign(key_a, "io.example.hub-b", pub_b),
    }
    assert (
        verify_endorsement(
            good,
            target_repo_id="io.example.hub-b",
            target_pubkey_fingerprint=pub_b,
            fingerprints_by_repo_id=fingerprints,
        )
        is None
    )
    # 未知背书人（不在注册表之列）。
    ghost = {"endorser_repo_id": "io.example.ghost", "signature": "a" * 128}
    error = verify_endorsement(
        ghost,
        target_repo_id="io.example.hub-b",
        target_pubkey_fingerprint=pub_b,
        fingerprints_by_repo_id=fingerprints,
    )
    assert error is not None and "not a hub listed" in error
    # 自背书。
    self_end = {"endorser_repo_id": "io.example.hub-b", "signature": "a" * 128}
    error = verify_endorsement(
        self_end,
        target_repo_id="io.example.hub-b",
        target_pubkey_fingerprint=pub_b,
        fingerprints_by_repo_id=fingerprints,
    )
    assert error is not None and "self-endorsement" in error
    # 缺字段 / 签名形状错。
    assert (
        verify_endorsement(
            {"signature": "a" * 128},
            target_repo_id="io.example.hub-b",
            target_pubkey_fingerprint=pub_b,
            fingerprints_by_repo_id=fingerprints,
        )
        is not None
    )
    assert (
        verify_endorsement(
            {"endorser_repo_id": "io.example.hub-a", "signature": "zz"},
            target_repo_id="io.example.hub-b",
            target_pubkey_fingerprint=pub_b,
            fingerprints_by_repo_id=fingerprints,
        )
        is not None
    )
    assert (
        verify_endorsement(
            "not-a-dict",
            target_repo_id="io.example.hub-b",
            target_pubkey_fingerprint=pub_b,
            fingerprints_by_repo_id=fingerprints,
        )
        is not None
    )


def test_summarize_counts_only_verified_and_flags_each_reason():
    key_a, pub_a = _keypair()
    key_c, pub_c = _keypair()
    _key_b, pub_b = _keypair()
    fingerprints = {
        "io.example.hub-a": pub_a,
        "io.example.hub-b": pub_b,
        "io.example.hub-c": pub_c,
    }
    entries = [
        # 有效：A 背书 B。
        {
            "endorser_repo_id": "io.example.hub-a",
            "signature": _sign(key_a, "io.example.hub-b", pub_b),
        },
        # 伪造：C 的名义、A 的 key 签的。
        {
            "endorser_repo_id": "io.example.hub-c",
            "signature": _sign(key_a, "io.example.hub-b", pub_b),
        },
        # 重复：A 再次背书 B。
        {
            "endorser_repo_id": "io.example.hub-a",
            "signature": _sign(key_a, "io.example.hub-b", pub_b),
        },
        # 未知背书人。
        {"endorser_repo_id": "io.example.ghost", "signature": "a" * 128},
        # 过期指纹：对旧指纹签的背书，目标已换 key。
        {
            "endorser_repo_id": "io.example.hub-c",
            "signature": _sign(key_c, "io.example.hub-b", "0" * 64),
        },
    ]
    summary = summarize_endorsements(
        entries,
        target_repo_id="io.example.hub-b",
        target_pubkey_fingerprint=pub_b,
        fingerprints_by_repo_id=fingerprints,
    )
    assert summary.verified_endorsers == ("io.example.hub-a",)
    assert summary.verified_count == 1
    assert summary.invalid == 4
    assert len(summary.problems) == 4
    assert any("does not verify" in p for p in summary.problems)
    assert any("duplicate" in p for p in summary.problems)
    assert any("not a hub listed" in p for p in summary.problems)
    assert (
        summarize_endorsements(
            "not-a-list",
            target_repo_id="io.example.hub-b",
            target_pubkey_fingerprint=pub_b,
            fingerprints_by_repo_id=fingerprints,
        ).verified_count
        == 0
    )


def test_parse_registry_index_counts_verified_endorsements_only():
    key_a, pub_a = _keypair()
    _key_b, pub_b = _keypair()
    data = {
        "protocol": "ott-registry",
        "version": "1.0",
        "type": "registry",
        "registry_id": "io.example.ott-registry",
        "name": "Example Registry",
        "updated_at": "2026-11-12T19:00:00+08:00",
        "hubs": [
            {
                "repo_id": "io.example.hub-a",
                "name": "Hub A",
                "manifest_url": "https://example.org/a/ott-repo.json",
                "pubkey_fingerprint": pub_a,
                "status": "active",
                "endorsements": [],
            },
            {
                "repo_id": "io.example.hub-b",
                "name": "Hub B",
                "manifest_url": "https://example.org/b/ott-repo.json",
                "pubkey_fingerprint": pub_b,
                "status": "active",
                "endorsements": [
                    # 有效：A 背书 B。
                    {
                        "endorser_repo_id": "io.example.hub-a",
                        "signature": _sign(key_a, "io.example.hub-b", pub_b),
                        "signed_at": "2026-11-12T22:00:00+08:00",
                    },
                    # 重复且伪造：A 再次背书 B（去重先于验签，记为重复无效）。
                    {"endorser_repo_id": "io.example.hub-a", "signature": "a" * 128},
                ],
            },
        ],
        "trust": {"pubkey": pub_a, "required": False},
    }
    index = parse_registry_index(data)
    hubs = list_hubs(index)
    assert hubs[1].endorsements == 1
    assert hubs[1].endorsements_raw == 2
    assert hubs[1].endorsements_invalid == 1
