"""Phase 35 完成宣告收口门禁（见 ADR-218）。

审计 Phase 35 的既定范围是否全部落地：Phase 35 只有 part1
（ADR-217：单字历史轨迹正确字数折线图——新增 QML 组件
DailyCharHistoryCorrectCountChart.qml，正确字数单线（字，成功色，
宽 2），轴底 5 字、1.15 裕度、刻度取整（%d）、无 100 上限；断点
语义同 ADR-207，门控只能是 hasRecord——有记录且全错的天正确字
数确为 0，画在 0 刻度上，与无记录天的空白可区分；正确字数图放
在展示区最前、错误字数图之前，同门控同一 series，高度 212；正确
字数由 QML 侧 charCount − errorCharCount 精确派生，后端领域 /
Service / Adapter / Bridge / CLI 一行未动）与本收口 part2。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：收口门
禁把 part1 + Phase 29 / Phase 30 / Phase 31 / Phase 33 / Phase 34
轨迹链的不变量锁死为自动化测试——领域 + Service + CLI + QML
四路同口径、逐日连续展开含无记录占位天、六图同断点分段（无记录
天不画点、不连线、不补零）、区间图最快线另有哨兵断点、正确字数
图同击键数不同正确量的两天不再同高、量纲各一图一轴（错误率轴顶
不超 100%，正确字数与错误字数轴底 5 字、刻度取整、无上限）、横轴
自然日历下标、导出文件即 Service 轨迹、Loaded 设 series / Failed
清空 / 导出不碰已展示图。多设备水位同步与 52dazi 官方格式一律
不动；不联网、不启动 UI。

编号说明：Phase 35 的 ADR 是连续的——217（part1），本收口
为 218；Phase 29 的 ADR 链 204 / 205 / 206、Phase 30 的
207 / 208、Phase 31 的 209 / 210、Phase 33 的 213 / 214、
Phase 34 的 215 / 216 仍须恰各一篇。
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
CORRECT_CHART = REPO_ROOT / "src/qml/settings/DailyCharHistoryCorrectCountChart.qml"
COUNT_CHART = REPO_ROOT / "src/qml/settings/DailyCharHistoryErrorCountChart.qml"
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
CLOSURE_33 = REPO_ROOT / "tests" / "test_phase33_closure.py"
PART1_34 = (
    REPO_ROOT / "tests" / "test_phase34_part1_daily_char_history_error_count_chart.py"
)
CLOSURE_34 = REPO_ROOT / "tests" / "test_phase34_closure.py"
PART1_35 = (
    REPO_ROOT / "tests" / "test_phase35_part1_daily_char_history_correct_count_chart.py"
)

_spec = importlib.util.spec_from_file_location("char_stats_sync_cli_35c", SCRIPT)
assert _spec is not None and _spec.loader is not None
cli = importlib.util.module_from_spec(_spec)
sys.modules["char_stats_sync_cli_35c"] = cli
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
    """ADR-207 断点规则的可执行表述：按 hasRecord 切段。"""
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


def _correct_values(series: list[dict]) -> list[list[int]]:
    """正确字数 = charCount − errorCharCount，逐段展开。"""
    return [
        [d["charCount"] - d["errorCharCount"] for d in segment]
        for segment in _segments(series)
    ]


def _read_adr(number: int) -> str:
    matches = sorted((REPO_ROOT / "docs" / "decisions").glob(f"{number}-*.md"))
    assert len(matches) == 1, f"ADR-{number} 必须恰有一篇"
    return matches[0].read_text(encoding="utf-8")


# 与 Phase 34 收口同款关键种子：10-01 与 10-02 错误率同为 10%，
# 正确字数 90 与 9 不同；10-03 与 10-05 为占位天，10-04 为全错天
# （minMs 哨兵 0、正确字数 0、错误字数等于击键数）；10-02 与 10-04
# 击键数同为 10，正确字数 9 与 0 不同——击键数图上两天同高，
# 正确字数图上一高一零，这正是新图的存在理由。
_SEED = [
    _row(
        "2026-10-01",
        "的",
        count=100,
        errors=10,
        total_ms=20000.0,
        min_ms=150.0,
        max_ms=300.0,
    ),
    _row(
        "2026-10-02",
        "的",
        count=10,
        errors=1,
        total_ms=2000.0,
        min_ms=200.0,
        max_ms=300.0,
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


class TestPhase35Adrs:
    def test_part_adrs_and_closure_adr_exist(self) -> None:
        assert "Phase 29-part1" in _read_adr(204)
        assert "Phase 29-part2" in _read_adr(205)
        assert "Phase 29-part3" in _read_adr(206)
        assert "Phase 30-part1" in _read_adr(207)
        assert "Phase 30-part2" in _read_adr(208)
        assert "Phase 31-part1" in _read_adr(209)
        assert "Phase 31-part2" in _read_adr(210)
        assert "Phase 33-part1" in _read_adr(213)
        assert "Phase 33-part2" in _read_adr(214)
        assert "Phase 34-part1" in _read_adr(215)
        assert "Phase 34-part2" in _read_adr(216)
        assert "Phase 35-part1" in _read_adr(217)
        closure = _read_adr(218)
        assert "Phase 35-part2" in closure
        assert "正确字数" in closure
        # 收口 ADR 明确正确字数图与多设备水位同步、52dazi 官方格式
        # 仍为未做事项（后两者是后续候选，不是本轮范围）。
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
        assert CLOSURE_33.exists()
        assert PART1_34.exists()
        assert CLOSURE_34.exists()
        assert PART1_35.exists()


class TestCorrectCountHistoryInvariants:
    def test_continuous_series_and_correct_count_segments(self, tmp_path: Path) -> None:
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
        # 同错误率、不同正确量：错误率图上两天同高，新图上一高一低。
        assert by_day["2026-10-01"]["errorRate"] == 10.0
        assert by_day["2026-10-02"]["errorRate"] == 10.0
        assert (
            by_day["2026-10-01"]["charCount"] - by_day["2026-10-01"]["errorCharCount"]
            == 90
        )
        assert (
            by_day["2026-10-02"]["charCount"] - by_day["2026-10-02"]["errorCharCount"]
            == 9
        )
        # 同击键数、不同正确量：击键数图上两天同高，新图上一高一零。
        assert by_day["2026-10-02"]["charCount"] == 10
        assert by_day["2026-10-04"]["charCount"] == 10
        assert (
            by_day["2026-10-02"]["charCount"] - by_day["2026-10-02"]["errorCharCount"]
            == 9
        )
        assert (
            by_day["2026-10-04"]["charCount"] - by_day["2026-10-04"]["errorCharCount"]
            == 0
        )
        # 全错天：正确字数 0 但 hasRecord 为真，错误字数等于击键数，
        # 错误率为 100%，minMs 哨兵 0——0 是真实点，不是占位。
        assert by_day["2026-10-04"]["errorCharCount"] == 10
        assert by_day["2026-10-04"]["errorRate"] == 100.0
        assert by_day["2026-10-04"]["minMs"] == 0.0
        assert by_day["2026-10-04"]["hasRecord"] is True
        # 占位天：正确字数 0 但 hasRecord 为假——门控只能看 hasRecord。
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
        # 断点分段：两段（10-01~10-02、孤立 10-04），占位天不成点；
        # 最快线只有一段（10-01~10-02），10-04 因哨兵 0 不成点；
        # 正确字数逐段为 [90, 9] 与 [0]。
        assert [[d["day"] for d in s] for s in _segments(series)] == [
            ["2026-10-01", "2026-10-02"],
            ["2026-10-04"],
        ]
        assert _correct_values(series) == [[90, 9], [0]]
        assert [[d["day"] for d in s] for s in _min_segments(series)] == [
            ["2026-10-01", "2026-10-02"],
        ]
        # 正确字数轴顶规则：轴底 5、1.15 裕度、刻度取整、无 100 上限
        # ——最大正确字数 90 → ceil(90 * 1.15) = 104，轴底 5 不起作用。
        recorded = [d for d in series if d["hasRecord"]]
        assert (
            max(
                5,
                math.ceil(
                    max(d["charCount"] - d["errorCharCount"] for d in recorded) * 1.15
                ),
            )
            == 104
        )
        # 区间三线满足构造序：哨兵天除外，minMs <= avgMs <= maxMs。
        for d in recorded:
            if d["minMs"] > 0:
                assert d["minMs"] <= d["avgMs"] <= d["maxMs"]

    def test_all_correct_day_correct_equals_count(self, tmp_path: Path) -> None:
        _seed_repo(
            tmp_path,
            "h.db",
            [_row("2026-10-01", "的", count=10, errors=0, total_ms=2000.0)],
        )
        history = _history(tmp_path, "的", "2026-10-01", "2026-10-01")
        series = history["series"]
        assert len(series) == 1
        assert series[0]["charCount"] - series[0]["errorCharCount"] == 10
        assert series[0]["hasRecord"] is True
        assert _segments(series) == [series]

    def test_all_wrong_day_zero_is_real_point(self, tmp_path: Path) -> None:
        _seed_repo(
            tmp_path,
            "h.db",
            [_row("2026-10-01", "的", count=10, errors=10, total_ms=1000.0)],
        )
        history = _history(tmp_path, "的", "2026-10-01", "2026-10-01")
        series = history["series"]
        assert len(series) == 1
        assert series[0]["charCount"] - series[0]["errorCharCount"] == 0
        assert series[0]["hasRecord"] is True
        assert _segments(series) == [series]
        # 全错天轴顶：最大值 0 → 轴底 5 兜底，平线仍落在可见轴内。
        assert max(5, math.ceil(0 * 1.15)) == 5

    def test_all_placeholder_series_has_no_segments(self, tmp_path: Path) -> None:
        _seed_repo(tmp_path, "h.db", [_row("2026-10-01", "我")])
        history = _history(tmp_path, "的", "2026-10-01", "2026-10-03")
        assert history["totals"]["total_keystrokes"] == 0
        assert history["first_record_day"] is None
        assert history["last_record_day"] is None
        assert len(history["series"]) == 3
        assert all(entry["hasRecord"] is False for entry in history["series"])
        # 全是占位天：零段，六图都不画空轴。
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
        # 查看 payload、导出文件、Service 轨迹三路同源：六张图的
        # 输入 series 与导出文件是同一份 series，不是两套口径。
        assert exported == service.daily_char_history("的", "2026-10-01", "2026-10-05")
        assert exported["series"] == captured[0]["series"]
        # 正确字数图输入契约：每项含 day / charCount / errorCharCount /
        # hasRecord（正确字数由 QML 侧两项整数相减派生）。
        for entry in exported["series"]:
            assert {"day", "charCount", "errorCharCount", "hasRecord"} <= set(entry)


class TestCliCorrectCountClosure:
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


class TestQmlSixChartWiring:
    def test_six_charts_order_instances_and_heights(self) -> None:
        text = SECTION.read_text(encoding="utf-8")
        correct_pos = text.index("DailyCharHistoryCorrectCountChart {")
        count_pos = text.index("DailyCharHistoryErrorCountChart {")
        error_pos = text.index("DailyCharHistoryChart {")
        avg_pos = text.index('metricField: "avgMs"', error_pos)
        key_pos = text.index('metricField: "charCount"', error_pos)
        detail_pos = text.index("text: dailyCharHistorySeriesText", error_pos)
        range_pos = text.index("DailyCharHistoryRangeChart {", detail_pos)
        status_pos = text.index("text: dailyCharHistoryStatusText", range_pos)
        # 顺序：正确字数图 → 错误字数图 → 错误率图 → 平均耗时图 →
        # 击键数图 → 逐日文本明细 → 耗时区间图 → 状态行；正确字数图
        # 在最前是有意的（先看练对量、再看错误量），Phase 34 锁死的
        # 五图相对顺序与区块计数原样不动，区间图仍在明细之后。
        assert correct_pos < count_pos < error_pos < avg_pos < key_pos < detail_pos
        assert detail_pos < range_pos < status_pos
        block = text[correct_pos:detail_pos]
        assert block.count("DailyCharHistoryCorrectCountChart {") == 1
        assert block.count("DailyCharHistoryErrorCountChart {") == 1
        assert block.count("DailyCharHistoryChart {") == 1
        assert block.count("DailyCharHistoryMetricChart {") == 2
        assert block.count("historySeries: dailyCharHistorySeries") == 5
        assert block.count("Layout.preferredHeight: 212") == 5
        # Phase 34 的区块（错误字数图起）计数原样不动：新图只加在前面。
        old_block = text[count_pos:detail_pos]
        assert old_block.count("DailyCharHistoryErrorCountChart {") == 1
        assert old_block.count("DailyCharHistoryChart {") == 1
        assert old_block.count("DailyCharHistoryMetricChart {") == 2
        assert old_block.count("historySeries: dailyCharHistorySeries") == 4
        assert old_block.count("Layout.preferredHeight: 212") == 4
        range_block = text[detail_pos:status_pos]
        assert range_block.count("DailyCharHistoryRangeChart {") == 1
        # Phase 36-part1 起总耗时图追加在区间图之后，明细后区块
        # 由 1 张扩为 2 张（区间图 + 总耗时图），见 ADR-219。
        assert range_block.count("historySeries: dailyCharHistorySeries") == 2
        assert range_block.count("Layout.preferredHeight: 212") == 2
        # 六图同门控、同一 series；柱状图实例仍为 6：本轮加的是
        # 收口门禁，不是折线图也不是柱状图（图集仍为六张）。
        assert "visible: dailyCharHistoryLoaded" in text
        assert text.count("historySeries: dailyCharHistorySeries") == 7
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
        assert (
            "DailyCharHistoryErrorCountChart 254.0 "
            "DailyCharHistoryErrorCountChart.qml" in qmldir
        )
        assert (
            "DailyCharHistoryCorrectCountChart 254.0 "
            "DailyCharHistoryCorrectCountChart.qml" in qmldir
        )
        # qmldir 注册唯一：同名组件不得重复注册。
        assert qmldir.count("DailyCharHistoryCorrectCountChart") == 2  # 声明行 + 文件名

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

    def test_correct_count_component_semantics(self) -> None:
        assert CORRECT_CHART.exists()
        text = CORRECT_CHART.read_text(encoding="utf-8")
        # 动态分段建线：先清旧线，再按段 createSeries。
        assert "removeAllSeries()" in text
        assert "createSeries(ChartView.SeriesTypeLine" in text
        assert "if (!_isRecordedPoint(item))" in text
        refresh = text.split("function _refreshSeries()")[1]
        assert refresh.index("if (!_isRecordedPoint(item))") < refresh.index(
            "segment.push"
        )
        assert "pointsVisible = true" in text
        # 正确语义用成功色（与击键数图同款），不用警示色；只读
        # charCount / errorCharCount，其余数值口径不得出现在这里。
        assert "systemSuccessColor" in text
        assert "systemCriticalColor" not in text
        assert "charCount" in text
        assert "errorCharCount" in text
        assert "errorRate" not in text
        assert "minMs" not in text
        assert "maxMs" not in text
        assert "avgMs" not in text
        # 轴底 5 字、1.15 裕度、刻度取整；字数无天然上限，不设 100 封顶。
        assert "property real axisMax: Math.max(5, Math.ceil(maxValue * 1.15))" in text
        assert "Math.min(100" not in text
        assert 'labelFormat: "%d"' in text
        assert "_boundedValue(item.charCount, 0, 1000000000)" in text
        assert "_boundedValue(item.errorCharCount, 0, 1000000000)" in text
        assert "正确字数（字）" in text
        # 全占位不画空轴，占位天不画成 0 的文案齐全。
        assert "if (_isRecordedPoint(series[i]))" in text
        assert "暂无有记录天，折线图无点可画（无记录天不画成 0）" in text

    def test_other_charts_untouched_semantics(self) -> None:
        count_text = COUNT_CHART.read_text(encoding="utf-8")
        # 错误字数图仍是警示色单线，本轮不改它。
        assert "systemCriticalColor" in count_text
        assert "systemSuccessColor" not in count_text
        error_text = ERROR_CHART.read_text(encoding="utf-8")
        # 错误率图仍是错误率单线、轴顶不超 100%，本轮不改它。
        assert "Math.min(100, Math.max(5, Math.ceil(maxValue * 1.15)))" in error_text
        assert "systemCriticalColor" in error_text
        metric_text = METRIC_CHART.read_text(encoding="utf-8")
        # 量纲分图仍只读 metricField：errorCharCount / minMs / maxMs
        # 从未进过它，本轮不顺手把它改成正确字数图或区间图。
        assert "errorCharCount" not in metric_text
        assert "minMs" not in metric_text
        assert "maxMs" not in metric_text
        range_text = RANGE_CHART.read_text(encoding="utf-8")
        # 区间图仍是三线同轴、min 哨兵断最快线，本轮不改它。
        assert 'flushSegment(minSegment, "minMs"' in range_text
        assert "if (Number.isFinite(minValue) && minValue > 0)" in range_text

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
        # 设置页卡片文案：旧子串原样保留，另加正确字数图说明。
        section = SECTION.read_text(encoding="utf-8")
        assert "错误率折线图、平均耗时折线图、击键数折线图加逐日文本明细" in section
        assert "另有耗时区间图" in section
        assert "错误字数折线图" in section
        assert "先看绝对错误量" in section
        assert "正确字数折线图" in section
        assert "先看练对量" in section
        assert "minMs 为 0 的天断开" in section
        assert "折线图按断点语义画，无记录天不画点、不连线、不补零" in section
        assert "孤立单日只画点" in section
