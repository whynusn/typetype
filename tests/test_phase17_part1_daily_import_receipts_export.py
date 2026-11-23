"""按日明细导入回执导出与完整指纹查看（Phase 17-part1，见 ADR-177）。

把 Phase 16-part1（ADR-175）的回执查看补齐 Phase 15-part1（ADR-173）
对账本的同款两路：同一回执卡内新增完整指纹开关与回执导出按钮。
Adapter 新增 exportDailyImportReceipts 与 exported / exportFailed
专用信号（导出失败不复用查看侧 Failed，不清空已展示的回执列表），
Bridge 转发信号并提供对话框槽与直写路径槽，导出文件即查看同口径
的回执审计视图（receipt_supported / entries，每行含完整指纹）。

关键语义（与 ADR-165 退化语义一致，本文件逐项锁死）：
只读导出不写库、不记账、不改回执；无回执能力的仓库仍导出成功，
文件为 supported 为 False、entries 为空的诚实审计视图，QML 不得
把它读成“未导入过”；无服务或回执行损坏或写盘失败发 exportFailed、
零写盘、不发 exported；导出文件本身不是新的回执，不参与导入判定。
不联网、不启动 UI。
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
BRIDGE = REPO_ROOT / "src/backend/presentation/bridge.py"
ADAPTER = REPO_ROOT / "src/backend/presentation/adapters/char_stats_adapter.py"
ADR = (
    REPO_ROOT
    / "docs"
    / "decisions"
    / "177-phase17-daily-import-receipts-export-full.md"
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
    captured: dict[str, list] = {
        "loaded": [],
        "failed": [],
        "exported": [],
        "export_failed": [],
    }
    adapter.charStatsDailyImportReceiptsLoaded.connect(captured["loaded"].append)
    adapter.charStatsDailyImportReceiptsFailed.connect(captured["failed"].append)
    adapter.charStatsDailyImportReceiptsExported.connect(captured["exported"].append)
    adapter.charStatsDailyImportReceiptsExportFailed.connect(
        captured["export_failed"].append
    )
    return captured


class TestAdapterReceiptsExport:
    def test_no_service_fails_without_file(self, tmp_path: Path) -> None:
        adapter = CharStatsAdapter(char_stats_service=None)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        out = tmp_path / "receipts.json"
        adapter.exportDailyImportReceipts(str(out))
        assert not out.exists()
        assert captured["exported"] == []
        assert captured["loaded"] == []
        assert captured["failed"] == []
        assert len(captured["export_failed"]) == 1
        assert "不可用" in captured["export_failed"][0]

    def test_empty_receipts_export_supported_empty(self, tmp_path: Path) -> None:
        service = _service(tmp_path, "a.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        out = tmp_path / "receipts.json"
        adapter.exportDailyImportReceipts(str(out))
        assert captured["export_failed"] == []
        assert captured["loaded"] == []
        assert len(captured["exported"]) == 1
        payload = captured["exported"][0]
        assert payload["path"] == str(out)
        assert payload["entry_count"] == 0
        assert payload["receipt_supported"] is True
        written = json.loads(out.read_text(encoding="utf-8"))
        assert written == {"receipt_supported": True, "entries": []}

    def test_imported_receipt_exports_full_fingerprint_and_is_read_only(
        self, tmp_path: Path
    ) -> None:
        source = _service(tmp_path, "src.db")
        _seed(source)
        today = date.today().isoformat()
        payload = source.export_daily_detail(today, today)
        target = _service(tmp_path, "dst.db")
        report = target.import_daily_detail(payload)
        assert report["already_imported"] is False
        adapter = CharStatsAdapter(char_stats_service=target)
        adapter._thread_pool = SyncThreadPool()
        before = target.list_daily_import_receipts()["entries"]
        assert len(before) == 1
        assert before[0]["fingerprint"] == report["fingerprint"]
        assert before[0]["row_count"] == 2
        captured = _capture(adapter)
        out = tmp_path / "receipts.json"
        adapter.exportDailyImportReceipts(str(out))
        assert captured["export_failed"] == []
        assert captured["loaded"] == []
        assert len(captured["exported"]) == 1
        assert captured["exported"][0]["entry_count"] == 1
        assert captured["exported"][0]["receipt_supported"] is True
        written = json.loads(out.read_text(encoding="utf-8"))
        assert written["receipt_supported"] is True
        assert written["entries"] == before
        entry = written["entries"][0]
        assert entry["fingerprint"] == before[0]["fingerprint"]
        assert len(entry["fingerprint"]) == 64
        # 只读：导出本身不新增回执行、不改内容；重复导入仍是 no-op。
        assert target.list_daily_import_receipts()["entries"] == before
        assert target.import_daily_detail(payload)["already_imported"] is True
        assert target.list_daily_import_receipts()["entries"] == before

    def test_unsupported_receipts_export_honest_empty_view(
        self, tmp_path: Path
    ) -> None:
        service = _service(tmp_path, "a.db")
        service.list_daily_import_receipts = lambda: {  # type: ignore[method-assign]
            "receipt_supported": False,
            "entries": [],
        }
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        out = tmp_path / "receipts.json"
        adapter.exportDailyImportReceipts(str(out))
        assert captured["export_failed"] == []
        assert len(captured["exported"]) == 1
        assert captured["exported"][0]["receipt_supported"] is False
        assert captured["exported"][0]["entry_count"] == 0
        written = json.loads(out.read_text(encoding="utf-8"))
        assert written == {"receipt_supported": False, "entries": []}

    def test_corrupt_receipt_row_fails_without_file(self, tmp_path: Path) -> None:
        service = _service(tmp_path, "a.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        service.list_daily_import_receipts = lambda: {  # type: ignore[method-assign]
            "receipt_supported": True,
            "entries": [{"imported_at": "2026-11-02 00:00:00"}],
        }
        out = tmp_path / "receipts.json"
        adapter.exportDailyImportReceipts(str(out))
        assert not out.exists()
        assert captured["exported"] == []
        assert captured["loaded"] == []
        assert len(captured["export_failed"]) == 1

    def test_write_failure_fails_without_exported(self, tmp_path: Path) -> None:
        service = _service(tmp_path, "a.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.exportDailyImportReceipts(str(tmp_path))
        assert captured["exported"] == []
        assert len(captured["export_failed"]) == 1


class TestQmlAndBridgeWiring:
    def test_adapter_and_bridge_surface(self) -> None:
        adapter_text = ADAPTER.read_text(encoding="utf-8")
        assert "charStatsDailyImportReceiptsExported" in adapter_text
        assert "charStatsDailyImportReceiptsExportFailed" in adapter_text
        assert "def exportDailyImportReceipts" in adapter_text
        bridge_text = BRIDGE.read_text(encoding="utf-8")
        assert "charStatsDailyImportReceiptsExported" in bridge_text
        assert "charStatsDailyImportReceiptsExportFailed" in bridge_text
        assert "def exportCharStatsDailyImportReceipts" in bridge_text
        assert "def exportCharStatsDailyImportReceiptsTo" in bridge_text
        assert "exportDailyImportReceipts(" in bridge_text
        assert "char-stats-daily-import-receipts.json" in bridge_text

    def test_section_card_and_handlers(self) -> None:
        text = SECTION.read_text(encoding="utf-8")
        assert 'title: qsTr("导入回执")' in text
        assert 'qsTr("显示完整指纹")' in text
        assert 'qsTr("只显示指纹前 12 位")' in text
        assert 'text: qsTr("导出回执")' in text
        assert "dailyImportReceiptsFullFingerprint" in text
        assert "exportCharStatsDailyImportReceipts()" in text
        assert "_formatDailyImportReceipts(dailyImportReceiptsEntries, " in text
        assert "substring(0, 12)" in text
        assert "onCharStatsDailyImportReceiptsExported" in text
        assert "onCharStatsDailyImportReceiptsExportFailed" in text
        assert "导入回执导出失败" in text
        # 导出失败处理器不得清空已展示的回执列表：失败分支只改状态行。
        failed_section = text.split("onCharStatsDailyImportReceiptsExportFailed")[1]
        assert "dailyImportReceiptsEntries = []" not in failed_section.split("}")[0]

    def test_page_and_qmldir_unchanged(self) -> None:
        page = PAGE.read_text(encoding="utf-8")
        assert "CharStatsSyncSection {" in page
        assert "CharStatsSyncSection 254.0 CharStatsSyncSection.qml" in (
            QMLDIR.read_text(encoding="utf-8")
        )

    def test_adr_exists_and_states_read_only_and_not_water_level(self) -> None:
        text = ADR.read_text(encoding="utf-8")
        assert "Phase 17-part1" in text
        assert "只读" in text
        assert "不是多设备水位同步" in text
