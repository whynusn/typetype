"""按日趋势当日总耗时分图（Phase 38-part1，见 ADR-223）。

Phase 37 收口后，按日趋势展示区已有计数图与三张分图（错误率 /
平均耗时 / 不同字数），但“那天为全部字总共花了多久”仍无一张图：
平均耗时图只给单次快慢——同均速的两天（100 次 × 250ms 与
10 次 × 250ms，平均耗时图上同高 250ms）在总投入上差一个数量级
（25000ms 对 2500ms），只能靠文本明细心算；领域侧
build_daily_totals 本来就在函数内算出 total_ms（用于算 avg_ms），
却在返回前丢弃。本轮把该量补齐为一张分图：单日项新增 total_ms
（当日原值加总，1 位小数），通用单指标组件 DailyTrendMetricChart
加 total_ms 分支，设置页趋势展示区按指标再实例化一份；Adapter /
Bridge / Service 不新增接口（趋势 payload 本就是 days 列表原样
下发，查看与导出同一来源），CLI daily --out 同步多出 total_ms
一项（加法字段，不改既有字段口径）。

本轮锁死的规则：
- 总耗时单线（ms，主色，宽 2）：时长量不合入平均耗时图（平均与
  总量是两个量）、不合入计数图共轴（时长与次数量纲不同）、不合入
  错误率图（时长不是百分比），分图立场与 ADR-159 / ADR-221 一致；
- 轴底 10ms、1.15 裕度、刻度一位小数（%.1f）：毫秒无天然上限，
  故不设 100 轴顶；轴底 10ms 与平均耗时分图同款；一位小数与
  total_ms 的 1 位口径一致；
- 趋势语义与既有四图完全同款：X 轴只含 days 里有日行的天，无记录
  的天不进图、不补 0；单日只有一点时 pointsVisible 保证该点仍可见；
  空区间显示同款“暂无日记录”占位，不画空轴；
- 设置页接线：总耗时图放在不同字数图之后、逐日文本明细之前，
  共享 dailyTrendLoaded 门控与同一 dailyTrendDays 列表，高度 212——
  放在最后而不是平均耗时图之间，是有意的：Phase 10 / Phase 37 门禁
  锁死的四图相对顺序原样不动，新图只作同一展示区内的补充。
- 门禁演进（有意改动，非悄悄漂移）：Phase 10-part2、Phase 10 收口、
  Phase 37-part1、Phase 37 收口的接线测试中“共三张分图”的全局计数
  快照同步更新为 4，顺序断言同步扩为错误率 → 平均耗时 → 不同字数
  → 当日总耗时；除计数与顺序外，旧断言原样不动。
- 逐日文本明细本轮不动：总耗时是图的新视图，不是文本明细的既有
  口径；查看 payload、导出文件与新图三处一致即可。
"""

import json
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
ADR = REPO_ROOT / "docs/decisions/223-phase38-daily-trend-total-time-chart.md"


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


def _axis_max(values: list[float], floor: float = 10.0) -> int:
    return max(floor, math.ceil(max(values) * 1.15)) if values else int(floor)


def _handler_body(qml: str, handler: str) -> str:
    start = qml.index(f"function {handler}(")
    try:
        end = qml.index("function ", start + 1)
    except ValueError:
        end = len(qml)
    return qml[start:end]


class TestTotalTimeInputContract:
    def test_daily_totals_same_avg_ms_differ_in_total_ms(self):
        # 两天平均耗时同为 250.0ms，但总投入差一个数量级：
        # 10-30 练 100 次 × 250ms，11-01 练 10 次 × 250ms。
        # 平均耗时图上两天同高，总耗时图上必须一高一低——
        # 这正是本轮要补的区分度。
        rows = [_row("2026-10-30", "的", count=100, total_ms=25000.0)]
        rows += [_row("2026-11-01", "是", count=10, total_ms=2500.0)]
        totals = build_daily_totals(rows)
        assert [t["day"] for t in totals] == ["2026-10-30", "2026-11-01"]
        assert totals[0]["avg_ms"] == 250.0
        assert totals[1]["avg_ms"] == 250.0
        assert totals[0]["total_ms"] == 25000.0
        assert totals[1]["total_ms"] == 2500.0
        # 轴规则：最大值 25000 → ceil(25000 × 1.15) = 28750；
        # 轴底 10ms 与平均耗时分图同款。
        assert _axis_max([t["total_ms"] for t in totals]) == 28750
        assert _axis_max([2500.0]) == 2875

    def test_daily_totals_total_ms_is_sum_rounded_to_one_decimal(self):
        # 同日多字原值加总、保留 1 位小数：不是 avg_ms 反推
        # （avg_ms 已取整 1 位，反推会引入误差）。
        rows = [
            _row("2026-11-01", "的", count=10, total_ms=1000.04),
            _row("2026-11-01", "是", count=10, total_ms=234.52),
        ]
        totals = build_daily_totals(rows)
        assert len(totals) == 1
        assert totals[0]["total_ms"] == 1234.6
        assert totals[0]["avg_ms"] == 61.7

    def test_daily_totals_missing_day_not_padded(self):
        rows = [_row("2026-10-30", "的"), _row("2026-11-01", "是")]
        totals = build_daily_totals(rows)
        # 10-31 无日行：不得出现，更不得补 0ms 天进图。
        assert [t["day"] for t in totals] == ["2026-10-30", "2026-11-01"]
        assert all("total_ms" in t for t in totals)

    def test_adapter_trend_payload_and_export_carry_total_ms(self, tmp_path: Path):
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
        assert days[0]["total_ms"] == 500.0
        assert days[0]["avg_ms"] == 250.0
        assert days[0]["total_keystrokes"] == 2
        # 查看 → 导出往返同源：导出文件里的 days 与查看 payload
        # 逐项一致（同一 daily_totals 口径，重新聚合而非缓存）。
        out = tmp_path / "trend.json"
        adapter.exportDailyTrend(str(out))
        exported = json.loads(out.read_text(encoding="utf-8"))
        assert exported["days"][0]["total_ms"] == days[0]["total_ms"]
        assert exported["days"][0]["avg_ms"] == days[0]["avg_ms"]
        assert exported["days"][0]["distinct_chars"] == 2


