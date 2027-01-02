"""Phase 14 完成宣告收口门禁（见 ADR-172）。

审计 Phase 14 的既定范围是否全部落地：part1 指定日期按日单字
榜单设置页入口（ADR-170：榜单卡日期框 + 指定日查看 / 导出，
今日按钮原样保留）与 part2 按日趋势截止日设置页入口
（ADR-171：趋势卡截止日期框 + 截止日查看 / 导出，今日窗口
按钮原样保留）。本轮不新增任何统计口径与界面组件：收口门禁
经 Adapter 在同一批种子行上跑通“指定日榜单只含当日行”与
“截止日趋势窗口只含窗口内天”两个对称闭环，证明两卡的指定日
入口查的是同一批日行、互不泄漏，且非法日期失败隔离、今日
入口未被指定日入口破坏。
不联网、不启动 UI；QML 真实加载由 tests/ui_probe 冒烟覆盖。

编号说明：Phase 14 的 ADR 是连续的——170（part1）、171
（part2），本收口为 172。
"""

import json
from datetime import date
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

D_OLD = "2026-10-20"
D_END = "2026-10-25"
D_LATER = "2026-10-30"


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


def _adapter(tmp_path: Path, name: str = "a.db") -> CharStatsAdapter:
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / name))
    repo.init_db()
    service = CharStatsService(repository=repo)
    repo.add_daily_batch(
        [
            _daily(D_OLD, "的", 10, 1, 2500),
            _daily(D_END, "是", 5, 3, 3500),
            _daily(D_LATER, "的", 100, 0, 10000),
        ]
    )
    _adapter = CharStatsAdapter(char_stats_service=service)
    _adapter._thread_pool = SyncThreadPool()
    return _adapter


def _capture(adapter: CharStatsAdapter) -> dict[str, list]:
    captured: dict[str, list] = {
        "ranking_loaded": [],
        "ranking_failed": [],
        "ranking_exported": [],
        "ranking_export_failed": [],
        "trend_loaded": [],
        "trend_failed": [],
        "trend_exported": [],
        "trend_export_failed": [],
    }
    adapter.charStatsDailyRankingLoaded.connect(captured["ranking_loaded"].append)
    adapter.charStatsDailyRankingFailed.connect(captured["ranking_failed"].append)
    adapter.charStatsDailyRankingExported.connect(captured["ranking_exported"].append)
    adapter.charStatsDailyRankingExportFailed.connect(
        captured["ranking_export_failed"].append
    )
    adapter.charStatsDailyTrendLoaded.connect(captured["trend_loaded"].append)
    adapter.charStatsDailyTrendFailed.connect(captured["trend_failed"].append)
    adapter.charStatsDailyTrendExported.connect(captured["trend_exported"].append)
    adapter.charStatsDailyTrendExportFailed.connect(
        captured["trend_export_failed"].append
    )
    return captured


def _read_adr(number: int) -> str:
    matches = sorted((REPO_ROOT / "docs" / "decisions").glob(f"{number}-*.md"))
    assert len(matches) == 1, f"ADR-{number} 必须恰有一篇"
    return matches[0].read_text(encoding="utf-8")


class TestPhase14Adrs:
    def test_part_adrs_and_closure_adr_exist(self) -> None:
        for number, keyword in (
            (170, "指定日期按日单字榜单"),
            (171, "按日趋势截止日"),
            (172, "完成"),
        ):
            text = _read_adr(number)
            assert keyword in text, f"ADR-{number} 应立项 {keyword}"

    def test_closure_adr_states_open_items(self) -> None:
        text = _read_adr(172)
        assert "多设备水位同步" in text
        assert "52dazi" in text
        assert "后续" in text


