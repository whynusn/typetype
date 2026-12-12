"""按日单字榜单柱状图（Phase 10-part3，见 ADR-160）。

Phase 9-part3（ADR-155）的按日榜单只有逐字文本行，看不出三榜
内部的量级落差。本轮新增 settings/DailyRankingBarChart.qml
通用单榜单柱状组件，CharStatsSyncSection 榜单展示区按榜单各
实例化一份——最弱图（errorRate）→ 最慢图（avgMs）→ 练得最多图
（charCount），共享 Phase 9-part3 已下发的同一 Loaded payload
与 dailyRankingLoaded 门控；后端（领域 / Service / Adapter /
Bridge）一行未动，新增的只是组件与展示区的接线。

测试分三层，均不联网、不启动 UI：
- 领域口径：build_daily_char_ranking 三榜排序与达标过滤、他日
  行过滤、空日空榜（榜单图不得凭空补数据）；
- Adapter 往返：真实 SQLite 库跑通 buildDailyCharRanking，
  payload 的三榜每项都含柱状图消费的 ch / errorRate / avgMs /
  charCount；
- QML 静态契约：组件存在且注册进 settings/qmldir、单 BarSeries
  按 metricField 取值（不碰其余两榜）、自定义横轴标签、空态
  占位、Section 展示区三份实例化（最弱在前、练得最多在后、均
  在文本明细之前）与 Loaded / Failed 处理函数的接线（真实加载
  由 tests/ui_probe 冒烟覆盖）；
  ADR-160 存在且立项正确。
"""

from pathlib import Path

from src.backend.domain.services.char_daily_report import (
    build_daily_char_ranking,
)
from src.backend.domain.services.char_stats_service import CharStatsService
from src.backend.integration.sqlite_char_stats_repository import (
    SqliteCharStatsRepository,
)
from src.backend.models.entity.char_daily_stat import DailyCharStat
from src.backend.presentation.adapters.char_stats_adapter import CharStatsAdapter
from tests.sync_thread_pool import SyncThreadPool

REPO_ROOT = Path(__file__).resolve().parents[1]
CHART = REPO_ROOT / "src/qml/settings/DailyRankingBarChart.qml"
SECTION = REPO_ROOT / "src/qml/settings/CharStatsSyncSection.qml"
PAGE = REPO_ROOT / "src/qml/pages/SettingsPage.qml"
QMLDIR = REPO_ROOT / "src/qml/settings/qmldir"
ADR = REPO_ROOT / "docs/decisions/160-phase10-daily-ranking-bar-chart.md"

D1 = "2026-11-01"
D2 = "2026-11-02"


def _daily(day, ch, count, errors, total_ms):
    return DailyCharStat(
        day=day,
        char=ch,
        char_count=count,
        error_char_count=errors,
        total_ms=float(total_ms),
        min_ms=100.0,
        max_ms=900.0,
    )


def _seed_rows():
    # D1：的 10 次 1 错（avg 250）、是 5 次 3 错（avg 700）、
    # 我 5 次 0 错（avg 100）、人 2 次 2 错（avg 700，未达标）；
    # D2 的行不得漏进 D1 榜单。
    return [
        _daily(D1, "的", 10, 1, 2500),
        _daily(D1, "是", 5, 3, 3500),
        _daily(D1, "我", 5, 0, 500),
        _daily(D1, "人", 2, 2, 1400),
        _daily(D2, "的", 100, 0, 10000),
    ]


def _handler_body(qml: str, handler: str) -> str:
    start = qml.index(f"function {handler}(")
    try:
        end = qml.index("function ", start + 1)
    except ValueError:
        end = len(qml)
    return qml[start:end]


