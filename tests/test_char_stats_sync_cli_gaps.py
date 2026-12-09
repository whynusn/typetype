"""字符统计同步 CLI 剩余盲区目标测试收口（见 ADR-525）。

覆盖 scripts/char_stats_sync.py 在 46 个已加载该脚本的测试文件跑完后
仍缺的分支（实测覆盖率 88%，缺 62 行）：增量导出 stdout、导入/恢复/
按日导入/按日恢复的读文件失败、空快照与空按日载体导入、report 与
daily-ranking 的参数非法与写盘失败、daily 双端/单端区间语义与写盘
失败、_resolve_daily_range 空库单端语义、daily-export stdout、
零计数行合并后 changed_rows 为空、daily-restore 的 replace 守卫、
__main__ 接线。含一处先红后修：空库时单端非法日期被静默接受
（_resolve_daily_range 与 _cmd_daily 的 else 分支在无记录时直接
返回空结果、不校验给定的那一端），修后非法即返回码 2。
不联网、不启动 UI。
"""

import importlib.util
import json
import subprocess
import sys
from datetime import date as _date
from pathlib import Path

import pytest

from src.backend.domain.services.char_daily_transfer import daily_detail_to_dict
from src.backend.domain.services.char_stats_sync import snapshot_to_dict
from src.backend.integration.sqlite_char_stats_repository import (
    SqliteCharStatsRepository,
)
from src.backend.models.entity.char_daily_stat import DailyCharStat
from src.backend.models.entity.char_stat import CharStat

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "char_stats_sync.py"

_spec = importlib.util.spec_from_file_location("char_stats_sync_cli_gaps", SCRIPT)
assert _spec is not None and _spec.loader is not None
cli = importlib.util.module_from_spec(_spec)
sys.modules["char_stats_sync_cli_gaps"] = cli
_spec.loader.exec_module(cli)


def _stat(
    char: str,
    count: int = 10,
    errors: int = 2,
    total_ms: float = 5000.0,
    min_ms: float = 100.0,
    max_ms: float = 900.0,
    last_seen: str = "2026-10-31 20:00:00",
) -> CharStat:
    return CharStat(
        char=char,
        char_count=count,
        error_char_count=errors,
        total_ms=total_ms,
        min_ms=min_ms,
        max_ms=max_ms,
        last_seen=last_seen,
    )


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


def _seed_daily(tmp_path: Path, name: str, rows: list[DailyCharStat]) -> str:
    db = str(tmp_path / name)
    repo = SqliteCharStatsRepository(db_path=db)
    try:
        repo.init_db()
        repo.add_daily_batch(rows)
    finally:
        repo.close()
    return db


def _seed_stats(tmp_path: Path, name: str, stats: list[CharStat]) -> str:
    db = str(tmp_path / name)
    repo = SqliteCharStatsRepository(db_path=db)
    try:
        repo.init_db()
        repo.save_batch(stats)
    finally:
        repo.close()
    return db


def _read_all(db: str) -> list[CharStat]:
    repo = SqliteCharStatsRepository(db_path=db)
    try:
        repo.init_db()
        return repo.get_all()
    finally:
        repo.close()


def _read_daily(db: str, start: str, end: str) -> list[DailyCharStat]:
    repo = SqliteCharStatsRepository(db_path=db)
    try:
        repo.init_db()
        return repo.get_daily_range(start, end)
    finally:
        repo.close()


def _write_json(path: Path, payload: dict) -> None:
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def _stdout_json(capsys) -> dict:
    return json.loads(capsys.readouterr().out)


class TestExportFullStdout:
    def test_full_export_to_stdout_prints_snapshot(self, tmp_path, capsys):
        db = _seed_stats(tmp_path, "a.db", [_stat("的"), _stat("打")])
        assert cli.main(["export", "--db", db]) == 0
        payload = _stdout_json(capsys)
        assert payload["kind"] == "full"
        assert [e["ch"] for e in payload["entries"]] == ["打", "的"]


