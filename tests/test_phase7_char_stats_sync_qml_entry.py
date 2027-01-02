"""字符统计快照同步 QML 入口（Phase 7-part1，见 ADR-135）。

把 Phase 6 的离线快照 CLI 闭环接到设置页：CharStatsAdapter 新增
exportSnapshot / importSnapshot（信号 charStatsSyncExported /
charStatsSyncImported / charStatsSyncExportFailed /
charStatsSyncImportFailed / charStatsSyncRestoreFailed，失败信号
自 ADR-461 起按卡拆分），Bridge 转发信号并
提供对话框槽与直写路径槽，settings/CharStatsSyncSection.qml 为
设置页区块，SettingsPage 只做实例化。

测试分三层，均不联网、不启动 UI：
- Adapter 行为：用两个真实 SQLite 库跑通导出 → 导入合并、
  增量导出与水位、干跑零写盘、非法文件零写盘与失败信号；
- Bridge / QML 静态契约：信号、槽、接线、区块注册与页面实例化
  的名字与调用关系（与 Phase 5-part2 的 QML 入口测试同款做法，
  真实加载由 tests/ui_probe 冒烟覆盖）；
- ADR-135 存在且立项正确（恢复仍只走 CLI，属有意不做）。
  注：该排除已由 Phase 7-part3（ADR-137）以安全网版恢复入口取代，
  下面的“区块内不得出现 restore”断言随之改为新口径。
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
PAGE = REPO_ROOT / "src/qml/pages/SettingsPage.qml"
QMLDIR = REPO_ROOT / "src/qml/settings/qmldir"
BRIDGE = REPO_ROOT / "src/backend/presentation/bridge.py"
ADAPTER = REPO_ROOT / "src/backend/presentation/adapters/char_stats_adapter.py"


def _service(tmp_path: Path, name: str) -> CharStatsService:
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / name))
    return CharStatsService(repository=repo)


def _seed(service: CharStatsService) -> None:
    service.accumulate("的", 300.0, False)
    service.accumulate("的", 200.0, False)
    service.accumulate("是", 400.0, True)
    service.flush()


def _rows(service: CharStatsService) -> dict:
    service.flush()
    repo = service._repo  # type: ignore[attr-defined]
    return {stat.char: stat for stat in repo.get_all()}


def _capture(adapter: CharStatsAdapter) -> dict[str, list]:
    captured: dict[str, list] = {"exported": [], "imported": [], "failed": []}
    adapter.charStatsSyncExported.connect(captured["exported"].append)
    adapter.charStatsSyncImported.connect(captured["imported"].append)
    # ADR-461：失败信号按卡拆分，三卡失败信号都接到同一 failed 表，
    # 本文件的断言只关心“失败过 / 没失败过”，不区分卡。
    adapter.charStatsSyncExportFailed.connect(captured["failed"].append)
    adapter.charStatsSyncImportFailed.connect(captured["failed"].append)
    adapter.charStatsSyncRestoreFailed.connect(captured["failed"].append)
    return captured


class TestAdapterExportImport:
    def test_full_export_then_import_merges(self, tmp_path: Path):
        source = _service(tmp_path, "a.db")
        _seed(source)
        adapter = CharStatsAdapter(char_stats_service=source)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        out = tmp_path / "snapshot.json"

        adapter.exportSnapshot(str(out))
        assert captured["failed"] == []
        assert len(captured["exported"]) == 1
        assert captured["exported"][0]["kind"] == "full"
        assert captured["exported"][0]["entries"] == 2
        payload = json.loads(out.read_text(encoding="utf-8"))
        assert payload["schema_version"] == 1
        assert {entry["ch"] for entry in payload["entries"]} == {"的", "是"}

        target = _service(tmp_path, "b.db")
        target_adapter = CharStatsAdapter(char_stats_service=target)
        target_adapter._thread_pool = SyncThreadPool()
        target_captured = _capture(target_adapter)
        target_adapter.importSnapshot(str(out))
        assert target_captured["failed"] == []
        assert len(target_captured["imported"]) == 1
        report = target_captured["imported"][0]
        assert report["dry_run"] is False
        assert report["new"] == 2
        assert report["changed_chars"] == ["是", "的"]
        assert _rows(target)["的"].char_count == 2

        # 重复导入幂等：changed 归零，changed_chars 为空。
        target_adapter.importSnapshot(str(out))
        assert target_captured["imported"][1]["changed"] == 0
        assert target_captured["imported"][1]["changed_chars"] == []

    def test_delta_export_advances_watermark(self, tmp_path: Path):
        service = _service(tmp_path, "a.db")
        _seed(service)
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        delta = tmp_path / "delta.json"

        adapter.exportSnapshot(str(delta), delta=True)
        assert captured["exported"][0]["kind"] == "delta"
        assert captured["exported"][0]["entries"] == 2

        # 水位已推进：再次导出增量为空。
        adapter.exportSnapshot(str(tmp_path / "delta2.json"), delta=True)
        assert captured["exported"][1]["entries"] == 0

    def test_dry_run_import_writes_nothing(self, tmp_path: Path):
        source = _service(tmp_path, "a.db")
        _seed(source)
        out = tmp_path / "snapshot.json"
        _adapter = CharStatsAdapter(char_stats_service=source)
        _adapter._thread_pool = SyncThreadPool()
        _adapter.exportSnapshot(str(out))

        target = _service(tmp_path, "b.db")
        target.accumulate("的", 100.0, False)
        target.flush()
        before = _rows(target)["的"].char_count
        adapter = CharStatsAdapter(char_stats_service=target)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)

        adapter.importSnapshot(str(out), dry_run=True)
        assert len(captured["imported"]) == 1
        assert captured["imported"][0]["dry_run"] is True
        assert _rows(target)["的"].char_count == before

    def test_illegal_file_fails_without_writes(self, tmp_path: Path):
        target = _service(tmp_path, "b.db")
        adapter = CharStatsAdapter(char_stats_service=target)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        bad = tmp_path / "bad.json"
        bad.write_text("{not json", encoding="utf-8")

        adapter.importSnapshot(str(bad))
        assert len(captured["failed"]) == 1
        assert captured["imported"] == []
        assert _rows(target) == {}

        missing = tmp_path / "missing.json"
        adapter.importSnapshot(str(missing))
        assert len(captured["failed"]) == 2

    def test_no_service_emits_failed(self, tmp_path: Path):
        adapter = CharStatsAdapter(char_stats_service=None)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.exportSnapshot(str(tmp_path / "x.json"))
        adapter.importSnapshot(str(tmp_path / "x.json"))
        assert len(captured["failed"]) == 2
        assert captured["exported"] == [] and captured["imported"] == []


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
            "charStatsSyncExported",
            "charStatsSyncImported",
            "charStatsSyncExportFailed",
            "charStatsSyncImportFailed",
            "charStatsSyncRestoreFailed",
        ):
            assert f"{name} = Signal(dict)" in source or (
                f"{name} = Signal(str)" in source
            ), name
            assert f"self._char_stats_adapter.{name}.connect" in source, name
        for slot in (
            "def exportCharStatsSnapshot(",
            "def exportCharStatsSnapshotTo(",
            "def importCharStatsSnapshot(",
            "def importCharStatsSnapshotFrom(",
        ):
            assert slot in source, slot
        assert "self._char_stats_adapter.exportSnapshot(path, delta)" in source
        assert "self._char_stats_adapter.importSnapshot(path, dry_run)" in source

    def test_adapter_surface(self):
        source = _code(ADAPTER)
        assert "charStatsSyncExported = Signal(dict)" in source
        assert "charStatsSyncImported = Signal(dict)" in source
        assert "charStatsSyncExportFailed = Signal(str)" in source
        assert "charStatsSyncImportFailed = Signal(str)" in source
        assert "charStatsSyncRestoreFailed = Signal(str)" in source
        assert "def exportSnapshot(self, path: str, delta: bool = False)" in source
        assert "def importSnapshot(self, path: str, dry_run: bool = False)" in source


class TestQmlContract:
    def test_section_buttons_and_connections(self):
        assert SECTION.exists()
        source = _code(SECTION)
        assert "appBridge.exportCharStatsSnapshot(false)" in source
        assert "appBridge.exportCharStatsSnapshot(true)" in source
        assert "appBridge.importCharStatsSnapshot(true)" in source
        assert "appBridge.importCharStatsSnapshot(false)" in source
        assert "function onCharStatsSyncExported(data)" in source
        assert "function onCharStatsSyncImported(data)" in source
        assert "function onCharStatsSyncExportFailed(message)" in source
        assert "function onCharStatsSyncImportFailed(message)" in source
        assert "function onCharStatsSyncRestoreFailed(message)" in source
        # ADR-861：三卡各有状态行，共用 statusText 已退役
        assert "snapshotExportStatusText" in source
        assert "snapshotImportStatusText" in source
        assert "snapshotRestoreStatusText" in source
        # 恢复已进界面（Phase 7-part3，ADR-137 取代 ADR-135 的排除）：
        # 区块须有恢复卡与确认对话框，且确认路径恒带备份后缀。
        assert "restoreCharStatsSnapshot" in source
        assert "restoreConfirmDialog" in source
        assert ".before-restore.json" in source

    def test_section_registered_and_page_instantiates(self):
        assert "CharStatsSyncSection 254.0 CharStatsSyncSection.qml" in (
            QMLDIR.read_text(encoding="utf-8")
        )
        page = _code(PAGE)
        assert "CharStatsSyncSection {" in page

    def test_adr135_exists_and_scopes_restore_out(self):
        matches = sorted((REPO_ROOT / "docs" / "decisions").glob("135-*.md"))
        assert len(matches) == 1
        text = matches[0].read_text(encoding="utf-8")
        assert "Phase 7-part1" in text
        assert "CharStatsSyncSection" in text
        assert "恢复" in text and "CLI" in text
