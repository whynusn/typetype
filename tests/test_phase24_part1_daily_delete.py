"""按日明细区间删除（Phase 24-part1，见 ADR-190）。

覆盖：Service preview_daily_delete（区间行数与有记录天、预览不写盘、
非法区间 ValueError、日仓缺失退化）；Service delete_daily_detail_range
（只删闭区间、区间外行不动、回执与账本不动、累计表不动、空区间删 0
行、非法区间零写盘、无 replace 能力仓库拒绝、删除先 flush 会话行）；
CLI daily-delete（干跑不写盘、真实删除报告、--backup-to 写出的载体
可经 daily-restore 写回还原、备份写失败返回码 2 且库不变、干跑与
备份冲突返回码 2、非法区间返回码 2 且不开库、解析接线与脚本静态契约）。

边界重申：删除只改日行本身，不删除导入事实——删后重导同一文件仍被
回执挡为 already_imported，不得把删除说成“撤销导入”；删除不改累计
历史，累计报告口径不变；多设备水位同步与 52dazi 官方格式一律不动；
设置页 QML 入口属 part2 候选，本轮不做。
不联网、不启动 UI。
"""

import argparse
import importlib.util
import json
import sys
from datetime import datetime
from pathlib import Path

import pytest

from src.backend.domain.services.char_stats_service import CharStatsService
from src.backend.integration.noop_char_stats_repository import (
    NoopCharStatsRepository,
)
from src.backend.integration.sqlite_char_stats_repository import (
    SqliteCharStatsRepository,
)
from src.backend.models.entity.char_daily_stat import DailyCharStat

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "char_stats_sync.py"
ADR = REPO_ROOT / "docs" / "decisions" / "190-phase24-daily-delete.md"

_spec = importlib.util.spec_from_file_location("char_stats_sync_cli_24", SCRIPT)
assert _spec is not None and _spec.loader is not None
cli = importlib.util.module_from_spec(_spec)
sys.modules["char_stats_sync_cli_24"] = cli
_spec.loader.exec_module(cli)


def _row(
    day: str,
    char: str,
    count: int = 10,
    errors: int = 1,
    total_ms: float = 2500.0,
    min_ms: float = 200.0,
    max_ms: float = 300.0,
) -> DailyCharStat:
    return DailyCharStat(
        day=day,
        char=char,
        char_count=count,
        error_char_count=errors,
        total_ms=total_ms,
        min_ms=min_ms,
        max_ms=max_ms,
    )


def _seed_repo(tmp_path: Path, name: str, rows: list[DailyCharStat]) -> None:
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / name))
    try:
        repo.init_db()
        repo.add_daily_batch(rows)
    finally:
        repo.close()


def _service(tmp_path: Path, name: str) -> CharStatsService:
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / name))
    return CharStatsService(repository=repo)


def _rows(service: CharStatsService, start: str, end: str) -> list[tuple]:
    assert service._daily_repo is not None
    return [
        (s.day, s.char, s.char_count)
        for s in service._daily_repo.get_daily_range(start, end)
    ]


def _db_rows(db: str, start: str, end: str) -> list[tuple]:
    repo = SqliteCharStatsRepository(db_path=db)
    try:
        repo.init_db()
        return [(s.day, s.char, s.char_count) for s in repo.get_daily_range(start, end)]
    finally:
        repo.close()


class TestServicePreview:
    def test_preview_reports_counts_and_days_without_writing(
        self, tmp_path: Path
    ) -> None:
        _seed_repo(
            tmp_path,
            "a.db",
            [
                _row("2026-10-01", "的"),
                _row("2026-10-01", "我"),
                _row("2026-10-03", "你"),
            ],
        )
        service = _service(tmp_path, "a.db")
        preview = service.preview_daily_delete("2026-10-01", "2026-10-02")
        assert preview["start_day"] == "2026-10-01"
        assert preview["end_day"] == "2026-10-02"
        assert preview["existing_rows"] == 2
        assert preview["days_with_rows"] == ["2026-10-01"]
        assert preview["daily_repository"] is True
        # get_daily_range 按 (day, char) 排序，码点上“我”在“的”之前。
        assert _rows(service, "2026-10-01", "2026-10-03") == [
            ("2026-10-01", "我", 10),
            ("2026-10-01", "的", 10),
            ("2026-10-03", "你", 10),
        ]

    def test_preview_invalid_range_raises(self, tmp_path: Path) -> None:
        _seed_repo(tmp_path, "a.db", [_row("2026-10-01", "的")])
        service = _service(tmp_path, "a.db")
        with pytest.raises(ValueError):
            service.preview_daily_delete("2026-10-02", "2026-10-01")
        with pytest.raises(ValueError):
            service.preview_daily_delete("2026-13-01", "2026-10-02")

    def test_preview_without_daily_repository_degrades(self, tmp_path: Path) -> None:
        service = _service(tmp_path, "a.db")
        service._daily_repo = None  # type: ignore[assignment]
        preview = service.preview_daily_delete("2026-10-01", "2026-10-02")
        assert preview["daily_repository"] is False
        assert preview["existing_rows"] == 0
        assert preview["days_with_rows"] == []


