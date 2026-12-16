"""按日明细单字历史轨迹设置页入口（Phase 29-part2，见 ADR-205）。

把 CLI daily-char-history（ADR-204）接到设置页：Adapter 新增
loadDailyCharHistory / exportDailyCharHistory 与 loaded /
failed / exported / exportFailed 四路信号，Bridge 转发信号并提供
loadCharStatsDailyCharHistory 槽与导出对话框 / 直写槽，
CharStatsSyncSection.qml 在区间对比卡后新增“单字历史轨迹”卡片
（单字输入框 + 起止日期框 + 查看 / 导出按钮 + 区间汇总行与逐日
文本明细展示区）。
Service 层方法本身已由 part1 覆盖，本轮只测新增的 Adapter /
Bridge / QML 接线与轨迹语义在 QML 入口上的复现：同日多行加法
聚合、按自然日历逐日展开含无记录占位天、区间外行与其他字行
不计入、区间聚合不受 min_count 门槛影响、会话内未落库当日行
经 flush 计入、非法参数零写盘、无日仓退化为空轨迹（仍发
loaded / 仍导出成功，不是失败）、导出时重新聚合、导出失败
不复用查看侧信号、只读不记账不记回执。
展示区有意不画折线图：ADR-204 有意未定的占位天画法（断点
还是零点）一日不定，折线一日不画——文本明细里无记录天明示
“无记录”，与“练了但全对 / 全错”可区分。
不联网、不启动 UI。
"""

import json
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
ADR = REPO_ROOT / "docs" / "decisions" / "205-phase29-daily-char-history-qml-entry.md"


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


def _capture(adapter: CharStatsAdapter) -> dict[str, list]:
    captured: dict[str, list] = {
        "loaded": [],
        "failed": [],
        "exported": [],
        "export_failed": [],
    }
    adapter.charStatsDailyCharHistoryLoaded.connect(captured["loaded"].append)
    adapter.charStatsDailyCharHistoryFailed.connect(captured["failed"].append)
    adapter.charStatsDailyCharHistoryExported.connect(captured["exported"].append)
    adapter.charStatsDailyCharHistoryExportFailed.connect(
        captured["export_failed"].append
    )
    return captured


_SEED = [
    _row("2026-10-01", "的", count=10, errors=5, total_ms=2000.0),
    _row("2026-10-01", "的", count=5, errors=0, total_ms=500.0),
    _row("2026-10-01", "我", count=10, errors=0, total_ms=1000.0),
    _row("2026-10-02", "的", count=10, errors=1, total_ms=2000.0),
    _row("2026-10-05", "的", count=99, errors=9, total_ms=9000.0),
]


