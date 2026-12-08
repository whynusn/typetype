"""按日明细导出区间账本（Phase 12-part1，见 ADR-165）。

覆盖：纯区间重叠判定（相交 / 包含 / 相邻不重叠 / 非法日期拒绝）、
账本持久化（记账、重开库仍在、同一指纹只保留首次记录）、
Service 守卫导出（首导记账、重叠默认拒绝且不记账、显式放行
成功且不重复记账、不相交导出新增一行、空导出不记账、非法
日期 ValueError、无账本仓库退化为只读导出不记账）、
CLI daily-export --guarded（重叠拒绝返回码 2 且不写输出文件、
写盘成功后才记账、写盘失败不记账）与 daily-export-ledger
（只读打印账本）。不联网、不启动 UI；QML 入口属后续候选，
本轮不测 QML；账本不是多设备水位同步，本文件不测跨库同步。
"""

import argparse
import importlib.util
import json
import sys
from pathlib import Path

import pytest

from src.backend.domain.services.char_daily_export_ledger import (
    DailyExportLedgerEntry,
    find_overlapping_ranges,
    ranges_overlap,
)
from src.backend.domain.services.char_stats_service import CharStatsService
from src.backend.integration.sqlite_char_stats_repository import (
    SqliteCharStatsRepository,
)
from src.backend.models.entity.char_daily_stat import DailyCharStat

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "char_stats_sync.py"
ADR = REPO_ROOT / "docs" / "decisions" / "165-phase12-daily-export-ledger.md"

_spec = importlib.util.spec_from_file_location("char_stats_sync_cli_12", SCRIPT)
assert _spec is not None and _spec.loader is not None
cli = importlib.util.module_from_spec(_spec)
sys.modules["char_stats_sync_cli_12"] = cli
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


def _service(tmp_path: Path, name: str) -> CharStatsService:
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / name))
    return CharStatsService(repository=repo)


def _seed(tmp_path: Path, name: str, rows: list[DailyCharStat]) -> None:
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / name))
    try:
        repo.init_db()
        repo.add_daily_batch(rows)
    finally:
        repo.close()


def _entry(start: str, end: str, fingerprint: str = "fp") -> DailyExportLedgerEntry:
    return DailyExportLedgerEntry(
        fingerprint=fingerprint,
        start_day=start,
        end_day=end,
        row_count=1,
        exported_at="2026-11-02 00:00:00",
    )


class TestPureOverlap:
    def test_partial_and_contained_overlap(self):
        assert ranges_overlap("2026-10-01", "2026-10-10", "2026-10-05", "2026-10-20")
        assert ranges_overlap("2026-10-01", "2026-10-31", "2026-10-05", "2026-10-06")
        assert ranges_overlap("2026-10-05", "2026-10-05", "2026-10-05", "2026-10-05")

    def test_adjacent_ranges_do_not_overlap(self):
        assert not ranges_overlap(
            "2026-10-01", "2026-10-10", "2026-10-11", "2026-10-20"
        )
        assert not ranges_overlap(
            "2026-10-11", "2026-10-20", "2026-10-01", "2026-10-10"
        )

    def test_invalid_range_rejected(self):
        with pytest.raises(ValueError):
            ranges_overlap("2026-10-10", "2026-10-01", "2026-10-01", "2026-10-31")
        with pytest.raises(ValueError):
            ranges_overlap("2026-13-01", "2026-10-31", "2026-10-01", "2026-10-31")

    def test_find_overlapping_sorted(self):
        entries = [
            _entry("2026-10-20", "2026-10-31", "late"),
            _entry("2026-10-01", "2026-10-10", "early"),
            _entry("2026-11-01", "2026-11-30", "nov"),
        ]
        found = find_overlapping_ranges(entries, "2026-10-05", "2026-10-25")
        assert [e.fingerprint for e in found] == ["early", "late"]


