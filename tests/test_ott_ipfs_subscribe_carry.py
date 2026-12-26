"""ADR-464：订阅携带注册表 hub 的 ipfs_cid，首次 manifest 拉取即可用 IPFS。

覆盖：
- ``SourceRepoEntry``：``ipfs_cid`` 只保留合法 CID，非法/非字符串落空串；
- 配置往返：``_to_dict`` / ``_parse_source_repos`` 保留合法 CID、丢弃非法；
- ``add_source_repo``：新建订阅带 CID；去重重订阅更新 CID；无 CID 不清除已存；
- ``set_source_repo_ipfs_cid``：合法设置/清空成功，非法/未知订阅拒绝；
- ``RepoManifestCache``：首次拉取（无缓存）主 + jsDelivr 失败后走订阅 CID
  的网关；无订阅 CID 时不碰网关；已缓存 manifest 的 CID 优先于订阅 CID；
  智能路由版把解析后的 CID 传给 ``ordered_candidates``；
- ``RegistryAdapter``：``addRepo`` 从注册表索引缓存查 hub 的 CID 随订阅
  带进配置；索引刷新后已订阅 hub 的更新 CID 同步进订阅。

只引 ott_sdk + integration + config，不做真实网络：HTTP 一律 mock。
"""

from __future__ import annotations

import json
from unittest.mock import MagicMock

import httpx

from src.backend.config.runtime_config import (
    RuntimeConfig,
    SourceRepoEntry,
)
from src.backend.integration.ott_repo_manifest import RepoManifestCache
from src.backend.ott_sdk.normalize import ipfs_gateway_urls
from src.backend.presentation.adapters.registry_adapter import RegistryAdapter

# IPFS 官方文档 hello-world 同一内容两种编码（真实 CID，非编造）。
CID_V0 = "QmYwAPJzv5CZsnA625s3Xf2nemtYgPpHdWEz79ojWnPbdG"
CID_V1 = "bafybeigdyrzt5sfp7udm7hu76uh7y26nf3efuylqabf3oclgtqy55fbzdi"
RAW_URL = "https://raw.githubusercontent.com/owner/repo/main/ott-repo.json"
JSDELIVR_URL = "https://cdn.jsdelivr.net/gh/owner/repo@main/ott-repo.json"
MIRROR_URL = "https://x.example.org/ott-repo.json"
HUB_URL = "https://example.org/a/ott-repo.json"


def _base_manifest(**extra) -> dict:
    manifest = {
        "protocol": "ott-repo",
        "version": "1.0",
        "type": "repository",
        "repo_id": "ipfs-carry-test",
        "name": "IPFS Carry Test",
        # 校验要求 mirrors 非空（至少一条）；该镜像地址在用例里不被请求
        # （固定 failover 只在无缓存时走它，见下）。
        "mirrors": [{"url": MIRROR_URL, "priority": 1}],
        "sources": [],
    }
    manifest.update(extra)
    return manifest


# ----------------------------------------------------------------------
# 订阅存储：SourceRepoEntry + RuntimeConfig
# ----------------------------------------------------------------------


def test_entry_ipfs_cid_validated_on_init():
    assert SourceRepoEntry(url=RAW_URL, ipfs_cid=CID_V0).ipfs_cid == CID_V0
    assert SourceRepoEntry(url=RAW_URL, ipfs_cid=CID_V1).ipfs_cid == CID_V1
    # 非法 / 非字符串一律落空串 = 未声明（防御口径）。
    assert SourceRepoEntry(url=RAW_URL, ipfs_cid="bogus").ipfs_cid == ""
    assert SourceRepoEntry(url=RAW_URL, ipfs_cid=None).ipfs_cid == ""  # type: ignore[arg-type]
    assert SourceRepoEntry(url=RAW_URL, ipfs_cid=123).ipfs_cid == ""  # type: ignore[arg-type]
    assert SourceRepoEntry(url=RAW_URL).ipfs_cid == ""


