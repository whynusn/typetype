"""增量导出写盘确认两段提交（Phase 7-part2，见 ADR-136）。

修复 ADR-135 留下的已知取舍：旧路径先推进水位、后写盘，写盘
失败（磁盘满、路径不可写）时失败的那批增量不再出现在下次增量
导出里——增量就此丢失。新路径分两段：prepare 只取快照不标水位，
写盘成功后 confirm 才推进水位；写盘失败不确认，脏行仍在。

覆盖三条写盘路径，均不联网、不启动 UI：
- 服务层：prepare 不推进、confirm 只标准备时列出的字、非增量
  快照确认拒绝、旧 export_delta_snapshot 内存内语义保持；
- QML 入口：Adapter 增量导出写盘失败发 failed 且水位不动，
  随后成功导出仍含同一批增量；成功导出后水位推进；
- CLI：export --delta 写盘失败返回码 2 且水位不动，写盘成功
  后才推进水位（含 stdout 路径）。
"""

import argparse
import importlib.util
import json
import sqlite3
import sys
from pathlib import Path

import pytest

from src.backend.domain.services.char_stats_service import CharStatsService
from src.backend.integration.sqlite_char_stats_repository import (
    SqliteCharStatsRepository,
)
from src.backend.presentation.adapters.char_stats_adapter import CharStatsAdapter
from tests.sync_thread_pool import SyncThreadPool

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "char_stats_sync.py"

_spec = importlib.util.spec_from_file_location("char_stats_sync_cli", SCRIPT)
assert _spec is not None and _spec.loader is not None
cli = importlib.util.module_from_spec(_spec)
sys.modules["char_stats_sync_cli"] = cli
_spec.loader.exec_module(cli)


def _service(tmp_path: Path, name: str) -> CharStatsService:
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / name))
    return CharStatsService(repository=repo)


def _seed(service: CharStatsService) -> None:
    service.accumulate("的", 300.0, False)
    service.accumulate("的", 200.0, False)
    service.accumulate("是", 400.0, True)
    service.flush()


def _dirty_chars(service: CharStatsService) -> set[str]:
    return {stat.char for stat in service._repo.get_dirty()}  # type: ignore[attr-defined]


def _capture(adapter: CharStatsAdapter) -> dict[str, list]:
    captured: dict[str, list] = {"exported": [], "failed": []}
    adapter.charStatsSyncExported.connect(captured["exported"].append)
    adapter.charStatsSyncExportFailed.connect(captured["failed"].append)
    return captured


def _sqlite_dirty(db_path: Path, chars: list[str]) -> dict[str, int]:
    conn = sqlite3.connect(db_path)
    try:
        rows = conn.execute(
            f"SELECT char, is_dirty FROM char_stats "
            f"WHERE char IN ({','.join('?' for _ in chars)})",
            chars,
        ).fetchall()
    finally:
        conn.close()
    return {row[0]: row[1] for row in rows}


class TestServiceTwoPhase:
    def test_prepare_does_not_advance_confirm_does(self, tmp_path: Path):
        service = _service(tmp_path, "a.db")
        _seed(service)
        payload = service.prepare_delta_snapshot()
        assert payload["kind"] == "delta"
        assert {entry["ch"] for entry in payload["entries"]} == {"的", "是"}
        # 准备后水位不动：脏行仍在。
        assert _dirty_chars(service) == {"的", "是"}
        assert service.confirm_delta_export(payload) == 2
        assert _dirty_chars(service) == set()
        # 第二次增量为空。
        assert service.prepare_delta_snapshot()["entries"] == []

    def test_confirm_only_marks_prepared_chars(self, tmp_path: Path):
        service = _service(tmp_path, "a.db")
        _seed(service)
        payload = service.prepare_delta_snapshot()
        # 准备后新产生的脏行不在确认之列。
        service.accumulate("好", 100.0, False)
        service.flush()
        assert service.confirm_delta_export(payload) == 2
        assert _dirty_chars(service) == {"好"}
        nxt = service.prepare_delta_snapshot()
        assert [entry["ch"] for entry in nxt["entries"]] == ["好"]

    def test_confirm_rejects_non_delta_and_empty_is_noop(self, tmp_path: Path):
        service = _service(tmp_path, "a.db")
        _seed(service)
        full = service.export_snapshot()
        with pytest.raises(ValueError):
            service.confirm_delta_export(full)
        # 空增量确认是空操作，不写水位、不报错。
        service.confirm_delta_export(service.prepare_delta_snapshot())
        empty = service.prepare_delta_snapshot()
        assert empty["entries"] == []
        assert service.confirm_delta_export(empty) == 0

    def test_legacy_export_delta_marks_at_return(self, tmp_path: Path):
        service = _service(tmp_path, "a.db")
        _seed(service)
        # 内存内调用：取到 dict 即视为已交付，返回前推进水位。
        service.export_delta_snapshot()
        assert _dirty_chars(service) == set()
        _seed(service)
        service.export_delta_snapshot(mark_synced=False)
        assert _dirty_chars(service) == {"的", "是"}


