"""单字历史轨迹平均耗时 / 击键数分图（Phase 31-part1，见 ADR-209）。

ADR-207 有意不把平均耗时 / 击键数顺手塞进错误率折线图（百分比
与毫秒 / 次数量纲不同，不共轴、不双轴），只留“是否加分图属
后续候选”。本轮把该候选落地，不新增任何统计口径、载体格式、
合并语义与后端接口：后端（领域 / Service / Adapter / Bridge /
CLI）一行未动，只新增一个通用 QML 量纲分图组件与设置页接线。

本轮锁死的规则：
- 分图不合图、不双轴：错误率图（DailyCharHistoryChart）之后、
  逐日文本明细之前，再加平均耗时图与击键数图，三图共享
  dailyCharHistoryLoaded 门控与同一 dailyCharHistorySeries；
- 断点语义与错误率图完全同款：横轴是自然日历下标（含占位天），
  无记录天不画点、不连线、不补 0，连续有记录天一段、孤立单日
  成段、全占位零段；门控只能是 hasRecord，不能是数值是否为 0
  （占位天的 avgMs / charCount 本就是 0，画成点会谎称“那天练了”）；
- 量纲各一图一轴：平均耗时主色、轴底 10ms、1.15 裕度、无上限；
  击键数系统成功色、轴底 10 次、1.15 裕度、无上限；颜色与轴底
  与 DailyRankingBarChart 的同量纲榜单同款，不另起一套；
- 分图只读 metricField 指定的那一项：平均耗时图不读 charCount，
  击键数图不读 avgMs，错误率仍只在错误率图里。

后端一行未动：领域 / Service / Adapter / Bridge / CLI 口径全部复用
ADR-204 / ADR-205，本轮只测新增的 QML 组件与设置页接线，以及
Loaded payload 的 series 仍满足分图的输入契约（day / avgMs /
charCount / hasRecord）。不联网、不启动 UI。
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
CHART = REPO_ROOT / "src/qml/settings/DailyCharHistoryMetricChart.qml"
ERROR_CHART = REPO_ROOT / "src/qml/settings/DailyCharHistoryChart.qml"
QMLDIR = REPO_ROOT / "src/qml/settings/qmldir"
ADR = (
    REPO_ROOT / "docs" / "decisions" / "209-phase31-daily-char-history-metric-charts.md"
)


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
    """ADR-207 / ADR-209 断点规则的可执行表述：按 hasRecord 切段。

    仅用于校验规则本身；生产侧的同款逻辑在
    DailyCharHistoryMetricChart.qml 的 _refreshSeries 里，静态测试
    另行断言其关键写法（createSeries / hasRecord 门控 /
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


def _axis_max(values: list[float], floor: float = 10.0) -> int:
    return max(floor, math.ceil(max(values) * 1.15)) if values else int(floor)


