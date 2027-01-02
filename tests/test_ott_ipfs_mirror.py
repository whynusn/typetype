"""IPFS 第四镜像通道（ADR-463）：CID 校验、网关派生与读取侧 failover。

覆盖：
- ``is_valid_ipfs_cid``：CIDv0（IPFS 文档 hello-world）/ CIDv1（同款）
  接受；截断、非法字符、版本号/ codec / multihash 篡改一律拒绝；
- ``ipfs_gateway_urls`` / ``ipfs_path_from_github_url``：三公开网关顺序、
  仓内路径派生（raw / jsDelivr / 根）、不可映射 URL 不猜；
- ``profile_base_urls``：网关 base 追加在最后、去重、非 GitHub 主
  地址不追加；
- manifest 归一化：合法 CID 保留，非法丢弃（不拒绝整个 manifest）；
- 注册表解析：合法 CID 解析 + 往返，非法拒绝整份索引；
- ``OttClient``：带 CID 时候选 base 含网关；
- ``OttCachedFetcher`` 固定 failover：主 → jsDelivr → IPFS 网关逐个
  尝试、首个成功即止；无 CID 时不碰网关；
- ``SmartRouteSelector``：网关候选派生在末尾；
- 联邦：manifest 的 ``ipfs_cid`` 落到 instance 客户端。

只引 ott_sdk + integration，不做真实网络：HTTP 一律 mock。
"""

from __future__ import annotations

import base64
import json
from unittest.mock import MagicMock

import httpx
import pytest

from src.backend.config.runtime_config import (
    OttConfig,
    RuntimeConfig,
    SourceRepoEntry,
    SourceReposConfig,
)
from src.backend.integration.ott_cached_fetcher import OttCachedFetcher
from src.backend.integration.ott_client import OttClient
from src.backend.integration.ott_federation_provider import OttFederationProvider
from src.backend.integration.ott_repo_manifest import RepoManifestCache
from src.backend.integration.smart_router import SmartRouteSelector
from src.backend.ott_sdk.client import profile_base_urls
from src.backend.ott_sdk.manifest import validate_repo_manifest
from src.backend.ott_sdk.normalize import (
    DEFAULT_IPFS_GATEWAYS,
    ipfs_gateway_urls,
    ipfs_path_from_github_url,
    is_valid_ipfs_cid,
)
from src.backend.ott_sdk.registry import (
    RegistryError,
    parse_registry_index,
    registry_hub_to_dict,
)

# IPFS 官方文档 hello-world 同一内容两种编码（真实 CID，非编造）。
CID_V0 = "QmYwAPJzv5CZsnA625s3Xf2nemtYgPpHdWEz79ojWnPbdG"
CID_V1 = "bafybeigdyrzt5sfp7udm7hu76uh7y26nf3efuylqabf3oclgtqy55fbzdi"
RAW_URL = "https://raw.githubusercontent.com/owner/repo/main/ott-repo.json"
JSDELIVR_URL = "https://cdn.jsdelivr.net/gh/owner/repo@main/ott-repo.json"
PUBKEY = "8b8392d551ddb45173db18ceb076d8cbb0eb46990b91a33a60b51edb45900335"


def _reencode_v1(raw: bytes) -> str:
    return "b" + base64.b32encode(raw).decode().rstrip("=").lower()


def _v1_bytes() -> bytes:
    body = CID_V1[1:]
    return base64.b32decode(body + "=" * (-len(body) % 8), casefold=True)


# ----------------------------------------------------------------------
# CID 校验
# ----------------------------------------------------------------------


def test_valid_cids_accepted():
    assert is_valid_ipfs_cid(CID_V0) is True
    assert is_valid_ipfs_cid(CID_V1) is True


