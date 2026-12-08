"""按日趋势 QML 展示（Phase 9-part2，见 ADR-154）。

把 Phase 9-part1（ADR-153）的日粒度记录接到设置页：
CharStatsAdapter 新增 buildDailyTrend 与两路信号
（charStatsDailyTrendLoaded / charStatsDailyTrendFailed），Bridge
转发信号并提供二重载槽 buildCharStatsDailyTrend，
CharStatsSyncSection.qml 新增“按日趋势”卡片与展示区；
SettingsPage 与 qmldir 零改动（沿用 Phase 8-part2 在同一区块内
加卡片的做法）。

测试分三层，均不联网、不启动 UI：
- Adapter 行为：用真实 SQLite 库跑通每日总量口径（与 CLI daily
  同款 daily_totals）、区间窗口（30 天不含 40 天前的行、90 天
  含）、重复生成一致且库未改动、空库发空列表、无服务与非法
  天数发 failed 且无 loaded；
- Bridge / Adapter / QML 静态契约：信号、槽、接线、卡片按钮与
  信号处理函数的名字与调用关系（与 Phase 8-part2 的 QML 入口
  测试同款做法，真实加载由 tests/ui_probe 冒烟覆盖）；
- ADR-154 存在且立项正确（QML 只展示、不写盘、不补 0）。
"""

import re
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


def _service(tmp_path: Path, name: str) -> CharStatsService:
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / name))
    return CharStatsService(repository=repo)


def _seed(service: CharStatsService) -> None:
    # 全部落在今天：的 10 次 1 错（250ms）、是 5 次 3 错（400ms）、
    # 我 5 次 0 错（100ms）；错误各加 500ms 罚时，故当日总耗时
    # = 2500 + 2000 + 500 + 4 * 500 = 7000ms，平均 350.0ms。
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


def _capture(adapter: CharStatsAdapter) -> dict[str, list]:
    captured: dict[str, list] = {"loaded": [], "failed": []}
    adapter.charStatsDailyTrendLoaded.connect(captured["loaded"].append)
    adapter.charStatsDailyTrendFailed.connect(captured["failed"].append)
    return captured


