"""ADR-844：多字体导入（拖放批量 + 对话框多选，汇总回报）。

此前拖入多个字体只导入第一个、其余静默丢弃，字体对话框
也只能单选。字体是库条目、彼此独立，本轮同批全部入库；
文本是单文档预览确认流，保持只取第一个。逐个 addFont
会让后成功抹掉先失败的错误行，故批量走
FontAdapter.addFonts 一次汇总 fontAdded。
"""

from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def test_drop_area_collects_all_fonts_with_count_badge():
    s = _read("src/qml/upload/UploadDropArea.qml")
    assert "signal filesDropped(var urls, string kind)" in s
    assert "function _droppableFiles(drag)" in s
    # 同批字体全部收；ADR-856 起文本同批全收进队列
    assert 'kind === "font" || kind === "text"' in s
    # 角标：>1 才出现，数字即内容
    assert "InfoBadge {" in s
    assert "visible: root._dragCount > 1" in s
    assert "count: root._dragCount" in s
    assert "root._dragCount = hit ? hit.urls.length : 0" in s


def test_main_drop_import_routes_batch_to_bridge():
    s = _read("src/qml/shell/MainDropImport.qml")
    assert "onFilesDropped: function(urls, kind)" in s
    assert s.index("root.navigationView.push(settingsPage)") < s.index(
        "appBridge.loadDroppedFontFiles(urls)"
    )
    assert "appBridge.loadDroppedTextFile(url)" in s


def test_font_dialog_multi_select():
    s = _read("src/backend/presentation/bridge.py")
    assert "dialog.setFileMode(QFileDialog.FileMode.ExistingFiles)" in s
    assert "self._font_adapter.addFonts(files)" in s


class _Gateway:
    def __init__(self, fail=()):
        self.added = []
        self.fail = set(fail)

    def add_font(self, path):
        if path in self.fail:
            raise FileExistsError(f"字体文件已存在: {Path(path).name}")
        self.added.append(path)
        return SimpleNamespace(name=Path(path).stem)

    def list_fonts(self):
        return []


def _adapter(fail=()):
    from src.backend.presentation.adapters.font_adapter import FontAdapter

    gateway = _Gateway(fail)
    adapter = FontAdapter(gateway=gateway)
    events = []
    adapter.fontAdded.connect(lambda ok, msg: events.append((ok, msg)))
    loaded = []
    adapter.fontsLoaded.connect(loaded.append)
    return adapter, gateway, events, loaded


def test_add_fonts_all_success_single_summary():
    adapter, gateway, events, loaded = _adapter()
    adapter.addFonts(["/f/a.ttf", "/f/b.otf", "/f/c.ttf"])
    assert gateway.added == ["/f/a.ttf", "/f/b.otf", "/f/c.ttf"]
    assert events == [(True, "已添加 3 个字体")]
    assert len(loaded) == 1  # 只刷新一次


def test_add_fonts_partial_failure_not_masked_by_later_success():
    adapter, gateway, events, loaded = _adapter(fail={"/f/b.ttf"})
    adapter.addFonts(["/f/b.ttf", "/f/a.ttf"])
    assert gateway.added == ["/f/a.ttf"]
    assert len(events) == 1
    ok, msg = events[0]
    assert ok is False
    assert "已添加 1 个，1 个失败" in msg
    assert "b.ttf" in msg
    assert len(loaded) == 1


def test_add_fonts_dedupes_and_counts_invalid():
    adapter, gateway, events, _loaded = _adapter()
    adapter.addFonts(["/f/a.ttf", "/f/a.ttf", "", None, 123])
    assert gateway.added == ["/f/a.ttf"]
    ok, msg = events[0]
    assert ok is False
    assert "已添加 1 个，3 个失败" in msg


def test_add_fonts_cap_overflow_counted_not_dropped():
    adapter, gateway, events, _loaded = _adapter()
    adapter.addFonts([f"/f/f{i}.ttf" for i in range(105)])
    assert len(gateway.added) == 100
    ok, msg = events[0]
    assert ok is False
    assert "另有 5 个超出单次上限 100" in msg


def test_add_fonts_non_list_rejected():
    adapter, gateway, events, _loaded = _adapter()
    adapter.addFonts("/f/a.ttf")
    assert gateway.added == []
    assert events == [(False, "字体路径无效")]


def _bridge():
    from src.backend.presentation.bridge import Bridge

    bridge = Bridge.__new__(Bridge)
    bridge._font_adapter = SimpleNamespace(
        batches=[], addFonts=lambda paths: bridge._font_adapter.batches.append(paths)
    )
    bridge.singles = []
    bridge.addFont = bridge.singles.append
    return bridge


def test_load_dropped_font_files_batch_and_filter():
    bridge = _bridge()
    n = bridge.loadDroppedFontFiles(
        [
            "file:///tmp/a%20one.ttf",
            "file:///tmp/readme.txt",
            "https://example.com/x.ttf",
            "file:///tmp/B.OTF",
        ]
    )
    assert n == 2
    assert bridge._font_adapter.batches == [["/tmp/a one.ttf", "/tmp/B.OTF"]]
    assert bridge.singles == []


def test_load_dropped_font_files_single_keeps_single_path():
    bridge = _bridge()
    assert bridge.loadDroppedFontFiles(["file:///tmp/only.ttf"]) == 1
    assert bridge.singles == ["/tmp/only.ttf"]
    assert bridge._font_adapter.batches == []


def test_load_dropped_font_files_none_recognized_no_signal():
    bridge = _bridge()
    assert bridge.loadDroppedFontFiles(["file:///tmp/x.txt", ""]) == 0
    assert bridge.loadDroppedFontFiles("file:///tmp/a.ttf") == 0
    assert bridge.loadDroppedFontFiles(None) == 0
    assert bridge.singles == []
    assert bridge._font_adapter.batches == []