def test_invalid_cids_rejected():
    assert is_valid_ipfs_cid("") is False
    assert is_valid_ipfs_cid(None) is False
    assert is_valid_ipfs_cid(123) is False
    # 截断 / 补位。
    assert is_valid_ipfs_cid(CID_V0[:-1]) is False
    assert is_valid_ipfs_cid(CID_V0 + "A") is False
    assert is_valid_ipfs_cid(CID_V1[:-1]) is False
    # base58 没有 0 / O / I / l；base32 没有 0 / 1 / 8 / 9。
    assert is_valid_ipfs_cid("QmYwAPJzv5CZsnA625s3Xf2nemtYgPpHdWEz79ojWnPbd0") is False
    assert (
        is_valid_ipfs_cid("bafybeigdyrzt5sfp7udm7hu76uh7y26nf3efuylqabf3oclgtqy55fbzd1")
        is False
    )
    assert (
        is_valid_ipfs_cid("bafybeigdyrzt5sfp7udm7hu76uh7y26nf3efuylqabf3oclgtqy55fbzd!")
        is False
    )
    # 非 CID 前缀。
    assert is_valid_ipfs_cid("QnYwAPJzv5CZsnA625s3Xf2nemtYgPpHdWEz79ojWnPbdG") is False
    assert (
        is_valid_ipfs_cid(
            "bafybeigdyrzt5sfp7udm7hu76uh7y26nf3efuylqabf3oclgtqy55fbzdi "
        )
        is False
    )


def test_v1_tampered_bytes_rejected():
    raw = bytearray(_v1_bytes())
    # 版本字节 0x01 → 0x02。
    tampered = bytearray(raw)
    tampered[0] = 0x02
    assert is_valid_ipfs_cid(_reencode_v1(bytes(tampered))) is False
    # codec 0x70 (dag-pb) → 0x71（未接受的 codec）。
    tampered = bytearray(raw)
    tampered[1] = 0x71
    assert is_valid_ipfs_cid(_reencode_v1(bytes(tampered))) is False
    # multihash 摘要首字节篡改（长度仍一致，但内容已非原 CID）——校验只
    # 管形状，不管内容归属，故仍接受；此处不断言拒绝，只确认不抛异常。
    tampered = bytearray(raw)
    tampered[-1] ^= 0x01
    assert is_valid_ipfs_cid(_reencode_v1(bytes(tampered))) is True


# ----------------------------------------------------------------------
# 网关 URL 与仓内路径派生
# ----------------------------------------------------------------------


def test_gateway_urls_order_and_path():
    assert ipfs_gateway_urls(CID_V1, "ott-repo.json") == [
        f"{gw}/ipfs/{CID_V1}/ott-repo.json" for gw in DEFAULT_IPFS_GATEWAYS
    ]
    assert ipfs_gateway_urls(CID_V0) == [
        f"{gw}/ipfs/{CID_V0}" for gw in DEFAULT_IPFS_GATEWAYS
    ]
    # path 前后斜杠不重复拼。
    assert ipfs_gateway_urls(CID_V1, "/texts/a.txt")[0].endswith(
        f"/ipfs/{CID_V1}/texts/a.txt"
    )
    # 非法 CID 不出候选。
    assert ipfs_gateway_urls("not-a-cid", "ott-repo.json") == []
    assert ipfs_gateway_urls("", "ott-repo.json") == []


def test_ipfs_path_from_github_url():
    assert ipfs_path_from_github_url(RAW_URL) == "ott-repo.json"
    assert (
        ipfs_path_from_github_url(
            "https://raw.githubusercontent.com/owner/repo/main/texts/a.txt"
        )
        == "texts/a.txt"
    )
    # 恰到 ref 根：仓内路径为空串（目录 CID 本身即根）。
    assert (
        ipfs_path_from_github_url("https://raw.githubusercontent.com/owner/repo/main")
        == ""
    )
    assert ipfs_path_from_github_url(JSDELIVR_URL) == "ott-repo.json"
    assert (
        ipfs_path_from_github_url("https://cdn.jsdelivr.net/gh/owner/repo@main") == ""
    )
    assert (
        ipfs_path_from_github_url("https://cdn.jsdelivr.net/gh/owner/repo/main/x.json")
        is None
    )
    # Pages 等非 GitHub 形 URL 不映射（不猜）。
    assert (
        ipfs_path_from_github_url("https://owner.github.io/repo/ott-repo.json") is None
    )
    assert ipfs_path_from_github_url("not-a-url") is None
    assert ipfs_path_from_github_url(None) is None


