"""按日明细双区间对比设置页入口（Phase 28-part2，见 ADR-202）。

把 CLI daily-range-comparison（ADR-201）接到设置页：Adapter 新增
loadDailyRangeComparison / exportDailyRangeComparison 与 loaded /
failed / exported / exportFailed 四路信号，Bridge 转发信号并提供
loadCharStatsDailyRangeComparison 槽与导出对话框 / 直写槽，
CharStatsSyncSection.qml 在区间榜单卡后新增“区间对比”卡片
（基准起止 + 对比起止日期框 + 榜单字数 / 最低次数 SpinBox +
查看 / 导出按钮 + 两区间汇总与总量差及变化榜文本明细展示区）。
Service 层方法本身已由 part1 覆盖，本轮只测新增的 Adapter /
Bridge / QML 接线与对比语义在 QML 入口上的复现：两区间汇总
同口径、totals_delta 为 compare − base、变化榜只收两区间均
达标且错误率有变化的字、单侧字不进榜、区间外行不计入、
会话内未落库当日行经 flush 计入、非法参数零写盘、无日仓
退化为空对比（仍发 loaded / 仍导出成功，不是失败）、导出时
重新聚合、导出失败不复用查看侧信号、只读不记账不记回执。
变化榜展示区有意不复用 Phase 10 柱状图：差值量纲为带符号
百分点（进步为负），而该组件纵轴从 0 起只画非负量，且单柱
画不出基准 / 对比两端点；文本明细同时给出两端错误率与差值。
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
ADR = (
    REPO_ROOT / "docs" / "decisions" / "202-phase28-daily-range-comparison-qml-entry.md"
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
    captured: dict[str, list] = {
        "loaded": [],
        "failed": [],
        "exported": [],
        "export_failed": [],
    }
    adapter.charStatsDailyRangeComparisonLoaded.connect(captured["loaded"].append)
    adapter.charStatsDailyRangeComparisonFailed.connect(captured["failed"].append)
    adapter.charStatsDailyRangeComparisonExported.connect(captured["exported"].append)
    adapter.charStatsDailyRangeComparisonExportFailed.connect(
        captured["export_failed"].append
    )
    return captured


_SEED = [
    _row("2026-10-01", "的", count=10, errors=5, total_ms=2000.0),
    _row("2026-10-01", "我", count=10, errors=0, total_ms=1000.0),
    _row("2026-10-01", "他", count=10, errors=2, total_ms=2000.0),
    _row("2026-10-02", "的", count=10, errors=1, total_ms=2000.0),
    _row("2026-10-02", "我", count=10, errors=3, total_ms=1500.0),
    _row("2026-10-05", "你", count=99, errors=9, total_ms=9000.0),
]


class TestAdapterComparison:
    def test_no_service_fails(self, tmp_path: Path) -> None:
        adapter = CharStatsAdapter(char_stats_service=None)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.loadDailyRangeComparison(
            "2026-10-01", "2026-10-01", "2026-10-02", "2026-10-02"
        )
        adapter.exportDailyRangeComparison(
            "2026-10-01",
            "2026-10-01",
            "2026-10-02",
            "2026-10-02",
            str(tmp_path / "x.json"),
        )
        assert captured["loaded"] == []
        assert captured["exported"] == []
        assert len(captured["failed"]) == 1
        assert "不可用" in captured["failed"][0]
        assert len(captured["export_failed"]) == 1
        assert "不可用" in captured["export_failed"][0]
        assert not (tmp_path / "x.json").exists()

    def test_totals_delta_and_change_lists(self, tmp_path: Path) -> None:
        _seed_repo(tmp_path, "a.db", _SEED)
        service = _service(tmp_path, "a.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.loadDailyRangeComparison(
            "2026-10-01", "2026-10-01", "2026-10-02", "2026-10-02"
        )
        assert captured["failed"] == []
        assert len(captured["loaded"]) == 1
        comparison = captured["loaded"][0]
        # 基准：30 次 / 7 错 / 23.3% / 166.7ms / 总耗时 5000.0ms；
        # 对比：20 次 / 4 错 / 20.0% / 175.0ms / 总耗时 3500.0ms；
        # 差值：去重 -1 字 / -10 次 / -3 错 / -3.3 百分点 /
        # +8.3ms / -1500.0ms（Phase 40-part1，见 ADR-227）。
        assert comparison["base"]["total_keystrokes"] == 30
        assert comparison["base"]["error_rate"] == 23.3
        assert comparison["compare"]["total_keystrokes"] == 20
        assert comparison["compare"]["error_rate"] == 20.0
        assert comparison["totals_delta"] == {
            "distinct_chars": -1,
            "total_keystrokes": -10,
            "total_errors": -3,
            "error_rate_pp": -3.3,
            "avg_ms": 8.3,
            "total_ms": -1500.0,
        }
        # “的”50% → 10% 进步；“我”0% → 30% 退步；只在基准
        # 出现的“他”不进任何一榜，但仍计入基准 totals。
        assert [e["ch"] for e in comparison["most_improved"]] == ["的"]
        assert comparison["most_improved"][0]["deltaErrorRate"] == -40.0
        assert comparison["most_improved"][0]["baseErrorRate"] == 50.0
        assert comparison["most_improved"][0]["compareErrorRate"] == 10.0
        assert [e["ch"] for e in comparison["most_worsened"]] == ["我"]
        assert comparison["most_worsened"][0]["deltaErrorRate"] == 30.0
        # 区间外行（10-05 的“你”）不计入任何一区间。
        assert comparison["base"]["distinct_chars"] == 3
        assert comparison["compare"]["distinct_chars"] == 2
        # 只读：库未被改动。
        assert sorted(_rows(service, "2026-10-01", "2026-10-05")) == sorted(
            [
                ("2026-10-01", "的", 10),
                ("2026-10-01", "我", 10),
                ("2026-10-01", "他", 10),
                ("2026-10-02", "的", 10),
                ("2026-10-02", "我", 10),
                ("2026-10-05", "你", 99),
            ]
        )

    def test_min_count_filters_and_top_n_caps(self, tmp_path: Path) -> None:
        _seed_repo(tmp_path, "a.db", _SEED)
        service = _service(tmp_path, "a.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.loadDailyRangeComparison(
            "2026-10-01",
            "2026-10-01",
            "2026-10-02",
            "2026-10-02",
            top_n=1,
            min_count=11,
        )
        comparison = captured["loaded"][0]
        # min_count=11 时两区间均 10 次的字全被滤掉，两榜全空；
        # totals 不受 min_count 影响，仍反映区间全量。
        assert comparison["most_improved"] == []
        assert comparison["most_worsened"] == []
        assert comparison["base"]["total_keystrokes"] == 30
        assert comparison["compare"]["total_keystrokes"] == 20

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
        adapter.loadDailyRangeComparison(today, today, today, today)
        assert captured["failed"] == []
        assert captured["loaded"][0]["base"]["total_keystrokes"] == 1
        assert captured["loaded"][0]["compare"]["total_keystrokes"] == 1
        assert captured["loaded"][0]["totals_delta"]["total_keystrokes"] == 0

    def test_invalid_params_fail_without_writing(self, tmp_path: Path) -> None:
        _seed_repo(tmp_path, "a.db", [_row("2026-10-01", "的")])
        service = _service(tmp_path, "a.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.loadDailyRangeComparison(
            "2026-10-02", "2026-10-01", "2026-10-03", "2026-10-03"
        )
        adapter.loadDailyRangeComparison(
            "2026-10-01", "2026-10-01", "2026-13-01", "2026-10-03"
        )
        adapter.loadDailyRangeComparison(
            "2026-10-01", "2026-10-01", "2026-10-02", "2026-10-02", top_n=0
        )
        adapter.loadDailyRangeComparison(
            "2026-10-01",
            "2026-10-01",
            "2026-10-02",
            "2026-10-02",
            min_count=True,
        )
        adapter.exportDailyRangeComparison(
            "2026-10-02",
            "2026-10-01",
            "2026-10-03",
            "2026-10-03",
            str(tmp_path / "bad.json"),
        )
        assert captured["loaded"] == []
        assert captured["exported"] == []
        assert len(captured["failed"]) == 4
        assert len(captured["export_failed"]) == 1
        assert not (tmp_path / "bad.json").exists()
        assert _rows(service, "2026-10-01", "2026-10-01") == [("2026-10-01", "的", 10)]

    def test_no_daily_repo_degrades_to_empty_comparison(self) -> None:
        service = CharStatsService(repository=NoopCharStatsRepository())
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.loadDailyRangeComparison(
            "2026-10-01", "2026-10-01", "2026-10-02", "2026-10-02"
        )
        # 无日仓不是失败：仍发 loaded 空对比，QML 展示空对比。
        assert captured["failed"] == []
        assert len(captured["loaded"]) == 1
        comparison = captured["loaded"][0]
        assert comparison["base"]["total_keystrokes"] == 0
        assert comparison["compare"]["total_keystrokes"] == 0
        assert comparison["totals_delta"]["total_keystrokes"] == 0
        assert comparison["most_improved"] == []
        assert comparison["most_worsened"] == []


class TestAdapterExport:
    def test_export_reaggregates_and_matches_cli_shape(self, tmp_path: Path) -> None:
        _seed_repo(tmp_path, "a.db", _SEED)
        service = _service(tmp_path, "a.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        out = tmp_path / "range-comparison.json"
        adapter.exportDailyRangeComparison(
            "2026-10-01", "2026-10-01", "2026-10-02", "2026-10-02", str(out)
        )
        assert captured["export_failed"] == []
        assert len(captured["exported"]) == 1
        exported = captured["exported"][0]
        assert exported["path"] == str(out)
        assert exported["base_start_day"] == "2026-10-01"
        assert exported["base_end_day"] == "2026-10-01"
        assert exported["compare_start_day"] == "2026-10-02"
        assert exported["compare_end_day"] == "2026-10-02"
        assert exported["top_n"] == 10
        assert exported["min_count"] == 5
        assert exported["total_keystrokes_delta"] == -10
        payload = json.loads(out.read_text(encoding="utf-8"))
        assert payload["base"]["total_keystrokes"] == 30
        assert payload["totals_delta"]["total_errors"] == -3
        assert [e["ch"] for e in payload["most_improved"]] == ["的"]
        assert [e["ch"] for e in payload["most_worsened"]] == ["我"]
        # 导出只读：库未被改动，不记账不记回执（行数不变即证不写库）。
        assert sorted(_rows(service, "2026-10-01", "2026-10-05")) == sorted(
            [
                ("2026-10-01", "的", 10),
                ("2026-10-01", "我", 10),
                ("2026-10-01", "他", 10),
                ("2026-10-02", "的", 10),
                ("2026-10-02", "我", 10),
                ("2026-10-05", "你", 99),
            ]
        )

    def test_export_empty_comparison_succeeds(self, tmp_path: Path) -> None:
        service = CharStatsService(repository=NoopCharStatsRepository())
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        out = tmp_path / "empty.json"
        adapter.exportDailyRangeComparison(
            "2026-10-01", "2026-10-01", "2026-10-02", "2026-10-02", str(out)
        )
        assert captured["export_failed"] == []
        assert len(captured["exported"]) == 1
        payload = json.loads(out.read_text(encoding="utf-8"))
        assert payload["most_improved"] == []
        assert payload["base"]["total_keystrokes"] == 0

    def test_export_write_failure_fails_without_exported(self, tmp_path: Path) -> None:
        _seed_repo(tmp_path, "a.db", _SEED)
        service = _service(tmp_path, "a.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.exportDailyRangeComparison(
            "2026-10-01",
            "2026-10-01",
            "2026-10-02",
            "2026-10-02",
            str(tmp_path / "nope" / "x.json"),
        )
        assert captured["exported"] == []
        assert len(captured["export_failed"]) == 1
        # 导出失败走专用信号，不复用查看侧 Failed：查看侧保持干净。
        assert captured["failed"] == []
        assert captured["loaded"] == []


class TestStaticWiring:
    def test_qml_card_and_handlers(self) -> None:
        text = SECTION.read_text(encoding="utf-8")
        assert "区间对比" in text
        assert "查看区间对比" in text
        assert "导出区间对比" in text
        assert "loadCharStatsDailyRangeComparison(" in text
        assert "exportCharStatsDailyRangeComparison(" in text
        assert "dailyRangeComparisonBaseStartDayTextField" in text
        assert "dailyRangeComparisonBaseEndDayTextField" in text
        assert "dailyRangeComparisonCompareStartDayTextField" in text
        assert "dailyRangeComparisonCompareEndDayTextField" in text
        assert "dailyRangeComparisonTopNSpinBox" in text
        assert "dailyRangeComparisonMinCountSpinBox" in text
        assert "onCharStatsDailyRangeComparisonLoaded" in text
        assert "onCharStatsDailyRangeComparisonFailed" in text
        assert "onCharStatsDailyRangeComparisonExported" in text
        assert "onCharStatsDailyRangeComparisonExportFailed" in text
        # 变化榜不画柱状图：柱状图实例仍为 Phase 10 今日三榜 +
        # Phase 27 区间榜单三榜的 6 张，不为对比新增带符号差值图
        # （按“DailyRankingBarChart {”实例计数，注释提及不算）。
        assert text.count("DailyRankingBarChart {") == 6
        # 对比卡必须同时说清三点：只读不写库、与 CLI 同口径、
        # 会话内当日行经 flush 计入（不是预览值）。
        assert "只读聚合" in text
        assert "daily-range-comparison" in text
        assert "flush" in text

    def test_bridge_and_adapter_wiring(self) -> None:
        bridge = BRIDGE.read_text(encoding="utf-8")
        adapter = ADAPTER.read_text(encoding="utf-8")
        service = SERVICE.read_text(encoding="utf-8")
        for name in (
            "charStatsDailyRangeComparisonLoaded",
            "charStatsDailyRangeComparisonFailed",
            "charStatsDailyRangeComparisonExported",
            "charStatsDailyRangeComparisonExportFailed",
            "loadCharStatsDailyRangeComparison",
            "exportCharStatsDailyRangeComparison",
            "exportCharStatsDailyRangeComparisonTo",
        ):
            assert name in bridge, name
        for name in (
            "charStatsDailyRangeComparisonLoaded",
            "charStatsDailyRangeComparisonFailed",
            "charStatsDailyRangeComparisonExported",
            "charStatsDailyRangeComparisonExportFailed",
            "loadDailyRangeComparison",
            "exportDailyRangeComparison",
        ):
            assert name in adapter, name
        assert "daily_range_comparison" in service

    def test_adr_exists(self) -> None:
        assert ADR.exists()
        assert "Phase 28-part2" in ADR.read_text(encoding="utf-8")