_SEED = [
    _row("2026-10-01", "的", count=10, errors=5, total_ms=2000.0),
    _row("2026-10-02", "的", count=5, errors=0, total_ms=1500.0),
    _row("2026-10-04", "的", count=10, errors=10, total_ms=1000.0),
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


class TestMetricChartComponent:
    def test_files_and_qmldir_registered(self) -> None:
        assert CHART.exists()
        assert ERROR_CHART.exists()
        qmldir = QMLDIR.read_text(encoding="utf-8")
        assert (
            "DailyCharHistoryMetricChart 254.0 DailyCharHistoryMetricChart.qml"
            in qmldir
        )
        # qmldir 注册唯一：同名组件不得重复注册。
        assert qmldir.count("DailyCharHistoryMetricChart") == 2  # 声明行 + 文件名

    def test_gap_semantics_in_source(self) -> None:
        text = CHART.read_text(encoding="utf-8")
        # 动态分段建线：先清旧线，再按段 createSeries。
        assert "removeAllSeries()" in text
        assert "createSeries(ChartView.SeriesTypeLine" in text
        # 无记录天只触发 flush，不 append：门控必须在 append 之前。
        assert "if (!item || !item.hasRecord)" in text
        refresh = text.split("function _refreshSeries()")[1]
        assert refresh.index("if (!item || !item.hasRecord)") < refresh.index(
            "segment.push"
        )
        assert "pointsVisible = true" in text
        # 分图只读 metricField 指定的那一项：建线读 item[metricField]，
        # 而不是把 avgMs / charCount 写死成固定字段。
        assert "item[metricField]" in text
        assert "onMetricFieldChanged: _refreshSeries()" in text

    def test_metric_axes_and_colours(self) -> None:
        text = CHART.read_text(encoding="utf-8")
        # 颜色与 DailyRankingBarChart 同量纲榜单同款：平均耗时主色、
        # 击键数系统成功色；错误率的系统警示色不得出现在这里。
        assert (
            'metricField === "charCount" ? Theme.currentTheme.colors.systemSuccessColor : Theme.currentTheme.colors.primaryColor'
            in text
        )
        assert "systemCriticalColor" not in text
        # 轴底分量纲同款 10（ms / 次），各自 1.15 裕度，无百分比上限。
        assert "property real axisFloor: 10" in text
        assert "Math.max(axisFloor, Math.ceil(maxValue * 1.15))" in text
        assert "Math.min(100" not in text
        # 刻度格式分量纲：击键数整数、平均耗时一位小数。
        assert 'metricField === "charCount" ? "%d" : "%.1f"' in text
        # 全占位时不画空轴：hasData 只看有记录天，不是 series 长度。
        assert "if (series[i] && series[i].hasRecord)" in text
        assert "暂无有记录天，折线图无点可画（无记录天不画成 0）" in text

    def test_error_chart_untouched_semantics(self) -> None:
        # 错误率图仍是错误率单线：本轮不改它的字段与轴顶规则。
        text = ERROR_CHART.read_text(encoding="utf-8")
        assert "Math.min(100, Math.max(5, Math.ceil(maxValue * 1.15)))" in text
        assert "systemCriticalColor" in text


class TestSectionWiring:
    def test_display_order_and_instances(self) -> None:
        text = SECTION.read_text(encoding="utf-8")
        error_pos = text.index("DailyCharHistoryChart {")
        avg_pos = text.index('metricField: "avgMs"', error_pos)
        count_pos = text.index('metricField: "charCount"', error_pos)
        detail_pos = text.index("text: dailyCharHistorySeriesText", error_pos)
        # 顺序：错误率图 → 平均耗时图 → 击键数图 → 逐日文本明细。
        assert error_pos < avg_pos < count_pos < detail_pos
        # 恰两张分图实例，各一量纲，不多不少（在轨迹展示区内计数，
        # 文件别处另有榜单柱状图的同名字段，不得混计）。
        block = text[error_pos:detail_pos]
        assert block.count("DailyCharHistoryMetricChart {") == 2
        assert block.count('metricField: "avgMs"') == 1
        assert block.count('metricField: "charCount"') == 1
        # 两图同门控、同一 series、同高度 212。
        assert block.count("historySeries: dailyCharHistorySeries") == 3
        assert block.count("Layout.preferredHeight: 212") == 3

    def test_shared_gate_and_failed_clears_series(self) -> None:
        text = SECTION.read_text(encoding="utf-8")
        # 展示区共享 dailyCharHistoryLoaded 门控：三图所在 ColumnLayout
        # 的 visible 就是该门控，失败时 series 清空则三图同清。
        assert "visible: dailyCharHistoryLoaded" in text
        failed = text.split("onCharStatsDailyCharHistoryFailed")[1].split("}")[0]
        assert "dailyCharHistorySeries = []" in failed

    def test_card_description_mentions_three_charts(self) -> None:
        text = SECTION.read_text(encoding="utf-8")
        assert "错误率折线图、平均耗时折线图、击键数折线图加逐日文本明细" in text


class TestPayloadContract:
    def test_series_fields_and_gap_segments(self, tmp_path: Path) -> None:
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
        # 占位天：avgMs / charCount 均为 0，但 hasRecord 为假——
        # 分图门控只能看 hasRecord，不能看数值是否为 0。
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
        assert by_day["2026-10-01"]["charCount"] == 10
        assert by_day["2026-10-02"]["avgMs"] == 300.0
        assert by_day["2026-10-02"]["charCount"] == 5
        assert by_day["2026-10-04"]["avgMs"] == 100.0
        assert by_day["2026-10-04"]["charCount"] == 10
        # 断点分段：两段（10-01~10-02、孤立 10-04），占位天断段。
        segments = _segments(series)
        assert [[d["day"] for d in s] for s in segments] == [
            ["2026-10-01", "2026-10-02"],
            ["2026-10-04"],
        ]
        # 每段的量纲值与 payload 一致：分图读到的就是这些数。
        assert [[d["avgMs"] for d in s] for s in segments] == [[200.0, 300.0], [100.0]]
        assert [[d["charCount"] for d in s] for s in segments] == [[10, 5], [10]]
        # 轴顶规则：平均耗时 max 300 → 345，击键数 max 10 → 12（轴底 10，
        # 1.15 裕度后仍不低于轴底；注意 10*1.15=11.5 → ceil 12）。
        assert _axis_max([d["avgMs"] for d in series if d["hasRecord"]]) == 345
        assert _axis_max([d["charCount"] for d in series if d["hasRecord"]]) == 12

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
