"""ADR-724：ott_sdk manifest/registry/endorsements/pinning/trust
直达面形状收口测试。

口径：bool 只认真 bool、身份整串拒绝不截断、展示截断/代理替换、
计数钳界、容器不逐字拆/不取键、别名拷贝断开、毒化不驻留、
验签/信任判定 fail-closed；合法语义逐字保留。
"""

import json

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from src.backend.ott_sdk.endorsements import (
    EndorsementSummary,
    endorsement_message_bytes,
    summarize_endorsements,
    verify_endorsement,
    verify_endorsement_signature,
)
from src.backend.ott_sdk.manifest import (
    manifest_hash,
    repo_cache_key,
    validate_repo_manifest,
    verify_manifest_signature,
)
from src.backend.ott_sdk.pinning import (
    effective_manifest_url,
    extract_repo_ref,
    is_valid_repo_ref,
    pinned_manifest_url,
)
from src.backend.ott_sdk.registry import (
    RegistryClaim,
    RegistryError,
    RegistryHub,
    RegistryIndex,
    fetch_registry_index,
    find_claim,
    list_hubs,
    parse_registry_index,
    registry_hub_to_dict,
    registry_index_to_dict,
    signature_status,
)
from src.backend.ott_sdk.trust import (
    TrustDecision,
    decide_manifest_trust,
    decide_user_confirm,
    decide_user_reject,
)

SUR = "\ud800x"
RAW = "https://raw.githubusercontent.com/o/r/main/manifest.json"


def _manifest(**overrides):
    data = {
        "protocol": "ott-repo",
        "version": "1",
        "type": "repository",
        "repo_id": "repo-1",
        "name": "示例",
        "mirrors": [{"url": "https://example.com/m"}],
        "sources": [],
    }
    data.update(overrides)
    return data


def _index_data(**overrides):
    data = {
        "protocol": "ott-registry",
        "version": "1.0",
        "type": "registry",
        "registry_id": "reg-1",
        "name": "注册表",
        "updated_at": "2026-01-01",
        "hubs": [
            {
                "repo_id": "hub-1",
                "name": "Hub",
                "manifest_url": "https://example.com/m.json",
                "pubkey_fingerprint": "a" * 64,
                "status": "active",
            }
        ],
    }
    data.update(overrides)
    return data


# ---- manifest ----


@pytest.mark.parametrize("bad", [None, 123, ["https://x"], {"u": 1}, SUR, b"x"])
def test_repo_cache_key_poison_rejected_not_crash(bad):
    with pytest.raises(ValueError):
        repo_cache_key(bad)  # type: ignore[arg-type]


def test_repo_cache_key_legal_unchanged():
    assert repo_cache_key("https://example.com/m") == repo_cache_key(
        "https://example.com/m"
    )
    assert repo_cache_key("https://example.com/m").startswith("repo-")


@pytest.mark.parametrize(
    "bad",
    [
        [1],
        "x",
        None,
        {"a": {1}},
        {"a": float("nan")},
        {"a": float("inf")},
        {"a": SUR},
        {SUR: 1},
        {1: "a"},
        {"a": 10**5000},
        {"a": b"bytes"},
    ],
)
def test_manifest_hash_poison_rejected(bad):
    with pytest.raises(ValueError):
        manifest_hash(bad)  # type: ignore[arg-type]


def test_manifest_hash_deep_nesting_rejected_not_recursion_crash():
    deep = current = {}
    for _ in range(300):
        current["a"] = {}
        current = current["a"]
    with pytest.raises(ValueError):
        manifest_hash(deep)


def test_manifest_hash_legal_unchanged():
    m = {"b": 1, "a": [True, None, "文本", 1.5]}
    assert manifest_hash(m) == manifest_hash(dict(reversed(list(m.items()))))
    assert manifest_hash(m).startswith("sha256:")


