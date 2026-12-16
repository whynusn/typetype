"""单字历史轨迹当日总耗时折线图（Phase 36-part1，见 ADR-219）。

Phase 35 收口后，单字历史轨迹已有六张断点语义折线图（正确字数 /
错误字数 / 错误率 / 平均耗时 / 击键数 / 耗时区间），但“那天为这个
字总共花了多久”仍无一张图：平均耗时图只给单次快慢，区间图只给
单次波动幅度——练得多但每次都快的一天，与练得少但每次都慢的一天，
平均耗时可能相近，总投入却完全不同。本轮把该量补齐为一张图：
后端 build_daily_char_history 的单日项新增 totalMs（当日原值加总，
1 位小数），区间 totals 新增 total_ms（与各日 totalMs 加总一致）；
其余口径不动，QML 新增当日总耗时图组件与设置页接线（放在耗时
区间图之后，六图相对顺序与区块计数原样不动）。

本轮锁死的规则：
- 总耗时单线（ms，主色，宽 2）：时长与百分比 / 计数 量纲不同，
  不合入错误率图，也不合入平均耗时图（平均与总量是两个量）；
  平均耗时图、区间图一行未动；
- totalMs 是后端原值加总，不是平均值反推：平均值已取整 1 位，
  反推会引入误差（鉴别用例：3 次共 100.0ms，平均 33.3ms，
  反推得 99.9ms，与原值差 0.1ms）；
- 断点语义与错误率图完全同款：横轴是自然日历下标（含占位天），
  无记录天不画点、不连线、不补 0，连续有记录天一段、孤立单日
  成段、全占位零段；门控只能是 hasRecord，不能是数值是否为 0；
- 轴底 10ms、1.15 裕度、刻度一位小数：毫秒没有天然上限，故不设
  错误率图那样的 100 轴顶上限；
- 设置页接线：总耗时图放在耗时区间图之后、状态行之前，共享
  dailyCharHistoryLoaded 门控与同一 dailyCharHistorySeries——
  放在区间图之后而不是六图之间是有意的：Phase 35 门禁锁死的六图
  相对顺序与区块计数原样不动，区间图仍在文本明细之后。
- 门禁演进（有意改动，非悄悄漂移）：Phase 29–Phase 35 的占位行
  全量相等断言与 totals 全量相等断言，因单日项与 totals 有意新增
  totalMs / total_ms 而同步更新（占位行加 totalMs 0.0，totals 加
  区间总耗时）；除该新增字段外，旧断言的全部字段与数值原样不动。

不联网、不启动 UI。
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
CHART = REPO_ROOT / "src/qml/settings/DailyCharHistoryTotalTimeChart.qml"
RANGE_CHART = REPO_ROOT / "src/qml/settings/DailyCharHistoryRangeChart.qml"
QMLDIR = REPO_ROOT / "src/qml/settings/qmldir"
ADR = (
    REPO_ROOT
    / "docs"
    / "decisions"
    / "219-phase36-daily-char-history-total-time-chart.md"
)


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


def _axis_max(values: list[float], floor: float = 10.0) -> int:
    return max(floor, math.ceil(max(values) * 1.15)) if values else int(floor)


# 关键种子：10-01（3 次共 100.0ms）与 10-02（10 次共 2000.0ms）
# 平均耗时分别为 33.3ms 与 200.0ms——只看平均图，两天“单次快慢”
# 差 6 倍；只看总耗时图，两天“总投入”差 20 倍，是两个量。
# 10-04（100 次共 20000.0ms）是总投入最大的一天。
_SEED = [
    _row(
        "2026-10-01", "的", count=3, errors=0, total_ms=100.0, min_ms=30.0, max_ms=40.0
    ),
    _row(
        "2026-10-02",
        "的",
        count=10,
        errors=1,
        total_ms=2000.0,
        min_ms=150.0,
        max_ms=300.0,
    ),
    _row(
        "2026-10-04",
        "的",
        count=100,
        errors=10,
        total_ms=20000.0,
        min_ms=150.0,
        max_ms=300.0,
    ),
]


def _history_payload(
    tmp_path: Path, start: str = "2026-10-01", end: str = "2026-10-05"
) -> dict:
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / "h.db"))
    try:
        repo.init_db()
        repo.add_daily_batch(_SEED)
    finally:
        repo.close()
    service = CharStatsService(
        repository=SqliteCharStatsRepository(db_path=str(tmp_path / "h.db"))
    )
    adapter = CharStatsAdapter(char_stats_service=service)
    adapter._thread_pool = SyncThreadPool()
    captured: list[dict] = []
    adapter.charStatsDailyCharHistoryLoaded.connect(captured.append)
    adapter.loadDailyCharHistory("的", start, end)
    assert len(captured) == 1
    return captured[0]


class TestTotalTimeChartComponent:
    def test_files_and_qmldir_registered(self) -> None:
        assert CHART.exists()
        assert RANGE_CHART.exists()
        qmldir = QMLDIR.read_text(encoding="utf-8")
        assert (
            "DailyCharHistoryTotalTimeChart 254.0 "
            "DailyCharHistoryTotalTimeChart.qml" in qmldir
        )
        # qmldir 注册唯一：同名组件不得重复注册。
        assert qmldir.count("DailyCharHistoryTotalTimeChart") == 2  # 声明行 + 文件名

    def test_gap_semantics_in_source(self) -> None:
        text = CHART.read_text(encoding="utf-8")
        # 动态分段建线：先清旧线，再按段 createSeries。
        assert "removeAllSeries()" in text
        assert "createSeries(ChartView.SeriesTypeLine" in text
        # 无记录天只触发 flush，不 append：门控必须在 append 之前。
        assert "if (!_isRecordedPoint(item))" in text
        refresh = text.split("function _refreshSeries()")[1]
        assert refresh.index("if (!_isRecordedPoint(item))") < refresh.index(
            "segment.push"
        )
        assert "pointsVisible = true" in text
        # 全占位时不画空轴：hasData 只看有记录天，不是 series 长度。
        assert "if (_isRecordedPoint(series[i]))" in text
        assert "暂无有记录天，折线图无点可画（无记录天不画成 0）" in text
        # 只读 totalMs：其余数值口径不得出现在这里（反推所用的
        # 平均值与击键数尤其不得出现，否则就是反推而非原值）。
        assert "totalMs" in text
        assert "_boundedValue(item.totalMs, 0, 1000000000000)" in text
        assert "charCount" not in text
        assert "errorCharCount" not in text
        assert "errorRate" not in text
        assert "minMs" not in text
        assert "maxMs" not in text
        assert "avgMs" not in text

    def test_time_axis_and_colour(self) -> None:
        text = CHART.read_text(encoding="utf-8")
        # 时长语义用主色（与平均耗时分图同款），不用成功色（那是
        # “越多越好”的计数语义）与警示色（那是错误语义）。
        assert "primaryColor" in text
        assert "systemSuccessColor" not in text
        assert "systemCriticalColor" not in text
        # 轴底 10ms、1.15 裕度、刻度一位小数；毫秒无天然上限，
        # 不设 100 封顶。
        assert "property real axisMax: Math.max(10, Math.ceil(maxValue * 1.15))" in text
        assert "Math.min(100" not in text
        assert 'labelFormat: "%.1f"' in text
        assert "当日总耗时（ms）" in text


class TestSectionWiring:
    def test_total_time_after_range_and_preserved_orders(self) -> None:
        text = SECTION.read_text(encoding="utf-8")
        correct_pos = text.index("DailyCharHistoryCorrectCountChart {")
        count_pos = text.index("DailyCharHistoryErrorCountChart {")
        error_pos = text.index("DailyCharHistoryChart {")
        detail_pos = text.index("text: dailyCharHistorySeriesText", error_pos)
        range_pos = text.index("DailyCharHistoryRangeChart {", detail_pos)
        total_pos = text.index("DailyCharHistoryTotalTimeChart {", range_pos)
        status_pos = text.index("text: dailyCharHistoryStatusText", total_pos)
        # Phase 35 锁死的六图顺序原样不动：正确字数 → 错误字数 →
        # 错误率 → 文本明细 → 区间图；新图只在区间图之后追加。
        assert correct_pos < count_pos < error_pos < detail_pos
        assert detail_pos < range_pos < total_pos < status_pos
        block = text[correct_pos:status_pos]
        assert block.count("DailyCharHistoryCorrectCountChart {") == 1
        assert block.count("DailyCharHistoryErrorCountChart {") == 1
        assert block.count("DailyCharHistoryChart {") == 1
        assert block.count("DailyCharHistoryMetricChart {") == 2
        assert block.count("DailyCharHistoryRangeChart {") == 1
        assert block.count("DailyCharHistoryTotalTimeChart {") == 1
        # 展示区共七张图、同门控、同一 series、等高 212。
        assert block.count("historySeries: dailyCharHistorySeries") == 7
        assert block.count("Layout.preferredHeight: 212") == 7
        # 区间图起的旧区块计数原样不动：新图只加在区间图之后。
        old_block = text[count_pos:range_pos]
        assert old_block.count("DailyCharHistoryErrorCountChart {") == 1
        assert old_block.count("DailyCharHistoryChart {") == 1
        assert old_block.count("DailyCharHistoryMetricChart {") == 2
        assert old_block.count("historySeries: dailyCharHistorySeries") == 4
        assert old_block.count("Layout.preferredHeight: 212") == 4

    def test_card_description_mentions_total_time_chart(self) -> None:
        text = SECTION.read_text(encoding="utf-8")
        # Phase 31 / Phase 33 / Phase 34 / Phase 35 的描述子串原样保留，
        # 新图以“当日总耗时图”追加，不改写旧子串。
        assert "错误率折线图、平均耗时折线图、击键数折线图加逐日文本明细" in text
        assert "另有耗时区间图" in text
        assert "错误字数折线图" in text
        assert "先看绝对错误量" in text
        assert "正确字数折线图" in text
        assert "先看练对量" in text
        assert "当日总耗时图" in text
        assert "先看单次快慢与波动、再看当日总投入" in text


class TestPayloadContract:
    def test_series_total_ms_and_totals(self, tmp_path: Path) -> None:
        payload = _history_payload(tmp_path)
        series = payload["series"]
        assert [d["day"] for d in series] == [
            "2026-10-01",
            "2026-10-02",
            "2026-10-03",
            "2026-10-04",
            "2026-10-05",
        ]
        by_day = {d["day"]: d for d in series}
        # 占位行全量相等：新增 totalMs 0.0，其余字段与数值原样不动。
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
        # 同日多行加法聚合的 totalMs 是原值加总，不是平均值反推。
        assert by_day["2026-10-01"]["totalMs"] == 100.0
        assert by_day["2026-10-01"]["avgMs"] == 33.3
        # 鉴别：3 次共 100.0ms，平均反推得 33.3 × 3 = 99.9ms，差 0.1ms。
        assert round(by_day["2026-10-01"]["avgMs"] * 3, 1) == 99.9
        assert by_day["2026-10-01"]["totalMs"] != round(
            by_day["2026-10-01"]["avgMs"] * 3, 1
        )
        assert by_day["2026-10-02"]["totalMs"] == 2000.0
        assert by_day["2026-10-04"]["totalMs"] == 20000.0
        # totals 总耗时与各日总耗时加总一致，平均耗时口径原样不动。
        assert payload["totals"]["total_ms"] == 22100.0
        assert payload["totals"]["total_keystrokes"] == 113
        assert payload["totals"]["avg_ms"] == 195.6
        # 断点分段：两段（10-01~10-02、孤立 10-04），占位天不成点。
        assert [[d["day"] for d in s] for s in _segments(series)] == [
            ["2026-10-01", "2026-10-02"],
            ["2026-10-04"],
        ]
        # 轴顶规则：最大总耗时 20000 → ceil(20000 × 1.15) = 23000。
        assert _axis_max([20000.0, 2000.0, 100.0]) == 23000
        # 全占位时轴底 10 兜底。
        assert _axis_max([]) == 10

    def test_adr_exists(self) -> None:
        assert ADR.exists()
        text = ADR.read_text(encoding="utf-8")
        assert "Phase 36" in text
        assert "totalMs" in text
