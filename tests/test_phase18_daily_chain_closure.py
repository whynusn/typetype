"""Phase 18 按日链路总收口门禁（见 ADR-179）。

Phase 9–17 逐阶段已各自收口，但从未有一道门禁把整条按日链路
串起来跑一遍：趋势查看 → 榜单查看 → 趋势/榜单导出 → 明细只读
导出 → 守卫导出（记账）→ 账本查看/导出 → 跨库预览/导入加法
合并 → 导入方趋势复核 → 回执查看/导出 → 重复导入 no-op →
再导出后状态不变。本轮不新增任何统计口径、载体格式、导入
判定与界面组件：只把上述全链路不变量固化为自动化门禁并
宣告按日链路总收口完成。多设备水位同步与 52dazi 官方格式
仍属后续/阻塞项，本轮一律不动。
不联网、不启动 UI；QML 真实加载由 tests/ui_probe 冒烟覆盖。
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

# Phase 9–17 各阶段 ADR 必须齐全（153–178），本收口为 179。
DAILY_ADRS = list(range(153, 179))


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
    captured: dict[str, list] = {}
    for name in (
        "trend_loaded",
        "trend_failed",
        "ranking_loaded",
        "ranking_failed",
        "trend_exported",
        "trend_export_failed",
        "ranking_exported",
        "ranking_export_failed",
        "detail_exported",
        "detail_export_failed",
        "detail_previewed",
        "detail_imported",
        "detail_failed",
        "guarded_exported",
        "guard_blocked",
        "guarded_export_failed",
        "ledger_loaded",
        "ledger_failed",
        "ledger_exported",
        "ledger_export_failed",
        "receipts_loaded",
        "receipts_failed",
        "receipts_exported",
        "receipts_export_failed",
    ):
        captured[name] = []
    adapter.charStatsDailyTrendLoaded.connect(captured["trend_loaded"].append)
    adapter.charStatsDailyTrendFailed.connect(captured["trend_failed"].append)
    adapter.charStatsDailyRankingLoaded.connect(captured["ranking_loaded"].append)
    adapter.charStatsDailyRankingFailed.connect(captured["ranking_failed"].append)
    adapter.charStatsDailyTrendExported.connect(captured["trend_exported"].append)
    adapter.charStatsDailyTrendExportFailed.connect(
        captured["trend_export_failed"].append
    )
    adapter.charStatsDailyRankingExported.connect(captured["ranking_exported"].append)
    adapter.charStatsDailyRankingExportFailed.connect(
        captured["ranking_export_failed"].append
    )
    adapter.charStatsDailyDetailExported.connect(captured["detail_exported"].append)
    adapter.charStatsDailyDetailExportFailed.connect(
        captured["detail_export_failed"].append
    )
    adapter.charStatsDailyDetailImportPreviewed.connect(
        captured["detail_previewed"].append
    )
    adapter.charStatsDailyDetailImported.connect(captured["detail_imported"].append)
    adapter.charStatsDailyDetailFailed.connect(captured["detail_failed"].append)
    adapter.charStatsDailyDetailGuardedExported.connect(
        captured["guarded_exported"].append
    )
    adapter.charStatsDailyDetailGuardBlocked.connect(captured["guard_blocked"].append)
    adapter.charStatsDailyDetailGuardedExportFailed.connect(
        captured["guarded_export_failed"].append
    )
    adapter.charStatsDailyExportLedgerLoaded.connect(captured["ledger_loaded"].append)
    adapter.charStatsDailyExportLedgerFailed.connect(captured["ledger_failed"].append)
    adapter.charStatsDailyExportLedgerExported.connect(
        captured["ledger_exported"].append
    )
    adapter.charStatsDailyExportLedgerExportFailed.connect(
        captured["ledger_export_failed"].append
    )
    adapter.charStatsDailyImportReceiptsLoaded.connect(
        captured["receipts_loaded"].append
    )
    adapter.charStatsDailyImportReceiptsFailed.connect(
        captured["receipts_failed"].append
    )
    adapter.charStatsDailyImportReceiptsExported.connect(
        captured["receipts_exported"].append
    )
    adapter.charStatsDailyImportReceiptsExportFailed.connect(
        captured["receipts_export_failed"].append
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


class TestPhase18Adrs:
    def test_daily_phase_adrs_all_present(self) -> None:
        for number in DAILY_ADRS:
            assert _read_adr(number), f"ADR-{number} 缺失"

    def test_closure_adr_states_scope_and_boundaries(self) -> None:
        text = _read_adr(179)
        assert "按日链路" in text
        assert "总收口" in text
        assert "只读" in text
        assert "多设备水位同步" in text
        assert "不得把回执说成" in text
        assert "52dazi" in text
        assert "后续" in text


class TestFullChainLoop:
    def test_source_to_target_full_loop(self, tmp_path: Path) -> None:
        today = date.today().isoformat()
        source = _service(tmp_path, "src.db")
        _seed(source)
        src = CharStatsAdapter(char_stats_service=source)
        src._thread_pool = SyncThreadPool()
        cap = _capture(src)

        # 趋势与榜单查看：同源总量（15 次击键、1 次错误、2 字）。
        src.buildDailyTrend(days=1)
        assert cap["trend_failed"] == []
        trend = cap["trend_loaded"][0]
        assert trend["start_day"] == today and trend["end_day"] == today
        assert trend["day_count"] == 1
        day_total = trend["days"][0]
        assert day_total["day"] == today
        assert day_total["distinct_chars"] == 2
        assert day_total["total_keystrokes"] == 15
        assert day_total["total_errors"] == 1

        src.buildDailyCharRanking(day=today)
        assert cap["ranking_failed"] == []
        ranking = cap["ranking_loaded"][0]
        assert ranking["day"] == today
        assert ranking["totals"]["distinct_chars"] == 2
        assert ranking["totals"]["total_keystrokes"] == 15

        # 趋势与榜单导出：文件即查看同口径 payload。
        trend_file = tmp_path / "trend.json"
        src.exportDailyTrend(str(trend_file), days=1)
        assert cap["trend_export_failed"] == []
        assert trend_file.read_text(encoding="utf-8").endswith("\n")
        assert json.loads(trend_file.read_text(encoding="utf-8")) == trend
        ranking_file = tmp_path / "ranking.json"
        src.exportDailyCharRanking(str(ranking_file), day=today)
        assert cap["ranking_export_failed"] == []
        assert json.loads(ranking_file.read_text(encoding="utf-8")) == ranking

        # 明细只读导出：不记账，同一区间可反复导出。
        detail_file = tmp_path / "detail.json"
        src.exportDailyDetail(str(detail_file), days=1)
        assert cap["detail_export_failed"] == []
        detail = json.loads(detail_file.read_text(encoding="utf-8"))
        assert detail["kind"] == "daily-detail"
        assert detail["start_day"] == today and detail["end_day"] == today
        assert len(detail["entries"]) == 2
        assert source.list_daily_export_ledger()["entries"] == []

        # 守卫导出：写盘成功后才记账；重叠区间二次导出被挡且不覆写。
        guarded_file = tmp_path / "guarded.json"
        src.exportDailyDetailGuarded(str(guarded_file), days=1)
        assert cap["guarded_export_failed"] == [] and cap["guard_blocked"] == []
        guarded = cap["guarded_exported"][0]
        assert guarded["recorded"] is True and guarded["entry_count"] == 2
        guarded_bytes = guarded_file.read_bytes()
        src.exportDailyDetailGuarded(str(guarded_file), days=1)
        assert len(cap["guard_blocked"]) == 1
        assert guarded_file.read_bytes() == guarded_bytes

        # 账本查看与导出：行数 1、区间为今日、指纹 64 位。
        src.loadDailyExportLedger()
        assert cap["ledger_failed"] == []
        ledger = cap["ledger_loaded"][0]
        assert ledger["ledger_supported"] is True
        assert len(ledger["entries"]) == 1
        ledger_row = ledger["entries"][0]
        assert ledger_row["start_day"] == today and ledger_row["end_day"] == today
        assert ledger_row["row_count"] == 2
        assert len(ledger_row["fingerprint"]) == 64
        ledger_file = tmp_path / "ledger.json"
        src.exportDailyExportLedger(str(ledger_file))
        assert cap["ledger_export_failed"] == []
        assert json.loads(ledger_file.read_text(encoding="utf-8")) == ledger

        # 跨库传输：预览不写盘，导入加法合并，导入方趋势与源方一致。
        target = _service(tmp_path, "dst.db")
        dst = CharStatsAdapter(char_stats_service=target)
        dst._thread_pool = SyncThreadPool()
        dcap = _capture(dst)
        dst.previewDailyDetailImport(str(guarded_file))
        assert dcap["detail_failed"] == []
        assert dcap["detail_previewed"][0]["already_imported"] is False
        assert target.list_daily_import_receipts()["entries"] == []
        dst.importDailyDetail(str(guarded_file))
        assert dcap["detail_failed"] == []
        report = dcap["detail_imported"][0]
        assert report["already_imported"] is False
        assert report["applied_rows"] == 2
        assert report["fingerprint"] == ledger_row["fingerprint"]
        dst.buildDailyTrend(days=1)
        assert dcap["trend_loaded"][0]["days"][0]["total_keystrokes"] == 15
        assert dcap["trend_loaded"][0]["days"][0]["total_errors"] == 1

        # 回执查看与导出：恰 1 行、指纹与导入报告一致。
        dst.loadDailyImportReceipts()
        assert dcap["receipts_failed"] == []
        receipts = dcap["receipts_loaded"][0]
        assert receipts["receipt_supported"] is True
        assert len(receipts["entries"]) == 1
        assert receipts["entries"][0]["fingerprint"] == report["fingerprint"]
        assert receipts["entries"][0]["row_count"] == 2
        receipts_file = tmp_path / "receipts.json"
        dst.exportDailyImportReceipts(str(receipts_file))
        assert dcap["receipts_export_failed"] == []
        assert json.loads(receipts_file.read_text(encoding="utf-8")) == receipts

        # 重复导入 no-op、再导出后状态不变。
        dst.importDailyDetail(str(guarded_file))
        assert dcap["detail_imported"][1]["already_imported"] is True
        assert dcap["detail_imported"][1]["applied_rows"] == 0
        dst.buildDailyTrend(days=1)
        assert dcap["trend_loaded"][1]["days"][0]["total_keystrokes"] == 15
        dst.loadDailyImportReceipts()
        assert dcap["receipts_loaded"][1]["entries"] == receipts["entries"]
        dst.exportDailyImportReceipts(str(receipts_file))
        assert json.loads(receipts_file.read_text(encoding="utf-8")) == receipts
        dst.loadDailyExportLedger()
        # 导入方从未守卫导出过：账本为空是诚实视图，不是错误。
        assert dcap["ledger_loaded"][0]["entries"] == []


class TestEmptyChainHonestViews:
    def test_empty_source_chain_is_honest_not_error(self, tmp_path: Path) -> None:
        service = _service(tmp_path, "a.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        cap = _capture(adapter)
        adapter.buildDailyTrend(days=1)
        assert cap["trend_loaded"][0]["day_count"] == 0
        adapter.buildDailyCharRanking()
        assert cap["ranking_loaded"][0]["totals"]["total_keystrokes"] == 0
        detail_file = tmp_path / "detail.json"
        adapter.exportDailyDetail(str(detail_file), days=1)
        assert json.loads(detail_file.read_text(encoding="utf-8"))["entries"] == []
        guarded_file = tmp_path / "guarded.json"
        adapter.exportDailyDetailGuarded(str(guarded_file), days=1)
        assert cap["guarded_exported"][0]["recorded"] is False
        adapter.loadDailyExportLedger()
        assert cap["ledger_loaded"][0] == {"ledger_supported": True, "entries": []}
        adapter.loadDailyImportReceipts()
        assert cap["receipts_loaded"][0] == {
            "receipt_supported": True,
            "entries": [],
        }


class TestChainFailureIsolation:
    def test_corrupt_import_fails_without_writing(self, tmp_path: Path) -> None:
        service = _service(tmp_path, "a.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        cap = _capture(adapter)
        bad = tmp_path / "bad.json"
        bad.write_text("{not json", encoding="utf-8")
        adapter.previewDailyDetailImport(str(bad))
        adapter.importDailyDetail(str(bad))
        assert len(cap["detail_failed"]) == 2
        assert cap["detail_imported"] == [] and cap["detail_previewed"] == []
        adapter.buildDailyTrend(days=1)
        assert cap["trend_loaded"][0]["day_count"] == 0

    def test_export_failures_emit_only_failed_signals(self, tmp_path: Path) -> None:
        service = _service(tmp_path, "a.db")
        _seed(service)
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        cap = _capture(adapter)
        adapter.exportDailyTrend(str(tmp_path), days=1)
        adapter.exportDailyCharRanking(str(tmp_path))
        adapter.exportDailyDetail(str(tmp_path), days=1)
        adapter.exportDailyDetailGuarded(str(tmp_path), days=1)
        adapter.exportDailyExportLedger(str(tmp_path))
        adapter.exportDailyImportReceipts(str(tmp_path))
        assert cap["trend_exported"] == [] and len(cap["trend_export_failed"]) == 1
        assert cap["ranking_exported"] == [] and len(cap["ranking_export_failed"]) == 1
        assert cap["detail_exported"] == [] and len(cap["detail_export_failed"]) == 1
        assert cap["guarded_exported"] == [] and len(cap["guarded_export_failed"]) == 1
        assert cap["ledger_exported"] == [] and len(cap["ledger_export_failed"]) == 1
        assert (
            cap["receipts_exported"] == [] and len(cap["receipts_export_failed"]) == 1
        )
        assert service.list_daily_export_ledger()["entries"] == []

    def test_no_service_chain_fails_without_files(self, tmp_path: Path) -> None:
        adapter = CharStatsAdapter(char_stats_service=None)
        adapter._thread_pool = SyncThreadPool()
        cap = _capture(adapter)
        adapter.buildDailyTrend(days=1)
        adapter.buildDailyCharRanking()
        adapter.exportDailyTrend(str(tmp_path / "t.json"), days=1)
        adapter.exportDailyDetail(str(tmp_path / "d.json"), days=1)
        adapter.exportDailyDetailGuarded(str(tmp_path / "g.json"), days=1)
        adapter.loadDailyExportLedger()
        adapter.exportDailyExportLedger(str(tmp_path / "l.json"))
        adapter.loadDailyImportReceipts()
        adapter.exportDailyImportReceipts(str(tmp_path / "r.json"))
        for key in (
            "trend_failed",
            "ranking_failed",
            "trend_export_failed",
            "detail_export_failed",
            "guarded_export_failed",
            "ledger_failed",
            "ledger_export_failed",
            "receipts_failed",
            "receipts_export_failed",
        ):
            assert len(cap[key]) == 1, key
        for name in ("t.json", "d.json", "g.json", "l.json", "r.json"):
            assert not (tmp_path / name).exists()

    def test_qml_export_failure_handlers_keep_shown_views(self) -> None:
        qml = SECTION.read_text(encoding="utf-8")
        for handler, forbidden in (
            ("onCharStatsDailyTrendExportFailed", "dailyTrendDays = []"),
            ("onCharStatsDailyRankingExportFailed", "dailyRankingWeakestEntries = []"),
            (
                "onCharStatsDailyDetailExportFailed",
                'dailyDetailStatusText = qsTr("尚未传输',
            ),
            (
                "onCharStatsDailyExportLedgerExportFailed",
                "dailyExportLedgerEntries = []",
            ),
            (
                "onCharStatsDailyImportReceiptsExportFailed",
                "dailyImportReceiptsEntries = []",
            ),
        ):
            assert forbidden not in _handler_body(qml, handler), handler


class TestChainStaticContract:
    def test_card_order_and_all_handlers_present(self) -> None:
        text = SECTION.read_text(encoding="utf-8")
        detail_at = text.index('title: qsTr("按日明细传输")')
        ledger_at = text.index('title: qsTr("导出区间账本")')
        receipt_at = text.index('title: qsTr("导入回执")')
        trend_at = text.index('title: qsTr("按日趋势")')
        ranking_at = text.index('title: qsTr("今日单字榜单")')
        assert detail_at < ledger_at < receipt_at
        assert trend_at > 0 and ranking_at > 0
        for handler in (
            "onCharStatsDailyTrendLoaded",
            "onCharStatsDailyTrendExported",
            "onCharStatsDailyTrendExportFailed",
            "onCharStatsDailyRankingLoaded",
            "onCharStatsDailyRankingExported",
            "onCharStatsDailyRankingExportFailed",
            "onCharStatsDailyDetailExported",
            "onCharStatsDailyDetailImportPreviewed",
            "onCharStatsDailyDetailImported",
            "onCharStatsDailyDetailGuardedExported",
            "onCharStatsDailyDetailGuardBlocked",
            "onCharStatsDailyExportLedgerLoaded",
            "onCharStatsDailyExportLedgerExported",
            "onCharStatsDailyExportLedgerExportFailed",
            "onCharStatsDailyImportReceiptsLoaded",
            "onCharStatsDailyImportReceiptsExported",
            "onCharStatsDailyImportReceiptsExportFailed",
        ):
            assert handler in text, handler

    def test_adapter_and_bridge_surface_complete(self) -> None:
        adapter_text = ADAPTER.read_text(encoding="utf-8")
        bridge_text = BRIDGE.read_text(encoding="utf-8")
        for name in (
            "def buildDailyTrend",
            "def buildDailyCharRanking",
            "def exportDailyTrend",
            "def exportDailyCharRanking",
            "def exportDailyDetail",
            "def exportDailyDetailGuarded",
            "def loadDailyExportLedger",
            "def exportDailyExportLedger",
            "def loadDailyImportReceipts",
            "def exportDailyImportReceipts",
            "def previewDailyDetailImport",
            "def importDailyDetail",
        ):
            assert name in adapter_text, name
        for name in (
            "def exportCharStatsDailyTrendTo",
            "def exportCharStatsDailyDetailTo",
            "def exportCharStatsDailyDetailGuardedTo",
            "def loadCharStatsDailyExportLedger",
            "def exportCharStatsDailyExportLedgerTo",
            "def loadCharStatsDailyImportReceipts",
            "def exportCharStatsDailyImportReceiptsTo",
        ):
            assert name in bridge_text, name

    def test_page_and_qmldir_unchanged(self) -> None:
        page = PAGE.read_text(encoding="utf-8")
        assert "CharStatsSyncSection {" in page
        assert "CharStatsSyncSection 254.0 CharStatsSyncSection.qml" in (
            QMLDIR.read_text(encoding="utf-8")
        )