class TestExportDeltaStdout:
    def test_delta_export_to_stdout_marks_synced(self, tmp_path, capsys):
        db = _seed_stats(tmp_path, "a.db", [_stat("的"), _stat("打")])
        repo = SqliteCharStatsRepository(db_path=db)
        repo.init_db()
        repo.mark_synced(["的"], "2026-10-31 21:00:00")
        repo.close()
        assert cli.main(["export", "--delta", "--db", db]) == 0
        payload = _stdout_json(capsys)
        assert payload["kind"] == "delta"
        assert [e["ch"] for e in payload["entries"]] == ["打"]
        # 缺省推进水位：第二次增量导出为空。
        assert cli.main(["export", "--delta", "--db", db]) == 0
        assert _stdout_json(capsys)["entries"] == []


class TestImportReadFailures:
    def test_import_missing_file_returns_2_and_writes_nothing(self, tmp_path):
        db = _seed_stats(tmp_path, "a.db", [_stat("的")])
        assert (
            cli.main(["import", "--file", str(tmp_path / "missing.json"), "--db", db])
            == 2
        )
        assert [s.char for s in _read_all(db)] == ["的"]

    def test_import_malformed_json_returns_2_and_writes_nothing(self, tmp_path):
        bad = tmp_path / "bad.json"
        bad.write_text("{not json", encoding="utf-8")
        db = str(tmp_path / "a.db")
        assert cli.main(["import", "--file", str(bad), "--db", db]) == 2
        assert _read_all(db) == []

    def test_import_empty_snapshot_returns_0_without_saving(self, tmp_path, capsys):
        snap = tmp_path / "empty.json"
        _write_json(snap, snapshot_to_dict([]))
        db = str(tmp_path / "a.db")
        assert cli.main(["import", "--file", str(snap), "--db", db]) == 0
        report = _stdout_json(capsys)
        assert report == {"imported": 0, "new": 0, "merged": 0, "changed": 0}
        # affected 为空时不调 save_batch：库仍为空。
        assert _read_all(db) == []


class TestRestoreReadFailures:
    def test_restore_missing_file_returns_2(self, tmp_path):
        db = _seed_stats(tmp_path, "a.db", [_stat("的")])
        assert (
            cli.main(["restore", "--file", str(tmp_path / "missing.json"), "--db", db])
            == 2
        )
        assert [s.char for s in _read_all(db)] == ["的"]

    def test_restore_malformed_json_returns_2(self, tmp_path):
        bad = tmp_path / "bad.json"
        bad.write_text("[1, 2]", encoding="utf-8")
        db = str(tmp_path / "a.db")
        assert cli.main(["restore", "--file", str(bad), "--db", db]) == 2
        assert _read_all(db) == []


class TestReportCliErrors:
    def test_report_top_n_zero_returns_2(self, tmp_path):
        db = _seed_stats(tmp_path, "a.db", [_stat("的")])
        assert cli.main(["report", "--db", db, "--top-n", "0"]) == 2
        assert [s.char for s in _read_all(db)] == ["的"]

    def test_report_min_count_zero_returns_2(self, tmp_path):
        db = _seed_stats(tmp_path, "a.db", [_stat("的")])
        assert cli.main(["report", "--db", db, "--min-count", "0"]) == 2

    def test_report_out_write_failure_returns_2(self, tmp_path):
        db = _seed_stats(tmp_path, "a.db", [_stat("的")])
        assert (
            cli.main(
                ["report", "--db", db, "--out", str(tmp_path / "no-dir" / "r.json")]
            )
            == 2
        )
        assert not (tmp_path / "no-dir" / "r.json").exists()
        assert [s.char for s in _read_all(db)] == ["的"]


