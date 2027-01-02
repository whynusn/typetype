"""按日质量趋势分图（Phase 10-part2，见 ADR-159）。

ADR-158 明确不把错误率 / 平均耗时与计数共轴（百分比与毫秒
量纲不同，共轴会失真），只留“另立项双轴或分图”一条路。本轮
走分图：新增 settings/DailyTrendMetricChart.qml 通用单指标组件，
CharStatsSyncSection 趋势展示区按指标各实例化一份——错误率图
与平均耗时图，共享 Phase 9-part2 已下发的同一 days 列表与
dailyTrendLoaded 门控；后端（领域 / Service / Adapter /
Bridge）一行未动，新增的只是组件与展示区的接线。

测试分三层，均不联网、不启动 UI：
- 领域口径：build_daily_totals 多日输出的 error_rate / avg_ms
  与单日项口径一致、只含当日有日行的天（缺失的天不出现，
  图表不得凭空补 0）；
- Adapter 往返：真实 SQLite 库跑通 buildDailyTrend，payload 的
  days 每项都含分图消费的 day / error_rate / avg_ms；
- QML 静态契约：组件存在且注册进 settings/qmldir、单
  LineSeries 按 metricField 取值（不碰计数项）、自定义横轴
  标签、空态占位、Section 展示区两份实例化（错误率在前、
  平均耗时在后、均在计数图之后、文本明细之前）与 Loaded /
  Failed 处理函数的接线（真实加载由 tests/ui_probe 冒烟覆盖）；
  ADR-159 存在且立项正确。
"""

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
ADR = REPO_ROOT / "docs/decisions/159-phase10-daily-trend-metric-chart.md"


def _handler_body(qml: str, handler: str) -> str:
    start = qml.index(f"function {handler}(")
    try:
        end = qml.index("function ", start + 1)
    except ValueError:
        end = len(qml)
    return qml[start:end]


class TestMetricInputContract:
    def test_daily_totals_error_rate_and_avg_ms_in_order(self):
        rows = [
            DailyCharStat(
                day="2026-10-30",
                char="的",
                char_count=10,
                error_char_count=1,
                total_ms=2500.0,
            ),
            DailyCharStat(
                day="2026-11-01",
                char="的",
                char_count=20,
                error_char_count=2,
                total_ms=5000.0,
            ),
            DailyCharStat(
                day="2026-10-30",
                char="是",
                char_count=5,
                error_char_count=0,
                total_ms=1000.0,
            ),
        ]
        totals = build_daily_totals(rows)
        # 10-31 无日行：不得出现，更不得补 0。
        assert [t["day"] for t in totals] == ["2026-10-30", "2026-11-01"]
        assert totals[0]["error_rate"] == 6.7
        assert totals[0]["avg_ms"] == 233.3
        assert totals[1]["error_rate"] == 10.0
        assert totals[1]["avg_ms"] == 250.0
        for item in totals:
            assert {"day", "error_rate", "avg_ms"} <= set(item)

    def test_adapter_trend_payload_carries_metric_fields(self, tmp_path: Path):
        repo = SqliteCharStatsRepository(db_path=str(tmp_path / "a.db"))
        service = CharStatsService(repository=repo)
        for _ in range(9):
            service.accumulate("的", 250.0, False)
        service.accumulate("的", 250.0, True)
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
        assert days[0]["error_rate"] == 10.0
        # 错键一次加 500ms 防瞬时按错口径（DailyCharStat.accumulate
        # 与累计口径一致）：(9×250 + (250+500)) / 10 = 300.0。
        assert days[0]["avg_ms"] == 300.0


class TestMetricChartQmlContract:
    def test_metric_chart_component_and_registration(self):
        assert CHART.exists(), "settings/DailyTrendMetricChart.qml 应存在"
        qml = CHART.read_text(encoding="utf-8")
        assert "import QtCharts" in qml
        assert "property string metricField" in qml
        # 分图只画一线：恰好一个 LineSeries，按 metricField 动态取值。
        assert qml.count("LineSeries {") == 1
        assert "metricSeries" in qml
        assert "d[metricField]" in qml
        assert '"error_rate"' in qml
        assert '"avg_ms"' in qml
        assert 'qsTr("错误率")' in qml
        assert 'qsTr("平均耗时")' in qml
        assert "systemCriticalColor" in qml
        assert "primaryColor" in qml
        assert "pointsVisible: true" in qml
        assert "legend.visible: false" in qml
        assert "EmptyState" in qml
        assert "该区间内暂无日记录" in qml
        # 折线点横坐标按下标落点，不照搬柱状图的 (i + 0.5) / n 居中；
        # displayDays 未就绪时本地兜底为空列表，不刷 undefined 警告。
        assert "(n - 1)" in qml
        assert "displayDays || []" in qml
        # 轴底分量纲：错误率 5%、平均耗时 10ms，各自 1.15 裕度；
        # 不同字数（Phase 37-part1，见 ADR-221）走 5 字底线、
        # 刻度取整（%d），其余仍一位小数。
        assert 'metricField === "avg_ms" ? 10 : 5' in qml
        assert "Math.ceil(maxValue * 1.15)" in qml
        assert 'metricField === "distinct_chars" ? "%d" : "%.1f"' in qml
        # 分图组件不得硬编码计数项：计数仍只由 DailyTrendChart 画。
        assert "total_keystrokes" not in qml
        assert "total_errors" not in qml
        qmldir = QMLDIR.read_text(encoding="utf-8")
        assert "DailyTrendMetricChart 254.0 DailyTrendMetricChart.qml" in qmldir

    def test_section_wires_two_metric_charts_in_order(self):
        qml = SECTION.read_text(encoding="utf-8")
        # 门禁演进（Phase 37-part1，见 ADR-221）：分图集有意扩为
        # 三张，计数 2→3、顺序扩为错误率 → 平均耗时 → 不同字数；
        # 门禁演进（Phase 38-part1，见 ADR-223）：分图集有意扩为
        # 四张，计数 3→4、顺序扩为错误率 → 平均耗时 → 不同字数 →
        # 当日总耗时；旧三图相对顺序与门控断言原样不动。
        assert qml.count("DailyTrendMetricChart {") == 4
        count_idx = qml.index("DailyTrendChart {")
        first = qml.index("DailyTrendMetricChart {")
        second = qml.index("DailyTrendMetricChart {", first + 1)
        third = qml.index("DailyTrendMetricChart {", second + 1)
        fourth = qml.index("DailyTrendMetricChart {", third + 1)
        text_idx = qml.index("text: dailyTrendText")
        # 顺序：计数图 → 错误率图 → 平均耗时图 → 不同字数图 →
        # 当日总耗时图 → 逐日文本明细。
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


class TestPhase10Adr:
    def test_adr_159_exists_and_scopes_metric_charts_only(self):
        assert ADR.exists(), "ADR-159 应存在"
        text = ADR.read_text(encoding="utf-8")
        assert "按日质量趋势分图" in text
        assert "DailyTrendMetricChart" in text
        assert "error_rate" in text
        assert "avg_ms" in text
        assert "分图" in text
        assert "不共轴" in text
        assert "不补 0" in text
