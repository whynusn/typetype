"""导出区间账本完整指纹查看与账本导出（Phase 15-part1，见 ADR-173）。

补 ADR-168 留下的缺口：账本卡此前只展示指纹前 12 位，完整指纹
只能走 CLI daily-export-ledger。本轮在设置页内闭环：
CharStatsAdapter 新增 exportDailyExportLedger 与 exported /
exportFailed 两路信号（直通 Service.list_daily_export_ledger），
Bridge 转发信号并提供对话框槽与直写路径槽，
CharStatsSyncSection.qml 账本卡新增“显示完整指纹”切换按钮与
“导出账本”按钮（导出文件含完整指纹，与 CLI 同口径）。

关键语义（本文件逐项锁死）：
查看缺省仍只展示前 12 位（旧行为不变），开关开时展示完整指纹；
导出只读：不 flush、不写库、不记账、不推进任何水位，导出后账本
行数与内容与导出前一致；导出失败走专用 exportFailed 信号，
不发 exported、不发查看侧 loaded / failed，不清空已展示的账本
列表；无服务或账本行损坏发 exportFailed 且不写盘；无账本能力的
仓库仍导出成功，文件为 supported 为 False、entries 为空的诚实
审计视图，不得把空列表读成“无重叠导出”；账本不是多设备水位
同步，本文件不测跨库同步。
不联网、不启动 UI。
"""

import json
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
ADR = REPO_ROOT / "docs" / "decisions" / "173-phase15-daily-export-ledger-full.md"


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
    adapter.charStatsDailyExportLedgerLoaded.connect(captured["loaded"].append)
    adapter.charStatsDailyExportLedgerFailed.connect(captured["failed"].append)
    adapter.charStatsDailyExportLedgerExported.connect(captured["exported"].append)
    adapter.charStatsDailyExportLedgerExportFailed.connect(
        captured["export_failed"].append
    )
    return captured