def _signed_manifest():
    key = Ed25519PrivateKey.generate()
    manifest = _manifest()
    payload = json.dumps(
        manifest, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode()
    pub = "ed25519:" + key.public_key().public_bytes_raw().hex()
    sig = "ed25519:" + key.sign(payload).hex()
    return manifest, pub, sig


def test_verify_manifest_signature_legal_roundtrip():
    manifest, pub, sig = _signed_manifest()
    assert verify_manifest_signature(manifest, pub, sig) is True
    assert verify_manifest_signature({**manifest, "name": "篡改"}, pub, sig) is False
    bare_pub = pub.split(":", 1)[1]
    bare_sig = sig.split(":", 1)[1].upper()
    assert verify_manifest_signature(manifest, bare_pub, bare_sig) is True


@pytest.mark.parametrize(
    "manifest,pub,sig",
    [
        ([], "aa" * 32, "bb" * 64),
        (None, "aa" * 32, "bb" * 64),
        ({}, None, "bb" * 64),
        ({}, "aa" * 32, None),
        ({}, b"aa" * 32, "bb" * 64),
        ({}, 123, "bb" * 64),
        ({"a": {1}}, "aa" * 32, "bb" * 64),
        ({"a": float("nan")}, "aa" * 32, "bb" * 64),
        ({"a": SUR}, "aa" * 32, "bb" * 64),
        ({1: "a"}, "aa" * 32, "bb" * 64),
        ({}, "aa" * 100000, "bb" * 64),
        ({}, "aa " * 21 + "a", "bb" * 64),
        ({}, "aa" * 32 + "\n", "bb" * 64),
    ],
)
def test_verify_manifest_signature_poison_fail_closed(manifest, pub, sig):
    assert verify_manifest_signature(manifest, pub, sig) is False


def test_validate_surrogate_identity_rejected_display_replaced():
    assert validate_repo_manifest(_manifest(repo_id=SUR)) is None
    assert (
        validate_repo_manifest(_manifest(mirrors=[{"url": "https://e.com/" + SUR}]))
        is None
    )
    out = validate_repo_manifest(_manifest(name="名" + SUR))
    assert out is not None and out["name"] == "名\ufffdx"
    out = validate_repo_manifest(
        _manifest(
            sources=[
                {
                    "type": "ott-script",
                    "url": "https://e.com/s.py",
                    "tags": ["ok", SUR],
                }
            ]
        )
    )
    assert out is not None
    assert out["sources"][0]["tags"] == ["ok", "\ufffdx"]


def test_validate_rule_alias_broken_and_poison_rule_empty():
    rule = {"steps": [{"op": "x"}]}
    data = _manifest(sources=[{"type": "ott-rule", "rule_id": "r1", "rule": rule}])
    out = validate_repo_manifest(data)
    rule["steps"].append({"op": "poison"})
    assert out is not None
    assert out["sources"][0]["rule"] == {"steps": [{"op": "x"}]}
    for bad_rule in ({"a": {1}}, {"a": float("nan")}, {1: "x"}, {"a": SUR}):
        out = validate_repo_manifest(
            _manifest(sources=[{"type": "ott-rule", "rule_id": "r1", "rule": bad_rule}])
        )
        assert out is not None and out["sources"][0]["rule"] == {}


def test_validate_legal_unchanged():
    out = validate_repo_manifest(_manifest())
    assert out is not None
    assert out["repo_id"] == "repo-1" and out["version"] == "1"


# ---- registry ----


def test_registry_hub_poison_construction_cleaned():
    hub = RegistryHub(
        repo_id="x" * 100000,
        name=123,  # type: ignore[arg-type]
        manifest_url=None,  # type: ignore[arg-type]
        pubkey_fingerprint="zz",
        status="bogus",
        tags="abc",  # type: ignore[arg-type]
        languages={"k": 1},  # type: ignore[arg-type]
        mirrors="https://a",  # type: ignore[arg-type]
        ipfs_cid=123,  # type: ignore[arg-type]
        endorsements="5",  # type: ignore[arg-type]
        endorsements_raw=True,  # type: ignore[arg-type]
        endorsements_invalid=-3,
        endorsed_by="ab",  # type: ignore[arg-type]
        maintainer_name=None,  # type: ignore[arg-type]
    )
    assert hub.repo_id == "" and hub.tags == () and hub.languages == ()
    assert hub.mirrors == () and hub.ipfs_cid is None
    assert hub.status == "unmaintained"
    assert hub.endorsements == 0 and hub.endorsements_raw == 0
    assert hub.endorsements_invalid == 0 and hub.endorsed_by == ()
    payload = registry_hub_to_dict(hub)
    assert payload["tags"] == [] and payload["endorsements"] == 0


def test_registry_hub_counts_clamped_and_status_container():
    hub = RegistryHub(
        repo_id="h",
        name="h",
        manifest_url="https://e.com/m.json",
        pubkey_fingerprint="a" * 64,
        status=["active"],  # type: ignore[arg-type]
        endorsements=10**30,
    )
    assert hub.status == "unmaintained"
    assert hub.endorsements == 10**9


def test_registry_index_poison_construction_cleaned():
    index = RegistryIndex(
        registry_id="r" * 100000,
        name=1,  # type: ignore[arg-type]
        updated_at=None,  # type: ignore[arg-type]
        hubs="abc",  # type: ignore[arg-type]
        trust_required="false",  # type: ignore[arg-type]
        signature_status="unsigned",
        claims="xy",  # type: ignore[arg-type]
    )
    assert index.registry_id == "" and index.hubs == () and index.claims == ()
    assert index.trust_required is False
    assert list_hubs(index) == []
    assert registry_index_to_dict(index)["trust_required"] is False


def test_list_hubs_include_suspended_only_true_bool():
    hub = RegistryHub(
        repo_id="s",
        name="s",
        manifest_url="https://e.com/m.json",
        pubkey_fingerprint="a" * 64,
        status="suspended",
    )
    index = RegistryIndex(
        registry_id="r",
        name="n",
        updated_at="",
        hubs=(hub,),
        trust_required=False,
        signature_status="unsigned",
    )
    assert list_hubs(index, include_suspended="false") == []  # type: ignore[arg-type]
    assert list_hubs(index, include_suspended=1) == []  # type: ignore[arg-type]
    assert [h.repo_id for h in list_hubs(index, include_suspended=True)] == ["s"]


def test_registry_consumer_reclean_after_setattr_poison():
    hub = RegistryHub(
        repo_id="h",
        name="h",
        manifest_url="https://e.com/m.json",
        pubkey_fingerprint="a" * 64,
        status="active",
        endorsements=3,
    )
    index = RegistryIndex(
        registry_id="r",
        name="n",
        updated_at="",
        hubs=(hub,),
        trust_required=True,
        signature_status="signed-valid",
    )
    object.__setattr__(hub, "endorsements", "999")
    object.__setattr__(hub, "tags", "abc")
    object.__setattr__(index, "trust_required", "false")
    object.__setattr__(index, "hubs", "abc")
    payload = registry_index_to_dict(index)
    assert payload["trust_required"] is False and payload["hubs"] == []
    hub_payload = registry_hub_to_dict(hub)
    assert hub_payload["endorsements"] == 0 and hub_payload["tags"] == []


def test_registry_claim_poison_cleaned_and_find_claim():
    claim = RegistryClaim(
        repo_id="hub-1",
        source_id="src-1",
        claimed_by="bob\n",
        since="2026-13-40",
    )
    assert claim.claimed_by == "" and claim.since == ""
    good = RegistryClaim("hub-1", "src-1", "bob", "2026-01-02")
    index = RegistryIndex(
        registry_id="r",
        name="n",
        updated_at="",
        hubs=(),
        trust_required=False,
        signature_status="unsigned",
        claims=(good,),
    )
    assert find_claim(index, "hub-1", "src-1") == good
    assert find_claim(index, ["hub-1"], "src-1") is None  # type: ignore[arg-type]
    assert find_claim(index, " hub-1 ", "src-1") is None
    assert find_claim("poison", "hub-1", "src-1") is None  # type: ignore[arg-type]


def test_signature_status_non_dict_unsigned():
    assert signature_status("abc") == "unsigned"  # type: ignore[arg-type]
    assert signature_status(None) == "unsigned"  # type: ignore[arg-type]


def test_parse_claims_mixed_type_keys_registry_error_bounded():
    data = _index_data(
        claims=[
            {
                1: "x",
                "z" * 5000: "y",
                "repo_id": "hub-1",
                "source_id": "s",
                "claimed_by": "bob",
                "since": "2026-01-01",
            }
        ]
    )
    with pytest.raises(RegistryError) as excinfo:
        parse_registry_index(data)
    assert len(str(excinfo.value)) < 300


def test_parse_padded_repo_id_stripped_and_bad_url_rejected():
    data = _index_data()
    data["hubs"][0]["repo_id"] = " hub-1 "
    index = parse_registry_index(data)
    assert index.hubs[0].repo_id == "hub-1"
    data = _index_data()
    data["hubs"][0]["manifest_url"] = "https://exa mple.com/" + SUR
    with pytest.raises(RegistryError):
        parse_registry_index(data)
    data = _index_data()
    data["hubs"][0]["manifest_url"] = "https://user@example.com/m.json"
    with pytest.raises(RegistryError):
        parse_registry_index(data)


def test_parse_endorsements_excess_counts_preserved():
    data = _index_data()
    data["hubs"][0]["endorsements"] = [
        {"endorser_repo_id": "ghost", "signature": "b" * 128}
    ] * 1005
    index = parse_registry_index(data)
    hub = index.hubs[0]
    assert hub.endorsements == 0
    assert hub.endorsements_raw == 1005
    assert hub.endorsements_invalid == 1005


def test_fetch_poison_not_dispatched():
    calls = []

    def fetch(url):
        calls.append(url)
        return _index_data()

    assert fetch_registry_index(None, fetch_json=fetch) is None  # type: ignore[arg-type]
    assert fetch_registry_index(SUR, fetch_json=fetch) is None
    assert fetch_registry_index("https://x", fetch_json=123) is None  # type: ignore[arg-type]
    assert calls == []
    assert fetch_registry_index("https://x", fetch_json=fetch) is not None


def test_parse_legal_registry_unchanged():
    index = parse_registry_index(_index_data())
    assert index.registry_id == "reg-1"
    assert index.hubs[0].repo_id == "hub-1"
    assert index.hubs[0].status == "active"


# ---- endorsements ----


def _endorse_keypair():
    key = Ed25519PrivateKey.generate()
    return key, key.public_key().public_bytes_raw().hex()


def test_endorsement_legal_roundtrip():
    key, pub = _endorse_keypair()
    _, target_fp = _endorse_keypair()
    sig = key.sign(endorsement_message_bytes("hub-b", target_fp)).hex()
    assert verify_endorsement_signature(pub, sig, "hub-b", target_fp) is True
    entry = {"endorser_repo_id": "hub-a", "signature": sig}
    assert (
        verify_endorsement(
            entry,
            target_repo_id="hub-b",
            target_pubkey_fingerprint=target_fp,
            fingerprints_by_repo_id={"hub-a": pub},
        )
        is None
    )


@pytest.mark.parametrize(
    "target,fp",
    [
        (123, "a" * 64),
        (None, "a" * 64),
        (SUR, "a" * 64),
        ("hub", "zz"),
        ("hub", None),
        ("x" * 5000, "a" * 64),
    ],
)
def test_endorsement_message_poison_rejected(target, fp):
    with pytest.raises(ValueError):
        endorsement_message_bytes(target, fp)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "pub,sig",
    [
        (123, "b" * 128),
        (b"a" * 64, "b" * 128),
        ("a" * 64 + "\n", "b" * 128),
        ("a" * 64, "b" * 128 + "\n"),
        (None, None),
    ],
)
def test_verify_endorsement_signature_poison_false(pub, sig):
    assert verify_endorsement_signature(pub, sig, "hub-b", "a" * 64) is False  # type: ignore[arg-type]