class TestAdapterTwoPhase:
    def test_delta_write_failure_preserves_watermark(self, tmp_path: Path):
        service = _service(tmp_path, "a.db")
        _seed(service)
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)

        # 写到不存在的目录：失败信号、水位不动、无导出信号。
        adapter.exportSnapshot(str(tmp_path / "nope" / "delta.json"), delta=True)
        assert len(captured["failed"]) == 1
        assert captured["exported"] == []
        assert _dirty_chars(service) == {"的", "是"}

        # 随后成功导出仍含同一批增量，之后水位才推进。
        adapter.exportSnapshot(str(tmp_path / "delta.json"), delta=True)
        assert len(captured["exported"]) == 1
        assert captured["exported"][0]["entries"] == 2
        assert _dirty_chars(service) == set()
        adapter.exportSnapshot(str(tmp_path / "delta2.json"), delta=True)
        assert captured["exported"][1]["entries"] == 0


class TestCliTwoPhase:
    def test_cli_delta_write_failure_preserves_watermark(self, tmp_path: Path):
        service = _service(tmp_path, "a.db")
        _seed(service)
        db_path = tmp_path / "a.db"
        args = argparse.Namespace(
            db=str(db_path),
            out=str(tmp_path / "nope" / "delta.json"),
            delta=True,
            no_mark_synced=False,
        )
        assert cli._cmd_export(args) == 2
        assert _sqlite_dirty(db_path, ["的", "是"]) == {"的": 1, "是": 1}

    def test_cli_delta_success_marks_after_write(self, tmp_path: Path):
        service = _service(tmp_path, "a.db")
        _seed(service)
        db_path = tmp_path / "a.db"
        out = tmp_path / "delta.json"
        args = argparse.Namespace(
            db=str(db_path),
            out=str(out),
            delta=True,
            no_mark_synced=False,
        )
        assert cli._cmd_export(args) == 0
        payload = json.loads(out.read_text(encoding="utf-8"))
        assert payload["kind"] == "delta"
        assert len(payload["entries"]) == 2
        assert _sqlite_dirty(db_path, ["的", "是"]) == {"的": 0, "是": 0}


class TestAdr136:
    def test_adr136_exists_and_scopes_two_phase(self):
        matches = sorted((REPO_ROOT / "docs" / "decisions").glob("136-*.md"))
        assert len(matches) == 1
        text = matches[0].read_text(encoding="utf-8")
        assert "prepare_delta_snapshot" in text
        assert "confirm_delta_export" in text
        # 恢复仍只走 CLI：本轮不给恢复加界面入口。
        assert "恢复" in text


class TestCliStdout:
    def test_cli_delta_stdout_marks_after_print(self, tmp_path: Path, capsys):
        service = _service(tmp_path, "a.db")
        _seed(service)
        db_path = tmp_path / "a.db"
        args = argparse.Namespace(
            db=str(db_path), out=None, delta=True, no_mark_synced=False
        )
        assert cli._cmd_export(args) == 0
        payload = json.loads(capsys.readouterr().out)
        assert payload["kind"] == "delta"
        assert _sqlite_dirty(db_path, ["的", "是"]) == {"的": 0, "是": 0}