class TestAdapterBuildDailyTrend:
    def test_trend_matches_service_daily_totals(self, tmp_path: Path):
        service = _service(tmp_path, "a.db")
        _seed(service)
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)

        adapter.buildDailyTrend()
        assert captured["failed"] == []
        assert len(captured["loaded"]) == 1
        payload = captured["loaded"][0]
        today = date.today()
        assert payload["start_day"] == (today - timedelta(days=29)).isoformat()
        assert payload["end_day"] == today.isoformat()
        assert payload["day_count"] == 1
        assert len(payload["days"]) == 1
        day = payload["days"][0]
        assert day["day"] == today.isoformat()
        assert day["distinct_chars"] == 3
        assert day["total_keystrokes"] == 20
        assert day["total_errors"] == 4
        assert day["error_rate"] == 20.0
        assert day["avg_ms"] == 350.0
        # 与 Service 直接算出的同一区间结果一致。
        assert payload["days"] == service.daily_totals(
            payload["start_day"], payload["end_day"]
        )

    def test_days_window_excludes_older_days(self, tmp_path: Path):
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
        assert [d["day"] for d in captured["loaded"][0]["days"]] == [
            date.today().isoformat()
        ]
        adapter.buildDailyTrend(90)
        assert [d["day"] for d in captured["loaded"][1]["days"]] == [
            old_day,
            date.today().isoformat(),
        ]

    def test_repeated_build_is_stable_and_read_only(self, tmp_path: Path):
        service = _service(tmp_path, "a.db")
        _seed(service)
        repo = service._repo  # type: ignore[attr-defined]
        before = {
            (row.day, row.char): (row.char_count, row.error_char_count)
            for row in repo.get_daily_range("2000-01-01", "9999-12-31")
        }
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)

        adapter.buildDailyTrend()
        adapter.buildDailyTrend()
        assert len(captured["loaded"]) == 2
        assert captured["loaded"][0] == captured["loaded"][1]
        after = {
            (row.day, row.char): (row.char_count, row.error_char_count)
            for row in repo.get_daily_range("2000-01-01", "9999-12-31")
        }
        assert after == before

    def test_empty_db_emits_empty_days(self, tmp_path: Path):
        service = _service(tmp_path, "a.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)

        adapter.buildDailyTrend()
        assert captured["failed"] == []
        assert captured["loaded"][0]["days"] == []
        assert captured["loaded"][0]["day_count"] == 0

    def test_no_service_emits_failed(self):
        adapter = CharStatsAdapter(char_stats_service=None)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.buildDailyTrend()
        assert len(captured["failed"]) == 1
        assert captured["loaded"] == []

    def test_illegal_days_emit_failed(self, tmp_path: Path):
        service = _service(tmp_path, "a.db")
        _seed(service)
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.buildDailyTrend(0)
        adapter.buildDailyTrend(-1)
        adapter.buildDailyTrend(366)
        adapter.buildDailyTrend(True)
        assert len(captured["failed"]) == 4
        assert captured["loaded"] == []


def _code(path: Path) -> str:
    source = path.read_text(encoding="utf-8")
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


class TestBridgeContract:
    def test_bridge_signals_slots_and_forwarding(self):
        source = _code(BRIDGE)
        for name, sig in (
            ("charStatsDailyTrendLoaded", "Signal(dict)"),
            ("charStatsDailyTrendFailed", "Signal(str)"),
        ):
            assert f"{name} = {sig}" in source, name
            assert f"self._char_stats_adapter.{name}.connect" in source, name
        assert "def buildCharStatsDailyTrend(self, days: int = 30" in source
        assert "self._char_stats_adapter.buildDailyTrend(days, end_day)" in source
        # 本轮插入不得抢占相邻槽的装饰器：queueTextSession
        # 仍须带 @Slot(list)。
        assert "@Slot(\"QVariantMap\")\n    def queueTextSession" in source  # ADR-640

    def test_adapter_surface(self):
        source = _code(ADAPTER)
        assert "charStatsDailyTrendLoaded = Signal(dict)" in source
        assert "charStatsDailyTrendFailed = Signal(str)" in source
        assert "def buildDailyTrend(self, days: int = 30" in source


class TestQmlContract:
    def test_section_trend_card_and_handlers(self):
        assert SECTION.exists()
        source = _code(SECTION)
        assert (
            "appBridge.buildCharStatsDailyTrend(dailyTrendDaysSpinBox.value)" in source
        )
        assert "function onCharStatsDailyTrendLoaded(data)" in source
        assert "function onCharStatsDailyTrendFailed(message)" in source
        assert "function _formatDailyTrend(days)" in source
        assert "dailyTrendStatusText" in source
        assert "dailyTrendDaysShown" in source
        assert "dailyTrendLoaded" in source
        assert "dailyTrendText" in source
        assert "visible: dailyTrendLoaded" in source
        assert "按日趋势" in source

    def test_page_and_qmldir_unchanged(self):
        page = _code(PAGE)
        assert "CharStatsSyncSection {" in page
        # 同一区块内加卡片：不新增区块文件，qmldir 不新增注册行。
        assert "DailyTrendSection" not in QMLDIR.read_text(encoding="utf-8")

    def test_adr154_exists_and_scopes_correctly(self):
        matches = sorted((REPO_ROOT / "docs" / "decisions").glob("154-*.md"))
        assert len(matches) == 1
        text = matches[0].read_text(encoding="utf-8")
        assert "Phase 9-part2" in text
        assert "CharStatsSyncSection" in text
        assert "buildCharStatsDailyTrend" in text
        assert "CLI" in text