class TestSpecifiedDaySymmetricLoop:
    def test_ranking_day_and_trend_end_day_read_same_rows_without_leak(
        self, tmp_path: Path
    ) -> None:
        adapter = _adapter(tmp_path)
        captured = _capture(adapter)

        # 指定日榜单：只含 D_END 当日行（是 5 次 3 错）。
        adapter.buildDailyCharRanking(D_END)
        assert captured["ranking_failed"] == []
        ranking = captured["ranking_loaded"][0]
        assert ranking["day"] == D_END
        assert ranking["totals"]["total_keystrokes"] == 5
        # D_LATER 的 100 次“的”不得抬高指定日榜单总量。
        assert ranking["totals"]["total_keystrokes"] != 105

        # 截止日趋势：7 天窗口 [2026-10-19, 2026-10-25] 只含
        # D_OLD 与 D_END 两天，D_LATER 不得漏进窗口。
        adapter.buildDailyTrend(7, D_END)
        assert captured["trend_failed"] == []
        trend = captured["trend_loaded"][0]
        assert trend["start_day"] == "2026-10-19"
        assert trend["end_day"] == D_END
        assert [d["day"] for d in trend["days"]] == [D_OLD, D_END]
        assert sum(d["total_keystrokes"] for d in trend["days"]) == 15

        # 指定日导出与截止日导出文件口径与查看一致。
        ranking_out = tmp_path / "ranking-end.json"
        adapter.exportDailyCharRanking(str(ranking_out), D_END)
        assert captured["ranking_export_failed"] == []
        assert json.loads(ranking_out.read_text(encoding="utf-8"))["day"] == D_END
        trend_out = tmp_path / "trend-end.json"
        adapter.exportDailyTrend(str(trend_out), 7, D_END)
        assert captured["trend_export_failed"] == []
        trend_file = json.loads(trend_out.read_text(encoding="utf-8"))
        assert trend_file["start_day"] == "2026-10-19"
        assert trend_file["end_day"] == D_END
        assert [d["day"] for d in trend_file["days"]] == [D_OLD, D_END]

    def test_blank_day_still_means_today_for_both_cards(self, tmp_path: Path) -> None:
        adapter = _adapter(tmp_path)
        captured = _capture(adapter)
        adapter.buildDailyCharRanking("")
        adapter.buildDailyTrend(30, "")
        today = date.today().isoformat()
        assert captured["ranking_loaded"][0]["day"] == today
        assert captured["trend_loaded"][0]["end_day"] == today

    def test_invalid_day_fails_both_cards_and_writes_nothing(
        self, tmp_path: Path
    ) -> None:
        adapter = _adapter(tmp_path)
        captured = _capture(adapter)
        adapter.buildDailyCharRanking("2026-13-01")
        adapter.buildDailyTrend(30, "2026-13-01")
        adapter.exportDailyCharRanking(str(tmp_path / "bad-r.json"), "11/01/2026")
        adapter.exportDailyTrend(str(tmp_path / "bad-t.json"), 30, "10/25/2026")
        assert len(captured["ranking_failed"]) == 1
        assert len(captured["trend_failed"]) == 1
        assert len(captured["ranking_export_failed"]) == 1
        assert len(captured["trend_export_failed"]) == 1
        assert captured["ranking_loaded"] == []
        assert captured["trend_loaded"] == []
        assert captured["ranking_exported"] == []
        assert captured["trend_exported"] == []
        assert not (tmp_path / "bad-r.json").exists()
        assert not (tmp_path / "bad-t.json").exists()


class TestClosureStaticContract:
    def test_both_specified_day_entries_and_today_entries(self) -> None:
        text = SECTION.read_text(encoding="utf-8")
        # 榜单卡：日期框 + 指定日按钮 + 今日按钮。
        assert "id: dailyRankingDayTextField" in text
        assert (
            "appBridge.buildCharStatsDailyRanking("
            "dailyRankingDayTextField.text.trim(), "
            "dailyRankingTopNSpinBox.value, dailyRankingMinCountSpinBox.value)" in text
        )
        assert (
            "appBridge.exportCharStatsDailyRanking("
            "dailyRankingDayTextField.text.trim(), "
            "dailyRankingTopNSpinBox.value, dailyRankingMinCountSpinBox.value)" in text
        )
        assert 'appBridge.buildCharStatsDailyRanking("", ' in text
        assert 'appBridge.exportCharStatsDailyRanking("", ' in text
        # 趋势卡：截止日期框 + 截止日按钮 + 今日窗口按钮。
        assert "id: dailyTrendEndDayTextField" in text
        assert (
            "appBridge.buildCharStatsDailyTrend("
            "dailyTrendDaysSpinBox.value, dailyTrendEndDayTextField.text.trim())"
            in text
        )
        assert (
            "appBridge.exportCharStatsDailyTrend("
            "dailyTrendDaysSpinBox.value, dailyTrendEndDayTextField.text.trim())"
            in text
        )
        assert "appBridge.buildCharStatsDailyTrend(dailyTrendDaysSpinBox.value)" in text
        assert (
            "appBridge.exportCharStatsDailyTrend(dailyTrendDaysSpinBox.value)" in text
        )
        # 两卡复用同一处理器与展示门控，未另起新卡。
        assert "function onCharStatsDailyRankingLoaded(data)" in text
        assert "function onCharStatsDailyTrendLoaded(data)" in text
        assert "visible: dailyRankingLoaded" in text
        assert "visible: dailyTrendLoaded" in text
        bridge_text = BRIDGE.read_text(encoding="utf-8")
        adapter_text = ADAPTER.read_text(encoding="utf-8")
        assert "def buildCharStatsDailyRanking" in bridge_text
        assert "def buildDailyCharRanking" in adapter_text
        assert "def buildDailyTrend(self, days: int = 30, end_day: str" in adapter_text

    def test_page_and_qmldir_unchanged(self) -> None:
        page = PAGE.read_text(encoding="utf-8")
        assert "CharStatsSyncSection {" in page
        qmldir = QMLDIR.read_text(encoding="utf-8")
        assert "DailyRankingSection" not in qmldir
        assert "DailyTrendSection" not in qmldir
