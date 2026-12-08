"""Phase 25 完成宣告收口门禁（见 ADR-195）。

审计 Phase 25 的既定范围是否全部落地：Phase 25 只有 part1
（ADR-193：纯领域 build_daily_range_summary + Service
daily_range_summary + CLI daily-summary）与 part2（ADR-194：
Adapter / Bridge / QML 设置页区间汇总卡）。本轮不新增任何统计
口径、载体格式、合并语义与界面组件：收口门禁把 part1 + part2
的不变量锁死为自动化测试——闭区间语义（两端都计、区间外行
不计）、跨日去重字数、覆盖天数与无记录天数、只读不写库不
记账不记回执（重复查询结果一致）、会话内未落库当日行经
flush 计入、无日仓退化为零汇总（仍发 loaded，不是失败）、
空区间零汇总不报错、非法区间零写盘、CLI 缺省区间与 --out
同口径、设置页“删除卡 → 区间汇总卡”顺序与接线完整。
多设备水位同步与 52dazi 官方格式一律不动；不联网、不启动 UI。

编号说明：Phase 25 的 ADR 是连续的——193（part1）、194（part2），
本收口为 195。
"""

import argparse
import importlib.util
import json
import sys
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
from src.backend.presentation.adapters.char_stats_adapter import CharStatsAdapter
from tests.sync_thread_pool import SyncThreadPool

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "char_stats_sync.py"
SECTION = REPO_ROOT / "src/qml/settings/CharStatsSyncSection.qml"
BRIDGE = REPO_ROOT / "src/backend/presentation/bridge.py"
ADAPTER = REPO_ROOT / "src/backend/presentation/adapters/char_stats_adapter.py"
PART1 = REPO_ROOT / "tests" / "test_phase25_part1_daily_summary.py"
PART2 = REPO_ROOT / "tests" / "test_phase25_part2_daily_summary_qml_entry.py"

_spec = importlib.util.spec_from_file_location("char_stats_sync_cli_25c", SCRIPT)
assert _spec is not None and _spec.loader is not None
cli = importlib.util.module_from_spec(_spec)
sys.modules["char_stats_sync_cli_25c"] = cli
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


def _read_adr(number: int) -> str:
    matches = sorted((REPO_ROOT / "docs" / "decisions").glob(f"{number}-*.md"))
    assert len(matches) == 1, f"ADR-{number} 必须恰有一篇"
    return matches[0].read_text(encoding="utf-8")


class TestPhase25Adrs:
    def test_part_adrs_and_closure_adr_exist(self) -> None:
        assert "Phase 25-part1" in _read_adr(193)
        assert "Phase 25-part2" in _read_adr(194)
        closure = _read_adr(195)
        assert "Phase 25-part3" in closure
        # 收口 ADR 明确多设备水位同步与 52dazi 官方格式仍为未做事项。
        assert "多设备水位同步" in closure
        assert "52dazi" in closure

    def test_part_test_files_still_present(self) -> None:
        assert PART1.exists()
        assert PART2.exists()


