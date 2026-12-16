"""Phase 15 完成宣告收口门禁（见 ADR-174）。

审计 Phase 15 的既定范围是否全部落地：Phase 15 只有 part1
（ADR-173：账本卡内新增“显示完整指纹”切换与“导出账本”按钮，
导出文件含完整指纹、与 CLI daily-export-ledger 同口径）。
本轮不新增任何统计口径、账本格式与界面组件：收口门禁经
Adapter 在真实 SQLite 库上跑通守卫导出 → 账本查看 → 账本导出
→ 再查看的完整闭环，证明查看载荷本就含完整指纹（截断只是
QML 缺省展示）、导出文件与 Service 逐项一致、查看与导出均
只读，且导出失败走专用信号、不清空已展示列表、不冒充查看
状态；无账本能力的空视图不得读成“无重叠导出”。
不联网、不启动 UI；QML 真实加载由 tests/ui_probe 冒烟覆盖。

编号说明：Phase 15 的 ADR 是连续的——173（part1），本收口为 174。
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
        "guarded_exported": [],
        "guard_blocked": [],
        "guard_failed": [],
        "loaded": [],
        "failed": [],
        "exported": [],
        "export_failed": [],
    }
    adapter.charStatsDailyDetailGuardedExported.connect(
        captured["guarded_exported"].append
    )
    adapter.charStatsDailyDetailGuardBlocked.connect(captured["guard_blocked"].append)
    adapter.charStatsDailyDetailGuardedExportFailed.connect(
        captured["guard_failed"].append
    )
    adapter.charStatsDailyExportLedgerLoaded.connect(captured["loaded"].append)
    adapter.charStatsDailyExportLedgerFailed.connect(captured["failed"].append)
    adapter.charStatsDailyExportLedgerExported.connect(captured["exported"].append)
    adapter.charStatsDailyExportLedgerExportFailed.connect(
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


class TestPhase15Adrs:
    def test_part_adr_and_closure_adr_exist(self) -> None:
        for number, keyword in (
            (173, "完整指纹"),
            (174, "完成"),
        ):
            text = _read_adr(number)
            assert keyword in text, f"ADR-{number} 应立项 {keyword}"

    def test_closure_adr_states_read_only_and_not_water_level(self) -> None:
        text = _read_adr(174)
        assert "只读" in text
        assert "多设备水位同步" in text
        assert "不得把账本说成" in text
        assert "后续" in text


class TestGuardedViewExportLoop:
    def test_guarded_view_export_review_still_one_row(self, tmp_path: Path) -> None:
        service = _service(tmp_path, "a.db")
        _seed_today(service)
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)

        # 守卫导出记账 1 行（Phase 12/13 闭环的起点，本轮只复用不重测）。
        guarded = tmp_path / "guarded.json"
        adapter.exportDailyDetailGuarded(str(guarded), 30)
        assert len(captured["guarded_exported"]) == 1
        assert captured["guarded_exported"][0]["recorded"] is True
        assert guarded.exists()

        # 查看：恰 1 行，载荷本就含完整指纹（64 位），截断只是 QML 缺省展示。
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
        assert len(entry["fingerprint"]) == 64
        service_entries = service.list_daily_export_ledger()["entries"]
        assert payload["entries"] == service_entries

        # 导出账本：文件与 Service 逐项一致、含完整指纹、indent=2 + 末尾换行。
        out = tmp_path / "ledger.json"
        adapter.exportDailyExportLedger(str(out))
        assert captured["export_failed"] == []
        assert len(captured["exported"]) == 1
        assert captured["exported"][0]["entry_count"] == 1
        assert captured["exported"][0]["ledger_supported"] is True
        assert captured["exported"][0]["path"] == str(out)
        raw = out.read_text(encoding="utf-8")
        assert raw.endswith("\n")
        written = json.loads(raw)
        assert written == {
            "ledger_supported": True,
            "entries": service_entries,
        }
        assert written["entries"][0]["fingerprint"] == entry["fingerprint"]

        # 查看与导出均只读：再查看、再导出，账本仍恰 1 行、内容不变。
        adapter.loadDailyExportLedger()
        assert len(captured["loaded"]) == 2
        assert captured["loaded"][1]["entries"] == service_entries
        adapter.exportDailyExportLedger(str(tmp_path / "ledger2.json"))
        assert len(captured["exported"]) == 2
        assert service.list_daily_export_ledger()["entries"] == service_entries


class TestExportFailureIsolation:
    def test_export_failure_keeps_displayed_ledger_and_view_state(
        self, tmp_path: Path
    ) -> None:
        service = _service(tmp_path, "a.db")
        _seed_today(service)
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        guarded = tmp_path / "guarded.json"
        adapter.exportDailyDetailGuarded(str(guarded), 30)
        adapter.loadDailyExportLedger()
        assert len(captured["loaded"]) == 1
        before = service.list_daily_export_ledger()["entries"]
        assert len(before) == 1

        # 写盘失败（路径为目录）：只发 exportFailed，不发 exported /
        # loaded / failed，不写盘、不改账本。
        adapter.exportDailyExportLedger(str(tmp_path))
        assert len(captured["export_failed"]) == 1
        assert len(captured["exported"]) == 0
        assert len(captured["loaded"]) == 1
        assert captured["failed"] == []
        assert service.list_daily_export_ledger()["entries"] == before

        # QML 侧同款隔离：exportFailed 处理器只改状态行，不清空列表。
        failed_body = _handler_body(
            SECTION.read_text(encoding="utf-8"),
            "onCharStatsDailyExportLedgerExportFailed",
        )
        assert "导出区间账本导出失败" in failed_body
        assert "dailyExportLedgerEntries = []" not in failed_body
        assert "dailyExportLedgerLoaded" not in failed_body

    def test_no_service_export_failure_masquerades_as_nothing(
        self, tmp_path: Path
    ) -> None:
        adapter = CharStatsAdapter(char_stats_service=None)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        out = tmp_path / "ledger.json"
        adapter.exportDailyExportLedger(str(out))
        assert not out.exists()
        assert len(captured["export_failed"]) == 1
        assert captured["exported"] == []
        assert captured["loaded"] == []
        assert captured["failed"] == []

    def test_corrupt_row_export_failure_without_file(self, tmp_path: Path) -> None:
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


class TestUnsupportedLedgerHonestView:
    def test_unsupported_view_and_export_are_empty_not_no_overlap(
        self, tmp_path: Path
    ) -> None:
        service = _service(tmp_path, "a.db")
        service.list_daily_export_ledger = lambda: {  # type: ignore[method-assign]
            "ledger_supported": False,
            "entries": [],
        }
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.loadDailyExportLedger()
        assert len(captured["loaded"]) == 1
        assert captured["loaded"][0]["ledger_supported"] is False
        assert captured["loaded"][0]["entries"] == []
        out = tmp_path / "ledger.json"
        adapter.exportDailyExportLedger(str(out))
        assert len(captured["exported"]) == 1
        assert captured["exported"][0]["ledger_supported"] is False
        assert captured["exported"][0]["entry_count"] == 0
        assert json.loads(out.read_text(encoding="utf-8")) == {
            "ledger_supported": False,
            "entries": [],
        }


class TestClosureStaticContract:
    def test_ledger_card_three_buttons_and_toggle_default(self) -> None:
        text = SECTION.read_text(encoding="utf-8")
        assert 'title: qsTr("导出区间账本")' in text
        assert 'text: qsTr("查看导出区间账本")' in text
        assert 'qsTr("显示完整指纹")' in text
        assert 'qsTr("只显示指纹前 12 位")' in text
        assert 'text: qsTr("导出账本")' in text
        assert "property bool dailyExportLedgerFullFingerprint: false" in text
        assert (
            "dailyExportLedgerFullFingerprint = !dailyExportLedgerFullFingerprint"
            in text
        )
        assert "loadCharStatsDailyExportLedger()" in text
        assert "exportCharStatsDailyExportLedger()" in text
        assert "_formatDailyExportLedger(dailyExportLedgerEntries, " in text
        assert "substring(0, 12)" in text
        # 完整指纹不再只能走 CLI：卡片描述不得再写 CLI-only。
        assert "完整指纹查账本请走 CLI" not in text
        for handler in (
            "onCharStatsDailyExportLedgerLoaded",
            "onCharStatsDailyExportLedgerFailed",
            "onCharStatsDailyExportLedgerExported",
            "onCharStatsDailyExportLedgerExportFailed",
        ):
            assert handler in text
        # Phase 12 守卫入口未被收口破坏：按钮与三路处理器仍在。
        assert "守卫导出按日明细" in text
        assert "仍要导出（放行重叠）" in text
        for handler in (
            "onCharStatsDailyDetailGuardedExported",
            "onCharStatsDailyDetailGuardBlocked",
            "onCharStatsDailyDetailGuardedExportFailed",
        ):
            assert handler in text

    def test_adapter_and_bridge_surface(self) -> None:
        adapter_text = ADAPTER.read_text(encoding="utf-8")
        bridge_text = BRIDGE.read_text(encoding="utf-8")
        for name in (
            "charStatsDailyExportLedgerLoaded",
            "charStatsDailyExportLedgerFailed",
            "charStatsDailyExportLedgerExported",
            "charStatsDailyExportLedgerExportFailed",
        ):
            assert name in adapter_text
            assert name in bridge_text
        assert "def loadDailyExportLedger" in adapter_text
        assert "def exportDailyExportLedger" in adapter_text
        assert "def loadCharStatsDailyExportLedger" in bridge_text
        assert "def exportCharStatsDailyExportLedger" in bridge_text
        assert "def exportCharStatsDailyExportLedgerTo" in bridge_text
        assert "char-stats-daily-export-ledger.json" in bridge_text

    def test_page_and_qmldir_unchanged(self) -> None:
        page = PAGE.read_text(encoding="utf-8")
        assert "CharStatsSyncSection {" in page
        assert "CharStatsSyncSection 254.0 CharStatsSyncSection.qml" in (
            QMLDIR.read_text(encoding="utf-8")
        )