def test_verify_endorsement_poison_containers_fail_closed():
    entry = {"endorser_repo_id": "hub-a", "signature": "b" * 128}
    for fingerprints in ([("hub-a", "a" * 64)], "hub-a", None, {"hub-a": 123}):
        error = verify_endorsement(
            entry,
            target_repo_id="hub-b",
            target_pubkey_fingerprint="a" * 64,
            fingerprints_by_repo_id=fingerprints,  # type: ignore[arg-type]
        )
        assert error is not None
    error = verify_endorsement(
        {"endorser_repo_id": SUR, "signature": "b" * 128},
        target_repo_id="hub-b",
        target_pubkey_fingerprint="a" * 64,
        fingerprints_by_repo_id={},
    )
    assert error is not None and SUR not in error


def test_summarize_containers_and_generator_once():
    key, pub = _endorse_keypair()
    _, target_fp = _endorse_keypair()
    sig = key.sign(endorsement_message_bytes("hub-b", target_fp)).hex()
    entry = {"endorser_repo_id": "hub-a", "signature": sig}
    kwargs = {
        "target_repo_id": "hub-b",
        "target_pubkey_fingerprint": target_fp,
        "fingerprints_by_repo_id": {"hub-a": pub},
    }
    assert summarize_endorsements([entry], **kwargs).verified_count == 1
    assert summarize_endorsements((entry,), **kwargs).verified_count == 1
    assert summarize_endorsements(iter([entry]), **kwargs).verified_count == 1
    assert summarize_endorsements("hub-a", **kwargs).verified_count == 0
    assert summarize_endorsements({"hub-a": entry}, **kwargs).verified_count == 0
    summary = summarize_endorsements(
        [entry], **{**kwargs, "fingerprints_by_repo_id": "x"}
    )
    assert summary.verified_count == 0 and summary.invalid == 1