class TestServiceDelete:
    def test_delete_removes_only_interval_and_keeps_books(self, tmp_path: Path) -> None:
        db = str(tmp_path / "a.db")
        _seed_repo(
            tmp_path,
            "a.db",
            [_row("2026-10-01", "的"), _row("2026-10-02", "我")],
        )
        repo = SqliteCharStatsRepository(db_path=db)
        try:
            repo.init_db()
            assert repo.apply_daily_import(
                [_row("2026-10-01", "的")], "fp-delete-test", "2026-10-02 00:00:00"
            )
            assert repo.record_daily_export(
                "fp-ledger-test",
                "2026-10-01",
                "2026-10-01",
                1,
                "2026-10-02 00:00:00",
            )
            receipts_before = repo.list_daily_import_receipts()
            ledger_before = repo.list_daily_export_ledger()
        finally:
            repo.close()
        service = _service(tmp_path, "a.db")
        report = service.delete_daily_detail_range("2026-10-01", "2026-10-01")
        assert report == {
            "deleted": 1,
            "start_day": "2026-10-01",
            "end_day": "2026-10-01",
        }
        assert _rows(service, "2026-10-01", "2026-10-02") == [("2026-10-02", "我", 10)]
        assert service.list_daily_import_receipts()["entries"] == receipts_before
        assert service.list_daily_export_ledger()["entries"] == ledger_before

    def test_delete_empty_interval_is_zero_not_error(self, tmp_path: Path) -> None:
        _seed_repo(tmp_path, "a.db", [_row("2026-10-02", "我")])
        service = _service(tmp_path, "a.db")
        report = service.delete_daily_detail_range("2026-10-01", "2026-10-01")
        assert report["deleted"] == 0
        assert _rows(service, "2026-10-01", "2026-10-02") == [("2026-10-02", "我", 10)]

    def test_delete_invalid_range_raises_without_writing(self, tmp_path: Path) -> None:
        _seed_repo(tmp_path, "a.db", [_row("2026-10-01", "的")])
        service = _service(tmp_path, "a.db")
        with pytest.raises(ValueError):
            service.delete_daily_detail_range("2026-10-02", "2026-10-01")
        assert _rows(service, "2026-10-01", "2026-10-01") == [("2026-10-01", "的", 10)]

    def test_delete_without_replace_capability_raises(self, tmp_path: Path) -> None:
        service = CharStatsService(repository=NoopCharStatsRepository())  # type: ignore[arg-type]
        with pytest.raises(ValueError):
            service.delete_daily_detail_range("2026-10-01", "2026-10-01")

    def test_delete_flushes_pending_session_rows_first(self, tmp_path: Path) -> None:
        _seed_repo(tmp_path, "a.db", [_row("2026-10-02", "我")])
        service = _service(tmp_path, "a.db")
        today = datetime.now().strftime("%Y-%m-%d")
        service.accumulate("的", 200.0, False)
        assert service._daily_pending, "accumulate 应产生待落库日行"
        report = service.delete_daily_detail_range(today, today)
        assert report["deleted"] == 1
        assert _rows(service, today, today) == []
        # 累计表不动：当日击键的累计行仍在（删除只删日行）。
        assert service._repo.get("的") is not None
        assert _rows(service, "2026-10-02", "2026-10-02") == [("2026-10-02", "我", 10)]


