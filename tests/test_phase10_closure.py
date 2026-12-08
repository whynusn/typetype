"""Phase 10 完成宣告收口门禁（见 ADR-161）。

审计 Phase 10 的既定范围是否全部落地：part1 按日趋势折线图
（DailyTrendChart）、part2 按日质量趋势分图
（DailyTrendMetricChart，错误率 / 平均耗时各一线）、part3
按日单字榜单柱状图（DailyRankingBarChart，最弱 / 最慢 /
练得最多各一图）。Phase 10 本身不新增任何统计口径与后端
入口：三张图只读展示 Phase 9 已下发的同一份趋势 / 榜单
payload，故收口门禁除静态界面契约外，还用真实 SQLite 库、
经 CharStatsAdapter 信号跑通趋势与榜单的“查看 → 导出”
往返，证明图表所画的数据与导出文件同源同口径。不联网、
不启动 UI；QML 真实加载由 tests/ui_probe 冒烟覆盖。

编号说明：Phase 10 的 ADR 是连续的——158（part1）、
159（part2）、160（part3），本收口为 161。
"""

import json
from datetime import date
from pathlib import Path

from src.backend.domain.services.char_stats_service import CharStatsService
from src.backend.integration.sqlite_char_stats_repository import (
    SqliteCharStatsRepository,
)
from src.backend.presentation.adapters.char_stats_adapter import CharStatsAdapter
from tests.sync_thread_pool import SyncThreadPool

REPO_ROOT = Path(__file__).resolve().parents[1]
SECTION = REPO_ROOT / "src/qml/settings/CharStatsSyncSection.qml"
PAGE = REPO_ROOT / "src/qml/pages/SettingsPage.qml"
QMLDIR = REPO_ROOT / "src/qml/settings/qmldir"
TREND_CHART = REPO_ROOT / "src/qml/settings/DailyTrendChart.qml"
METRIC_CHART = REPO_ROOT / "src/qml/settings/DailyTrendMetricChart.qml"
BAR_CHART = REPO_ROOT / "src/qml/settings/DailyRankingBarChart.qml"


def _service(tmp_path: Path, name: str) -> CharStatsService:
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / name))
    return CharStatsService(repository=repo)


def _seed(service: CharStatsService) -> None:
    # 与 Phase 9 收口同款种子，全部落在今天：的 10 次 1 错
    # （250ms）、是 5 次 3 错（400ms）、我 5 次 0 错（100ms）；
    # 错误各加 500ms 罚时，故当日总耗时 = 2500 + 2000 + 500 +
    # 4 * 500 = 7000ms，平均 350.0ms，错误率 20.0%。
    for _ in range(9):
        service.accumulate("的", 250.0, False)
    service.accumulate("的", 250.0, True)
    for _ in range(2):
        service.accumulate("是", 400.0, False)
    for _ in range(3):
        service.accumulate("是", 400.0, True)
    for _ in range(5):
        service.accumulate("我", 100.0, False)
    service.flush()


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
        "trend_loaded": [],
        "trend_failed": [],
        "trend_exported": [],
        "trend_export_failed": [],
        "ranking_loaded": [],
        "ranking_failed": [],
        "ranking_exported": [],
        "ranking_export_failed": [],
    }
    adapter.charStatsDailyTrendLoaded.connect(captured["trend_loaded"].append)
    adapter.charStatsDailyTrendFailed.connect(captured["trend_failed"].append)
    adapter.charStatsDailyTrendExported.connect(captured["trend_exported"].append)
    adapter.charStatsDailyTrendExportFailed.connect(
        captured["trend_export_failed"].append
    )
    adapter.charStatsDailyRankingLoaded.connect(captured["ranking_loaded"].append)
    adapter.charStatsDailyRankingFailed.connect(captured["ranking_failed"].append)
    adapter.charStatsDailyRankingExported.connect(captured["ranking_exported"].append)
    adapter.charStatsDailyRankingExportFailed.connect(
        captured["ranking_export_failed"].append
    )
    return captured


class TestPhase10Adrs:
    def test_part_adrs_and_closure_adr_exist(self):
        for number, keyword in (
            (158, "按日趋势折线图"),
            (159, "质量趋势分图"),
            (160, "单字榜单柱状图"),
            (161, "完成"),
        ):
            text = _read_adr(number)
            assert keyword in text, f"ADR-{number} 应立项 {keyword}"