def test_endorsement_summary_poison_cleaned():
    summary = EndorsementSummary(
        verified_endorsers="abcd",  # type: ignore[arg-type]
        invalid="5",  # type: ignore[arg-type]
        problems="xyz",  # type: ignore[arg-type]
    )
    assert summary.verified_count == 0
    assert summary.invalid == 0 and summary.problems == ()
    summary = EndorsementSummary(
        verified_endorsers=("hub-a", "hub-a", SUR, 123),  # type: ignore[arg-type]
        invalid=10**30,
        problems=("x" * 5000,),
    )
    assert summary.verified_endorsers == ("hub-a",)
    assert summary.invalid == 10**9
    assert len(summary.problems[0]) == 512
    object.__setattr__(summary, "verified_endorsers", "abcd")
    assert summary.verified_count == 0


# ---- pinning ----


@pytest.mark.parametrize(
    "ref", ["%2e%2e", "%2F..", "a#b", "a%b", "@", SUR, "a b", "", None, 123, ["v1"]]
)
def test_pinning_ref_poison_rejected(ref):
    assert is_valid_repo_ref(ref) is False
    assert pinned_manifest_url(RAW, ref) is None  # type: ignore[arg-type]


def test_pinning_legal_unchanged():
    assert is_valid_repo_ref("v1.2.3") is True
    assert is_valid_repo_ref("a" * 40) is True
    assert extract_repo_ref(RAW) == "main"
    assert (
        pinned_manifest_url(RAW, "v1.2.3")
        == "https://raw.githubusercontent.com/o/r/v1.2.3/manifest.json"
    )
    assert effective_manifest_url(RAW, "v1").endswith("/v1/manifest.json")
    assert effective_manifest_url("https://example.com/m.json", "v1") == (
        "https://example.com/m.json"
    )


