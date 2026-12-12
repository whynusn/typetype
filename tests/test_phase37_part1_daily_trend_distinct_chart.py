"""按日趋势不同字数分图（Phase 37-part1，见 ADR-221）。

Phase 36 收口后，按日趋势展示区已有计数图（击键 / 错误双线）与
两张质量分图（错误率 / 平均耗时），但“每天到底练了多少个不同的
字”仍无一张图：击键数图只给总量——总量相同的两天（100 次全练
同一个字，与 10 个字各练 10 次）在击键数图上同高，广度只能靠逐
日文本明细里的“当日字数”逐行看；错误率与平均耗时图只给质量，
广度同样被掩盖。本轮把该量补齐为一张分图，不新增任何统计口径、
载体格式、合并语义与后端接口：后端（领域 / Service / Adapter /
Bridge / CLI）一行未动，只给通用单指标组件 DailyTrendMetricChart
加第三个 metricField 取值分支，并在设置页趋势展示区按指标再实例
化一份；不同字数由 build_daily_totals 本来就下发的 distinct_chars
原值直取，不派生、不反推。

本轮锁死的规则：
- 不同字数单线（字，成功色，宽 2）：广度是“越多越好”，故用成功
  色（与历史击键数图的计数语义同款），不用警示色（警示色属于
  错误语义）与主色（主色已是平均耗时线）；字数与百分比 / 毫秒
  量纲不同，不合入错误率图或平均耗时图（分图立场与 ADR-159 /
  ADR-207 一致），也不合入计数图共轴（广度与总量是两个量，合图
  会把“练得多”与“练得广”混成一条线）；
- 轴底 5 字、1.15 裕度、刻度取整（%d）：字数没有天然上限，故不
  设错误率图那样的 100 轴顶上限；轴底 5 使小广度天仍落在可见轴
  内；刻度取整是因为不同字数是整数计数，%.1f 会画出“2.5 个字”
  这种不存在的值；
- 趋势语义与既有三图完全同款：X 轴只含 days 里有日行的天，无记
  录的天不进图、不补 0（与 ADR-154 一致）；单日只有一点时
  pointsVisible 保证该点仍可见；空区间显示同款“暂无日记录”
  占位，不画空轴；
- 设置页接线：不同字数图放在平均耗时图之后、逐日文本明细之前，
  共享 dailyTrendLoaded 门控与同一 dailyTrendDays 列表——放在最后
  而不是两张质量分图之间，是有意的：Phase 10 门禁锁死的三图相对
  顺序原样不动，新图只作同一展示区内的补充；先看总量与质量，
  再看广度。
- 门禁演进（有意改动，非悄悄漂移）：Phase 10-part2 与 Phase 10
  收口的接线测试各有一处“展示区共两张分图”的全局计数快照，本
  轮因分图集有意扩为三张而将其更新为 3（顺序断言同步扩为错误率
  → 平均耗时 → 不同字数）；除该计数与顺序外，Phase 10 的全部断
  言（计数图与两张质量分图的颜色、轴规则、门控、失败隔离）原样
  不动，仍由原测试文件断言。

后端一行未动：领域 / Service / Adapter / Bridge / CLI 口径全部复用
ADR-154 / ADR-158 / ADR-159，本轮只测新增的指标分支与设置页接
线，以及 Loaded payload 的 days 仍满足不同字数图的输入契约（day /
distinct_chars）。不联网、不启动 UI。
"""

import math
from pathlib import Path

from src.backend.domain.services.char_daily_report import build_daily_totals
from src.backend.domain.services.char_stats_service import CharStatsService
from src.backend.integration.sqlite_char_stats_repository import (
    SqliteCharStatsRepository,
)
from src.backend.models.entity.char_daily_stat import DailyCharStat
from src.backend.presentation.adapters.char_stats_adapter import CharStatsAdapter
from tests.sync_thread_pool import SyncThreadPool

