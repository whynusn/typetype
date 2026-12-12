"""Phase 37 完成宣告收口门禁（见 ADR-222）。

审计 Phase 37 的既定范围是否全部落地：part1 按日趋势不同字数
分图（通用单指标组件 DailyTrendMetricChart 加 distinct_chars
分支，设置页趋势展示区按指标再实例化一份，平均耗时图之后、
逐日文本明细之前）。Phase 37 本身不新增任何统计口径与后端
入口：不同字数只是 build_daily_totals 本来就下发的
distinct_chars 原值，故收口门禁除静态界面契约外，还用真实
SQLite 库、经 CharStatsAdapter 信号跑通趋势的“查看 → 导出”
往返，证明不同字数图所画的数据与导出文件同源同口径。不联网、
不启动 UI；QML 真实加载由 tests/ui_probe 冒烟覆盖。

编号说明：Phase 37 的 ADR 是连续的——221（part1），本收口为 222。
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
PART1_TEST = REPO_ROOT / "tests/test_phase37_part1_daily_trend_distinct_chart.py"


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


class TestPhase37Adrs:
    def test_part1_and_closure_adrs_exist(self):
        part1 = _read_adr(221)
        assert "按日趋势不同字数分图" in part1
        assert "distinct_chars" in part1
        closure = _read_adr(222)
        assert "完成" in closure
        assert "不同字数" in closure
        # 收口 ADR 必须明言仍未做的两项，不许把阻塞项写成已完成。
        assert "多设备水位同步" in closure
        assert "52dazi" in closure

    def test_part1_test_file_still_present(self):
        assert PART1_TEST.exists(), "Phase 37-part1 测试文件必须仍在"


class TestDistinctInvariants:
    def test_same_keystrokes_differ_in_distinct_chart(self):
        # 两天击键总量同为 100，但广度不同：10-30 只练 1 个字，
        # 11-01 练 10 个字各 10 次。击键数图上两天同高，不同字数
        # 图上必须一低一高——收口锁死 part1 要补的区分度。
        rows = [_row("2026-10-30", "的", count=100)]
        rows += [_row("2026-11-01", chr(0x4E00 + i), count=10) for i in range(10)]
        totals = build_daily_totals(rows)
        assert totals[0]["total_keystrokes"] == totals[1]["total_keystrokes"] == 100
        assert totals[0]["distinct_chars"] == 1
        assert totals[1]["distinct_chars"] == 10

    def test_missing_day_not_padded(self):
        rows = [_row("2026-10-30", "的"), _row("2026-11-01", "是")]
        totals = build_daily_totals(rows)
        # 10-31 无日行：不得出现，更不得补 0 字进图。
        assert [t["day"] for t in totals] == ["2026-10-30", "2026-11-01"]

    def test_distinct_axis_rule(self):
        # 轴底 5 字、1.15 裕度、刻度取整：最大值 10 → 12，
        # 单字天由轴底 5 兜底，不画成 0 轴；字数无 100 上限。
        assert _axis_max([1, 10]) == 12
        assert _axis_max([1]) == 5
        assert _axis_max([100]) == 115

    def test_trend_view_export_round_trip_shares_distinct(self, tmp_path: Path):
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
        # 四图共用同一 days 项：计数项、两质量项与不同字数项
        # 必须同日同值，否则分图即画错数据。
        assert day["distinct_chars"] == 2
        assert day["total_keystrokes"] == 3
        assert day["total_errors"] == 0
        assert day["error_rate"] == 0.0
        assert day["avg_ms"] == 250.0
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
        # 空区间不是错误：发 loaded、days 为空，对应四图的
        # “暂无日记录”占位，不画空轴。
        assert captured["failed"] == []
        assert len(captured["loaded"]) == 1
        assert captured["loaded"][0]["days"] == []
        assert captured["loaded"][0]["day_count"] == 0


class TestPhase37QmlSurface:
    def test_metric_chart_distinct_branch(self):
        qmldir = QMLDIR.read_text(encoding="utf-8")
        assert "DailyTrendChart 254.0 DailyTrendChart.qml" in qmldir
        assert "DailyTrendMetricChart 254.0 DailyTrendMetricChart.qml" in qmldir
        qml = CHART.read_text(encoding="utf-8")
        # 分图仍只画一线：恰好一个 LineSeries，按 metricField 动态取值。
        assert qml.count("LineSeries {") == 1
        assert "d[metricField]" in qml
        assert '"distinct_chars"' in qml
        assert 'qsTr("不同字数")' in qml
        assert 'qsTr("字")' in qml
        assert "systemSuccessColor" in qml
        assert "pointsVisible: true" in qml
        assert "EmptyState" in qml
        assert "该区间内暂无日记录" in qml
        assert "(n - 1)" in qml
        # 轴底分量纲：平均耗时 10ms，其余（错误率 5%、不同字数
        # 5 字）走 5 底线；各自 1.15 裕度；刻度取整只属不同字数。
        assert 'metricField === "avg_ms" ? 10 : 5' in qml
        assert "Math.ceil(maxValue * 1.15)" in qml
        assert 'metricField === "distinct_chars" ? "%d" : "%.1f"' in qml
        assert "labelFormat: axisLabelFormat" in qml
        # 分图组件不得硬编码计数项：计数仍只由 DailyTrendChart 画。
        assert "total_keystrokes" not in qml
        assert "total_errors" not in qml

    def test_section_wires_five_trend_charts_in_order(self):
        qml = SECTION.read_text(encoding="utf-8")
        # 门禁演进（Phase 38-part1，见 ADR-223）：分图集有意扩为
        # 四张，计数 3→4、顺序扩为错误率 → 平均耗时 → 不同字数 →
        # 当日总耗时；旧四图相对顺序原样不动。
        assert qml.count("DailyTrendChart {") == 1
        assert qml.count("DailyTrendMetricChart {") == 4
        count_idx = qml.index("DailyTrendChart {")
        first = qml.index("DailyTrendMetricChart {")
        second = qml.index("DailyTrendMetricChart {", first + 1)
        third = qml.index("DailyTrendMetricChart {", second + 1)
        fourth = qml.index("DailyTrendMetricChart {", third + 1)
        text_idx = qml.index("text: dailyTrendText")
        # 顺序：计数图 → 错误率图 → 平均耗时图 → 不同字数图 →
        # 当日总耗时图 → 逐日文本明细；Phase 10 的三图相对顺序
        # 原样不动，新图只追加在平均耗时图之后。先看总量与质量，
        # 再看广度与总投入。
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

    def test_old_three_charts_unchanged(self):
        trend = TREND_CHART.read_text(encoding="utf-8")
        # 计数图仍是击键 / 错误双线共享计数轴、轴底 10、1.15 裕度。
        assert trend.count("LineSeries {") == 2
        assert "Math.max(10, Math.ceil(maxValue * 1.15))" in trend
        metric = CHART.read_text(encoding="utf-8")
        # 旧两指标分支原样不动：错误率警示色、平均耗时主色。
        assert '"error_rate"' in metric
        assert '"avg_ms"' in metric
        assert "systemCriticalColor" in metric
        assert "primaryColor" in metric
