"""Phase 33 完成宣告收口门禁（见 ADR-214）。

审计 Phase 33 的既定范围是否全部落地：Phase 33 只有 part1
（ADR-213：单字历史轨迹耗时区间图——新增 QML 组件
DailyCharHistoryRangeChart.qml，三线同轴毫秒（最快 minMs 次要色
宽 1、平均 avgMs 主色宽 2、最慢 maxMs 次要色宽 1），轴底 10ms、
1.15 裕度、无 100 上限，轴顶只看 maxMs；断点语义同 ADR-207，
minMs == 0 是哨兵（当日无正确击键，不是 0ms），最快线在该天
断开、平均 / 最慢线照常续段；区间图放在逐日文本明细之后、同一
展示区内，同门控同一 series，高度 212；后端领域 / Service /
Adapter / Bridge / CLI 一行未动）与本收口 part2。本轮不新增任何
统计口径、载体格式、合并语义与界面组件：收口门禁把 part1 +
Phase 29 / Phase 30 / Phase 31 轨迹链的不变量锁死为自动化测试——
领域 + Service + CLI + QML 四路同口径、逐日连续展开含无记录占位
天、四图同断点分段（无记录天不画点、不连线、不补零）、区间图
最快线另有哨兵断点、量纲各一图一轴（错误率轴顶不超 100%，耗时
轴底 10ms、1.15 裕度、无上限）、横轴自然日历下标、导出文件即
Service 轨迹、Loaded 设 series / Failed 清空 / 导出不碰已展示图。
多设备水位同步与 52dazi 官方格式一律不动；不联网、不启动 UI。

编号说明：Phase 33 的 ADR 是连续的——213（part1），本收口
为 214；Phase 29 的 ADR 链 204 / 205 / 206、Phase 30 的
207 / 208、Phase 31 的 209 / 210 仍须恰各一篇。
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
ERROR_CHART = REPO_ROOT / "src/qml/settings/DailyCharHistoryChart.qml"
METRIC_CHART = REPO_ROOT / "src/qml/settings/DailyCharHistoryMetricChart.qml"
RANGE_CHART = REPO_ROOT / "src/qml/settings/DailyCharHistoryRangeChart.qml"
QMLDIR = REPO_ROOT / "src/qml/settings/qmldir"
BRIDGE = REPO_ROOT / "src/backend/presentation/bridge.py"
ADAPTER = REPO_ROOT / "src/backend/presentation/adapters/char_stats_adapter.py"
PART1_29 = REPO_ROOT / "tests" / "test_phase29_part1_daily_char_history.py"
PART2_29 = REPO_ROOT / "tests" / "test_phase29_part2_daily_char_history_qml_entry.py"
CLOSURE_29 = REPO_ROOT / "tests" / "test_phase29_closure.py"
PART1_30 = REPO_ROOT / "tests" / "test_phase30_part1_daily_char_history_chart.py"
CLOSURE_30 = REPO_ROOT / "tests" / "test_phase30_closure.py"
PART1_31 = (
    REPO_ROOT / "tests" / "test_phase31_part1_daily_char_history_metric_charts.py"
)
CLOSURE_31 = REPO_ROOT / "tests" / "test_phase31_closure.py"
PART1_33 = REPO_ROOT / "tests" / "test_phase33_part1_daily_char_history_range_chart.py"

_spec = importlib.util.spec_from_file_location("char_stats_sync_cli_33c", SCRIPT)
assert _spec is not None and _spec.loader is not None
cli = importlib.util.module_from_spec(_spec)
sys.modules["char_stats_sync_cli_33c"] = cli
_spec.loader.exec_module(cli)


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


def _seed_repo(tmp_path: Path, name: str, rows: list[DailyCharStat]) -> None:
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / name))
    try:
        repo.init_db()
        repo.add_daily_batch(rows)
    finally:
        repo.close()


def _history(tmp_path: Path, char: str, start: str, end: str) -> dict:
    service = CharStatsService(
        repository=SqliteCharStatsRepository(db_path=str(tmp_path / "h.db"))
    )
    return service.daily_char_history(char, start, end)


def _segments(series: list[dict]) -> list[list[dict]]:
    """ADR-207 断点规则的可执行表述：按 hasRecord 切段（平均 / 最慢线用）。"""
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


def _min_segments(series: list[dict]) -> list[list[dict]]:
    """最快线的切段：hasRecord 且 minMs > 0 才成点，minMs == 0 断开该线。"""
    segments: list[list[dict]] = []
    current: list[dict] = []
    for item in series:
        if not item.get("hasRecord") or not (item.get("minMs") or 0) > 0:
            if current:
                segments.append(current)
                current = []
            continue
        current.append(item)
    if current:
        segments.append(current)
    return segments


def _read_adr(number: int) -> str:
    matches = sorted((REPO_ROOT / "docs" / "decisions").glob(f"{number}-*.md"))
    assert len(matches) == 1, f"ADR-{number} 必须恰有一篇"
    return matches[0].read_text(encoding="utf-8")


# 与 Phase 33-part1 测试同款种子：10-01、10-02 有记录，10-03 与
# 10-05 为占位天，10-04 为全错天（minMs 哨兵 0、maxMs 实值 500）。
_SEED = [
    _row(
        "2026-10-01",
        "的",
        count=10,
        errors=1,
        total_ms=2000.0,
        min_ms=200.0,
        max_ms=300.0,
    ),
    _row(
        "2026-10-02",
        "的",
        count=5,
        errors=0,
        total_ms=1500.0,
        min_ms=250.0,
        max_ms=400.0,
    ),
    _row(
        "2026-10-04",
        "的",
        count=10,
        errors=10,
        total_ms=1000.0,
        min_ms=0.0,
        max_ms=500.0,
    ),
]


class TestPhase33Adrs:
    def test_part_adrs_and_closure_adr_exist(self) -> None:
        assert "Phase 29-part1" in _read_adr(204)
        assert "Phase 29-part2" in _read_adr(205)
        assert "Phase 29-part3" in _read_adr(206)
        assert "Phase 30-part1" in _read_adr(207)
        assert "Phase 30-part2" in _read_adr(208)
        assert "Phase 31-part1" in _read_adr(209)
        assert "Phase 31-part2" in _read_adr(210)
        assert "Phase 33-part1" in _read_adr(213)
        closure = _read_adr(214)
        assert "Phase 33-part2" in closure
        assert "耗时区间图" in closure
        # 收口 ADR 明确区间图与多设备水位同步、52dazi 官方格式仍为未做事项。
        assert "多设备水位同步" in closure
        assert "52dazi" in closure

    def test_part_test_files_still_present(self) -> None:
        assert PART1_29.exists()
        assert PART2_29.exists()
        assert CLOSURE_29.exists()
        assert PART1_30.exists()
        assert CLOSURE_30.exists()
        assert PART1_31.exists()
        assert CLOSURE_31.exists()
        assert PART1_33.exists()


class TestRangeHistoryInvariants:
    def test_continuous_series_and_range_segments(self, tmp_path: Path) -> None:
        _seed_repo(tmp_path, "h.db", _SEED)
        history = _history(tmp_path, "的", "2026-10-01", "2026-10-05")
        series = history["series"]
        assert [d["day"] for d in series] == [
            "2026-10-01",
            "2026-10-02",
            "2026-10-03",
            "2026-10-04",
            "2026-10-05",
        ]
        by_day = {d["day"]: d for d in series}
        assert by_day["2026-10-01"]["avgMs"] == 200.0
        assert by_day["2026-10-01"]["minMs"] == 200.0
        assert by_day["2026-10-01"]["maxMs"] == 300.0
        assert by_day["2026-10-02"]["avgMs"] == 300.0
        assert by_day["2026-10-02"]["minMs"] == 250.0
        assert by_day["2026-10-02"]["maxMs"] == 400.0
        # 全错天：minMs 哨兵 0、avgMs / maxMs 为实值，区间图只断最快线。
        assert by_day["2026-10-04"]["avgMs"] == 100.0
        assert by_day["2026-10-04"]["minMs"] == 0.0
        assert by_day["2026-10-04"]["maxMs"] == 500.0
        # 占位天：三值均为 0，但 hasRecord 为假——门控只能看 hasRecord。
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
        # 断点分段：平均 / 最慢线两段（10-01~10-02、孤立 10-04），
        # 最快线只有一段（10-01~10-02），10-04 因哨兵 0 不成点。
        assert [[d["day"] for d in s] for s in _segments(series)] == [
            ["2026-10-01", "2026-10-02"],
            ["2026-10-04"],
        ]
        assert [[d["day"] for d in s] for s in _min_segments(series)] == [
            ["2026-10-01", "2026-10-02"],
        ]
        assert [[d["minMs"] for d in s] for s in _min_segments(series)] == [
            [200.0, 250.0]
        ]
        assert [[d["maxMs"] for d in s] for s in _segments(series)] == [
            [300.0, 400.0],
            [500.0],
        ]
        # 轴顶规则：轴底 10、1.15 裕度、无 100 上限——maxMs 最大 500
        # → ceil(500 * 1.15) = 575，轴底 10 不起作用。
        recorded = [d for d in series if d["hasRecord"]]
        assert max(10, math.ceil(max(d["maxMs"] for d in recorded) * 1.15)) == 575
        # 区间三线满足构造序：哨兵天除外，minMs <= avgMs <= maxMs。
        for d in recorded:
            if d["minMs"] > 0:
                assert d["minMs"] <= d["avgMs"] <= d["maxMs"]

    def test_all_placeholder_series_has_no_segments(self, tmp_path: Path) -> None:
        _seed_repo(tmp_path, "h.db", [_row("2026-10-01", "我")])
        history = _history(tmp_path, "的", "2026-10-01", "2026-10-03")
        assert history["totals"]["total_keystrokes"] == 0
        assert history["first_record_day"] is None
        assert history["last_record_day"] is None
        assert len(history["series"]) == 3
        assert all(entry["hasRecord"] is False for entry in history["series"])
        # 全是占位天：零段，四图都不画空轴。
        assert _segments(history["series"]) == []
        assert _min_segments(history["series"]) == []

    def test_export_file_equals_service_history_and_loaded_payload(
        self, tmp_path: Path
    ) -> None:
        _seed_repo(tmp_path, "h.db", _SEED)
        service = CharStatsService(
            repository=SqliteCharStatsRepository(db_path=str(tmp_path / "h.db"))
        )
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured: list[dict] = []
        adapter.charStatsDailyCharHistoryLoaded.connect(captured.append)
        adapter.loadDailyCharHistory("的", "2026-10-01", "2026-10-05")
        assert len(captured) == 1
        out = tmp_path / "history.json"
        adapter.exportDailyCharHistory("的", "2026-10-01", "2026-10-05", str(out))
        exported = json.loads(out.read_text(encoding="utf-8"))
        # 查看 payload、导出文件、Service 轨迹三路同源：四张图的
        # 输入 series 与导出文件是同一份 series，不是两套口径。
        assert exported == service.daily_char_history("的", "2026-10-01", "2026-10-05")
        assert exported["series"] == captured[0]["series"]
        # 区间图输入契约：每项含 day / avgMs / minMs / maxMs / hasRecord。
        for entry in exported["series"]:
            assert {"day", "avgMs", "minMs", "maxMs", "hasRecord"} <= set(entry)


class TestCliRangeClosure:
    def test_stdout_and_out_file_agree(self, tmp_path, capsys) -> None:
        db = str(tmp_path / "h.db")
        _seed_repo(tmp_path, "h.db", _SEED)
        assert (
            cli._cmd_daily_char_history(
                argparse.Namespace(
                    char="的",
                    start="2026-10-01",
                    end="2026-10-05",
                    db=db,
                    out=None,
                )
            )
            == 0
        )
        stdout_history = json.loads(capsys.readouterr().out)
        out = str(tmp_path / "history.json")
        assert (
            cli._cmd_daily_char_history(
                argparse.Namespace(
                    char="的",
                    start="2026-10-01",
                    end="2026-10-05",
                    db=db,
                    out=out,
                )
            )
            == 0
        )
        assert json.loads(Path(out).read_text(encoding="utf-8")) == stdout_history


class TestQmlFourChartWiring:
    def test_four_charts_order_instances_and_heights(self) -> None:
        text = SECTION.read_text(encoding="utf-8")
        error_pos = text.index("DailyCharHistoryChart {")
        avg_pos = text.index('metricField: "avgMs"', error_pos)
        count_pos = text.index('metricField: "charCount"', error_pos)
        detail_pos = text.index("text: dailyCharHistorySeriesText", error_pos)
        range_pos = text.index("DailyCharHistoryRangeChart {", detail_pos)
        status_pos = text.index("text: dailyCharHistoryStatusText", range_pos)
        # 顺序：错误率图 → 平均耗时图 → 击键数图 → 逐日文本明细 →
        # 耗时区间图 → 状态行；区间图不插队改旧顺序，只在明细后补充。
        assert error_pos < avg_pos < count_pos < detail_pos
        assert detail_pos < range_pos < status_pos
        block = text[error_pos:detail_pos]
        assert block.count("DailyCharHistoryChart {") == 1
        assert block.count("DailyCharHistoryMetricChart {") == 2
        assert block.count("historySeries: dailyCharHistorySeries") == 3
        assert block.count("Layout.preferredHeight: 212") == 3
        range_block = text[detail_pos:status_pos]
        assert range_block.count("DailyCharHistoryRangeChart {") == 1
        # Phase 36-part1 起总耗时图追加在区间图之后，明细后区块
        # 由 1 张扩为 2 张（区间图 + 总耗时图），见 ADR-219。
        assert range_block.count("historySeries: dailyCharHistorySeries") == 2
        assert range_block.count("Layout.preferredHeight: 212") == 2
        # 四图同门控、同一 series；柱状图实例仍为 6：本轮加的是
        # 折线图，不是柱状图。
        assert "visible: dailyCharHistoryLoaded" in text
        assert text.count("DailyRankingBarChart {") == 6
        qmldir = QMLDIR.read_text(encoding="utf-8")
        assert "DailyCharHistoryChart 254.0 DailyCharHistoryChart.qml" in qmldir
        assert (
            "DailyCharHistoryMetricChart 254.0 DailyCharHistoryMetricChart.qml"
            in qmldir
        )
        assert (
            "DailyCharHistoryRangeChart 254.0 DailyCharHistoryRangeChart.qml" in qmldir
        )
        # qmldir 注册唯一：同名组件不得重复注册。
        assert qmldir.count("DailyCharHistoryRangeChart") == 2  # 声明行 + 文件名

    def test_loaded_sets_series_failed_clears_export_preserves(self) -> None:
        text = SECTION.read_text(encoding="utf-8")
        loaded = text.split("function onCharStatsDailyCharHistoryLoaded")[1].split(
            "function onCharStatsDailyCharHistoryFailed"
        )[0]
        assert "dailyCharHistorySeries = _cleanEntries(data.series, 366)" in loaded
        failed = text.split("function onCharStatsDailyCharHistoryFailed")[1].split(
            "function onCharStatsDailyCharHistoryExported"
        )[0]
        assert "dailyCharHistorySeries = []" in failed
        exported = text.split("function onCharStatsDailyCharHistoryExported")[1].split(
            "function onCharStatsDailyCharHistoryExportFailed"
        )[0]
        assert "dailyCharHistorySeries" not in exported
        export_failed = text.split("function onCharStatsDailyCharHistoryExportFailed")[
            1
        ]
        assert "dailyCharHistorySeries" not in export_failed

    def test_range_component_three_lines_and_sentinel(self) -> None:
        assert RANGE_CHART.exists()
        text = RANGE_CHART.read_text(encoding="utf-8")
        # 动态分段建线：先清旧线，再按段 createSeries。
        assert "removeAllSeries()" in text
        assert "createSeries(ChartView.SeriesTypeLine" in text
        assert "if (!_isEntry(item) || item.hasRecord !== true)" in text
        refresh = text.split("function _refreshSeries()")[1]
        assert refresh.index(
            "if (!_isEntry(item) || item.hasRecord !== true)"
        ) < refresh.index("avgSegment.push")
        assert "pointsVisible = true" in text
        # 三线各建各的段：flush 时按字段取 minMs / avgMs / maxMs，
        # 上下界共用次要色、平均线主色；区间端点没有好坏语义，
        # 成功色 / 警示色不得出现在这里。
        assert 'flushSegment(minSegment, "minMs"' in text
        assert 'flushSegment(avgSegment, "avgMs"' in text
        assert 'flushSegment(maxSegment, "maxMs"' in text
        assert "property color boundColor" in text
        assert "property color avgColor" in text
        assert "systemCriticalColor" not in text
        assert "systemSuccessColor" not in text
        # min 哨兵门控在最快线 append 之前：minMs > 0 才进最快段。
        assert "if (Number.isFinite(minValue) && minValue > 0)" in refresh
        assert refresh.index(
            "if (Number.isFinite(minValue) && minValue > 0)"
        ) < refresh.index("minSegment.push")
        assert "minMs == 0" in text
        assert "尚无正确击键" in text
        # 轴底 10ms、1.15 裕度、无百分比上限；轴顶只看 maxMs。
        assert "property real axisFloor: 10" in text
        assert "Math.max(axisFloor, Math.ceil(maxValue * 1.15))" in text
        assert "Math.min(100" not in text
        assert 'property string axisLabelFormat: "%.1f"' in text
        assert "_lineValue(recorded[i], fields[k])" in text
        # 全占位不画空轴，占位天不画成 0 的文案齐全。
        assert "if (_isRecordedPoint(series[i]))" in text
        assert "暂无有记录天，折线图无点可画（无记录天不画成 0）" in text

    def test_error_and_metric_charts_untouched_semantics(self) -> None:
        error_text = ERROR_CHART.read_text(encoding="utf-8")
        # 错误率图仍是错误率单线、轴顶不超 100%，本轮不改它。
        assert "Math.min(100, Math.max(5, Math.ceil(maxValue * 1.15)))" in error_text
        assert "systemCriticalColor" in error_text
        metric_text = METRIC_CHART.read_text(encoding="utf-8")
        # 量纲分图仍只读 metricField：minMs / maxMs 从未进过它，本轮
        # 不顺手把它改成区间图——区间是新组件的职责。
        assert "minMs" not in metric_text
        assert "maxMs" not in metric_text

    def test_bridge_and_adapter_wiring_and_card_text(self) -> None:
        bridge = BRIDGE.read_text(encoding="utf-8")
        adapter = ADAPTER.read_text(encoding="utf-8")
        for name in (
            "charStatsDailyCharHistoryLoaded",
            "charStatsDailyCharHistoryFailed",
            "charStatsDailyCharHistoryExported",
            "charStatsDailyCharHistoryExportFailed",
            "loadCharStatsDailyCharHistory",
            "exportCharStatsDailyCharHistory",
            "exportCharStatsDailyCharHistoryTo",
        ):
            assert name in bridge, name
        for name in (
            "charStatsDailyCharHistoryLoaded",
            "charStatsDailyCharHistoryFailed",
            "charStatsDailyCharHistoryExported",
            "charStatsDailyCharHistoryExportFailed",
            "loadDailyCharHistory",
            "exportDailyCharHistory",
        ):
            assert name in adapter, name
        assert "char-stats-daily-char-history.json" in bridge
        # 设置页卡片文案：三图描述子串原样保留，另加区间图与哨兵说明。
        section = SECTION.read_text(encoding="utf-8")
        assert "错误率折线图、平均耗时折线图、击键数折线图加逐日文本明细" in section
        assert "另有耗时区间图" in section
        assert "minMs 为 0 的天断开" in section
        assert "折线图按断点语义画，无记录天不画点、不连线、不补零" in section
        assert "孤立单日只画点" in section