class TestRankingInputContract:
    def test_three_rankings_order_and_min_count(self):
        ranking = build_daily_char_ranking(_seed_rows(), D1, top_n=10, min_count=5)
        # 未达标的“人”不得进任何一榜；D2 的行不得污染 D1 榜单。
        assert [e["ch"] for e in ranking["weakest_by_error_rate"]] == ["是", "的", "我"]
        assert [e["ch"] for e in ranking["slowest_by_avg_ms"]] == ["是", "的", "我"]
        assert [e["ch"] for e in ranking["most_practiced"]] == [
            "的",
            "我",
            "是",
        ]  # 5 次并列按码点升序：我 < 是
        for key in (
            "weakest_by_error_rate",
            "slowest_by_avg_ms",
            "most_practiced",
        ):
            for entry in ranking[key]:
                assert {"ch", "errorRate", "avgMs", "charCount"} <= set(entry)
        assert ranking["weakest_by_error_rate"][0]["errorRate"] == 60.0
        assert ranking["slowest_by_avg_ms"][0]["avgMs"] == 700.0
        assert ranking["most_practiced"][0]["charCount"] == 10

    def test_empty_day_is_empty_ranking_not_error(self):
        ranking = build_daily_char_ranking(_seed_rows(), "2026-11-03")
        assert ranking["weakest_by_error_rate"] == []
        assert ranking["slowest_by_avg_ms"] == []
        assert ranking["most_practiced"] == []

    def test_adapter_ranking_payload_carries_bar_fields(self, tmp_path: Path):
        repo = SqliteCharStatsRepository(db_path=str(tmp_path / "a.db"))
        service = CharStatsService(repository=repo)
        for _ in range(9):
            service.accumulate("的", 250.0, False)
        service.accumulate("的", 250.0, True)
        for _ in range(5):
            service.accumulate("是", 100.0, False)
        service.flush()
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured: dict[str, list] = {"loaded": [], "failed": []}
        adapter.charStatsDailyRankingLoaded.connect(captured["loaded"].append)
        adapter.charStatsDailyRankingFailed.connect(captured["failed"].append)
        adapter.buildDailyCharRanking("", top_n=10, min_count=5)
        assert captured["failed"] == []
        assert len(captured["loaded"]) == 1
        payload = captured["loaded"][0]
        for key in (
            "weakest_by_error_rate",
            "slowest_by_avg_ms",
            "most_practiced",
        ):
            assert payload[key], f"{key} 应非空"
            for entry in payload[key]:
                assert {"ch", "errorRate", "avgMs", "charCount"} <= set(entry)