class TestDailyCli:
    def test_daily_both_ends_window(self, tmp_path, capsys):
        db = _seed_daily(
            tmp_path,
            "a.db",
            [
                _row("2026-10-01", "的"),
                _row("2026-10-02", "打"),
                _row("2026-10-03", "是"),
            ],
        )
        assert (
            cli.main(
                ["daily", "--db", db, "--start", "2026-10-02", "--end", "2026-10-02"]
            )
            == 0
        )
        totals = _stdout_json(capsys)
        assert [(t["day"], t["total_keystrokes"]) for t in totals] == [
            ("2026-10-02", 10)
        ]

    @pytest.mark.parametrize("seed", [True, False])
    def test_daily_both_ends_start_after_end_returns_2(self, tmp_path, seed):
        # 双端齐给时先校验：空库也不得绕过 start > end 的拒绝。
        db = (
            _seed_daily(tmp_path, "a.db", [_row("2026-10-01", "的")])
            if seed
            else str(tmp_path / "a.db")
        )
        assert (
            cli.main(
                ["daily", "--db", db, "--start", "2026-10-03", "--end", "2026-10-01"]
            )
            == 2
        )

    def test_daily_both_ends_bad_date_returns_2(self, tmp_path):
        db = _seed_daily(tmp_path, "a.db", [_row("2026-10-01", "的")])
        assert (
            cli.main(
                ["daily", "--db", db, "--start", "2026-13-01", "--end", "2026-10-02"]
            )
            == 2
        )

    def test_daily_start_only_defaults_end_to_last_day(self, tmp_path, capsys):
        db = _seed_daily(
            tmp_path,
            "a.db",
            [_row("2026-10-01", "的"), _row("2026-10-03", "是")],
        )
        assert cli.main(["daily", "--db", db, "--start", "2026-10-02"]) == 0
        totals = _stdout_json(capsys)
        assert [t["day"] for t in totals] == ["2026-10-03"]

    def test_daily_end_only_defaults_start_to_first_day(self, tmp_path, capsys):
        db = _seed_daily(
            tmp_path,
            "a.db",
            [_row("2026-10-01", "的"), _row("2026-10-03", "是")],
        )
        assert cli.main(["daily", "--db", db, "--end", "2026-10-02"]) == 0
        totals = _stdout_json(capsys)
        assert [t["day"] for t in totals] == ["2026-10-01"]

    def test_daily_start_only_on_empty_db_returns_empty_totals(self, tmp_path, capsys):
        db = str(tmp_path / "a.db")
        assert cli.main(["daily", "--db", db, "--start", "2026-10-01"]) == 0
        assert _stdout_json(capsys) == []

    def test_daily_start_only_bad_date_returns_2(self, tmp_path):
        db = _seed_daily(tmp_path, "a.db", [_row("2026-10-01", "的")])
        assert cli.main(["daily", "--db", db, "--start", "2026-13-01"]) == 2

    def test_daily_start_only_bad_date_on_empty_db_returns_2(self, tmp_path):
        # 先红后修（ADR-525）：空库时单端非法日期曾被静默接受、出空汇总。
        db = str(tmp_path / "a.db")
        assert cli.main(["daily", "--db", db, "--start", "2026-13-01"]) == 2

    def test_daily_out_writes_file(self, tmp_path):
        db = _seed_daily(tmp_path, "a.db", [_row("2026-10-01", "的")])
        out = tmp_path / "daily.json"
        assert cli.main(["daily", "--db", db, "--out", str(out)]) == 0
        totals = json.loads(out.read_text(encoding="utf-8"))
        assert [(t["day"], t["total_keystrokes"]) for t in totals] == [
            ("2026-10-01", 10)
        ]

    def test_daily_out_write_failure_returns_2(self, tmp_path):
        db = _seed_daily(tmp_path, "a.db", [_row("2026-10-01", "的")])
        assert (
            cli.main(
                ["daily", "--db", db, "--out", str(tmp_path / "no-dir" / "d.json")]
            )
            == 2
        )
        assert not (tmp_path / "no-dir" / "d.json").exists()


