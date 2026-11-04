"""按日明细区间单字榜单（Phase 27-part1，见 ADR-198）。

覆盖：纯领域 build_daily_range_ranking（跨日加法聚合、三榜与
分桶同款口径、min_count 过滤、top_n 截断、并列断平、区间外行
不计入、空区间空榜、非法参数 ValueError）；Service
daily_range_ranking（先 flush 会话行、日仓缺失退化为空榜、
非法参数 ValueError）；CLI daily-range-ranking（区间榜单 JSON、
只读不改库、缺省区间取全部有记录的天、非法参数返回码 2 且
库不变、--out 写盘与写失败返回码 2、解析接线与脚本静态契约）。

边界重申：榜单是只读聚合，不写库、不记账、不记回执、不推进
任何水位；不是多设备水位同步，不碰 52dazi 官方格式；设置页
QML 入口属 part2 候选，本轮不做。
不联网、不启动 UI。
"""

import argparse
import importlib.util
import json
import sys
from pathlib import Path

import pytest

from src.backend.domain.services.char_daily_report import build_daily_range_ranking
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
ADR = REPO_ROOT / "docs" / "decisions" / "198-phase27-daily-range-ranking.md"

_spec = importlib.util.spec_from_file_location("char_stats_sync_cli_27", SCRIPT)
assert _spec is not None and _spec.loader is not None
cli = importlib.util.module_from_spec(_spec)
sys.modules["char_stats_sync_cli_27"] = cli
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


class TestPureRangeRanking:
    def test_empty_range_is_empty_ranking(self) -> None:
        ranking = build_daily_range_ranking([], "2026-10-01", "2026-10-03")
        assert ranking["start_day"] == "2026-10-01"
        assert ranking["end_day"] == "2026-10-03"
        assert ranking["days_in_range"] == 3
        assert ranking["days_with_records"] == 0
        assert ranking["days_without_records"] == 3
        # Phase 40-part1（见 ADR-227）门禁演进：榜单 totals 跟随
        # 区间汇总下发 total_ms，空区间为 0.0。
        assert ranking["totals"] == {
            "distinct_chars": 0,
            "total_keystrokes": 0,
            "total_errors": 0,
            "error_rate": 0.0,
            "avg_ms": 0.0,
            "total_ms": 0.0,
        }
        assert ranking["weakest_by_error_rate"] == []
        assert ranking["slowest_by_avg_ms"] == []
        assert ranking["most_practiced"] == []
        assert ranking["error_rate_buckets"] == {
            "zero": 0,
            "low": 0,
            "medium": 0,
            "high": 0,
        }

    def test_cross_day_aggregation(self) -> None:
        # “的”跨两日：10+5 次、1+1 错、2500+1000ms，聚合后
        # 错误率 2/15=13.3%、平均耗时 3500/15=233.3ms。
        rows = [
            _row("2026-10-01", "的", count=10, errors=1, total_ms=2500.0),
            _row("2026-10-01", "我", count=20, errors=0, total_ms=4000.0),
            _row("2026-10-03", "的", count=5, errors=1, total_ms=1000.0),
        ]
        ranking = build_daily_range_ranking(rows, "2026-10-01", "2026-10-03")
        assert ranking["totals"]["total_keystrokes"] == 35
        assert ranking["totals"]["total_errors"] == 2
        assert ranking["totals"]["distinct_chars"] == 2
        assert ranking["days_with_records"] == 2
        weakest = ranking["weakest_by_error_rate"]
        assert [e["ch"] for e in weakest] == ["的", "我"]
        assert weakest[0] == {
            "ch": "的",
            "charCount": 15,
            "errorCharCount": 2,
            "errorRate": 13.3,
            "avgMs": 233.3,
            # Phase 43-part1（见 ADR-233）门禁演进：区间榜单条目
            # 下发 totalMs（2500 + 1000ms 原值加总，1 位小数）。
            "totalMs": 3500.0,
        }
        # 最慢榜按聚合平均耗时：的 233.3 > 我 200.0。
        assert [e["ch"] for e in ranking["slowest_by_avg_ms"]] == ["的", "我"]
        # 练得最多榜按聚合次数：我 20 > 的 15。
        assert [e["ch"] for e in ranking["most_practiced"]] == ["我", "的"]
        # 分桶：的 medium（13.3%）、我 zero。
        assert ranking["error_rate_buckets"] == {
            "zero": 1,
            "low": 0,
            "medium": 1,
            "high": 0,
        }

    def test_min_count_filters_and_buckets_follow_qualified(self) -> None:
        rows = [
            _row("2026-10-01", "的", count=10, errors=5, total_ms=2500.0),
            _row("2026-10-01", "我", count=3, errors=3, total_ms=900.0),
        ]
        ranking = build_daily_range_ranking(
            rows, "2026-10-01", "2026-10-01", min_count=5
        )
        # “我” 3 次未达标：不进榜、不进分桶，但 totals 仍含它。
        assert ranking["totals"]["total_keystrokes"] == 13
        assert [e["ch"] for e in ranking["weakest_by_error_rate"]] == ["的"]
        assert ranking["error_rate_buckets"]["high"] == 1
        assert sum(ranking["error_rate_buckets"].values()) == 1

    def test_top_n_truncates_and_ties_break_by_char(self) -> None:
        rows = [
            _row("2026-10-01", "乙", count=10, errors=2, total_ms=2000.0),
            _row("2026-10-01", "甲", count=10, errors=2, total_ms=2000.0),
            _row("2026-10-01", "丙", count=10, errors=2, total_ms=2000.0),
        ]
        ranking = build_daily_range_ranking(rows, "2026-10-01", "2026-10-01", top_n=2)
        # 错误率 / 次数 / 耗时全并列时按码点升序断平，截断取前 2
        # （丙 U+4E19 < 乙 U+4E59 < 甲 U+7532）。
        assert [e["ch"] for e in ranking["weakest_by_error_rate"]] == ["丙", "乙"]
        assert [e["ch"] for e in ranking["most_practiced"]] == ["丙", "乙"]

    def test_out_of_range_rows_ignored(self) -> None:
        rows = [_row("2026-10-05", "的", count=10, errors=10)]
        ranking = build_daily_range_ranking(rows, "2026-10-01", "2026-10-02")
        assert ranking["totals"]["total_keystrokes"] == 0
        assert ranking["weakest_by_error_rate"] == []

    def test_invalid_params_raise(self) -> None:
        with pytest.raises(ValueError):
            build_daily_range_ranking([], "2026-10-03", "2026-10-01")
        with pytest.raises(ValueError):
            build_daily_range_ranking([], "2026-13-01", "2026-10-02")
        with pytest.raises(ValueError):
            build_daily_range_ranking([], "2026-10-01", "2026-10-02", top_n=0)
        with pytest.raises(ValueError):
            build_daily_range_ranking([], "2026-10-01", "2026-10-02", min_count=True)


