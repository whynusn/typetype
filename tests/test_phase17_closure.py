"""Phase 17 完成宣告收口门禁（见 ADR-178）。

审计 Phase 17 的既定范围是否全部落地：Phase 17 只有 part1
（ADR-177：同一回执卡内新增完整指纹开关与回执导出按钮；
Adapter 新增 exportDailyImportReceipts 与 exported / exportFailed
专用信号，导出文件即查看同口径审计视图）。本轮不新增任何
统计口径、回执格式、导入判定与界面组件：收口门禁经 Adapter
在真实 SQLite 库上跑通真实导入 → 回执查看 → 回执导出 →
再查看 → 重复导入 no-op → 再导出的完整闭环，证明查看与
导出载荷与 Service 逐项一致、导出只读、导出失败不清空已
展示列表，且无回执能力仍为诚实空视图；Phase 16 回执查看
与 Phase 15 账本入口未被导出入口破坏。
不联网、不启动 UI；QML 真实加载由 tests/ui_probe 冒烟覆盖。

编号说明：Phase 17 的 ADR 是连续的——177（part1），本收口为 178。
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


def _import_once(tmp_path: Path) -> tuple[CharStatsService, dict, dict]:
    source = _service(tmp_path, "src.db")
    _seed(source)
    today = date.today().isoformat()
    payload = source.export_daily_detail(today, today)
    target = _service(tmp_path, "dst.db")
    report = target.import_daily_detail(payload)
    assert report["already_imported"] is False
    return target, report, payload


class TestPhase17Adrs:
    def test_part_adr_and_closure_adr_exist(self) -> None:
        for number, keyword in (
            (177, "回执导出"),
            (178, "完成"),
        ):
            text = _read_adr(number)
            assert keyword in text, f"ADR-{number} 应立项 {keyword}"

    def test_closure_adr_states_read_only_and_not_water_level(self) -> None:
        text = _read_adr(178)
        assert "只读" in text
        assert "多设备水位同步" in text
        assert "不得把回执说成" in text
        assert "后续" in text
        assert "回执导出" in text


class TestViewExportLoop:
    def test_import_view_export_repeated_loop_is_stable(self, tmp_path: Path) -> None:
        target, report, payload = _import_once(tmp_path)
        entries = target.list_daily_import_receipts()["entries"]
        assert len(entries) == 1
        assert entries[0]["fingerprint"] == report["fingerprint"]
        assert entries[0]["row_count"] == 2
        assert len(entries[0]["fingerprint"]) == 64

        adapter = CharStatsAdapter(char_stats_service=target)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        out = tmp_path / "receipts.json"
        adapter.loadDailyImportReceipts()
        assert captured["failed"] == []
        assert len(captured["loaded"]) == 1
        assert captured["loaded"][0]["entries"] == entries
        adapter.exportDailyImportReceipts(str(out))
        assert captured["export_failed"] == []
        assert len(captured["exported"]) == 1
        assert captured["exported"][0]["entry_count"] == 1
        assert captured["exported"][0]["receipt_supported"] is True
        raw = out.read_text(encoding="utf-8")
        assert raw.endswith("\n")
        assert json.loads(raw) == {"receipt_supported": True, "entries": entries}

        # 再查看、重复导入 no-op、再导出：回执仍恰 1 行、内容不变。
        adapter.loadDailyImportReceipts()
        assert captured["loaded"][1]["entries"] == entries
        assert target.import_daily_detail(payload)["already_imported"] is True
        adapter.exportDailyImportReceipts(str(out))
        assert len(captured["exported"]) == 2
        assert json.loads(out.read_text(encoding="utf-8"))["entries"] == entries
        assert target.list_daily_import_receipts()["entries"] == entries

    def test_empty_receipts_view_and_export_honest_empty(self, tmp_path: Path) -> None:
        service = _service(tmp_path, "a.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        out = tmp_path / "receipts.json"
        adapter.loadDailyImportReceipts()
        assert captured["loaded"][0] == {"receipt_supported": True, "entries": []}
        adapter.exportDailyImportReceipts(str(out))
        assert captured["export_failed"] == []
        assert json.loads(out.read_text(encoding="utf-8")) == {
            "receipt_supported": True,
            "entries": [],
        }


class TestExportFailureIsolation:
    def test_corrupt_row_export_fails_without_file_or_view_signals(
        self, tmp_path: Path
    ) -> None:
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
        assert captured["failed"] == []
        assert len(captured["export_failed"]) == 1

    def test_no_service_export_fails_without_file(self, tmp_path: Path) -> None:
        adapter = CharStatsAdapter(char_stats_service=None)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        out = tmp_path / "receipts.json"
        adapter.exportDailyImportReceipts(str(out))
        assert not out.exists()
        assert captured["exported"] == []
        assert len(captured["export_failed"]) == 1

    def test_write_failure_fails_without_exported(self, tmp_path: Path) -> None:
        service = _service(tmp_path, "a.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.exportDailyImportReceipts(str(tmp_path))
        assert captured["exported"] == []
        assert len(captured["export_failed"]) == 1

    def test_qml_export_failure_handler_keeps_shown_list(self) -> None:
        failed_body = _handler_body(
            SECTION.read_text(encoding="utf-8"),
            "onCharStatsDailyImportReceiptsExportFailed",
        )
        assert "dailyImportReceiptsEntries = []" not in failed_body
        assert "导入回执导出失败" in failed_body
        exported_body = _handler_body(
            SECTION.read_text(encoding="utf-8"),
            "onCharStatsDailyImportReceiptsExported",
        )
        assert "含完整指纹" in exported_body


class TestUnsupportedReceiptsHonestView:
    def test_unsupported_export_honest_empty_view(self, tmp_path: Path) -> None:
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
        assert captured["exported"][0]["receipt_supported"] is False
        assert json.loads(out.read_text(encoding="utf-8")) == {
            "receipt_supported": False,
            "entries": [],
        }


class TestClosureStaticContract:
    def test_receipt_card_after_ledger_card_with_toggle_and_export(
        self,
    ) -> None:
        text = SECTION.read_text(encoding="utf-8")
        ledger_at = text.index('title: qsTr("导出区间账本")')
        receipt_at = text.index('title: qsTr("导入回执")')
        assert ledger_at < receipt_at
        assert 'text: qsTr("查看导入回执")' in text
        assert 'qsTr("显示完整指纹")' in text
        assert 'text: qsTr("导出回执")' in text
        assert "dailyImportReceiptsFullFingerprint" in text
        assert "exportCharStatsDailyImportReceipts()" in text
        assert "_formatDailyImportReceipts(dailyImportReceiptsEntries, " in text
        assert "substring(0, 12)" in text
        assert "只防同一文件重复导入" in text
        for handler in (
            "onCharStatsDailyImportReceiptsLoaded",
            "onCharStatsDailyImportReceiptsFailed",
            "onCharStatsDailyImportReceiptsExported",
            "onCharStatsDailyImportReceiptsExportFailed",
        ):
            assert handler in text
        # Phase 15 账本卡未被回执卡破坏：三按钮与切换仍在。
        assert 'text: qsTr("查看导出区间账本")' in text
        assert 'qsTr("显示完整指纹")' in text
        assert 'text: qsTr("导出账本")' in text

    def test_adapter_and_bridge_surface(self) -> None:
        adapter_text = ADAPTER.read_text(encoding="utf-8")
        bridge_text = BRIDGE.read_text(encoding="utf-8")
        for name in (
            "charStatsDailyImportReceiptsLoaded",
            "charStatsDailyImportReceiptsFailed",
            "charStatsDailyImportReceiptsExported",
            "charStatsDailyImportReceiptsExportFailed",
        ):
            assert name in adapter_text
            assert name in bridge_text
        assert "def loadDailyImportReceipts" in adapter_text
        assert "def exportDailyImportReceipts" in adapter_text
        assert "def loadCharStatsDailyImportReceipts" in bridge_text
        assert "def exportCharStatsDailyImportReceipts" in bridge_text
        assert "def exportCharStatsDailyImportReceiptsTo" in bridge_text
        assert "char-stats-daily-import-receipts.json" in bridge_text

    def test_page_and_qmldir_unchanged(self) -> None:
        page = PAGE.read_text(encoding="utf-8")
        assert "CharStatsSyncSection {" in page
        assert "CharStatsSyncSection 254.0 CharStatsSyncSection.qml" in (
            QMLDIR.read_text(encoding="utf-8")
        )
