"""单字历史轨迹耗时区间图（Phase 33-part1，见 ADR-213）。

Phase 32 收口后，单字历史轨迹已有错误率、平均耗时、击键数三张
断点语义折线图（ADR-207 / ADR-209），但 payload 里本来就有的
minMs / maxMs 从未画图：平均耗时只给中心值，同一天“时快时慢”
的波动幅度在图上看不见。本轮把该区间补齐为一张图，不新增任何
统计口径、载体格式、合并语义与后端接口：后端（领域 / Service /
Adapter / Bridge / CLI）一行未动，只新增一个 QML 区间图组件与
设置页接线。

本轮锁死的规则：
- 三线同轴毫秒：最快线（minMs，次要色宽 1）、平均线（avgMs，
  主色宽 2）、最慢线（maxMs，次要色宽 1）共一轴；不双轴、不合入
  错误率图或击键数图（百分比 / 次数量纲不同，分图立场与
  ADR-159 / ADR-207 一致）；上下界共用次要色是有意的：它们是
  同一个区间的一对端点，靠纵向位置区分；
- 断点语义与错误率图完全同款：横轴是自然日历下标（含占位天），
  无记录天不画点、不连线、不补 0，连续有记录天一段、孤立单日
  成段、全占位零段；门控只能是 hasRecord，不能是数值是否为 0；
- minMs == 0 是哨兵，不是 0ms：按 DailyCharStat 实体定义，
  minMs == 0 表示当日尚无正确击键（只有正确击键才更新 min）。
  因此最快线在 minMs == 0 的天断开、不画点，平均 / 最慢线照常
  续段——把 0 连进最快线会谎称“那天最快 0ms”；
- 轴顶只看 maxMs：按构造 minMs <= avgMs <= maxMs（min 哨兵 0
  除外），maxMs 定轴即覆盖三线；轴底 10ms、1.15 裕度，与平均
  耗时分图同款，毫秒无天然上限故不设 100 轴顶上限；
- 设置页接线：区间图放在逐日文本明细之后、同一展示区内，共享
  dailyCharHistoryLoaded 门控与同一 dailyCharHistorySeries——
  放在文本明细之后而不是三图之间是有意的：Phase 31 门禁锁死的
  三图顺序（错误率 → 平均耗时 → 击键数 → 文本明细）与计数原样
  不动，新图只作补充，不插队改旧顺序。

后端一行未动：领域 / Service / Adapter / Bridge / CLI 口径全部复用
ADR-204 / ADR-205，本轮只测新增的 QML 组件与设置页接线，以及
Loaded payload 的 series 仍满足区间图的输入契约（day / avgMs /
minMs / maxMs / hasRecord）。不联网、不启动 UI。
"""

import math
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
CHART = REPO_ROOT / "src/qml/settings/DailyCharHistoryRangeChart.qml"
ERROR_CHART = REPO_ROOT / "src/qml/settings/DailyCharHistoryChart.qml"
METRIC_CHART = REPO_ROOT / "src/qml/settings/DailyCharHistoryMetricChart.qml"
QMLDIR = REPO_ROOT / "src/qml/settings/qmldir"
ADR = REPO_ROOT / "docs" / "decisions" / "213-phase33-daily-char-history-range-chart.md"