class TestLedgerPersistence:
    def test_record_list_and_reopen(self, tmp_path):
        repo = SqliteCharStatsRepository(db_path=str(tmp_path / "s.db"))
        try:
            repo.init_db()
            assert repo.list_daily_export_ledger() == []
            assert (
                repo.record_daily_export(
                    "fp1", "2026-10-01", "2026-10-10", 3, "2026-11-02 00:00:00"
                )
                is True
            )
            assert (
                repo.record_daily_export(
                    "fp1", "2026-10-01", "2026-10-31", 3, "2026-11-02 01:00:00"
                )
                is False
            )
            rows = repo.list_daily_export_ledger()
            assert len(rows) == 1
            assert rows[0]["end_day"] == "2026-10-10"
        finally:
            repo.close()
        reopened = SqliteCharStatsRepository(db_path=str(tmp_path / "s.db"))
        try:
            reopened.init_db()
            assert len(reopened.list_daily_export_ledger()) == 1
        finally:
            reopened.close()


class _NoLedgerRepo:
    """只有日协议最小方法的旧替身：无账本能力，Service 应退化。"""

    def __init__(self, rows: list[DailyCharStat]):
        self._rows = rows

    def init_db(self) -> None:
        return None

    def get(self, char: str):  # CharStatsService 缓存路径用不到
        return None

    def get_all(self):
        return []

    def get_daily_range(self, start_day: str, end_day: str) -> list[DailyCharStat]:
        return [r for r in self._rows if start_day <= r.day <= end_day]

    def add_daily_batch(self, stats: list[DailyCharStat]) -> None:
        return None

    def save_batch(self, stats) -> None:
        return None

    def get_dirty(self):
        return []


class TestGuardedExport:
    def test_first_export_records_and_overlap_refused(self, tmp_path):
        _seed(tmp_path, "s.db", [_row("2026-10-01", "的"), _row("2026-10-05", "是")])
        service = _service(tmp_path, "s.db")
        first = service.export_daily_detail_guarded("2026-10-01", "2026-10-10")
        assert first["exported"] is True
        assert first["recorded"] is True
        assert first["ledger_supported"] is True
        assert first["overlapping"] == []
        assert len(first["payload"]["entries"]) == 2
        refused = service.export_daily_detail_guarded("2026-10-05", "2026-10-20")
        assert refused["exported"] is False
        assert refused["payload"] is None
        assert refused["recorded"] is False
        assert len(refused["overlapping"]) == 1
        assert refused["overlapping"][0]["start_day"] == "2026-10-01"
        assert len(service.list_daily_export_ledger()["entries"]) == 1

    def test_allow_overlap_succeeds_without_duplicate_row(self, tmp_path):
        _seed(tmp_path, "s.db", [_row("2026-10-01", "的")])
        service = _service(tmp_path, "s.db")
        service.export_daily_detail_guarded("2026-10-01", "2026-10-10")
        again = service.export_daily_detail_guarded(
            "2026-10-01", "2026-10-10", allow_overlap=True
        )
        assert again["exported"] is True
        assert len(again["overlapping"]) == 1
        assert len(service.list_daily_export_ledger()["entries"]) == 1

    def test_disjoint_export_records_second_row(self, tmp_path):
        _seed(
            tmp_path,
            "s.db",
            [_row("2026-10-01", "的"), _row("2026-10-20", "是")],
        )
        service = _service(tmp_path, "s.db")
        service.export_daily_detail_guarded("2026-10-01", "2026-10-10")
        second = service.export_daily_detail_guarded("2026-10-11", "2026-10-31")
        assert second["exported"] is True
        assert second["overlapping"] == []
        assert len(service.list_daily_export_ledger()["entries"]) == 2

    def test_empty_export_not_recorded(self, tmp_path):
        _seed(tmp_path, "s.db", [_row("2026-10-01", "的")])
        service = _service(tmp_path, "s.db")
        empty = service.export_daily_detail_guarded("2026-11-01", "2026-11-30")
        assert empty["exported"] is True
        assert empty["payload"]["entries"] == []
        assert empty["recorded"] is False
        assert service.list_daily_export_ledger()["entries"] == []

    def test_invalid_range_rejected(self, tmp_path):
        service = _service(tmp_path, "s.db")
        with pytest.raises(ValueError):
            service.export_daily_detail_guarded("2026-10-10", "2026-10-01")

    def test_plain_export_stays_read_only(self, tmp_path):
        _seed(tmp_path, "s.db", [_row("2026-10-01", "的")])
        service = _service(tmp_path, "s.db")
        service.export_daily_detail("2026-10-01", "2026-10-31")
        assert service.list_daily_export_ledger()["entries"] == []

    def test_no_ledger_repo_degrades_to_unrecorded_export(self, tmp_path):
        repo = _NoLedgerRepo([_row("2026-10-01", "的")])
        service = CharStatsService(repository=repo)
        result = service.export_daily_detail_guarded("2026-10-01", "2026-10-31")
        assert result["exported"] is True
        assert result["ledger_supported"] is False
        assert result["recorded"] is False
        assert len(result["payload"]["entries"]) == 1
        assert service.list_daily_export_ledger() == {
            "ledger_supported": False,
            "entries": [],
        }


