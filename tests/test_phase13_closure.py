"""Phase 13 完成宣告收口门禁（见 ADR-169）。

审计 Phase 13 的既定范围是否全部落地：part1 导出区间账本列表
设置页入口（ADR-168：Adapter 只读加载 + Bridge 槽 + 传输卡后
新增账本卡，指纹只展示前 12 位）。本轮不新增任何统计口径与
传输语义：收口门禁经 Adapter 跑通守卫导出 → 账本查看 → 重叠
拒绝 → 显式放行 → 再查看的完整闭环，证明账本查看反映的是
守卫账本的真实状态、查看本身只读，且失败与无账本能力不被
读成“暂无记录”或“无重叠导出”。
不联网、不启动 UI；QML 真实加载由 tests/ui_probe 冒烟覆盖。

编号说明：Phase 13 的 ADR 是连续的——168（part1），本收口为 169。
"""

from datetime import date, timedelta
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
BRIDGE = REPO_ROOT / "src/backend/presentation/bridge.py"
ADAPTER = REPO_ROOT / "src/backend/presentation/adapters/char_stats_adapter.py"


def _service(tmp_path: Path, name: str) -> CharStatsService:
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / name))
    return CharStatsService(repository=repo)


def _seed_today(service: CharStatsService) -> None:
    for _ in range(9):
        service.accumulate("的", 250.0, False)
    service.accumulate("的", 250.0, True)
    for _ in range(5):
        service.accumulate("我", 100.0, False)
    service.flush()


def _capture(adapter: CharStatsAdapter) -> dict[str, list]:
    captured: dict[str, list] = {
        "exported": [],
        "blocked": [],
        "guard_failed": [],
        "loaded": [],
        "failed": [],
    }
    adapter.charStatsDailyDetailGuardedExported.connect(captured["exported"].append)
    adapter.charStatsDailyDetailGuardBlocked.connect(captured["blocked"].append)
    adapter.charStatsDailyDetailGuardedExportFailed.connect(
        captured["guard_failed"].append
    )
    adapter.charStatsDailyExportLedgerLoaded.connect(captured["loaded"].append)
    adapter.charStatsDailyExportLedgerFailed.connect(captured["failed"].append)
    return captured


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


class TestPhase13Adrs:
    def test_part_adr_and_closure_adr_exist(self) -> None:
        for number, keyword in (
            (168, "导出区间账本"),
            (169, "完成"),
        ):
            text = _read_adr(number)
            assert keyword in text, f"ADR-{number} 应立项 {keyword}"

    def test_closure_adr_states_water_level_still_open(self) -> None:
        text = _read_adr(169)
        assert "多设备水位同步" in text
        assert "后续" in text
        assert "不得把账本说成" in text


class TestGuardedToLedgerLoop:
    def test_guarded_export_visible_in_ledger_block_release_still_one_row(
        self, tmp_path: Path
    ) -> None:
        service = _service(tmp_path, "a.db")
        _seed_today(service)
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)

        out = tmp_path / "guarded.json"
        adapter.exportDailyDetailGuarded(str(out), 30)
        assert len(captured["exported"]) == 1
        assert captured["exported"][0]["recorded"] is True
        assert out.exists()

        # 首导后查看：账本恰 1 行，区间为最近 30 天、行数为 2。
        adapter.loadDailyExportLedger()
        assert captured["failed"] == []
        assert len(captured["loaded"]) == 1
        payload = captured["loaded"][0]
        assert payload["ledger_supported"] is True
        assert len(payload["entries"]) == 1
        entry = payload["entries"][0]
        end = date.today()
        start = end - timedelta(days=29)
        assert entry["start_day"] == start.isoformat()
        assert entry["end_day"] == end.isoformat()
        assert entry["row_count"] == 2
        assert entry["fingerprint"]

        # 同区间重叠导出被拒：不写文件、不记账，账本仍 1 行。
        blocked_out = tmp_path / "blocked.json"
        adapter.exportDailyDetailGuarded(str(blocked_out), 30)
        assert len(captured["blocked"]) == 1
        assert captured["blocked"][0]["overlapping"]
        assert not blocked_out.exists()
        assert len(service.list_daily_export_ledger()["entries"]) == 1

        # 同一路径显式放行：成功但不重复记账，账本仍 1 行。
        adapter.exportDailyDetailGuarded(str(blocked_out), 30, True)
        assert len(captured["exported"]) == 2
        assert captured["exported"][1]["recorded"] is False
        assert blocked_out.exists()
        assert len(service.list_daily_export_ledger()["entries"]) == 1

        # 查看本身只读：再查看不新增行、不改行内容。
        before = service.list_daily_export_ledger()["entries"]
        adapter.loadDailyExportLedger()
        assert len(captured["loaded"]) == 2
        assert captured["loaded"][1]["entries"] == before
        assert service.list_daily_export_ledger()["entries"] == before


class TestLedgerFailureIsolation:
    def test_no_service_fails_without_loaded(self) -> None:
        adapter = CharStatsAdapter(char_stats_service=None)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.loadDailyExportLedger()
        assert captured["loaded"] == []
        assert len(captured["failed"]) == 1

    def test_corrupt_row_fails_without_loaded(self, tmp_path: Path) -> None:
        service = _service(tmp_path, "a.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        service.list_daily_export_ledger = lambda: {  # type: ignore[method-assign]
            "ledger_supported": True,
            "entries": [{"start_day": "2026-10-01"}],
        }
        adapter.loadDailyExportLedger()
        assert captured["loaded"] == []
        assert len(captured["failed"]) == 1


class TestClosureStaticContract:
    def test_ledger_card_and_handlers(self) -> None:
        text = SECTION.read_text(encoding="utf-8")
        assert 'title: qsTr("导出区间账本")' in text
        assert 'text: qsTr("查看导出区间账本")' in text
        assert "loadCharStatsDailyExportLedger()" in text
        assert "dailyExportLedgerEntries" in text
        assert "_formatDailyExportLedger" in text
        assert "substring(0, 12)" in text
        loaded = _handler_body(text, "onCharStatsDailyExportLedgerLoaded")
        assert "本机无账本能力" in loaded
        assert "dailyExportLedgerLoaded = false" in loaded
        failed = _handler_body(text, "onCharStatsDailyExportLedgerFailed")
        assert "dailyExportLedgerEntries = []" in failed
        assert "dailyExportLedgerLoaded = false" in failed
        # Phase 12 守卫入口未被本轮收口破坏：按钮与三路处理器仍在。
        assert "守卫导出按日明细" in text
        assert "仍要导出（放行重叠）" in text
        for handler in (
            "onCharStatsDailyDetailGuardedExported",
            "onCharStatsDailyDetailGuardBlocked",
            "onCharStatsDailyDetailGuardedExportFailed",
        ):
            assert handler in text
        adapter_text = ADAPTER.read_text(encoding="utf-8")
        bridge_text = BRIDGE.read_text(encoding="utf-8")
        for name in (
            "charStatsDailyExportLedgerLoaded",
            "charStatsDailyExportLedgerFailed",
        ):
            assert name in adapter_text
            assert name in bridge_text
        assert "def loadDailyExportLedger" in adapter_text
        assert "def loadCharStatsDailyExportLedger" in bridge_text

    def test_page_and_qmldir_unchanged(self) -> None:
        page = PAGE.read_text(encoding="utf-8")
        assert "CharStatsSyncSection {" in page
        assert "CharStatsSyncSection 254.0 CharStatsSyncSection.qml" in (
            QMLDIR.read_text(encoding="utf-8")
        )
