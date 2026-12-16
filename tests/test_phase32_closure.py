"""Phase 32 完成宣告收口门禁（见 ADR-212）。

审计 Phase 32 的既定范围是否全部落地：Phase 32 只有 part1
（ADR-211：按日明细双区间对比变化发散图——新增 QML 组件
DailyRangeComparisonDeltaChart.qml，零线居中、进步向左成功色、
退步向右警示色、单行文本同时给出基准 / 对比两端错误率与差值，
高度随行数算出；后端领域 / Service / Adapter / Bridge / CLI
一行未动）与本收口 part2。本轮不新增任何统计口径、载体格式、
合并语义与界面组件：收口门禁把 part1 + Phase 28 对比链的不变量
锁死为自动化测试——领域 + Service + CLI + QML 四路同口径、
总量差为 compare − base、变化榜只收两区间均达标且错误率有变化
的字、发散图不复用柱状图不走 QtCharts、两榜合并按 delta 升序、
对称轴正负同量程零线恒居中、高度随行数不固定 212、Loaded 设
两榜 / Failed 清空 / 导出不碰已展示图。多设备水位同步与 52dazi
官方格式一律不动；不联网、不启动 UI。

编号说明：Phase 32 的 ADR 是连续的——211（part1），本收口
为 212；Phase 28 的 ADR 链 201 / 202 / 203 仍须恰各一篇。
"""

import argparse
import importlib.util
import json
import math
import sys
from pathlib import Path

from src.backend.domain.services.char_stats_service import CharStatsService
from src.backend.integration.sqlite_char_stats_repository import (
    SqliteCharStatsRepository,
)
from src.backend.models.entity.char_daily_stat import DailyCharStat
from src.backend.presentation.adapters.char_stats_adapter import CharStatsAdapter
from tests.sync_thread_pool import SyncThreadPool

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "char_stats_sync.py"
SECTION = REPO_ROOT / "src/qml/settings/CharStatsSyncSection.qml"
CHART = REPO_ROOT / "src/qml/settings/DailyRangeComparisonDeltaChart.qml"
QMLDIR = REPO_ROOT / "src/qml/settings/qmldir"
BRIDGE = REPO_ROOT / "src/backend/presentation/bridge.py"
ADAPTER = REPO_ROOT / "src/backend/presentation/adapters/char_stats_adapter.py"
PART1_28 = REPO_ROOT / "tests" / "test_phase28_part1_daily_range_comparison.py"
PART2_28 = (
    REPO_ROOT / "tests" / "test_phase28_part2_daily_range_comparison_qml_entry.py"
)
CLOSURE_28 = REPO_ROOT / "tests" / "test_phase28_closure.py"
PART1_32 = (
    REPO_ROOT / "tests" / "test_phase32_part1_daily_range_comparison_delta_chart.py"
)

_spec = importlib.util.spec_from_file_location("char_stats_sync_cli_32c", SCRIPT)
assert _spec is not None and _spec.loader is not None
cli = importlib.util.module_from_spec(_spec)
sys.modules["char_stats_sync_cli_32c"] = cli
_spec.loader.exec_module(cli)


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


def _service(tmp_path: Path, name: str) -> CharStatsService:
    return CharStatsService(
        repository=SqliteCharStatsRepository(db_path=str(tmp_path / name))
    )


def _read_adr(number: int) -> str:
    matches = sorted((REPO_ROOT / "docs" / "decisions").glob(f"{number}-*.md"))
    assert len(matches) == 1, f"ADR-{number} 必须恰有一篇"
    return matches[0].read_text(encoding="utf-8")


# 与 Phase 32-part1 测试同款种子：基准 2026-10-01、对比 2026-10-02。
_SEED = [
    _row("2026-10-01", "的", count=10, errors=5),
    _row("2026-10-02", "的", count=10, errors=1),
    _row("2026-10-01", "他", count=10, errors=2),
    _row("2026-10-02", "他", count=10, errors=8),
    _row("2026-10-01", "我", count=10, errors=3),
    _row("2026-10-02", "我", count=10, errors=3),
    _row("2026-10-02", "你", count=10, errors=9),
    _row("2026-10-01", "好", count=10, errors=0),
]


def _comparison(tmp_path: Path) -> dict:
    _seed_repo(tmp_path, "c.db", _SEED)
    return _service(tmp_path, "c.db").daily_range_comparison(
        "2026-10-01", "2026-10-01", "2026-10-02", "2026-10-02"
    )


class TestPhase32Adrs:
    def test_part_adrs_and_closure_adr_exist(self) -> None:
        assert "Phase 28-part1" in _read_adr(201)
        assert "Phase 28-part2" in _read_adr(202)
        assert "Phase 28-part3" in _read_adr(203)
        assert "Phase 32-part1" in _read_adr(211)
        closure = _read_adr(212)
        assert "Phase 32-part2" in closure
        assert "发散图" in closure
        # 收口 ADR 明确发散图与多设备水位同步、52dazi 官方格式仍为未做事项。
        assert "多设备水位同步" in closure
        assert "52dazi" in closure

    def test_part_test_files_still_present(self) -> None:
        assert PART1_28.exists()
        assert PART2_28.exists()
        assert CLOSURE_28.exists()
        assert PART1_32.exists()