class TestSummaryChainInvariants:
    def test_closed_interval_distinct_and_coverage(self, tmp_path: Path) -> None:
        _seed_repo(
            tmp_path,
            "s.db",
            [
                _row("2026-10-01", "的", count=10, errors=1, total_ms=2500.0),
                _row("2026-10-02", "的", count=10, errors=1, total_ms=2500.0),
                _row("2026-10-02", "我", count=10, errors=0, total_ms=2000.0),
                _row("2026-10-04", "你", count=10, errors=0, total_ms=1000.0),
            ],
        )
        service = _service(tmp_path, "s.db")
        summary = service.daily_range_summary("2026-10-01", "2026-10-03")
        # 两端都计、区间外行（10-04）不计；同一字跨日只计一次。
        assert summary["start_day"] == "2026-10-01"
        assert summary["end_day"] == "2026-10-03"
        assert summary["total_keystrokes"] == 30
        assert summary["total_errors"] == 2
        assert summary["error_rate"] == 6.7
        assert summary["avg_ms"] == 233.3
        assert summary["distinct_chars"] == 2
        assert summary["days_in_range"] == 3
        assert summary["days_with_records"] == 2
        assert summary["days_without_records"] == 1

    def test_summary_is_read_only_and_repeatable(self, tmp_path: Path) -> None:
        _seed_repo(
            tmp_path,
            "s.db",
            [
                _row("2026-10-01", "的"),
                _row("2026-10-02", "我"),
            ],
        )
        service = _service(tmp_path, "s.db")
        before = _rows(service, "2026-10-01", "2026-10-02")
        first = service.daily_range_summary("2026-10-01", "2026-10-02")
        second = service.daily_range_summary("2026-10-01", "2026-10-02")
        # 只读：重复查询结果一致、库中行数内容不变，不记账不记回执。
        assert first == second
        assert _rows(service, "2026-10-01", "2026-10-02") == before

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

    def test_empty_interval_is_zero_and_invalid_writes_nothing(
        self, tmp_path: Path
    ) -> None:
        _seed_repo(tmp_path, "s.db", [_row("2026-10-01", "的")])
        service = _service(tmp_path, "s.db")
        empty = service.daily_range_summary("2026-10-05", "2026-10-07")
        assert empty["total_keystrokes"] == 0
        assert empty["days_in_range"] == 3
        assert empty["days_without_records"] == 3
        assert empty["error_rate"] == 0.0
        assert empty["avg_ms"] == 0.0
        with pytest.raises(ValueError):
            service.daily_range_summary("2026-10-03", "2026-10-01")
        assert _rows(service, "2026-10-01", "2026-10-01") == [("2026-10-01", "的", 10)]

    def test_no_daily_repo_degrades_to_zero_loaded(self) -> None:
        service = CharStatsService(repository=NoopCharStatsRepository())
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured: dict[str, list] = {"loaded": [], "failed": []}
        adapter.charStatsDailyRangeSummaryLoaded.connect(captured["loaded"].append)
        adapter.charStatsDailyRangeSummaryFailed.connect(captured["failed"].append)
        adapter.loadDailyRangeSummary("2026-10-01", "2026-10-03")
        # 无日仓不是失败：仍发 loaded 零汇总，QML 展示零值。
        assert captured["failed"] == []
        assert len(captured["loaded"]) == 1
        assert captured["loaded"][0]["total_keystrokes"] == 0
        assert captured["loaded"][0]["days_in_range"] == 3
        assert captured["loaded"][0]["days_without_records"] == 3


class TestCliSummaryClosure:
    def test_stdout_and_out_file_agree_and_read_only(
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
        stdout_summary = json.loads(capsys.readouterr().out)
        assert stdout_summary["total_keystrokes"] == 20
        out = str(tmp_path / "summary.json")
        assert (
            cli._cmd_daily_summary(
                argparse.Namespace(
                    start="2026-10-01",
                    end="2026-10-02",
                    db=db,
                    out=out,
                )
            )
            == 0
        )
        assert json.loads(Path(out).read_text(encoding="utf-8")) == stdout_summary
        assert _db_rows(db, "2026-10-01", "2026-10-02") == [
            ("2026-10-01", "的", 10),
            ("2026-10-02", "我", 10),
        ]

    def test_default_range_and_invalid_return_2(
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
        assert _db_rows(db, "2026-10-02", "2026-10-05") == [
            ("2026-10-02", "的", 10),
            ("2026-10-05", "我", 10),
        ]


class TestQmlSummaryLoopWiring:
    def test_summary_card_follows_delete_card_with_read_only_wording(self) -> None:
        text = SECTION.read_text(encoding="utf-8")
        delete_pos = text.index("原子删除起止日期闭区间内的日行")
        summary_pos = text.index('title: qsTr("区间汇总")')
        assert summary_pos > delete_pos
        assert "查看区间汇总" in text
        assert "dailyRangeSummaryStartDayTextField" in text
        assert "dailyRangeSummaryEndDayTextField" in text
        assert "onCharStatsDailyRangeSummaryLoaded" in text
        assert "onCharStatsDailyRangeSummaryFailed" in text
        # 汇总卡只读：不写库、不记账、不记回执，且与 CLI 同口径。
        assert "只读聚合" in text
        assert "daily-summary" in text
        assert "不写库" in text
        assert "不记账" in text
        assert "不记回执" in text

    def test_bridge_and_adapter_wiring(self) -> None:
        bridge = BRIDGE.read_text(encoding="utf-8")
        adapter = ADAPTER.read_text(encoding="utf-8")
        for name in (
            "charStatsDailyRangeSummaryLoaded",
            "charStatsDailyRangeSummaryFailed",
            "loadCharStatsDailyRangeSummary",
        ):
            assert name in bridge, name
        for name in (
            "charStatsDailyRangeSummaryLoaded",
            "charStatsDailyRangeSummaryFailed",
            "loadDailyRangeSummary",
        ):
            assert name in adapter, name
