"""ADR-670：外部元数据集合上限收口。

字节上限只决定读多少，不决定物化多少对象：manifest sources /
mirrors / revocations、注册表 hubs / claims 超限整份拒绝；
instance entries / sources 与桥接 entries 截断并停抓；背书
超限计无效不验签；展示字段截断、身份字段不截断。
"""

from __future__ import annotations

import pytest

from src.backend.integration.ott_client import OttClient
from src.backend.ott_sdk.endorsements import summarize_endorsements
from src.backend.ott_sdk.federation import normalize_bridge_response
from src.backend.ott_sdk.hub_client import InstanceClient
from src.backend.ott_sdk.limits import (
    MAX_BRIDGE_ENTRIES,
    MAX_ENDORSEMENTS_PER_HUB,
    MAX_HUB_MIRRORS,
    MAX_INSTANCE_ENTRIES,
    MAX_INSTANCE_SOURCES,
    MAX_MANIFEST_MIRRORS,
    MAX_MANIFEST_REVOCATIONS,
    MAX_MANIFEST_SOURCES,
    MAX_NAME_CHARS,
    MAX_REGISTRY_CLAIMS,
    MAX_REGISTRY_HUBS,
    MAX_SOURCE_ENDPOINTS,
    MAX_TAGS,
    capped_tags,
    truncate_text,
)
from src.backend.ott_sdk.manifest import validate_repo_manifest
from src.backend.ott_sdk.normalize import normalize_source, normalize_summary
from src.backend.ott_sdk.registry import RegistryError, parse_registry_index


def _manifest(**overrides) -> dict:
    base = {
        "protocol": "ott-repo",
        "version": "1.0",
        "type": "repository",
        "repo_id": "r.example",
        "name": "Demo",
        "mirrors": [{"url": "https://x.example/m.json", "priority": 1}],
        "sources": [],
    }
    base.update(overrides)
    return base


def _hub(i: int, **overrides) -> dict:
    hub = {
        "repo_id": f"h{i}.example",
        "name": "Hub",
        "manifest_url": "https://x.example/m.json",
        "pubkey_fingerprint": "a" * 64,
        "status": "active",
    }
    hub.update(overrides)
    return hub


def _registry(hubs: list, **overrides) -> dict:
    base = {
        "protocol": "ott-registry",
        "version": "1.0",
        "type": "registry",
        "registry_id": "reg.example",
        "name": "Reg",
        "updated_at": "2026-12-10T00:00:00+08:00",
        "hubs": hubs,
    }
    base.update(overrides)
    return base


def test_limits_helpers() -> None:
    assert truncate_text("abc", 3) == "abc"
    assert truncate_text("abcd", 3) == "abc"
    assert capped_tags("nope") == []
    assert capped_tags([" a ", "", 1, None, "b"]) == [" a ", "b"]
    assert len(capped_tags([f"t{i}" for i in range(MAX_TAGS + 50)])) == MAX_TAGS
    assert len(capped_tags(["x" * 500])[0]) == 128


def test_manifest_sources_over_limit_rejected_at_limit_ok() -> None:
    src = {"type": "ott-rule", "rule_id": "r", "rule": {}}
    over = _manifest(
        sources=[dict(src, rule_id=f"r{i}") for i in range(MAX_MANIFEST_SOURCES + 1)]
    )
    assert validate_repo_manifest(over) is None
    at = _manifest(
        sources=[dict(src, rule_id=f"r{i}") for i in range(MAX_MANIFEST_SOURCES)]
    )
    out = validate_repo_manifest(at)
    assert out is not None and len(out["sources"]) == MAX_MANIFEST_SOURCES


def test_manifest_mirrors_and_revocations_over_limit_rejected() -> None:
    mirrors = [
        {"url": f"https://m{i}.example", "priority": 1}
        for i in range(MAX_MANIFEST_MIRRORS + 1)
    ]
    assert validate_repo_manifest(_manifest(mirrors=mirrors)) is None
    revs = [{"content_hash": f"h{i}"} for i in range(MAX_MANIFEST_REVOCATIONS + 1)]
    assert validate_repo_manifest(_manifest(revocations=revs)) is None


def test_manifest_endpoints_truncated_by_priority() -> None:
    endpoints = [
        {"url": f"https://e{i}.example", "priority": i + 1}
        for i in range(MAX_SOURCE_ENDPOINTS + 10)
    ]
    out = validate_repo_manifest(
        _manifest(
            sources=[{"type": "ott-instance", "authority": "a", "endpoints": endpoints}]
        )
    )
    assert out is not None
    kept = out["sources"][0]["endpoints"]
    assert len(kept) == MAX_SOURCE_ENDPOINTS
    assert kept[0]["url"] == "https://e0.example"
    assert kept[-1]["priority"] == MAX_SOURCE_ENDPOINTS


def test_manifest_display_fields_truncated_identity_kept() -> None:
    out = validate_repo_manifest(
        _manifest(
            name="n" * (MAX_NAME_CHARS + 100),
            description="d" * 5000,
            sources=[
                {
                    "type": "ott-rule",
                    "rule_id": "r" * 600,
                    "label": "l" * 600,
                    "rule": {},
                    "tags": [f"t{i}" for i in range(MAX_TAGS + 5)],
                }
            ],
        )
    )
    assert out is not None
    assert len(out["name"]) == MAX_NAME_CHARS
    assert len(out["description"]) == 4096
    assert len(out["sources"][0]["label"]) == 512
    assert len(out["sources"][0]["tags"]) == MAX_TAGS
    # 身份字段不截断（截断造碰撞）
    assert out["sources"][0]["rule_id"] == "r" * 600