def test_pinning_url_poison():
    assert extract_repo_ref(None) == ""  # type: ignore[arg-type]
    assert pinned_manifest_url(RAW + SUR, "v1") is None
    assert (
        pinned_manifest_url(
            "https://user@raw.githubusercontent.com/o/r/main/m.json", "v1"
        )
        is None
    )
    assert effective_manifest_url(None, "v1") == ""  # type: ignore[arg-type]
    assert effective_manifest_url(123, "") == ""  # type: ignore[arg-type]
    assert effective_manifest_url("https://x" + SUR, "") == ""
    assert effective_manifest_url("https://x", ["v1"]) == "https://x"  # type: ignore[arg-type]


# ---- trust ----


def _decide(**overrides):
    kwargs = {
        "current_state": "verified",
        "pinned_pubkey": "key-1",
        "has_signature": True,
        "signature_valid": True,
        "pubkey": "key-1",
        "pubkey_revoked": False,
    }
    kwargs.update(overrides)
    return decide_manifest_trust(**kwargs)


def test_trust_legal_paths_unchanged():
    assert _decide().verdict == "verified"
    assert _decide(has_signature=False).verdict == "unverified"
    assert _decide(signature_valid=False).verdict == "failed"
    assert _decide(pubkey_revoked=True).verdict == "pending_revoked"
    assert _decide(pinned_pubkey="").verdict == "pending_new_key"
    assert _decide(pubkey="key-2").verdict == "pending_changed_key"
    sticky = _decide(current_state="pending")
    assert sticky.verdict == "pending" and sticky.changed is False