class TestChartedPayloadRoundTrip:
    def test_trend_payload_feeds_all_three_trend_charts(self, tmp_path: Path):
        service = _service(tmp_path, "a.db")
        _seed(service)
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.buildDailyTrend()
        assert captured["trend_failed"] == []
        assert len(captured["trend_loaded"]) == 1
        payload = captured["trend_loaded"][0]
        assert payload["day_count"] == 1
        day = payload["days"][0]
        assert day["day"] == date.today().isoformat()
        assert day["distinct_chars"] == 3
        assert day["total_keystrokes"] == 20
        assert day["total_errors"] == 4
        # 计数图、错误率图、平均耗时图三图共用同一 days 项：
        # 计数项与两质量项必须同日同值，否则分图即画错数据。
        assert day["error_rate"] == 20.0
        assert day["avg_ms"] == 350.0
        assert payload["days"] == service.daily_totals(
            payload["start_day"], payload["end_day"]
        )
        out = tmp_path / "trend.json"
        adapter.exportDailyTrend(str(out), 30)
        assert captured["trend_export_failed"] == []
        assert json.loads(out.read_text(encoding="utf-8")) == payload

    def test_ranking_payload_feeds_all_three_bar_charts(self, tmp_path: Path):
        service = _service(tmp_path, "a.db")
        _seed(service)
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.buildDailyCharRanking("", top_n=10, min_count=5)
        assert captured["ranking_failed"] == []
        assert len(captured["ranking_loaded"]) == 1
        payload = captured["ranking_loaded"][0]
        # 三榜同源同一 payload：最弱首字是（60%）、练得最多
        # 首字是的（10 次），每项同时带三榜字段，柱状图按
        # metricField 取其中一项，不碰其余两项。
        assert payload["weakest_by_error_rate"][0]["ch"] == "是"
        assert payload["weakest_by_error_rate"][0]["errorRate"] == 60.0
        assert payload["slowest_by_avg_ms"][0]["ch"] == "是"
        assert payload["most_practiced"][0]["ch"] == "的"
        assert payload["most_practiced"][0]["charCount"] == 10
        for key in (
            "weakest_by_error_rate",
            "slowest_by_avg_ms",
            "most_practiced",
        ):
            for entry in payload[key]:
                assert {"ch", "errorRate", "avgMs", "charCount"} <= set(entry)
        assert payload == service.daily_char_ranking(
            date.today().isoformat(), top_n=10, min_count=5
        )
        out = tmp_path / "ranking.json"
        adapter.exportDailyCharRanking(str(out), "", 10, 5)
        assert captured["ranking_export_failed"] == []
        assert json.loads(out.read_text(encoding="utf-8")) == payload

    def test_empty_day_charts_have_empty_payload_not_error(self, tmp_path: Path):
        service = _service(tmp_path, "a.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.buildDailyCharRanking("2999-01-01", top_n=10, min_count=5)
        assert captured["ranking_failed"] == []
        payload = captured["ranking_loaded"][0]
        assert payload["weakest_by_error_rate"] == []
        assert payload["slowest_by_avg_ms"] == []
        assert payload["most_practiced"] == []
        # 空榜对应三张柱状图的“暂无达标字”占位，不画空轴。


class TestPhase10QmlSurface:
    def test_all_three_components_registered_and_scoped(self):
        qmldir = QMLDIR.read_text(encoding="utf-8")
        assert "DailyTrendChart 254.0 DailyTrendChart.qml" in qmldir
        assert "DailyTrendMetricChart 254.0 DailyTrendMetricChart.qml" in qmldir
        assert "DailyRankingBarChart 254.0 DailyRankingBarChart.qml" in qmldir
        trend = TREND_CHART.read_text(encoding="utf-8")
        metric = METRIC_CHART.read_text(encoding="utf-8")
        bar = BAR_CHART.read_text(encoding="utf-8")
        # 计数图：双线共享计数轴，轴底 10、1.15 裕度，折线落点
        # 用 i / (n - 1)，不照搬柱状图居中公式。
        assert trend.count("LineSeries") >= 2
        assert "Math.max(10, Math.ceil(maxValue * 1.15))" in trend
        assert "(n - 1)" in trend
        assert "该区间内暂无日记录" in trend
        # 质量分图：一次一线，按 metricField 动态取值，轴底
        # 分量纲（错误率 5%、平均耗时 10ms），各自 1.15 裕度。
        assert metric.count("LineSeries") == 1
        assert "d[metricField]" in metric or "item[metricField]" in metric
        assert 'metricField === "avg_ms" ? 10 : 5' in metric
        assert "Math.ceil(maxValue * 1.15)" in metric
        assert "暂无日记录" in metric
        # 榜单柱状图：一次一榜，恰好一个 BarSeries / BarSet，
        # 柱用 (i + 0.5) / n 居中，轴底分量纲，次数整数刻度。
        assert bar.count("BarSeries {") == 1
        assert bar.count("BarSet {") == 1
        assert "e[metricField]" in bar
        assert "(index + 0.5)" in bar
        assert 'metricField === "errorRate" ? 5 : 10' in bar
        assert 'metricField === "charCount" ? "%d" : "%.1f"' in bar
        assert "暂无达标字" in bar
        # SettingsPage 只实例化区块，不直引三张图组件。
        page = PAGE.read_text(encoding="utf-8")
        assert "CharStatsSyncSection {" in page
        for name in (
            "DailyTrendChart",
            "DailyTrendMetricChart",
            "DailyRankingBarChart",
        ):
            assert name not in page

    def test_section_wires_charts_in_order_under_loaded_gates(self):
        qml = SECTION.read_text(encoding="utf-8")
        # 趋势展示区：计数图 → 错误率图 → 平均耗时图 →
        # 不同字数图（Phase 37-part1，见 ADR-221 追加在后）→
        # 当日总耗时图（Phase 38-part1，见 ADR-223 追加在后，旧四图
        # 相对顺序原样不动）→ 文本明细，共享 dailyTrendLoaded
        # 门控与同一 dailyTrendDays 列表。
        assert qml.count("DailyTrendChart {") == 1
        assert qml.count("DailyTrendMetricChart {") == 4
        trend_idx = qml.index("DailyTrendChart {")
        first_metric = qml.index("DailyTrendMetricChart {")
        second_metric = qml.index("DailyTrendMetricChart {", first_metric + 1)
        third_metric = qml.index("DailyTrendMetricChart {", second_metric + 1)
        fourth_metric = qml.index("DailyTrendMetricChart {", third_metric + 1)
        trend_text_idx = qml.index("text: dailyTrendText")
        assert (
            trend_idx
            < first_metric
            < second_metric
            < third_metric
            < fourth_metric
            < trend_text_idx
        )
        assert '"error_rate"' in qml[first_metric : first_metric + 500]
        assert '"avg_ms"' in qml[second_metric : second_metric + 500]
        assert '"distinct_chars"' in qml[third_metric : third_metric + 500]
        assert '"total_ms"' in qml[fourth_metric : fourth_metric + 500]
        trend_block = qml[qml.index("visible: dailyTrendLoaded") :]
        trend_block = trend_block[: trend_block.index("dailyTrendStatusText")]
        assert trend_block.count("DailyTrendChart {") == 1
        assert trend_block.count("DailyTrendMetricChart {") == 4
        # 榜单展示区：最弱图 → 最慢图 → 练得最多图 → 文本明细，
        # 共享 dailyRankingLoaded 门控与同一 Loaded payload。
        # Phase 27-part2（ADR-199）起 Section 另有一组区间榜单图，
        # 全文件 DailyRankingBarChart 不再恰为 3 份；顺序断言收窄
        # 到今日榜单展示区内，今日三榜的顺序契约本身不变。
        ranking_block = qml[qml.index("visible: dailyRankingLoaded") :]
        ranking_block = ranking_block[: ranking_block.index("dailyRankingStatusText")]
        assert ranking_block.count("DailyRankingBarChart {") == 3
        first_bar = ranking_block.index("DailyRankingBarChart {")
        second_bar = ranking_block.index("DailyRankingBarChart {", first_bar + 1)
        third_bar = ranking_block.index("DailyRankingBarChart {", second_bar + 1)
        totals_idx = ranking_block.index("text: dailyRankingTotalsText")
        assert first_bar < second_bar < third_bar < totals_idx
        assert '"errorRate"' in ranking_block[first_bar : first_bar + 500]
        assert '"avgMs"' in ranking_block[second_bar : second_bar + 500]
        assert '"charCount"' in ranking_block[third_bar : third_bar + 500]

    def test_failed_clears_and_export_failed_is_isolated(self):
        qml = SECTION.read_text(encoding="utf-8")
        trend_failed = _handler_body(qml, "onCharStatsDailyTrendFailed")
        assert "dailyTrendLoaded = false" in trend_failed
        assert "dailyTrendDays = []" in trend_failed
        ranking_failed = _handler_body(qml, "onCharStatsDailyRankingFailed")
        assert "dailyRankingLoaded = false" in ranking_failed
        assert "dailyRankingWeakestEntries = []" in ranking_failed
        assert "dailyRankingSlowestEntries = []" in ranking_failed
        assert "dailyRankingMostEntries = []" in ranking_failed
        # 导出失败只改状态行，不清空已展示的图与文本区。
        trend_export_failed = _handler_body(qml, "onCharStatsDailyTrendExportFailed")
        assert "dailyTrendLoaded" not in trend_export_failed
        assert "dailyTrendDays" not in trend_export_failed
        ranking_export_failed = _handler_body(
            qml, "onCharStatsDailyRankingExportFailed"
        )
        assert "dailyRankingLoaded" not in ranking_export_failed
        assert "dailyRankingWeakestEntries" not in ranking_export_failed
        assert "dailyRankingSlowestEntries" not in ranking_export_failed
        assert "dailyRankingMostEntries" not in ranking_export_failed