class TestCliGuardedExport:
    def _ns(self, tmp_path, name, out, guarded, allow_overlap, start, end):
        return argparse.Namespace(
            db=str(tmp_path / name),
            out=str(out) if out is not None else None,
            start=start,
            end=end,
            guarded=guarded,
            allow_overlap=allow_overlap,
        )

    def test_cli_guarded_refusal_writes_no_file(self, tmp_path, capsys):
        # 第二区间须含真实行（2026-10-15），否则空导出恒放行；
        # 首导区间 10-01–10-10 与第二区间 10-05–10-20 重叠。
        _seed(tmp_path, "s.db", [_row("2026-10-01", "的"), _row("2026-10-15", "是")])
        out1 = tmp_path / "first.json"
        assert (
            cli._cmd_daily_export(
                self._ns(
                    tmp_path, "s.db", out1, True, False, "2026-10-01", "2026-10-10"
                )
            )
            == 0
        )
        assert out1.exists()
        out2 = tmp_path / "second.json"
        assert (
            cli._cmd_daily_export(
                self._ns(
                    tmp_path, "s.db", out2, True, False, "2026-10-05", "2026-10-20"
                )
            )
            == 2
        )
        assert not out2.exists()

    def test_cli_write_failure_records_nothing(self, tmp_path):
        _seed(tmp_path, "s.db", [_row("2026-10-01", "的")])
        bad_out = tmp_path / "no-such-dir" / "out.json"
        assert (
            cli._cmd_daily_export(
                self._ns(
                    tmp_path, "s.db", bad_out, True, False, "2026-10-01", "2026-10-10"
                )
            )
            == 2
        )
        repo = SqliteCharStatsRepository(db_path=str(tmp_path / "s.db"))
        try:
            repo.init_db()
            assert repo.list_daily_export_ledger() == []
        finally:
            repo.close()

    def test_cli_ledger_lists_recorded_range(self, tmp_path, capsys):
        _seed(tmp_path, "s.db", [_row("2026-10-01", "的")])
        out = tmp_path / "out.json"
        assert (
            cli._cmd_daily_export(
                self._ns(tmp_path, "s.db", out, True, False, "2026-10-01", "2026-10-10")
            )
            == 0
        )
        assert (
            cli._cmd_daily_export_ledger(argparse.Namespace(db=str(tmp_path / "s.db")))
            == 0
        )
        printed = json.loads(capsys.readouterr().out)
        assert len(printed["entries"]) == 1
        assert printed["entries"][0]["start_day"] == "2026-10-01"
        assert printed["entries"][0]["end_day"] == "2026-10-10"


class TestAdrExists:
    def test_adr_165_exists(self):
        assert ADR.exists()
