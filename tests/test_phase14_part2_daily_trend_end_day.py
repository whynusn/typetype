"""按日趋势截止日设置页入口（Phase 14-part2，见 ADR-171）。

Phase 9-part2（ADR-154）起趋势窗口恒锚定今天：设置页趋势卡
只有“最近 N 天”SpinBox，查过去某日截止的窗口只能走 CLI
daily --start/--end；但 Service.daily_totals 自 Phase 9-part1
起就接受任意 [start_day, end_day]，Adapter / Bridge / QML
把 end 写死为今天是唯一拦路处。本轮不新增任何统计口径：
Adapter.buildDailyTrend / exportDailyTrend 与 Bridge 槽接受
可选截止日 end_day（空串即今天），QML 趋势卡内加截止日期框
与截止日查看 / 导出按钮，复用同一信号、处理器、展示区与
三张趋势图；今日窗口按钮与调用原样保留，SettingsPage 与
qmldir 零改动。

关键语义（本文件逐项锁死）：
- 截止日窗口为 [end_day - (days - 1), end_day]：截止日之后
  的行不得漏进趋势，窗口内无记录的天不补 0、不进列表；
- 截止日留空等价于今日窗口（Adapter 空串即今天）；
- 非法截止日发 failed / exportFailed 信号，不抛异常、不写盘；
- 截止日导出文件即 QML 侧完整 payload，start_day / end_day
  为本次区间，days 列表与 CLI daily 同口径；
- 旧单参调用语义不变（缺省截止日即今天）。
不联网、不启动 UI；QML 真实加载由 tests/ui_probe 冒烟覆盖。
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
ADR = REPO_ROOT / "docs" / "decisions" / "171-phase14-daily-trend-end-day-qml-entry.md"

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
        "loaded": [],
        "failed": [],
        "exported": [],
        "export_failed": [],
    }
    adapter.charStatsDailyTrendLoaded.connect(captured["loaded"].append)
    adapter.charStatsDailyTrendFailed.connect(captured["failed"].append)
    adapter.charStatsDailyTrendExported.connect(captured["exported"].append)
    adapter.charStatsDailyTrendExportFailed.connect(captured["export_failed"].append)
    return captured


class TestEndDayWindowViaAdapter:
    def test_end_day_window_excludes_later_days(self, tmp_path: Path) -> None:
        adapter = _adapter(tmp_path)
        captured = _capture(adapter)
        adapter.buildDailyTrend(7, D_END)
        assert captured["failed"] == []
        assert len(captured["loaded"]) == 1
        payload = captured["loaded"][0]
        assert payload["start_day"] == "2026-10-19"
        assert payload["end_day"] == D_END
        assert [d["day"] for d in payload["days"]] == [D_OLD, D_END]
        assert payload["day_count"] == 2
        # D_LATER 的 100 次“的”不得抬高窗口总量。
        total = sum(d["total_keystrokes"] for d in payload["days"])
        assert total == 15

    def test_empty_end_day_is_today_window(self, tmp_path: Path) -> None:
        adapter = _adapter(tmp_path)
        captured = _capture(adapter)
        adapter.buildDailyTrend(30, "")
        assert captured["failed"] == []
        today = date.today()
        payload = captured["loaded"][0]
        assert payload["end_day"] == today.isoformat()
        assert payload["start_day"] == (today - timedelta(days=29)).isoformat()
        # 旧单参调用与显式空串同一语义。
        adapter.buildDailyTrend(30)
        assert captured["loaded"][1]["end_day"] == today.isoformat()

    def test_invalid_end_day_emits_failed_and_writes_nothing(
        self, tmp_path: Path
    ) -> None:
        adapter = _adapter(tmp_path)
        captured = _capture(adapter)
        adapter.buildDailyTrend(30, "2026-13-01")
        adapter.exportDailyTrend(str(tmp_path / "bad.json"), 30, "10/25/2026")
        assert len(captured["failed"]) == 1
        assert len(captured["export_failed"]) == 1
        assert captured["loaded"] == []
        assert captured["exported"] == []
        assert not (tmp_path / "bad.json").exists()

    def test_end_day_export_file_carries_window(self, tmp_path: Path) -> None:
        adapter = _adapter(tmp_path)
        captured = _capture(adapter)
        out = tmp_path / "trend-end.json"
        adapter.exportDailyTrend(str(out), 7, D_END)
        assert captured["export_failed"] == []
        assert captured["exported"][0]["start_day"] == "2026-10-19"
        assert captured["exported"][0]["end_day"] == D_END
        payload = json.loads(out.read_text(encoding="utf-8"))
        assert payload["start_day"] == "2026-10-19"
        assert payload["end_day"] == D_END
        assert [d["day"] for d in payload["days"]] == [D_OLD, D_END]


class TestQmlAndBridgeContract:
    def test_end_day_field_and_buttons(self) -> None:
        source = SECTION.read_text(encoding="utf-8")
        assert "id: dailyTrendEndDayTextField" in source
        assert "YYYY-MM-DD" in source
        assert (
            "appBridge.buildCharStatsDailyTrend("
            "dailyTrendDaysSpinBox.value, dailyTrendEndDayTextField.text.trim())"
            in source
        )
        assert (
            "appBridge.exportCharStatsDailyTrend("
            "dailyTrendDaysSpinBox.value, dailyTrendEndDayTextField.text.trim())"
            in source
        )
        assert "查看截止日趋势" in source
        assert "导出截止日趋势 JSON" in source

    def test_today_window_buttons_unchanged(self) -> None:
        source = SECTION.read_text(encoding="utf-8")
        assert (
            "appBridge.buildCharStatsDailyTrend(dailyTrendDaysSpinBox.value)" in source
        )
        assert (
            "appBridge.exportCharStatsDailyTrend(dailyTrendDaysSpinBox.value)" in source
        )
        assert "查看按日趋势" in source
        assert "导出按日趋势 JSON" in source
        assert "function onCharStatsDailyTrendLoaded(data)" in source
        assert "function onCharStatsDailyTrendFailed(message)" in source
        assert "visible: dailyTrendLoaded" in source

    def test_bridge_and_adapter_accept_end_day(self) -> None:
        bridge = BRIDGE.read_text(encoding="utf-8")
        assert (
            "def buildCharStatsDailyTrend(self, days: int = 30, end_day: str" in bridge
        )
        assert "def exportCharStatsDailyTrendTo(" in bridge and "end_day: str" in bridge
        assert "self._char_stats_adapter.buildDailyTrend(days, end_day)" in bridge
        assert (
            "self._char_stats_adapter.exportDailyTrend(path, days, end_day)" in bridge
        )
        adapter = ADAPTER.read_text(encoding="utf-8")
        assert "def buildDailyTrend(self, days: int = 30, end_day: str" in adapter
        assert (
            "def exportDailyTrend(self, path: str, days: int = 30, end_day: str"
            in adapter
        )

    def test_page_and_qmldir_unchanged(self) -> None:
        page = PAGE.read_text(encoding="utf-8")
        assert "CharStatsSyncSection {" in page
        assert "DailyTrendSection" not in QMLDIR.read_text(encoding="utf-8")

    def test_adr171_exists(self) -> None:
        assert ADR.exists()
        text = ADR.read_text(encoding="utf-8")
        assert "Phase 14-part2" in text
        assert "dailyTrendEndDayTextField" in text
