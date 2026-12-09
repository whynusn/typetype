"""Phase 9-part1：日粒度字符统计记录（见 ADR-153）。

端到端链路：实体累积语义 → 仓库加法合并 → Service 跟随 flush
落库 → 纯领域按天汇总 → CLI daily 子命令。快照 / 恢复 / 水位
一律不动：日表不进快照，恢复整表替换不碰日表。
"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from src.backend.domain.services.char_daily_report import (
    build_daily_totals,
    check_day_range,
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


def _repo():
    path = tempfile.mktemp(suffix=".db")
    repo = SqliteCharStatsRepository(db_path=path)
    repo.init_db()
    return repo


def _daily(day, ch, count, errors, total_ms, min_ms=100.0, max_ms=900.0):
    return DailyCharStat(
        day=day,
        char=ch,
        char_count=count,
        error_char_count=errors,
        total_ms=float(total_ms),
        min_ms=min_ms,
        max_ms=max_ms,
    )


class TestDailyCharStat:
    def test_accumulate_matches_cumulative_semantics(self):
        stat = DailyCharStat(day="2026-11-01", char="的")
        stat.accumulate(120.0, False)
        stat.accumulate(80.0, True)  # 错误：+500ms 罚时，min 不更新
        assert stat.char_count == 2
        assert stat.error_char_count == 1
        assert stat.total_ms == 120.0 + 80.0 + 500.0
        assert stat.min_ms == 120.0
        # max 取单次击键耗时（不含罚时）：120 > 80，故仍为 120。
        assert stat.max_ms == 120.0

    def test_add_is_additive_not_max(self):
        a = _daily("2026-11-01", "的", 3, 1, 1000, min_ms=100.0, max_ms=400.0)
        b = _daily("2026-11-01", "的", 2, 0, 500, min_ms=90.0, max_ms=300.0)
        a.add(b)
        assert a.char_count == 5
        assert a.error_char_count == 1
        assert a.total_ms == 1500.0
        assert a.min_ms == 90.0
        assert a.max_ms == 400.0

    def test_add_rejects_different_key(self):
        a = _daily("2026-11-01", "的", 1, 0, 100)
        with pytest.raises(ValueError):
            a.add(_daily("2026-11-02", "的", 1, 0, 100))
        with pytest.raises(ValueError):
            a.add(_daily("2026-11-01", "是", 1, 0, 100))

    def test_invalid_day_rejected(self):
        with pytest.raises(ValueError):
            DailyCharStat(day="2026-11-1", char="的")
        with pytest.raises(ValueError):
            DailyCharStat(day="20261101", char="的")


class TestSqliteDailyTable:
    def test_init_db_creates_daily_table(self):
        import sqlite3

        path = tempfile.mktemp(suffix=".db")
        repo = SqliteCharStatsRepository(db_path=path)
        repo.init_db()
        with sqlite3.connect(path) as conn:
            row = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' "
                "AND name='char_daily_stats'"
            ).fetchone()
        assert row is not None

    def test_add_daily_batch_sums_across_flushes(self):
        repo = _repo()
        repo.add_daily_batch([_daily("2026-11-01", "的", 3, 1, 1000)])
        repo.add_daily_batch(
            [_daily("2026-11-01", "的", 2, 0, 500, min_ms=90.0, max_ms=300.0)]
        )
        rows = repo.get_daily_range("2026-11-01", "2026-11-01")
        assert len(rows) == 1
        assert rows[0].char_count == 5
        assert rows[0].error_char_count == 1
        assert rows[0].total_ms == 1500.0
        assert rows[0].min_ms == 90.0
        assert rows[0].max_ms == 900.0

    def test_daily_rows_isolated_by_day(self):
        repo = _repo()
        repo.add_daily_batch(
            [
                _daily("2026-11-01", "的", 3, 0, 300),
                _daily("2026-11-02", "的", 7, 0, 700),
            ]
        )
        rows = repo.get_daily_range("2026-11-01", "2026-11-01")
        assert len(rows) == 1 and rows[0].char_count == 3
        rows = repo.get_daily_range("2026-11-01", "2026-11-02")
        assert [(r.day, r.char_count) for r in rows] == [
            ("2026-11-01", 3),
            ("2026-11-02", 7),
        ]

    def test_get_daily_range_empty_and_reversed(self):
        repo = _repo()
        assert repo.get_daily_range("2026-11-01", "2026-11-02") == []
        repo.add_daily_batch([_daily("2026-11-01", "的", 1, 0, 100)])
        assert repo.get_daily_range("2026-11-02", "2026-11-01") == []

    def test_add_daily_batch_empty_is_noop(self):
        repo = _repo()
        repo.add_daily_batch([])
        assert repo.get_daily_range("2026-11-01", "2026-11-02") == []

    def test_min_zero_means_no_correct_keystroke(self):
        repo = _repo()
        # 全是错误击键：min 保持 0，不被 0 污染后续正确击键的 min。
        repo.add_daily_batch([_daily("2026-11-01", "的", 2, 2, 1200, min_ms=0.0)])
        repo.add_daily_batch([_daily("2026-11-01", "的", 1, 0, 80, min_ms=80.0)])
        rows = repo.get_daily_range("2026-11-01", "2026-11-01")
        assert rows[0].min_ms == 80.0
        assert rows[0].char_count == 3


class TestDailyReport:
    def test_build_daily_totals_groups_by_day_sorted(self):
        rows = [
            _daily("2026-11-02", "是", 10, 2, 5000),
            _daily("2026-11-01", "的", 100, 5, 30000),
            _daily("2026-11-01", "是", 20, 10, 10000),
        ]
        totals = build_daily_totals(rows)
        assert [t["day"] for t in totals] == ["2026-11-01", "2026-11-02"]
        day1 = totals[0]
        assert day1["distinct_chars"] == 2
        assert day1["total_keystrokes"] == 120
        assert day1["total_errors"] == 15
        assert day1["error_rate"] == 12.5
        assert day1["avg_ms"] == 333.3
        assert totals[1]["total_keystrokes"] == 10

    def test_build_daily_totals_empty(self):
        assert build_daily_totals([]) == []

    def test_check_day_range_rejects(self):
        with pytest.raises(ValueError):
            check_day_range("2026-13-01", "2026-11-02")
        with pytest.raises(ValueError):
            check_day_range("2026-11-02", "2026-11-01")


class TestServiceDailyRecording:
    def test_accumulate_and_flush_writes_today_row(self):
        from datetime import datetime

        repo = _repo()
        service = CharStatsService(repository=repo)
        service.accumulate("的", 120.0, False)
        service.accumulate("的", 80.0, True)
        service.accumulate("是", 200.0, False)
        service.flush()
        today = datetime.now().strftime("%Y-%m-%d")
        rows = repo.get_daily_range(today, today)
        by_char = {r.char: r for r in rows}
        assert by_char["的"].char_count == 2
        assert by_char["的"].error_char_count == 1
        assert by_char["的"].total_ms == 120.0 + 80.0 + 500.0
        assert by_char["是"].char_count == 1
        # 累计表同样落库：日记录不替代累计记录。
        assert repo.get("的").char_count == 2

    def test_second_flush_does_not_double_count(self):
        from datetime import datetime

        repo = _repo()
        service = CharStatsService(repository=repo)
        service.accumulate("的", 100.0, False)
        service.flush()
        service.flush()
        today = datetime.now().strftime("%Y-%m-%d")
        rows = repo.get_daily_range(today, today)
        assert len(rows) == 1 and rows[0].char_count == 1
        service.accumulate("的", 100.0, False)
        service.flush()
        rows = repo.get_daily_range(today, today)
        assert rows[0].char_count == 2

    def test_daily_totals_includes_unflushed_keystrokes(self):
        from datetime import datetime

        repo = _repo()
        service = CharStatsService(repository=repo)
        service.accumulate("的", 100.0, False)
        today = datetime.now().strftime("%Y-%m-%d")
        totals = service.daily_totals(today, today)
        assert len(totals) == 1
        assert totals[0]["day"] == today
        assert totals[0]["total_keystrokes"] == 1
        # daily_totals 已 flush：再读库同一天仍为 1 次，不 double-count。
        assert repo.get_daily_range(today, today)[0].char_count == 1

    def test_daily_totals_rejects_bad_range(self):
        service = CharStatsService(repository=_repo())
        with pytest.raises(ValueError):
            service.daily_totals("2026-11-02", "2026-11-01")

    def test_service_without_daily_repo_degrades_silently(self):
        service = CharStatsService(repository=NoopCharStatsRepository())
        service.accumulate("的", 100.0, False)
        service.flush()
        assert service.daily_totals("2026-11-01", "2026-11-02") == []

    def test_legacy_repo_without_daily_methods_degrades_silently(self):
        """旧测试替身（无日方法）不得让 Service 崩溃：日记录关闭即可。"""

        class LegacyRepo:
            def init_db(self):
                pass

            def get(self, char):
                return None

            def get_batch(self, chars):
                return []

            def get_chars_by_sort(self, *args, **kwargs):
                return []

            def get_weakest_chars(self, n):
                return []

            def save(self, stat):
                pass

            def save_batch(self, stats):
                pass

            def get_all(self):
                return []

            def get_dirty(self):
                return []

            def mark_synced(self, chars, synced_at):
                pass

            def replace_all(self, stats):
                pass

        service = CharStatsService(repository=LegacyRepo())
        service.accumulate("的", 100.0, False)
        service.flush()
        assert service.daily_totals("2026-11-01", "2026-11-02") == []

    def test_snapshot_and_restore_leave_daily_table_alone(self):
        from datetime import datetime

        repo = _repo()
        service = CharStatsService(repository=repo)
        service.accumulate("的", 100.0, False)
        service.flush()
        today = datetime.now().strftime("%Y-%m-%d")
        snapshot = service.export_snapshot()
        assert "entries" in snapshot
        # 恢复整表替换累计表：日表不受影响。
        service.restore_snapshot(snapshot)
        rows = repo.get_daily_range(today, today)
        assert len(rows) == 1 and rows[0].char_count == 1
        # 快照本身不含日字段：日粒度不是同步载体。
        assert all("day" not in entry for entry in snapshot["entries"])


class TestDailyCli:
    def _run(self, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            capture_output=True,
            text=True,
            timeout=60,
            encoding="utf-8",
            errors="replace",
        )

    def test_daily_cli_reports_range(self, tmp_path):
        db = str(tmp_path / "c.db")
        repo = SqliteCharStatsRepository(db_path=db)
        repo.init_db()
        repo.add_daily_batch(
            [
                _daily("2026-11-01", "的", 100, 5, 30000),
                _daily("2026-11-01", "是", 20, 10, 10000),
                _daily("2026-11-02", "的", 10, 0, 2000),
            ]
        )
        repo.close()
        proc = self._run(
            "daily", "--db", db, "--start", "2026-11-01", "--end", "2026-11-02"
        )
        assert proc.returncode == 0, proc.stderr
        data = json.loads(proc.stdout)
        assert [d["day"] for d in data] == ["2026-11-01", "2026-11-02"]
        assert data[0]["total_keystrokes"] == 120
        assert data[0]["total_errors"] == 15

    def test_daily_cli_rejects_bad_dates(self, tmp_path):
        db = str(tmp_path / "c.db")
        proc = self._run(
            "daily", "--db", db, "--start", "2026-11-02", "--end", "2026-11-01"
        )
        assert proc.returncode == 2

    def test_daily_cli_empty_db_outputs_empty_list(self, tmp_path):
        db = str(tmp_path / "c.db")
        proc = self._run("daily", "--db", db)
        assert proc.returncode == 0, proc.stderr
        assert json.loads(proc.stdout) == []
