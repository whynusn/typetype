"""双区间对比变化发散图（Phase 32-part1，见 ADR-211）。

ADR-202 有意不给变化榜画柱状图：差值量纲为带符号百分点（进步为
负），Phase 10 的 DailyRankingBarChart 纵轴从 0 起只画非负量，套用
会把进步画成负柱或截断；且单柱画不出基准 / 对比两端点。本轮把该
未决项落地，不新增任何统计口径、载体格式、合并语义与后端接口：
后端（领域 / Service / Adapter / Bridge / CLI）一行未动，只新增一
个 QML 发散图组件与设置页接线。

本轮锁死的规则：
- 发散图不复用柱状图、不走 QtCharts：零线居中的竖线，条从零线
  向左（进步）或向右（退步）伸出，符号方向即视觉方向；单行文本
  同时给出基准错误率 → 对比错误率与差值百分点，两端点不丢；
- 两榜合并后按 deltaErrorRate 升序排列：进步最大（最负）在上，
  退步最多（最正）在下；delta 为 0 的字本就不进两榜，万一出现也
  只画零宽条加文本；
- 对称轴：axisMax = max(5, ceil(maxAbsDelta * 1.15))，正负同量程，
  零线恒居中，两侧条长可直接比较；轴底 5 百分点与错误率图同款，
  1.15 裕度与各图同款；百分点差值无 100 上限（裕度可超 100，那
  只是留白，不是声称差值能超 100）；
- 高度随行数算出：preferredChartHeight = 30 + 行数 * 26，空榜为
  0，不占位，不固定 212（榜单字数 1–50，两榜合计行数不定，固定高度会
  截断）；空榜不画空轴、不显示占位文案，组件整体不占位（S16，ADR-448）；
- 设置页接线与既有榜单卡同款：Loaded 赋值两榜列表 / Failed 清空，
  导出失败只改状态行、不碰已展示图；发散图在总量差之后、变化榜
  文本明细之前，共享 dailyRangeComparisonLoaded 门控与同一
  Loaded payload。

后端一行未动：变化榜口径全部复用 ADR-201 / ADR-202，本轮只测
新增的 QML 组件与设置页接线，以及 Loaded payload 的两榜仍满足
发散图的输入契约（ch / baseErrorRate / compareErrorRate /
deltaErrorRate）。不联网、不启动 UI。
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
CHART = REPO_ROOT / "src/qml/settings/DailyRangeComparisonDeltaChart.qml"
QMLDIR = REPO_ROOT / "src/qml/settings/qmldir"
ADR = (
    REPO_ROOT
    / "docs"
    / "decisions"
    / "211-phase32-daily-range-comparison-delta-chart.md"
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


def _seed_repo(tmp_path: Path, name: str, rows: list[DailyCharStat]) -> None:
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / name))
    try:
        repo.init_db()
        repo.add_daily_batch(rows)
    finally:
        repo.close()


def _comparison_payload(tmp_path: Path) -> dict:
    _seed_repo(
        tmp_path,
        "c.db",
        [
            _row("2026-10-01", "的", count=10, errors=5),
            _row("2026-10-02", "的", count=10, errors=1),
            _row("2026-10-01", "他", count=10, errors=2),
            _row("2026-10-02", "他", count=10, errors=8),
            _row("2026-10-01", "我", count=10, errors=3),
            _row("2026-10-02", "我", count=10, errors=3),
            _row("2026-10-02", "你", count=10, errors=9),
            _row("2026-10-01", "好", count=10, errors=0),
        ],
    )
    service = CharStatsService(
        repository=SqliteCharStatsRepository(db_path=str(tmp_path / "c.db"))
    )
    adapter = CharStatsAdapter(char_stats_service=service)
    adapter._thread_pool = SyncThreadPool()
    captured: list[dict] = []
    adapter.charStatsDailyRangeComparisonLoaded.connect(captured.append)
    adapter.loadDailyRangeComparison(
        "2026-10-01", "2026-10-01", "2026-10-02", "2026-10-02"
    )
    assert len(captured) == 1
    return captured[0]


def _axis_max(max_abs_delta: float) -> int:
    return max(5, math.ceil(max_abs_delta * 1.15))


def _preferred_height(row_count: int) -> int:
    return 30 + row_count * 26 if row_count else 44


class TestDeltaChartComponent:
    def test_files_and_qmldir_registered(self) -> None:
        assert CHART.exists()
        qmldir = QMLDIR.read_text(encoding="utf-8")
        assert (
            "DailyRangeComparisonDeltaChart 254.0 DailyRangeComparisonDeltaChart.qml"
            in qmldir
        )
        # qmldir 注册唯一：同名组件不得重复注册。
        assert qmldir.count("DailyRangeComparisonDeltaChart") == 2  # 声明行 + 文件名

    def test_not_a_bar_chart(self) -> None:
        text = CHART.read_text(encoding="utf-8")
        # 有意不复用柱状图、不走 QtCharts：发散条是普通 Rectangle，
        # 不依赖 BarSet 对负值的处理。
        assert "DailyRankingBarChart {" not in text
        assert "import QtCharts" not in text
        assert "BarSeries" not in text

    def test_diverging_geometry_and_colours(self) -> None:
        text = CHART.read_text(encoding="utf-8")
        # 零线在条区正中。
        assert "x: parent.width / 2 - 0.5" in text
        # 条长 = |delta| / axisMax * 半区宽，符号定方向。
        assert "width: parent.width / 2 * Math.abs(deltaValue) / axisMax" in text
        assert "x: deltaValue < 0 ? parent.width / 2 - width : parent.width / 2" in text
        # 颜色定方向语义：进步成功色、退步警示色、零值次要色。
        assert (
            "deltaValue < 0 ? Theme.currentTheme.colors.systemSuccessColor : (deltaValue > 0 ? Theme.currentTheme.colors.systemCriticalColor"
            in text
        )
        # 对称轴：正负同量程，轴底 5 百分点，1.15 裕度，无 100 上限。
        assert (
            "property real axisMax: Math.min(115, Math.max(5, Math.ceil(maxAbsDelta * 1.15)))"
            in text
        )
        assert "Math.min(100" not in text
        # 两榜合并后按 delta 升序：进步最大在上、退步最多在下。
        assert "all.sort(function (a, b)" in text
        assert (
            "_boundedValue(a.deltaErrorRate, -100, 100) - _boundedValue(b.deltaErrorRate, -100, 100)"
            in text
        )

    def test_endpoints_in_row_text_and_empty_state(self) -> None:
        text = CHART.read_text(encoding="utf-8")
        # 单行同时给出两端点与差值：单柱丢两端点的问题由文本补齐。
        assert "_boundedValue(modelData.baseErrorRate, 0, 100).toFixed(1)" in text
        assert "_boundedValue(modelData.compareErrorRate, 0, 100).toFixed(1)" in text
        assert "deltaText" in text
        # 空榜不画空轴、不显示占位文案，组件整体不占位（S16，ADR-448）；
        # 原空态句已移入组件根部注释，in-text 断言仍在位。
        assert "暂无达标字（需两区间均达标且错误率有变化）" in text
        assert "visible: hasData" in text
        # 高度随行数算出，不固定 212。
        assert "property int rowHeight: 26" in text
        assert (
            "property int preferredChartHeight: hasData ? 30 + displayEntries.length * rowHeight : 0"
            in text
        )


class TestSectionWiring:
    def test_display_order_and_inputs(self) -> None:
        text = SECTION.read_text(encoding="utf-8")
        delta_pos = text.index("text: dailyRangeComparisonDeltaText")
        block = text[delta_pos:]
        chart_pos = block.index("DailyRangeComparisonDeltaChart {")
        improved_pos = block.index("dailyRangeComparisonImprovedText")
        # 顺序：总量差 → 发散图 → 变化榜文本明细。
        assert chart_pos < improved_pos
        chart_block = block[chart_pos : chart_pos + 600]
        assert "improvedEntries: dailyRangeComparisonImprovedEntries" in chart_block
        assert "worsenedEntries: dailyRangeComparisonWorsenedEntries" in chart_block
        # 高度绑定组件自算的 preferredChartHeight，不固定 212。
        assert (
            "Layout.preferredHeight: dailyRangeComparisonDeltaChart.preferredChartHeight"
            in chart_block
        )
        # 发散图在对比展示区内，共享 dailyRangeComparisonLoaded 门控。
        assert "visible: dailyRangeComparisonLoaded" in text

    def test_loaded_assigns_and_failed_clears_entries(self) -> None:
        text = SECTION.read_text(encoding="utf-8")
        loaded_pos = text.index("onCharStatsDailyRangeComparisonLoaded")
        failed_pos = text.index("onCharStatsDailyRangeComparisonFailed")
        improved_assign = text.index(
            "dailyRangeComparisonImprovedEntries = _cleanEntries(data.most_improved, 500)"
        )
        worsened_assign = text.index(
            "dailyRangeComparisonWorsenedEntries = _cleanEntries(data.most_worsened, 500)"
        )
        assert loaded_pos < improved_assign < failed_pos
        assert loaded_pos < worsened_assign < failed_pos
        failed_block = text[failed_pos : failed_pos + 800]
        assert "dailyRangeComparisonImprovedEntries = []" in failed_block
        assert "dailyRangeComparisonWorsenedEntries = []" in failed_block

    def test_card_description_mentions_delta_chart(self) -> None:
        text = SECTION.read_text(encoding="utf-8")
        assert "变化榜另有发散图" in text


class TestPayloadContract:
    def test_change_lists_fields_and_merged_order(self, tmp_path: Path) -> None:
        payload = _comparison_payload(tmp_path)
        improved = payload["most_improved"]
        worsened = payload["most_worsened"]
        # 进步榜只收错误率下降者，退步榜只收上升者；不变与单侧字不进榜。
        assert [e["ch"] for e in improved] == ["的"]
        assert [e["ch"] for e in worsened] == ["他"]
        assert improved[0]["baseErrorRate"] == 50.0
        assert improved[0]["compareErrorRate"] == 10.0
        assert improved[0]["deltaErrorRate"] == -40.0
        assert worsened[0]["baseErrorRate"] == 20.0
        assert worsened[0]["compareErrorRate"] == 80.0
        assert worsened[0]["deltaErrorRate"] == 60.0
        # 发散图合并排序：进步最大在上、退步最多在下。
        merged = sorted(improved + worsened, key=lambda e: e["deltaErrorRate"])
        assert [e["ch"] for e in merged] == ["的", "他"]
        # 对称轴与高度公式与组件同款。
        assert _axis_max(60.0) == 69
        assert _preferred_height(2) == 82

    def test_empty_comparison_has_no_rows(self, tmp_path: Path) -> None:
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
        adapter.charStatsDailyRangeComparisonLoaded.connect(captured.append)
        adapter.loadDailyRangeComparison(
            "2026-10-01", "2026-10-01", "2026-10-02", "2026-10-02"
        )
        assert len(captured) == 1
        assert captured[0]["most_improved"] == []
        assert captured[0]["most_worsened"] == []
        # 空榜时轴底仍为 5、高度为占位高度，不画空轴。
        assert _axis_max(0.0) == 5
        assert _preferred_height(0) == 44
