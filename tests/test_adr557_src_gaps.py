"""ADR-557: 三处近失模块剩余单点盲区目标测试收口。

目标：
- ``src/backend/integration/qt_local_text_loader.py`` 18%（30 句 / 23 缺失）
  → 100%。
- ``src/backend/integration/refresh_scheduler.py`` 77%（35 句 / 8 缺失）
  → 100%。
- ``src/backend/integration/entry_snapshot_store.py`` 74%（142 句 / 35 缺失）
  → 100%。

生产代码与 QML 一字未动；本文件只加测试。
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from src.backend.integration.entry_snapshot_store import EntrySnapshotStore
from src.backend.integration.qt_local_text_loader import QtLocalTextLoader
from src.backend.integration.refresh_policy import (
    MODE_INTERVAL,
    MODE_STATIC,
    RefreshPolicy,
)
from src.backend.integration.refresh_scheduler import RefreshScheduler

_REPO_ROOT = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------------------
# QtLocalTextLoader：_resolve_path 三路 + load_text 全态
# ---------------------------------------------------------------------------


def test_resolve_path_qrc_prefix() -> None:
    loader = QtLocalTextLoader()
    assert loader._resolve_path("qrc:/texts/a.txt") == ":/texts/a.txt"


def test_resolve_path_absolute_unchanged(tmp_path) -> None:
    loader = QtLocalTextLoader()
    target = tmp_path / "a.txt"
    assert loader._resolve_path(str(target)) == str(target)


def test_resolve_path_bundle_candidate_wins(tmp_path, monkeypatch) -> None:
    bundle_bin = tmp_path / "bin"
    bundle_bin.mkdir()
    (bundle_bin / "data.txt").write_text("bundle text", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", [str(bundle_bin / "typetype")])
    loader = QtLocalTextLoader()
    assert loader._resolve_path("data.txt") == str(bundle_bin / "data.txt")


def test_resolve_path_project_root_fallback(tmp_path, monkeypatch) -> None:
    empty_bin = tmp_path / "bin"
    empty_bin.mkdir()
    monkeypatch.setattr(sys, "argv", [str(empty_bin / "typetype")])
    loader = QtLocalTextLoader()
    assert loader._resolve_path("pyproject.toml") == str(_REPO_ROOT / "pyproject.toml")


def test_load_text_utf8_absolute(tmp_path) -> None:
    target = tmp_path / "hello.txt"
    target.write_text("你好，世界\n", encoding="utf-8")
    loader = QtLocalTextLoader()
    assert loader.load_text(str(target)) == "你好，世界\n"


def test_load_text_gb18030_fallback(tmp_path) -> None:
    target = tmp_path / "gb.txt"
    target.write_bytes("你好".encode("gb18030"))
    loader = QtLocalTextLoader()
    assert loader.load_text(str(target)) == "你好"


def test_load_text_missing_absolute_returns_none(tmp_path) -> None:
    loader = QtLocalTextLoader()
    assert loader.load_text(str(tmp_path / "nope.txt")) is None


def test_load_text_missing_qrc_returns_none() -> None:
    loader = QtLocalTextLoader()
    assert loader.load_text("qrc:/does/not/exist.txt") is None


def test_load_text_relative_bundle_file(tmp_path, monkeypatch) -> None:
    bundle_bin = tmp_path / "bin"
    bundle_bin.mkdir()
    (bundle_bin / "data.txt").write_text("bundle text", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", [str(bundle_bin / "typetype")])
    loader = QtLocalTextLoader()
    assert loader.load_text("data.txt") == "bundle text"


def test_load_text_relative_project_root_file(tmp_path, monkeypatch) -> None:
    empty_bin = tmp_path / "bin"
    empty_bin.mkdir()
    monkeypatch.setattr(sys, "argv", [str(empty_bin / "typetype")])
    loader = QtLocalTextLoader()
    expected = (_REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert loader.load_text("pyproject.toml") == expected


class _FailingReadQFile:
    """read(n) 抛 IOError 的 QFile 替身：记录 close 是否被调用。"""

    created: list["_FailingReadQFile"] = []

    def __init__(self, path: str) -> None:
        self.path = path
        self.closed = False
        type(self).created.append(self)

    def open(self, mode) -> bool:  # noqa: ANN001 - 替身签名与 QFile 对齐
        return True

    def atEnd(self) -> bool:  # noqa: N802 - 与 QFile API 同名
        return False

    def read(self, size):  # noqa: ANN202 - 替身：直接抛错（ADR-664 分块读）
        raise OSError("read failed")

    def close(self) -> None:
        self.closed = True


class _UnopenableQFile:
    """open 恒失败的 QFile 替身。"""

    created: list["_UnopenableQFile"] = []

    def __init__(self, path: str) -> None:
        self.path = path
        self.closed = False
        type(self).created.append(self)

    def open(self, mode) -> bool:  # noqa: ANN001 - 替身签名与 QFile 对齐
        return False

    def close(self) -> None:
        self.closed = True


def test_load_text_read_ioerror_reraised_and_closed(tmp_path, monkeypatch) -> None:
    _FailingReadQFile.created.clear()
    monkeypatch.setattr(
        "src.backend.integration.qt_local_text_loader.QFile",
        _FailingReadQFile,
    )
    loader = QtLocalTextLoader()
    with pytest.raises(OSError, match="read failed"):
        loader.load_text(str(tmp_path / "any.txt"))
    assert len(_FailingReadQFile.created) == 1
    assert _FailingReadQFile.created[0].closed is True


def test_load_text_open_failure_returns_none_without_close(
    tmp_path, monkeypatch
) -> None:
    _UnopenableQFile.created.clear()
    monkeypatch.setattr(
        "src.backend.integration.qt_local_text_loader.QFile",
        _UnopenableQFile,
    )
    loader = QtLocalTextLoader()
    assert loader.load_text(str(tmp_path / "any.txt")) is None
    assert len(_UnopenableQFile.created) == 1
    assert _UnopenableQFile.created[0].closed is False


# ---------------------------------------------------------------------------
# RefreshScheduler：start 重入 / Qt 不可用降级 / stop 容错 / tick 容错
# ---------------------------------------------------------------------------


class _FakeSignal:
    def __init__(self) -> None:
        self.connected: list = []

    def connect(self, slot) -> None:  # noqa: ANN001 - Qt 信号替身
        self.connected.append(slot)


class _FakeQTimer:
    def __init__(self) -> None:
        self.interval: int | None = None
        self.timeout = _FakeSignal()
        self.start_count = 0
        self.stop_count = 0

    def setInterval(self, ms: int) -> None:
        self.interval = ms

    def start(self) -> None:
        self.start_count += 1

    def stop(self) -> None:
        self.stop_count += 1


class _RaisingQTimer:
    def __init__(self, *args, **kwargs) -> None:  # noqa: ANN002, ANN003 - 替身
        raise RuntimeError("no Qt event loop")


class _ExplodingTimer:
    def stop(self) -> None:
        raise RuntimeError("stop boom")


class _RecordingTimer:
    def __init__(self) -> None:
        self.stop_count = 0

    def stop(self) -> None:
        self.stop_count += 1


def test_start_twice_second_returns_early(monkeypatch) -> None:
    monkeypatch.setattr("PySide6.QtCore.QTimer", _FakeQTimer)
    scheduler = RefreshScheduler(MagicMock())
    scheduler.start()
    timer = scheduler._timer
    assert isinstance(timer, _FakeQTimer)
    assert timer.interval == 60_000
    assert timer.timeout.connected == [scheduler.tick]
    assert timer.start_count == 1

    scheduler.start()  # 重入：直接返回，不再建定时器

    assert scheduler._timer is timer
    assert timer.start_count == 1
    assert scheduler._running is True


def test_interval_clamped_to_minimum() -> None:
    assert RefreshScheduler(MagicMock(), interval_ms=100)._interval_ms == 1000
    assert RefreshScheduler(MagicMock(), interval_ms=5000)._interval_ms == 5000


def test_start_qt_unavailable_degrades_to_manual(monkeypatch) -> None:
    monkeypatch.setattr("PySide6.QtCore.QTimer", _RaisingQTimer)
    warnings: list[str] = []
    monkeypatch.setattr(
        "src.backend.integration.refresh_scheduler.log_warning",
        warnings.append,
    )
    scheduler = RefreshScheduler(MagicMock())
    scheduler.start()
    # ADR-675：建定时器失败回滚 _running，Qt 就绪后可重试 start
    # （旧断言 _running is True 锁定的正是永久 no-op 毒化语义）
    assert scheduler._running is False
    assert scheduler._timer is None
    assert len(warnings) == 1
    assert "降级手动刷新" in warnings[0]
    assert "no Qt event loop" in warnings[0]


def test_stop_calls_timer_stop() -> None:
    scheduler = RefreshScheduler(MagicMock())
    timer = _RecordingTimer()
    scheduler._timer = timer
    scheduler.stop()
    assert timer.stop_count == 1
    assert scheduler._timer is None


def test_stop_timer_raises_swallowed() -> None:
    scheduler = RefreshScheduler(MagicMock())
    scheduler._running = True
    scheduler._timer = _ExplodingTimer()
    scheduler.stop()
    assert scheduler._running is False
    assert scheduler._timer is None
    scheduler.stop()  # 幂等：无定时器时不再碰它


def test_tick_service_raises_swallowed(monkeypatch) -> None:
    service = MagicMock()
    service.scheduled_tick.side_effect = RuntimeError("tick boom")
    warnings: list[str] = []
    monkeypatch.setattr(
        "src.backend.integration.refresh_scheduler.log_warning",
        warnings.append,
    )
    scheduler = RefreshScheduler(service)
    scheduler.tick()
    service.scheduled_tick.assert_called_once()
    assert len(warnings) == 1
    assert "tick 失败" in warnings[0]
    assert "tick boom" in warnings[0]


# ---------------------------------------------------------------------------
# EntrySnapshotStore：写容错 / 读容错 / 遍历容错 / 清理容错
# ---------------------------------------------------------------------------


def _entry(authority: str, entry_id: str, content: str = "text") -> dict:
    return {"_authority": authority, "entry_id": entry_id, "content": content}


def _static_policy() -> RefreshPolicy:
    return RefreshPolicy(MODE_STATIC)


def _raise_oserror(*args, **kwargs):  # noqa: ANN002, ANN003 - 探针替身
    raise OSError("boom")


def test_save_non_dict_entry_ignored(tmp_path) -> None:
    store = EntrySnapshotStore(tmp_path)
    store.save("not-a-dict", captured_at=0.0, policy=_static_policy())  # type: ignore[arg-type]
    assert not store._root.exists()


def test_save_missing_entry_id_or_authority_ignored(tmp_path) -> None:
    store = EntrySnapshotStore(tmp_path)
    store.save(
        {"entry_id": "", "_authority": "auth"}, captured_at=0.0, policy=_static_policy()
    )
    store.save({"entry_id": "e1"}, captured_at=0.0, policy=_static_policy())
    assert store.list("auth") == []
    assert store.list_all() == []
    assert not store._dir("auth").exists()


def test_save_explicit_last_checked_at_skips_previous_read(tmp_path) -> None:
    store = EntrySnapshotStore(tmp_path)
    store.save(
        _entry("auth", "e1"),
        captured_at=1000.0,
        policy=_static_policy(),
        last_checked_at=500.0,
    )
    got = store.get("auth", "e1")
    assert got is not None
    assert got["last_checked_at"] == 500.0


def test_save_without_checked_at_keeps_previous_checked_at(tmp_path) -> None:
    store = EntrySnapshotStore(tmp_path)
    store.save(
        _entry("auth", "e1"),
        captured_at=1000.0,
        policy=_static_policy(),
        last_checked_at=900.0,
    )
    store.save(_entry("auth", "e1"), captured_at=2000.0, policy=_static_policy())
    got = store.get("auth", "e1")
    assert got is not None
    assert got["last_checked_at"] == 900.0
    assert got["captured_at"] == 2000.0


def test_save_write_oserror_swallowed(tmp_path) -> None:
    store = EntrySnapshotStore(tmp_path)
    authority_dir = store._dir("auth")
    authority_dir.parent.mkdir(parents=True, exist_ok=True)
    authority_dir.write_text("not a directory", encoding="utf-8")
    store.save(_entry("auth", "e1"), captured_at=0.0, policy=_static_policy())
    assert store.get("auth", "e1") is None


def test_get_non_dict_json_returns_none(tmp_path) -> None:
    store = EntrySnapshotStore(tmp_path)
    path = store._path("auth", "e1")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("[1, 2]", encoding="utf-8")
    assert store.get("auth", "e1") is None


def test_list_missing_directory_returns_empty(tmp_path) -> None:
    store = EntrySnapshotStore(tmp_path)
    assert store.list("auth") == []


def test_list_skips_non_json_files_and_directories(tmp_path) -> None:
    store = EntrySnapshotStore(tmp_path)
    store.save(_entry("auth", "e1"), captured_at=0.0, policy=_static_policy())
    directory = store._dir("auth")
    (directory / "notes.txt").write_text("stray", encoding="utf-8")
    (directory / "sub.json").mkdir()
    ids = [e["entry_id"] for e in store.list("auth")]
    assert ids == ["e1"]


def test_list_skips_corrupt_json_entry(tmp_path) -> None:
    store = EntrySnapshotStore(tmp_path)
    store.save(_entry("auth", "e1"), captured_at=0.0, policy=_static_policy())
    directory = store._dir("auth")
    (directory / "bad.json").write_text("{broken", encoding="utf-8")
    ids = [e["entry_id"] for e in store.list("auth")]
    assert ids == ["e1"]


def test_list_iterdir_oserror_returns_empty(tmp_path, monkeypatch) -> None:
    store = EntrySnapshotStore(tmp_path)
    store.save(_entry("auth", "e1"), captured_at=0.0, policy=_static_policy())
    monkeypatch.setattr(Path, "iterdir", _raise_oserror)
    assert store.list("auth") == []


def test_list_all_missing_root_returns_empty(tmp_path) -> None:
    store = EntrySnapshotStore(tmp_path)
    assert store.list_all() == []


def test_list_all_skips_stray_file_under_root(tmp_path) -> None:
    store = EntrySnapshotStore(tmp_path)
    store.save(_entry("auth", "e1"), captured_at=0.0, policy=_static_policy())
    (store._root / "stray.txt").write_text("stray", encoding="utf-8")
    ids = [e["entry_id"] for e in store.list_all()]
    assert ids == ["e1"]


def test_list_all_skips_json_directory(tmp_path) -> None:
    store = EntrySnapshotStore(tmp_path)
    store.save(_entry("auth", "e1"), captured_at=0.0, policy=_static_policy())
    (store._dir("auth") / "fake.json").mkdir()
    ids = [e["entry_id"] for e in store.list_all()]
    assert ids == ["e1"]


def test_list_all_skips_corrupt_non_dict_and_no_authority(tmp_path) -> None:
    store = EntrySnapshotStore(tmp_path)
    store.save(_entry("auth", "e1"), captured_at=0.0, policy=_static_policy())
    directory = store._dir("auth")
    (directory / "bad.json").write_text("{broken", encoding="utf-8")
    (directory / "list.json").write_text("[1]", encoding="utf-8")
    (directory / "noauth.json").write_text(
        json.dumps({"entry_id": "x"}), encoding="utf-8"
    )
    ids = [e["entry_id"] for e in store.list_all()]
    assert ids == ["e1"]


def test_list_all_skips_entry_whose_get_returns_none(tmp_path) -> None:
    store = EntrySnapshotStore(tmp_path)
    store.save(_entry("auth", "e1"), captured_at=0.0, policy=_static_policy())
    directory = store._dir("auth")
    (directory / "zzz.json").write_text(
        json.dumps({"entry_id": "ghost", "_authority": "auth"}),
        encoding="utf-8",
    )
    ids = [e["entry_id"] for e in store.list_all()]
    assert ids == ["e1"]


def test_list_all_skips_entry_without_authority_even_if_ghost_exists(tmp_path) -> None:
    store = EntrySnapshotStore(tmp_path)
    store.save(_entry("auth", "e1"), captured_at=0.0, policy=_static_policy())
    # ("", "e1") 的幽灵快照：直接落盘（save 拒绝空 authority）。
    ghost = store._path("", "e1")
    ghost.parent.mkdir(parents=True, exist_ok=True)
    ghost.write_text(
        json.dumps({"entry_id": "e1", "captured_at": 5.0}), encoding="utf-8"
    )
    # auth 目录里一条无 _authority 的记录，entry_id 恰好指向幽灵快照。
    (store._dir("auth") / "noauth.json").write_text(
        json.dumps({"entry_id": "e1"}), encoding="utf-8"
    )
    ids = [e["entry_id"] for e in store.list_all()]
    assert ids == ["e1"]


def test_list_all_iterdir_oserror_returns_empty(tmp_path, monkeypatch) -> None:
    store = EntrySnapshotStore(tmp_path)
    store.save(_entry("auth", "e1"), captured_at=0.0, policy=_static_policy())
    monkeypatch.setattr(Path, "iterdir", _raise_oserror)
    assert store.list_all() == []


def test_prune_unlink_oserror_swallowed(tmp_path, monkeypatch) -> None:
    store = EntrySnapshotStore(tmp_path, max_per_source=2)
    for i in range(4):
        store.save(
            _entry("auth", f"e{i}"),
            captured_at=float(i),
            policy=_static_policy(),
        )
    monkeypatch.setattr(Path, "unlink", _raise_oserror)
    store.prune("auth")
    assert len(store.list("auth")) == 4


def test_prune_stale_unlink_oserror_swallowed(tmp_path, monkeypatch) -> None:
    store = EntrySnapshotStore(tmp_path, max_per_source=2)
    for i in range(4):
        store.save(
            _entry("auth", f"e{i}"),
            captured_at=float(i),
            policy=_static_policy(),
        )
    monkeypatch.setattr(Path, "unlink", _raise_oserror)
    store.prune_stale("auth", {"zzz"})
    assert len(store.list("auth")) == 4


def test_due_for_refresh_missing_root_returns_empty(tmp_path) -> None:
    store = EntrySnapshotStore(tmp_path)
    assert store.due_for_refresh(now=100.0) == []


def test_due_for_refresh_skips_stray_and_bad_files(tmp_path) -> None:
    store = EntrySnapshotStore(tmp_path)
    store.save(
        _entry("auth", "iv"), captured_at=0.0, policy=RefreshPolicy(MODE_INTERVAL, 10)
    )
    store._root.mkdir(parents=True, exist_ok=True)
    (store._root / "stray.txt").write_text("stray", encoding="utf-8")
    directory = store._dir("auth")
    (directory / "bad.json").write_text("{broken", encoding="utf-8")
    (directory / "list.json").write_text("[1]", encoding="utf-8")
    assert store.due_for_refresh(now=15.0) == [("auth", "iv")]


def test_due_for_refresh_iterdir_oserror_returns_empty(tmp_path, monkeypatch) -> None:
    store = EntrySnapshotStore(tmp_path)
    store.save(
        _entry("auth", "iv"), captured_at=0.0, policy=RefreshPolicy(MODE_INTERVAL, 10)
    )
    monkeypatch.setattr(Path, "iterdir", _raise_oserror)
    assert store.due_for_refresh(now=15.0) == []


def test_clear_cache_missing_root_is_noop(tmp_path) -> None:
    store = EntrySnapshotStore(tmp_path)
    store.clear_cache()
    assert not store._root.exists()


def test_clear_cache_removes_and_recreates_root(tmp_path) -> None:
    store = EntrySnapshotStore(tmp_path)
    store.save(_entry("auth", "e1"), captured_at=0.0, policy=_static_policy())
    assert store.get("auth", "e1") is not None
    store.clear_cache()
    assert store._root.exists()
    assert store._root.is_dir()
    assert list(store._root.iterdir()) == []
    assert store.get("auth", "e1") is None
    assert store.list_all() == []


def test_clear_cache_rmtree_oserror_swallowed(tmp_path, monkeypatch) -> None:
    store = EntrySnapshotStore(tmp_path)
    store.save(_entry("auth", "e1"), captured_at=0.0, policy=_static_policy())
    monkeypatch.setattr(shutil, "rmtree", _raise_oserror)
    store.clear_cache()
    assert store.get("auth", "e1") is not None


def test_clear_authority_removes_directory(tmp_path) -> None:
    store = EntrySnapshotStore(tmp_path)
    store.save(_entry("auth", "e1"), captured_at=0.0, policy=_static_policy())
    assert store._dir("auth").exists()
    store.clear_authority("auth")
    assert not store._dir("auth").exists()
    assert store.get("auth", "e1") is None


def test_clear_authority_missing_directory_is_noop(tmp_path) -> None:
    store = EntrySnapshotStore(tmp_path)
    store.clear_authority("auth")
    assert store.list_all() == []


def test_clear_authority_rmtree_oserror_swallowed(tmp_path, monkeypatch) -> None:
    store = EntrySnapshotStore(tmp_path)
    store.save(_entry("auth", "e1"), captured_at=0.0, policy=_static_policy())
    monkeypatch.setattr(shutil, "rmtree", _raise_oserror)
    store.clear_authority("auth")
    assert store.get("auth", "e1") is not None
