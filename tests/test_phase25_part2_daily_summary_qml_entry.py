"""按日明细区间汇总设置页入口（Phase 25-part2，见 ADR-194）。

把 CLI daily-summary（ADR-193）接到设置页：Adapter 新增
loadDailyRangeSummary 与 loaded / failed 两路信号，Bridge
转发信号并提供 loadCharStatsDailyRangeSummary 双参槽，
CharStatsSyncSection.qml 在删除卡后新增“区间汇总”卡片
（起止日期框 + 查看按钮 + 汇总展示行 + 状态行）。Service
层方法本身已由 part1 覆盖，本轮只测新增的 Adapter /
Bridge / QML 接线与汇总语义在 QML 入口上的复现：跨日
总量与去重字数、区间外行不计入、会话内未落库当日行经
flush 计入、非法区间零写盘、无日仓退化为零汇总（仍发
loaded，不是失败）、只读不记账不记回执。
不联网、不启动 UI。
"""

from pathlib import Path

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
SECTION = REPO_ROOT / "src/qml/settings/CharStatsSyncSection.qml"
BRIDGE = REPO_ROOT / "src/backend/presentation/bridge.py"
ADAPTER = REPO_ROOT / "src/backend/presentation/adapters/char_stats_adapter.py"
SERVICE = REPO_ROOT / "src/backend/domain/services/char_stats_service.py"
ADR = REPO_ROOT / "docs" / "decisions" / "194-phase25-daily-summary-qml-entry.md"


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


def _capture(adapter: CharStatsAdapter) -> dict[str, list]:
    captured: dict[str, list] = {"loaded": [], "failed": []}
    adapter.charStatsDailyRangeSummaryLoaded.connect(captured["loaded"].append)
    adapter.charStatsDailyRangeSummaryFailed.connect(captured["failed"].append)
    return captured


class TestAdapterSummary:
    def test_no_service_fails(self) -> None:
        adapter = CharStatsAdapter(char_stats_service=None)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.loadDailyRangeSummary("2026-10-01", "2026-10-03")
        assert captured["loaded"] == []
        assert len(captured["failed"]) == 1
        assert "不可用" in captured["failed"][0]

    def test_totals_coverage_distinct_and_outside_rows_ignored(
        self, tmp_path: Path
    ) -> None:
        _seed_repo(
            tmp_path,
            "a.db",
            [
                _row("2026-10-01", "的", count=10, errors=1, total_ms=2500.0),
                _row("2026-10-01", "我", count=20, errors=2, total_ms=4000.0),
                _row("2026-10-03", "的", count=5, errors=0, total_ms=1000.0),
                _row("2026-10-05", "你", count=99, errors=9, total_ms=9000.0),
            ],
        )
        service = _service(tmp_path, "a.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.loadDailyRangeSummary("2026-10-01", "2026-10-03")
        assert captured["failed"] == []
        assert len(captured["loaded"]) == 1
        summary = captured["loaded"][0]
        assert summary["start_day"] == "2026-10-01"
        assert summary["end_day"] == "2026-10-03"
        assert summary["days_in_range"] == 3
        assert summary["days_with_records"] == 2
        assert summary["days_without_records"] == 1
        assert summary["distinct_chars"] == 2  # “的”跨日只计一次
        assert summary["total_keystrokes"] == 35
        assert summary["total_errors"] == 3
        assert summary["error_rate"] == 8.6
        assert summary["avg_ms"] == 214.3
        # 只读：区间外行与区间行都在，库未被改动（日仓返回按字
        # 排序，故排序后比较，不依赖插入顺序）。
        assert sorted(_rows(service, "2026-10-01", "2026-10-05")) == sorted(
            [
                ("2026-10-01", "的", 10),
                ("2026-10-01", "我", 20),
                ("2026-10-03", "的", 5),
                ("2026-10-05", "你", 99),
            ]
        )

    def test_pending_session_rows_flushed_first(self, tmp_path: Path) -> None:
        from datetime import datetime

        today = datetime.now().strftime("%Y-%m-%d")
        repo = SqliteCharStatsRepository(db_path=str(tmp_path / "s.db"))
        service = CharStatsService(repository=repo)
        service.accumulate("的", 200.0, False)
        assert service._daily_pending, "accumulate 应产生待落库日行"
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.loadDailyRangeSummary(today, today)
        assert captured["failed"] == []
        assert captured["loaded"][0]["total_keystrokes"] == 1
        assert captured["loaded"][0]["days_with_records"] == 1

    def test_invalid_interval_fails_without_writing(self, tmp_path: Path) -> None:
        _seed_repo(tmp_path, "a.db", [_row("2026-10-01", "的")])
        service = _service(tmp_path, "a.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.loadDailyRangeSummary("2026-10-02", "2026-10-01")
        adapter.loadDailyRangeSummary("2026-13-01", "2026-10-02")
        assert captured["loaded"] == []
        assert len(captured["failed"]) == 2
        assert _rows(service, "2026-10-01", "2026-10-01") == [("2026-10-01", "的", 10)]

    def test_no_daily_repo_degrades_to_zero_loaded(self) -> None:
        service = CharStatsService(repository=NoopCharStatsRepository())
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.loadDailyRangeSummary("2026-10-01", "2026-10-03")
        # 无日仓不是失败：仍发 loaded 零汇总，QML 展示零值。
        assert captured["failed"] == []
        assert len(captured["loaded"]) == 1
        assert captured["loaded"][0]["total_keystrokes"] == 0
        assert captured["loaded"][0]["days_in_range"] == 3
        assert captured["loaded"][0]["days_without_records"] == 3


class TestStaticWiring:
    def test_qml_card_and_handlers(self) -> None:
        text = SECTION.read_text(encoding="utf-8")
        assert "区间汇总" in text
        assert "查看区间汇总" in text
        assert "loadCharStatsDailyRangeSummary(" in text
        assert "dailyRangeSummaryStartDayTextField" in text
        assert "dailyRangeSummaryEndDayTextField" in text
        assert "onCharStatsDailyRangeSummaryLoaded" in text
        assert "onCharStatsDailyRangeSummaryFailed" in text
        # 汇总卡必须同时说清三点：只读不写库、与 CLI 同口径、
        # 会话内当日行经 flush 计入（不是预览值）。
        assert "只读聚合" in text
        assert "daily-summary" in text
        assert "flush" in text

    def test_bridge_and_adapter_wiring(self) -> None:
        bridge = BRIDGE.read_text(encoding="utf-8")
        adapter = ADAPTER.read_text(encoding="utf-8")
        service = SERVICE.read_text(encoding="utf-8")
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
        assert "daily_range_summary" in service

    def test_adr_exists(self) -> None:
        assert ADR.exists()
        assert "Phase 25-part2" in ADR.read_text(encoding="utf-8")
