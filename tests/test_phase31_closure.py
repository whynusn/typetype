"""Phase 31 完成宣告收口门禁（见 ADR-210）。

审计 Phase 31 的既定范围是否全部落地：Phase 31 只有 part1
（ADR-209：断点语义的单字历史轨迹平均耗时 / 击键数分图——
新增通用量纲分图组件 DailyCharHistoryMetricChart.qml，错误率
图之后、逐日文本明细之前再加两张分图，三图共享
dailyCharHistoryLoaded 门控与同一 dailyCharHistorySeries；
后端领域 / Service / Adapter / Bridge / CLI 一行未动）与本
收口 part2。本轮不新增任何统计口径、载体格式、合并语义与
界面组件：收口门禁把 part1 + Phase 29 / Phase 30 轨迹链的
不变量锁死为自动化测试——领域 + Service + CLI + QML 四路
同口径、逐日连续展开含无记录占位天、三图同断点分段（无
记录天不画点、不连线、不补零）、量纲各一图一轴（错误率轴
顶不超 100%，耗时 / 次数轴底 10、1.15 裕度、无上限）、横轴
自然日历下标、导出文件即 Service 轨迹、Loaded 设 series /
Failed 清空 / 导出不碰已展示图。多设备水位同步与 52dazi
官方格式一律不动；不联网、不启动 UI。

编号说明：Phase 31 的 ADR 是连续的——209（part1），本收口
为 210；Phase 29 的 ADR 链 204 / 205 / 206、Phase 30 的
207 / 208 仍须恰各一篇。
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

_spec = importlib.util.spec_from_file_location("char_stats_sync_cli_31c", SCRIPT)
assert _spec is not None and _spec.loader is not None
cli = importlib.util.module_from_spec(_spec)
sys.modules["char_stats_sync_cli_31c"] = cli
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


def _history(tmp_path: Path, char: str, start: str, end: str) -> dict:
    service = CharStatsService(
        repository=SqliteCharStatsRepository(db_path=str(tmp_path / "h.db"))
    )
    return service.daily_char_history(char, start, end)


def _segments(series: list[dict]) -> list[list[dict]]:
    """ADR-207 / ADR-209 断点规则的可执行表述：按 hasRecord 切段。"""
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


def _read_adr(number: int) -> str:
    matches = sorted((REPO_ROOT / "docs" / "decisions").glob(f"{number}-*.md"))
    assert len(matches) == 1, f"ADR-{number} 必须恰有一篇"
    return matches[0].read_text(encoding="utf-8")


_SEED = [
    _row("2026-10-01", "的", count=10, errors=5),
    _row("2026-10-01", "的", count=5, errors=0, total_ms=1000.0),
    _row("2026-10-02", "的", count=10, errors=0),
    _row("2026-10-04", "的", count=10, errors=10),
    _row("2026-10-02", "罕", count=1, errors=1),
    _row("2026-10-06", "的", count=99, errors=9),
]

_METRIC_SEED = [
    _row("2026-10-01", "的", count=10, errors=5, total_ms=2000.0),
    _row("2026-10-02", "的", count=5, errors=0, total_ms=1500.0),
    _row("2026-10-04", "的", count=10, errors=10, total_ms=1000.0),
]


class TestPhase31Adrs:
    def test_part_adrs_and_closure_adr_exist(self) -> None:
        assert "Phase 29-part1" in _read_adr(204)
        assert "Phase 29-part2" in _read_adr(205)
        assert "Phase 29-part3" in _read_adr(206)
        assert "Phase 30-part1" in _read_adr(207)
        assert "Phase 30-part2" in _read_adr(208)
        assert "Phase 31-part1" in _read_adr(209)
        closure = _read_adr(210)
        assert "Phase 31-part2" in closure
        assert "断点" in closure
        # 收口 ADR 明确三图与多设备水位同步、52dazi 官方格式仍为未做事项。
        assert "平均耗时" in closure
        assert "击键数" in closure
        assert "多设备水位同步" in closure
        assert "52dazi" in closure

    def test_part_test_files_still_present(self) -> None:
        assert PART1_29.exists()
        assert PART2_29.exists()
        assert CLOSURE_29.exists()
        assert PART1_30.exists()
        assert CLOSURE_30.exists()
        assert PART1_31.exists()


class TestHistoryAndMetricInvariants:
    def test_continuous_series_gap_and_segmentation(self, tmp_path: Path) -> None:
        _seed_repo(tmp_path, "h.db", _SEED)
        history = _history(tmp_path, "的", "2026-10-01", "2026-10-05")
        # 同日两行加法聚合：10-01 为 15 次 / 5 错；区间外行 10-06
        # 与他字“罕”不计入；10-03 与 10-05 无记录占位不断档。
        assert history["days_in_range"] == 5
        assert history["days_with_records"] == 3
        assert history["days_without_records"] == 2
        series = history["series"]
        assert [entry["day"] for entry in series] == [
            "2026-10-01",
            "2026-10-02",
            "2026-10-03",
            "2026-10-04",
            "2026-10-05",
        ]
        assert series[0]["charCount"] == 15
        assert series[0]["errorRate"] == 33.3
        assert series[0]["hasRecord"] is True
        # 练了但全对（10-02，errorRate 0.0、hasRecord 真）与无记录
        # 占位天（10-03，errorRate 0.0、hasRecord 假）可区分——
        # 占位天绝不能画成 0 点。
        assert series[1]["errorRate"] == 0.0
        assert series[1]["hasRecord"] is True
        assert series[2] == {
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
        # 断点分段：10-01/10-02 一段，10-03 断开，10-04 孤立成段，
        # 10-05 占位不断尾；全错的 10-04 仍在 100% 量程内。
        assert [[d["day"] for d in seg] for seg in _segments(series)] == [
            ["2026-10-01", "2026-10-02"],
            ["2026-10-04"],
        ]
        assert series[3]["errorRate"] == 100.0

    def test_all_placeholder_series_has_no_segments(self, tmp_path: Path) -> None:
        _seed_repo(tmp_path, "h.db", [_row("2026-10-01", "我")])
        history = _history(tmp_path, "的", "2026-10-01", "2026-10-03")
        assert history["totals"]["total_keystrokes"] == 0
        assert history["first_record_day"] is None
        assert history["last_record_day"] is None
        assert len(history["series"]) == 3
        assert all(entry["hasRecord"] is False for entry in history["series"])
        # 全是占位天：零段，三图都不画空轴。
        assert _segments(history["series"]) == []

    def test_metric_segments_and_axis_rule(self, tmp_path: Path) -> None:
        _seed_repo(tmp_path, "h.db", _METRIC_SEED)
        history = _history(tmp_path, "的", "2026-10-01", "2026-10-05")
        series = history["series"]
        segments = _segments(series)
        assert [[d["day"] for d in s] for s in segments] == [
            ["2026-10-01", "2026-10-02"],
            ["2026-10-04"],
        ]
        # 每段的量纲值与 payload 一致：分图读到的就是这些数；
        # 占位天 10-03 的 avgMs / charCount 均为 0，但 hasRecord
        # 为假，分图门控只能看 hasRecord，不能看数值是否为 0。
        assert [[d["avgMs"] for d in s] for s in segments] == [[200.0, 300.0], [100.0]]
        assert [[d["charCount"] for d in s] for s in segments] == [[10, 5], [10]]
        recorded = [d for d in series if d["hasRecord"]]
        # 轴顶规则：轴底 10、1.15 裕度、无 100 上限——平均耗时
        # max 300 → 345，击键数 max 10 → 12（10*1.15=11.5 → ceil 12）。
        assert max(10, math.ceil(max(d["avgMs"] for d in recorded) * 1.15)) == 345
        assert max(10, math.ceil(max(d["charCount"] for d in recorded) * 1.15)) == 12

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
        # 查看 payload、导出文件、Service 轨迹三路同源：三张图的
        # 输入 series 与导出文件是同一份 series，不是两套口径。
        assert exported == service.daily_char_history("的", "2026-10-01", "2026-10-05")
        assert exported["series"] == captured[0]["series"]


class TestCliChartClosure:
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


class TestQmlThreeChartLoopWiring:
    def test_three_charts_order_instances_and_heights(self) -> None:
        text = SECTION.read_text(encoding="utf-8")
        error_pos = text.index("DailyCharHistoryChart {")
        avg_pos = text.index('metricField: "avgMs"', error_pos)
        count_pos = text.index('metricField: "charCount"', error_pos)
        detail_pos = text.index("text: dailyCharHistorySeriesText", error_pos)
        # 顺序：错误率图 → 平均耗时图 → 击键数图 → 逐日文本明细。
        assert error_pos < avg_pos < count_pos < detail_pos
        block = text[error_pos:detail_pos]
        assert block.count("DailyCharHistoryChart {") == 1
        assert block.count("DailyCharHistoryMetricChart {") == 2
        assert block.count('metricField: "avgMs"') == 1
        assert block.count('metricField: "charCount"') == 1
        # 三图同门控、同一 series、同高度 212。
        assert block.count("historySeries: dailyCharHistorySeries") == 3
        assert block.count("Layout.preferredHeight: 212") == 3
        assert "visible: dailyCharHistoryLoaded" in text
        # 柱状图实例仍为 6：本轮加的是折线图，不是柱状图。
        assert text.count("DailyRankingBarChart {") == 6
        qmldir = QMLDIR.read_text(encoding="utf-8")
        assert "DailyCharHistoryChart 254.0 DailyCharHistoryChart.qml" in qmldir
        assert (
            "DailyCharHistoryMetricChart 254.0 DailyCharHistoryMetricChart.qml"
            in qmldir
        )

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

    def test_metric_component_gap_and_axis_semantics(self) -> None:
        text = METRIC_CHART.read_text(encoding="utf-8")
        assert METRIC_CHART.exists()
        # 动态分段建线：先清旧线，再按段 createSeries。
        assert "removeAllSeries()" in text
        assert "createSeries(ChartView.SeriesTypeLine" in text
        assert "if (!_isRecordedPoint(item))" in text
        refresh = text.split("function _refreshSeries()")[1]
        assert "_isRecordedPoint(item)" in refresh
        assert "flushSegment()" in refresh
        # 孤立单日只画点：pointsVisible 必须开。
        assert "pointsVisible = true" in text
        # 分图只读 metricField 指定的那一项，不碰其余量纲。
        assert "item[metricField]" in text
        assert "onMetricFieldChanged: _refreshSeries()" in text
        # 量纲各一轴：轴底 10、1.15 裕度、无百分比上限；颜色与
        # 同量纲榜单同款（耗时主色、次数成功色），警示色不得出现。
        assert "property real axisFloor: 10" in text
        assert "Math.max(axisFloor, Math.ceil(maxValue * 1.15))" in text
        assert "Math.min(100" not in text
        assert "systemCriticalColor" not in text
        assert 'metricField === "charCount" ? "%d" : "%.1f"' in text
        # 全占位不画空轴，占位天不画成 0 的文案齐全。
        assert "暂无有记录天，折线图无点可画（无记录天不画成 0）" in text
        assert "displaySeries.length - 1" in text

    def test_error_chart_untouched_semantics(self) -> None:
        text = ERROR_CHART.read_text(encoding="utf-8")
        # 错误率图仍是错误率单线、轴顶不超 100%，本轮不改它。
        assert "Math.min(100, Math.max(5, Math.ceil(maxValue * 1.15)))" in text
        assert "systemCriticalColor" in text
        assert "avgMs" not in text
        assert "charCount" not in text

    def test_bridge_and_adapter_wiring(self) -> None:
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
        # 设置页卡片文案同步为三图加文本明细。
        section = SECTION.read_text(encoding="utf-8")
        assert "错误率折线图、平均耗时折线图、击键数折线图加逐日文本明细" in section
        assert "折线图按断点语义画，无记录天不画点、不连线、不补零" in section
        assert "孤立单日只画点" in section
