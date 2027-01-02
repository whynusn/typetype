"""按日明细区间汇总（Phase 25-part1，见 ADR-193）。

覆盖：纯领域 build_daily_range_summary（空区间零汇总、跨日总量与
覆盖天数、跨日去重字数、与 build_daily_totals 一致的 1 位小数口径、
区间外行不计入、非法区间 ValueError）；Service daily_range_summary
（先 flush 会话行、日仓缺失退化为零汇总、非法区间 ValueError）；
CLI daily-summary（区间汇总 JSON、只读不改库、缺省区间取全部有
记录的天、非法区间返回码 2 且库不变、--out 写盘与写失败返回码 2、
解析接线与脚本静态契约）。

边界重申：汇总是只读聚合，不写库、不记账、不记回执、不推进任何
水位；不是多设备水位同步，不碰 52dazi 官方格式；设置页 QML 入口
属 part2 候选，本轮不做。
不联网、不启动 UI。
"""

import argparse
import importlib.util
import json
import sys
from pathlib import Path

import pytest

from src.backend.domain.services.char_daily_report import build_daily_range_summary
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
ADR = REPO_ROOT / "docs" / "decisions" / "193-phase25-daily-range-summary.md"

_spec = importlib.util.spec_from_file_location("char_stats_sync_cli_25", SCRIPT)
assert _spec is not None and _spec.loader is not None
cli = importlib.util.module_from_spec(_spec)
sys.modules["char_stats_sync_cli_25"] = cli
_spec.loader.exec_module(cli)


def _row(
    day: str,
    char: str,
    count: int = 10,
    errors: int = 1,
    total_ms: float = 2500.0,
) -> DailyCharStat:
    return DailyCharStat(
        day=day,
        char=char,
        char_count=count,
        error_char_count=errors,
        total_ms=total_ms,
        min_ms=200.0,
        max_ms=300.0,
    )


def _seed_repo(tmp_path: Path, name: str, rows: list[DailyCharStat]) -> None:
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / name))
    try:
        repo.init_db()
        repo.add_daily_batch(rows)
    finally:
        repo.close()


def _db_rows(db: str, start: str, end: str) -> list[tuple]:
    repo = SqliteCharStatsRepository(db_path=db)
    try:
        repo.init_db()
        return [
            (row.day, row.char, row.char_count)
            for row in repo.get_daily_range(start, end)
        ]
    finally:
        repo.close()


class TestPureSummary:
    def test_empty_range_is_zero_summary(self) -> None:
        summary = build_daily_range_summary([], "2026-10-01", "2026-10-03")
        assert summary == {
            "start_day": "2026-10-01",
            "end_day": "2026-10-03",
            "days_in_range": 3,
            "days_with_records": 0,
            "days_without_records": 3,
            "distinct_chars": 0,
            "total_keystrokes": 0,
            "total_errors": 0,
            "error_rate": 0.0,
            "avg_ms": 0.0,
            # Phase 39-part1（见 ADR-225）：区间汇总新增 total_ms，空区间为 0.0。
            "total_ms": 0.0,
        }

    def test_multi_day_totals_coverage_and_distinct(self) -> None:
        rows = [
            _row("2026-10-01", "的", count=10, errors=1, total_ms=2500.0),
            _row("2026-10-01", "我", count=20, errors=2, total_ms=4000.0),
            _row("2026-10-03", "的", count=5, errors=0, total_ms=1000.0),
        ]
        summary = build_daily_range_summary(rows, "2026-10-01", "2026-10-03")
        assert summary["total_keystrokes"] == 35
        assert summary["total_errors"] == 3
        assert summary["error_rate"] == 8.6
        assert summary["avg_ms"] == 214.3
        assert summary["days_in_range"] == 3
        assert summary["days_with_records"] == 2
        assert summary["days_without_records"] == 1
        # 同一字跨两日只计一次。
        assert summary["distinct_chars"] == 2

    def test_out_of_range_rows_ignored(self) -> None:
        rows = [_row("2026-10-05", "的")]
        summary = build_daily_range_summary(rows, "2026-10-01", "2026-10-02")
        assert summary["total_keystrokes"] == 0
        assert summary["days_with_records"] == 0
        assert summary["days_without_records"] == 2

    def test_invalid_range_raises(self) -> None:
        with pytest.raises(ValueError):
            build_daily_range_summary([], "2026-10-03", "2026-10-01")
        with pytest.raises(ValueError):
            build_daily_range_summary([], "2026-13-01", "2026-10-02")


