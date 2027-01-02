"""按日明细双区间对比（Phase 28-part1，见 ADR-201）。

覆盖：纯领域 build_daily_range_comparison（两区间汇总同口径、
总量差、逐字错误率变化榜、min_count 双侧达标、top_n 截断与
并列断平、单侧字不进榜、区间外行不计入、重叠区间合法、空
区间空对比、非法参数 ValueError）；Service daily_range_comparison
（先 flush 会话行、日仓缺失退化为空对比、非法参数 ValueError）；
CLI daily-range-comparison（对比 JSON、只读不改库、非法参数
返回码 2 且不写盘、--out 写盘与写失败返回码 2、解析接线与
脚本静态契约）。

边界重申：对比是只读聚合，不写库、不记账、不记回执、不推进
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

from src.backend.domain.services.char_daily_report import (
    build_daily_range_comparison,
)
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
ADR = REPO_ROOT / "docs" / "decisions" / "201-phase28-daily-range-comparison.md"

_spec = importlib.util.spec_from_file_location("char_stats_sync_cli_28", SCRIPT)
assert _spec is not None and _spec.loader is not None
cli = importlib.util.module_from_spec(_spec)
sys.modules["char_stats_sync_cli_28"] = cli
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


class TestPureRangeComparison:
    def test_empty_ranges_are_empty_comparison(self) -> None:
        result = build_daily_range_comparison(
            [], "2026-10-01", "2026-10-03", "2026-10-05", "2026-10-06"
        )
        assert result["base"]["total_keystrokes"] == 0
        assert result["base"]["days_in_range"] == 3
        assert result["compare"]["total_keystrokes"] == 0
        assert result["compare"]["days_in_range"] == 2
        # Phase 40-part1（见 ADR-227）门禁演进：totals_delta 跟随
        # 下发 total_ms，空区间差为 0.0。
        assert result["totals_delta"] == {
            "distinct_chars": 0,
            "total_keystrokes": 0,
            "total_errors": 0,
            "error_rate_pp": 0.0,
            "avg_ms": 0.0,
            "total_ms": 0.0,
        }
        assert result["most_improved"] == []
        assert result["most_worsened"] == []

    def test_totals_delta_and_change_lists(self) -> None:
        rows = [
            _row("2026-10-01", "的", count=10, errors=5, total_ms=2000.0),
            _row("2026-10-01", "我", count=10, errors=0, total_ms=1000.0),
            _row("2026-10-01", "他", count=10, errors=2, total_ms=2000.0),
            _row("2026-10-02", "的", count=10, errors=1, total_ms=2000.0),
            _row("2026-10-02", "我", count=10, errors=3, total_ms=1500.0),
            _row("2026-10-02", "他", count=10, errors=2, total_ms=2000.0),
        ]
        result = build_daily_range_comparison(
            rows, "2026-10-01", "2026-10-01", "2026-10-02", "2026-10-02"
        )
        # 基准：30 次 / 7 错 / 23.3% / 166.7ms / 总耗时 5000.0ms；
        # 对比：30 次 / 6 错 / 20.0% / 183.3ms / 总耗时 5500.0ms；
        # 差值：0 次 / -1 错 / -3.3pp / +16.7ms / +500.0ms
        # （Phase 40-part1，见 ADR-227：未舍入原值之差再取整）。
        assert result["base"]["total_keystrokes"] == 30
        assert result["base"]["error_rate"] == 23.3
        assert result["compare"]["total_errors"] == 6
        assert result["totals_delta"] == {
            "distinct_chars": 0,
            "total_keystrokes": 0,
            "total_errors": -1,
            "error_rate_pp": -3.3,
            "avg_ms": 16.7,
            "total_ms": 500.0,
        }
        improved = result["most_improved"]
        assert [e["ch"] for e in improved] == ["的"]
        # Phase 44-part1（见 ADR-235）门禁演进：条目全等断言
        # 同步纳入两端总耗时（基准 2000.0ms / 对比 2000.0ms）。
        assert improved[0] == {
            "ch": "的",
            "baseCount": 10,
            "baseErrorRate": 50.0,
            "baseAvgMs": 200.0,
            "baseTotalMs": 2000.0,
            "compareCount": 10,
            "compareErrorRate": 10.0,
            "compareAvgMs": 200.0,
            "compareTotalMs": 2000.0,
            "deltaErrorRate": -40.0,
            "deltaAvgMs": 0.0,
        }
        worsened = result["most_worsened"]
        assert [e["ch"] for e in worsened] == ["我"]
        assert worsened[0]["deltaErrorRate"] == 30.0
        assert worsened[0]["deltaAvgMs"] == 50.0
        # “他”两区间错误率同为 20%，delta 为 0，不进任何变化榜。
        assert "他" not in [e["ch"] for e in improved + worsened]

    def test_min_count_must_hold_on_both_sides(self) -> None:
        rows = [
            _row("2026-10-01", "的", count=10, errors=5, total_ms=2000.0),
            _row("2026-10-02", "的", count=3, errors=0, total_ms=600.0),
        ]
        result = build_daily_range_comparison(
            rows,
            "2026-10-01",
            "2026-10-01",
            "2026-10-02",
            "2026-10-02",
            min_count=5,
        )
        # 对比侧仅 3 次未达标：不进榜，但 totals 仍含它。
        assert result["most_improved"] == []
        assert result["most_worsened"] == []
        assert result["compare"]["total_keystrokes"] == 3
        assert result["totals_delta"]["total_keystrokes"] == -7

    def test_top_n_truncates_and_ties_break_by_char(self) -> None:
        rows = []
        for char in ("甲", "乙", "丙"):
            rows.append(_row("2026-10-01", char, count=10, errors=4, total_ms=2000.0))
            rows.append(_row("2026-10-02", char, count=10, errors=2, total_ms=2000.0))
        result = build_daily_range_comparison(
            rows,
            "2026-10-01",
            "2026-10-01",
            "2026-10-02",
            "2026-10-02",
            top_n=2,
        )
        # 三字 delta 均为 -20、对比次数相同，按码点升序截断取前 2
        # （丙 U+4E19 < 乙 U+4E59 < 甲 U+7532）。
        assert [e["ch"] for e in result["most_improved"]] == ["丙", "乙"]

    def test_single_side_chars_not_in_change_lists(self) -> None:
        rows = [
            _row("2026-10-01", "的", count=10, errors=5, total_ms=2000.0),
            _row("2026-10-02", "我", count=10, errors=0, total_ms=1000.0),
        ]
        result = build_daily_range_comparison(
            rows, "2026-10-01", "2026-10-01", "2026-10-02", "2026-10-02"
        )
        assert result["most_improved"] == []
        assert result["most_worsened"] == []
        # 但两字的练习量仍反映在 totals 与差值里。
        assert result["base"]["distinct_chars"] == 1
        assert result["compare"]["distinct_chars"] == 1
        assert result["totals_delta"]["total_errors"] == -5

    def test_out_of_range_ignored_and_overlap_allowed(self) -> None:
        rows = [
            _row("2026-10-01", "的", count=10, errors=5, total_ms=2000.0),
            _row("2026-10-02", "的", count=10, errors=1, total_ms=2000.0),
            _row("2026-10-03", "的", count=10, errors=1, total_ms=2000.0),
            _row("2026-10-09", "的", count=10, errors=10, total_ms=2000.0),
        ]
        result = build_daily_range_comparison(
            rows, "2026-10-01", "2026-10-02", "2026-10-02", "2026-10-03"
        )
        # 10-02 共享日计入两侧；10-09 区间外行不计入任何一侧。
        assert result["base"]["total_keystrokes"] == 20
        assert result["compare"]["total_keystrokes"] == 20
        assert result["base"]["total_errors"] == 6
        assert result["compare"]["total_errors"] == 2
        assert result["totals_delta"]["total_errors"] == -4

    def test_invalid_params_raise(self) -> None:
        with pytest.raises(ValueError):
            build_daily_range_comparison(
                [], "2026-10-03", "2026-10-01", "2026-10-05", "2026-10-06"
            )
        with pytest.raises(ValueError):
            build_daily_range_comparison(
                [], "2026-10-01", "2026-10-02", "2026-13-05", "2026-10-06"
            )
        with pytest.raises(ValueError):
            build_daily_range_comparison(
                [],
                "2026-10-01",
                "2026-10-02",
                "2026-10-05",
                "2026-10-06",
                top_n=0,
            )
        with pytest.raises(ValueError):
            build_daily_range_comparison(
                [],
                "2026-10-01",
                "2026-10-02",
                "2026-10-05",
                "2026-10-06",
                min_count=True,
            )


class TestServiceRangeComparison:
    def test_seeded_range_comparison(self, tmp_path: Path) -> None:
        _seed_repo(
            tmp_path,
            "s.db",
            [
                _row("2026-10-01", "的", count=10, errors=5, total_ms=2000.0),
                _row("2026-10-02", "的", count=10, errors=1, total_ms=2000.0),
            ],
        )
        repo = SqliteCharStatsRepository(db_path=str(tmp_path / "s.db"))
        service = CharStatsService(repository=repo)
        result = service.daily_range_comparison(
            "2026-10-01", "2026-10-01", "2026-10-02", "2026-10-02"
        )
        assert result["totals_delta"]["total_errors"] == -4
        assert result["most_improved"][0]["ch"] == "的"
        assert result["most_improved"][0]["deltaErrorRate"] == -40.0

    def test_pending_session_rows_flushed_first(self, tmp_path: Path) -> None:
        from datetime import datetime, timedelta

        today = datetime.now().strftime("%Y-%m-%d")
        yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
        repo = SqliteCharStatsRepository(db_path=str(tmp_path / "s.db"))
        service = CharStatsService(repository=repo)
        service.accumulate("的", 200.0, False)
        assert service._daily_pending, "accumulate 应产生待落库日行"
        result = service.daily_range_comparison(yesterday, yesterday, today, today)
        assert result["compare"]["total_keystrokes"] == 1
        assert result["totals_delta"]["total_keystrokes"] == 1

    def test_no_daily_repo_degrades_to_empty(self) -> None:
        service = CharStatsService(repository=NoopCharStatsRepository())
        result = service.daily_range_comparison(
            "2026-10-01", "2026-10-03", "2026-10-05", "2026-10-06"
        )
        assert result["base"]["total_keystrokes"] == 0
        assert result["compare"]["total_keystrokes"] == 0
        assert result["most_improved"] == []
        assert result["most_worsened"] == []

    def test_invalid_params_raise(self, tmp_path: Path) -> None:
        repo = SqliteCharStatsRepository(db_path=str(tmp_path / "s.db"))
        service = CharStatsService(repository=repo)
        with pytest.raises(ValueError):
            service.daily_range_comparison(
                "2026-10-03", "2026-10-01", "2026-10-05", "2026-10-06"
            )
        with pytest.raises(ValueError):
            service.daily_range_comparison(
                "2026-10-01",
                "2026-10-02",
                "2026-10-05",
                "2026-10-06",
                top_n=0,
            )


class TestCliRangeComparison:
    def _ns(self, tmp_path: Path, db: str, **overrides) -> argparse.Namespace:
        kwargs = {
            "base_start": "2026-10-01",
            "base_end": "2026-10-01",
            "compare_start": "2026-10-02",
            "compare_end": "2026-10-02",
            "db": db,
            "out": None,
            "top_n": 10,
            "min_count": 5,
        }
        kwargs.update(overrides)
        return argparse.Namespace(**kwargs)

    def test_stdout_comparison_and_read_only(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        db = str(tmp_path / "s.db")
        _seed_repo(
            tmp_path,
            "s.db",
            [
                _row("2026-10-01", "的", count=10, errors=5, total_ms=2000.0),
                _row("2026-10-02", "的", count=10, errors=1, total_ms=2000.0),
            ],
        )
        assert cli._cmd_daily_range_comparison(self._ns(tmp_path, db)) == 0
        payload = json.loads(capsys.readouterr().out)
        assert payload["totals_delta"]["total_errors"] == -4
        assert payload["most_improved"][0]["ch"] == "的"
        # 只读：库内行数不变。
        assert _db_rows(db, "2026-10-01", "2026-10-02") == [
            ("2026-10-01", "的", 10),
            ("2026-10-02", "的", 10),
        ]

    def test_invalid_range_returns_2_and_writes_nothing(self, tmp_path: Path) -> None:
        db = str(tmp_path / "s.db")
        _seed_repo(tmp_path, "s.db", [_row("2026-10-01", "的")])
        out = tmp_path / "comparison.json"
        assert (
            cli._cmd_daily_range_comparison(
                self._ns(tmp_path, db, base_start="2026-10-03", out=str(out))
            )
            == 2
        )
        assert not out.exists()
        assert _db_rows(db, "2026-10-01", "2026-10-01") == [("2026-10-01", "的", 10)]

    def test_out_file_and_write_failure(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        db = str(tmp_path / "s.db")
        _seed_repo(tmp_path, "s.db", [_row("2026-10-01", "的")])
        out = tmp_path / "comparison.json"
        assert (
            cli._cmd_daily_range_comparison(self._ns(tmp_path, db, out=str(out))) == 0
        )
        payload = json.loads(out.read_text(encoding="utf-8"))
        assert payload["base"]["total_keystrokes"] == 10
        capsys.readouterr()
        assert (
            cli._cmd_daily_range_comparison(
                self._ns(
                    tmp_path, db, out=str(tmp_path / "no-such-dir" / "comparison.json")
                )
            )
            == 2
        )

    def test_parser_wiring_and_script_contract(self) -> None:
        text = SCRIPT.read_text(encoding="utf-8")
        assert "daily-range-comparison" in text
        assert "_cmd_daily_range_comparison" in text
        assert "build_daily_range_comparison" in text
        parser = cli.build_parser()
        ns = parser.parse_args(
            [
                "daily-range-comparison",
                "--db",
                "x.db",
                "--base-start",
                "2026-10-01",
                "--base-end",
                "2026-10-07",
                "--compare-start",
                "2026-10-08",
                "--compare-end",
                "2026-10-14",
                "--top-n",
                "3",
                "--min-count",
                "2",
            ]
        )
        assert ns.func is cli._cmd_daily_range_comparison
        assert ns.base_start == "2026-10-01" and ns.compare_end == "2026-10-14"
        assert ns.top_n == 3 and ns.min_count == 2