REPO_ROOT = Path(__file__).resolve().parents[1]
CHART = REPO_ROOT / "src/qml/settings/DailyTrendMetricChart.qml"
SECTION = REPO_ROOT / "src/qml/settings/CharStatsSyncSection.qml"
PAGE = REPO_ROOT / "src/qml/pages/SettingsPage.qml"
QMLDIR = REPO_ROOT / "src/qml/settings/qmldir"
ADR = REPO_ROOT / "docs/decisions/221-phase37-daily-trend-distinct-chart.md"


def _row(
    day: str,
    char: str,
    count: int = 10,
    errors: int = 0,
    total_ms: float = 2000.0,
) -> DailyCharStat:
    return DailyCharStat(
        day=day,
        char=char,
        char_count=count,
        error_char_count=errors,
        total_ms=total_ms,
    )


def _axis_max(values: list[int], floor: float = 5.0) -> int:
    return max(floor, math.ceil(max(values) * 1.15)) if values else int(floor)


def _handler_body(qml: str, handler: str) -> str:
    start = qml.index(f"function {handler}(")
    try:
        end = qml.index("function ", start + 1)
    except ValueError:
        end = len(qml)
    return qml[start:end]


class TestDistinctInputContract:
    def test_daily_totals_distinct_chars_same_keystrokes_differ(self):
        # 两天击键总量同为 100，但广度不同：10-30 只练 1 个字，
        # 11-01 练 10 个字各 10 次。击键数图上两天同高，不同字数
        # 图上必须一低一高——这正是本轮要补的区分度。
        rows = [_row("2026-10-30", "的", count=100)]
        rows += [_row("2026-11-01", chr(0x4E00 + i), count=10) for i in range(10)]
        totals = build_daily_totals(rows)
        assert [t["day"] for t in totals] == ["2026-10-30", "2026-11-01"]
        assert totals[0]["total_keystrokes"] == 100
        assert totals[1]["total_keystrokes"] == 100
        assert totals[0]["distinct_chars"] == 1
        assert totals[1]["distinct_chars"] == 10
        # 轴规则：最大值 10 → ceil(10 × 1.15) = 12；小广度天
        # 的轴底 5 兜底，不画成 0 轴。
        assert _axis_max([t["distinct_chars"] for t in totals]) == 12
        assert _axis_max([1]) == 5

    def test_daily_totals_missing_day_not_padded(self):
        rows = [_row("2026-10-30", "的"), _row("2026-11-01", "是")]
        totals = build_daily_totals(rows)
        # 10-31 无日行：不得出现，更不得补 0 字进图。
        assert [t["day"] for t in totals] == ["2026-10-30", "2026-11-01"]
        assert all(t["distinct_chars"] == 1 for t in totals)

    def test_adapter_trend_payload_carries_distinct_chars(self, tmp_path: Path):
        repo = SqliteCharStatsRepository(db_path=str(tmp_path / "a.db"))
        service = CharStatsService(repository=repo)
        service.accumulate("的", 250.0, False)
        service.accumulate("是", 250.0, False)
        service.flush()
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured: dict[str, list] = {"loaded": [], "failed": []}
        adapter.charStatsDailyTrendLoaded.connect(captured["loaded"].append)
        adapter.charStatsDailyTrendFailed.connect(captured["failed"].append)
        adapter.buildDailyTrend()
        assert captured["failed"] == []
        assert len(captured["loaded"]) == 1
        days = captured["loaded"][0]["days"]
        assert len(days) == 1
        assert days[0]["distinct_chars"] == 2
        assert days[0]["total_keystrokes"] == 2