class TestComparisonDeltaInvariants:
    def test_change_lists_sign_and_endpoints(self, tmp_path: Path) -> None:
        comparison = _comparison(tmp_path)
        # 进步榜只收错误率下降者，退步榜只收上升者；不变的“我”、
        # 单侧的“你”“好”不进任何一榜。
        assert [e["ch"] for e in comparison["most_improved"]] == ["的"]
        assert [e["ch"] for e in comparison["most_worsened"]] == ["他"]
        improved = comparison["most_improved"][0]
        worsened = comparison["most_worsened"][0]
        assert improved["baseErrorRate"] == 50.0
        assert improved["compareErrorRate"] == 10.0
        assert improved["deltaErrorRate"] == -40.0
        assert worsened["baseErrorRate"] == 20.0
        assert worsened["compareErrorRate"] == 80.0
        assert worsened["deltaErrorRate"] == 60.0
        # 发散图输入契约：每项含两端点与差值，单柱丢两端点的问题
        # 由单行文本补齐的前提就是这两端点在 payload 里。
        for entry in comparison["most_improved"] + comparison["most_worsened"]:
            assert {"ch", "baseErrorRate", "compareErrorRate", "deltaErrorRate"} <= set(
                entry
            )

    def test_totals_delta_is_compare_minus_base(self, tmp_path: Path) -> None:
        comparison = _comparison(tmp_path)
        # 基准 40 次 / 10 错 / 25.0% / 总耗时 8000.0ms；对比 40 次 /
        # 21 错 / 52.5% / 总耗时 8000.0ms；差值总耗时 0.0ms
        # （Phase 40-part1，见 ADR-227：两区间总投入相等时差为 0）。
        assert comparison["base"]["total_keystrokes"] == 40
        assert comparison["compare"]["total_keystrokes"] == 40
        assert comparison["totals_delta"] == {
            "distinct_chars": 0,
            "total_keystrokes": 0,
            "total_errors": 11,
            "error_rate_pp": 27.5,
            "avg_ms": 0.0,
            "total_ms": 0.0,
        }

    def test_merged_order_and_axis_and_height(self, tmp_path: Path) -> None:
        comparison = _comparison(tmp_path)
        merged = sorted(
            comparison["most_improved"] + comparison["most_worsened"],
            key=lambda e: e["deltaErrorRate"],
        )
        # 发散图合并排序：进步最大（最负）在上、退步最多在下。
        assert [e["ch"] for e in merged] == ["的", "他"]
        max_abs = max(abs(e["deltaErrorRate"]) for e in merged)
        # 对称轴与高度公式与组件同款：轴底 5、1.15 裕度；高度
        # 30 + 行数 * 26，空榜 0，不固定 212（S16，ADR-448）。
        assert max(5, math.ceil(max_abs * 1.15)) == 69
        assert 30 + len(merged) * 26 == 82
        assert max(5, math.ceil(0.0 * 1.15)) == 5

    def test_export_file_equals_service_comparison_and_is_repeatable(
        self, tmp_path: Path
    ) -> None:
        _seed_repo(tmp_path, "c.db", _SEED)
        service = _service(tmp_path, "c.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        out = tmp_path / "comparison.json"
        adapter.exportDailyRangeComparison(
            "2026-10-01", "2026-10-01", "2026-10-02", "2026-10-02", str(out)
        )
        # 导出文件即 Service 对比（与查看 / CLI 同口径），重复导出一致。
        expected = service.daily_range_comparison(
            "2026-10-01", "2026-10-01", "2026-10-02", "2026-10-02"
        )
        assert json.loads(out.read_text(encoding="utf-8")) == expected
        first = out.read_text(encoding="utf-8")
        adapter.exportDailyRangeComparison(
            "2026-10-01", "2026-10-01", "2026-10-02", "2026-10-02", str(out)
        )
        assert out.read_text(encoding="utf-8") == first

    def test_empty_comparison_has_no_rows(self, tmp_path: Path) -> None:
        repo = SqliteCharStatsRepository(db_path=str(tmp_path / "e.db"))
        try:
            repo.init_db()
        finally:
            repo.close()
        service = _service(tmp_path, "e.db")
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
        # 空榜时发散图不画空轴，只显示占位文案（组件静态断言见下）。


class TestCliComparisonClosure:
    def test_stdout_and_out_file_agree(self, tmp_path, capsys) -> None:
        db = str(tmp_path / "c.db")
        _seed_repo(tmp_path, "c.db", _SEED)
        args = argparse.Namespace(
            db=db,
            base_start="2026-10-01",
            base_end="2026-10-01",
            compare_start="2026-10-02",
            compare_end="2026-10-02",
            top_n=10,
            min_count=5,
            out=None,
        )
        assert cli._cmd_daily_range_comparison(args) == 0
        stdout_comparison = json.loads(capsys.readouterr().out)
        out = str(tmp_path / "comparison.json")
        args.out = out
        assert cli._cmd_daily_range_comparison(args) == 0
        assert json.loads(Path(out).read_text(encoding="utf-8")) == stdout_comparison


class TestQmlDeltaClosureWiring:
    def test_display_order_height_and_bar_count(self) -> None:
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
        # 柱状图实例仍为 6：本轮加的是发散图，不是柱状图。
        assert text.count("DailyRankingBarChart {") == 6
        # 卡片文案同步为“变化榜另有发散图”。
        assert "变化榜另有发散图" in text

    def test_loaded_sets_entries_failed_clears_export_preserves(self) -> None:
        text = SECTION.read_text(encoding="utf-8")
        loaded = text.split("function onCharStatsDailyRangeComparisonLoaded")[1].split(
            "function onCharStatsDailyRangeComparisonFailed"
        )[0]
        assert (
            "dailyRangeComparisonImprovedEntries = _cleanEntries(data.most_improved, 500)"
            in loaded
        )
        assert (
            "dailyRangeComparisonWorsenedEntries = _cleanEntries(data.most_worsened, 500)"
            in loaded
        )
        failed = text.split("function onCharStatsDailyRangeComparisonFailed")[1].split(
            "function onCharStatsDailyRangeComparisonExported"
        )[0]
        assert "dailyRangeComparisonImprovedEntries = []" in failed
        assert "dailyRangeComparisonWorsenedEntries = []" in failed
        for name in (
            "onCharStatsDailyRangeComparisonExported",
            "onCharStatsDailyRangeComparisonExportFailed",
        ):
            body = text.split(f"function {name}")[1].split("function ")[0]
            # 导出成功 / 失败只改状态行、不碰已展示图与两榜列表。
            assert "dailyRangeComparisonImprovedEntries" not in body
            assert "dailyRangeComparisonWorsenedEntries" not in body
            assert "dailyRangeComparisonLoaded = false" not in body

    def test_delta_component_diverging_semantics(self) -> None:
        assert CHART.exists()
        text = CHART.read_text(encoding="utf-8")
        # 有意不复用柱状图、不走 QtCharts：发散条是普通 Rectangle。
        assert "DailyRankingBarChart {" not in text
        assert "import QtCharts" not in text
        assert "BarSeries" not in text
        # 零线居中、条长与方向语义、颜色语义、对称轴、高度公式。
        assert "x: parent.width / 2 - 0.5" in text
        assert "width: parent.width / 2 * Math.abs(deltaValue) / axisMax" in text
        assert "x: deltaValue < 0 ? parent.width / 2 - width : parent.width / 2" in text
        assert (
            "property real axisMax: Math.min(115, Math.max(5, Math.ceil(maxAbsDelta * 1.15)))"
            in text
        )
        assert "Math.min(100" not in text
        assert (
            "property int preferredChartHeight: hasData ? 30 + displayEntries.length * rowHeight : 0"
            in text
        )
        # 单行同时给出两端点与差值；空榜不画空轴、不显示占位文案，
        # 组件整体不占位（S16，ADR-448）；原空态句已移入组件根部注释。
        assert "_boundedValue(modelData.baseErrorRate, 0, 100).toFixed(1)" in text
        assert "_boundedValue(modelData.compareErrorRate, 0, 100).toFixed(1)" in text
        assert "visible: hasData" in text
        qmldir = QMLDIR.read_text(encoding="utf-8")
        assert (
            "DailyRangeComparisonDeltaChart 254.0 DailyRangeComparisonDeltaChart.qml"
            in qmldir
        )
        assert qmldir.count("DailyRangeComparisonDeltaChart") == 2

    def test_bridge_and_adapter_wiring(self) -> None:
        bridge = BRIDGE.read_text(encoding="utf-8")
        adapter = ADAPTER.read_text(encoding="utf-8")
        for name in (
            "charStatsDailyRangeComparisonLoaded",
            "charStatsDailyRangeComparisonFailed",
            "charStatsDailyRangeComparisonExported",
            "charStatsDailyRangeComparisonExportFailed",
            "loadCharStatsDailyRangeComparison",
            "exportCharStatsDailyRangeComparison",
            "exportCharStatsDailyRangeComparisonTo",
        ):
            assert name in bridge, name
        for name in (
            "charStatsDailyRangeComparisonLoaded",
            "charStatsDailyRangeComparisonFailed",
            "charStatsDailyRangeComparisonExported",
            "charStatsDailyRangeComparisonExportFailed",
            "loadDailyRangeComparison",
            "exportDailyRangeComparison",
        ):
            assert name in adapter, name
