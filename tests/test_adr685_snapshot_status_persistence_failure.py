"""ADR-685：条目快照 / 源状态落盘失败真相。

探针背景：快照 save 静默吞 OSError，物化照常报刷新成功、记源
ok，还 prune 掉旧快照，新条目却没落盘；源状态 update 静默吞
错，get 回 unknown、连续失败计数每次清零重来。
"""

from pathlib import Path
from unittest import mock

import src.backend.integration.entry_snapshot_store as snap_mod
import src.backend.integration.source_status_store as status_mod
from src.backend.application.services.snapshot_catalog_service import (
    SnapshotCatalogService,
)
from src.backend.integration.entry_snapshot_store import EntrySnapshotStore
from src.backend.integration.source_status_store import SourceStatusStore
from src.backend.ott_sdk.refresh_policy import RefreshPolicy

REPO_ROOT = Path(__file__).resolve().parents[1]
_NO_SPACE = OSError(28, "No space left on device")


class _FakeFederation:
    def __init__(self, entries):
        self._entries = entries

    def list_authorities(self):
        return sorted({e["_authority"] for e in self._entries})

    def taken_down_authorities(self):
        return set()

    def materialize(self, authority):
        return [dict(e) for e in self._entries if e["_authority"] == authority]

    def authority_repo_urls(self):
        return {a: "https://example.com/r" for a in self.list_authorities()}

    def authorities_of_repo(self, repo_id):
        return self.list_authorities()

    def get_entry(self, authority, entry_id):
        return None


def _entry(entry_id, content="x"):
    return {
        "_authority": "auth",
        "entry_id": entry_id,
        "title": entry_id,
        "content": content,
    }


def _seed_old(store):
    for i in range(1, 4):
        assert (
            store.save(
                _entry(f"old{i}"),
                captured_at=float(i),
                policy=RefreshPolicy(mode="static"),
            )
            is True
        )


def test_snapshot_save_reports_failure(tmp_path):
    store = EntrySnapshotStore(tmp_path)
    policy = RefreshPolicy(mode="static")
    assert store.save(_entry("e1"), captured_at=1.0, policy=policy) is True
    with mock.patch.object(snap_mod, "atomic_write_text", side_effect=_NO_SPACE):
        assert store.save(_entry("e2"), captured_at=2.0, policy=policy) is False
    assert store.save({"_authority": "auth"}, captured_at=3.0, policy=policy) is False
    assert store.save("not-a-dict", captured_at=3.0, policy=policy) is False
    assert [s["entry_id"] for s in store.list("auth")] == ["e1"]


def test_materialize_save_failure_keeps_old_and_reports_failed(tmp_path):
    store = EntrySnapshotStore(tmp_path, max_per_source=2)
    status = SourceStatusStore(tmp_path)
    _seed_old(store)
    svc = SnapshotCatalogService(
        _FakeFederation([_entry("new1", "y")]),
        store,
        None,
        max_per_source=2,
        status_store=status,
    )
    with mock.patch.object(snap_mod, "atomic_write_text", side_effect=_NO_SPACE):
        out = svc.refresh_and_list_all(force=True, now=100.0)
    assert svc.last_refresh_ok == []
    assert svc.last_refresh_failed == ["auth"]
    # 旧快照一条不 prune（此前 old1 被删），新条目不在列
    assert [s["entry_id"] for s in out] == ["old3", "old2", "old1"]
    recorded = status.get("auth")
    assert recorded["state"] == "failed"
    assert "本地保存失败" in recorded["last_error"]
    # 磁盘恢复后重试成功，prune 恢复正常口径
    out = svc.refresh_and_list_all(force=True, now=200.0)
    assert svc.last_refresh_ok == ["auth"]
    assert "new1" in [s["entry_id"] for s in out]
    assert status.get("auth")["state"] == "ok"


def test_materialize_partial_save_failure_still_failed(tmp_path):
    store = EntrySnapshotStore(tmp_path, max_per_source=2)
    status = SourceStatusStore(tmp_path)
    _seed_old(store)
    svc = SnapshotCatalogService(
        _FakeFederation([_entry("new1", "y"), _entry("new2", "z")]),
        store,
        None,
        max_per_source=2,
        status_store=status,
    )
    real_write = snap_mod.atomic_write_text
    calls = {"n": 0}

    def flaky(path, text, **kwargs):
        calls["n"] += 1
        if calls["n"] == 2:
            raise _NO_SPACE
        return real_write(path, text, **kwargs)

    with mock.patch.object(snap_mod, "atomic_write_text", side_effect=flaky):
        svc.refresh_and_list_all(force=True, now=100.0)
    assert svc.last_refresh_failed == ["auth"]
    ids = [s["entry_id"] for s in store.list("auth")]
    assert "new1" in ids  # 已落盘的部分保留
    assert "old1" in ids  # 未 prune