class TestServiceRangeRanking:
    def test_seeded_range_ranking(self, tmp_path: Path) -> None:
        _seed_repo(
            tmp_path,
            "s.db",
            [
                _row("2026-10-01", "的", count=10, errors=1, total_ms=2500.0),
                _row("2026-10-02", "的", count=10, errors=3, total_ms=3000.0),
                _row("2026-10-02", "我", count=10, errors=0, total_ms=2000.0),
            ],
        )
        repo = SqliteCharStatsRepository(db_path=str(tmp_path / "s.db"))
        service = CharStatsService(repository=repo)
        ranking = service.daily_range_ranking("2026-10-01", "2026-10-02")
        assert ranking["totals"]["total_keystrokes"] == 30
        assert ranking["weakest_by_error_rate"][0]["ch"] == "的"
        assert ranking["weakest_by_error_rate"][0]["errorRate"] == 20.0

    def test_pending_session_rows_flushed_first(self, tmp_path: Path) -> None:
        from datetime import datetime

        today = datetime.now().strftime("%Y-%m-%d")
        repo = SqliteCharStatsRepository(db_path=str(tmp_path / "s.db"))
        service = CharStatsService(repository=repo)
        service.accumulate("的", 200.0, False)
        assert service._daily_pending, "accumulate 应产生待落库日行"
        ranking = service.daily_range_ranking(today, today)
        assert ranking["totals"]["total_keystrokes"] == 1
        assert ranking["days_with_records"] == 1

    def test_no_daily_repo_degrades_to_empty(self) -> None:
        service = CharStatsService(repository=NoopCharStatsRepository())
        ranking = service.daily_range_ranking("2026-10-01", "2026-10-03")
        assert ranking["totals"]["total_keystrokes"] == 0
        assert ranking["weakest_by_error_rate"] == []
        assert ranking["days_in_range"] == 3

    def test_invalid_params_raise(self, tmp_path: Path) -> None:
        repo = SqliteCharStatsRepository(db_path=str(tmp_path / "s.db"))
        service = CharStatsService(repository=repo)
        with pytest.raises(ValueError):
            service.daily_range_ranking("2026-10-03", "2026-10-01")
        with pytest.raises(ValueError):
            service.daily_range_ranking("2026-10-01", "2026-10-02", top_n=0)