class TestAdapterLedgerExport:
    def test_no_service_fails_without_file(self, tmp_path: Path) -> None:
        adapter = CharStatsAdapter(char_stats_service=None)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        out = tmp_path / "ledger.json"
        adapter.exportDailyExportLedger(str(out))
        assert not out.exists()
        assert captured["exported"] == []
        assert captured["loaded"] == []
        assert captured["failed"] == []
        assert len(captured["export_failed"]) == 1
        assert "不可用" in captured["export_failed"][0]

    def test_empty_ledger_exports_supported_empty(self, tmp_path: Path) -> None:
        service = _service(tmp_path, "a.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        out = tmp_path / "ledger.json"
        adapter.exportDailyExportLedger(str(out))
        assert captured["export_failed"] == []
        assert captured["loaded"] == []
        assert len(captured["exported"]) == 1
        payload = captured["exported"][0]
        assert payload["path"] == str(out)
        assert payload["entry_count"] == 0
        assert payload["ledger_supported"] is True
        written = json.loads(out.read_text(encoding="utf-8"))
        assert written == {"ledger_supported": True, "entries": []}

    def test_recorded_export_exports_full_fingerprint_and_is_read_only(
        self, tmp_path: Path
    ) -> None:
        service = _service(tmp_path, "a.db")
        _seed(service)
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        guarded = tmp_path / "guarded.json"
        adapter.exportDailyDetailGuarded(str(guarded), 30)
        assert guarded.exists()
        before = service.list_daily_export_ledger()["entries"]
        assert len(before) == 1
        captured = _capture(adapter)
        out = tmp_path / "ledger.json"
        adapter.exportDailyExportLedger(str(out))
        assert captured["export_failed"] == []
        assert captured["loaded"] == []
        assert len(captured["exported"]) == 1
        assert captured["exported"][0]["entry_count"] == 1
        written = json.loads(out.read_text(encoding="utf-8"))
        assert written["ledger_supported"] is True
        assert written["entries"] == before
        entry = written["entries"][0]
        assert entry["fingerprint"] == before[0]["fingerprint"]
        assert len(entry["fingerprint"]) == 64
        end = date.today()
        start = end - timedelta(days=29)
        assert entry["start_day"] == start.isoformat()
        assert entry["end_day"] == end.isoformat()
        assert entry["row_count"] == 2
        # 只读：导出本身不新增账本行、不改内容。
        assert service.list_daily_export_ledger()["entries"] == before

    def test_unsupported_ledger_exports_honest_empty_view(self, tmp_path: Path) -> None:
        service = _service(tmp_path, "a.db")
        service.list_daily_export_ledger = lambda: {  # type: ignore[method-assign]
            "ledger_supported": False,
            "entries": [],
        }
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        out = tmp_path / "ledger.json"
        adapter.exportDailyExportLedger(str(out))
        assert captured["export_failed"] == []
        assert len(captured["exported"]) == 1
        assert captured["exported"][0]["ledger_supported"] is False
        assert captured["exported"][0]["entry_count"] == 0
        written = json.loads(out.read_text(encoding="utf-8"))
        assert written == {"ledger_supported": False, "entries": []}

    def test_corrupt_ledger_row_fails_without_file(self, tmp_path: Path) -> None:
        service = _service(tmp_path, "a.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        service.list_daily_export_ledger = lambda: {  # type: ignore[method-assign]
            "ledger_supported": True,
            "entries": [{"start_day": "2026-10-01"}],
        }
        out = tmp_path / "ledger.json"
        adapter.exportDailyExportLedger(str(out))
        assert not out.exists()
        assert captured["exported"] == []
        assert captured["loaded"] == []
        assert len(captured["export_failed"]) == 1

    def test_write_failure_fails_without_exported(self, tmp_path: Path) -> None:
        service = _service(tmp_path, "a.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.exportDailyExportLedger(str(tmp_path))
        assert captured["exported"] == []
        assert len(captured["export_failed"]) == 1


class TestQmlAndBridgeWiring:
    def test_adapter_and_bridge_surface(self) -> None:
        adapter_text = ADAPTER.read_text(encoding="utf-8")
        assert "charStatsDailyExportLedgerExported" in adapter_text
        assert "charStatsDailyExportLedgerExportFailed" in adapter_text
        assert "def exportDailyExportLedger" in adapter_text
        bridge_text = BRIDGE.read_text(encoding="utf-8")
        assert "charStatsDailyExportLedgerExported" in bridge_text
        assert "charStatsDailyExportLedgerExportFailed" in bridge_text
        assert "def exportCharStatsDailyExportLedger" in bridge_text
        assert "def exportCharStatsDailyExportLedgerTo" in bridge_text
        assert "exportDailyExportLedger(" in bridge_text
        assert "char-stats-daily-export-ledger.json" in bridge_text

    def test_section_card_and_handlers(self) -> None:
        text = SECTION.read_text(encoding="utf-8")
        assert 'title: qsTr("导出区间账本")' in text
        assert 'qsTr("显示完整指纹")' in text
        assert 'qsTr("只显示指纹前 12 位")' in text
        assert 'text: qsTr("导出账本")' in text
        assert "dailyExportLedgerFullFingerprint" in text
        assert "exportCharStatsDailyExportLedger()" in text
        assert "_formatDailyExportLedger(dailyExportLedgerEntries, " in text
        assert "substring(0, 12)" in text
        assert "onCharStatsDailyExportLedgerExported" in text
        assert "onCharStatsDailyExportLedgerExportFailed" in text
        assert "导出区间账本导出失败" in text
        # 完整指纹不再只能走 CLI：卡片描述不得再写 CLI-only。
        assert "完整指纹查账本请走 CLI" not in text

    def test_page_and_qmldir_unchanged(self) -> None:
        page = PAGE.read_text(encoding="utf-8")
        assert "CharStatsSyncSection {" in page
        assert "CharStatsSyncSection 254.0 CharStatsSyncSection.qml" in (
            QMLDIR.read_text(encoding="utf-8")
        )

    def test_adr_exists_and_states_read_only_and_not_water_level(self) -> None:
        text = ADR.read_text(encoding="utf-8")
        assert "Phase 15-part1" in text
        assert "只读" in text
        assert "不是多设备水位同步" in text
