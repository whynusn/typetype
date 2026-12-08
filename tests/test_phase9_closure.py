"""Phase 9 完成宣告收口门禁（见 ADR-157）。

审计 Phase 9 的既定范围是否全部落地：part1 日粒度记录
（实体 + 日协议 + 日表 + Service 跟随 flush + 按天汇总 + CLI daily）、
part2 按日趋势 QML 展示、part3 按日单字榜单、part4 按日趋势与
榜单的设置页导出，并用真实 SQLite 库、经 CharStatsAdapter 信号
跑通“查看 → 导出”整条界面链路。不联网、不启动 UI；QML 与
Bridge 的静态契约用文件文本断言（与 part2 / part3 / part4 测试
同款做法，真实加载由 tests/ui_probe 冒烟覆盖）。

编号说明：Phase 9 的 ADR 是连续的——153（part1）、154（part2）、
155（part3）、156（part4），本收口为 157。
"""

import json
from datetime import date, timedelta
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
PAGE = REPO_ROOT / "src/qml/pages/SettingsPage.qml"
QMLDIR = REPO_ROOT / "src/qml/settings/qmldir"
BRIDGE = REPO_ROOT / "src/backend/presentation/bridge.py"
ADAPTER = REPO_ROOT / "src/backend/presentation/adapters/char_stats_adapter.py"
DOMAIN = REPO_ROOT / "src/backend/domain/services/char_daily_report.py"
CLI = REPO_ROOT / "scripts/char_stats_sync.py"


def _service(tmp_path: Path, name: str) -> CharStatsService:
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / name))
    return CharStatsService(repository=repo)


def _seed(service: CharStatsService) -> None:
    # 全部落在今天：的 10 次 1 错（250ms）、是 5 次 3 错（400ms）、
    # 我 5 次 0 错（100ms）；错误各加 500ms 罚时，故当日总耗时
    # = 2500 + 2000 + 500 + 4 * 500 = 7000ms，平均 350.0ms。
    # 与 part2 测试同款种子，趋势与榜单的期望值据此算出。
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


def _daily_rows(service: CharStatsService) -> list[dict]:
    service.flush()
    repo = service._repo  # type: ignore[attr-defined]
    return [row.to_dict() for row in repo.get_daily_range("0000-01-01", "9999-12-31")]


def _cumulative_rows(service: CharStatsService) -> list[dict]:
    service.flush()
    repo = service._repo  # type: ignore[attr-defined]
    return [stat.to_dict() for stat in repo.get_all()]


def _read_adr(number: int) -> str:
    matches = sorted((REPO_ROOT / "docs" / "decisions").glob(f"{number}-*.md"))
    assert len(matches) == 1, f"ADR-{number} 必须恰有一篇"
    return matches[0].read_text(encoding="utf-8")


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


def _handler_body(qml: str, handler: str) -> str:
    start = qml.index(f"function {handler}(")
    try:
        end = qml.index("function ", start + 1)
    except ValueError:
        end = len(qml)
    return qml[start:end]


class TestPhase9Adrs:
    def test_part_adrs_and_closure_adr_exist(self):
        for number, keyword in (
            (153, "日粒度"),
            (154, "按日趋势"),
            (155, "单字榜单"),
            (156, "导出"),
            (157, "完成"),
        ):
            text = _read_adr(number)
            assert keyword in text, f"ADR-{number} 应立项 {keyword}"


class TestTrendRoundTrip:
    def test_view_then_export_matches_service_and_is_readonly(self, tmp_path: Path):
        service = _service(tmp_path, "a.db")
        _seed(service)
        before_daily = _daily_rows(service)
        before_cumulative = _cumulative_rows(service)
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)

        adapter.buildDailyTrend()
        assert captured["trend_failed"] == []
        assert len(captured["trend_loaded"]) == 1
        payload = captured["trend_loaded"][0]
        today = date.today()
        assert payload["start_day"] == (today - timedelta(days=29)).isoformat()
        assert payload["end_day"] == today.isoformat()
        assert payload["day_count"] == 1
        day = payload["days"][0]
        assert day["day"] == today.isoformat()
        assert day["distinct_chars"] == 3
        assert day["total_keystrokes"] == 20
        assert day["total_errors"] == 4
        assert day["error_rate"] == 20.0
        assert day["avg_ms"] == 350.0
        assert payload["days"] == service.daily_totals(
            payload["start_day"], payload["end_day"]
        )

        out = tmp_path / "trend.json"
        adapter.exportDailyTrend(str(out), 30)
        assert captured["trend_export_failed"] == []
        assert len(captured["trend_exported"]) == 1
        assert json.loads(out.read_text(encoding="utf-8")) == payload
        assert out.read_text(encoding="utf-8").endswith("\n")
        # 写盘格式为 indent=2 JSON + 末尾换行；信号过 Qt 后各层键序
        # 会被排序，故按 Service 原序结果重建期望文本比对，而非
        # 直接 dumps 信号 payload（days 列表本身已与 Service 锁一致）。
        ordered = {
            "days": service.daily_totals(payload["start_day"], payload["end_day"]),
            "start_day": payload["start_day"],
            "end_day": payload["end_day"],
            "day_count": payload["day_count"],
        }
        assert (
            out.read_text(encoding="utf-8")
            == json.dumps(ordered, ensure_ascii=False, indent=2) + "\n"
        )

        # 重复生成一致，且查看与导出均不改库（日表与累计表皆然）。
        adapter.buildDailyTrend()
        assert captured["trend_loaded"][1] == payload
        assert _daily_rows(service) == before_daily
        assert _cumulative_rows(service) == before_cumulative

    def test_trend_window_excludes_old_day(self, tmp_path: Path):
        service = _service(tmp_path, "a.db")
        _seed(service)
        old_day = (date.today() - timedelta(days=40)).isoformat()
        repo = service._repo  # type: ignore[attr-defined]
        repo.add_daily_batch(
            [
                DailyCharStat(
                    day=old_day,
                    char="古",
                    char_count=2,
                    error_char_count=0,
                    total_ms=200.0,
                    min_ms=100.0,
                    max_ms=100.0,
                )
            ]
        )
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.buildDailyTrend(30)
        assert [d["day"] for d in captured["trend_loaded"][0]["days"]] == [
            date.today().isoformat()
        ]