def test_config_round_trip_keeps_ipfs_cid():
    config = RuntimeConfig()
    config.add_source_repo(RAW_URL, ipfs_cid=CID_V1)
    dumped = config._to_dict()
    assert dumped["source_repos"][0]["ipfs_cid"] == CID_V1

    restored = RuntimeConfig._from_dict(dumped)
    assert restored.source_repos.repos[0].ipfs_cid == CID_V1

    # 未声明时键不出现（与 etag / pinned_ref 同款条件写出）。
    config2 = RuntimeConfig()
    config2.add_source_repo(RAW_URL)
    assert "ipfs_cid" not in config2._to_dict()["source_repos"][0]

    # JSON 里的非法 CID 解析时丢弃，不污染条目。
    dirty = RuntimeConfig._from_dict(
        {"source_repos": [{"url": RAW_URL, "ipfs_cid": "bogus"}]}
    )
    assert dirty.source_repos.repos[0].ipfs_cid == ""


def test_add_source_repo_carries_ipfs_cid():
    config = RuntimeConfig()
    entry = config.add_source_repo(RAW_URL, ipfs_cid=CID_V1)
    assert entry.ipfs_cid == CID_V1
    assert config.source_repos.repos[0].ipfs_cid == CID_V1
    # 非法 CID 不入库（落空串），不抛错。
    config.add_source_repo(HUB_URL, ipfs_cid="bogus")
    assert config.source_repos.repos[1].ipfs_cid == ""


def test_add_source_repo_dedup_updates_ipfs_cid():
    config = RuntimeConfig()
    config.add_source_repo(RAW_URL, ipfs_cid=CID_V0)
    # 发现页重订阅（同 url）带新 CID → 更新已存 CID，不重复建条目。
    entry = config.add_source_repo(RAW_URL, ipfs_cid=CID_V1)
    assert entry.ipfs_cid == CID_V1
    assert len(config.source_repos.repos) == 1
    # 不带 CID 的重订阅不清除已存 CID。
    entry = config.add_source_repo(RAW_URL)
    assert entry.ipfs_cid == CID_V1
    # 带非法 CID 的重订阅同样不清除已存 CID。
    entry = config.add_source_repo(RAW_URL, ipfs_cid="bogus")
    assert entry.ipfs_cid == CID_V1


def test_set_source_repo_ipfs_cid():
    config = RuntimeConfig()
    config.add_source_repo(RAW_URL)
    # 合法设置成功并持久化。
    assert config.set_source_repo_ipfs_cid(RAW_URL, CID_V1) is True
    assert config.source_repos.repos[0].ipfs_cid == CID_V1
    # 相同值不写盘也返回 True。
    assert config.set_source_repo_ipfs_cid(RAW_URL, CID_V1) is True
    # 清空。
    assert config.set_source_repo_ipfs_cid(RAW_URL, "") is True
    assert config.source_repos.repos[0].ipfs_cid == ""
    # 非法 CID 拒绝，已存值不动。
    config.set_source_repo_ipfs_cid(RAW_URL, CID_V0)
    assert config.set_source_repo_ipfs_cid(RAW_URL, "bogus") is False
    assert config.source_repos.repos[0].ipfs_cid == CID_V0
    # 未知订阅拒绝。
    assert config.set_source_repo_ipfs_cid(HUB_URL, CID_V1) is False


# ----------------------------------------------------------------------
# Manifest 拉取：首次拉取用订阅 CID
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


def _make_cache(tmp_path, table: dict[str, dict | None], router=None):
    fake = _FakeHttp(table)
    cache = RepoManifestCache(
        cache_dir=tmp_path / "repo_manifest",
        http_client=fake,  # type: ignore[arg-type]
        async_executor=None,
        runtime_config=None,
        router=router,
    )
    return cache, fake


def test_first_fetch_uses_subscription_ipfs_cid(tmp_path):
    gw1, _, _ = ipfs_gateway_urls(CID_V1, "ott-repo.json")
    table = {RAW_URL: None, JSDELIVR_URL: None, gw1: _base_manifest()}
    cache, fake = _make_cache(tmp_path, table)
    repo = SourceRepoEntry(url=RAW_URL, ipfs_cid=CID_V1)

    assert cache.get_manifest(repo) is not None
    # 主 → jsDelivr → IPFS 网关（订阅 CID），首个网关成功即止。
    assert fake.requested == [RAW_URL, JSDELIVR_URL, gw1]