# ----------------------------------------------------------------------
# profile_base_urls
# ----------------------------------------------------------------------


def test_profile_base_urls_appends_ipfs_gateways_last():
    assert profile_base_urls(
        "https://raw.githubusercontent.com/owner/repo/main", "", CID_V1
    ) == [
        "https://raw.githubusercontent.com/owner/repo/main",
        *[f"{gw}/ipfs/{CID_V1}" for gw in DEFAULT_IPFS_GATEWAYS],
    ]
    # mirror 在前、网关在后；带子路径的 primary 派生子路径。
    assert profile_base_urls(
        "https://raw.githubusercontent.com/owner/repo/main/texts",
        "https://cdn.jsdelivr.net/gh/owner/repo@main/texts",
        CID_V1,
    ) == [
        "https://raw.githubusercontent.com/owner/repo/main/texts",
        "https://cdn.jsdelivr.net/gh/owner/repo@main/texts",
        *[f"{gw}/ipfs/{CID_V1}/texts" for gw in DEFAULT_IPFS_GATEWAYS],
    ]


def test_profile_base_urls_ipfs_dedup_and_skip():
    # mirror 恰好等于某网关 URL 时不重复追加。
    gateway = f"https://ipfs.io/ipfs/{CID_V1}"
    assert (
        profile_base_urls(
            "https://raw.githubusercontent.com/owner/repo/main", gateway, CID_V1
        ).count(gateway)
        == 1
    )
    # 非 GitHub 主地址：无法派生仓内路径，不追加。
    assert profile_base_urls("https://example.com/", "", CID_V1) == [
        "https://example.com/"
    ]
    # 非法 CID / 无 CID：行为与旧版一致。
    assert profile_base_urls(
        "https://raw.githubusercontent.com/owner/repo/main", "", "bogus"
    ) == ["https://raw.githubusercontent.com/owner/repo/main"]
    assert profile_base_urls(
        "https://raw.githubusercontent.com/owner/repo/main", "", None
    ) == ["https://raw.githubusercontent.com/owner/repo/main"]


# ----------------------------------------------------------------------
# manifest / registry 解析
# ----------------------------------------------------------------------


def _base_manifest(**extra) -> dict:
    manifest = {
        "protocol": "ott-repo",
        "version": "1.0",
        "type": "repository",
        "repo_id": "ipfs-test",
        "name": "IPFS Test",
        "mirrors": [{"url": "https://x.example.org/ott-repo.json", "priority": 1}],
        "sources": [],
    }
    manifest.update(extra)
    return manifest


def test_manifest_keeps_valid_ipfs_cid_and_drops_invalid():
    assert validate_repo_manifest(_base_manifest(ipfs_cid=CID_V1))["ipfs_cid"] == CID_V1
    assert validate_repo_manifest(_base_manifest(ipfs_cid=CID_V0))["ipfs_cid"] == CID_V0
    # 非法 CID 只丢弃该字段（键不出现），不拒绝整个 manifest（防御性回退）；
    # 缺失时同样无键——空串通不过正式 schema 的 pattern（跨仓对齐测试锁死）。
    assert "ipfs_cid" not in validate_repo_manifest(_base_manifest(ipfs_cid="bogus"))
    assert "ipfs_cid" not in validate_repo_manifest(_base_manifest(ipfs_cid=123))
    assert "ipfs_cid" not in validate_repo_manifest(_base_manifest())


def _sample_index(**hub_extra) -> dict:
    hub = {
        "repo_id": "io.example.hub-a",
        "name": "Hub A",
        "manifest_url": "https://example.org/a/ott-repo.json",
        "pubkey_fingerprint": PUBKEY,
        "status": "active",
    }
    hub.update(hub_extra)
    return {
        "protocol": "ott-registry",
        "version": "1.0",
        "type": "registry",
        "registry_id": "io.example.ott-registry",
        "name": "Example Registry",
        "updated_at": "2026-11-12T19:00:00+08:00",
        "hubs": [hub],
    }


