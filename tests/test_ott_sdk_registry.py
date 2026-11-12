"""OTT SDK 注册表索引只读客户端测试（D1-part2）。

覆盖：形状校验（与 hub 仓 tools/registry_check.py 同口径）、签名状态
判定（真密钥签发/篡改/缺失）、hub 排序与 suspended 过滤、抓取失败
折叠为 None、trust.required=true 时拒收未签名索引、已发 registry.json
实地解析（相邻 ott-source-hub 仓存在时）。
"""

import copy
import json
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from src.backend.ott_sdk.registry import (
    DEFAULT_REGISTRY_URL,
    RegistryError,
    fetch_registry_index,
    list_hubs,
    parse_registry_index,
    registry_index_to_dict,
    signature_status,
)

HUB_ROOT = Path(__file__).resolve().parents[1].parent / "ott-source-hub"
SHIPPED_REGISTRY = HUB_ROOT / "registry" / "registry.json"

PUBKEY = "8b8392d551ddb45173db18ceb076d8cbb0eb46990b91a33a60b51edb45900335"


def _sample_index() -> dict:
    return {
        "protocol": "ott-registry",
        "version": "1.0",
        "type": "registry",
        "registry_id": "io.example.ott-registry",
        "name": "Example Registry",
        "updated_at": "2026-11-12T19:00:00+08:00",
        "maintainer": {"name": "Example"},
        "hubs": [
            {
                "repo_id": "io.example.hub-a",
                "name": "Hub A",
                "manifest_url": "https://example.org/a/ott-repo.json",
                "pubkey_fingerprint": PUBKEY,
                "status": "active",
                "description": "Active hub",
                "tags": ["quotes"],
                "languages": ["zh"],
                "mirrors": ["https://cdn.example.org/a/ott-repo.json"],
                "endorsements": [],
                "maintainer": {"name": "Alice"},
            },
            {
                "repo_id": "io.example.hub-b",
                "name": "Hub B",
                "manifest_url": "https://example.org/b/ott-repo.json",
                "pubkey_fingerprint": "0" * 64,
                "status": "unmaintained",
                "description": "Old hub",
                "tags": [],
                "endorsements": [
                    {"endorser_repo_id": "io.example.hub-a", "signature": "a" * 128}
                ],
            },
            {
                "repo_id": "io.example.hub-c",
                "name": "Hub C",
                "manifest_url": "https://example.org/c/ott-repo.json",
                "pubkey_fingerprint": "f" * 64,
                "status": "suspended",
                "description": "Suspended hub",
            },
        ],
        "trust": {"pubkey": PUBKEY, "required": False},
    }