def test_first_fetch_without_subscription_cid_no_ipfs(tmp_path):
    table = {RAW_URL: None, JSDELIVR_URL: None}
    cache, fake = _make_cache(tmp_path, table)
    repo = SourceRepoEntry(url=RAW_URL)

    assert cache.get_manifest(repo) is None
    assert fake.requested == [RAW_URL, JSDELIVR_URL]


def test_cached_manifest_cid_wins_over_subscription(tmp_path):
    # 先以主地址拉成功、写缓存：该 manifest 声明 CID_V0。
    gw_v0, _, _ = ipfs_gateway_urls(CID_V0, "ott-repo.json")
    gw_v1, _, _ = ipfs_gateway_urls(CID_V1, "ott-repo.json")
    table = {RAW_URL: _base_manifest(ipfs_cid=CID_V0), gw_v0: _base_manifest()}
    cache, fake = _make_cache(tmp_path, table)
    repo = SourceRepoEntry(url=RAW_URL, ipfs_cid=CID_V1)
    assert cache.get_manifest(repo) is not None

    # 主地址随后失效：强制刷新应走已缓存 manifest 的 CID_V0，而非订阅 CID_V1。
    fake.table[RAW_URL] = None
    fake.requested.clear()
    assert cache.refresh_manifest(repo) is not None
    # 主 → 已缓存镜像（失败）→ IPFS 网关（已缓存 manifest 的 CID_V0）。
    assert fake.requested == [RAW_URL, MIRROR_URL, gw_v0]
    assert gw_v1 not in fake.requested


def test_first_fetch_uses_subscription_cid_when_cached_manifest_has_none(tmp_path):
    # 已缓存 manifest 未声明 CID：刷新时退到订阅 CID。
    gw_v1, _, _ = ipfs_gateway_urls(CID_V1, "ott-repo.json")
    table = {RAW_URL: _base_manifest(), gw_v1: _base_manifest()}
    cache, fake = _make_cache(tmp_path, table)
    repo = SourceRepoEntry(url=RAW_URL, ipfs_cid=CID_V1)
    assert cache.get_manifest(repo) is not None

    fake.table[RAW_URL] = None
    fake.requested.clear()
    assert cache.refresh_manifest(repo) is not None
    assert fake.requested == [RAW_URL, MIRROR_URL, gw_v1]


class _RecordingRouter:
    """只记录传给 ordered_candidates 的 ipfs_cid，返回固定候选。"""

    def __init__(self, candidates: list[str]):
        self.candidates = candidates
        self.seen_ipfs_cid: str | None = "unset"

    def ordered_candidates(
        self, url: str, mirrors=None, ipfs_cid: str | None = None
    ) -> list[str]:
        self.seen_ipfs_cid = ipfs_cid
        return list(self.candidates)

    def record(self, url: str, ok: bool, latency: float) -> None:
        return None


def test_routed_first_fetch_passes_subscription_cid(tmp_path):
    gw1, _, _ = ipfs_gateway_urls(CID_V1, "ott-repo.json")
    table = {RAW_URL: None, gw1: _base_manifest()}
    router = _RecordingRouter([RAW_URL, gw1])
    cache, fake = _make_cache(tmp_path, table, router=router)
    repo = SourceRepoEntry(url=RAW_URL, ipfs_cid=CID_V1)

    assert cache.get_manifest(repo) is not None
    assert router.seen_ipfs_cid == CID_V1
    assert fake.requested == [RAW_URL, gw1]


def test_routed_cached_cid_wins_over_subscription(tmp_path):
    gw_v0, _, _ = ipfs_gateway_urls(CID_V0, "ott-repo.json")
    table = {RAW_URL: _base_manifest(ipfs_cid=CID_V0)}
    router = _RecordingRouter([RAW_URL, gw_v0])
    cache, fake = _make_cache(tmp_path, table, router=router)
    repo = SourceRepoEntry(url=RAW_URL, ipfs_cid=CID_V1)
    assert cache.get_manifest(repo) is not None

    # 强制刷新：路由器收到的应是已缓存 manifest 的 CID_V0。
    assert cache.refresh_manifest(repo) is not None
    assert router.seen_ipfs_cid == CID_V0