class TestCliDelete:
    def test_dry_run_reports_without_writing(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        db = str(tmp_path / "s.db")
        _seed_repo(
            tmp_path, "s.db", [_row("2026-10-01", "的"), _row("2026-10-02", "我")]
        )
        assert (
            cli._cmd_daily_delete(
                argparse.Namespace(
                    start="2026-10-01",
                    end="2026-10-01",
                    db=db,
                    dry_run=True,
                    backup_to=None,
                )
            )
            == 0
        )
        report = json.loads(capsys.readouterr().out)
        assert report["deleted"] == 0
        assert report["existing_rows"] == 1
        assert report["days_with_rows"] == ["2026-10-01"]
        assert report["dry_run"] is True
        assert _db_rows(db, "2026-10-01", "2026-10-02") == [
            ("2026-10-01", "的", 10),
            ("2026-10-02", "我", 10),
        ]

    def test_real_delete_reports_and_keeps_outside_rows(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        db = str(tmp_path / "s.db")
        _seed_repo(
            tmp_path, "s.db", [_row("2026-10-01", "的"), _row("2026-10-02", "我")]
        )
        assert (
            cli._cmd_daily_delete(
                argparse.Namespace(
                    start="2026-10-01",
                    end="2026-10-01",
                    db=db,
                    dry_run=False,
                    backup_to=None,
                )
            )
            == 0
        )
        report = json.loads(capsys.readouterr().out)
        assert report["deleted"] == 1
        assert report["backup_to"] is None
        assert _db_rows(db, "2026-10-01", "2026-10-02") == [("2026-10-02", "我", 10)]

    def test_backup_then_restore_round_trip(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        db = str(tmp_path / "s.db")
        backup = str(tmp_path / "backup.json")
        _seed_repo(
            tmp_path, "s.db", [_row("2026-10-01", "的"), _row("2026-10-02", "我")]
        )
        assert (
            cli._cmd_daily_delete(
                argparse.Namespace(
                    start="2026-10-01",
                    end="2026-10-01",
                    db=db,
                    dry_run=False,
                    backup_to=backup,
                )
            )
            == 0
        )
        capsys.readouterr()
        assert _db_rows(db, "2026-10-01", "2026-10-01") == []
        assert cli._cmd_daily_restore(argparse.Namespace(file=backup, db=db)) == 0
        report = json.loads(capsys.readouterr().out)
        assert report["restored"] == 1
        assert _db_rows(db, "2026-10-01", "2026-10-02") == [
            ("2026-10-01", "的", 10),
            ("2026-10-02", "我", 10),
        ]

    def test_backup_failure_cancels_delete(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        db = str(tmp_path / "s.db")
        _seed_repo(tmp_path, "s.db", [_row("2026-10-01", "的")])
        assert (
            cli._cmd_daily_delete(
                argparse.Namespace(
                    start="2026-10-01",
                    end="2026-10-01",
                    db=db,
                    dry_run=False,
                    backup_to=str(tmp_path / "nope" / "b.json"),
                )
            )
            == 2
        )
        assert _db_rows(db, "2026-10-01", "2026-10-01") == [("2026-10-01", "的", 10)]

    def test_dry_run_and_backup_conflict_is_error(self, tmp_path: Path) -> None:
        db = str(tmp_path / "s.db")
        _seed_repo(tmp_path, "s.db", [_row("2026-10-01", "的")])
        assert (
            cli._cmd_daily_delete(
                argparse.Namespace(
                    start="2026-10-01",
                    end="2026-10-01",
                    db=db,
                    dry_run=True,
                    backup_to=str(tmp_path / "b.json"),
                )
            )
            == 2
        )
        assert _db_rows(db, "2026-10-01", "2026-10-01") == [("2026-10-01", "的", 10)]
        assert not (tmp_path / "b.json").exists()

    def test_invalid_range_is_error_without_opening_db(self, tmp_path: Path) -> None:
        db = str(tmp_path / "fresh.db")
        assert (
            cli._cmd_daily_delete(
                argparse.Namespace(
                    start="2026-10-02",
                    end="2026-10-01",
                    db=db,
                    dry_run=False,
                    backup_to=None,
                )
            )
            == 2
        )
        assert not (tmp_path / "fresh.db").exists()


class TestParserWiringAndStaticContract:
    def test_parser_wiring(self) -> None:
        parser = cli.build_parser()
        args = parser.parse_args(
            ["daily-delete", "--start", "2026-10-01", "--end", "2026-10-02"]
        )
        assert args.start == "2026-10-01"
        assert args.end == "2026-10-02"
        assert args.func is cli._cmd_daily_delete
        args = parser.parse_args(
            [
                "daily-delete",
                "--start",
                "2026-10-01",
                "--end",
                "2026-10-02",
                "--dry-run",
                "--db",
                "x.db",
            ]
        )
        assert args.dry_run is True
        assert args.db == "x.db"

    def test_adr_exists_and_script_has_no_qt(self) -> None:
        assert ADR.exists()
        text = ADR.read_text(encoding="utf-8")
        assert "daily-delete" in text
        assert "preview_daily_delete" in text
        assert "delete_daily_detail_range" in text
        script_text = SCRIPT.read_text(encoding="utf-8")
        assert "from PySide6" not in script_text
        assert "import PySide6" not in script_text
