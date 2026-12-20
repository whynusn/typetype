"""ADR-862：文本/快照导入文件对话框多选，与拖放/粘贴/命令行同口径。

盘点：拖放/粘贴/命令行/转发已多文件（文本队列 ADR-856 至多
20、快照批量 ADR-860 至多 20、字体对话框 ADR-844 已多选），
唯独文本导入对话框与快照导入对话框仍单选——在文件管理器里
框选多份想一次导入，对话框里只能一份一份来。改：两对话框
ExistingFiles 多选、封顶 20；只选一份走原单份路（预览回流/
状态行文案逐字不变），多选文本进导入队列、快照走批量
预览/合并。恢复/按日恢复（整表/区间替换）、字提示（单方案
替换）保持单选。
"""

from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge

ROOT = Path(__file__).resolve().parents[1]
BRIDGE = ROOT / "src/backend/presentation/bridge.py"


def _build_bridge():
    bridge = Bridge.__new__(Bridge)
    QObject.__init__(bridge)
    bridge._char_stats_adapter = MagicMock()
    return bridge


class _FakeFileDialog:
    exec_value = True
    files_value: list[str] = []
    modes: list[object] = []

    class FileMode:
        ExistingFile = 0
        ExistingFiles = 1

    def setFileMode(self, mode):
        _FakeFileDialog.modes.append(mode)

    def setNameFilter(self, name_filter):
        pass

    def setWindowTitle(self, title):
        pass

    def exec(self):
        return _FakeFileDialog.exec_value

    def selectedFiles(self):
        return list(_FakeFileDialog.files_value)


@pytest.fixture(autouse=True)
def _fake_dialog(monkeypatch):
    _FakeFileDialog.exec_value = True
    _FakeFileDialog.files_value = []
    _FakeFileDialog.modes = []
    monkeypatch.setattr("PySide6.QtWidgets.QFileDialog", _FakeFileDialog)
    yield


def _capture(bridge, signal_name):
    emitted = []
    getattr(bridge, signal_name).connect(lambda v: emitted.append(v))
    return emitted


# ---- 文本对话框 ----


def test_text_dialog_multi_select_enters_import_queue(tmp_path):
    files = []
    for name in ("a.txt", "b.md", "c.markdown"):
        p = tmp_path / name
        p.write_text("正文\n", encoding="utf-8")
        files.append(str(p))
    _FakeFileDialog.files_value = files
    bridge = _build_bridge()
    requested = _capture(bridge, "openTextFilesRequested")
    loaded = _capture(bridge, "textFileLoaded")

    bridge.openTextFileDialog()

    assert _FakeFileDialog.modes == [_FakeFileDialog.FileMode.ExistingFiles]
    assert loaded == []  # 多选不直发单份预览，进队列逐个预览
    assert len(requested) == 1
    assert requested[0] == [Path(f).resolve().as_uri() for f in files]


def test_text_dialog_multi_select_caps_at_20(tmp_path):
    files = []
    for i in range(25):
        p = tmp_path / f"t{i}.txt"
        p.write_text("x\n", encoding="utf-8")
        files.append(str(p))
    _FakeFileDialog.files_value = files
    bridge = _build_bridge()
    requested = _capture(bridge, "openTextFilesRequested")

    bridge.openTextFileDialog()

    assert len(requested[0]) == 20
    assert requested[0][0] == Path(files[0]).resolve().as_uri()
    assert requested[0][-1] == Path(files[19]).resolve().as_uri()


def test_text_dialog_single_select_keeps_preview_flow(tmp_path):
    target = tmp_path / "only.txt"
    target.write_text("第一行\n第二行\n", encoding="utf-8")
    _FakeFileDialog.files_value = [str(target)]
    bridge = _build_bridge()
    requested = _capture(bridge, "openTextFilesRequested")
    loaded = _capture(bridge, "textFileLoaded")
    path_loaded = _capture(bridge, "textFilePathLoaded")

    bridge.openTextFileDialog()

    assert requested == []
    assert loaded == ["第一行\n第二行"]
    # 产品回流路径走 file_url_to_path 正斜杠口径，Windows 上与
    # str(target) 反斜杠不同形（ADR-893）
    assert path_loaded == [target.as_posix()]


def test_text_dialog_cancelled_no_dispatch():
    _FakeFileDialog.exec_value = False
    _FakeFileDialog.files_value = ["/tmp/a.txt", "/tmp/b.txt"]
    bridge = _build_bridge()
    requested = _capture(bridge, "openTextFilesRequested")
    loaded = _capture(bridge, "textFileLoaded")

    bridge.openTextFileDialog()

    assert requested == []
    assert loaded == []


# ---- 快照导入对话框 ----


def test_snapshot_dialog_multi_select_batch_preview():
    _FakeFileDialog.files_value = ["/tmp/a.json", "/tmp/b.json"]
    bridge = _build_bridge()

    assert bridge.importCharStatsSnapshot(True) is True

    assert _FakeFileDialog.modes == [_FakeFileDialog.FileMode.ExistingFiles]
    # 对话框路径经 absolute+as_uri 规范化：Windows 上 /tmp/a.json
    # 变 D:/tmp/a.json，期望同口径构造（ADR-893）
    bridge._char_stats_adapter.importSnapshots.assert_called_once_with(
        [Path(f).absolute().as_posix() for f in ("/tmp/a.json", "/tmp/b.json")], True
    )
    bridge._char_stats_adapter.importSnapshot.assert_not_called()


def test_snapshot_dialog_multi_select_batch_merge_caps_at_20():
    files = [f"/tmp/s{i}.json" for i in range(25)]
    _FakeFileDialog.files_value = files
    bridge = _build_bridge()

    assert bridge.importCharStatsSnapshot(False) is True

    bridge._char_stats_adapter.importSnapshots.assert_called_once_with(
        [Path(f).absolute().as_posix() for f in files[:20]], False
    )


def test_snapshot_dialog_single_select_keeps_single_flow():
    _FakeFileDialog.files_value = ["/tmp/only.json"]
    bridge = _build_bridge()

    assert bridge.importCharStatsSnapshot(True) is True

    bridge._char_stats_adapter.importSnapshot.assert_called_once_with(
        Path("/tmp/only.json").absolute().as_posix(), True
    )
    bridge._char_stats_adapter.importSnapshots.assert_not_called()


def test_snapshot_dialog_cancelled_no_dispatch():
    _FakeFileDialog.exec_value = False
    _FakeFileDialog.files_value = ["/tmp/a.json", "/tmp/b.json"]
    bridge = _build_bridge()

    assert bridge.importCharStatsSnapshot(False) is False

    bridge._char_stats_adapter.importSnapshot.assert_not_called()
    bridge._char_stats_adapter.importSnapshots.assert_not_called()


# ---- 替换语义对话框保持单选（静态契约）----


def test_replace_semantics_dialogs_stay_single_select():
    code = BRIDGE.read_text(encoding="utf-8")
    for func in (
        "def restoreCharStatsSnapshot(",
        "def restoreCharStatsDailyDetail(",
        "def openZitiFileDialog(",
    ):
        seg = code[code.index(func) :]
        seg = seg[: seg.index("\n    @Slot", 10)]
        assert "ExistingFile)" in seg, func
        assert "ExistingFiles" not in seg, func
