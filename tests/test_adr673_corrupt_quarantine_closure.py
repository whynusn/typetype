"""ADR-673：损坏用户数据文件隔离收口测试。

此前解析失败 → 回空/默认 → 下一次保存覆盖原件，一个坏字节
销毁整份可修复的历史/配置/进度；SQLite 损坏则启动即崩。
"""

import os
import sqlite3
from pathlib import Path

import pytest

from src.backend.config.runtime_config import RuntimeConfig
from src.backend.integration.file_local_article_repository import (
    FileLocalArticleRepository,
)
from src.backend.integration.file_trainer_repository import FileTrainerRepository
from src.backend.integration.json_typing_history_store import JsonTypingHistoryStore
from src.backend.integration.json_typing_totals_store import JsonTypingTotalsStore
from src.backend.integration.open_library_view_state_store import (
    OpenLibraryViewStateStore,
)
from src.backend.integration.slice_metrics_prefs_store import SliceMetricsPrefsStore
from src.backend.integration.sqlite_char_stats_repository import (
    SqliteCharStatsRepository,
)
from src.backend.integration.text_slice_progress_store import TextSliceProgressStore
from src.backend.utils.quarantine import MAX_QUARANTINE_KEPT, quarantine_corrupt_file


def _quarantined(tmp_path: Path, name: str) -> list[Path]:
    return sorted(tmp_path.glob(f"{name}.corrupt-*"))


def test_quarantine_renames_and_preserves_bytes(tmp_path):
    target = tmp_path / "data.json"
    target.write_text('{"a": 1,}', encoding="utf-8")
    dest = quarantine_corrupt_file(target)
    assert dest is not None and dest.read_text(encoding="utf-8") == '{"a": 1,}'
    assert not target.exists()


def test_quarantine_skips_missing_and_empty(tmp_path):
    assert quarantine_corrupt_file(tmp_path / "nope.json") is None
    empty = tmp_path / "empty.json"
    empty.write_bytes(b"")
    assert quarantine_corrupt_file(empty) is None
    assert empty.exists()


def test_quarantine_prunes_to_kept_limit(tmp_path):
    target = tmp_path / "data.json"
    for i in range(MAX_QUARANTINE_KEPT + 2):
        target.write_text(f"corrupt-{i}", encoding="utf-8")
        assert quarantine_corrupt_file(target) is not None
    kept = _quarantined(tmp_path, "data.json")
    assert len(kept) == MAX_QUARANTINE_KEPT
    # 最新一份在位
    assert any(
        p.read_text(encoding="utf-8") == f"corrupt-{MAX_QUARANTINE_KEPT + 1}"
        for p in kept
    )


def test_quarantine_prune_keeps_newest_when_mtimes_tie(tmp_path, monkeypatch):
    # ADR-997：Windows 时钟粒度粗，快速连续隔离的多份 mtime
    # 相同、修剪只能按文件名决胜；被修剪腾出的无后缀名被最新
    # 一份复用后，最新一份顶着排序最靠前的名字被先删，返回
    # 路径随即不存在（PR #55 Windows CI 实测）。把每份 mtime
    # 钉成同一时刻确定性复现：最新一份必须在位。
    real_utime = os.utime
    fixed_ns = 1_700_000_000_000_000_000
    monkeypatch.setattr(
        "src.backend.utils.quarantine.os.utime",
        lambda p, *a, **k: real_utime(p, ns=(fixed_ns, fixed_ns)),
    )
    target = tmp_path / "data.json"
    dest = None
    for i in range(MAX_QUARANTINE_KEPT + 2):
        target.write_text(f"corrupt-{i}", encoding="utf-8")
        dest = quarantine_corrupt_file(target)
        assert dest is not None and dest.exists()
    kept = _quarantined(tmp_path, "data.json")
    assert len(kept) == MAX_QUARANTINE_KEPT
    assert dest is not None
    assert dest.read_text(encoding="utf-8") == f"corrupt-{MAX_QUARANTINE_KEPT + 1}"


def test_history_corrupt_quarantined_before_overwrite(tmp_path):
    path = tmp_path / "history.json"
    orig = '{"version":1,"records":[{"speed":120},]}'
    path.write_text(orig, encoding="utf-8")
    store = JsonTypingHistoryStore(path)
    assert store.load() == {"version": 1, "records": []}
    store.save({"records": [{"speed": 99}]})
    kept = _quarantined(tmp_path, "history.json")
    assert len(kept) == 1 and kept[0].read_text(encoding="utf-8") == orig
    assert store.load()["records"] == [{"speed": 99}]


