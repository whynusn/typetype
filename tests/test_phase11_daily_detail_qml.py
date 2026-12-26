"""按日明细设置页 QML 入口（Phase 11-part2，见 ADR-163）。

把 Phase 11-part1（ADR-162）的按日明细载体接到设置页：
CharStatsAdapter 新增 exportDailyDetail / previewDailyDetailImport /
importDailyDetail 与五路信号，Bridge 转发信号并提供对话框槽与
直写路径槽，CharStatsSyncSection.qml 新增“按日明细传输”卡片与
确认对话框；SettingsPage 与 qmldir 零改动（沿用 Phase 8-part2 在
同一区块内加卡片的做法）。

测试分三层，均不联网、不启动 UI：
- Adapter 行为：用真实 SQLite 库跑通导出往返（文件内容与
  Service.export_daily_detail 同口径、窗口排除旧日行）、空区间
  空载体、预览不写盘、导入加法合并与重复导入 no-op、非法文件
  零写盘、无服务与非法天数发失败且无成功信号；
- Bridge / Adapter / QML 静态契约：信号、槽、接线、卡片按钮与
  确认对话框、信号处理函数的名字与调用关系（与 Phase 9-part2 的
  QML 入口测试同款做法，真实加载由 tests/ui_probe 冒烟覆盖）；
- ADR-163 存在且立项正确（加法不可撤销、确认对话框明示且不设备份）。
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
ADR = REPO_ROOT / "docs" / "decisions" / "163-phase11-daily-detail-qml-entry.md"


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
        "exported": [],
        "export_failed": [],
        "previewed": [],
        "imported": [],
        "failed": [],
    }
    adapter.charStatsDailyDetailExported.connect(captured["exported"].append)
    adapter.charStatsDailyDetailExportFailed.connect(captured["export_failed"].append)
    adapter.charStatsDailyDetailImportPreviewed.connect(captured["previewed"].append)
    adapter.charStatsDailyDetailImported.connect(captured["imported"].append)
    adapter.charStatsDailyDetailFailed.connect(captured["failed"].append)
    return captured


def _rows_of(service: CharStatsService, day: str) -> list[DailyCharStat]:
    return service._daily_repo.get_daily_range(day, day)  # type: ignore[attr-defined]


class TestAdapterExportDailyDetail:
    def test_export_matches_service_and_window(self, tmp_path: Path):
        service = _service(tmp_path, "a.db")
        _seed(service)
        old_day = (date.today() - timedelta(days=40)).isoformat()
        service._daily_repo.add_daily_batch(  # type: ignore[attr-defined]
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
        out = tmp_path / "detail.json"

        adapter.exportDailyDetail(str(out), 30)

        assert captured["export_failed"] == []
        assert len(captured["exported"]) == 1
        payload = json.loads(out.read_text(encoding="utf-8"))
        today = date.today()
        assert payload["kind"] == "daily-detail"
        assert payload["start_day"] == (today - timedelta(days=29)).isoformat()
        assert payload["end_day"] == today.isoformat()
        assert {e["day"] for e in payload["entries"]} == {today.isoformat()}
        # exported_at 秒级时间戳跨秒即不同（ADR-758
        # 同款 flake 的另一处）；摘掉后其余逐字一致。
        again = service.export_daily_detail(payload["start_day"], payload["end_day"])
        assert payload.pop("exported_at")
        assert again.pop("exported_at")
        assert payload == again
        exported = captured["exported"][0]
        assert exported["entry_count"] == len(payload["entries"])
        assert exported["days"] == 30

    def test_export_empty_range_is_empty_payload_not_failure(self, tmp_path: Path):
        service = _service(tmp_path, "b.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        out = tmp_path / "empty.json"

        adapter.exportDailyDetail(str(out), 30)

        assert captured["export_failed"] == []
        assert captured["exported"][0]["entry_count"] == 0
        assert json.loads(out.read_text(encoding="utf-8"))["entries"] == []

    def test_no_service_and_bad_days_fail_without_export(self, tmp_path: Path):
        adapter = CharStatsAdapter(char_stats_service=None)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.exportDailyDetail(str(tmp_path / "x.json"), 30)
        assert captured["exported"] == []
        assert len(captured["export_failed"]) == 1

        service = _service(tmp_path, "c.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        for bad in (0, 366, True, "30"):
            adapter.exportDailyDetail(str(tmp_path / "x.json"), bad)  # type: ignore[arg-type]
        assert captured["exported"] == []
        assert len(captured["export_failed"]) == 4


class TestAdapterPreviewAndImportDailyDetail:
    def _export_file(self, tmp_path: Path, name: str) -> Path:
        service = _service(tmp_path, f"src-{name}.db")
        _seed(service)
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        out = tmp_path / f"detail-{name}.json"
        adapter.exportDailyDetail(str(out), 30)
        return out

    def test_preview_does_not_write_and_import_adds_then_noop(self, tmp_path: Path):
        out = self._export_file(tmp_path, "p")
        target = _service(tmp_path, "tgt.db")
        adapter = CharStatsAdapter(char_stats_service=target)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        today = date.today().isoformat()

        adapter.previewDailyDetailImport(str(out))
        assert captured["failed"] == []
        assert len(captured["previewed"]) == 1
        preview = captured["previewed"][0]
        assert preview["imported"] == 2
        assert preview["new"] == 2
        assert preview["already_imported"] is False
        assert _rows_of(target, today) == []

        adapter.importDailyDetail(str(out))
        assert captured["failed"] == []
        assert len(captured["imported"]) == 1
        report = captured["imported"][0]
        assert report["already_imported"] is False
        assert report["applied_rows"] == 2
        rows = {(r.char, r.char_count) for r in _rows_of(target, today)}
        assert rows == {("的", 10), ("我", 5)}

        adapter.previewDailyDetailImport(str(out))
        assert captured["previewed"][-1]["already_imported"] is True
        assert captured["previewed"][-1]["changed"] == 0
        adapter.importDailyDetail(str(out))
        assert captured["imported"][-1]["already_imported"] is True
        assert captured["imported"][-1]["applied_rows"] == 0
        rows = {(r.char, r.char_count) for r in _rows_of(target, today)}
        assert rows == {("的", 10), ("我", 5)}

    def test_illegal_file_fails_with_zero_writes(self, tmp_path: Path):
        target = _service(tmp_path, "tgt2.db")
        _seed(target)
        adapter = CharStatsAdapter(char_stats_service=target)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        today = date.today().isoformat()
        before = {(r.char, r.char_count) for r in _rows_of(target, today)}
        bad = tmp_path / "bad.json"
        bad.write_text(
            json.dumps({"kind": "daily-detail", "entries": [{"day": "not-a-day"}]}),
            encoding="utf-8",
        )

        adapter.previewDailyDetailImport(str(bad))
        adapter.importDailyDetail(str(bad))

        assert captured["previewed"] == []
        assert captured["imported"] == []
        assert len(captured["failed"]) == 2
        after = {(r.char, r.char_count) for r in _rows_of(target, today)}
        assert after == before


class TestStaticContract:
    def test_adapter_and_bridge_signals_and_slots(self):
        adapter_text = ADAPTER.read_text(encoding="utf-8")
        bridge_text = BRIDGE.read_text(encoding="utf-8")
        for name in (
            "charStatsDailyDetailExported",
            "charStatsDailyDetailExportFailed",
            "charStatsDailyDetailImportPreviewed",
            "charStatsDailyDetailImported",
            "charStatsDailyDetailFailed",
        ):
            assert name in adapter_text
            assert name in bridge_text
        for slot in (
            "exportCharStatsDailyDetail",
            "exportCharStatsDailyDetailTo",
            "previewCharStatsDailyDetailImport",
            "previewCharStatsDailyDetailImportFrom",
            "importCharStatsDailyDetailImportFrom",
        ):
            assert slot in bridge_text
        for method in (
            "exportDailyDetail",
            "previewDailyDetailImport",
            "importDailyDetail",
        ):
            assert method in adapter_text

    def test_qml_card_dialog_and_handlers(self):
        text = SECTION.read_text(encoding="utf-8")
        assert "按日明细传输" in text
        assert "dailyDetailDaysSpinBox" in text
        assert "exportCharStatsDailyDetail(dailyDetailDaysSpinBox.value)" in text
        assert "previewCharStatsDailyDetailImport()" in text
        assert "dailyDetailConfirmDialog" in text
        assert "importCharStatsDailyDetailImportFrom(pendingDailyDetailPath)" in text
        assert "无法撤销" in text
        for handler in (
            "onCharStatsDailyDetailExported",
            "onCharStatsDailyDetailExportFailed",
            "onCharStatsDailyDetailImportPreviewed",
            "onCharStatsDailyDetailImported",
            "onCharStatsDailyDetailFailed",
        ):
            assert handler in text

    def test_page_and_qmldir_unchanged(self):
        page = PAGE.read_text(encoding="utf-8")
        assert "CharStatsSyncSection {" in page
        assert "CharStatsSyncSection 254.0 CharStatsSyncSection.qml" in (
            QMLDIR.read_text(encoding="utf-8")
        )

    def test_adr_exists_and_states_no_backup(self):
        text = ADR.read_text(encoding="utf-8")
        assert "Phase 11-part2" in text
        assert "不设备份" in text
        assert "无法撤销" in text
