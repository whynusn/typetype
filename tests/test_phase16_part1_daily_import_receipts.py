"""按日明细导入回执设置页入口（Phase 16-part1，见 ADR-175）。

把 Phase 11-part1（ADR-162）的本机回执表接到设置页只读查看：
Service 新增 list_daily_import_receipts（直通仓库
list_daily_import_receipts），Adapter 新增 loadDailyImportReceipts
与 loaded / failed 两路信号，Bridge 转发信号并提供
loadCharStatsDailyImportReceipts 槽，CharStatsSyncSection.qml
在账本卡后新增“导入回执”卡片（查看按钮 + 回执行文本展示 +
状态行，QML 只展示指纹前 12 位）；SettingsPage 与 qmldir
零改动（沿用 Phase 13-part1 在同一区块内加卡片的做法）。

关键语义（与 ADR-165 退化语义一致，本文件逐项锁死）：
只读查看不写盘、不记账、不改库；无回执能力的仓库仍发 loaded
但 receipt_supported 为 False、entries 为空，QML 不得把它读成
“未导入过”；无服务或回执行损坏发 failed，不发含糊的 loaded；
回执只防同一文件重复导入，不防区间重叠的不同文件，本文件
不测跨库同步。
不联网、不启动 UI。
"""

from datetime import date
from pathlib import Path

from src.backend.domain.services.char_stats_service import CharStatsService
from src.backend.integration.noop_char_stats_repository import (
    NoopCharStatsRepository,
)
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
ADR = (
    REPO_ROOT / "docs" / "decisions" / "175-phase16-daily-import-receipts-qml-entry.md"
)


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
    adapter.charStatsDailyImportReceiptsLoaded.connect(captured["loaded"].append)
    adapter.charStatsDailyImportReceiptsFailed.connect(captured["failed"].append)
    return captured


class TestAdapterReceiptsLoad:
    def test_no_service_fails(self) -> None:
        adapter = CharStatsAdapter(char_stats_service=None)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.loadDailyImportReceipts()
        assert len(captured["loaded"]) == 0
        assert len(captured["failed"]) == 1
        assert "不可用" in captured["failed"][0]

    def test_empty_receipts_load_supported_and_empty(self, tmp_path: Path) -> None:
        service = _service(tmp_path, "a.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.loadDailyImportReceipts()
        assert captured["failed"] == []
        assert len(captured["loaded"]) == 1
        payload = captured["loaded"][0]
        assert payload["receipt_supported"] is True
        assert payload["entries"] == []

    def test_imported_file_appears_and_load_is_read_only(self, tmp_path: Path) -> None:
        source = _service(tmp_path, "src.db")
        _seed(source)
        today = date.today().isoformat()
        payload = source.export_daily_detail(today, today)
        target = _service(tmp_path, "dst.db")
        report = target.import_daily_detail(payload)
        assert report["already_imported"] is False
        adapter = CharStatsAdapter(char_stats_service=target)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        before = target.list_daily_import_receipts()["entries"]
        assert len(before) == 1
        assert before[0]["fingerprint"] == report["fingerprint"]
        assert before[0]["row_count"] == 2
        adapter.loadDailyImportReceipts()
        assert captured["failed"] == []
        assert len(captured["loaded"]) == 1
        loaded = captured["loaded"][0]
        assert loaded["receipt_supported"] is True
        assert loaded["entries"] == before
        # 只读：查看本身不新增回执行、不改行数。
        after = target.list_daily_import_receipts()["entries"]
        assert after == before

    def test_repeat_import_is_noop_and_receipt_stays_one(self, tmp_path: Path) -> None:
        source = _service(tmp_path, "src.db")
        _seed(source)
        today = date.today().isoformat()
        payload = source.export_daily_detail(today, today)
        target = _service(tmp_path, "dst.db")
        target.import_daily_detail(payload)
        report = target.import_daily_detail(payload)
        assert report["already_imported"] is True
        adapter = CharStatsAdapter(char_stats_service=target)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.loadDailyImportReceipts()
        assert captured["failed"] == []
        assert len(captured["loaded"][0]["entries"]) == 1

    def test_corrupt_receipt_row_fails_without_loaded(self, tmp_path: Path) -> None:
        service = _service(tmp_path, "a.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        service.list_daily_import_receipts = lambda: {  # type: ignore[method-assign]
            "receipt_supported": True,
            "entries": [{"imported_at": "2026-11-02 00:00:00"}],
        }
        adapter.loadDailyImportReceipts()
        assert captured["loaded"] == []
        assert len(captured["failed"]) == 1

    def test_unsupported_repository_loads_honest_empty_view(self) -> None:
        service = CharStatsService(repository=NoopCharStatsRepository())  # type: ignore[arg-type]
        assert service.list_daily_import_receipts() == {
            "receipt_supported": False,
            "entries": [],
        }
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.loadDailyImportReceipts()
        assert captured["failed"] == []
        assert len(captured["loaded"]) == 1
        assert captured["loaded"][0]["receipt_supported"] is False
        assert captured["loaded"][0]["entries"] == []


class TestQmlAndBridgeWiring:
    def test_adapter_and_bridge_surface(self) -> None:
        adapter_text = ADAPTER.read_text(encoding="utf-8")
        assert "charStatsDailyImportReceiptsLoaded" in adapter_text
        assert "charStatsDailyImportReceiptsFailed" in adapter_text
        assert "def loadDailyImportReceipts" in adapter_text
        bridge_text = BRIDGE.read_text(encoding="utf-8")
        assert "charStatsDailyImportReceiptsLoaded" in bridge_text
        assert "charStatsDailyImportReceiptsFailed" in bridge_text
        assert "def loadCharStatsDailyImportReceipts" in bridge_text
        assert "loadDailyImportReceipts()" in bridge_text

    def test_section_card_and_handlers(self) -> None:
        text = SECTION.read_text(encoding="utf-8")
        assert 'title: qsTr("导入回执")' in text
        assert 'text: qsTr("查看导入回执")' in text
        assert "loadCharStatsDailyImportReceipts()" in text
        assert "dailyImportReceiptsEntries" in text
        assert "dailyImportReceiptsLoaded" in text
        assert "dailyImportReceiptsStatusText" in text
        assert "_formatDailyImportReceipts" in text
        assert "substring(0, 12)" in text
        assert "onCharStatsDailyImportReceiptsLoaded" in text
        assert "onCharStatsDailyImportReceiptsFailed" in text
        assert "本机无回执能力" in text
        assert "不等于“未导入过”" in text

    def test_page_and_qmldir_unchanged(self) -> None:
        page = PAGE.read_text(encoding="utf-8")
        assert "CharStatsSyncSection {" in page
        assert "CharStatsSyncSection 254.0 CharStatsSyncSection.qml" in (
            QMLDIR.read_text(encoding="utf-8")
        )

    def test_adr_exists_and_states_read_only_and_not_water_level(self) -> None:
        text = ADR.read_text(encoding="utf-8")
        assert "Phase 16-part1" in text
        assert "只读" in text
        assert "不是多设备水位同步" in text