@pytest.mark.parametrize("fake", ["false", "true", 1, 0, [True], {"x": 1}])
def test_trust_fake_bool_never_verifies(fake):
    assert _decide(has_signature=fake).verdict == "unverified"
    assert _decide(signature_valid=fake).verdict == "failed"
    assert _decide(pubkey_revoked=fake).verdict == "verified"


def test_trust_poison_pubkey_fail_closed():
    for bad in ("", SUR, "x" * 100000, 123, ["key"]):
        decision = _decide(pinned_pubkey="", pubkey=bad)
        assert decision.verdict == "failed"
        assert decision.next_pinned_pubkey == ""
    decision = _decide(pinned_pubkey=SUR)
    assert decision.verdict == "pending_new_key"
    assert decision.next_pinned_pubkey == "key-1"


def test_trust_user_decisions_poison():
    assert (
        decide_user_confirm(current_state="pending", pinned_pubkey="x" * 100000).changed
        is False
    )
    confirmed = decide_user_confirm(current_state="pending", pinned_pubkey="key-1")
    assert confirmed.verdict == "verified" and confirmed.changed is True
    downgraded = decide_user_confirm(current_state="verified", pinned_pubkey="")
    assert downgraded.next_state == "unverified" and downgraded.changed is False
    rejected = decide_user_reject(current_state="pending", pinned_pubkey="key-1")
    assert rejected.next_state == "unverified"
    assert rejected.next_pinned_pubkey == ""


def test_trust_decision_direct_poison():
    with pytest.raises(ValueError):
        TrustDecision(["verified"], "verified", "key-1", True)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        TrustDecision("verified", "failed", "key-1", True)
    with pytest.raises(ValueError):
        TrustDecision("verified", "verified", "", True)
    with pytest.raises(ValueError):
        TrustDecision("verified", "verified", 123, True)  # type: ignore[arg-type]
    decision = TrustDecision("pending", "pending", "key-1", "false")  # type: ignore[arg-type]
    assert decision.changed is False
    with pytest.raises(ValueError) as excinfo:
        TrustDecision("x" * 5000, "pending", "key-1", True)
    assert len(str(excinfo.value)) < 300