class TestRankingRoundTrip:
    def test_view_then_export_matches_service(self, tmp_path: Path):
        service = _service(tmp_path, "a.db")
        _seed(service)
        before_daily = _daily_rows(service)
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)

        adapter.buildDailyCharRanking("")
        assert captured["ranking_failed"] == []
        assert len(captured["ranking_loaded"]) == 1
        ranking = captured["ranking_loaded"][0]
        today = date.today().isoformat()
        assert ranking["day"] == today
        assert ranking["totals"] == {
            "distinct_chars": 3,
            "total_keystrokes": 20,
            "total_errors": 4,
            "error_rate": 20.0,
            "avg_ms": 350.0,
            "total_ms": 7000.0,
        }
        # 最弱：是 60% > 的 10% > 我 0%；最慢：是 700 > 的 300 > 我 100；
        # 最多：的 10 > 我 5 = 是 5（并列码点升序，我 < 是）。
        assert [e["ch"] for e in ranking["weakest_by_error_rate"]] == [
            "是",
            "的",
            "我",
        ]
        assert [e["ch"] for e in ranking["slowest_by_avg_ms"]] == [
            "是",
            "的",
            "我",
        ]
        assert [e["ch"] for e in ranking["most_practiced"]] == [
            "的",
            "我",
            "是",
        ]
        assert ranking["error_rate_buckets"] == {
            "zero": 1,
            "low": 0,
            "medium": 1,
            "high": 1,
        }
        assert ranking == service.daily_char_ranking(today)

        out = tmp_path / "ranking.json"
        adapter.exportDailyCharRanking(str(out), "", 10, 5)
        assert captured["ranking_export_failed"] == []
        assert json.loads(out.read_text(encoding="utf-8")) == ranking
        assert _daily_rows(service) == before_daily

    def test_min_count_filters_lists_not_totals(self, tmp_path: Path):
        service = _service(tmp_path, "a.db")
        _seed(service)
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.buildDailyCharRanking("", 10, 100)
        ranking = captured["ranking_loaded"][0]
        assert ranking["totals"]["total_keystrokes"] == 20
        assert ranking["weakest_by_error_rate"] == []
        assert ranking["slowest_by_avg_ms"] == []
        assert ranking["most_practiced"] == []
        assert ranking["error_rate_buckets"] == {
            "zero": 0,
            "low": 0,
            "medium": 0,
            "high": 0,
        }

    def test_empty_day_is_loaded_not_failed(self, tmp_path: Path):
        service = _service(tmp_path, "a.db")
        _seed(service)
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        empty_day = (date.today() - timedelta(days=10)).isoformat()
        adapter.buildDailyCharRanking(empty_day)
        assert captured["ranking_failed"] == []
        ranking = captured["ranking_loaded"][0]
        assert ranking["day"] == empty_day
        assert ranking["totals"]["total_keystrokes"] == 0
        out = tmp_path / "empty.json"
        adapter.exportDailyCharRanking(str(out), empty_day)
        assert captured["ranking_export_failed"] == []
        assert json.loads(out.read_text(encoding="utf-8")) == ranking