def test_status_update_failure_pending_visible_and_flush_recovers(tmp_path):
    store = SourceStatusStore(tmp_path)
    with mock.patch.object(status_mod, "atomic_write_text", side_effect=_NO_SPACE):
        assert (
            store.update("auth", state="failed", message="boom", checked_at=10.0)
            is False
        )
        assert (
            store.update("auth", state="failed", message="boom", checked_at=20.0)
            is False
        )
        got = store.get("auth")
        assert got["state"] == "failed"
        assert got["consecutive_failures"] == 2  # 暂存上累加，不清零重来
        assert store.list_all()["auth"]["consecutive_failures"] == 2
        assert store.flush_pending() is False  # 仍失败，暂存保留
    assert store.flush_pending() is True
    fresh = SourceStatusStore(tmp_path)
    assert fresh.get("auth")["consecutive_failures"] == 2
    assert store.flush_pending() is True  # 无暂存幂等


def test_status_flush_does_not_overwrite_newer_other(tmp_path):
    store = SourceStatusStore(tmp_path)
    with mock.patch.object(status_mod, "atomic_write_text", side_effect=_NO_SPACE):
        assert (
            store.update("auth", state="failed", message="boom", checked_at=10.0)
            is False
        )
    other = SourceStatusStore(tmp_path)
    assert other.update("auth", state="ok", checked_at=99.0) is True
    assert store.flush_pending() is True
    fresh = SourceStatusStore(tmp_path)
    assert fresh.get("auth")["state"] == "ok"  # 更新者胜，暂存作废
    assert store.get("auth")["state"] == "ok"


def test_status_remove_failure_tombstone_and_flush_retry(tmp_path):
    store = SourceStatusStore(tmp_path)
    assert store.update("auth", state="ok", checked_at=10.0) is True
    real_unlink = Path.unlink

    def flaky_unlink(self, missing_ok=False):
        if self.suffix == ".json":
            raise _NO_SPACE
        return real_unlink(self, missing_ok=missing_ok)

    with mock.patch.object(Path, "unlink", flaky_unlink):
        store.remove("auth")
        assert store.get("auth")["state"] == "unknown"  # 墓碑防复活
        assert "auth" not in store.list_all()
        assert store.flush_pending() is False
    assert store.flush_pending() is True
    assert SourceStatusStore(tmp_path).get("auth")["state"] == "unknown"
    assert store.list_all() == {}


def test_status_update_after_remove_clears_tombstone(tmp_path):
    store = SourceStatusStore(tmp_path)
    assert store.update("auth", state="ok", checked_at=10.0) is True
    real_unlink = Path.unlink

    def flaky_unlink(self, missing_ok=False):
        if self.suffix == ".json":
            raise _NO_SPACE
        return real_unlink(self, missing_ok=missing_ok)

    with mock.patch.object(Path, "unlink", flaky_unlink):
        store.remove("auth")
    assert store.update("auth", state="failed", message="x", checked_at=20.0) is True
    assert store.get("auth")["state"] == "failed"
    assert store.flush_pending() is True  # 墓碑已清，不误删新状态
    assert SourceStatusStore(tmp_path).get("auth")["state"] == "failed"


def test_flush_wiring_catalog_adapter_bridge(tmp_path):
    status = SourceStatusStore(tmp_path)
    svc = SnapshotCatalogService(
        _FakeFederation([]),
        EntrySnapshotStore(tmp_path),
        None,
        status_store=status,
    )
    with mock.patch.object(status_mod, "atomic_write_text", side_effect=_NO_SPACE):
        assert status.update("auth", state="ok", checked_at=10.0) is False
    assert svc.flush_pending_status() is True
    assert SourceStatusStore(tmp_path).get("auth")["state"] == "ok"
    # 无 status store / 旧替身无 flush_pending 均按成功
    bare = SnapshotCatalogService(
        _FakeFederation([]), EntrySnapshotStore(tmp_path), None
    )
    assert bare.flush_pending_status() is True
    adapter_src = (
        REPO_ROOT / "src/backend/presentation/adapters/registry_adapter.py"
    ).read_text(encoding="utf-8")
    assert "def flush_pending_status" in adapter_src
    bridge_src = (REPO_ROOT / "src/backend/presentation/bridge.py").read_text(
        encoding="utf-8"
    )
    assert 'getattr(self._registry_adapter, "flush_pending_status", None)' in bridge_src
