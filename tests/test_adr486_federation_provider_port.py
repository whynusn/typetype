"""ADR-486：快照目录服务的联邦依赖下沉到 Port。

- SnapshotCatalogService 只依赖 ports.OttFederationProvider 协议：
  内存假实现即可驱动物化/载入/订阅级刷新/删除清理/taken-down 隐藏
  全路径，不碰真实 integration 联邦类
- 静态契约：服务文件运行期不再导入 integration；真实实现类结构上
  满足协议全部 6 个方法；container 仍装配真实 integration 联邦类
  （配置层装配，不改）
"""

from __future__ import annotations

from pathlib import Path

from src.backend.application.services.snapshot_catalog_service import (
    SnapshotCatalogService,
)
from src.backend.integration.ott_federation_provider import (
    OttFederationProvider as RealFederation,
)
from src.backend.ports.federation_provider import (
    OttFederationProvider as FederationPort,
)
from tests.test_adr485_snapshot_catalog_ports import (
    _FakeSnapshotStore,
    _FakeStatusStore,
    _entry,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


class _FakeFederation:
    """内存联邦：只实现 ports.OttFederationProvider 协议 6 个方法。"""

    def __init__(
        self,
        entries,
        failing=frozenset(),
        repo_map=None,
        taken_down=frozenset(),
        details=None,
    ):
        self._entries = list(entries)
        self._failing = set(failing)
        self._repo_map = dict(repo_map or {})
        self._taken_down = set(taken_down)
        self._details = dict(details or {})

    def list_authorities(self):
        return sorted({e["_authority"] for e in self._entries} | self._failing)

    def taken_down_authorities(self):
        return set(self._taken_down)

    def authority_repo_urls(self):
        return {e["_authority"]: e.get("_repo_url", "") for e in self._entries}

    def materialize(self, authority):
        if authority in self._failing:
            return None
        return [dict(e) for e in self._entries if e.get("_authority") == authority]

    def get_entry(self, authority, entry_id):
        return self._details.get((authority, entry_id))

    def authorities_of_repo(self, repo_id):
        return list(self._repo_map.get(repo_id, []))


def _svc(
    entries, failing=frozenset(), repo_map=None, taken_down=frozenset(), details=None
):
    fed = _FakeFederation(entries, failing, repo_map, taken_down, details)
    store = _FakeSnapshotStore()
    status = _FakeStatusStore()
    svc = SnapshotCatalogService(
        fed, store, None, max_per_source=5, status_store=status
    )
    return svc, fed, store, status


def test_real_federation_satisfies_port_protocol():
    """真实实现类结构上满足协议全部 6 个方法（未继承协议，靠结构化类型）。"""
    methods = {
        name
        for name, member in vars(FederationPort).items()
        if callable(member) and not name.startswith("_")
    }
    assert methods == {
        "list_authorities",
        "taken_down_authorities",
        "authority_repo_urls",
        "materialize",
        "get_entry",
        "authorities_of_repo",
    }
    for name in methods:
        assert callable(getattr(RealFederation, name, None)), (
            f"OttFederationProvider 缺 {name}"
        )


def test_service_runs_against_port_fakes_only():
    """服务只调协议方法：假联邦驱动刷新 → 落盘 → 快照优先载入。"""
    svc, _fed, store, status = _svc([_entry()])
    result = svc.refresh_and_list_all()
    assert len(result) == 1
    assert result[0]["content"] == "hello"
    assert svc.load_entry("auth", "e1")["content"] == "hello"
    assert len(store.saved) == 1
    assert status.get("auth")["state"] == "ok"


def test_load_entry_falls_back_to_federation_get_entry():
    """快照只有摘要（无 content）时，载入走协议 get_entry 兜底取全文。"""
    summary = _entry()
    del summary["content"]
    full = _entry()
    svc, _fed, _store, _status = _svc([summary], details={("auth", "e1"): full})
    svc.refresh_and_list_all()
    assert svc.load_entry("auth", "e1")["content"] == "hello"


def test_taken_down_snapshot_hidden_but_kept():
    """taken-down 源的快照视图隐藏、本地保留，不当作掉线源清理。"""
    svc, fed, store, _status = _svc([_entry()], taken_down={"auth"})
    svc.refresh_and_list_all()
    assert svc.list_cached() == []
    assert len(store.saved) == 1
    # 再次刷新：taken-down 不进 _purge_dropped_sources 的清理集
    fed._taken_down = set()
    svc.refresh_and_list_all()
    assert len(store.saved) == 1
    assert svc.list_cached()[0]["content"] == "hello"


def test_refresh_repo_uses_authorities_of_repo():
    """订阅级刷新只物化该 repo 的 authority（协议 authorities_of_repo）。"""
    entries = [_entry(authority="a1"), _entry(authority="a2", entry_id="e2")]
    svc, _fed, store, _status = _svc(entries, repo_map={"repo-1": ["a1"]})
    result = svc.refresh_repo("repo-1")
    assert [s["entry_id"] for s in store.saved] == ["e1"]
    assert len(result) == 1


def test_refresh_repo_url_uses_authority_repo_urls():
    """按订阅 url 刷新只物化归属该 url 的 authority（协议 authority_repo_urls）。"""
    e1 = _entry(authority="a1")
    e1["_repo_url"] = "https://example.com/repo-1"
    e2 = _entry(authority="a2", entry_id="e2")
    e2["_repo_url"] = "https://example.com/repo-2"
    svc, _fed, store, _status = _svc([e1, e2])
    result = svc.refresh_repo_url("https://example.com/repo-2/")
    assert [s["entry_id"] for s in store.saved] == ["e2"]
    assert len(result) == 1


def test_remove_repo_cleans_repo_authorities():
    """删除订阅清理该 repo 的全部 authority 快照与状态。"""
    e1 = _entry(authority="a1")
    e1["_repo_id"] = "repo-1"
    e2 = _entry(authority="a2", entry_id="e2")
    e2["_repo_id"] = "repo-2"
    svc, _fed, store, status = _svc([e1, e2], repo_map={"repo-1": ["a1"]})
    svc.refresh_and_list_all()
    assert len(store.saved) == 2
    svc.remove_repo("repo-1")
    assert [s["entry_id"] for s in store.saved] == ["e2"]
    assert "a1" in status.removed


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


def test_no_runtime_integration_import_in_snapshot_service():
    rel = "src/backend/application/services/snapshot_catalog_service.py"
    src = (REPO_ROOT / rel).read_text(encoding="utf-8")
    runtime_src = _runtime_source_without_type_checking(rel)
    assert "integration" not in runtime_src
    assert "from ...integration" not in runtime_src
    assert "OttFederationProvider" in src  # TYPE_CHECKING 自 ports 导入
    assert "from ...ports.federation_provider import OttFederationProvider" in src
    assert "from ...ott_sdk.refresh_policy import" in runtime_src
    assert "from ...ports.entry_snapshot_store import EntrySnapshotStore" in src
    assert "from ...ports.source_status_store import SourceStatusStore" in src


def test_container_still_wires_real_federation():
    container_src = (REPO_ROOT / "src/backend/config/container.py").read_text(
        encoding="utf-8"
    )
    assert "federation = OttFederationProvider(" in container_src
    assert "snapshot_service = SnapshotCatalogService(" in container_src
    assert "federation=providers.federation" in container_src
