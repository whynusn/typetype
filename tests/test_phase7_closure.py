"""Phase 7 完成宣告收口门禁（见 ADR-138）。

审计 Phase 7 的既定范围是否全部落地：part1 导出 / 导入 QML 入口、
part2 增量导出写盘确认两段提交、part3 恢复 QML 入口（安全网版），
并用真实 SQLite 库、经 CharStatsAdapter 信号跑通整条界面链路。
不联网、不启动 UI；QML 与 Bridge 的静态契约用文件文本断言（与
part1 / part3 测试同款做法，真实加载由 tests/ui_probe 冒烟覆盖）。
"""

import json
from pathlib import Path

from src.backend.domain.services import char_stats_sync as sync_mod
from src.backend.domain.services.char_stats_service import CharStatsService
from src.backend.integration.sqlite_char_stats_repository import (
    SqliteCharStatsRepository,
)
from src.backend.presentation.adapters.char_stats_adapter import CharStatsAdapter
from tests.sync_thread_pool import SyncThreadPool

REPO_ROOT = Path(__file__).resolve().parents[1]
SECTION = REPO_ROOT / "src/qml/settings/CharStatsSyncSection.qml"
BRIDGE = REPO_ROOT / "src/backend/presentation/bridge.py"
ADAPTER = REPO_ROOT / "src/backend/presentation/adapters/char_stats_adapter.py"


def _service(tmp_path: Path, name: str) -> CharStatsService:
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / name))
    return CharStatsService(repository=repo)


def _seed(service: CharStatsService, chars: str = "的是我") -> None:
    for ch in chars:
        service.accumulate(ch, 300.0, False)
    service.flush()


def _rows(service: CharStatsService) -> dict:
    service.flush()
    repo = service._repo  # type: ignore[attr-defined]
    return {stat.char: stat for stat in repo.get_all()}


def _read_adr(number: int) -> str:
    matches = sorted((REPO_ROOT / "docs" / "decisions").glob(f"{number}-*.md"))
    assert len(matches) == 1, f"ADR-{number} 必须恰有一篇"
    return matches[0].read_text(encoding="utf-8")


def _capture(adapter: CharStatsAdapter) -> dict[str, list]:
    captured: dict[str, list] = {
        "exported": [],
        "imported": [],
        "previewed": [],
        "restored": [],
        "failed": [],
    }
    adapter.charStatsSyncExported.connect(captured["exported"].append)
    adapter.charStatsSyncImported.connect(captured["imported"].append)
    adapter.charStatsSyncRestorePreviewed.connect(captured["previewed"].append)
    adapter.charStatsSyncRestored.connect(captured["restored"].append)
    # ADR-461：失败信号按卡拆分，三卡失败信号都接到同一 failed 表，
    # 本文件的断言只关心失败条数，不区分卡。
    adapter.charStatsSyncExportFailed.connect(captured["failed"].append)
    adapter.charStatsSyncImportFailed.connect(captured["failed"].append)
    adapter.charStatsSyncRestoreFailed.connect(captured["failed"].append)
    return captured


def _write_snapshot(tmp_path: Path, payload: dict, name: str) -> Path:
    out = tmp_path / name
    out.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return out


class TestAdrContinuity:
    def test_phase7_adrs_continuous_and_closure_exists(self):
        assert "QML 入口" in _read_adr(135)
        assert "两段提交" in _read_adr(136)
        assert "恢复 QML 入口" in _read_adr(137)
        closure = _read_adr(138)
        assert "Phase 7 完成宣告" in closure
        assert "设置页快照同步" in closure or "QML 入口" in closure


class TestInterfaceSurface:
    def test_adapter_surface(self):
        for method in (
            "exportSnapshot",
            "importSnapshot",
            "previewRestoreSnapshot",
            "restoreSnapshot",
        ):
            assert callable(getattr(CharStatsAdapter, method)), method
        for signal in (
            "charStatsSyncExported",
            "charStatsSyncImported",
            "charStatsSyncExportFailed",
            "charStatsSyncImportFailed",
            "charStatsSyncRestoreFailed",
            "charStatsSyncRestorePreviewed",
            "charStatsSyncRestored",
        ):
            assert signal in ADAPTER.read_text(encoding="utf-8"), signal

    def test_no_service_adapter_fails_without_exception(self, tmp_path: Path):
        adapter = CharStatsAdapter(char_stats_service=None)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.exportSnapshot(str(tmp_path / "x.json"))
        adapter.importSnapshot(str(tmp_path / "x.json"))
        adapter.previewRestoreSnapshot(str(tmp_path / "x.json"))
        adapter.restoreSnapshot(str(tmp_path / "x.json"))
        assert len(captured["failed"]) == 4
        assert captured["exported"] == []
        assert captured["imported"] == []
        assert captured["previewed"] == []
        assert captured["restored"] == []

    def test_bridge_and_qml_surface(self):
        bridge = BRIDGE.read_text(encoding="utf-8")
        for slot in (
            "exportCharStatsSnapshot",
            "importCharStatsSnapshot",
            "restoreCharStatsSnapshot",
            "previewRestoreCharStatsSnapshotFrom",
            "restoreCharStatsSnapshotFrom",
        ):
            assert slot in bridge, slot
        qml = SECTION.read_text(encoding="utf-8")
        for marker in (
            "导出全量快照",
            "导出增量快照",
            "预览导入",
            "导入合并",
            "预览恢复",
            "restoreConfirmDialog",
            "确认恢复",
        ):
            assert marker in qml, marker


