"""CLI 导入/恢复前备份与按日区间恢复闭环（Phase 20-part1，见 ADR-182）。

覆盖：仓库 replace_daily_range（只换声明区间、空行集即清空区间、
非法区间与区间外行拒绝且零写盘）；restore --backup-to（备份为
可再恢复的全量快照、写失败返回码 2 且库不变、旧无 backup_to
属性 Namespace 仍可调用）；daily-import --backup-to（备份只含
导入区间的当前日行、写失败返回码 2 且库与回执不变、与 --dry-run
冲突返回码 2、已导入文件不再写备份）；daily-restore（备份写回
区间还原日行、回执与账本不动、恢复后重导同一文件仍被回执挡、
非法载体零写盘、空载体清空区间、区间外日行不动）；解析接线
与脚本静态契约（不 import Qt、不启动 UI、不联网）。

边界重申：恢复只改日行本身，不删除导入事实——不得把恢复说成
“撤销导入”；多设备水位同步与 52dazi 官方格式一律不动。
"""

import argparse
import importlib.util
import json
import sys
from pathlib import Path

import pytest

from src.backend.domain.services.char_daily_transfer import daily_detail_to_dict
from src.backend.integration.sqlite_char_stats_repository import (
    SqliteCharStatsRepository,
)
from src.backend.models.entity.char_daily_stat import DailyCharStat
from src.backend.models.entity.char_stat import CharStat

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "char_stats_sync.py"
ADR = REPO_ROOT / "docs" / "decisions" / "182-phase20-cli-backup-restore.md"

_spec = importlib.util.spec_from_file_location("char_stats_sync_cli_20", SCRIPT)
assert _spec is not None and _spec.loader is not None
cli = importlib.util.module_from_spec(_spec)
sys.modules["char_stats_sync_cli_20"] = cli
_spec.loader.exec_module(cli)


def _row(day, char, count, errors=0, total=1000.0, min_ms=100.0, max_ms=200.0):
    return DailyCharStat(
        day=day,
        char=char,
        char_count=count,
        error_char_count=errors,
        total_ms=total,
        min_ms=min_ms,
        max_ms=max_ms,
    )


def _seed_daily(db: str, rows: list[DailyCharStat]) -> None:
    repo = SqliteCharStatsRepository(db_path=db)
    try:
        repo.init_db()
        repo.add_daily_batch(rows)
    finally:
        repo.close()


def _daily(db: str, start: str, end: str) -> list[DailyCharStat]:
    repo = SqliteCharStatsRepository(db_path=db)
    try:
        repo.init_db()
        return repo.get_daily_range(start, end)
    finally:
        repo.close()


def _receipts(db: str) -> list[dict]:
    repo = SqliteCharStatsRepository(db_path=db)
    try:
        repo.init_db()
        return repo.list_daily_import_receipts()
    finally:
        repo.close()


def _write_detail(path: Path, rows, start: str, end: str) -> Path:
    path.write_text(
        json.dumps(daily_detail_to_dict(rows, start, end), ensure_ascii=False),
        encoding="utf-8",
    )
    return path


def _import_daily(tmp_path: Path, detail: Path, db: str, **extra) -> int:
    kwargs = {"file": str(detail), "db": db, "dry_run": False, "backup_to": None}
    kwargs.update(extra)
    return cli._cmd_daily_import(argparse.Namespace(**kwargs))


class TestReplaceDailyRange:
    def test_replaces_only_declared_range(self, tmp_path):
        db = str(tmp_path / "s.db")
        _seed_daily(
            db,
            [
                _row("2026-11-01", "的", 10),
                _row("2026-11-02", "的", 5),
            ],
        )
        repo = SqliteCharStatsRepository(db_path=db)
        try:
            repo.init_db()
            repo.replace_daily_range(
                [_row("2026-11-01", "的", 99)],
                "2026-11-01",
                "2026-11-01",
            )
        finally:
            repo.close()
        rows = _daily(db, "2026-11-01", "2026-11-02")
        assert [(r.day, r.char_count) for r in rows] == [
            ("2026-11-01", 99),
            ("2026-11-02", 5),
        ]

    def test_empty_rows_clears_range(self, tmp_path):
        db = str(tmp_path / "s.db")
        _seed_daily(db, [_row("2026-11-01", "的", 10)])
        repo = SqliteCharStatsRepository(db_path=db)
        try:
            repo.init_db()
            repo.replace_daily_range([], "2026-11-01", "2026-11-01")
        finally:
            repo.close()
        assert _daily(db, "2026-11-01", "2026-11-01") == []

    def test_invalid_range_and_out_of_range_row_write_nothing(self, tmp_path):
        db = str(tmp_path / "s.db")
        _seed_daily(db, [_row("2026-11-01", "的", 10)])
        repo = SqliteCharStatsRepository(db_path=db)
        try:
            repo.init_db()
            with pytest.raises(ValueError):
                repo.replace_daily_range([], "2026-11-02", "2026-11-01")
            with pytest.raises(ValueError):
                repo.replace_daily_range(
                    [_row("2026-11-03", "的", 1)],
                    "2026-11-01",
                    "2026-11-01",
                )
        finally:
            repo.close()
        assert _daily(db, "2026-11-01", "2026-11-01")[0].char_count == 10