def test_registry_hubs_claims_mirrors_over_limit_rejected() -> None:
    with pytest.raises(RegistryError):
        parse_registry_index(_registry([_hub(i) for i in range(MAX_REGISTRY_HUBS + 1)]))
    claims = [
        {
            "repo_id": "h0.example",
            "source_id": f"s{i}",
            "claimed_by": "alice",
            "since": "2026-01-01",
        }
        for i in range(MAX_REGISTRY_CLAIMS + 1)
    ]
    with pytest.raises(RegistryError):
        parse_registry_index(_registry([_hub(0)], claims=claims))
    with pytest.raises(RegistryError):
        parse_registry_index(
            _registry(
                [
                    _hub(
                        0,
                        mirrors=[
                            f"https://m{i}.example" for i in range(MAX_HUB_MIRRORS + 1)
                        ],
                    )
                ]
            )
        )


def test_registry_display_fields_truncated() -> None:
    index = parse_registry_index(
        _registry(
            [
                _hub(
                    0,
                    name="n" * 600,
                    description="d" * 5000,
                    tags=[f"t{i}" for i in range(MAX_TAGS + 5)],
                )
            ]
        )
    )
    hub = index.hubs[0]
    assert len(hub.name) == MAX_NAME_CHARS
    assert len(hub.description) == 4096
    assert len(hub.tags) == MAX_TAGS


def test_endorsement_flood_counted_invalid_without_verify() -> None:
    entries = [
        {"endorser_repo_id": "h0.example", "signature": "b" * 128}
        for _ in range(MAX_ENDORSEMENTS_PER_HUB + 25)
    ]
    summary = summarize_endorsements(
        entries,
        target_repo_id="h1.example",
        target_pubkey_fingerprint="a" * 64,
        fingerprints_by_repo_id={"h0.example": "a" * 64},
    )
    assert summary.verified_count == 0
    assert summary.invalid == MAX_ENDORSEMENTS_PER_HUB + 25
    assert any("over limit" in p for p in summary.problems)


def test_hub_client_service_entries_truncated_and_stops_paging() -> None:
    pages = {"n": 0}
    big = [
        {"entry_id": f"e{i}", "title": "t"} for i in range(MAX_INSTANCE_ENTRIES + 5000)
    ]

    def fetch_json(url: str) -> dict:
        pages["n"] += 1
        return {"entries": big, "pages": 20}

    client = InstanceClient(
        "auth",
        [{"url": "https://x.example", "profile": "service"}],
        fetch_json,
        lambda url: None,
    )
    out = client.list_entries()
    assert out is not None and len(out) == MAX_INSTANCE_ENTRIES
    assert pages["n"] == 1  # 达上限停抓，不再请求后续页


def test_hub_client_static_entries_and_sources_truncated() -> None:
    entries = [{"entry_id": f"e{i}"} for i in range(MAX_INSTANCE_ENTRIES + 10)]
    sources = [{"source_key": f"s{i}"} for i in range(MAX_INSTANCE_SOURCES + 10)]

    def fetch_json(url: str) -> dict:
        return (
            {"entries": entries}
            if url.endswith("entries.json")
            else {"sources": sources}
        )

    client = InstanceClient(
        "auth",
        [{"url": "https://x.example", "profile": "static"}],
        fetch_json,
        lambda url: None,
    )
    assert len(client.list_entries() or []) == MAX_INSTANCE_ENTRIES
    assert len(client.list_sources() or []) == MAX_INSTANCE_SOURCES


def test_ott_client_entries_and_sources_truncated() -> None:
    entries = [{"entry_id": f"e{i}"} for i in range(MAX_INSTANCE_ENTRIES + 10)]
    sources = [{"source_key": f"s{i}"} for i in range(MAX_INSTANCE_SOURCES + 10)]

    def fetch_json(key, url, _etag, _max):
        if "entries" in url:
            return {"entries": entries, "pages": 1}
        return {"sources": sources}

    client = OttClient(
        "https://x.example",
        "",
        "auth",
        fetch_json,
        lambda *a: None,
        0,
        endpoint_profile="service",
    )
    assert len(client.list_entries() or []) == MAX_INSTANCE_ENTRIES
    assert len(client.list_sources() or []) == MAX_INSTANCE_SOURCES


def test_bridge_entries_truncated() -> None:
    data = {
        "entries": [
            {"title": "t" * 600, "content": f"content {i}"}
            for i in range(MAX_BRIDGE_ENTRIES + 50)
        ]
    }
    out = normalize_bridge_response(data)
    assert len(out) == MAX_BRIDGE_ENTRIES
    assert len(out[0]["title"]) == MAX_NAME_CHARS


def test_normalize_summary_source_display_caps() -> None:
    summary = normalize_summary(
        {
            "entry_id": "e" * 600,
            "title": "t" * 600,
            "preview": "p" * 600,
            "tags": ["ok", 1, ""] + [f"t{i}" for i in range(MAX_TAGS + 5)],
        },
        "auth",
    )
    assert len(summary["title"]) == MAX_NAME_CHARS
    assert len(summary["preview"]) == 512
    assert len(summary["tags"]) == MAX_TAGS
    assert summary["entry_id"] == "e" * 600  # 身份不截断
    source = normalize_source({"label": "l" * 600, "description": "d" * 5000})
    assert len(source["label"]) == 512
    assert len(source["description"]) == 4096