class TestClosedLoopViaAdapter:
    def test_full_export_preview_import_and_idempotent_reimport(self, tmp_path: Path):
        source = _service(tmp_path, "a.db")
        _seed(source, "的是我")
        target = _service(tmp_path, "b.db")
        _seed(target, "的他")
        snap = tmp_path / "full.json"
        src_adapter = CharStatsAdapter(char_stats_service=source)
        src_adapter._thread_pool = SyncThreadPool()
        src_cap = _capture(src_adapter)
        src_adapter.exportSnapshot(str(snap))
        assert src_cap["failed"] == []
        assert src_cap["exported"][0]["kind"] == "full"
        assert src_cap["exported"][0]["entries"] == 3

        adapter = CharStatsAdapter(char_stats_service=target)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.importSnapshot(str(snap), dry_run=True)
        assert captured["failed"] == []
        preview = captured["imported"][0]
        assert preview["dry_run"] is True
        assert preview["new"] == 2
        assert set(_rows(target)) == {"的", "他"}

        adapter.importSnapshot(str(snap))
        report = captured["imported"][1]
        assert report["dry_run"] is False
        assert report["new"] == 2
        assert set(_rows(target)) == {"的", "是", "我", "他"}

        adapter.importSnapshot(str(snap))
        again = captured["imported"][2]
        assert again["new"] == 0
        assert again["changed"] == 0

    def test_delta_two_phase_export_advances_watermark(self, tmp_path: Path):
        service = _service(tmp_path, "a.db")
        _seed(service, "的是")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.exportSnapshot(str(tmp_path / "delta.json"), delta=True)
        assert captured["failed"] == []
        assert captured["exported"][0]["kind"] == "delta"
        assert captured["exported"][0]["entries"] == 2
        adapter.exportSnapshot(str(tmp_path / "delta2.json"), delta=True)
        assert captured["exported"][1]["entries"] == 0

    def test_preview_backup_restore_roundtrip(self, tmp_path: Path):
        source = _service(tmp_path, "a.db")
        _seed(source, "的是我")
        snap = _write_snapshot(tmp_path, source.export_snapshot(), "full.json")
        target = _service(tmp_path, "b.db")
        _seed(target, "的是我文")
        backup = tmp_path / "before.json"
        adapter = CharStatsAdapter(char_stats_service=target)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)

        adapter.previewRestoreSnapshot(str(snap))
        assert captured["failed"] == []
        preview = captured["previewed"][0]
        assert preview["restored"] == 3
        assert preview["deleted"] == 1
        assert preview["deleted_chars"] == ["文"]
        assert set(_rows(target)) == {"的", "是", "我", "文"}

        adapter.restoreSnapshot(str(snap), str(backup))
        assert captured["failed"] == []
        report = captured["restored"][0]
        assert report["restored"] == 3
        assert report["deleted"] == 1
        assert report["backup_path"] == str(backup)
        assert set(_rows(target)) == {"的", "是", "我"}
        backup_payload = json.loads(backup.read_text(encoding="utf-8"))
        assert {entry["ch"] for entry in backup_payload["entries"]} == {
            "的",
            "是",
            "我",
            "文",
        }

    def test_backup_is_valid_restore_input(self, tmp_path: Path):
        source = _service(tmp_path, "a.db")
        _seed(source, "的是我")
        snap = _write_snapshot(tmp_path, source.export_snapshot(), "full.json")
        target = _service(tmp_path, "b.db")
        _seed(target, "的是我文")
        backup = tmp_path / "before.json"
        adapter = CharStatsAdapter(char_stats_service=target)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.restoreSnapshot(str(snap), str(backup))
        assert captured["failed"] == []
        assert set(_rows(target)) == {"的", "是", "我"}
        adapter.restoreSnapshot(str(backup))
        assert len(captured["failed"]) == 0
        assert set(_rows(target)) == {"的", "是", "我", "文"}

    def test_delta_restore_and_illegal_snapshot_rejected_without_write(
        self, tmp_path: Path
    ):
        service = _service(tmp_path, "a.db")
        _seed(service, "的是")
        delta = _write_snapshot(
            tmp_path, service.prepare_delta_snapshot(), "delta.json"
        )
        illegal = _write_snapshot(
            tmp_path, {"schema_version": 99, "entries": []}, "bad.json"
        )
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)

        adapter.restoreSnapshot(str(delta))
        assert len(captured["failed"]) == 1
        assert captured["restored"] == []
        adapter.importSnapshot(str(illegal))
        assert len(captured["failed"]) == 2
        assert captured["imported"] == []
        assert set(_rows(service)) == {"的", "是"}


class TestFormatInvariants:
    def test_snapshot_format_invariants(self, tmp_path: Path):
        service = _service(tmp_path, "a.db")
        _seed(service, "我的是")
        payload = service.export_snapshot()
        assert payload["schema_version"] == 1
        assert payload.get("kind", "full") == "full"
        chars = [entry["ch"] for entry in payload["entries"]]
        assert chars == sorted(chars)
        assert callable(sync_mod.snapshot_to_dict)
        assert callable(sync_mod.snapshot_from_dict)
        assert callable(sync_mod.merge_stats)
        for method in (
            "export_snapshot",
            "prepare_delta_snapshot",
            "confirm_delta_export",
            "import_snapshot",
            "preview_import",
            "preview_restore",
            "restore_snapshot",
        ):
            assert callable(getattr(CharStatsService, method)), method