class TestAdapterHistory:
    def test_no_service_fails(self, tmp_path: Path) -> None:
        adapter = CharStatsAdapter(char_stats_service=None)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.loadDailyCharHistory("的", "2026-10-01", "2026-10-03")
        adapter.exportDailyCharHistory(
            "的", "2026-10-01", "2026-10-03", str(tmp_path / "x.json")
        )
        assert captured["loaded"] == []
        assert captured["exported"] == []
        assert len(captured["failed"]) == 1
        assert len(captured["export_failed"]) == 1

    def test_calendar_expansion_placeholders_and_totals(self, tmp_path: Path) -> None:
        _seed_repo(tmp_path, "a.db", _SEED)
        service = _service(tmp_path, "a.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.loadDailyCharHistory("的", "2026-10-01", "2026-10-03")
        assert captured["failed"] == []
        assert len(captured["loaded"]) == 1
        history = captured["loaded"][0]
        assert history["char"] == "的"
        assert history["start_day"] == "2026-10-01"
        assert history["end_day"] == "2026-10-03"
        assert history["days_in_range"] == 3
        assert history["days_with_records"] == 2
        assert history["days_without_records"] == 1
        assert history["first_record_day"] == "2026-10-01"
        assert history["last_record_day"] == "2026-10-02"
        series = history["series"]
        assert [d["day"] for d in series] == [
            "2026-10-01",
            "2026-10-02",
            "2026-10-03",
        ]
        # 同日两行加法聚合：10-01 为 15 次 / 5 错。
        assert series[0]["charCount"] == 15
        assert series[0]["errorCharCount"] == 5
        assert series[0]["errorRate"] == 33.3
        assert series[0]["hasRecord"] is True
        assert series[1]["charCount"] == 10
        assert series[1]["hasRecord"] is True
        # 无记录天占位不断档，且与有记录天可区分。
        assert series[2] == {
            "day": "2026-10-03",
            "charCount": 0,
            "errorCharCount": 0,
            "errorRate": 0.0,
            "avgMs": 0.0,
            "minMs": 0.0,
            "maxMs": 0.0,
            "totalMs": 0.0,
            "hasRecord": False,
        }
        totals = history["totals"]
        assert totals["total_keystrokes"] == 25
        assert totals["total_errors"] == 6
        assert totals["error_rate"] == 24.0

    def test_other_chars_and_out_of_range_excluded(self, tmp_path: Path) -> None:
        _seed_repo(tmp_path, "a.db", _SEED)
        service = _service(tmp_path, "a.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        # 10-05 的 99 次在区间外、10-01 的“我”非目标字，均不计入。
        adapter.loadDailyCharHistory("的", "2026-10-01", "2026-10-02")
        history = captured["loaded"][0]
        assert history["totals"]["total_keystrokes"] == 25
        assert history["days_with_records"] == 2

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
        adapter.loadDailyCharHistory("的", today, today)
        assert captured["failed"] == []
        assert captured["loaded"][0]["totals"]["total_keystrokes"] == 1
        assert captured["loaded"][0]["series"][0]["hasRecord"] is True

    def test_invalid_params_fail_without_writing(self, tmp_path: Path) -> None:
        _seed_repo(tmp_path, "a.db", _SEED)
        service = _service(tmp_path, "a.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.loadDailyCharHistory("的我", "2026-10-01", "2026-10-03")
        adapter.loadDailyCharHistory("", "2026-10-01", "2026-10-03")
        adapter.loadDailyCharHistory("的", "2026-10-03", "2026-10-01")
        adapter.loadDailyCharHistory("的", "2026-13-01", "2026-10-03")
        adapter.exportDailyCharHistory(
            "的", "2026-10-03", "2026-10-01", str(tmp_path / "bad.json")
        )
        assert captured["loaded"] == []
        assert captured["exported"] == []
        assert len(captured["failed"]) == 4
        assert len(captured["export_failed"]) == 1
        assert not (tmp_path / "bad.json").exists()

    def test_no_daily_repo_degrades_to_empty_history(self) -> None:
        service = CharStatsService(repository=NoopCharStatsRepository())
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.loadDailyCharHistory("的", "2026-10-01", "2026-10-03")
        # 无日仓不是失败：仍发 loaded 空轨迹，QML 展示占位轨迹。
        assert captured["failed"] == []
        assert len(captured["loaded"]) == 1
        history = captured["loaded"][0]
        assert history["totals"]["total_keystrokes"] == 0
        assert history["totals"]["total_errors"] == 0
        assert history["first_record_day"] is None
        assert history["last_record_day"] is None
        assert len(history["series"]) == 3
        assert all(d["hasRecord"] is False for d in history["series"])


class TestAdapterExport:
    def test_export_reaggregates_and_matches_cli_shape(self, tmp_path: Path) -> None:
        _seed_repo(tmp_path, "a.db", _SEED)
        service = _service(tmp_path, "a.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        out = tmp_path / "char-history.json"
        adapter.exportDailyCharHistory("的", "2026-10-01", "2026-10-03", str(out))
        assert captured["export_failed"] == []
        assert len(captured["exported"]) == 1
        exported = captured["exported"][0]
        assert exported["path"] == str(out)
        assert exported["char"] == "的"
        assert exported["start_day"] == "2026-10-01"
        assert exported["end_day"] == "2026-10-03"
        assert exported["days_in_range"] == 3
        assert exported["days_with_records"] == 2
        assert exported["total_keystrokes"] == 25
        payload = json.loads(out.read_text(encoding="utf-8"))
        # 导出文件即完整轨迹 dict，与 Service 同源（CLI --out 同款）。
        assert payload == service.daily_char_history("的", "2026-10-01", "2026-10-03")

    def test_export_empty_history_succeeds(self, tmp_path: Path) -> None:
        service = CharStatsService(repository=NoopCharStatsRepository())
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        out = tmp_path / "empty-history.json"
        adapter.exportDailyCharHistory("的", "2026-10-01", "2026-10-02", str(out))
        assert captured["export_failed"] == []
        assert len(captured["exported"]) == 1
        payload = json.loads(out.read_text(encoding="utf-8"))
        assert payload["totals"]["total_keystrokes"] == 0
        assert all(d["hasRecord"] is False for d in payload["series"])

    def test_export_write_failure_fails_without_exported(self, tmp_path: Path) -> None:
        _seed_repo(tmp_path, "a.db", _SEED)
        service = _service(tmp_path, "a.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.exportDailyCharHistory(
            "的", "2026-10-01", "2026-10-03", str(tmp_path / "nope" / "x.json")
        )
        assert captured["exported"] == []
        assert captured["failed"] == []
        assert len(captured["export_failed"]) == 1


class TestStaticWiring:
    def test_qml_card_and_handlers(self) -> None:
        qml = SECTION.read_text(encoding="utf-8")
        assert "单字历史轨迹" in qml
        assert "dailyCharHistoryCharTextField" in qml
        assert "dailyCharHistoryStartDayTextField" in qml
        assert "dailyCharHistoryEndDayTextField" in qml
        assert "loadCharStatsDailyCharHistory" in qml
        assert "exportCharStatsDailyCharHistory" in qml
        assert "onCharStatsDailyCharHistoryLoaded" in qml
        assert "onCharStatsDailyCharHistoryFailed" in qml
        assert "onCharStatsDailyCharHistoryExported" in qml
        assert "onCharStatsDailyCharHistoryExportFailed" in qml
        assert "_formatDailyCharHistorySeries" in qml
        assert "dailyCharHistoryTotalsText" in qml
        assert "dailyCharHistorySeriesText" in qml
        assert "dailyCharHistoryLoaded" in qml
        # 单字输入框只作输入便利：最大长度 1，校验仍在 Service 侧。
        assert "maximumLength: 1" in qml
        # 展示区为逐日文本明细，不画折线图：本卡不新增图实例。
        assert (
            "DailyTrendChart"
            not in qml.split("单字历史轨迹")[1].split("导出区间账本")[0]
        )

    def test_bridge_and_adapter_wiring(self) -> None:
        bridge = BRIDGE.read_text(encoding="utf-8")
        adapter = ADAPTER.read_text(encoding="utf-8")
        service = SERVICE.read_text(encoding="utf-8")
        assert "loadCharStatsDailyCharHistory" in bridge
        assert "exportCharStatsDailyCharHistory" in bridge
        assert "exportCharStatsDailyCharHistoryTo" in bridge
        assert "charStatsDailyCharHistoryLoaded" in bridge
        assert "charStatsDailyCharHistoryExportFailed" in bridge
        assert "loadDailyCharHistory" in adapter
        assert "exportDailyCharHistory" in adapter
        assert "charStatsDailyCharHistoryLoaded" in adapter
        assert "charStatsDailyCharHistoryExportFailed" in adapter
        assert "daily_char_history" in service

    def test_adr_exists(self) -> None:
        adr = ADR.read_text(encoding="utf-8")
        assert "Phase 29-part2" in adr
        assert "折线图" in adr
        assert "占位天" in adr
        assert "char-stats-daily-char-history.json" in adr
