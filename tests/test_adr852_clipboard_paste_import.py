"""全窗口 Ctrl+V 粘贴文件导入（ADR-852）。

拖放（ADR-841–848）与粘贴文本文件（ADR-849）之后剩的对称
缺口：文件管理器复制字体/快照后 Ctrl+V，跟打页只明说拒绝、
其他页毫无反应。本轮任意页粘贴可认文件按拖放同路分发：
后端只分类（与 UploadDropArea 同口径），桥接在载文入口把
字体/快照分流发信号，MainPasteImport 窗口级 Shortcut +
焦点守卫（可编辑项聚焦时原生粘贴不被劫持）承接路由。
"""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

from src.backend.application.usecases.load_text_usecase import LoadTextUseCase

ROOT = Path(__file__).resolve().parents[1]


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


class FakeClipboard:
    def __init__(self, text="", urls=None):
        self._text = text
        self._urls = urls

    def text(self):
        return self._text

    def urls(self):
        return self._urls


def _classify(urls):
    usecase = LoadTextUseCase(
        text_gateway=None, clipboard_reader=FakeClipboard(urls=urls)
    )
    return usecase.clipboard_import_files()


def test_classify_font_batch_collects_all_fonts():
    kind, urls = _classify(
        [
            "file:///tmp/a.ttf",
            "file:///tmp/readme.txt",
            "file:///tmp/B.OTF",
            "file:///tmp/c.ttc",
        ]
    )
    assert kind == "font"
    assert urls == ["file:///tmp/a.ttf", "file:///tmp/B.OTF", "file:///tmp/c.ttc"]


def test_classify_first_recognizable_decides_kind():
    # 旧口径只回首组（ADR-857 全部分组见 adr857 测试）：
    # 文本在前首组是文本。
    kind, urls = _classify(
        ["file:///tmp/x.png", "file:///tmp/a.md", "file:///tmp/b.ttf"]
    )
    assert (kind, urls) == ("text", ["file:///tmp/a.md"])
    kind, urls = _classify(["file:///tmp/snap.JSON", "file:///tmp/other.json"])
    # ADR-860：快照首组同批全收（至多 20），不再只取第一个
    assert (kind, urls) == (
        "snapshot",
        ["file:///tmp/snap.JSON", "file:///tmp/other.json"],
    )


def test_classify_unrecognized_and_non_file_empty():
    assert _classify(["file:///tmp/x.png", "https://example.com/a.ttf"]) == ("", [])
    assert _classify([]) == ("", [])
    assert _classify(None) == ("", [])
    assert _classify("file:///tmp/a.ttf") == ("", [])


def test_classify_suffix_sets_match_drop_area():
    # 三处扩展名口径一致：用例分类 / UploadDropArea / 桥接拖放。
    drop = _read("src/qml/upload/UploadDropArea.qml")
    assert r"\.(txt|md|markdown)$" in drop
    assert r"\.(ttf|otf|ttc)$" in drop
    assert r"\.json$" in drop
    bridge = _read("src/backend/presentation/bridge.py")
    assert '(".txt", ".md", ".markdown")' in bridge
    assert '(".ttf", ".otf", ".ttc")' in bridge
    assert '(".json",)' in bridge


def _bridge(classify_result):
    from src.backend.presentation.bridge import Bridge

    bridge = Bridge.__new__(Bridge)
    # QObject 未初始化时信号不可用，裸实例以记录器替信号。
    bridge.clipboardImportRequested = SimpleNamespace(
        emitted=[],
        emit=lambda k, u: bridge.clipboardImportRequested.emitted.append((k, u)),
    )
    bridge._text_adapter = SimpleNamespace(
        clipboard_import_files=lambda: classify_result,
        loadTextFromClipboard=MagicMock(),
    )
    bridge._load_clipboard_like_text = MagicMock()
    return bridge


def test_bridge_slot_returns_classification_map():
    bridge = _bridge(("font", ["file:///tmp/a.ttf"]))
    assert bridge.clipboardImportFiles() == {
        "kind": "font",
        "urls": ["file:///tmp/a.ttf"],
        "groups": [{"kind": "font", "urls": ["file:///tmp/a.ttf"]}],
    }


def test_bridge_load_clipboard_diverts_font_and_snapshot():
    for kind in ("font", "snapshot"):
        urls = [f"file:///tmp/x.{'ttf' if kind == 'font' else 'json'}"]
        bridge = _bridge((kind, urls))
        bridge.loadTextFromClipboard()
        assert bridge.clipboardImportRequested.emitted == [(kind, urls)]
        bridge._load_clipboard_like_text.assert_not_called()


def test_bridge_load_clipboard_text_and_plain_unchanged():
    for result in (("text", ["file:///tmp/a.txt"]), ("", [])):
        bridge = _bridge(result)
        bridge.loadTextFromClipboard()
        assert bridge.clipboardImportRequested.emitted == []
        bridge._load_clipboard_like_text.assert_called_once_with(
            bridge._text_adapter.loadTextFromClipboard
        )


def test_bridge_poisoned_classification_falls_through():
    for result in (
        None,
        "font",
        ("font",),
        ("bogus", ["file:///tmp/a.ttf"]),
        ("font", []),
        ("font", [123, ""]),
        MagicMock(),
    ):
        bridge = _bridge(result)
        assert bridge.clipboardImportFiles() == {"kind": "", "urls": [], "groups": []}
        bridge.loadTextFromClipboard()
        assert bridge.clipboardImportRequested.emitted == []
        bridge._load_clipboard_like_text.assert_called_once()


def test_qml_paste_import_wiring_and_focus_guard():
    s = _read("src/qml/shell/MainPasteImport.qml")
    assert 'sequence: "Ctrl+V"' in s
    assert 'sequence: "Meta+V"' in s
    assert "context: Qt.WindowShortcut" in s
    # 可编辑项聚焦时禁用，原生粘贴归输入框
    assert "enabled: !root._editableFocus()" in s
    assert 'typeof item.paste === "function"' in s
    assert "item.readOnly !== true" in s
    # 路由复用拖放分发，不另写一份
    assert "root.dropImport.routeFiles(urls, kind)" in s
    assert "function onClipboardImportRequested(kind, urls)" in s
    assert "appBridge.clipboardImportFiles()" in s
    # 跟打页仍走载文路（ADR-849 不变）
    assert "appBridge.loadTextFromClipboard()" in s

    main = _read("src/qml/Main.qml")
    assert "MainPasteImport {" in main
    assert "dropImport: mainDropImport" in main
    qmldir = _read("src/qml/shell/qmldir")
    assert "MainPasteImport 254.0 MainPasteImport.qml" in qmldir

    drop = _read("src/qml/shell/MainDropImport.qml")
    assert "function routeFiles(urls, kind)" in drop
    assert "root.routeGroups(groups);" in drop  # ADR-857