class TestExportFailureIsolation:
    def test_export_failure_uses_only_export_failed_signals(self, tmp_path: Path):
        service = _service(tmp_path, "a.db")
        _seed(service)
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        bad = tmp_path / "no-such-dir" / "trend.json"
        adapter.exportDailyTrend(str(bad), 30)
        adapter.exportDailyCharRanking(str(bad), "")
        assert len(captured["trend_export_failed"]) == 1
        assert len(captured["ranking_export_failed"]) == 1
        assert captured["trend_failed"] == []
        assert captured["ranking_failed"] == []
        assert captured["trend_exported"] == []
        assert captured["ranking_exported"] == []

    def test_no_service_emits_failed_not_exception(self):
        adapter = CharStatsAdapter(char_stats_service=None)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.buildDailyTrend()
        adapter.buildDailyCharRanking("")
        adapter.exportDailyTrend("/tmp/x.json")
        adapter.exportDailyCharRanking("/tmp/x.json")
        assert len(captured["trend_failed"]) == 1
        assert len(captured["ranking_failed"]) == 1
        assert len(captured["trend_export_failed"]) == 1
        assert len(captured["ranking_export_failed"]) == 1


class TestInterfaceSurface:
    def test_domain_service_cli_adapter_bridge_qml_surface(self):
        domain = DOMAIN.read_text(encoding="utf-8")
        assert "def build_daily_totals" in domain
        assert "def build_daily_char_ranking" in domain
        service = (
            REPO_ROOT / "src/backend/domain/services/char_stats_service.py"
        ).read_text(encoding="utf-8")
        assert "def daily_totals" in service
        assert "def daily_char_ranking" in service
        cli = CLI.read_text(encoding="utf-8")
        assert '"daily"' in cli and '"daily-ranking"' in cli
        adapter = ADAPTER.read_text(encoding="utf-8")
        for name in (
            "charStatsDailyTrendLoaded",
            "charStatsDailyTrendFailed",
            "charStatsDailyRankingLoaded",
            "charStatsDailyRankingFailed",
            "charStatsDailyTrendExported",
            "charStatsDailyTrendExportFailed",
            "charStatsDailyRankingExported",
            "charStatsDailyRankingExportFailed",
            "def buildDailyTrend",
            "def buildDailyCharRanking",
            "def exportDailyTrend",
            "def exportDailyCharRanking",
        ):
            assert name in adapter, f"Adapter 缺 {name}"
        bridge = BRIDGE.read_text(encoding="utf-8")
        for name in (
            "def buildCharStatsDailyTrend",
            "def buildCharStatsDailyRanking",
            "def exportCharStatsDailyTrend",
            "def exportCharStatsDailyTrendTo",
            "def exportCharStatsDailyRanking",
            "def exportCharStatsDailyRankingTo",
            "char-stats-daily-trend.json",
            "char-stats-daily-ranking.json",
        ):
            assert name in bridge, f"Bridge 缺 {name}"
        qml = SECTION.read_text(encoding="utf-8")
        for name in (
            "dailyTrendDaysSpinBox",
            "dailyRankingTopNSpinBox",
            "dailyRankingMinCountSpinBox",
            "buildCharStatsDailyTrend",
            "buildCharStatsDailyRanking",
            "exportCharStatsDailyTrend",
            "exportCharStatsDailyRanking",
            "onCharStatsDailyTrendLoaded",
            "onCharStatsDailyTrendFailed",
            "onCharStatsDailyTrendExported",
            "onCharStatsDailyTrendExportFailed",
            "onCharStatsDailyRankingLoaded",
            "onCharStatsDailyRankingFailed",
            "onCharStatsDailyRankingExported",
            "onCharStatsDailyRankingExportFailed",
        ):
            assert name in qml, f"QML 缺 {name}"
        # 导出失败处理器只改状态行，不碰 Loaded 标志与展示区；
        # 生成失败处理器才是唯一清展示区的那一个。
        trend_export_failed = _handler_body(qml, "onCharStatsDailyTrendExportFailed")
        assert "dailyTrendLoaded" not in trend_export_failed
        assert "dailyTrendText" not in trend_export_failed
        assert "dailyTrendStatusText" in trend_export_failed
        ranking_export_failed = _handler_body(
            qml, "onCharStatsDailyRankingExportFailed"
        )
        assert "dailyRankingLoaded" not in ranking_export_failed
        for name in (
            "dailyRankingTotalsText",
            "dailyRankingWeakestText",
            "dailyRankingSlowestText",
            "dailyRankingMostText",
            "dailyRankingBucketsText",
        ):
            assert name not in ranking_export_failed
        assert "dailyRankingStatusText" in ranking_export_failed
        assert "dailyTrendLoaded = false" in _handler_body(
            qml, "onCharStatsDailyTrendFailed"
        )
        assert "dailyRankingLoaded = false" in _handler_body(
            qml, "onCharStatsDailyRankingFailed"
        )
        # SettingsPage 与 qmldir 不引用按日新槽名（沿用同一区块加卡片做法）。
        page = PAGE.read_text(encoding="utf-8")
        assert "DailyTrend" not in page and "DailyRanking" not in page
        assert "CharStatsSyncSection" in QMLDIR.read_text(encoding="utf-8")
