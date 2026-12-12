"""单字历史轨迹错误率折线图（Phase 30-part1，见 ADR-207）。

把 ADR-204 / ADR-205 有意未定的占位天画法定为断点语义并落地：
新增 DailyCharHistoryChart.qml（错误率单线），设置页单字历史轨迹
展示区在逐日文本明细之前画图，共享 dailyCharHistoryLoaded 门控。

断点语义（本轮锁死的规则）：
- 横轴是自然日历下标：series 里的每一天（含无记录占位天）都占
  一个横坐标位置，日历间距不压缩；
- 无记录天不画点、不连线、不补 0：连续有记录天构成一段，每段
  是独立的 LineSeries（QtCharts 单条 LineSeries 画不出缺口，故
  用 ChartView.createSeries 按段动态建线）；
- 孤立单日也是一段：pointsVisible 保证单点仍可见；
- 练了但全对（错误率 0%）的点画在 0 刻度上，与无记录天的空白
  可区分；全是占位天时不画空轴，只显示“无点可画”占位文案；
- 只画错误率一线：百分比与毫秒 / 次数量纲不同，不共轴、不双轴，
  平均耗时与击键数仍在逐日文本明细里。

后端一行未动：领域 / Service / Adapter / Bridge / CLI 口径全部复用
ADR-204 / ADR-205，本轮只测新增的 QML 组件与设置页接线，以及
Loaded payload 的 series 仍满足折线图的输入契约（day / errorRate /
hasRecord）。不联网、不启动 UI。
"""

from pathlib import Path

from src.backend.domain.services.char_stats_service import CharStatsService
from src.backend.integration.sqlite_char_stats_repository import (
    SqliteCharStatsRepository,
)
from src.backend.models.entity.char_daily_stat import DailyCharStat
from src.backend.presentation.adapters.char_stats_adapter import CharStatsAdapter
from tests.sync_thread_pool import SyncThreadPool

REPO_ROOT = Path(__file__).resolve().parents[1]
SECTION = REPO_ROOT / "src/qml/settings/CharStatsSyncSection.qml"
CHART = REPO_ROOT / "src/qml/settings/DailyCharHistoryChart.qml"
QMLDIR = REPO_ROOT / "src/qml/settings/qmldir"
ADR = REPO_ROOT / "docs" / "decisions" / "207-phase30-daily-char-history-chart.md"


def _row(
    day: str,
    char: str,
    count: int = 10,
    errors: int = 1,
    total_ms: float = 2000.0,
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


def _segments(series: list[dict]) -> list[list[dict]]:
    """ADR-207 断点规则的可执行表述：按 hasRecord 切段。

    仅用于校验规则本身（无记录天断段、孤立单日成段、全占位零段）；
    生产侧的同款逻辑在 DailyCharHistoryChart.qml 的 _refreshSeries
    里，静态测试另行断言其关键写法（createSeries / hasRecord 门控 /
    pointsVisible）与本函数一致。
    """
    segments: list[list[dict]] = []
    current: list[dict] = []
    for item in series:
        if not item.get("hasRecord"):
            if current:
                segments.append(current)
                current = []
            continue
        current.append(item)
    if current:
        segments.append(current)
    return segments


_SEED = [
    _row("2026-10-01", "的", count=10, errors=5),
    _row("2026-10-02", "的", count=10, errors=0),
    _row("2026-10-04", "的", count=10, errors=10),
]


def _history_payload(tmp_path: Path) -> dict:
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / "h.db"))
    try:
        repo.init_db()
        repo.add_daily_batch(_SEED)
    finally:
        repo.close()
    service = CharStatsService(
        repository=SqliteCharStatsRepository(db_path=str(tmp_path / "h.db"))
    )
    adapter = CharStatsAdapter(char_stats_service=service)
    adapter._thread_pool = SyncThreadPool()
    captured: list[dict] = []
    adapter.charStatsDailyCharHistoryLoaded.connect(captured.append)
    adapter.loadDailyCharHistory("的", "2026-10-01", "2026-10-05")
    assert len(captured) == 1
    return captured[0]