class TestServiceSummary:
    def test_seeded_range_summary(self, tmp_path: Path) -> None:
        _seed_repo(
            tmp_path,
            "s.db",
            [
                _row("2026-10-01", "的", count=10, errors=1, total_ms=2500.0),
                _row("2026-10-02", "我", count=10, errors=0, total_ms=2000.0),
            ],
        )
        repo = SqliteCharStatsRepository(db_path=str(tmp_path / "s.db"))
        service = CharStatsService(repository=repo)
        summary = service.daily_range_summary("2026-10-01", "2026-10-02")
        assert summary["total_keystrokes"] == 20
        assert summary["total_errors"] == 1
        assert summary["error_rate"] == 5.0
        assert summary["days_with_records"] == 2
        assert summary["distinct_chars"] == 2

    def test_pending_session_rows_flushed_first(self, tmp_path: Path) -> None:
        from datetime import datetime

        today = datetime.now().strftime("%Y-%m-%d")
        repo = SqliteCharStatsRepository(db_path=str(tmp_path / "s.db"))
        service = CharStatsService(repository=repo)
        service.accumulate("的", 200.0, False)
        assert service._daily_pending, "accumulate 应产生待落库日行"
        summary = service.daily_range_summary(today, today)
        assert summary["total_keystrokes"] == 1
        assert summary["days_with_records"] == 1

    def test_no_daily_repo_degrades_to_zero(self) -> None:
        service = CharStatsService(repository=NoopCharStatsRepository())
        # Noop 仓实现日协议，返回空行集，故汇总为零（不抛异常）。
        summary = service.daily_range_summary("2026-10-01", "2026-10-03")
        assert summary["total_keystrokes"] == 0
        assert summary["days_in_range"] == 3
        assert summary["days_without_records"] == 3

    def test_invalid_range_raises(self, tmp_path: Path) -> None:
        repo = SqliteCharStatsRepository(db_path=str(tmp_path / "s.db"))
        service = CharStatsService(repository=repo)
        with pytest.raises(ValueError):
            service.daily_range_summary("2026-10-03", "2026-10-01")


class TestCliSummary:
    def test_stdout_summary_and_read_only(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        db = str(tmp_path / "s.db")
        _seed_repo(
            tmp_path,
            "s.db",
            [
                _row("2026-10-01", "的", count=10, errors=1, total_ms=2500.0),
                _row("2026-10-02", "我", count=10, errors=0, total_ms=2000.0),
            ],
        )
        assert (
            cli._cmd_daily_summary(
                argparse.Namespace(
                    start="2026-10-01",
                    end="2026-10-02",
                    db=db,
                    out=None,
                )
            )
            == 0
        )
        summary = json.loads(capsys.readouterr().out)
        assert summary["total_keystrokes"] == 20
        assert summary["days_in_range"] == 2
        assert summary["days_without_records"] == 0
        # 只读：库中行数不变。
        assert _db_rows(db, "2026-10-01", "2026-10-02") == [
            ("2026-10-01", "的", 10),
            ("2026-10-02", "我", 10),
        ]

    def test_default_range_covers_all_recorded_days(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        db = str(tmp_path / "s.db")
        _seed_repo(
            tmp_path,
            "s.db",
            [_row("2026-10-02", "的"), _row("2026-10-05", "我")],
        )
        assert (
            cli._cmd_daily_summary(
                argparse.Namespace(start=None, end=None, db=db, out=None)
            )
            == 0
        )
        summary = json.loads(capsys.readouterr().out)
        assert summary["start_day"] == "2026-10-02"
        assert summary["end_day"] == "2026-10-05"
        assert summary["days_in_range"] == 4
        assert summary["days_with_records"] == 2
        assert summary["days_without_records"] == 2

    def test_invalid_range_returns_2_and_keeps_db(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        db = str(tmp_path / "s.db")
        _seed_repo(tmp_path, "s.db", [_row("2026-10-01", "的")])
        assert (
            cli._cmd_daily_summary(
                argparse.Namespace(
                    start="2026-10-03",
                    end="2026-10-01",
                    db=db,
                    out=None,
                )
            )
            == 2
        )
        assert _db_rows(db, "2026-10-01", "2026-10-01") == [("2026-10-01", "的", 10)]

    def test_out_file_and_write_failure(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        db = str(tmp_path / "s.db")
        _seed_repo(tmp_path, "s.db", [_row("2026-10-01", "的")])
        out = str(tmp_path / "summary.json")
        assert (
            cli._cmd_daily_summary(
                argparse.Namespace(
                    start="2026-10-01",
                    end="2026-10-01",
                    db=db,
                    out=out,
                )
            )
            == 0
        )
        assert (
            json.loads(Path(out).read_text(encoding="utf-8"))["total_keystrokes"] == 10
        )
        assert (
            cli._cmd_daily_summary(
                argparse.Namespace(
                    start="2026-10-01",
                    end="2026-10-01",
                    db=db,
                    out=str(tmp_path / "no-such-dir" / "s.json"),
                )
            )
            == 2
        )


class TestParserWiringAndStaticContract:
    def test_parser_wiring(self) -> None:
        parser = cli.build_parser()
        args = parser.parse_args(
            ["daily-summary", "--start", "2026-10-01", "--end", "2026-10-02"]
        )
        assert args.start == "2026-10-01"
        assert args.end == "2026-10-02"
        assert args.func is cli._cmd_daily_summary

    def test_adr_exists_and_script_has_no_qt(self) -> None:
        assert ADR.exists()
        text = ADR.read_text(encoding="utf-8")
        assert "daily-summary" in text
        assert "daily_range_summary" in text
        assert "build_daily_range_summary" in text
        script_text = SCRIPT.read_text(encoding="utf-8")
        assert "from PySide6" not in script_text
        assert "import PySide6" not in script_text
