"""导出区间账本列表设置页入口（Phase 13-part1，见 ADR-168）。

把 Phase 12-part1（ADR-165）的本机账本接到设置页只读查看：
CharStatsAdapter 新增 loadDailyExportLedger 与 loaded / failed
两路信号（直通 Service.list_daily_export_ledger），Bridge 转发
信号并提供 loadCharStatsDailyExportLedger 槽，
CharStatsSyncSection.qml 在传输卡后新增“导出区间账本”卡片
（查看按钮 + 账本行文本展示 + 状态行，QML 只展示指纹前 12 位）；
SettingsPage 与 qmldir 零改动（沿用 Phase 11-part2 在同一区块内
加卡片的做法）。

关键语义（与 ADR-165 退化语义一致，本文件逐项锁死）：
只读查看不写盘、不记账、不改库；无账本能力的仓库仍发 loaded
但 ledger_supported 为 False、entries 为空，QML 不得把它读成
“暂无记录”；无服务或账本行损坏发 failed，不发含糊的 loaded；
账本不是多设备水位同步，本文件不测跨库同步。
不联网、不启动 UI。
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
ADR = REPO_ROOT / "docs" / "decisions" / "168-phase13-daily-export-ledger-qml-entry.md"


def _service(tmp_path: Path, name: str) -> CharStatsService:
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / name))
    return CharStatsService(repository=repo)


def _seed(service: CharStatsService) -> None:
    for _ in range(9):
        service.accumulate("的", 250.0, False)
    service.accumulate("的", 250.0, True)
    for _ in range(5):
        service.accumulate("我", 100.0, False)
    service.flush()


def _capture(adapter: CharStatsAdapter) -> dict[str, list]:
    captured: dict[str, list] = {"loaded": [], "failed": []}
    adapter.charStatsDailyExportLedgerLoaded.connect(captured["loaded"].append)
    adapter.charStatsDailyExportLedgerFailed.connect(captured["failed"].append)
    return captured


class TestAdapterLedgerLoad:
    def test_no_service_fails(self, tmp_path: Path) -> None:
        adapter = CharStatsAdapter(char_stats_service=None)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.loadDailyExportLedger()
        assert len(captured["loaded"]) == 0
        assert len(captured["failed"]) == 1
        assert "不可用" in captured["failed"][0]

    def test_empty_ledger_loads_supported_and_empty(self, tmp_path: Path) -> None:
        service = _service(tmp_path, "a.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.loadDailyExportLedger()
        assert captured["failed"] == []
        assert len(captured["loaded"]) == 1
        payload = captured["loaded"][0]
        assert payload["ledger_supported"] is True
        assert payload["entries"] == []

    def test_recorded_guarded_export_appears_and_load_is_read_only(
        self, tmp_path: Path
    ) -> None:
        service = _service(tmp_path, "a.db")
        _seed(service)
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        out = tmp_path / "guarded.json"
        adapter.exportDailyDetailGuarded(str(out), 30)
        assert out.exists()
        before = service.list_daily_export_ledger()["entries"]
        assert len(before) == 1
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
        # 只读：查看本身不新增账本行、不改行数。
        after = service.list_daily_export_ledger()["entries"]
        assert after == before

    def test_corrupt_ledger_row_fails_without_loaded(self, tmp_path: Path) -> None:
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


class TestQmlAndBridgeWiring:
    def test_adapter_and_bridge_surface(self) -> None:
        adapter_text = ADAPTER.read_text(encoding="utf-8")
        assert "charStatsDailyExportLedgerLoaded" in adapter_text
        assert "charStatsDailyExportLedgerFailed" in adapter_text
        assert "def loadDailyExportLedger" in adapter_text
        bridge_text = BRIDGE.read_text(encoding="utf-8")
        assert "charStatsDailyExportLedgerLoaded" in bridge_text
        assert "charStatsDailyExportLedgerFailed" in bridge_text
        assert "def loadCharStatsDailyExportLedger" in bridge_text
        assert "loadDailyExportLedger()" in bridge_text

    def test_section_card_and_handlers(self) -> None:
        text = SECTION.read_text(encoding="utf-8")
        assert 'title: qsTr("导出区间账本")' in text
        assert 'text: qsTr("查看导出区间账本")' in text
        assert "loadCharStatsDailyExportLedger()" in text
        assert "dailyExportLedgerEntries" in text
        assert "dailyExportLedgerLoaded" in text
        assert "dailyExportLedgerStatusText" in text
        assert "_formatDailyExportLedger" in text
        assert "substring(0, 12)" in text
        assert "onCharStatsDailyExportLedgerLoaded" in text
        assert "onCharStatsDailyExportLedgerFailed" in text
        assert "本机无账本能力" in text

    def test_page_and_qmldir_unchanged(self) -> None:
        page = PAGE.read_text(encoding="utf-8")
        assert "CharStatsSyncSection {" in page
        assert "CharStatsSyncSection 254.0 CharStatsSyncSection.qml" in (
            QMLDIR.read_text(encoding="utf-8")
        )

    def test_adr_exists_and_states_read_only_and_not_water_level(self) -> None:
        text = ADR.read_text(encoding="utf-8")
        assert "Phase 13-part1" in text
        assert "只读" in text
        assert "不是多设备水位同步" in text
