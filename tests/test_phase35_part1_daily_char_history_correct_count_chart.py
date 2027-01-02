"""单字历史轨迹正确字数折线图（Phase 35-part1，见 ADR-217）。

Phase 34 收口后，单字历史轨迹已有错误字数、错误率、平均耗时、
击键数四张断点语义折线图加一张耗时区间图（ADR-207 / ADR-209 /
ADR-213 / ADR-215），但“每天到底练对了多少字”仍无一张图：
击键数图只给总量、错误字数图只给错误量——总量相同的两天（10 字
全对与 10 字全错）在击键数图上同高，练对量只能靠总量减错误量
心算；错误率图只给百分比，练对量同样被掩盖。本轮把该量补齐为
一张图，不新增任何统计口径、载体格式、合并语义与后端接口：
后端（领域 / Service / Adapter / Bridge / CLI）一行未动，只新增
一个 QML 正确字数图组件与设置页接线；正确字数由 QML 侧对既有
整数口径精确派生（charCount − errorCharCount），不改后端 series
结构（占位行全量相等断言仍以旧字段集为准），也不用平均耗时反
推总耗时（avgMs 已取整 1 位，反推会引入误差）。

本轮锁死的规则：
- 正确字数单线（字，成功色，宽 2）：正确量是“越多越好”，故用
  成功色（与击键数图同款），不用警示色（警示色属于错误语义）；
  计数与百分比量纲不同，不合入错误率图（分图立场与 ADR-159 /
  ADR-207 一致），也不合入击键数图（总量与其中正确量是两个量，
  合图会把“练得多”与“练对得多”混成一条线）；错误字数图、
  错误率图与量纲分图一行未动；
- 断点语义与错误率图完全同款：横轴是自然日历下标（含占位天），
  无记录天不画点、不连线、不补 0，连续有记录天一段、孤立单日
  成段、全占位零段；门控只能是 hasRecord，不能是数值是否为 0——
  有记录且全错的天正确字数确为 0，画在 0 刻度上，与无记录天的
  空白可区分；把占位天画成 0 会谎称“那天练了且全错”；
- 轴底 5 字、1.15 裕度、刻度取整：字数没有天然上限，故不设错误率图
  那样的 100 轴顶上限；轴底 5 使全错天的 0 平线仍落在可见轴内；
- 设置页接线：正确字数图放在展示区最前、错误字数图之前，共享
  dailyCharHistoryLoaded 门控与同一 dailyCharHistorySeries——
  放在最前而不是三图之间是有意的：Phase 34 门禁锁死的五图相对
  顺序与区块计数原样不动，区间图仍在文本明细之后；先看练对量、
  再看错误量。
- 门禁演进（有意改动，非悄悄漂移）：Phase 34 收口与 Phase 34-part1
  的接线测试各有一处“展示区共五张图”的全局计数快照，本轮因图集
  有意扩为六张而将其更新为 6（见 ADR-217）；除该计数外，Phase 34
  的全部断言（五图相对顺序、区块计数、颜色、轴规则、卡片子串）
  原样不动，仍由原测试文件断言。

后端一行未动：领域 / Service / Adapter / Bridge / CLI 口径全部复用
ADR-204 / ADR-205，本轮只测新增的 QML 组件与设置页接线，以及
Loaded payload 的 series 仍满足正确字数图的输入契约（day /
charCount / errorCharCount / hasRecord）。不联网、不启动 UI。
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
CHART = REPO_ROOT / "src/qml/settings/DailyCharHistoryCorrectCountChart.qml"
ERROR_COUNT_CHART = REPO_ROOT / "src/qml/settings/DailyCharHistoryErrorCountChart.qml"
ERROR_CHART = REPO_ROOT / "src/qml/settings/DailyCharHistoryChart.qml"
METRIC_CHART = REPO_ROOT / "src/qml/settings/DailyCharHistoryMetricChart.qml"
RANGE_CHART = REPO_ROOT / "src/qml/settings/DailyCharHistoryRangeChart.qml"
QMLDIR = REPO_ROOT / "src/qml/settings/qmldir"
ADR = (
    REPO_ROOT
    / "docs"
    / "decisions"
    / "217-phase35-daily-char-history-correct-count-chart.md"
)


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
    """ADR-207 断点规则的可执行表述：按 hasRecord 切段。"""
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


def _correct_values(series: list[dict]) -> list[list[int]]:
    """正确字数 = charCount − errorCharCount，逐段展开。"""
    return [
        [d["charCount"] - d["errorCharCount"] for d in segment]
        for segment in _segments(series)
    ]


def _axis_max(values: list[float], floor: float = 5.0) -> int:
    return max(floor, math.ceil(max(values) * 1.15)) if values else int(floor)


# 关键种子：10-01（10 字全对）与 10-02（10 字全错）击键数同为 10——
# 击键数图上两天同高，正确字数图上一高（10）一零（0），这正是新图
# 的存在理由；10-04（100 字错 10 字）正确字数为 90。
_SEED = [
    _row(
        "2026-10-01",
        "的",
        count=10,
        errors=0,
        total_ms=2000.0,
        min_ms=150.0,
        max_ms=300.0,
    ),
    _row(
        "2026-10-02",
        "的",
        count=10,
        errors=10,
        total_ms=1000.0,
        min_ms=0.0,
        max_ms=500.0,
    ),
    _row(
        "2026-10-04",
        "的",
        count=100,
        errors=10,
        total_ms=20000.0,
        min_ms=150.0,
        max_ms=300.0,
    ),
]


def _history_payload(
    tmp_path: Path, start: str = "2026-10-01", end: str = "2026-10-05"
) -> dict:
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
    adapter.loadDailyCharHistory("的", start, end)
    assert len(captured) == 1
    return captured[0]


class TestCorrectCountChartComponent:
    def test_files_and_qmldir_registered(self) -> None:
        assert CHART.exists()
        assert ERROR_COUNT_CHART.exists()
        assert ERROR_CHART.exists()
        assert METRIC_CHART.exists()
        assert RANGE_CHART.exists()
        qmldir = QMLDIR.read_text(encoding="utf-8")
        assert (
            "DailyCharHistoryCorrectCountChart 254.0 "
            "DailyCharHistoryCorrectCountChart.qml" in qmldir
        )
        # qmldir 注册唯一：同名组件不得重复注册。
        assert qmldir.count("DailyCharHistoryCorrectCountChart") == 2  # 声明行 + 文件名

    def test_gap_semantics_in_source(self) -> None:
        text = CHART.read_text(encoding="utf-8")
        # 动态分段建线：先清旧线，再按段 createSeries。
        assert "removeAllSeries()" in text
        assert "createSeries(ChartView.SeriesTypeLine" in text
        # 无记录天只触发 flush，不 append：门控必须在 append 之前。
        assert "if (!_isRecordedPoint(item))" in text
        refresh = text.split("function _refreshSeries()")[1]
        assert refresh.index("if (!_isRecordedPoint(item))") < refresh.index(
            "segment.push"
        )
        assert "pointsVisible = true" in text
        # 全占位时不画空轴：hasData 只看有记录天，不是 series 长度。
        assert "if (_isRecordedPoint(series[i]))" in text
        assert "暂无有记录天，折线图无点可画（无记录天不画成 0）" in text
        # 只读 charCount / errorCharCount：其余数值口径不得出现在这里。
        assert "charCount" in text
        assert "errorCharCount" in text
        assert "errorRate" not in text
        assert "minMs" not in text
        assert "maxMs" not in text
        assert "avgMs" not in text

    def test_count_axis_and_colour(self) -> None:
        text = CHART.read_text(encoding="utf-8")
        # 正确语义用成功色（与击键数图同款），不用警示色（警示色属于
        # 错误语义，正确量没有“越少越好”语义）。
        assert "systemSuccessColor" in text
        assert "systemCriticalColor" not in text
        # 轴底 5 字、1.15 裕度、刻度取整；字数无天然上限，不设 100 封顶。
        assert "property real axisMax: Math.max(5, Math.ceil(maxValue * 1.15))" in text
        assert "Math.min(100" not in text
        assert 'labelFormat: "%d"' in text
        # 正确字数由击键数减错误字数精确派生，不读其余口径。
        assert "correctCount" in text
        assert "_boundedValue(item.charCount, 0, 1000000000)" in text
        assert "_boundedValue(item.errorCharCount, 0, 1000000000)" in text
        assert "正确字数（字）" in text


class TestSectionWiring:
    def test_correct_count_first_and_preserved_orders(self) -> None:
        text = SECTION.read_text(encoding="utf-8")
        correct_pos = text.index("DailyCharHistoryCorrectCountChart {")
        count_pos = text.index("DailyCharHistoryErrorCountChart {")
        error_pos = text.index("DailyCharHistoryChart {")
        avg_pos = text.index('metricField: "avgMs"', error_pos)
        key_pos = text.index('metricField: "charCount"', error_pos)
        detail_pos = text.index("text: dailyCharHistorySeriesText", error_pos)
        range_pos = text.index("DailyCharHistoryRangeChart {", detail_pos)
        status_pos = text.index("text: dailyCharHistoryStatusText", range_pos)
        # 新图在展示区最前、错误字数图之前；Phase 34 锁死的五图顺序与
        # 区块计数原样不动：错误字数 → 错误率 → 平均耗时 → 击键数 →
        # 文本明细，区间图仍在文本明细之后。
        assert correct_pos < count_pos < error_pos < avg_pos < key_pos < detail_pos
        block = text[correct_pos:detail_pos]
        assert block.count("DailyCharHistoryCorrectCountChart {") == 1
        assert block.count("DailyCharHistoryErrorCountChart {") == 1
        assert block.count("DailyCharHistoryChart {") == 1
        assert block.count("DailyCharHistoryMetricChart {") == 2
        assert block.count("historySeries: dailyCharHistorySeries") == 5
        assert block.count("Layout.preferredHeight: 212") == 5
        # Phase 34 的区块（错误字数图起）计数原样不动：新图只加在前面。
        old_block = text[count_pos:detail_pos]
        assert old_block.count("DailyCharHistoryErrorCountChart {") == 1
        assert old_block.count("DailyCharHistoryChart {") == 1
        assert old_block.count("DailyCharHistoryMetricChart {") == 2
        assert old_block.count("historySeries: dailyCharHistorySeries") == 4
        assert old_block.count("Layout.preferredHeight: 212") == 4
        # 区间图仍在文本明细之后、状态行之前，位置未被新图顶走。
        assert detail_pos < range_pos < status_pos
        # 展示区共七张图、同门控、同一 series、等高 212（Phase 36-part1
        # 起总耗时图追加在区间图之后，见 ADR-219）。
        assert text.count("historySeries: dailyCharHistorySeries") == 7
        assert text.count("Layout.preferredHeight: 212") >= 6
        # 柱状图实例仍为 6：本轮加的是折线图，不是柱状图。
        assert text.count("DailyRankingBarChart {") == 6

    def test_card_description_mentions_correct_count_chart(self) -> None:
        text = SECTION.read_text(encoding="utf-8")
        # Phase 31 / Phase 33 / Phase 34 的描述子串原样保留（门禁未动），
        # 新图以“正确字数折线图”追加在展示区描述之首，不改写旧子串。
        assert "错误率折线图、平均耗时折线图、击键数折线图加逐日文本明细" in text
        assert "另有耗时区间图" in text
        assert "错误字数折线图" in text
        assert "先看绝对错误量" in text
        assert "正确字数折线图" in text
        assert "先看练对量" in text


class TestPayloadContract:
    def test_series_fields_and_correct_values(self, tmp_path: Path) -> None:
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
        # 后端一行未动：占位行仍是旧字段集的全量相等断言。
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
        # 同击键数、不同正确量：击键数图上 10-01 与 10-02 同高，
        # 正确字数图上一高（10）一零（0）。
        assert by_day["2026-10-01"]["charCount"] == 10
        assert by_day["2026-10-02"]["charCount"] == 10
        assert by_day["2026-10-01"]["errorCharCount"] == 0
        assert by_day["2026-10-02"]["errorCharCount"] == 10
        # 全错天：正确字数 0 但 hasRecord 为真——0 是真实点，不是占位。
        assert by_day["2026-10-02"]["hasRecord"] is True
        # 断点分段：两段（10-01~10-02、孤立 10-04），占位天 10-03 / 10-05 不成点。
        assert [[d["day"] for d in s] for s in _segments(series)] == [
            ["2026-10-01", "2026-10-02"],
            ["2026-10-04"],
        ]
        assert _correct_values(series) == [[10, 0], [90]]
        # 轴顶规则：最大正确字数 90 → ceil(90 * 1.15) = 104，轴底 5 不起作用。
        assert _axis_max([90, 10, 0]) == 104

    def test_all_wrong_day_zero_is_real_point(self, tmp_path: Path) -> None:
        # 全错天：正确字数 0 但 hasRecord 为真——0 是真实点，不是占位。
        repo = SqliteCharStatsRepository(db_path=str(tmp_path / "c.db"))
        try:
            repo.init_db()
            repo.add_daily_batch(
                [_row("2026-10-01", "的", count=10, errors=10, total_ms=1000.0)]
            )
        finally:
            repo.close()
        service = CharStatsService(
            repository=SqliteCharStatsRepository(db_path=str(tmp_path / "c.db"))
        )
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured: list[dict] = []
        adapter.charStatsDailyCharHistoryLoaded.connect(captured.append)
        adapter.loadDailyCharHistory("的", "2026-10-01", "2026-10-01")
        assert len(captured) == 1
        series = captured[0]["series"]
        assert len(series) == 1
        assert series[0]["charCount"] - series[0]["errorCharCount"] == 0
        assert series[0]["hasRecord"] is True
        assert _segments(series) == [series]
        # 全错天轴顶：最大值 0 → 轴底 5 兜底，平线仍落在可见轴内。
        assert _axis_max([0]) == 5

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


class TestAdr:
    def test_adr_exists_and_states_placement_and_rationale(self) -> None:
        assert ADR.exists()
        text = ADR.read_text(encoding="utf-8")
        assert "Phase 35-part1" in text
        assert "charCount" in text
        assert "errorCharCount" in text
        assert "展示区最前" in text
        assert "先看练对量" in text
