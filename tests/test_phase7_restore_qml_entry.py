"""字符统计恢复 QML 入口（Phase 7-part3，见 ADR-137）。

ADR-135 曾把恢复（整表替换）排除在界面之外——误恢复不可逆，
只走 CLI。本轮以安全网版收回该排除：恢复分两步（先预览删除
清单、确认对话框确认后才真正恢复），且确认时恒写恢复前备份
（备份写失败则取消恢复、库未改动），于是界面恢复不再是无保护
的危险操作。ADR-137 明确取代 ADR-135 的排除决定，旧的
“区块内不得出现 restore”断言随之更新（见
test_phase7_char_stats_sync_qml_entry.py）。

测试分三层，均不联网、不启动 UI：
- Adapter 行为：用真实 SQLite 库跑通预览删除清单、备份 + 恢复
  往返、增量包拒绝、备份写失败零写盘、非法文件零写盘；
- Bridge / QML 静态契约：信号、槽、接线、确认对话框的名字与
  调用关系（与 Phase 7-part1 的 QML 入口测试同款做法，真实加载
  由 tests/ui_probe 冒烟覆盖）；
- ADR-137 存在且立项正确（两步确认 + 恢复前备份 + 取代声明）。
"""

import json
import re
from pathlib import Path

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


def _snapshot_file(tmp_path: Path, chars: str, name: str = "snap.json") -> Path:
    source = _service(tmp_path, f"src-{name}.db")
    _seed(source, chars)
    payload = source.export_snapshot()
    out = tmp_path / name
    out.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return out


def _capture(adapter: CharStatsAdapter) -> dict[str, list]:
    captured: dict[str, list] = {
        "previewed": [],
        "restored": [],
        "failed": [],
    }
    adapter.charStatsSyncRestorePreviewed.connect(captured["previewed"].append)
    adapter.charStatsSyncRestored.connect(captured["restored"].append)
    adapter.charStatsSyncRestoreFailed.connect(captured["failed"].append)
    return captured


class TestAdapterPreviewRestore:
    def test_preview_lists_deleted_and_writes_nothing(self, tmp_path: Path):
        target = _service(tmp_path, "a.db")
        _seed(target, "的是我")
        snap = _snapshot_file(tmp_path, "的他")
        adapter = CharStatsAdapter(char_stats_service=target)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)

        adapter.previewRestoreSnapshot(str(snap))
        assert captured["failed"] == []
        assert len(captured["previewed"]) == 1
        preview = captured["previewed"][0]
        assert preview["restored"] == 2
        assert preview["deleted"] == 2
        assert preview["deleted_chars"] == ["我", "是"]
        assert preview["path"] == str(snap)
        # 预览零写盘：三字都在。
        assert set(_rows(target)) == {"的", "是", "我"}

    def test_restore_with_backup_replaces_and_keeps_backup(self, tmp_path: Path):
        target = _service(tmp_path, "a.db")
        _seed(target, "的是我")
        snap = _snapshot_file(tmp_path, "的他")
        backup = tmp_path / "before.json"
        adapter = CharStatsAdapter(char_stats_service=target)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)

        adapter.restoreSnapshot(str(snap), str(backup))
        assert captured["failed"] == []
        assert len(captured["restored"]) == 1
        report = captured["restored"][0]
        assert report["restored"] == 2
        assert report["deleted"] == 2
        assert report["deleted_chars"] == ["我", "是"]
        assert report["backup_path"] == str(backup)
        # 库精确等于快照：是/我删除，他新增。
        assert set(_rows(target)) == {"的", "他"}
        # 备份是恢复前的全集，可直接作下一次 restore 的输入。
        backup_payload = json.loads(backup.read_text(encoding="utf-8"))
        assert backup_payload["kind"] == "full"
        assert {entry["ch"] for entry in backup_payload["entries"]} == {
            "的",
            "是",
            "我",
        }

    def test_restore_without_backup_reports_empty_path(self, tmp_path: Path):
        target = _service(tmp_path, "a.db")
        _seed(target, "的是我")
        snap = _snapshot_file(tmp_path, "的他")
        adapter = CharStatsAdapter(char_stats_service=target)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)

        adapter.restoreSnapshot(str(snap))
        assert captured["failed"] == []
        assert captured["restored"][0]["backup_path"] == ""
        assert set(_rows(target)) == {"的", "他"}

    def test_delta_snapshot_rejected_without_writes(self, tmp_path: Path):
        target = _service(tmp_path, "a.db")
        _seed(target, "的是我")
        delta = tmp_path / "delta.json"
        delta.write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "kind": "delta",
                    "entries": [{"ch": "的", "count": 1}],
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        adapter = CharStatsAdapter(char_stats_service=target)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)

        adapter.previewRestoreSnapshot(str(delta))
        adapter.restoreSnapshot(str(delta), str(tmp_path / "b.json"))
        assert len(captured["failed"]) == 2
        assert captured["previewed"] == [] and captured["restored"] == []
        assert set(_rows(target)) == {"的", "是", "我"}

    def test_backup_write_failure_cancels_restore(self, tmp_path: Path):
        target = _service(tmp_path, "a.db")
        _seed(target, "的是我")
        snap = _snapshot_file(tmp_path, "的他")
        adapter = CharStatsAdapter(char_stats_service=target)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)

        adapter.restoreSnapshot(str(snap), str(tmp_path / "no-dir" / "b.json"))
        assert len(captured["failed"]) == 1
        assert "备份失败" in captured["failed"][0]
        assert captured["restored"] == []
        assert set(_rows(target)) == {"的", "是", "我"}

    def test_missing_and_illegal_files_fail_without_writes(self, tmp_path: Path):
        target = _service(tmp_path, "a.db")
        _seed(target, "的是我")
        adapter = CharStatsAdapter(char_stats_service=target)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)

        adapter.previewRestoreSnapshot(str(tmp_path / "missing.json"))
        bad = tmp_path / "bad.json"
        bad.write_text("{not json", encoding="utf-8")
        adapter.restoreSnapshot(str(bad))
        assert len(captured["failed"]) == 2
        assert set(_rows(target)) == {"的", "是", "我"}

    def test_no_service_emits_failed(self, tmp_path: Path):
        adapter = CharStatsAdapter(char_stats_service=None)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.previewRestoreSnapshot(str(tmp_path / "x.json"))
        adapter.restoreSnapshot(str(tmp_path / "x.json"))
        assert len(captured["failed"]) == 2
        assert captured["previewed"] == [] and captured["restored"] == []