def test_routed_without_any_cid_passes_none(tmp_path):
    table = {RAW_URL: _base_manifest()}
    router = _RecordingRouter([RAW_URL])
    cache, _ = _make_cache(tmp_path, table, router=router)
    repo = SourceRepoEntry(url=RAW_URL)

    assert cache.get_manifest(repo) is not None
    assert router.seen_ipfs_cid is None


# ----------------------------------------------------------------------
# 发现页适配器：订阅带 CID + 索引刷新同步 CID
# ----------------------------------------------------------------------


class _DummyThreadPool:
    """捕获被 start 的 worker，不真正执行（确定性测试）。"""

    def __init__(self) -> None:
        self.started_workers = []

    def start(self, worker) -> None:
        self.started_workers.append(worker)


def _build_adapter(config: RuntimeConfig):
    adapter = RegistryAdapter(MagicMock(), MagicMock(), runtime_config=config)
    adapter._thread_pool = _DummyThreadPool()
    return adapter


def _hub_payload(url: str, cid: str | None) -> dict:
    hub: dict = {"manifest_url": url, "repo_id": "io.example.hub-a"}
    if cid is not None:
        hub["ipfs_cid"] = cid
    return {"hubs": [hub]}


def test_add_repo_carries_registry_ipfs_cid():
    config = RuntimeConfig()
    adapter = _build_adapter(config)
    adapter._registry_cache = _hub_payload(HUB_URL, CID_V1)

    adapter.addRepo(HUB_URL)

    assert len(config.source_repos.repos) == 1
    assert config.source_repos.repos[0].ipfs_cid == CID_V1
    # 持久化：重读同一份配置仍带 CID。
    assert (
        RuntimeConfig._from_dict(config._to_dict()).source_repos.repos[0].ipfs_cid
        == CID_V1
    )


def test_add_repo_without_registry_cache_no_cid():
    config = RuntimeConfig()
    adapter = _build_adapter(config)

    adapter.addRepo(HUB_URL)

    assert config.source_repos.repos[0].ipfs_cid == ""


def test_add_repo_ignores_invalid_registry_cid():
    config = RuntimeConfig()
    adapter = _build_adapter(config)
    adapter._registry_cache = _hub_payload(HUB_URL, "bogus")

    adapter.addRepo(HUB_URL)

    assert config.source_repos.repos[0].ipfs_cid == ""


def test_add_repo_ignores_undeclared_registry_cid():
    config = RuntimeConfig()
    adapter = _build_adapter(config)
    adapter._registry_cache = _hub_payload(HUB_URL, None)

    adapter.addRepo(HUB_URL)

    assert config.source_repos.repos[0].ipfs_cid == ""


def test_registry_index_loaded_syncs_subscription_cid():
    config = RuntimeConfig()
    config.add_source_repo(HUB_URL, ipfs_cid=CID_V0)
    config.add_source_repo(RAW_URL, ipfs_cid=CID_V0)
    adapter = _build_adapter(config)

    adapter._on_registry_index_loaded(
        {
            "hubs": [
                {"manifest_url": HUB_URL, "ipfs_cid": CID_V1},
                # 未订阅的 hub 不同步（不新建订阅）。
                {
                    "manifest_url": "https://example.org/b/ott-repo.json",
                    "ipfs_cid": CID_V1,
                },
                # RAW_URL 的 hub 未声明 CID：已存 CID 保留，不清除。
                {"manifest_url": RAW_URL},
                # 非法 CID 跳过。
                {"manifest_url": HUB_URL, "ipfs_cid": "bogus"},
            ]
        }
    )

    by_url = {r.url: r for r in config.source_repos.repos}
    assert by_url[HUB_URL].ipfs_cid == CID_V1
    assert by_url[RAW_URL].ipfs_cid == CID_V0
    assert len(config.source_repos.repos) == 2


def test_registry_index_loaded_sync_skipped_without_runtime_config():
    adapter = RegistryAdapter(MagicMock(), MagicMock(), runtime_config=None)
    # 无 runtime_config 时同步静默跳过，不抛错。
    adapter._on_registry_index_loaded(_hub_payload(HUB_URL, CID_V1))