class TestRestoreBackupTo:
    def _seed_cumulative(self, db: str) -> None:
        repo = SqliteCharStatsRepository(db_path=db)
        try:
            repo.init_db()
            repo.save(CharStat(char="的", char_count=7, total_ms=2100.0))
        finally:
            repo.close()

    def test_backup_is_restorable_snapshot(self, tmp_path, capsys):
        db = str(tmp_path / "s.db")
        self._seed_cumulative(db)
        snap = tmp_path / "new.json"
        snap.write_text(
            json.dumps(
                {
                    "kind": "full",
                    "schema_version": 1,
                    "entries": [
                        {
                            "ch": "是",
                            "charCount": 3,
                            "errorCharCount": 0,
                            "totalMs": 900.0,
                            "minMs": 100.0,
                            "maxMs": 300.0,
                            "lastSeen": "",
                        }
                    ],
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        backup = tmp_path / "backup.json"
        assert (
            cli._cmd_restore(
                argparse.Namespace(file=str(snap), db=db, backup_to=str(backup))
            )
            == 0
        )
        payload = json.loads(backup.read_text(encoding="utf-8"))
        assert payload["kind"] == "full"
        assert payload["entries"][0]["ch"] == "的"
        assert payload["entries"][0]["charCount"] == 7
        # 备份本身可作 restore 输入：写回全新库即还原备份前状态。
        fresh = str(tmp_path / "fresh.db")
        assert (
            cli._cmd_restore(
                argparse.Namespace(file=str(backup), db=fresh, backup_to=None)
            )
            == 0
        )
        repo = SqliteCharStatsRepository(db_path=fresh)
        try:
            repo.init_db()
            rows = repo.get_all()
        finally:
            repo.close()
        assert len(rows) == 1 and rows[0].char_count == 7

    def test_backup_write_failure_cancels_restore(self, tmp_path):
        db = str(tmp_path / "s.db")
        self._seed_cumulative(db)
        snap = tmp_path / "new.json"
        snap.write_text(
            json.dumps(
                {"kind": "full", "schema_version": 1, "entries": []},
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        assert (
            cli._cmd_restore(
                argparse.Namespace(
                    file=str(snap),
                    db=db,
                    backup_to=str(tmp_path / "no-such-dir" / "b.json"),
                )
            )
            == 2
        )
        repo = SqliteCharStatsRepository(db_path=db)
        try:
            repo.init_db()
            rows = repo.get_all()
        finally:
            repo.close()
        assert len(rows) == 1 and rows[0].char_count == 7

    def test_old_namespace_without_backup_to_still_restores(self, tmp_path):
        db = str(tmp_path / "s.db")
        snap = tmp_path / "new.json"
        snap.write_text(
            json.dumps(
                {"kind": "full", "schema_version": 1, "entries": []},
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        assert cli._cmd_restore(argparse.Namespace(file=str(snap), db=db)) == 0


class TestDailyImportBackupTo:
    def test_backup_then_restore_reverts_range_but_not_receipt(self, tmp_path, capsys):
        db = str(tmp_path / "s.db")
        _seed_daily(
            db,
            [
                _row("2026-11-01", "的", 10),
                _row("2026-11-02", "的", 5),
            ],
        )
        detail = _write_detail(
            tmp_path / "detail.json",
            [_row("2026-11-01", "的", 3)],
            "2026-11-01",
            "2026-11-01",
        )
        backup = tmp_path / "backup.json"
        assert _import_daily(tmp_path, detail, db, backup_to=str(backup)) == 0
        capsys.readouterr()
        backup_payload = json.loads(backup.read_text(encoding="utf-8"))
        # 备份只含导入区间的当前日行，不含区间外日行。
        assert backup_payload["kind"] == "daily-detail"
        assert backup_payload["start_day"] == "2026-11-01"
        assert backup_payload["end_day"] == "2026-11-01"
        assert len(backup_payload["entries"]) == 1
        assert backup_payload["entries"][0]["charCount"] == 10
        assert _daily(db, "2026-11-01", "2026-11-01")[0].char_count == 13
        # 用备份恢复区间：日行回到导入前，区间外日行不动。
        assert cli._cmd_daily_restore(argparse.Namespace(file=str(backup), db=db)) == 0
        capsys.readouterr()
        assert _daily(db, "2026-11-01", "2026-11-01")[0].char_count == 10
        assert _daily(db, "2026-11-02", "2026-11-02")[0].char_count == 5
        # 回执不动：恢复不是撤销导入，重导同一文件仍被回执挡住。
        assert len(_receipts(db)) == 1
        assert _import_daily(tmp_path, detail, db) == 0
        report = json.loads(capsys.readouterr().out)
        assert report["already_imported"] is True
        assert _daily(db, "2026-11-01", "2026-11-01")[0].char_count == 10

    def test_backup_write_failure_cancels_import(self, tmp_path, capsys):
        db = str(tmp_path / "s.db")
        _seed_daily(db, [_row("2026-11-01", "的", 10)])
        detail = _write_detail(
            tmp_path / "detail.json",
            [_row("2026-11-01", "的", 3)],
            "2026-11-01",
            "2026-11-01",
        )
        assert (
            _import_daily(
                tmp_path,
                detail,
                db,
                backup_to=str(tmp_path / "no-such-dir" / "b.json"),
            )
            == 2
        )
        assert _daily(db, "2026-11-01", "2026-11-01")[0].char_count == 10
        assert _receipts(db) == []

    def test_dry_run_and_backup_to_conflict(self, tmp_path):
        db = str(tmp_path / "s.db")
        _seed_daily(db, [_row("2026-11-01", "的", 10)])
        detail = _write_detail(
            tmp_path / "detail.json",
            [_row("2026-11-01", "的", 3)],
            "2026-11-01",
            "2026-11-01",
        )
        backup = tmp_path / "backup.json"
        assert (
            _import_daily(tmp_path, detail, db, dry_run=True, backup_to=str(backup))
            == 2
        )
        assert not backup.exists()
        assert _daily(db, "2026-11-01", "2026-11-01")[0].char_count == 10
        assert _receipts(db) == []

    def test_already_imported_writes_no_backup(self, tmp_path, capsys):
        db = str(tmp_path / "s.db")
        detail = _write_detail(
            tmp_path / "detail.json",
            [_row("2026-11-01", "的", 3)],
            "2026-11-01",
            "2026-11-01",
        )
        assert _import_daily(tmp_path, detail, db) == 0
        capsys.readouterr()
        backup = tmp_path / "backup.json"
        assert _import_daily(tmp_path, detail, db, backup_to=str(backup)) == 0
        report = json.loads(capsys.readouterr().out)
        assert report["already_imported"] is True
        # 无真实写盘即无备份：备份只在真实导入前写。
        assert not backup.exists()


class TestDailyRestore:
    def test_invalid_carrier_writes_nothing(self, tmp_path):
        db = str(tmp_path / "s.db")
        _seed_daily(db, [_row("2026-11-01", "的", 10)])
        bad = tmp_path / "bad.json"
        bad.write_text('{"kind": "daily-detail", "entries": []}', encoding="utf-8")
        assert cli._cmd_daily_restore(argparse.Namespace(file=str(bad), db=db)) == 2
        assert _daily(db, "2026-11-01", "2026-11-01")[0].char_count == 10

    def test_empty_carrier_clears_range_only(self, tmp_path, capsys):
        db = str(tmp_path / "s.db")
        _seed_daily(
            db,
            [
                _row("2026-11-01", "的", 10),
                _row("2026-11-02", "的", 5),
            ],
        )
        empty = _write_detail(tmp_path / "empty.json", [], "2026-11-01", "2026-11-01")
        assert cli._cmd_daily_restore(argparse.Namespace(file=str(empty), db=db)) == 0
        report = json.loads(capsys.readouterr().out)
        assert report["restored"] == 0
        assert _daily(db, "2026-11-01", "2026-11-01") == []
        assert _daily(db, "2026-11-02", "2026-11-02")[0].char_count == 5


class TestParserWiringAndStaticContract:
    def test_parser_wiring(self):
        parser = cli.build_parser()
        args = parser.parse_args(
            ["restore", "--file", "a.json", "--backup-to", "b.json"]
        )
        assert args.backup_to == "b.json"
        assert args.func is cli._cmd_restore
        args = parser.parse_args(
            ["daily-import", "--file", "a.json", "--backup-to", "b.json"]
        )
        assert args.backup_to == "b.json"
        assert args.func is cli._cmd_daily_import
        args = parser.parse_args(["daily-restore", "--file", "a.json"])
        assert args.func is cli._cmd_daily_restore

    def test_adr_exists_and_script_has_no_qt(self):
        assert ADR.exists()
        text = ADR.read_text(encoding="utf-8")
        assert "daily-restore" in text
        script_text = SCRIPT.read_text(encoding="utf-8")
        assert "from PySide6" not in script_text
        assert "import PySide6" not in script_text
