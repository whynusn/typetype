"""ADR-845：快照 .json 拖放预览 + 预览记住文件供合并直达。

此前快照导入只有对话框三条路（预览/合并/恢复），.json 拖到
窗口被 entered 拒绝。合并与恢复都是写操作，拖放只做干跑
预览（零写盘）；预览记住文件，「导入合并」优先合并它，
不必再开对话框重选同一文件。
"""

from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def test_drop_area_recognizes_snapshot_json():
    s = _read("src/qml/upload/UploadDropArea.qml")
    assert "else if (/\\.json$/i.test(url))" in s
    assert 'fileKind = "snapshot";' in s
    # 图标随类型切换：快照用导入卡同款下载图标
    assert '"ic_fluent_arrow_download_20_regular"' in s
    # 批量角标仍只属字体（快照单文件预览，urls 只收第一个）
    # ADR-856：同批字体/文本全收，快照仍只取第一个
    assert 'kind === "font" || kind === "text"' in s


def test_main_drop_import_routes_snapshot_to_settings_first():
    s = _read("src/qml/shell/MainDropImport.qml")
    assert 'if (kind === "snapshot") {' in s
    assert s.index("root.navigationView.push(snapshotSettingsPage)") < s.index(
        "appBridge.loadDroppedSnapshotFile(urls[0])"
    )
    # push 后核对 currentPage 才调桥接（与文本/字体同口径）
    assert "currentPage !== snapshotSettingsPage.toString()" in s


def test_section_remembers_previewed_snapshot_for_merge():
    s = _read("src/qml/settings/CharStatsSyncSection.qml")
    assert 'property string pendingSnapshotImportPath: ""' in s
    # 合并优先直达预览文件，无预览仍走对话框
    assert (
        "appBridge.importCharStatsSnapshotFrom(root.pendingSnapshotImportPath, false)"
        in s
    )
    assert "dispatched = appBridge.importCharStatsSnapshot(false)" in s
    # 预览记住、合并成功清；拖放预览 busy 由 started 信号置
    assert "root.pendingSnapshotImportPath = snapshotPath" in s
    assert "function onCharStatsSyncDropPreviewStarted()" in s


def _bridge(adapter=None):
    from src.backend.presentation.bridge import Bridge

    bridge = Bridge.__new__(Bridge)
    from PySide6.QtCore import QObject

    QObject.__init__(bridge)
    bridge._char_stats_adapter = adapter
    calls = []
    bridge.importCharStatsSnapshotFrom = lambda p, d=False: calls.append((p, d))
    started = []
    bridge.charStatsSyncDropPreviewStarted.connect(lambda: started.append(True))
    return bridge, calls, started


def test_bridge_drop_snapshot_previews_dry_run_only():
    bridge, calls, started = _bridge()
    assert bridge.loadDroppedSnapshotFile("file:///tmp/snap%20a.JSON") is True
    assert calls == [("/tmp/snap a.JSON", True)]  # 干跑，零写盘
    assert started == [True]


def test_bridge_drop_snapshot_rejects_non_json_silently():
    bridge, calls, started = _bridge()
    for url in ("file:///tmp/a.txt", "https://x/a.json", "", None, 42):
        assert bridge.loadDroppedSnapshotFile(url) is False
    assert calls == [] and started == []


def test_bridge_drop_snapshot_skips_while_import_in_flight():
    adapter = SimpleNamespace(snapshot_import_in_flight=True)
    bridge, calls, started = _bridge(adapter)
    assert bridge.loadDroppedSnapshotFile("file:///tmp/a.json") is False
    assert calls == [] and started == []  # 不误清在飞操作的 busy


def test_adapter_reports_snapshot_import_in_flight():
    from src.backend.presentation.adapters.char_stats_adapter import CharStatsAdapter

    adapter = CharStatsAdapter.__new__(CharStatsAdapter)
    from PySide6.QtCore import QObject

    QObject.__init__(adapter)
    adapter._inflight_methods = set()
    assert adapter.snapshot_import_in_flight is False
    adapter._inflight_methods = {"importSnapshot"}
    assert adapter.snapshot_import_in_flight is True
    adapter._inflight_methods = {"exportSnapshot"}
    assert adapter.snapshot_import_in_flight is False
