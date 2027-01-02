"""ADR-485：快照目录服务存储与刷新策略下沉到 Port + ott_sdk。

- RefreshPolicy / infer_policy / source_type_of 规范位置为
  ott_sdk.refresh_policy；integration.refresh_policy 只作兼容 re-export
 （同一对象）；EntrySnapshotStore.save 从 ott_sdk 取策略类型
- SnapshotCatalogService 只依赖 ports.EntrySnapshotStore /
  ports.SourceStatusStore 协议：内存假实现即可驱动刷新/列表/载入/
  prune/到期/状态全路径，不碰真实 integration 类
- 静态契约：服务文件运行期不再导入 integration；真实实现类结构上
  满足协议全部方法；container 仍装配真实 integration 实现类
  （配置层装配，不改）
"""

from __future__ import annotations

from pathlib import Path

from src.backend.application.services.snapshot_catalog_service import (
    SnapshotCatalogService,
)
from src.backend.integration.entry_snapshot_store import EntrySnapshotStore
from src.backend.integration.source_status_store import SourceStatusStore
from src.backend.ott_sdk.refresh_policy import (
    MODE_INTERVAL,
    MODE_ON_DEMAND,
    RefreshPolicy,
    infer_policy,
    source_type_of,
)
from src.backend.ports.entry_snapshot_store import (
    EntrySnapshotStore as EntrySnapshotStorePort,
)
from src.backend.ports.source_status_store import (
    SourceStatusStore as SourceStatusStorePort,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


class _FakeSnapshotStore:
    """内存快照存储：只实现 ports.EntrySnapshotStore 协议方法。"""

    def __init__(self) -> None:
        self.saved: list[dict] = []
        self.cleared: list[str] = []

    def get(self, authority, entry_id):
        for snap in self.saved:
            if snap.get("_authority") == authority and snap.get("entry_id") == entry_id:
                return dict(snap)
        return None

    def list_all(self):
        return [dict(s) for s in self.saved]

    def save(self, entry, captured_at, policy, fingerprint=None, last_checked_at=None):
        snap = dict(entry)
        snap["captured_at"] = captured_at
        snap["refresh_policy"] = policy.to_dict()
        snap["next_refresh_at"] = policy.next_refresh_at(captured_at)
        if fingerprint is not None:
            snap["snap_fingerprint"] = fingerprint
        if last_checked_at is not None:
            snap["last_checked_at"] = last_checked_at
        self.saved = [
            s
            for s in self.saved
            if not (
                s.get("_authority") == entry.get("_authority")
                and s.get("entry_id") == entry.get("entry_id")
            )
        ]
        self.saved.append(snap)

    def prune_stale(self, authority, live_ids, max_per_source=None):
        limit = max_per_source if max_per_source is not None else 5
        kept = [s for s in self.saved if s.get("_authority") != authority]
        mine = [s for s in self.saved if s.get("_authority") == authority]
        mine = [s for s in mine if s.get("entry_id") in live_ids]
        mine = mine[-limit:] if limit else mine
        self.saved = kept + mine

    def due_for_refresh(self, now):
        due = []
        for snap in self.saved:
            nxt = snap.get("next_refresh_at")
            if (
                snap.get("refresh_policy", {}).get("mode") == MODE_INTERVAL
                and isinstance(nxt, (int, float))
                and nxt <= now
            ):
                due.append(
                    (str(snap.get("_authority", "")), str(snap.get("entry_id", "")))
                )
        return due

    def clear_authority(self, authority):
        self.cleared.append(authority)
        self.saved = [s for s in self.saved if s.get("_authority") != authority]


class _FakeStatusStore:
    """内存源状态存储：只实现 ports.SourceStatusStore 协议方法。"""

    def __init__(self) -> None:
        self._statuses: dict[str, dict] = {}
        self.removed: list[str] = []

    def get(self, authority):
        return dict(
            self._statuses.get(
                authority,
                {"authority": authority, "state": "", "consecutive_failures": 0},
            )
        )

    def list_all(self):
        return {a: dict(s) for a, s in self._statuses.items()}

    def update(
        self,
        authority,
        *,
        state,
        message="",
        checked_at=None,
        source_label="",
        source_type="",
        repo_id="",
        repo_name="",
        repo_url="",
        refresh_policy=None,
    ):
        current = self._statuses.setdefault(
            authority, {"authority": authority, "consecutive_failures": 0}
        )
        current.update(
            {"state": state, "message": message, "last_checked_at": checked_at}
        )
        if source_label:
            current["source_label"] = source_label
        if source_type:
            current["source_type"] = source_type
        if repo_id:
            current["repo_id"] = repo_id
        if refresh_policy is not None:
            current["refresh_policy"] = refresh_policy

    def remove(self, authority):
        self.removed.append(authority)
        self._statuses.pop(authority, None)


class _FakeFederation:
    def __init__(self, entries, failing=frozenset()):
        self._entries = entries
        self._failing = set(failing)

    def list_authorities(self):
        return sorted({e["_authority"] for e in self._entries} | self._failing)

    def taken_down_authorities(self):
        return set()

    def materialize(self, authority):
        if authority in self._failing:
            return None
        return [dict(e) for e in self._entries if e.get("_authority") == authority]

    def authority_repo_urls(self):
        return {e["_authority"]: e.get("_repo_url", "") for e in self._entries}

    def authorities_of_repo(self, repo_id):
        return []

    def get_entry(self, authority, entry_id):
        return None


def _entry(authority="auth", entry_id="e1", content="hello", source_type="ott-rule"):
    return {
        "_authority": authority,
        "entry_id": entry_id,
        "content": content,
        "_source_type": source_type,
    }


def _svc(entries, failing=frozenset(), max_per_source=5):
    fed = _FakeFederation(entries, failing)
    store = _FakeSnapshotStore()
    status = _FakeStatusStore()
    svc = SnapshotCatalogService(
        fed, store, None, max_per_source=max_per_source, status_store=status
    )
    return svc, fed, store, status


def test_refresh_policy_canonical_location_is_ott_sdk():
    """策略纯核心在 ott_sdk；shim 转发的是同一对象。"""
    from src.backend.integration import refresh_policy as shim

    assert shim.RefreshPolicy is RefreshPolicy
    assert shim.infer_policy is infer_policy
    assert shim.source_type_of is source_type_of
    assert shim.MODE_INTERVAL == MODE_INTERVAL
    assert shim.MODE_ON_DEMAND == MODE_ON_DEMAND
    assert infer_policy("ott-instance").mode == "static"
    assert source_type_of({"_source_type": "ott-rule"}) == "ott-rule"


def test_real_stores_satisfy_port_protocols():
    """真实实现类结构上满足协议全部方法（未继承协议，靠结构化类型）。"""
    for protocol, impl in (
        (EntrySnapshotStorePort, EntrySnapshotStore),
        (SourceStatusStorePort, SourceStatusStore),
    ):
        methods = {
            name
            for name, member in vars(protocol).items()
            if callable(member) and not name.startswith("_")
        }
        assert methods, protocol.__name__
        for name in methods:
            assert callable(getattr(impl, name, None)), f"{impl.__name__} 缺 {name}"


def test_service_runs_against_port_fakes_only():
    """服务只调协议方法：内存假实现驱动刷新 → 落盘 → 快照优先载入。"""
    svc, _fed, store, status = _svc([_entry()])
    result = svc.refresh_and_list_all()
    assert len(result) == 1
    assert result[0]["content"] == "hello"
    loaded = svc.load_entry("auth", "e1")
    assert loaded is not None and loaded["content"] == "hello"
    assert len(store.saved) == 1
    assert store.saved[0]["refresh_policy"]["mode"] == MODE_ON_DEMAND
    assert status.get("auth")["state"] == "ok"


def test_service_records_failed_source_via_status_port():
    svc, _fed, _store, status = _svc([_entry()], failing={"auth"})
    result = svc.refresh_and_list_all()
    assert result == []
    assert svc.last_refresh_failed == ["auth"]
    assert status.get("auth")["state"] == "failed"


def test_service_prunes_stale_and_clears_via_ports():
    svc, _fed, store, status = _svc(
        [_entry(entry_id="e1"), _entry(entry_id="e2")], max_per_source=5
    )
    svc.refresh_and_list_all()
    assert len(store.saved) == 2
    # e2 下线：再次物化只剩 e1，prune 清掉 e2
    svc._federation._entries = [_entry(entry_id="e1")]
    svc.refresh_and_list_all(force=True)
    assert [s["entry_id"] for s in store.saved] == ["e1"]

    svc.remove_repo("", repo_url="")
    # remove_repo 无 repo 标识时不删；显式清 authority 走协议
    store.clear_authority("auth")
    status.remove("auth")
    assert store.list_all() == []
    assert status.list_all() == {}


def test_service_scheduled_tick_refreshes_due_interval_source():
    import time

    entries = [_entry()]
    entries[0]["_refresh_policy"] = {"mode": "interval", "interval_seconds": 60}
    svc, _fed, store, _status = _svc(entries)
    svc.refresh_and_list_all()
    due_at = time.time() + 3600
    assert store.due_for_refresh(due_at) == [("auth", "e1")]
    svc.scheduled_tick(now=due_at)
    assert svc.last_refresh_ok == ["auth"]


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
    assert "EntrySnapshotStore" in src  # TYPE_CHECKING 自 ports 导入
    assert "SourceStatusStore" in src
    assert "from ...ports.entry_snapshot_store import EntrySnapshotStore" in src
    assert "from ...ports.source_status_store import SourceStatusStore" in src
    assert "from ...ott_sdk.refresh_policy import" in runtime_src


def test_container_still_wires_real_integration_stores():
    container_src = (REPO_ROOT / "src/backend/config/container.py").read_text(
        encoding="utf-8"
    )
    assert "snapshot_store = EntrySnapshotStore(" in container_src
    assert "source_status_store = SourceStatusStore(" in container_src
    assert "snapshot_service = SnapshotCatalogService(" in container_src
    assert "store=snapshot_store" in container_src
    assert "status_store=source_status_store" in container_src