class TestDailyRankingCliErrors:
    def test_daily_ranking_bad_day_returns_2(self, tmp_path):
        db = _seed_daily(tmp_path, "a.db", [_row("2026-10-01", "的")])
        assert cli.main(["daily-ranking", "--db", db, "--day", "2026-13-40"]) == 2

    def test_daily_ranking_top_n_zero_returns_2(self, tmp_path):
        db = _seed_daily(tmp_path, "a.db", [_row("2026-10-01", "的")])
        assert (
            cli.main(
                ["daily-ranking", "--db", db, "--day", "2026-10-01", "--top-n", "0"]
            )
            == 2
        )

    def test_daily_ranking_min_count_zero_returns_2(self, tmp_path):
        db = _seed_daily(tmp_path, "a.db", [_row("2026-10-01", "的")])
        assert (
            cli.main(
                ["daily-ranking", "--db", db, "--day", "2026-10-01", "--min-count", "0"]
            )
            == 2
        )

    def test_daily_ranking_out_write_failure_returns_2(self, tmp_path):
        db = _seed_daily(tmp_path, "a.db", [_row("2026-10-01", "的")])
        assert (
            cli.main(
                [
                    "daily-ranking",
                    "--db",
                    db,
                    "--day",
                    "2026-10-01",
                    "--out",
                    str(tmp_path / "no-dir" / "r.json"),
                ]
            )
            == 2
        )
        assert not (tmp_path / "no-dir" / "r.json").exists()


class TestResolveDailyRange:
    def test_daily_summary_on_empty_db_uses_today_both_ends(self, tmp_path, capsys):
        db = str(tmp_path / "a.db")
        assert cli.main(["daily-summary", "--db", db]) == 0
        summary = _stdout_json(capsys)
        today = _date.today().isoformat()
        assert summary["start_day"] == today and summary["end_day"] == today
        assert summary["days_in_range"] == 1
        assert summary["days_with_records"] == 0
        assert summary["total_keystrokes"] == 0

    def test_daily_summary_single_bad_start_returns_2(self, tmp_path):
        db = _seed_daily(tmp_path, "a.db", [_row("2026-10-01", "的")])
        assert cli.main(["daily-summary", "--db", db, "--start", "2026-13-01"]) == 2

    def test_daily_summary_single_bad_start_on_empty_db_returns_2(self, tmp_path):
        # 先红后修（ADR-525）：空库时单端非法日期曾被静默接受、出空载体。
        db = str(tmp_path / "a.db")
        assert cli.main(["daily-summary", "--db", db, "--start", "2026-13-01"]) == 2

    def test_daily_export_single_bad_start_returns_2(self, tmp_path):
        db = _seed_daily(tmp_path, "a.db", [_row("2026-10-01", "的")])
        assert cli.main(["daily-export", "--db", db, "--start", "2026-13-01"]) == 2


class TestDailyExportStdout:
    def test_daily_export_to_stdout_prints_carrier(self, tmp_path, capsys):
        db = _seed_daily(tmp_path, "a.db", [_row("2026-10-01", "的")])
        assert cli.main(["daily-export", "--db", db]) == 0
        payload = _stdout_json(capsys)
        assert payload["kind"] == "daily-detail"
        assert [(e["day"], e["ch"]) for e in payload["entries"]] == [
            ("2026-10-01", "的")
        ]


