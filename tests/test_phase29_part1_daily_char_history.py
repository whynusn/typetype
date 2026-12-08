"""按日明细单字历史轨迹（Phase 29-part1，见 ADR-204）。

覆盖：纯领域 build_daily_char_history（逐日连续展开含无记录占位
天、区间总量与首末记录日、同日多行加法聚合、他字与区间外行
不计入、空区间占位轨迹、非法参数 ValueError、输入行不被改动）；
Service daily_char_history（先 flush 会话行、日仓缺失退化为空
轨迹、非法参数 ValueError）；CLI daily-char-history（轨迹 JSON、
只读不改库、非法参数返回码 2 且不写盘、--out 写盘与写失败返回
码 2、解析接线与脚本静态契约）。

边界重申：轨迹是只读聚合，不写库、不记账、不记回执、不推进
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
    build_daily_char_history,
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
ADR = REPO_ROOT / "docs" / "decisions" / "204-phase29-daily-char-history.md"

_spec = importlib.util.spec_from_file_location("char_stats_sync_cli_29", SCRIPT)
assert _spec is not None and _spec.loader is not None
cli = importlib.util.module_from_spec(_spec)
sys.modules["char_stats_sync_cli_29"] = cli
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


class TestPureCharHistory:
    def test_continuous_series_with_gap_days(self) -> None:
        rows = [
            _row("2026-10-01", "的", count=10, errors=5, total_ms=2000.0),
            _row("2026-10-03", "的", count=10, errors=1, total_ms=3000.0),
        ]
        result = build_daily_char_history(rows, "的", "2026-10-01", "2026-10-03")
        assert result["char"] == "的"
        assert result["days_in_range"] == 3
        assert result["days_with_records"] == 2
        assert result["days_without_records"] == 1
        assert result["first_record_day"] == "2026-10-01"
        assert result["last_record_day"] == "2026-10-03"
        assert result["totals"] == {
            "total_keystrokes": 20,
            "total_errors": 6,
            "error_rate": 30.0,
            "avg_ms": 250.0,
            "total_ms": 5000.0,
        }
        series = result["series"]
        assert [entry["day"] for entry in series] == [
            "2026-10-01",
            "2026-10-02",
            "2026-10-03",
        ]
        assert series[0]["charCount"] == 10
        assert series[0]["errorRate"] == 50.0
        assert series[0]["hasRecord"] is True
        # 无记录天占位：不断档，且与“练了但全对”可区分。
        assert series[1] == {
            "day": "2026-10-02",
            "charCount": 0,
            "errorCharCount": 0,
            "errorRate": 0.0,
            "avgMs": 0.0,
            "minMs": 0.0,
            "maxMs": 0.0,
            "totalMs": 0.0,
            "hasRecord": False,
        }
        assert series[2]["errorRate"] == 10.0
        assert series[2]["avgMs"] == 300.0

    def test_other_chars_out_of_range_and_same_day_sum(self) -> None:
        rows = [
            _row("2026-10-01", "的", count=4, errors=1, total_ms=800.0),
            _row(
                "2026-10-01",
                "的",
                count=6,
                errors=1,
                total_ms=1200.0,
                min_ms=0.0,
                max_ms=400.0,
            ),
            _row("2026-10-01", "我", count=100, errors=100, total_ms=10000.0),
            _row("2026-09-30", "的", count=100, errors=100, total_ms=10000.0),
            _row("2026-10-02", "的", count=100, errors=100, total_ms=10000.0),
        ]
        result = build_daily_char_history(rows, "的", "2026-10-01", "2026-10-01")
        assert result["totals"]["total_keystrokes"] == 10
        assert result["totals"]["total_errors"] == 2
        assert result["totals"]["error_rate"] == 20.0
        assert result["totals"]["avg_ms"] == 200.0
        entry = result["series"][0]
        assert entry["charCount"] == 10
        # min 按“忽略 0 取最小”合并：0 不把 min 拉成 0。
        assert entry["minMs"] == 200.0
        assert entry["maxMs"] == 400.0

    def test_empty_range_is_placeholder_series(self) -> None:
        result = build_daily_char_history([], "的", "2026-10-01", "2026-10-03")
        assert result["totals"] == {
            "total_keystrokes": 0,
            "total_errors": 0,
            "error_rate": 0.0,
            "avg_ms": 0.0,
            "total_ms": 0.0,
        }
        assert result["first_record_day"] is None
        assert result["last_record_day"] is None
        assert len(result["series"]) == 3
        assert all(entry["hasRecord"] is False for entry in result["series"])

    def test_invalid_params_raise_and_input_untouched(self) -> None:
        rows = [_row("2026-10-01", "的")]
        with pytest.raises(ValueError):
            build_daily_char_history(rows, "", "2026-10-01", "2026-10-02")
        with pytest.raises(ValueError):
            build_daily_char_history(rows, "的我", "2026-10-01", "2026-10-02")
        with pytest.raises(ValueError):
            build_daily_char_history(rows, "的", "2026-10-02", "2026-10-01")
        with pytest.raises(ValueError):
            build_daily_char_history(rows, "的", "10-01", "2026-10-02")
        assert rows[0].char_count == 10
        assert rows[0].error_char_count == 1


class TestServiceCharHistory:
    def test_seeded_history(self, tmp_path: Path) -> None:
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
        result = service.daily_char_history("的", "2026-10-01", "2026-10-02")
        assert result["totals"]["total_keystrokes"] == 20
        assert result["series"][0]["errorRate"] == 50.0
        assert result["series"][1]["errorRate"] == 10.0

    def test_pending_session_rows_flushed_first(self, tmp_path: Path) -> None:
        from datetime import datetime, timedelta

        today = datetime.now().strftime("%Y-%m-%d")
        yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
        repo = SqliteCharStatsRepository(db_path=str(tmp_path / "s.db"))
        service = CharStatsService(repository=repo)
        service.accumulate("的", 200.0, False)
        assert service._daily_pending, "accumulate 应产生待落库日行"
        result = service.daily_char_history("的", yesterday, today)
        assert result["totals"]["total_keystrokes"] == 1
        assert result["series"][-1]["charCount"] == 1
        assert result["series"][-1]["hasRecord"] is True

    def test_no_daily_repo_degrades_to_placeholder(self) -> None:
        service = CharStatsService(repository=NoopCharStatsRepository())
        result = service.daily_char_history("的", "2026-10-01", "2026-10-02")
        assert result["totals"]["total_keystrokes"] == 0
        assert len(result["series"]) == 2
        assert all(entry["hasRecord"] is False for entry in result["series"])

    def test_invalid_params_raise(self, tmp_path: Path) -> None:
        repo = SqliteCharStatsRepository(db_path=str(tmp_path / "s.db"))
        service = CharStatsService(repository=repo)
        with pytest.raises(ValueError):
            service.daily_char_history("的我", "2026-10-01", "2026-10-02")
        with pytest.raises(ValueError):
            service.daily_char_history("的", "2026-10-02", "2026-10-01")


class TestCliCharHistory:
    def _ns(self, tmp_path: Path, db: str, **overrides) -> argparse.Namespace:
        kwargs = {
            "char": "的",
            "start": "2026-10-01",
            "end": "2026-10-02",
            "db": db,
            "out": None,
        }
        kwargs.update(overrides)
        return argparse.Namespace(**kwargs)

    def test_stdout_history_and_read_only(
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
        assert cli._cmd_daily_char_history(self._ns(tmp_path, db)) == 0
        payload = json.loads(capsys.readouterr().out)
        assert payload["char"] == "的"
        assert payload["totals"]["total_keystrokes"] == 20
        assert payload["series"][0]["errorRate"] == 50.0
        # 只读：库内行数不变。
        assert _db_rows(db, "2026-10-01", "2026-10-02") == [
            ("2026-10-01", "的", 10),
            ("2026-10-02", "的", 10),
        ]

    def test_invalid_params_return_2_and_write_nothing(self, tmp_path: Path) -> None:
        db = str(tmp_path / "s.db")
        _seed_repo(tmp_path, "s.db", [_row("2026-10-01", "的")])
        out = tmp_path / "history.json"
        assert (
            cli._cmd_daily_char_history(
                self._ns(tmp_path, db, char="的我", out=str(out))
            )
            == 2
        )
        assert not out.exists()
        assert (
            cli._cmd_daily_char_history(
                self._ns(tmp_path, db, start="2026-10-03", out=str(out))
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
        out = tmp_path / "history.json"
        assert cli._cmd_daily_char_history(self._ns(tmp_path, db, out=str(out))) == 0
        payload = json.loads(out.read_text(encoding="utf-8"))
        assert payload["totals"]["total_keystrokes"] == 10
        capsys.readouterr()
        assert (
            cli._cmd_daily_char_history(
                self._ns(
                    tmp_path, db, out=str(tmp_path / "no-such-dir" / "history.json")
                )
            )
            == 2
        )

    def test_parser_wiring_and_script_contract(self) -> None:
        text = SCRIPT.read_text(encoding="utf-8")
        assert "daily-char-history" in text
        assert "_cmd_daily_char_history" in text
        assert "build_daily_char_history" in text
        parser = cli.build_parser()
        ns = parser.parse_args(
            [
                "daily-char-history",
                "--db",
                "x.db",
                "--char",
                "的",
                "--start",
                "2026-10-01",
                "--end",
                "2026-10-07",
            ]
        )
        assert ns.func is cli._cmd_daily_char_history
        assert ns.char == "的" and ns.start == "2026-10-01"
        assert ns.end == "2026-10-07"
