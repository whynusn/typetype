"""ADR-705：注册表索引 + 条目摘要/源归一远端形状收口测试。"""

import copy

import pytest

from src.backend.ott_sdk.normalize import normalize_source, normalize_summary, safe_int
from src.backend.ott_sdk.registry import (
    RegistryError,
    RegistryHub,
    RegistryIndex,
    fetch_registry_index,
    list_hubs,
    parse_registry_index,
    signature_status,
)


def _index(**overrides):
    data = {
        "protocol": "ott-registry",
        "version": "1.0",
        "type": "registry",
        "registry_id": "reg-1",
        "name": "示例注册表",
        "updated_at": "2026-01-01",
        "hubs": [
            {
                "repo_id": "hub-1",
                "name": "示例 hub",
                "manifest_url": "https://example.org/manifest.json",
                "pubkey_fingerprint": "a" * 64,
                "status": "active",
                "description": "描述",
                "maintainer": {"name": "维护者"},
            }
        ],
    }
    data.update(overrides)
    return data


@pytest.mark.parametrize("status", [["active"], {"s": "active"}, 1, None, True])
def test_hub_status_container_rejected_not_typeerror(status):
    # 原崩点：容器 status 对 frozenset 做 in 判定抛 TypeError，
    # 穿透 fetch_registry_index 只捕 RegistryError 的兜底。
    data = _index()
    data["hubs"][0]["status"] = status
    with pytest.raises(RegistryError):
        parse_registry_index(data)
    assert fetch_registry_index("https://x", fetch_json=lambda _u: data) is None


@pytest.mark.parametrize("repo_id", [["hub-1"], {"id": 1}, "", "   ", 42, "x" * 4097])
def test_hub_repo_id_identity_rejected(repo_id):
    data = _index()
    data["hubs"][0]["repo_id"] = repo_id
    with pytest.raises(RegistryError):
        parse_registry_index(data)


@pytest.mark.parametrize("registry_id", [["r"], "", "x" * 4097, 7])
def test_registry_id_identity_rejected(registry_id):
    with pytest.raises(RegistryError):
        parse_registry_index(_index(registry_id=registry_id))


def test_registry_display_text_only_str():
    data = _index(name={"a": 1}, updated_at=["2026"])
    data["hubs"][0].update(
        name=["hub"], description={"a": 1}, maintainer={"name": ["m"]}
    )
    index = parse_registry_index(data)
    assert index.name == "reg-1"  # 回退身份，不垃圾化
    assert index.updated_at == ""
    assert index.hubs[0].name == "hub-1"
    assert index.hubs[0].description == ""
    assert index.hubs[0].maintainer_name == ""


def test_registry_url_length_bound():
    data = _index()
    data["hubs"][0]["manifest_url"] = "https://e.org/" + "x" * 4096
    with pytest.raises(RegistryError):
        parse_registry_index(data)
    data = _index()
    data["hubs"][0]["mirrors"] = ["https://e.org/" + "x" * 4096]
    with pytest.raises(RegistryError):
        parse_registry_index(data)


@pytest.mark.parametrize(
    ("required", "expected"),
    [("false", False), ("0", False), ([], False), (0, False), (False, False)],
)
def test_trust_required_string_false_not_inverted(required, expected):
    index = parse_registry_index(_index(trust={"required": required}))
    assert index.trust_required is expected


@pytest.mark.parametrize("required", [True, 1, "true", "1"])
def test_trust_required_true_forms_need_signature(required):
    with pytest.raises(RegistryError):
        parse_registry_index(_index(trust={"required": required}))


def test_claim_source_id_bound():
    data = _index(
        claims=[
            {
                "repo_id": "hub-1",
                "source_id": "x" * 4097,
                "claimed_by": "bob",
                "since": "2026-01-01",
            }
        ]
    )
    with pytest.raises(RegistryError):
        parse_registry_index(data)


def test_signature_status_container_key_is_invalid_not_crash():
    assert signature_status({"trust": {"pubkey": ["a"], "signature": "b" * 128}}) == (
        "signed-invalid"
    )
    assert signature_status({"trust": {"pubkey": "", "signature": ""}}) == "unsigned"


def test_registry_index_signature_status_container_rejected():
    with pytest.raises(RegistryError):
        RegistryIndex(
            registry_id="r",
            name="n",
            updated_at="",
            hubs=(),
            trust_required=False,
            signature_status=["unsigned"],  # type: ignore[arg-type]
        )