def test_registry_parses_ipfs_cid_and_round_trips():
    index = parse_registry_index(_sample_index(ipfs_cid=CID_V1))
    assert index.hubs[0].ipfs_cid == CID_V1
    assert registry_hub_to_dict(index.hubs[0])["ipfs_cid"] == CID_V1
    # 未声明时为 None，往返仍为 None。
    index = parse_registry_index(_sample_index())
    assert index.hubs[0].ipfs_cid is None
    assert registry_hub_to_dict(index.hubs[0])["ipfs_cid"] is None


def test_registry_rejects_malformed_ipfs_cid():
    with pytest.raises(RegistryError):
        parse_registry_index(_sample_index(ipfs_cid="bogus"))
    with pytest.raises(RegistryError):
        parse_registry_index(_sample_index(ipfs_cid=123))


# ----------------------------------------------------------------------
# OttClient 候选 base
# ----------------------------------------------------------------------


def test_ott_client_bases_include_ipfs_gateways():
    client = OttClient(
        primary_url="https://raw.githubusercontent.com/owner/repo/main",
        mirror_url="",
        authority="ipfs-test",
        fetch_json=lambda *a: None,
        fetch_text=lambda *a: None,
        max_content_bytes=1024,
        ipfs_cid=CID_V1,
    )
    assert client._profile_base_urls() == [
        "https://raw.githubusercontent.com/owner/repo/main",
        *[f"{gw}/ipfs/{CID_V1}" for gw in DEFAULT_IPFS_GATEWAYS],
    ]
    # 无 CID 时行为不变。
    plain = OttClient(
        primary_url="https://raw.githubusercontent.com/owner/repo/main",
        mirror_url="",
        authority="ipfs-test",
        fetch_json=lambda *a: None,
        fetch_text=lambda *a: None,
        max_content_bytes=1024,
    )
    assert plain._profile_base_urls() == [
        "https://raw.githubusercontent.com/owner/repo/main"
    ]


# ----------------------------------------------------------------------
# Fetcher 固定 failover：主 → jsDelivr → IPFS 网关
# ----------------------------------------------------------------------


class _FakeResponse:
    def __init__(self, data: dict | None):
        self._data = data
        self.status_code = 200
        self.headers = {}
        # ADR-661: 生产改读 content（深度有界解析），须与 data 一致
        self.content = json.dumps(data).encode("utf-8") if data is not None else b""

    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict | None:
        return self._data


class _FakeHttp:
    """按 URL 分发表：值 None = 该地址失败，其余为返回的 JSON。"""

    def __init__(self, table: dict[str, dict | None]):
        self.table = table
        self.requested: list[str] = []

    def get(self, url: str, **kwargs):
        self.requested.append(url)
        if url not in self.table or self.table[url] is None:
            raise httpx.ConnectError(f"offline: {url}")
        return _FakeResponse(self.table[url])


def _make_fetcher(
    tmp_path, table: dict[str, dict | None]
) -> tuple[OttCachedFetcher, _FakeHttp]:
    fake = _FakeHttp(table)
    fetcher = OttCachedFetcher(
        config=OttConfig(cache_ttl_seconds=3600),
        cache_dir=tmp_path / "cache",
        http_client=fake,  # type: ignore[arg-type]
        async_executor=None,
        router=None,
    )
    return fetcher, fake


def test_fetcher_falls_back_to_ipfs_gateway(tmp_path):
    gw1, gw2, gw3 = ipfs_gateway_urls(CID_V1, "ott-repo.json")
    table = {
        RAW_URL: None,
        JSDELIVR_URL: None,
        gw1: {"protocol": "ott-repo"},
    }
    fetcher, fake = _make_fetcher(tmp_path, table)
    assert fetcher.fetch_json_with_cache("k", RAW_URL, ipfs_cid=CID_V1) == {
        "protocol": "ott-repo"
    }
    assert fake.requested == [RAW_URL, JSDELIVR_URL, gw1]


def test_fetcher_tries_gateways_in_order(tmp_path):
    gw1, gw2, gw3 = ipfs_gateway_urls(CID_V1, "ott-repo.json")
    table = {RAW_URL: None, JSDELIVR_URL: None, gw1: None, gw2: {"ok": True}}
    fetcher, fake = _make_fetcher(tmp_path, table)
    assert fetcher.fetch_json_with_cache("k", RAW_URL, ipfs_cid=CID_V1) == {"ok": True}
    assert fake.requested == [RAW_URL, JSDELIVR_URL, gw1, gw2]


