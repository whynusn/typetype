"""指定日期按日单字榜单设置页入口（Phase 14-part1，见 ADR-170）。

Phase 9-part3（ADR-155）只给设置页今日入口，指定某日只能走
CLI daily-ranking --day；但 Adapter.buildDailyCharRanking /
exportDailyCharRanking 与 Bridge 槽自 Phase 9 起就接受显式日期
（空串即今天、非法日期发 failed 信号），QML 是唯一缺口。
本轮不新增任何后端口径与统计口径：只在同一榜单卡内加日期框
与指定日查看 / 导出按钮，复用同一信号、处理器与展示区；
今日按钮与调用原样保留，SettingsPage 与 qmldir 零改动。

关键语义（本文件逐项锁死）：
- 指定日只读聚合：他日行不得漏进本日榜单，查看不改库；
- 无记录的指定日发空榜 loaded，不是 failed；
- 非法日期发 failed 信号（经既有 Failed 处理器清空旧榜单
  展示），不改库、不写盘；
- 指定日导出文件即完整榜单 dict，day 字段为所查日期，
  与 CLI daily-ranking --out 同口径；
- 日期框留空时指定日按钮等价于今日（Adapter 空串即今天）。
不联网、不启动 UI；QML 真实加载由 tests/ui_probe 冒烟覆盖。
"""

import json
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
ADR = REPO_ROOT / "docs" / "decisions" / "170-phase14-daily-ranking-day-qml-entry.md"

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
    # D1：的 10 次 1 错、是 5 次 3 错；D2 的行不得漏进 D1 榜单。
    return [
        _daily(D1, "的", 10, 1, 2500),
        _daily(D1, "是", 5, 3, 3500),
        _daily(D2, "的", 100, 0, 10000),
    ]


def _adapter(tmp_path: Path, name: str = "a.db") -> CharStatsAdapter:
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / name))
    repo.init_db()
    service = CharStatsService(repository=repo)
    repo.add_daily_batch(_seed_rows())
    _adapter = CharStatsAdapter(char_stats_service=service)
    _adapter._thread_pool = SyncThreadPool()
    return _adapter


def _capture(adapter: CharStatsAdapter) -> dict[str, list]:
    captured: dict[str, list] = {
        "loaded": [],
        "failed": [],
        "exported": [],
        "export_failed": [],
    }
    adapter.charStatsDailyRankingLoaded.connect(captured["loaded"].append)
    adapter.charStatsDailyRankingFailed.connect(captured["failed"].append)
    adapter.charStatsDailyRankingExported.connect(captured["exported"].append)
    adapter.charStatsDailyRankingExportFailed.connect(captured["export_failed"].append)
    return captured


class TestSpecifiedDayViaAdapter:
    def test_specified_day_returns_only_that_day(self, tmp_path: Path) -> None:
        adapter = _adapter(tmp_path)
        captured = _capture(adapter)
        adapter.buildDailyCharRanking(D1)
        assert captured["failed"] == []
        assert len(captured["loaded"]) == 1
        ranking = captured["loaded"][0]
        assert ranking["day"] == D1
        assert ranking["totals"]["total_keystrokes"] == 15
        assert [e["ch"] for e in ranking["weakest_by_error_rate"]] == [
            "是",
            "的",
        ]
        # D2 的 100 次“的”不得把 D1 总量抬成 115 次。
        assert ranking["totals"]["total_keystrokes"] != 115

    def test_empty_day_is_not_an_error(self, tmp_path: Path) -> None:
        adapter = _adapter(tmp_path)
        captured = _capture(adapter)
        adapter.buildDailyCharRanking("2026-11-03")
        assert captured["failed"] == []
        assert captured["loaded"][0]["day"] == "2026-11-03"
        assert captured["loaded"][0]["weakest_by_error_rate"] == []

    def test_invalid_day_emits_failed_and_writes_nothing(self, tmp_path: Path) -> None:
        adapter = _adapter(tmp_path)
        captured = _capture(adapter)
        adapter.buildDailyCharRanking("2026-13-01")
        adapter.exportDailyCharRanking(str(tmp_path / "bad.json"), "11/01/2026")
        assert len(captured["failed"]) == 1
        assert len(captured["export_failed"]) == 1
        assert captured["loaded"] == []
        assert captured["exported"] == []
        assert not (tmp_path / "bad.json").exists()

    def test_specified_day_export_file_carries_that_day(self, tmp_path: Path) -> None:
        adapter = _adapter(tmp_path)
        captured = _capture(adapter)
        out = tmp_path / "ranking-d1.json"
        adapter.exportDailyCharRanking(str(out), D1)
        assert captured["export_failed"] == []
        assert captured["exported"][0]["day"] == D1
        payload = json.loads(out.read_text(encoding="utf-8"))
        assert payload["day"] == D1
        assert payload["totals"]["total_keystrokes"] == 15


class TestQmlContract:
    def test_day_field_and_specified_day_buttons(self) -> None:
        source = SECTION.read_text(encoding="utf-8")
        assert "id: dailyRankingDayTextField" in source
        assert "YYYY-MM-DD" in source
        assert (
            "appBridge.buildCharStatsDailyRanking("
            "dailyRankingDayTextField.text.trim(), "
            "dailyRankingTopNSpinBox.value, dailyRankingMinCountSpinBox.value)"
            in source
        )
        assert (
            "appBridge.exportCharStatsDailyRanking("
            "dailyRankingDayTextField.text.trim(), "
            "dailyRankingTopNSpinBox.value, dailyRankingMinCountSpinBox.value)"
            in source
        )
        assert "查看指定日单字榜单" in source
        assert "导出指定日单字榜单 JSON" in source

    def test_today_buttons_unchanged(self) -> None:
        source = SECTION.read_text(encoding="utf-8")
        assert (
            'appBridge.buildCharStatsDailyRanking("", '
            "dailyRankingTopNSpinBox.value, dailyRankingMinCountSpinBox.value)"
            in source
        )
        assert (
            'appBridge.exportCharStatsDailyRanking("", '
            "dailyRankingTopNSpinBox.value, dailyRankingMinCountSpinBox.value)"
            in source
        )
        assert "查看今日单字榜单" in source
        assert "导出今日单字榜单 JSON" in source
        assert "function onCharStatsDailyRankingLoaded(data)" in source
        assert "function onCharStatsDailyRankingFailed(message)" in source
        assert "visible: dailyRankingLoaded" in source

    def test_page_and_qmldir_unchanged(self) -> None:
        page = PAGE.read_text(encoding="utf-8")
        assert "CharStatsSyncSection {" in page
        assert "DailyRankingSection" not in QMLDIR.read_text(encoding="utf-8")

    def test_adr170_exists(self) -> None:
        assert ADR.exists()
        text = ADR.read_text(encoding="utf-8")
        assert "Phase 14-part1" in text
        assert "dailyRankingDayTextField" in text