def test_list_hubs_unknown_status_sorts_last_not_keyerror():
    hub = RegistryHub(
        repo_id="h",
        name="h",
        manifest_url="https://e.org/m.json",
        pubkey_fingerprint="a" * 64,
        status="weird",
    )
    index = RegistryIndex(
        registry_id="r",
        name="n",
        updated_at="",
        hubs=(hub,),
        trust_required=False,
        signature_status="unsigned",
    )
    assert list_hubs(index) == [hub]


def test_legal_registry_unchanged_and_input_not_mutated():
    data = _index()
    snapshot = copy.deepcopy(data)
    index = parse_registry_index(data)
    assert data == snapshot
    assert index.registry_id == "reg-1"
    assert index.name == "示例注册表"
    assert index.updated_at == "2026-01-01"
    assert index.hubs[0].repo_id == "hub-1"
    assert index.hubs[0].name == "示例 hub"
    assert index.hubs[0].description == "描述"
    assert index.hubs[0].maintainer_name == "维护者"


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (10**400, 10**15),
        (-(10**400), -(10**15)),
        ("9" * 5000, 10**15),
        ("-" + "9" * 5000, -(10**15)),
        ("42", 42),
        ("²", 0),
        (True, 0),
        (1.9, 0),
    ],
)
def test_safe_int_clamped(value, expected):
    assert safe_int(value) == expected


def test_summary_containers_not_garbage():
    out = normalize_summary(
        {
            "entry_id": ["e"],
            "title": {"a": 1},
            "preview": ["p"],
            "source_key": {"x": 1},
            "source_label": ["l"],
            "fetched_at": {"a": 1},
            "category": ["c"],
            "content_mode": ["segmented"],
            "current_revision_id": ["r"],
            "authority": {"a": 1},
            "author": ["a"],
            "license": {"a": 1},
            "source": ["s"],
        },
        "auth-1",
    )
    assert out["entry_id"] == out["title"] == out["preview"] == ""
    assert out["source_key"] == out["source_label"] == out["fetched_at"] == ""
    assert out["category"] == out["current_revision_id"] == ""
    assert out["content_mode"] == "inline"
    assert out["authority"] == "auth-1"
    assert out["author"] == out["license"] == out["source"] == ""


def test_summary_counts_and_identity_bounds():
    out = normalize_summary(
        {
            "entry_id": "x" * 4097,
            "char_count": 10**400,
            "segment_count": -5,
            "segment_size_hint": "9" * 5000,
            "license": "z" * 100000,
            "content_mode": "segmented",
        },
        "auth-1",
    )
    assert out["entry_id"] == ""  # 身份超界丢弃不截断
    assert out["char_count"] == out["charCount"] == 10**15
    assert out["segment_count"] == 0
    assert out["segment_size_hint"] == 10**15
    assert len(out["license"]) == 512
    assert out["content_mode"] == "segmented"
    assert normalize_summary({"char_count": -100}, "a")["char_count"] == 0
    assert normalize_summary({"content_mode": "weird"}, "a")["content_mode"] == "inline"


def test_source_containers_and_bounds():
    out = normalize_source(
        {
            "id": 10**400,
            "source_key": ["k"],
            "label": {"a": 1},
            "char_count": "9" * 5000,
            "entry_count": -3,
            "rights_summary": {"a": 1},
            "updated_at": ["u"],
        }
    )
    assert out["id"] == 10**15
    assert out["source_key"] == out["label"] == ""
    assert out["char_count"] == 10**15
    assert out["entry_count"] == 0
    assert out["rights_summary"] == out["updated_at"] == ""


def test_legal_summary_and_source_unchanged():
    out = normalize_summary(
        {
            "entry_id": "e1",
            "title": "标题",
            "source_key": "k1",
            "char_count": 123,
            "content_mode": "segmented",
            "authority": "script:abc",
            "license": "CC0",
            "source": "出处",
            "fetched_at": "2026-01-01",
        },
        "auth-1",
    )
    assert out["entry_id"] == "e1"
    assert out["title"] == "标题"
    assert out["char_count"] == 123
    assert out["content_mode"] == "segmented"
    assert out["authority"] == "script:abc"
    assert out["license"] == "CC0"
    assert out["fetched_at"] == "2026-01-01"
    src = normalize_source({"source_key": "k1", "entry_count": "3", "id": 7})
    assert src["label"] == "k1"
    assert src["entry_count"] == 3
    assert src["id"] == 7