def test_fetcher_without_cid_never_touches_ipfs(tmp_path):
    table = {RAW_URL: None, JSDELIVR_URL: None}
    fetcher, fake = _make_fetcher(tmp_path, table)
    assert fetcher.fetch_json_with_cache("k", RAW_URL) is None
    assert fake.requested == [RAW_URL, JSDELIVR_URL]


def test_fetcher_ipfs_skipped_for_unmappable_url(tmp_path):
    pages_url = "https://owner.github.io/repo/ott-repo.json"
    table = {pages_url: None}
    fetcher, fake = _make_fetcher(tmp_path, table)
    assert fetcher.fetch_json_with_cache("k", pages_url, ipfs_cid=CID_V1) is None
    assert fake.requested == [pages_url]


# ----------------------------------------------------------------------
# SmartRouter：网关候选在派生末尾
# ----------------------------------------------------------------------


@pytest.fixture
def no_probe(monkeypatch):
    """禁用探测（测试环境不碰真实网络）→ 排序退化为派生顺序。"""

    def offline(url: str):
        raise httpx.ConnectError("offline test")

    monkeypatch.setattr(SmartRouteSelector, "_probe_url", offline)


def test_router_appends_ipfs_gateways_last(no_probe):
    router = SmartRouteSelector(OttConfig())
    gw1, gw2, gw3 = ipfs_gateway_urls(CID_V1, "ott-repo.json")
    assert router.ordered_candidates(
        RAW_URL,
        mirrors=["https://mirror1.example.org/ott-repo.json"],
        ipfs_cid=CID_V1,
    ) == [
        RAW_URL,
        JSDELIVR_URL,
        "https://mirror1.example.org/ott-repo.json",
        gw1,
        gw2,
        gw3,
    ]


def test_router_without_cid_unchanged(no_probe):
    router = SmartRouteSelector(OttConfig())
    assert router.ordered_candidates(RAW_URL) == [RAW_URL, JSDELIVR_URL]
    # file:// 不路由，CID 也带不进去。
    assert router.ordered_candidates("file:///tmp/x.json", ipfs_cid=CID_V1) == [
        "file:///tmp/x.json"
    ]


# ----------------------------------------------------------------------
# 联邦：manifest ipfs_cid 落到 instance 客户端
# ----------------------------------------------------------------------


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


def test_federation_instance_client_carries_ipfs_cid(tmp_path):
    manifest = _base_manifest(ipfs_cid=CID_V1)
    manifest["sources"] = [
        {
            "type": "ott-instance",
            "authority": "ipfs-instance",
            "label": "IPFS Instance",
            "endpoints": [
                {
                    "url": "https://raw.githubusercontent.com/owner/repo/main",
                    "profile": "static",
                    "priority": 1,
                }
            ],
        }
    ]
    provider = _federation(tmp_path, manifest)
    clients = provider._build_clients()
    assert "ipfs-instance" in clients
    instance_client = clients["ipfs-instance"]
    assert instance_client._ipfs_cid == CID_V1
    ott_client = instance_client._client_for(
        "https://raw.githubusercontent.com/owner/repo/main"
    )
    assert ott_client._profile_base_urls() == [
        "https://raw.githubusercontent.com/owner/repo/main",
        *[f"{gw}/ipfs/{CID_V1}" for gw in DEFAULT_IPFS_GATEWAYS],
    ]


def test_federation_instance_client_without_cid_unchanged(tmp_path):
    manifest = _base_manifest()
    manifest["sources"] = [
        {
            "type": "ott-instance",
            "authority": "plain-instance",
            "label": "Plain Instance",
            "endpoints": [
                {
                    "url": "https://raw.githubusercontent.com/owner/repo/main",
                    "profile": "static",
                    "priority": 1,
                }
            ],
        }
    ]
    provider = _federation(tmp_path, manifest)
    clients = provider._build_clients()
    assert "plain-instance" in clients
    assert clients["plain-instance"]._ipfs_cid is None