def test_history_wrong_shape_quarantined(tmp_path):
    path = tmp_path / "history.json"
    path.write_text('{"records": {"not": "a list"}}', encoding="utf-8")
    assert JsonTypingHistoryStore(path).load()["records"] == []
    assert len(_quarantined(tmp_path, "history.json")) == 1


@pytest.mark.parametrize(
    ("cls", "load", "empty_marker"),
    [
        (JsonTypingTotalsStore, lambda s: s.load(), "total_chars"),
        (TextSliceProgressStore, lambda s: s.load(), None),
        (SliceMetricsPrefsStore, lambda s: s.load(), "speed_min"),
        (OpenLibraryViewStateStore, lambda s: s.load_expanded(), None),
    ],
)
def test_json_stores_quarantine_corrupt(tmp_path, cls, load, empty_marker):
    path = tmp_path / "store.json"
    path.write_text("{broken", encoding="utf-8")
    result = load(cls(path))
    assert result == {} or empty_marker in result
    kept = _quarantined(tmp_path, "store.json")
    assert len(kept) == 1 and kept[0].read_text(encoding="utf-8") == "{broken"


def test_progress_files_quarantine_corrupt(tmp_path):
    for cls in (FileLocalArticleRepository, FileTrainerRepository):
        repo = cls(tmp_path)
        progress = repo._progress_file
        progress.parent.mkdir(parents=True, exist_ok=True)
        progress.write_text("{broken", encoding="utf-8")
        assert repo._read_progress() == {}
        kept = _quarantined(tmp_path, progress.name)
        assert kept and kept[-1].read_text(encoding="utf-8") == "{broken"


def test_config_corrupt_quarantined_before_default_overwrite(tmp_path):
    path = tmp_path / "config.json"
    orig = '{"schema_version":2,"typing":{"x":1},}'
    path.write_text(orig, encoding="utf-8")
    RuntimeConfig.load_from_file(str(path))
    kept = _quarantined(tmp_path, "config.json")
    assert len(kept) == 1 and kept[0].read_text(encoding="utf-8") == orig
    assert path.exists()  # 默认配置已写回原路径


def test_config_non_dict_quarantined(tmp_path):
    path = tmp_path / "config.json"
    path.write_text('["not", "a", "config"]', encoding="utf-8")
    RuntimeConfig.load_from_file(str(path))
    kept = _quarantined(tmp_path, "config.json")
    assert (
        len(kept) == 1
        and kept[0].read_text(encoding="utf-8") == '["not", "a", "config"]'
    )


def test_config_ensure_sections_quarantines_corrupt(tmp_path):
    path = tmp_path / "config.json"
    path.write_text("{broken", encoding="utf-8")
    RuntimeConfig._ensure_config_sections(path)
    kept = _quarantined(tmp_path, "config.json")
    assert len(kept) == 1 and kept[0].read_text(encoding="utf-8") == "{broken"
    assert path.exists()


def test_sqlite_corrupt_quarantined_and_rebuilt(tmp_path):
    db = tmp_path / "stats.db"
    db.write_bytes(b"not a database at all" * 100)
    (tmp_path / "stats.db-wal").write_bytes(b"stale wal")
    repo = SqliteCharStatsRepository(str(db))
    repo.init_db()  # 此前抛 DatabaseError，启动即崩
    assert repo.get("a") is None
    kept = _quarantined(tmp_path, "stats.db")
    assert len(kept) == 1
    assert kept[0].read_bytes().startswith(b"not a database")
    # -wal 已被 SQLite 打开损坏库时自行丢弃，隔离不到（ADR-673 局限）
    repo.close()


def test_sqlite_non_corrupt_error_not_quarantined(tmp_path, monkeypatch):
    db = tmp_path / "stats.db"
    db.write_bytes(b"live database placeholder")
    repo = SqliteCharStatsRepository(str(db))

    def locked():
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(repo, "_init_db_locked", locked)
    # ADR-749：locked/readonly 不隔离活库，改降级内存库不裸崩
    # （原口径 OperationalError 上抛拖崩启动，已取代）
    repo.init_db()
    assert repo.get("a") is None
    repo.close()
    assert db.read_bytes() == b"live database placeholder"
    assert _quarantined(tmp_path, "stats.db") == []