def _canonical_bytes(data: dict) -> bytes:
    body = {k: v for k, v in data.items() if k != "trust"}
    return json.dumps(
        body, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")


def _sign(data: dict) -> tuple[str, str]:
    """用临时密钥签发；返回 (pubkey_hex, signature_hex)。"""
    key = Ed25519PrivateKey.generate()
    pub = key.public_key().public_bytes_raw().hex()
    sig = key.sign(_canonical_bytes(data)).hex()
    return pub, sig


def test_parse_valid_index_and_listing_order():
    index = parse_registry_index(_sample_index())
    assert index.registry_id == "io.example.ott-registry"
    assert index.signature_status == "unsigned"
    assert index.trust_required is False
    hubs = list_hubs(index)
    assert [h.repo_id for h in hubs] == ["io.example.hub-a", "io.example.hub-b"]
    assert hubs[0].endorsements == 0
    # hub-b 的一条背书是伪造签名（"a"*128）：形状合法但验签不过，
    # D3-part1 起不计入展示数，只留原始/无效计数。
    assert hubs[1].endorsements == 0
    assert hubs[1].endorsements_raw == 1
    assert hubs[1].endorsements_invalid == 1
    assert hubs[1].maintainer_name == ""
    # suspended 默认隐藏，显式要求时排最后。
    assert [h.repo_id for h in list_hubs(index, include_suspended=True)] == [
        "io.example.hub-a",
        "io.example.hub-b",
        "io.example.hub-c",
    ]


def test_parse_rejects_bad_fingerprint_status_url_and_duplicates():
    bad = _sample_index()
    bad["hubs"][0]["pubkey_fingerprint"] = "xyz"
    with pytest.raises(RegistryError):
        parse_registry_index(bad)
    bad = _sample_index()
    bad["hubs"][0]["status"] = "gone"
    with pytest.raises(RegistryError):
        parse_registry_index(bad)
    bad = _sample_index()
    bad["hubs"][0]["manifest_url"] = "http://example.org/a/ott-repo.json"
    with pytest.raises(RegistryError):
        parse_registry_index(bad)
    bad = _sample_index()
    bad["hubs"][1]["repo_id"] = "io.example.hub-a"
    with pytest.raises(RegistryError):
        parse_registry_index(bad)
    bad = _sample_index()
    bad["hubs"][1]["endorsements"] = [{"endorser_repo_id": "x", "signature": "zz"}]
    with pytest.raises(RegistryError):
        parse_registry_index(bad)
    with pytest.raises(RegistryError):
        parse_registry_index({"protocol": "ott-registry"})
    with pytest.raises(RegistryError):
        parse_registry_index(_sample_index() | {"hubs": []})


def test_signature_status_valid_invalid_unsigned():
    data = _sample_index()
    assert signature_status(data) == "unsigned"
    pub, sig = _sign(data)
    data["trust"] = {"pubkey": pub, "signature": sig, "required": True}
    assert signature_status(data) == "signed-valid"
    assert parse_registry_index(data).signature_status == "signed-valid"
    tampered = copy.deepcopy(data)
    tampered["hubs"][0]["name"] = "Tampered"
    assert signature_status(tampered) == "signed-invalid"
    wrong_key = copy.deepcopy(data)
    wrong_key["trust"]["pubkey"] = (
        Ed25519PrivateKey.generate().public_key().public_bytes_raw().hex()
    )
    assert signature_status(wrong_key) == "signed-invalid"


def test_fetch_returns_none_on_any_failure():
    assert fetch_registry_index(fetch_json=lambda url: None) is None
    assert fetch_registry_index(fetch_json=lambda url: {"protocol": "nope"}) is None
    assert fetch_registry_index(fetch_json=lambda url: ["not", "a", "dict"]) is None

    def _boom(url):
        raise RuntimeError("network down")

    assert fetch_registry_index(fetch_json=_boom) is None


def test_fetch_accepts_unsigned_when_not_required_and_refuses_when_required():
    data = _sample_index()
    assert fetch_registry_index(fetch_json=lambda url: data) is not None
    data["trust"] = {"pubkey": PUBKEY, "required": True}
    assert fetch_registry_index(fetch_json=lambda url: data) is None
    pub, sig = _sign(data)
    data["trust"] = {"pubkey": pub, "signature": sig, "required": True}
    index = fetch_registry_index(fetch_json=lambda url: data)
    assert index is not None and index.signature_status == "signed-valid"


def test_index_to_dict_is_qml_ready():
    payload = registry_index_to_dict(parse_registry_index(_sample_index()))
    assert payload["signature_status"] == "unsigned"
    assert payload["trust_required"] is False
    assert [h["repo_id"] for h in payload["hubs"]] == [
        "io.example.hub-a",
        "io.example.hub-b",
    ]
    assert payload["hubs"][0]["manifest_url"].startswith("https://")
    assert payload["hubs"][0]["endorsements"] == 0
    assert payload["hubs"][1]["endorsements"] == 0  # 伪造背书不计入
    assert payload["hubs"][1]["endorsements_raw"] == 1
    assert payload["hubs"][1]["endorsements_invalid"] == 1
    json.dumps(payload)  # must be JSON-serialisable for the QML bridge


def test_index_to_dict_exposes_verified_endorsers_and_invalid_hint():
    """D3-part2：dict 透传已验背书人名单与无效计数，伪造的只计无效。

    hub-b 带两条背书：hub-a 的真签（用 hub-a 的私钥签背书消息）与
    hub-c 的伪造签（形状合法但验不过）。展示只能看到 hub-a；伪造的
    只留 endorsements_invalid 计数，没有名单。
    """
    from src.backend.ott_sdk.endorsements import endorsement_message_bytes

    data = _sample_index()
    key_a = Ed25519PrivateKey.generate()
    pub_a = key_a.public_key().public_bytes_raw().hex()
    data["hubs"][0]["pubkey_fingerprint"] = pub_a
    target = data["hubs"][1]
    valid_sig = key_a.sign(
        endorsement_message_bytes(target["repo_id"], target["pubkey_fingerprint"])
    ).hex()
    target["endorsements"] = [
        {"endorser_repo_id": "io.example.hub-a", "signature": valid_sig},
        {"endorser_repo_id": "io.example.hub-c", "signature": "a" * 128},
    ]
    index = parse_registry_index(data)
    hub_b = [h for h in index.hubs if h.repo_id == "io.example.hub-b"][0]
    assert hub_b.endorsements == 1
    assert hub_b.endorsed_by == ("io.example.hub-a",)
    assert hub_b.endorsements_raw == 2
    assert hub_b.endorsements_invalid == 1
    payload = registry_index_to_dict(index)
    dict_b = [h for h in payload["hubs"] if h["repo_id"] == "io.example.hub-b"][0]
    assert dict_b["endorsements"] == 1
    assert dict_b["endorsed_by"] == ["io.example.hub-a"]
    assert dict_b["endorsements_raw"] == 2
    assert dict_b["endorsements_invalid"] == 1
    assert payload["hubs"][0]["endorsed_by"] == []
    json.dumps(payload)  # must be JSON-serialisable for the QML bridge


def test_default_registry_url_points_at_official_hub_repo():
    assert DEFAULT_REGISTRY_URL.startswith(
        "https://raw.githubusercontent.com/whynusn/ott-source-hub/"
    )
    assert DEFAULT_REGISTRY_URL.endswith("/registry/registry.json")


@pytest.mark.skipif(
    not SHIPPED_REGISTRY.is_file(),
    reason="ott-source-hub repo not found adjacent to typetype",
)
def test_shipped_registry_parses_and_lists_official_hub():
    data = json.loads(SHIPPED_REGISTRY.read_text(encoding="utf-8"))
    index = parse_registry_index(data)
    assert index.signature_status == "unsigned"  # 维护者发布时才签（ADR-002）
    hubs = list_hubs(index)
    assert len(hubs) == 1
    assert hubs[0].repo_id == "io.github.whynusn.ott-source-hub"
    assert hubs[0].status == "active"