def _row(
    day: str,
    char: str,
    count: int = 10,
    errors: int = 1,
    total_ms: float = 2000.0,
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


def _segments(series: list[dict]) -> list[list[dict]]:
    """ADR-207 断点规则的可执行表述：按 hasRecord 切段（平均 / 最慢线用）。"""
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


def _min_segments(series: list[dict]) -> list[list[dict]]:
    """最快线的切段：hasRecord 且 minMs > 0 才成点，minMs == 0 断开该线。"""
    segments: list[list[dict]] = []
    current: list[dict] = []
    for item in series:
        if not item.get("hasRecord") or not (item.get("minMs") or 0) > 0:
            if current:
                segments.append(current)
                current = []
            continue
        current.append(item)
    if current:
        segments.append(current)
    return segments


def _axis_max(values: list[float], floor: float = 10.0) -> int:
    return max(floor, math.ceil(max(values) * 1.15)) if values else int(floor)


_SEED = [
    _row(
        "2026-10-01",
        "的",
        count=10,
        errors=1,
        total_ms=2000.0,
        min_ms=200.0,
        max_ms=300.0,
    ),
    _row(
        "2026-10-02",
        "的",
        count=5,
        errors=0,
        total_ms=1500.0,
        min_ms=250.0,
        max_ms=400.0,
    ),
    # 2026-10-04：全错的一天，无正确击键，minMs 为哨兵 0，maxMs 为实值。
    _row(
        "2026-10-04",
        "的",
        count=10,
        errors=10,
        total_ms=1000.0,
        min_ms=0.0,
        max_ms=500.0,
    ),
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


class TestRangeChartComponent:
    def test_files_and_qmldir_registered(self) -> None:
        assert CHART.exists()
        assert ERROR_CHART.exists()
        assert METRIC_CHART.exists()
        qmldir = QMLDIR.read_text(encoding="utf-8")
        assert (
            "DailyCharHistoryRangeChart 254.0 DailyCharHistoryRangeChart.qml" in qmldir
        )
        # qmldir 注册唯一：同名组件不得重复注册。
        assert qmldir.count("DailyCharHistoryRangeChart") == 2  # 声明行 + 文件名

    def test_gap_semantics_in_source(self) -> None:
        text = CHART.read_text(encoding="utf-8")
        # 动态分段建线：先清旧线，再按段 createSeries。
        assert "removeAllSeries()" in text
        assert "createSeries(ChartView.SeriesTypeLine" in text
        # 无记录天只触发 flush，不 append：门控必须在 append 之前。
        assert "if (!_isEntry(item) || item.hasRecord !== true)" in text
        refresh = text.split("function _refreshSeries()")[1]
        assert refresh.index(
            "if (!_isEntry(item) || item.hasRecord !== true)"
        ) < refresh.index("avgSegment.push")
        assert "pointsVisible = true" in text
        # 三线各建各的段：flush 时按字段取 minMs / avgMs / maxMs。
        assert 'flushSegment(minSegment, "minMs"' in text
        assert 'flushSegment(avgSegment, "avgMs"' in text
        assert 'flushSegment(maxSegment, "maxMs"' in text
        # 全占位时不画空轴：hasData 只看有记录天，不是 series 长度。
        assert "if (_isRecordedPoint(series[i]))" in text
        assert "暂无有记录天，折线图无点可画（无记录天不画成 0）" in text

    def test_min_sentinel_in_source(self) -> None:
        text = CHART.read_text(encoding="utf-8")
        refresh = text.split("function _refreshSeries()")[1]
        # min 哨兵门控在最快线 append 之前：minMs > 0 才进最快段，
        # 否则只 flush 最快段，平均 / 最慢段不受影响。
        assert "if (Number.isFinite(minValue) && minValue > 0)" in refresh
        assert refresh.index(
            "if (Number.isFinite(minValue) && minValue > 0)"
        ) < refresh.index("minSegment.push")
        # 哨兵语义写进组件注释，不把 0 当成 0ms。
        assert "minMs == 0" in text
        assert "尚无正确击键" in text

    def test_range_axes_and_colours(self) -> None:
        text = CHART.read_text(encoding="utf-8")
        # 颜色：上下界共用次要色、平均线主色；成功色 / 警示色不得
        # 出现在这里（区间端点没有好坏语义，警示色只属于错误率图）。
        assert "property color boundColor" in text
        assert "property color avgColor" in text
        assert "systemCriticalColor" not in text
        assert "systemSuccessColor" not in text
        # 轴底 10ms、1.15 裕度、无百分比上限；轴顶只看 maxMs。
        assert "property real axisFloor: 10" in text
        assert "Math.max(axisFloor, Math.ceil(maxValue * 1.15))" in text
        assert "Math.min(100" not in text
        assert 'property string axisLabelFormat: "%.1f"' in text
        assert "_lineValue(recorded[i], fields[k])" in text

    def test_error_and_metric_charts_untouched_semantics(self) -> None:
        # 错误率图仍是错误率单线：本轮不改它的字段与轴顶规则。
        error_text = ERROR_CHART.read_text(encoding="utf-8")
        assert "Math.min(100, Math.max(5, Math.ceil(maxValue * 1.15)))" in error_text
        assert "systemCriticalColor" in error_text
        # 量纲分图仍只读 metricField：minMs / maxMs 从未进过它，本轮
        # 不顺手把它改成区间图——区间是新组件的职责。
        metric_text = METRIC_CHART.read_text(encoding="utf-8")
        assert "minMs" not in metric_text
        assert "maxMs" not in metric_text


class TestSectionWiring:
    def test_range_after_detail_and_preserved_three_chart_order(self) -> None:
        text = SECTION.read_text(encoding="utf-8")
        error_pos = text.index("DailyCharHistoryChart {")
        avg_pos = text.index('metricField: "avgMs"', error_pos)
        count_pos = text.index('metricField: "charCount"', error_pos)
        detail_pos = text.index("text: dailyCharHistorySeriesText", error_pos)
        range_pos = text.index("DailyCharHistoryRangeChart {", detail_pos)
        status_pos = text.index("text: dailyCharHistoryStatusText", range_pos)
        # Phase 31 锁死的三图顺序与计数原样不动：错误率 → 平均耗时 →
        # 击键数 → 文本明细；区间图只在文本明细之后补充。
        assert error_pos < avg_pos < count_pos < detail_pos
        block = text[error_pos:detail_pos]
        assert block.count("DailyCharHistoryMetricChart {") == 2
        assert block.count("historySeries: dailyCharHistorySeries") == 3
        assert block.count("Layout.preferredHeight: 212") == 3
        # 区间图在文本明细之后、状态行之前，同一展示区内。
        assert detail_pos < range_pos < status_pos
        range_block = text[detail_pos:status_pos]
        assert range_block.count("DailyCharHistoryRangeChart {") == 1
        # Phase 36-part1 起总耗时图追加在区间图之后，明细后区块
        # 由 1 张扩为 2 张（区间图 + 总耗时图），见 ADR-219。
        assert range_block.count("historySeries: dailyCharHistorySeries") == 2
        assert range_block.count("Layout.preferredHeight: 212") == 2
        # 柱状图实例仍为 6：本轮加的是折线图，不是柱状图。
        assert text.count("DailyRankingBarChart {") == 6

    def test_card_description_mentions_range_chart(self) -> None:
        text = SECTION.read_text(encoding="utf-8")
        # Phase 31 的三图描述子串原样保留（门禁未动），新图以
        # “另有耗时区间图”追加，不改写旧子串。
        assert "错误率折线图、平均耗时折线图、击键数折线图加逐日文本明细" in text
        assert "另有耗时区间图" in text
        assert "minMs 为 0 的天断开" in text


class TestPayloadContract:
    def test_series_fields_and_range_segments(self, tmp_path: Path) -> None:
        payload = _history_payload(tmp_path)
        series = payload["series"]
        assert [d["day"] for d in series] == [
            "2026-10-01",
            "2026-10-02",
            "2026-10-03",
            "2026-10-04",
            "2026-10-05",
        ]
        by_day = {d["day"]: d for d in series}
        # 占位天：三值均为 0，但 hasRecord 为假——门控只能看 hasRecord。
        assert by_day["2026-10-03"] == {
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
        assert by_day["2026-10-01"]["avgMs"] == 200.0
        assert by_day["2026-10-01"]["minMs"] == 200.0
        assert by_day["2026-10-01"]["maxMs"] == 300.0
        assert by_day["2026-10-02"]["avgMs"] == 300.0
        assert by_day["2026-10-02"]["minMs"] == 250.0
        assert by_day["2026-10-02"]["maxMs"] == 400.0
        # 全错天：minMs 哨兵 0、avgMs / maxMs 为实值，区间图只断最快线。
        assert by_day["2026-10-04"]["avgMs"] == 100.0
        assert by_day["2026-10-04"]["minMs"] == 0.0
        assert by_day["2026-10-04"]["maxMs"] == 500.0
        # 断点分段：平均 / 最慢线两段（10-01~10-02、孤立 10-04），
        # 最快线只有一段（10-01~10-02），10-04 因哨兵 0 不成点。
        assert [[d["day"] for d in s] for s in _segments(series)] == [
            ["2026-10-01", "2026-10-02"],
            ["2026-10-04"],
        ]
        assert [[d["day"] for d in s] for s in _min_segments(series)] == [
            ["2026-10-01", "2026-10-02"],
        ]
        assert [[d["minMs"] for d in s] for s in _min_segments(series)] == [
            [200.0, 250.0]
        ]
        assert [[d["maxMs"] for d in s] for s in _segments(series)] == [
            [300.0, 400.0],
            [500.0],
        ]
        # 轴顶规则：maxMs 最大 500 → ceil(500 * 1.15) = 575，轴底 10 不起作用。
        assert _axis_max([d["maxMs"] for d in series if d["hasRecord"]]) == 575

    def test_all_placeholder_has_no_segments(self, tmp_path: Path) -> None:
        repo = SqliteCharStatsRepository(db_path=str(tmp_path / "e.db"))
        try:
            repo.init_db()
        finally:
            repo.close()
        service = CharStatsService(
            repository=SqliteCharStatsRepository(db_path=str(tmp_path / "e.db"))
        )
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured: list[dict] = []
        adapter.charStatsDailyCharHistoryLoaded.connect(captured.append)
        adapter.loadDailyCharHistory("的", "2026-10-01", "2026-10-03")
        assert len(captured) == 1
        series = captured[0]["series"]
        assert all(not d["hasRecord"] for d in series)
        assert _segments(series) == []
        assert _min_segments(series) == []


class TestAdr:
    def test_adr_exists_and_states_sentinel_and_placement(self) -> None:
        assert ADR.exists()
        text = ADR.read_text(encoding="utf-8")
        assert "Phase 33-part1" in text
        assert "minMs" in text
        assert "尚无正确击键" in text
        assert "文本明细之后" in text