class TestDistinctChartQmlContract:
    def test_metric_chart_supports_distinct_chars_branch(self):
        assert CHART.exists(), "settings/DailyTrendMetricChart.qml 应存在"
        qml = CHART.read_text(encoding="utf-8")
        assert "import QtCharts" in qml
        assert "property string metricField" in qml
        # 分图仍只画一线：恰好一个 LineSeries，按 metricField 动态取值。
        assert qml.count("LineSeries {") == 1
        assert "metricSeries" in qml
        assert "d[metricField]" in qml
        assert '"distinct_chars"' in qml
        assert 'qsTr("不同字数")' in qml
        assert 'qsTr("字")' in qml
        assert "systemSuccessColor" in qml
        # 旧两指标的分支原样不动：错误率警示色、平均耗时主色。
        assert '"error_rate"' in qml
        assert '"avg_ms"' in qml
        assert "systemCriticalColor" in qml
        assert "primaryColor" in qml
        assert "pointsVisible: true" in qml
        assert "legend.visible: false" in qml
        assert "EmptyState" in qml
        assert "该区间内暂无日记录" in qml
        assert "(n - 1)" in qml
        assert "displayDays || []" in qml
        # 轴底分量纲：平均耗时 10ms，其余（错误率 5%、不同字数
        # 5 字）走 5 底线；各自 1.15 裕度；字数刻度取整。
        assert 'metricField === "avg_ms" ? 10 : 5' in qml
        assert "Math.ceil(maxValue * 1.15)" in qml
        assert 'metricField === "distinct_chars" ? "%d" : "%.1f"' in qml
        # 分图组件不得硬编码计数项：计数仍只由 DailyTrendChart 画。
        assert "total_keystrokes" not in qml
        assert "total_errors" not in qml
        qmldir = QMLDIR.read_text(encoding="utf-8")
        assert "DailyTrendMetricChart 254.0 DailyTrendMetricChart.qml" in qmldir

    def test_section_wires_three_metric_charts_in_order(self):
        qml = SECTION.read_text(encoding="utf-8")
        # 门禁演进（Phase 38-part1，见 ADR-223）：分图集有意扩为
        # 四张，计数 3→4、顺序扩为错误率 → 平均耗时 → 不同字数 →
        # 当日总耗时；旧三图相对顺序原样不动。
        assert qml.count("DailyTrendMetricChart {") == 4
        count_idx = qml.index("DailyTrendChart {")
        first = qml.index("DailyTrendMetricChart {")
        second = qml.index("DailyTrendMetricChart {", first + 1)
        third = qml.index("DailyTrendMetricChart {", second + 1)
        fourth = qml.index("DailyTrendMetricChart {", third + 1)
        text_idx = qml.index("text: dailyTrendText")
        # 顺序：计数图 → 错误率图 → 平均耗时图 → 不同字数图 →
        # 当日总耗时图 → 逐日文本明细；旧三图相对顺序原样不动，
        # 新图只追加在后。
        assert count_idx < first < second < third < fourth < text_idx
        assert '"error_rate"' in qml[first : first + 500]
        assert '"avg_ms"' in qml[second : second + 500]
        assert '"distinct_chars"' in qml[third : third + 500]
        assert '"total_ms"' in qml[fourth : fourth + 500]
        for block in (
            qml[first : first + 500],
            qml[second : second + 500],
            qml[third : third + 500],
            qml[fourth : fourth + 500],
        ):
            assert "trendDays: dailyTrendDays" in block
            assert "Layout.preferredHeight: 212" in block
        # 四张分图都在 dailyTrendLoaded 门控的展示区内（与计数图
        # 同区），失败时整区隐藏、不残留旧图。
        display = qml[qml.index("visible: dailyTrendLoaded") :]
        display = display[: display.index("dailyTrendStatusText")]
        assert display.count("DailyTrendMetricChart {") == 4
        loaded = _handler_body(qml, "onCharStatsDailyTrendLoaded")
        assert "dailyTrendDays = _cleanEntries(data.days, 366)" in loaded
        failed = _handler_body(qml, "onCharStatsDailyTrendFailed")
        assert "dailyTrendLoaded = false" in failed
        assert "dailyTrendDays = []" in failed
        # SettingsPage 只实例化区块，不直引新组件（区块自包含）。
        page = PAGE.read_text(encoding="utf-8")
        assert "CharStatsSyncSection {" in page
        assert "DailyTrendMetricChart" not in page


class TestPhase37Adr:
    def test_adr_221_exists_and_scopes_distinct_chart_only(self):
        assert ADR.exists(), "ADR-221 应存在"
        text = ADR.read_text(encoding="utf-8")
        assert "按日趋势不同字数分图" in text
        assert "DailyTrendMetricChart" in text
        assert "distinct_chars" in text
        assert "不同字数" in text
        assert "分图" in text
        assert "不共轴" in text
        assert "不补 0" in text
