"""认领键 source_id 的端到端贯通（ADR-465）。

- manifest 归一化保留四类源的 source_id（空串/非字符串丢弃，不拒整条源）；
- apply_repo_meta 注入 _source_id；
- 联邦建客户端时 source_meta 带 source_id（rule 源无声明时回退 rule_id）；
- CatalogEntry 收 _claimed_by（缺省 ""）。

只引 integration + ott_sdk，不做网络：manifest 由 mock HTTP 喂给
RepoManifestCache（test_ott_federation_rights_unmaintained 同款 harness）。
"""

import json
from unittest.mock import MagicMock

import httpx

from src.backend.config.runtime_config import (
    OttConfig,
    RuntimeConfig,
    SourceRepoEntry,
    SourceReposConfig,
)
from src.backend.integration.ott_federation_provider import OttFederationProvider
from src.backend.integration.ott_repo_manifest import RepoManifestCache
from src.backend.models.dto.catalog_entry import CatalogEntry
from src.backend.ott_sdk.federation import apply_repo_meta
from src.backend.ott_sdk.manifest import validate_repo_manifest


def _manifest_base() -> dict:
    return {
        "protocol": "ott-repo",
        "version": "1.0",
        "type": "repository",
        "repo_id": "claims-test",
        "name": "Claims Test",
        "mirrors": [{"url": "https://x.example.org/ott-repo.json", "priority": 1}],
        "sources": [],
    }


def _source(kind: str, **overrides) -> dict:
    base = {
        "ott-instance": {
            "type": "ott-instance",
            "authority": "inst",
            "label": "Instance",
            "endpoints": [
                {
                    "url": "https://x.example.org/static/",
                    "profile": "static",
                    "priority": 1,
                }
            ],
        },
        "ott-rule": {
            "type": "ott-rule",
            "rule_id": "myrule",
            "label": "Rule",
            "rule": {"request": {"url": "https://x.example.org/"}, "extract": {}},
        },
        "ott-bridge": {
            "type": "ott-bridge",
            "bridge_kind": "generic-http",
            "endpoint": "https://x.example.org/api",
            "label": "Bridge",
        },
        "ott-script": {
            "type": "ott-script",
            "url": "https://x.example.org/curate.py",
            "label": "Script",
            "checksum": "sha256:" + "ab" * 32,
            "permissions": {"network": ["x.example.org"]},
        },
    }[kind]
    base.update(overrides)
    return base


def test_normalize_keeps_source_id_for_all_source_types():
    manifest = _manifest_base()
    manifest["sources"] = [
        _source("ott-instance", source_id="texts-library"),
        _source("ott-rule", source_id="custom-rule-id"),
        _source("ott-bridge", source_id="jinrishici"),
        _source("ott-script", source_id="zenquotes"),
    ]
    normalized = validate_repo_manifest(manifest)
    assert normalized is not None
    assert [s.get("source_id") for s in normalized["sources"]] == [
        "texts-library",
        "custom-rule-id",
        "jinrishici",
        "zenquotes",
    ]


def test_normalize_drops_empty_or_non_string_source_id():
    manifest = _manifest_base()
    manifest["sources"] = [
        _source("ott-instance", source_id=""),
        _source("ott-rule", source_id="   "),
        _source("ott-bridge", source_id=123),
        _source("ott-script"),  # 缺失 = 键不出现（与 ipfs_cid 同款口径）
    ]
    normalized = validate_repo_manifest(manifest)
    assert normalized is not None
    assert len(normalized["sources"]) == 4  # 坏 source_id 不拒整条源
    assert all("source_id" not in s for s in normalized["sources"])


def test_apply_repo_meta_injects_source_id():
    entries = [{"entry_id": "e1"}]
    apply_repo_meta(
        entries,
        {
            "repo_id": "r",
            "source_label": "L",
            "source_type": "ott-rule",
            "source_id": "myrule",
        },
    )
    assert entries[0]["_source_id"] == "myrule"
    apply_repo_meta(entries, {"repo_id": "r", "source_label": "L"})
    assert entries[0]["_source_id"] == ""  # meta 无 source_id 即 ""


def _mock_http(manifest: dict):
    client = MagicMock(spec=httpx.Client)
    text = json.dumps(manifest)
    response = MagicMock(spec=httpx.Response)
    response.status_code = 200
    response.text = text
    response.headers = {"content-length": str(len(text))}
    response.raise_for_status = MagicMock()
    response.json.return_value = manifest
    response.content = json.dumps(manifest).encode("utf-8")  # ADR-661: 生产改读 content
    client.get.return_value = response
    return client


def _federation(tmp_path, manifest: dict) -> OttFederationProvider:
    config = MagicMock(spec=RuntimeConfig)
    config.ott = OttConfig(cache_ttl_seconds=3600, max_content_bytes=1_048_576)
    config.source_repos = SourceReposConfig(
        repos=[SourceRepoEntry(url="https://x.example.org/ott-repo.json", enabled=True)]
    )
    cache_dir = tmp_path / "repo_manifest"
    cache_dir.mkdir(parents=True, exist_ok=True)
    manifest_cache = RepoManifestCache(
        cache_dir=cache_dir,
        http_client=_mock_http(manifest),
        async_executor=None,
    )
    return OttFederationProvider(runtime_config=config, manifest_cache=manifest_cache)


def test_provider_source_meta_carries_source_id(tmp_path) -> None:
    manifest = _manifest_base()
    manifest["sources"] = [
        _source("ott-instance", authority="inst-a", source_id="texts-library"),
        _source("ott-rule", rule_id="myrule"),  # 无 source_id → 回退 rule_id
        _source("ott-rule", rule_id="other", source_id="custom-id"),  # 声明优先
        _source("ott-bridge", endpoint="https://x.example.org/api"),  # 无回退
    ]
    provider = _federation(tmp_path, manifest)
    clients = provider._build_clients()
    assert provider._authority_meta["inst-a"]["source_id"] == "texts-library"
    assert provider._authority_meta["rule:claims-test:myrule"]["source_id"] == "myrule"
    assert (
        provider._authority_meta["rule:claims-test:other"]["source_id"] == "custom-id"
    )
    bridge_key = next(k for k in clients if k.startswith("bridge:"))
    assert provider._authority_meta[bridge_key]["source_id"] == ""


def test_catalog_entry_claimed_by_default_and_injected():
    assert CatalogEntry.from_dict({"entry_id": "x", "authority": "a"}).claimed_by == ""
    e = CatalogEntry.from_dict(
        {"entry_id": "y", "authority": "a", "_claimed_by": "whynusn"}
    )
    assert e.claimed_by == "whynusn"
