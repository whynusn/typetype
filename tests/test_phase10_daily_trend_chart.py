"""按日趋势折线图（Phase 10-part1，见 ADR-158）。

把 Phase 9-part2（ADR-154）已下发的按日趋势 payload（data.days）
在设置页趋势展示区画成折线图：击键数与错误数双线共享计数轴，
无记录的天不补 0、不进图；后端（领域 / Service / Adapter /
Bridge）一行未动，新增的只是 settings/DailyTrendChart.qml 组件
与 CharStatsSyncSection 展示区的接线。

测试分三层，均不联网、不启动 UI：
- 领域口径：build_daily_totals 多日输出按 day 升序、只含当日
  有日行的天（缺失的天不出现，图表不得凭空补 0）；
- Adapter 往返：真实 SQLite 库跑通 buildDailyTrend，payload 的
  days 每项都含图表消费的 day / total_keystrokes / total_errors；
- QML 静态契约：组件存在且注册进 settings/qmldir、双 LineSeries
  与自定义横轴标签、空态占位、Section 展示区实例化与
  Loaded / Failed 处理函数的接线（真实加载由 tests/ui_probe
  冒烟覆盖）；ADR-158 存在且立项正确。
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
CHART = REPO_ROOT / "src/qml/settings/DailyTrendChart.qml"
SECTION = REPO_ROOT / "src/qml/settings/CharStatsSyncSection.qml"
PAGE = REPO_ROOT / "src/qml/pages/SettingsPage.qml"
QMLDIR = REPO_ROOT / "src/qml/settings/qmldir"
ADR = REPO_ROOT / "docs/decisions/158-phase10-daily-trend-chart.md"


def _handler_body(qml: str, handler: str) -> str:
    start = qml.index(f"function {handler}(")
    try:
        end = qml.index("function ", start + 1)
    except ValueError:
        end = len(qml)
    return qml[start:end]


def _display_block(qml: str) -> str:
    start = qml.index("DailyTrendChart {")
    return qml[start : start + 500]


class TestChartInputContract:
    def test_daily_totals_only_contains_recorded_days_in_order(self):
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
        assert totals[0]["total_keystrokes"] == 15
        assert totals[0]["total_errors"] == 1
        assert totals[1]["total_keystrokes"] == 20
        assert totals[1]["total_errors"] == 2
        for item in totals:
            assert {"day", "total_keystrokes", "total_errors"} <= set(item)

    def test_adapter_trend_payload_carries_chart_fields(self, tmp_path: Path):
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
        assert days[0]["total_keystrokes"] == 10
        assert days[0]["total_errors"] == 1


class TestChartQmlContract:
    def test_chart_component_and_registration(self):
        assert CHART.exists(), "settings/DailyTrendChart.qml 应存在"
        qml = CHART.read_text(encoding="utf-8")
        assert "import QtCharts" in qml
        assert qml.count("LineSeries") >= 2
        assert 'name: qsTr("击键")' in qml
        assert 'name: qsTr("错误")' in qml
        assert "pointsVisible: true" in qml
        assert "primaryColor" in qml
        assert "systemCriticalColor" in qml
        assert "legend.visible: false" in qml
        assert "EmptyState" in qml
        assert "该区间内暂无日记录" in qml
        # 折线点横坐标按下标落点，不照搬柱状图的 (i + 0.5) / n 居中；
        # displayDays 未就绪时本地兜底为空列表，不刷 undefined 警告。
        assert "(n - 1)" in qml
        assert "displayDays || []" in qml
        assert "total_keystrokes" in qml
        assert "total_errors" in qml
        qmldir = QMLDIR.read_text(encoding="utf-8")
        assert "DailyTrendChart 254.0 DailyTrendChart.qml" in qmldir

    def test_section_wires_chart_to_loaded_and_failed(self):
        qml = SECTION.read_text(encoding="utf-8")
        assert "property var dailyTrendDays: []" in qml
        assert "DailyTrendChart {" in qml
        assert "trendDays: dailyTrendDays" in qml
        assert "visible: dailyTrendLoaded" in qml
        block = _display_block(qml)
        assert "Layout.preferredHeight: 212" in block
        loaded = _handler_body(qml, "onCharStatsDailyTrendLoaded")
        assert "dailyTrendDays = _cleanEntries(data.days, 366)" in loaded
        failed = _handler_body(qml, "onCharStatsDailyTrendFailed")
        assert "dailyTrendLoaded = false" in failed
        assert "dailyTrendDays = []" in failed
        # 导出失败仍只改状态行，不碰趋势展示区（Phase 9-part4 同款隔离）。
        export_failed = _handler_body(qml, "onCharStatsDailyTrendExportFailed")
        assert "dailyTrendLoaded" not in export_failed
        assert "dailyTrendDays" not in export_failed
        # SettingsPage 只实例化区块，不直引新组件（区块自包含）。
        page = PAGE.read_text(encoding="utf-8")
        assert "CharStatsSyncSection {" in page
        assert "DailyTrendChart" not in page


class TestPhase10Adr:
    def test_adr_158_exists_and_scopes_chart_only(self):
        assert ADR.exists(), "ADR-158 应存在"
        text = ADR.read_text(encoding="utf-8")
        assert "按日趋势折线图" in text
        assert "不补 0" in text
        assert "DailyTrendChart" in text