def _code(path: Path) -> str:
    source = path.read_text(encoding="utf-8")
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


class TestBridgeContract:
    def test_bridge_signals_slots_and_forwarding(self):
        source = _code(BRIDGE)
        for name in (
            "charStatsSyncRestorePreviewed",
            "charStatsSyncRestored",
        ):
            assert f"{name} = Signal(dict)" in source, name
            assert f"self._char_stats_adapter.{name}.connect" in source, name
        for slot in (
            "def restoreCharStatsSnapshot(",
            "def previewRestoreCharStatsSnapshotFrom(",
            "def restoreCharStatsSnapshotFrom(",
        ):
            assert slot in source, slot
        assert "self._char_stats_adapter.previewRestoreSnapshot(path)" in source
        assert "self._char_stats_adapter.restoreSnapshot(path, backup_path)" in source

    def test_adapter_surface(self):
        source = _code(ADAPTER)
        assert "charStatsSyncRestorePreviewed = Signal(dict)" in source
        assert "charStatsSyncRestored = Signal(dict)" in source
        assert "def previewRestoreSnapshot(self, path: str)" in source
        assert 'def restoreSnapshot(self, path: str, backup_path: str = "")' in source


class TestQmlContract:
    def test_section_restore_card_and_confirm_dialog(self):
        assert SECTION.exists()
        source = _code(SECTION)
        assert "appBridge.restoreCharStatsSnapshot()" in source
        assert (
            "appBridge.restoreCharStatsSnapshotFrom(pendingRestorePath, "
            'pendingRestorePath + ".before-restore.json")' in source
        )
        assert "function onCharStatsSyncRestorePreviewed(data)" in source
        assert "function onCharStatsSyncRestored(data)" in source
        assert "restoreConfirmDialog" in source
        assert "确认恢复" in source
        assert "pendingRestorePath" in source

    def test_adr137_exists_and_supersedes_adr135_exclusion(self):
        matches = sorted((REPO_ROOT / "docs" / "decisions").glob("137-*.md"))
        assert len(matches) == 1
        text = matches[0].read_text(encoding="utf-8")
        assert "Phase 7-part3" in text
        assert "preview_restore" in text
        assert "before-restore" in text
        assert "ADR-135" in text
