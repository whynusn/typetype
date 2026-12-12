"""ADR-487：RegistryAdapter 的联邦依赖下沉到 Port。

- RegistryAdapter 只依赖 ports.RegistryFederationProvider 协议：
  内存假实现即可驱动订阅预览/列表/删除/无 catalog 兜底全路径，
  不碰真实 integration 联邦类
- 静态契约：适配器文件不再导入 integration 联邦类、不再直读
  _last_list_ok / _last_list_failed 私有属性；container 仍装配
  真实 integration 联邦类（配置层装配，不改）
- 实现类为此补了 last_list_ok / last_list_failed 两个只读属性
  （纯加法、行为中性：Port 无法命名私有成员，见 ADR 正文）
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

from src.backend.integration.ott_federation_provider import (
    OttFederationProvider as RealFederation,
)
from src.backend.ports.registry_federation_provider import (
    RegistryFederationProvider as RegistryPort,
)
from src.backend.presentation.adapters.registry_adapter import RegistryAdapter
from tests.test_registry_adapter import DummyThreadPool

REPO_ROOT = Path(__file__).resolve().parents[1]


class _FakeFederation:
    """内存联邦：只实现 ports.RegistryFederationProvider 协议 5 方法 + 2 只读属性。"""

    def __init__(
        self,
        repos=None,
        entries=None,
        manifests=None,
        repo_map=None,
        failing=frozenset(),
    ):
        self._repos = list(repos or [])
        self._entries = list(entries or [])
        self._manifests = dict(manifests or {})
        self._repo_map = dict(repo_map or {})
        self._failing = set(failing)
        self._last_ok: list[str] = []
        self._last_failed: list[str] = []

    def preview_manifest(self, url):
        return dict(self._manifests.get(url, {"url": url, "error": "加载失败"}))

    def list_repos(self):
        return [dict(r) for r in self._repos]

    def list_all_entries(self):
        ok, failed, out = [], [], []
        authorities = sorted({e["_authority"] for e in self._entries} | self._failing)
        for authority in authorities:
            if authority in self._failing:
                failed.append(authority)
            else:
                ok.append(authority)
                out.extend(
                    dict(e) for e in self._entries if e["_authority"] == authority
                )
        self._last_ok, self._last_failed = ok, failed
        return out

    def refresh_source(self, authority):
        if authority in self._failing:
            self._last_ok, self._last_failed = [], [authority]
            return []
        self._last_ok, self._last_failed = [authority], []
        return [dict(e) for e in self._entries if e["_authority"] == authority]

    def repo_id_of_url(self, url):
        return self._repo_map.get(url, "")

    @property
    def last_list_ok(self):
        return list(self._last_ok)

    @property
    def last_list_failed(self):
        return list(self._last_failed)


def _adapter(federation, catalog=None, runtime_config=None):
    adapter = RegistryAdapter(
        federation, MagicMock(), runtime_config=runtime_config, catalog=catalog
    )
    pool = DummyThreadPool()
    adapter._thread_pool = pool
    return adapter, pool


def test_real_federation_satisfies_registry_port_protocol():
    """真实实现类结构上满足协议 5 方法 + 2 只读属性（未继承协议，靠结构化类型）。"""
    methods = {
        name
        for name, member in vars(RegistryPort).items()
        if callable(member) and not name.startswith("_")
    }
    assert methods == {
        "preview_manifest",
        "list_repos",
        "list_all_entries",
        "refresh_source",
        "repo_id_of_url",
    }
    for name in methods:
        assert callable(getattr(RealFederation, name, None)), (
            f"OttFederationProvider 缺 {name}"
        )
    props = {
        name
        for name, member in vars(RegistryPort).items()
        if isinstance(member, property)
    }
    assert props == {"last_list_ok", "last_list_failed"}
    for name in props:
        assert isinstance(vars(RealFederation).get(name), property), (
            f"OttFederationProvider 缺 {name} 属性"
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


def test_no_federation_implementation_import_in_registry_adapter():
    rel = "src/backend/presentation/adapters/registry_adapter.py"
    src = (REPO_ROOT / rel).read_text(encoding="utf-8")
    runtime_src = _runtime_source_without_type_checking(rel)
    assert "integration" not in runtime_src
    assert "from ...integration.ott_federation_provider import" not in src
    assert "integration.ott_federation_provider" not in runtime_src
    assert "_last_list_ok" not in src
    assert "_last_list_failed" not in src
    assert "RegistryFederationProvider" in src  # TYPE_CHECKING 自 ports 导入
    assert (
        "from ...ports.registry_federation_provider import RegistryFederationProvider"
        in src
    )


def test_preview_manifest_runs_in_worker_and_emits_result():
    fed = _FakeFederation(
        manifests={
            "https://example.test/repo.json": {
                "url": "https://example.test/repo.json",
                "type": "repository",
            }
        }
    )
    adapter, pool = _adapter(fed)
    results: list[dict] = []
    adapter.repoManifestPreviewed.connect(results.append)

    result = adapter.previewRepoManifest("https://example.test/repo.json")

    assert result == {"url": "https://example.test/repo.json", "pending": True}
    assert len(pool.started_workers) == 1
    pool.started_workers[0].run()
    assert results == [{"url": "https://example.test/repo.json", "type": "repository"}]


def test_refresh_repos_uses_list_repos():
    fed = _FakeFederation(
        repos=[{"url": "https://example.test/repo.json", "enabled": True}]
    )
    adapter, pool = _adapter(fed)
    changed: list[list[dict]] = []
    adapter.reposChanged.connect(changed.append)

    adapter.refreshRepos()
    assert len(pool.started_workers) == 1
    pool.started_workers[0].run()

    assert len(changed) == 1
    assert changed[0][0]["url"] == "https://example.test/repo.json"
    assert adapter.getRepos()[0]["url"] == "https://example.test/repo.json"


def test_remove_repo_resolves_repo_id_via_port():
    fed = _FakeFederation(repo_map={"https://example.test/repo.json": "repo-1"})
    catalog = MagicMock()
    catalog.list_cached.return_value = []
    runtime_config = MagicMock()
    repo = MagicMock()
    repo.url = "https://example.test/repo.json"
    repo.pinned_ref = ""
    runtime_config.source_repos.repos = [repo]
    runtime_config.remove_source_repo.return_value = True
    adapter, _pool = _adapter(fed, catalog=catalog, runtime_config=runtime_config)

    adapter.removeRepo("https://example.test/repo.json")

    catalog.remove_repo.assert_called_once_with(
        "repo-1", "https://example.test/repo.json"
    )
    assert fed.last_list_ok == []  # 删除路径不触物化统计


def test_load_federated_entries_without_catalog_falls_back_to_federation():
    """未装配 catalog（旧路径）：退化为 federation 全量列表。"""
    fed = _FakeFederation(entries=[{"entry_id": "x", "_authority": "a1"}])
    adapter, pool = _adapter(fed)
    loaded: list[list[dict]] = []
    adapter.entriesLoaded.connect(loaded.append)

    adapter.loadFederatedEntries()

    assert len(loaded) == 1
    assert loaded[0][0]["entry_id"] == "x"
    assert len(pool.started_workers) == 1
    pool.started_workers[0].run()  # 后台 revalidate 走同一兜底
    assert len(loaded) == 2
    assert fed.last_list_ok == ["a1"]


def test_refresh_source_without_catalog_falls_back_to_refresh_source():
    fed = _FakeFederation(entries=[{"entry_id": "e1", "_authority": "a1"}])
    adapter, pool = _adapter(fed)
    loaded: list[list[dict]] = []
    adapter.entriesLoaded.connect(loaded.append)

    adapter.refreshSourceEntries("a1")
    assert len(pool.started_workers) == 1
    pool.started_workers[0].run()

    assert len(loaded) == 1
    assert loaded[0][0]["entry_id"] == "e1"
    assert fed.last_list_ok == ["a1"]
    assert fed.last_list_failed == []


def test_refresh_repo_entries_without_catalog_falls_back_to_list_all_entries():
    fed = _FakeFederation(entries=[{"entry_id": "e1", "_authority": "a1"}])
    adapter, pool = _adapter(fed)
    loaded: list[list[dict]] = []
    adapter.entriesLoaded.connect(loaded.append)

    adapter.refreshRepoEntries("repo-1")
    assert len(pool.started_workers) == 1
    pool.started_workers[0].run()

    assert len(loaded) == 1
    assert loaded[0][0]["entry_id"] == "e1"


def test_refresh_all_sources_without_catalog_reports_ok_failed():
    """无 catalog 兜底：物化统计经协议只读属性上报（部分失败只发源状态）。"""
    fed = _FakeFederation(
        entries=[{"entry_id": "e1", "_authority": "a1"}], failing={"a2"}
    )
    adapter, pool = _adapter(fed)
    loaded: list[list[dict]] = []
    statuses: list[tuple[str, dict]] = []
    failed: list[str] = []
    adapter.entriesLoaded.connect(loaded.append)
    adapter.sourceStatusChanged.connect(lambda a, s: statuses.append((a, s)))
    adapter.entriesLoadFailed.connect(failed.append)

    adapter.refreshAllSources()
    assert len(pool.started_workers) == 1
    pool.started_workers[0].run()

    assert len(loaded) == 1
    assert loaded[0][0]["entry_id"] == "e1"
    assert ("a1", {"state": "ok"}) in [(a, {"state": s["state"]}) for a, s in statuses]
    assert ("a2", {"state": "failed"}) in [
        (a, {"state": s["state"]}) for a, s in statuses
    ]
    assert failed == []  # 部分成功：不发全局失败


def test_refresh_all_sources_without_catalog_all_failed_emits_load_failed():
    """无 catalog 兜底：全部失败 → 明确报错（当前显示的是缓存快照）。"""
    fed = _FakeFederation(entries=[], failing={"a1"})
    adapter, pool = _adapter(fed)
    failed: list[str] = []
    adapter.entriesLoadFailed.connect(failed.append)

    adapter.refreshAllSources()
    pool.started_workers[0].run()

    assert failed == ["刷新失败（网络不可达或源不可用），当前显示的是缓存快照"]
    assert fed.last_list_ok == []
    assert fed.last_list_failed == ["a1"]


def test_container_still_wires_real_federation():
    container_src = (REPO_ROOT / "src/backend/config/container.py").read_text(
        encoding="utf-8"
    )
    assert "federation = OttFederationProvider(" in container_src
    assert "registry_adapter = RegistryAdapter(" in container_src
    assert "federation=providers.federation" in container_src
