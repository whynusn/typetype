"""ADR-488：RegistryAdapter 的 manifest 缓存与注册表抓取依赖下沉到 Port。

- RegistryAdapter 只依赖 ports.RepoManifestCache / ports.RegistryFetcher
  两个协议：内存假实现即可驱动订阅删除清理、启用刷新、注册表索引
  拉取全路径，不碰真实 integration 缓存/抓取类
- 静态契约：适配器文件不再导入 integration 缓存/抓取类；container
  仍装配真实 integration 类（配置层装配，不改）
- 实现类一字未改：两个协议的方法签名与实现类逐字对齐，靠结构化类型
"""

from __future__ import annotations

import inspect
from pathlib import Path
from unittest.mock import MagicMock

from src.backend.integration.ott_cached_fetcher import (
    OttCachedFetcher as RealFetcher,
)
from src.backend.integration.ott_repo_manifest import (
    RepoManifestCache as RealCache,
)
from src.backend.ott_sdk.registry import DEFAULT_REGISTRY_URL, MAX_REGISTRY_BYTES
from src.backend.ports.registry_fetcher import RegistryFetcher as FetcherPort
from src.backend.ports.repo_manifest_cache import RepoManifestCache as CachePort
from src.backend.presentation.adapters import registry_adapter as adapter_mod
from src.backend.presentation.adapters.registry_adapter import RegistryAdapter
from tests.test_registry_adapter import DummyThreadPool

REPO_ROOT = Path(__file__).resolve().parents[1]
URL = "https://raw.githubusercontent.com/a/b/main/m.json"


class _FakeFederation:
    """最小联邦假实现：只提供本轮测试触及的 list_repos。"""

    def __init__(self, repos=None):
        self._repos = list(repos or [])

    def list_repos(self):
        return [dict(r) for r in self._repos]


class _FakeManifestCache:
    """内存 manifest 缓存：只实现 ports.RepoManifestCache 协议 2 方法。"""

    def __init__(self, manifests=None):
        self.cleared: list[tuple] = []
        self.refreshed: list = []
        self._manifests = dict(manifests or {})

    def clear_cache(self, url=None, pinned_ref=""):
        self.cleared.append((url, pinned_ref))

    def refresh_manifest(self, repo):
        self.refreshed.append(repo)
        return self._manifests.get(getattr(repo, "url", ""))


class _FakeFetcher:
    """内存注册表抓取：只实现 ports.RegistryFetcher 协议 1 方法。"""

    def __init__(self, result=None):
        self.calls: list[tuple] = []
        self._result = result

    def fetch_json_with_cache(
        self,
        cache_key,
        url,
        mirror_url=None,
        max_bytes=0,
        force=False,
        ipfs_cid=None,
    ):
        self.calls.append((cache_key, url, mirror_url, max_bytes, force, ipfs_cid))
        return self._result


def _adapter(
    federation=None,
    manifest_cache=None,
    fetcher=None,
    runtime_config=None,
    catalog=None,
):
    adapter = RegistryAdapter(
        federation if federation is not None else _FakeFederation(),
        manifest_cache if manifest_cache is not None else _FakeManifestCache(),
        runtime_config=runtime_config,
        catalog=catalog,
        registry_fetcher=fetcher,
    )
    pool = DummyThreadPool()
    adapter._thread_pool = pool
    return adapter, pool


def _params(fn) -> list[tuple]:
    """方法签名（去 self）：参数名 + 缺省值 + kind，与实现类逐项对齐用。"""
    return [
        (p.name, p.default, p.kind)
        for p in list(inspect.signature(fn).parameters.values())[1:]
    ]


def test_real_manifest_cache_satisfies_port_protocol():
    """真实实现类结构上满足协议 2 方法（未继承协议，靠结构化类型）。"""
    methods = {
        name
        for name, member in vars(CachePort).items()
        if callable(member) and not name.startswith("_")
    }
    assert methods == {"clear_cache", "refresh_manifest"}
    for name in methods:
        assert callable(getattr(RealCache, name, None)), f"RepoManifestCache 缺 {name}"
        assert _params(getattr(CachePort, name)) == _params(getattr(RealCache, name)), (
            f"{name} 签名与实现类不一致"
        )


def test_real_fetcher_satisfies_port_protocol():
    """真实实现类结构上满足协议 1 方法（未继承协议，靠结构化类型）。"""
    methods = {
        name
        for name, member in vars(FetcherPort).items()
        if callable(member) and not name.startswith("_")
    }
    assert methods == {"fetch_json_with_cache"}
    assert callable(getattr(RealFetcher, "fetch_json_with_cache", None))
    assert _params(FetcherPort.fetch_json_with_cache) == _params(
        RealFetcher.fetch_json_with_cache
    )


def _runtime_source_without_type_checking(rel: str) -> str:
    """去掉 TYPE_CHECKING 块后的模块源码（运行期导入判定用）。"""
    lines = (REPO_ROOT / rel).read_text(encoding="utf-8").splitlines()
    kept: list[str] = []
    in_tc = False
    for line in lines:
        if line.startswith("if TYPE_CHECKING:"):
            in_tc = True
            continue
        if in_tc:
            if line.startswith((" ", "\t")) or not line.strip():
                continue
            in_tc = False
        kept.append(line)
    return "\n".join(kept)


