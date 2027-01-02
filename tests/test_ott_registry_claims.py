"""OTT SDK 注册表 claims 解析（ADR-465：认领中间态发布通道）。

覆盖：合法认领解析 + 往返 dict + find_claim；claims 缺失兼容旧索引；
形状错 / handle 非法 / 日期非法 / repo_id 不是已列 hub / 重复认领一律
拒绝整份索引（严格口径，与 ipfs_cid 同款）；已发 registry.json 实地
解析（相邻 ott-source-hub 仓存在时，6 条认领与 claims.json 同步）。
"""

import copy
import json
from pathlib import Path

import pytest

from src.backend.ott_sdk.registry import (
    RegistryClaim,
    RegistryError,
    find_claim,
    parse_registry_index,
    registry_index_to_dict,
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
            },
        ],
        "trust": {"pubkey": PUBKEY, "required": False},
    }


def _claim(**overrides) -> dict:
    claim = {
        "repo_id": "io.example.hub-a",
        "source_id": "hitokoto",
        "claimed_by": "whynusn",
        "since": "2026-11-24",
    }
    claim.update(overrides)
    return claim


def test_claims_parse_and_round_trip():
    data = _sample_index()
    data["claims"] = [
        _claim(),
        _claim(source_id="jisubei", claimed_by="someone", since="2026-11-20"),
    ]
    index = parse_registry_index(data)
    assert index.claims == (
        RegistryClaim("io.example.hub-a", "hitokoto", "whynusn", "2026-11-24"),
        RegistryClaim("io.example.hub-a", "jisubei", "someone", "2026-11-20"),
    )
    payload = registry_index_to_dict(index)
    assert payload["claims"] == data["claims"]
    json.dumps(payload)  # QML bridge 须可序列化


def test_claims_absent_is_compatible():
    index = parse_registry_index(_sample_index())
    assert index.claims == ()
    assert registry_index_to_dict(index)["claims"] == []


def test_find_claim_hit_and_miss():
    index = parse_registry_index({**_sample_index(), "claims": [_claim()]})
    found = find_claim(index, "io.example.hub-a", "hitokoto")
    assert found is not None and found.claimed_by == "whynusn"
    assert find_claim(index, "io.example.hub-a", "no-such-source") is None
    assert find_claim(index, "io.example.hub-b", "hitokoto") is None


def test_claims_must_be_a_list():
    with pytest.raises(RegistryError, match="claims must be a list"):
        parse_registry_index({**_sample_index(), "claims": {"repo_id": "x"}})


def test_claim_bad_handle_rejected():
    for bad in ("-leading-dash", "has space", "a" * 40, ""):
        with pytest.raises(RegistryError, match="claimed_by"):
            parse_registry_index(
                {**_sample_index(), "claims": [_claim(claimed_by=bad)]}
            )


def test_claim_bad_since_rejected():
    for bad in (
        "2026-13-01",
        "2026-02-30",
        "24/11/2026",
        "2026-11-24T00:00:00",
        20261124,
    ):
        with pytest.raises(RegistryError, match="since"):
            parse_registry_index({**_sample_index(), "claims": [_claim(since=bad)]})


def test_claim_unknown_repo_rejected():
    with pytest.raises(RegistryError, match="not a listed hub"):
        parse_registry_index(
            {**_sample_index(), "claims": [_claim(repo_id="io.example.no-such-hub")]}
        )


def test_claim_duplicate_rejected():
    with pytest.raises(RegistryError, match="duplicate claim"):
        parse_registry_index(
            {**_sample_index(), "claims": [_claim(), _claim(claimed_by="someone-else")]}
        )


def test_claim_missing_or_unknown_field_rejected():
    missing = _claim()
    del missing["since"]
    with pytest.raises(RegistryError, match="missing required field"):
        parse_registry_index({**_sample_index(), "claims": [missing]})
    with pytest.raises(RegistryError, match="unknown fields"):
        parse_registry_index(
            {**_sample_index(), "claims": [_claim(note="internal note")]}
        )


def test_claim_non_object_rejected():
    with pytest.raises(RegistryError, match="not an object"):
        parse_registry_index({**_sample_index(), "claims": ["hitokoto"]})


@pytest.mark.skipif(
    not SHIPPED_REGISTRY.is_file(),
    reason="ott-source-hub repo not found adjacent to typetype",
)
def test_shipped_registry_claims_match_claims_json():
    data = json.loads(SHIPPED_REGISTRY.read_text(encoding="utf-8"))
    index = parse_registry_index(data)
    assert len(index.claims) == 6
    assert {c.repo_id for c in index.claims} == {"io.github.whynusn.ott-source-hub"}
    assert {c.source_id for c in index.claims} == {
        "hitokoto",
        "jisubei",
        "jinrishici",
        "zenquotes",
        "texts-library",
        "jokeapi",
    }
    # 与 claims.json 逐条一致（注册表只是再发布）。
    claims_doc = json.loads((HUB_ROOT / "claims.json").read_text(encoding="utf-8"))
    expected = {
        (c["source_id"], c["claimed_by"], c["since"]) for c in claims_doc["claims"]
    }
    actual = {(c.source_id, c.claimed_by, c.since) for c in index.claims}
    assert actual == expected
    assert copy.deepcopy(registry_index_to_dict(index))["claims"] == data["claims"]