class TestChartComponent:
    def test_files_and_qmldir_registered(self) -> None:
        assert CHART.exists()
        assert "DailyCharHistoryChart 254.0 DailyCharHistoryChart.qml" in (
            QMLDIR.read_text(encoding="utf-8")
        )

    def test_gap_semantics_in_source(self) -> None:
        text = CHART.read_text(encoding="utf-8")
        # 动态分段建线：先清旧线，再按段 createSeries。
        assert "removeAllSeries()" in text
        assert "createSeries(ChartView.SeriesTypeLine" in text
        # 无记录天只触发 flush，不 append：门控必须在 append 之前。
        assert "if (!_isRecordedPoint(item))" in text
        refresh = text.split("function _refreshSeries()")[1]
        assert "_isRecordedPoint(item)" in refresh
        assert "flushSegment()" in refresh
        # 孤立单日只画点：pointsVisible 必须开。
        assert "pointsVisible = true" in text
        # 只画错误率一线，不碰耗时 / 次数口径。
        # ADR-725：错误率读取收口到 _pointValue，refresh 只取清洗后点值。
        assert "_boundedValue(item.errorRate, 0, 100)" in text
        assert "_pointValue(point.item)" in refresh
        assert "avgMs" not in text
        assert "charCount" not in text
        # 轴顶不超 100%，占位天不画成 0% 的文案齐全。
        assert "Math.min(100" in text
        assert "无记录天不画成 0%" in text

    def test_calendar_x_axis_covers_placeholders(self) -> None:
        text = CHART.read_text(encoding="utf-8")
        # 横轴跨度取整条 series（含占位天），不是仅有记录天。
        assert "displaySeries.length - 1" in text
        # 横轴标签仍按日历下标排布，占位天也占标签位置。
        assert "model: displaySeries" in text


class TestSectionWiring:
    def test_chart_embedded_before_text_detail(self) -> None:
        text = SECTION.read_text(encoding="utf-8")
        assert text.count("DailyCharHistoryChart {") == 1
        assert "historySeries: dailyCharHistorySeries" in text
        assert "property var dailyCharHistorySeries: []" in text
        chart_pos = text.index("DailyCharHistoryChart {")
        totals_pos = text.index("text: dailyCharHistoryTotalsText")
        series_pos = text.index("text: dailyCharHistorySeriesText")
        assert totals_pos < chart_pos < series_pos
        # 柱状图实例数仍为 6：本轮加的是折线图，不是柱状图。
        assert text.count("DailyRankingBarChart {") == 6

    def test_loaded_sets_series_failed_clears_export_preserves(self) -> None:
        text = SECTION.read_text(encoding="utf-8")
        loaded = text.split("function onCharStatsDailyCharHistoryLoaded")[1].split(
            "function onCharStatsDailyCharHistoryFailed"
        )[0]
        assert "dailyCharHistorySeries = _cleanEntries(data.series, 366)" in loaded
        failed = text.split("function onCharStatsDailyCharHistoryFailed")[1].split(
            "function onCharStatsDailyCharHistoryExported"
        )[0]
        assert "dailyCharHistorySeries = []" in failed
        exported = text.split("function onCharStatsDailyCharHistoryExported")[1].split(
            "function onCharStatsDailyCharHistoryExportFailed"
        )[0]
        assert "dailyCharHistorySeries" not in exported
        export_failed = text.split("function onCharStatsDailyCharHistoryExportFailed")[
            1
        ].split("}")[0]
        assert "dailyCharHistorySeries" not in export_failed

    def test_card_description_states_gap_semantics(self) -> None:
        text = SECTION.read_text(encoding="utf-8")
        assert "折线图按断点语义画，无记录天不画点、不连线、不补零" in text
        assert "孤立单日只画点" in text


class TestPayloadContractAndSegments:
    def test_payload_series_carries_chart_inputs(self, tmp_path: Path) -> None:
        history = _history_payload(tmp_path)
        series = history["series"]
        assert [d["day"] for d in series] == [
            "2026-10-01",
            "2026-10-02",
            "2026-10-03",
            "2026-10-04",
            "2026-10-05",
        ]
        # 10-03 与 10-05 为占位天：errorRate 0.0 但 hasRecord 为假，
        # 与 10-02 练了但全对（errorRate 0.0、hasRecord 为真）可区分。
        assert series[1]["errorRate"] == 0.0
        assert series[1]["hasRecord"] is True
        assert series[2]["errorRate"] == 0.0
        assert series[2]["hasRecord"] is False
        assert all({"day", "errorRate", "hasRecord"} <= set(d) for d in series)

    def test_gap_breaks_segments_and_isolated_day_stands(self, tmp_path: Path) -> None:
        history = _history_payload(tmp_path)
        segments = _segments(history["series"])
        # 10-01/10-02 一段，10-03 断开，10-04 孤立成段，10-05 占位不断尾。
        assert [[d["day"] for d in seg] for seg in segments] == [
            ["2026-10-01", "2026-10-02"],
            ["2026-10-04"],
        ]
        assert segments[1][0]["errorRate"] == 100.0

    def test_all_placeholder_series_has_no_segments(self) -> None:
        series = [
            {"day": "2026-10-01", "errorRate": 0.0, "hasRecord": False},
            {"day": "2026-10-02", "errorRate": 0.0, "hasRecord": False},
        ]
        assert _segments(series) == []

    def test_adr_exists(self) -> None:
        assert ADR.exists()
        text = ADR.read_text(encoding="utf-8")
        assert "断点" in text
        assert "createSeries" in text