def test_no_integration_import_in_registry_adapter():
    rel = "src/backend/presentation/adapters/registry_adapter.py"
    src = (REPO_ROOT / rel).read_text(encoding="utf-8")
    runtime_src = _runtime_source_without_type_checking(rel)
    assert "integration" not in runtime_src
    assert "from ...integration.ott_cached_fetcher import" not in src
    assert "from ...integration.ott_repo_manifest import" not in src
    assert "OttCachedFetcher" not in src
    assert "from ...ports.repo_manifest_cache import RepoManifestCache" in src
    assert "from ...ports.registry_fetcher import RegistryFetcher" in src


def _pinned_config(url: str, pinned_ref: str):
    config = MagicMock()
    repo = MagicMock()
    repo.url = url
    repo.pinned_ref = pinned_ref
    config.source_repos.repos = [repo]
    config.remove_source_repo.return_value = True
    return config


def test_remove_repo_clears_cache_via_port():
    """删除订阅：clear_cache 经 Port 调用，钉扎槽一并清除。"""
    cache = _FakeManifestCache()
    adapter, _ = _adapter(manifest_cache=cache)
    adapter._runtime_config = _pinned_config(URL, "v1.2.3")

    adapter.removeRepo(URL)

    assert cache.cleared == [(URL, "v1.2.3")]


def test_remove_repo_without_pinned_ref_clears_plain_slot():
    """删除未钉扎订阅：pinned_ref 传空串，只清主槽。"""
    cache = _FakeManifestCache()
    adapter, _ = _adapter(manifest_cache=cache)
    adapter._runtime_config = _pinned_config(URL, "")

    adapter.removeRepo(URL)

    assert cache.cleared == [(URL, "")]


def test_refresh_repo_refreshes_manifest_via_port():
    """强制刷新单条订阅：worker 内 refresh_manifest 经 Port 调用该订阅。"""
    cache = _FakeManifestCache()
    repo = MagicMock()
    repo.url = URL
    config = MagicMock()
    config.source_repos.repos = [repo]
    fed = _FakeFederation(repos=[{"url": URL, "enabled": True}])
    adapter, pool = _adapter(
        federation=fed, manifest_cache=cache, runtime_config=config
    )
    changed: list[list[dict]] = []
    adapter.reposChanged.connect(changed.append)

    adapter.refreshRepo(URL)
    assert len(pool.started_workers) == 1
    pool.started_workers[0].run()

    assert cache.refreshed == [repo]
    assert len(changed) == 1
    assert changed[0][0]["url"] == URL


def test_refresh_registry_index_calls_fetcher_with_cache_key_and_force():
    """注册表索引拉取走 Port：cache_key/URL/字节上限/force 原样透传；
    抓取失败（None）发 registryIndexFailed。"""
    fetcher = _FakeFetcher(result=None)
    adapter, pool = _adapter(fetcher=fetcher)
    failed: list[str] = []
    adapter.registryIndexFailed.connect(failed.append)

    adapter.refreshRegistryIndex(force=True)
    assert len(pool.started_workers) == 1
    pool.started_workers[0].run()

    assert fetcher.calls == [
        ("registry-index", DEFAULT_REGISTRY_URL, None, MAX_REGISTRY_BYTES, True, None)
    ]
    assert len(failed) == 1
    assert "注册表索引加载失败" in failed[0]


def test_refresh_registry_index_success_caches_payload(monkeypatch):
    """注册表索引拉取成功：payload 发 registryIndexLoaded 并进缓存；
    force=False 同样透传给 Port。"""
    from src.backend.ott_sdk.registry import (
        RegistryIndex,
        registry_index_to_dict,
    )

    fetcher = _FakeFetcher(result={"protocol": "ott-registry"})
    index = RegistryIndex(
        registry_id="test",
        name="test-registry",
        updated_at="2026-12-02T00:00:00Z",
        hubs=(),
        trust_required=False,
        signature_status="unsigned",
        claims=(),
    )
    expected = registry_index_to_dict(index)

    def _fake_fetch_index(url, fetch_json=None):
        data = fetch_json(url) if fetch_json is not None else None
        assert data == {"protocol": "ott-registry"}
        return index

    monkeypatch.setattr(adapter_mod, "fetch_registry_index", _fake_fetch_index)
    adapter, pool = _adapter(fetcher=fetcher)
    loaded: list[dict] = []
    adapter.registryIndexLoaded.connect(loaded.append)

    adapter.refreshRegistryIndex(force=False)
    assert len(pool.started_workers) == 1
    pool.started_workers[0].run()

    assert fetcher.calls == [
        ("registry-index", DEFAULT_REGISTRY_URL, None, MAX_REGISTRY_BYTES, False, None)
    ]
    assert loaded == [expected]
    assert adapter.getRegistryIndex() == expected


def test_container_still_wires_real_manifest_cache_and_fetcher():
    """container 仍装配真实 integration 类（配置层装配，不改）。"""
    src = (REPO_ROOT / "src/backend/config/container.py").read_text(encoding="utf-8")
    assert "manifest_cache=providers.manifest_cache" in src
    assert "registry_fetcher=_build_registry_index_fetcher" in src
    assert "from ..integration.ott_repo_manifest import RepoManifestCache" in src
    assert "from ..integration.ott_cached_fetcher import OttCachedFetcher" in src