class TestTotalTimeChartQmlContract:
    def test_metric_chart_supports_total_ms_branch(self):
        assert CHART.exists(), "settings/DailyTrendMetricChart.qml 应存在"
        qml = CHART.read_text(encoding="utf-8")
        assert "import QtCharts" in qml
        assert "property string metricField" in qml
        # 分图仍只画一线：恰好一个 LineSeries，按 metricField 动态取值。
        assert qml.count("LineSeries {") == 1
        assert "metricSeries" in qml
        assert "d[metricField]" in qml
        assert '"total_ms"' in qml
        assert 'qsTr("当日总耗时")' in qml
        assert 'qsTr("ms")' in qml
        assert "primaryColor" in qml
        # 旧四指标的分支原样不动：错误率警示色、平均耗时主色、
        # 不同字数成功色与取整刻度。
        assert '"error_rate"' in qml
        assert '"avg_ms"' in qml
        assert '"distinct_chars"' in qml
        assert "systemCriticalColor" in qml
        assert "systemSuccessColor" in qml
        assert "pointsVisible: true" in qml
        assert "legend.visible: false" in qml
        assert "EmptyState" in qml
        assert "该区间内暂无日记录" in qml
        assert "(n - 1)" in qml
        assert "displayDays || []" in qml
        # 轴底分量纲：毫秒量（平均耗时 / 当日总耗时）10ms，其余
        # （错误率 5%、不同字数 5 字）走 5 底线；各自 1.15 裕度；
        # 刻度一位小数只属非字数分支（总耗时 %.1f，与 1 位口径一致）。
        assert 'metricField === "total_ms" ? 10' in qml
        assert 'metricField === "avg_ms" ? 10 : 5' in qml
        assert "Math.ceil(maxValue * 1.15)" in qml
        assert 'metricField === "distinct_chars" ? "%d" : "%.1f"' in qml
        # 分图组件不得硬编码计数项：计数仍只由 DailyTrendChart 画。
        assert "total_keystrokes" not in qml
        assert "total_errors" not in qml
        qmldir = QMLDIR.read_text(encoding="utf-8")
        assert "DailyTrendMetricChart 254.0 DailyTrendMetricChart.qml" in qmldir

    def test_section_wires_four_metric_charts_in_order(self):
        qml = SECTION.read_text(encoding="utf-8")
        assert qml.count("DailyTrendMetricChart {") == 4
        count_idx = qml.index("DailyTrendChart {")
        first = qml.index("DailyTrendMetricChart {")
        second = qml.index("DailyTrendMetricChart {", first + 1)
        third = qml.index("DailyTrendMetricChart {", second + 1)
        fourth = qml.index("DailyTrendMetricChart {", third + 1)
        text_idx = qml.index("text: dailyTrendText")
        # 顺序：计数图 → 错误率图 → 平均耗时图 → 不同字数图 →
        # 当日总耗时图 → 逐日文本明细；旧四图相对顺序原样不动，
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


class TestPhase38Adr:
    def test_adr_223_exists_and_scopes_total_time_chart_only(self):
        assert ADR.exists(), "ADR-223 应存在"
        text = ADR.read_text(encoding="utf-8")
        assert "按日趋势当日总耗时分图" in text
        assert "DailyTrendMetricChart" in text
        assert "total_ms" in text
        assert "当日总耗时" in text
        assert "分图" in text
        assert "不共轴" in text
        assert "不补 0" in text