class TestCliRangeRanking:
    def test_stdout_ranking_and_read_only(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        db = str(tmp_path / "s.db")
        rows = [
            _row("2026-10-01", "的", count=10, errors=1, total_ms=2500.0),
            _row("2026-10-02", "我", count=10, errors=0, total_ms=2000.0),
        ]
        _seed_repo(tmp_path, "s.db", rows)
        assert (
            cli._cmd_daily_range_ranking(
                argparse.Namespace(
                    start="2026-10-01",
                    end="2026-10-02",
                    db=db,
                    out=None,
                    top_n=10,
                    min_count=5,
                )
            )
            == 0
        )
        payload = json.loads(capsys.readouterr().out)
        assert payload["totals"]["total_keystrokes"] == 20
        assert payload["weakest_by_error_rate"][0]["ch"] == "的"
        # 只读：库内行数不变。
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
            [_row("2026-10-02", "的", count=10, errors=1, total_ms=2500.0)],
        )
        assert (
            cli._cmd_daily_range_ranking(
                argparse.Namespace(
                    start=None, end=None, db=db, out=None, top_n=10, min_count=5
                )
            )
            == 0
        )
        payload = json.loads(capsys.readouterr().out)
        assert payload["start_day"] == "2026-10-02"
        assert payload["end_day"] == "2026-10-02"
        assert payload["totals"]["total_keystrokes"] == 10

    def test_invalid_range_returns_2_and_db_unchanged(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        db = str(tmp_path / "s.db")
        _seed_repo(tmp_path, "s.db", [_row("2026-10-01", "的")])
        assert (
            cli._cmd_daily_range_ranking(
                argparse.Namespace(
                    start="2026-10-03",
                    end="2026-10-01",
                    db=db,
                    out=None,
                    top_n=10,
                    min_count=5,
                )
            )
            == 2
        )
        assert _db_rows(db, "2026-10-01", "2026-10-01") == [("2026-10-01", "的", 10)]

    def test_invalid_top_n_returns_2_and_writes_nothing(self, tmp_path: Path) -> None:
        db = str(tmp_path / "s.db")
        _seed_repo(tmp_path, "s.db", [_row("2026-10-01", "的")])
        out = tmp_path / "ranking.json"
        assert (
            cli._cmd_daily_range_ranking(
                argparse.Namespace(
                    start="2026-10-01",
                    end="2026-10-01",
                    db=db,
                    out=str(out),
                    top_n=0,
                    min_count=5,
                )
            )
            == 2
        )
        assert not out.exists()

    def test_out_file_and_write_failure(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        db = str(tmp_path / "s.db")
        _seed_repo(tmp_path, "s.db", [_row("2026-10-01", "的")])
        out = tmp_path / "ranking.json"
        assert (
            cli._cmd_daily_range_ranking(
                argparse.Namespace(
                    start="2026-10-01",
                    end="2026-10-01",
                    db=db,
                    out=str(out),
                    top_n=10,
                    min_count=5,
                )
            )
            == 0
        )
        payload = json.loads(out.read_text(encoding="utf-8"))
        assert payload["totals"]["total_keystrokes"] == 10
        capsys.readouterr()
        assert (
            cli._cmd_daily_range_ranking(
                argparse.Namespace(
                    start="2026-10-01",
                    end="2026-10-01",
                    db=db,
                    out=str(tmp_path / "no-such-dir" / "ranking.json"),
                    top_n=10,
                    min_count=5,
                )
            )
            == 2
        )

    def test_parser_wiring_and_script_contract(self) -> None:
        text = SCRIPT.read_text(encoding="utf-8")
        assert "daily-range-ranking" in text
        assert "_cmd_daily_range_ranking" in text
        assert "build_daily_range_ranking" in text
        parser = cli.build_parser()
        ns = parser.parse_args(
            [
                "daily-range-ranking",
                "--db",
                "x.db",
                "--start",
                "2026-10-01",
                "--end",
                "2026-10-02",
                "--top-n",
                "3",
                "--min-count",
                "2",
            ]
        )
        assert ns.func is cli._cmd_daily_range_ranking
        assert ns.top_n == 3 and ns.min_count == 2