class TestDailyImportGaps:
    def test_daily_import_missing_file_returns_2(self, tmp_path):
        db = _seed_daily(tmp_path, "a.db", [_row("2026-10-01", "的")])
        assert (
            cli.main(
                ["daily-import", "--file", str(tmp_path / "missing.json"), "--db", db]
            )
            == 2
        )
        assert len(_read_daily(db, "2026-10-01", "2026-10-01")) == 1

    def test_daily_import_malformed_json_returns_2(self, tmp_path):
        bad = tmp_path / "bad.json"
        bad.write_text("{not json", encoding="utf-8")
        db = str(tmp_path / "a.db")
        assert cli.main(["daily-import", "--file", str(bad), "--db", db]) == 2
        assert _read_daily(db, "2026-10-01", "2026-10-01") == []

    def test_daily_import_empty_carrier_returns_0(self, tmp_path, capsys):
        carrier = tmp_path / "empty.json"
        _write_json(carrier, daily_detail_to_dict([], "2026-10-01", "2026-10-01"))
        db = str(tmp_path / "a.db")
        assert cli.main(["daily-import", "--file", str(carrier), "--db", db]) == 0
        report = _stdout_json(capsys)
        assert report["imported"] == 0
        assert report["new"] == 0 and report["merged"] == 0 and report["changed"] == 0
        assert report["applied_rows"] == 0
        assert report["changed_rows"] == []
        assert _read_daily(db, "2026-10-01", "2026-10-01") == []

    def test_daily_import_zero_row_merge_leaves_changed_rows_empty(
        self, tmp_path, capsys
    ):
        # 零计数行加法合并后与现行完全相同：changed_rows 不含它，
        # 循环回到下一条（覆盖 776->761 的循环回边）；真实导入
        # 同样不改库值。
        db = _seed_daily(tmp_path, "a.db", [_row("2026-10-01", "的")])
        zero = _row(
            "2026-10-01", "的", count=0, errors=0, total_ms=0.0, min_ms=0.0, max_ms=0.0
        )
        carrier = tmp_path / "zero.json"
        _write_json(carrier, daily_detail_to_dict([zero], "2026-10-01", "2026-10-01"))
        assert (
            cli.main(["daily-import", "--file", str(carrier), "--db", db, "--dry-run"])
            == 0
        )
        preview = _stdout_json(capsys)
        assert preview["merged"] == 1 and preview["changed"] == 0
        assert preview["changed_rows"] == []
        assert cli.main(["daily-import", "--file", str(carrier), "--db", db]) == 0
        report = _stdout_json(capsys)
        assert report["changed_rows"] == []
        assert report["applied_rows"] == 1
        rows = _read_daily(db, "2026-10-01", "2026-10-01")
        assert len(rows) == 1 and rows[0].char_count == 10


class TestDailyRestoreGaps:
    def test_daily_restore_missing_file_returns_2(self, tmp_path):
        db = _seed_daily(tmp_path, "a.db", [_row("2026-10-01", "的")])
        assert (
            cli.main(
                ["daily-restore", "--file", str(tmp_path / "missing.json"), "--db", db]
            )
            == 2
        )
        assert len(_read_daily(db, "2026-10-01", "2026-10-01")) == 1

    def test_daily_restore_replace_failure_returns_2_and_writes_nothing(
        self, tmp_path, monkeypatch
    ):
        # replace_daily_range 的区间守卫是防误传的第二道防线：
        # from_dict 已拦住区间外行，此处用替身触发守卫分支。
        carrier = tmp_path / "c.json"
        _write_json(
            carrier,
            daily_detail_to_dict(
                [_row("2026-10-01", "的")], "2026-10-01", "2026-10-01"
            ),
        )
        db = _seed_daily(tmp_path, "a.db", [_row("2026-10-01", "打")])

        def _raise(self, stats, start_day, end_day):
            raise ValueError("row outside range")

        monkeypatch.setattr(SqliteCharStatsRepository, "replace_daily_range", _raise)
        assert cli.main(["daily-restore", "--file", str(carrier), "--db", db]) == 2
        rows = _read_daily(db, "2026-10-01", "2026-10-01")
        assert [r.char for r in rows] == ["打"]


class TestMainEntry:
    def test_subprocess_help_exits_0(self):
        proc = subprocess.run(
            [sys.executable, str(SCRIPT), "--help"],
            capture_output=True,
            text=True,
            timeout=60,
            encoding="utf-8",
            errors="replace",
        )
        assert proc.returncode == 0
        assert "daily-export" in proc.stdout

    def test_subprocess_no_args_exits_2(self):
        proc = subprocess.run(
            [sys.executable, str(SCRIPT)],
            capture_output=True,
            text=True,
            timeout=60,
            encoding="utf-8",
            errors="replace",
        )
        assert proc.returncode == 2