class TestRankingBarChartQmlContract:
    def test_bar_chart_component_and_registration(self):
        assert CHART.exists(), "settings/DailyRankingBarChart.qml 应存在"
        qml = CHART.read_text(encoding="utf-8")
        assert "import QtCharts" in qml
        assert "property var rankingEntries" in qml
        assert "property string metricField" in qml
        assert "property string chartTitle" in qml
        # 单榜单只画一组柱：恰好一个 BarSeries / 一个 BarSet，
        # 按 metricField 动态取值，不硬编码其余两榜。
        assert qml.count("BarSeries {") == 1
        assert qml.count("BarSet {") == 1
        assert "e[metricField]" in qml
        assert '"errorRate"' in qml
        assert '"avgMs"' in qml
        assert '"charCount"' in qml
        assert "BarCategoryAxis" in qml
        assert "chartCategories" in qml
        assert "chartValues" in qml
        # 柱用 (i + 0.5) / n 居中（ProfileTrendChart 同款），
        # 不照搬折线图的 i / (n - 1) 落点公式。
        assert "(index + 0.5)" in qml
        assert "systemCriticalColor" in qml
        assert "systemSuccessColor" in qml
        assert "primaryColor" in qml
        assert "legend.visible: false" in qml
        assert "EmptyState" in qml
        assert "暂无达标字" in qml
        # 轴底分量纲：错误率 5%、平均耗时 10ms、练习次数 10 次，
        # 各自 1.15 裕度；次数用整数刻度，率与耗时用一位小数。
        assert 'metricField === "errorRate" ? 5 : 10' in qml
        assert "Math.ceil(maxValue * 1.15)" in qml
        assert 'metricField === "charCount" ? "%d" : "%.1f"' in qml
        # 冒烟加载时 rankingEntries 未就绪兜底为空列表。
        assert "_cleanRankingEntries(rankingEntries)" in qml
        qmldir = QMLDIR.read_text(encoding="utf-8")
        assert "DailyRankingBarChart 254.0 DailyRankingBarChart.qml" in qmldir

    def test_section_wires_three_bar_charts_in_order(self):
        qml = SECTION.read_text(encoding="utf-8")
        # Phase 27-part2（ADR-199）起 Section 另有一组区间榜单图，
        # 全文件 DailyRankingBarChart 不再恰为 3 份；顺序断言收窄
        # 到今日榜单展示区内（visible: dailyRankingLoaded 门控区），
        # 今日三榜的顺序契约本身不变。
        display = qml[qml.index("visible: dailyRankingLoaded") :]
        display = display[: display.index("dailyRankingStatusText")]
        assert display.count("DailyRankingBarChart {") == 3
        first = display.index("DailyRankingBarChart {")
        second = display.index("DailyRankingBarChart {", first + 1)
        third = display.index("DailyRankingBarChart {", second + 1)
        totals_idx = display.index("text: dailyRankingTotalsText")
        # 顺序：最弱图 → 最慢图 → 练得最多图 → 文本明细。
        assert first < second < third < totals_idx
        assert '"errorRate"' in display[first : first + 500]
        assert '"avgMs"' in display[second : second + 500]
        assert '"charCount"' in display[third : third + 500]
        for block in (
            display[first : first + 500],
            display[second : second + 500],
            display[third : third + 500],
        ):
            assert "Layout.preferredHeight: 212" in block
        assert (
            "rankingEntries: dailyRankingWeakestEntries" in display[first : first + 500]
        )
        assert (
            "rankingEntries: dailyRankingSlowestEntries"
            in display[second : second + 500]
        )
        assert "rankingEntries: dailyRankingMostEntries" in display[third : third + 500]
        # 三张图都在 dailyRankingLoaded 门控的榜单展示区内，
        # 失败时整区隐藏、不残留旧图。
        display = qml[qml.index("visible: dailyRankingLoaded") :]
        display = display[: display.index("dailyRankingStatusText")]
        assert display.count("DailyRankingBarChart {") == 3
        loaded = _handler_body(qml, "onCharStatsDailyRankingLoaded")
        assert (
            "dailyRankingWeakestEntries = _cleanEntries(data.weakest_by_error_rate, 500)"
            in loaded
        )
        assert (
            "dailyRankingSlowestEntries = _cleanEntries(data.slowest_by_avg_ms, 500)"
            in loaded
        )
        assert (
            "dailyRankingMostEntries = _cleanEntries(data.most_practiced, 500)"
            in loaded
        )
        failed = _handler_body(qml, "onCharStatsDailyRankingFailed")
        assert "dailyRankingLoaded = false" in failed
        assert "dailyRankingWeakestEntries = []" in failed
        assert "dailyRankingSlowestEntries = []" in failed
        assert "dailyRankingMostEntries = []" in failed
        # SettingsPage 只实例化区块，不直引新组件（区块自包含）。
        page = PAGE.read_text(encoding="utf-8")
        assert "CharStatsSyncSection {" in page
        assert "DailyRankingBarChart" not in page


class TestPhase10Adr:
    def test_adr_160_exists_and_scopes_ranking_charts_only(self):
        assert ADR.exists(), "ADR-160 应存在"
        text = ADR.read_text(encoding="utf-8")
        assert "按日单字榜单柱状图" in text
        assert "DailyRankingBarChart" in text
        assert "errorRate" in text
        assert "avgMs" in text
        assert "charCount" in text
        assert "分图" in text
        assert "不合图" in text
        assert "暂无达标字" in text
