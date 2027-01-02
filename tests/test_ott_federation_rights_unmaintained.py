"""源级 rights.status=unmaintained 的联邦服务与展示口径（ADR-009 part2）。

协议层（open-typing-texts）与 hub 侧（ott-source-hub ADR-009）已加
unmaintained；客户端侧：

- manifest 归一化保留 unmaintained（见 test_ott_repo_manifest）；
- 联邦建客户端时防御白名单须放行 unmaintained——源继续服务，
  只在展示层降级（组头「无人维护」徽章 + 详情弹窗状态行）；
- taken-down 仍不建客户端（对照）；非法 status 仍回退 active；
- taken_down_sources 只收 taken-down，不收 unmaintained。

只引 integration + ott_sdk，不做网络：manifest 由 mock HTTP 喂给
RepoManifestCache（test_ott_default_enabled 同款 harness）。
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
from src.backend.ott_sdk.federation import taken_down_sources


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


def _manifest() -> dict:
    return {
        "protocol": "ott-repo",
        "version": "1.0",
        "type": "repository",
        "repo_id": "rights-test",
        "name": "Rights Test",
        "mirrors": [{"url": "https://x.example.org/ott-repo.json", "priority": 1}],
        "sources": [
            {
                "type": "ott-instance",
                "authority": "unmaintained-instance",
                "label": "Unmaintained Instance",
                "endpoints": [
                    {
                        "url": "https://x.example.org/static/",
                        "profile": "static",
                        "priority": 1,
                    }
                ],
                "rights": {"license": "CC-BY", "status": "unmaintained"},
            },
            {
                "type": "ott-instance",
                "authority": "taken-down-instance",
                "label": "Taken Down Instance",
                "endpoints": [
                    {
                        "url": "https://x.example.org/static2/",
                        "profile": "static",
                        "priority": 1,
                    }
                ],
                "rights": {"license": "CC-BY", "status": "taken-down"},
            },
            {
                "type": "ott-instance",
                "authority": "bogus-instance",
                "label": "Bogus Instance",
                "endpoints": [
                    {
                        "url": "https://x.example.org/static3/",
                        "profile": "static",
                        "priority": 1,
                    }
                ],
                "rights": {"license": "CC-BY", "status": "removed"},
            },
        ],
    }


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


def test_unmaintained_source_still_served_with_status_kept(tmp_path) -> None:
    """unmaintained 继续建客户端、继续服务，_authority_meta 保留原状态。"""
    provider = _federation(tmp_path, _manifest())
    clients = provider._build_clients()
    assert "unmaintained-instance" in clients
    meta = provider._authority_meta["unmaintained-instance"]
    assert meta["rights"]["status"] == "unmaintained"
    assert meta["rights"]["license"] == "CC-BY"


def test_taken_down_source_still_skipped(tmp_path) -> None:
    """对照：taken-down 仍不建客户端（D6 门禁不动）。"""
    provider = _federation(tmp_path, _manifest())
    clients = provider._build_clients()
    assert "taken-down-instance" not in clients
    assert "taken-down-instance" not in provider._authority_meta
    assert "taken-down-instance" in provider.taken_down_authorities()


def test_bogus_status_still_falls_back_to_active(tmp_path) -> None:
    """对照：非法 status 仍按 active 计（防御口径不动）。"""
    provider = _federation(tmp_path, _manifest())
    clients = provider._build_clients()
    assert "bogus-instance" in clients
    assert provider._authority_meta["bogus-instance"]["rights"]["status"] == "active"


def test_taken_down_sources_excludes_unmaintained() -> None:
    """订阅摘要的 taken_down_sources 只收 taken-down，不收 unmaintained。"""
    result = taken_down_sources(_manifest())
    assert result == [
        {"label": "Taken Down Instance", "authority": "taken-down-instance"}
    ]
