"""Phase 38 完成宣告收口门禁（见 ADR-224）。

审计 Phase 38 的既定范围是否全部落地：part1 按日趋势当日总耗时
分图（build_daily_totals 单日项新增 total_ms——当日原值加总、
1 位小数、非 avg_ms 反推；通用单指标组件 DailyTrendMetricChart
加 total_ms 分支，设置页趋势展示区按指标再实例化一份，不同字数
图之后、逐日文本明细之前）。Phase 38 本身不新增统计口径之外的
后端入口：总耗时只是 build_daily_totals 本来就在函数内算出、
用于算 avg_ms 却在返回前丢弃的量，故收口门禁除静态界面契约外，
还用真实 SQLite 库、经 CharStatsAdapter 信号跑通趋势的
“查看 → 导出”往返，证明总耗时图所画的数据与导出文件同源同口径。
不联网、不启动 UI；QML 真实加载由 tests/ui_probe 冒烟覆盖。

编号说明：Phase 38 的 ADR 是连续的——223（part1），本收口为 224。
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
TREND_CHART = REPO_ROOT / "src/qml/settings/DailyTrendChart.qml"
SECTION = REPO_ROOT / "src/qml/settings/CharStatsSyncSection.qml"
PAGE = REPO_ROOT / "src/qml/pages/SettingsPage.qml"
QMLDIR = REPO_ROOT / "src/qml/settings/qmldir"
PART1_TEST = REPO_ROOT / "tests/test_phase38_part1_daily_trend_total_time_chart.py"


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


def _read_adr(number: int) -> str:
    matches = sorted((REPO_ROOT / "docs" / "decisions").glob(f"{number}-*.md"))
    assert len(matches) == 1, f"ADR-{number} 必须恰有一篇"
    return matches[0].read_text(encoding="utf-8")


def _handler_body(qml: str, handler: str) -> str:
    start = qml.index(f"function {handler}(")
    try:
        end = qml.index("function ", start + 1)
    except ValueError:
        end = len(qml)
    return qml[start:end]


def _capture(adapter: CharStatsAdapter) -> dict[str, list]:
    captured: dict[str, list] = {
        "loaded": [],
        "failed": [],
        "exported": [],
        "export_failed": [],
    }
    adapter.charStatsDailyTrendLoaded.connect(captured["loaded"].append)
    adapter.charStatsDailyTrendFailed.connect(captured["failed"].append)
    adapter.charStatsDailyTrendExported.connect(captured["exported"].append)
    adapter.charStatsDailyTrendExportFailed.connect(captured["export_failed"].append)
    return captured


class TestPhase38Adrs:
    def test_part1_and_closure_adrs_exist(self):
        part1 = _read_adr(223)
        assert "按日趋势当日总耗时分图" in part1
        assert "total_ms" in part1
        closure = _read_adr(224)
        assert "完成" in closure
        assert "当日总耗时" in closure
        # 收口 ADR 必须明言仍未做的两项，不许把阻塞项写成已完成。
        assert "多设备水位同步" in closure
        assert "52dazi" in closure

    def test_part1_test_file_still_present(self):
        assert PART1_TEST.exists(), "Phase 38-part1 测试文件必须仍在"


class TestTotalTimeInvariants:
    def test_same_avg_ms_differ_in_total_ms_chart(self):
        # 两天平均耗时同为 250ms，但总投入差一个数量级：10-30
        # 练 100 次共 25000ms，11-01 练 10 次共 2500ms。平均耗时
        # 图上两天同高，总耗时图上必须一低一高——收口锁死 part1
        # 要补的区分度。
        rows = [_row("2026-10-30", "的", count=100, total_ms=25000.0)]
        rows += [_row("2026-11-01", "是", count=10, total_ms=2500.0)]
        totals = build_daily_totals(rows)
        assert totals[0]["avg_ms"] == totals[1]["avg_ms"] == 250.0
        assert totals[0]["total_ms"] == 25000.0
        assert totals[1]["total_ms"] == 2500.0

    def test_total_ms_is_sum_rounded_to_one_decimal_not_back_calculated(self):
        # 当日原值加总、1 位小数：1000.04 + 234.52 = 1234.56 → 1234.6。
        # 不是 avg_ms × total_keystrokes 反推（avg_ms 已取整 1 位，
        # 反推会引入误差，与单字轨迹 totalMs 同款立场，见 ADR-219）。
        rows = [
            _row("2026-11-01", "的", count=10, total_ms=1000.04),
            _row("2026-11-01", "是", count=10, total_ms=234.52),
        ]
        totals = build_daily_totals(rows)
        assert len(totals) == 1
        assert totals[0]["total_ms"] == 1234.6

    def test_missing_day_not_padded(self):
        rows = [_row("2026-10-30", "的"), _row("2026-11-01", "是")]
        totals = build_daily_totals(rows)
        # 10-31 无日行：不得出现，更不得补 0ms 进图。
        assert [t["day"] for t in totals] == ["2026-10-30", "2026-11-01"]
        assert all("total_ms" in t for t in totals)

    def test_total_ms_axis_rule(self):
        # 轴底 10ms、1.15 裕度、刻度一位小数、无上限：最大值
        # 25000 → 28750，极小值由轴底 10 兜底，不画成 0 轴。
        assert _axis_max([2500.0, 25000.0]) == 28750
        assert _axis_max([1.0]) == 10
        assert _axis_max([100000.0]) == 115000

    def test_trend_view_export_round_trip_shares_total_ms(self, tmp_path: Path):
        repo = SqliteCharStatsRepository(db_path=str(tmp_path / "a.db"))
        service = CharStatsService(repository=repo)
        service.accumulate("的", 250.0, False)
        service.accumulate("的", 250.0, False)
        service.accumulate("是", 250.0, False)
        service.flush()
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.buildDailyTrend()
        assert captured["failed"] == []
        assert len(captured["loaded"]) == 1
        payload = captured["loaded"][0]
        assert payload["day_count"] == 1
        day = payload["days"][0]
        # 五图共用同一 days 项：计数项、质量项、广度项与总耗时项
        # 必须同日同值，否则分图即画错数据。
        assert day["total_ms"] == 750.0
        assert day["total_keystrokes"] == 3
        assert day["total_errors"] == 0
        assert day["error_rate"] == 0.0
        assert day["avg_ms"] == 250.0
        assert day["distinct_chars"] == 2
        assert payload["days"] == service.daily_totals(
            payload["start_day"], payload["end_day"]
        )
        out = tmp_path / "trend.json"
        adapter.exportDailyTrend(str(out), 30)
        assert captured["export_failed"] == []
        assert json.loads(out.read_text(encoding="utf-8")) == payload

    def test_empty_interval_is_loaded_not_failed(self, tmp_path: Path):
        repo = SqliteCharStatsRepository(db_path=str(tmp_path / "b.db"))
        service = CharStatsService(repository=repo)
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.buildDailyTrend()
        # 空区间不是错误：发 loaded、days 为空，对应五图的
        # “暂无日记录”占位，不画空轴。
        assert captured["failed"] == []
        assert len(captured["loaded"]) == 1
        assert captured["loaded"][0]["days"] == []
        assert captured["loaded"][0]["day_count"] == 0


class TestPhase38QmlSurface:
    def test_metric_chart_total_ms_branch(self):
        qmldir = QMLDIR.read_text(encoding="utf-8")
        assert "DailyTrendChart 254.0 DailyTrendChart.qml" in qmldir
        assert "DailyTrendMetricChart 254.0 DailyTrendMetricChart.qml" in qmldir
        qml = CHART.read_text(encoding="utf-8")
        # 分图仍只画一线：恰好一个 LineSeries，按 metricField 动态取值。
        assert qml.count("LineSeries {") == 1
        assert "d[metricField]" in qml
        assert '"total_ms"' in qml
        assert 'qsTr("当日总耗时")' in qml
        assert 'qsTr("ms")' in qml
        assert "primaryColor" in qml
        assert "pointsVisible: true" in qml
        assert "EmptyState" in qml
        assert "该区间内暂无日记录" in qml
        assert "(n - 1)" in qml
        # 轴底分量纲：总耗时与平均耗时同为 10ms 底线（外层先分
        # total_ms、内层保留旧的 avg_ms 三元子串，旧断言语义不动），
        # 各自 1.15 裕度；刻度一位小数属总耗时（非 distinct 分支）。
        assert 'metricField === "total_ms" ? 10' in qml
        assert 'metricField === "avg_ms" ? 10 : 5' in qml
        assert "Math.ceil(maxValue * 1.15)" in qml
        assert 'metricField === "distinct_chars" ? "%d" : "%.1f"' in qml
        assert "labelFormat: axisLabelFormat" in qml
        # 分图组件不得硬编码计数项：计数仍只由 DailyTrendChart 画。
        assert "total_keystrokes" not in qml
        assert "total_errors" not in qml

    def test_section_wires_five_trend_charts_in_order(self):
        qml = SECTION.read_text(encoding="utf-8")
        # 五图：计数图 + 四张分图（错误率 → 平均耗时 → 不同字数 →
        # 当日总耗时）→ 逐日文本明细；Phase 10 / Phase 37 的四图
        # 相对顺序原样不动，新图只追加在不同字数图之后。
        assert qml.count("DailyTrendChart {") == 1
        assert qml.count("DailyTrendMetricChart {") == 4
        count_idx = qml.index("DailyTrendChart {")
        first = qml.index("DailyTrendMetricChart {")
        second = qml.index("DailyTrendMetricChart {", first + 1)
        third = qml.index("DailyTrendMetricChart {", second + 1)
        fourth = qml.index("DailyTrendMetricChart {", third + 1)
        text_idx = qml.index("text: dailyTrendText")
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
        assert "Layout.preferredHeight: 212" in qml[count_idx : count_idx + 500]
        assert "trendDays: dailyTrendDays" in qml[count_idx : count_idx + 500]

    def test_five_charts_share_loaded_gate(self):
        qml = SECTION.read_text(encoding="utf-8")
        display = qml[qml.index("visible: dailyTrendLoaded") :]
        display = display[: display.index("dailyTrendStatusText")]
        assert display.count("DailyTrendChart {") == 1
        assert display.count("DailyTrendMetricChart {") == 4
        loaded = _handler_body(qml, "onCharStatsDailyTrendLoaded")
        assert "dailyTrendDays = _cleanEntries(data.days, 366)" in loaded
        assert "dailyTrendLoaded = true" in loaded

    def test_failed_clears_and_export_failed_is_isolated(self):
        qml = SECTION.read_text(encoding="utf-8")
        failed = _handler_body(qml, "onCharStatsDailyTrendFailed")
        assert "dailyTrendLoaded = false" in failed
        assert "dailyTrendDays = []" in failed
        # 导出失败只改状态行，不清空已展示的图与 days。
        export_failed = _handler_body(qml, "onCharStatsDailyTrendExportFailed")
        assert "dailyTrendLoaded" not in export_failed
        assert "dailyTrendDays" not in export_failed

    def test_card_text_and_page_scoping(self):
        qml = SECTION.read_text(encoding="utf-8")
        # 卡片文案本来就含“当日字数”，part1 一行不动；无记录
        # 天不进列表的口径仍在文案里。
        assert "当日字数" in qml
        assert "无记录的天不进列表" in qml
        # SettingsPage 只实例化区块，不直引五张图组件。
        page = PAGE.read_text(encoding="utf-8")
        assert "CharStatsSyncSection {" in page
        assert "DailyTrendChart" not in page
        assert "DailyTrendMetricChart" not in page

    def test_old_charts_unchanged(self):
        trend = TREND_CHART.read_text(encoding="utf-8")
        # 计数图仍是击键 / 错误双线共享计数轴、轴底 10、1.15 裕度。
        assert trend.count("LineSeries {") == 2
        assert "Math.max(10, Math.ceil(maxValue * 1.15))" in trend
        metric = CHART.read_text(encoding="utf-8")
        # 旧三指标分支原样不动：错误率警示色、平均耗时主色、
        # 不同字数成功色。
        assert '"error_rate"' in metric
        assert '"avg_ms"' in metric
        assert '"distinct_chars"' in metric
        assert "systemCriticalColor" in metric
        assert "primaryColor" in metric
        assert "systemSuccessColor" in metric
