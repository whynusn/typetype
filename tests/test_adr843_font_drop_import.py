"""ADR-843：全窗口拖放字体导入（.ttf/.otf）。

此前字体导入只有设置页字体管理对话框的「添加字体」一条路，
把 .ttf/.otf 拖到窗口上被 entered 拒绝（禁止光标）。本轮：
UploadDropArea 扩认字体（图标随类型切换、混合拖入取第一个
可认文件），MainDropImport 按 kind 分发——字体先 push 设置
页（fontAdded 由外观区承接）再调桥接 loadDroppedFontFile
走 addFont；文本路径逐字不变。桥接两槽共用 _dropped_file_path
解析。
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def test_drop_area_recognizes_font_and_switches_icon():
    s = _read("src/qml/upload/UploadDropArea.qml")
    assert "signal fileDropped(string url, string kind)" in s
    assert r"/\.(ttf|otf)$/i" in s
    assert 'kind: "font"' in s
    assert 'kind: "text"' in s
    # 图标随类型切换，覆盖层仍无提示文字
    assert '"ic_fluent_text_font_20_regular"' in s
    assert '"ic_fluent_document_text_20_regular"' in s
    assert "Text {" not in s
    assert "qsTr" not in s


def test_main_drop_import_dispatches_by_kind():
    s = _read("src/qml/shell/MainDropImport.qml")
    # 字体：先 push 设置页后调桥接，push 后核对 currentPage
    push = s.index("root.navigationView.push(settingsPage)")
    load = s.index("appBridge.loadDroppedFontFile(url)")
    assert push < load
    assert "root.navigationView.currentPage !== settingsPage.toString()" in s
    assert 'Qt.resolvedUrl("../pages/SettingsPage.qml")' in s
    assert 'typeof appBridge.loadDroppedFontFile !== "function"' in s
    # 文本路径不变：先 push 导入页后回流
    assert s.index("root.navigationView.push(uploadPage)") < s.index(
        "appBridge.loadDroppedTextFile(url)"
    )
    assert "qsTr" not in s


def _bridge_with_font_capture():
    from src.backend.presentation.bridge import Bridge

    bridge = Bridge.__new__(Bridge)
    captured = []
    bridge.addFont = captured.append
    return bridge, captured


def test_load_dropped_font_accepts_ttf_otf_urls():
    bridge, captured = _bridge_with_font_capture()
    assert bridge.loadDroppedFontFile("file:///tmp/my%20font.ttf")
    assert captured == ["/tmp/my font.ttf"]
    assert bridge.loadDroppedFontFile("file:///tmp/B.OTF")
    assert captured[-1] == "/tmp/B.OTF"
    # Windows 盘符形式去掉前导斜杠
    assert bridge.loadDroppedFontFile("file:///C:/fonts/a.ttf")
    assert captured[-1] == "C:/fonts/a.ttf"


def test_load_dropped_font_rejects_without_signals():
    bridge, captured = _bridge_with_font_capture()
    for bad in (
        "",
        "file:///tmp/readme.txt",
        "file:///tmp/font.woff2",
        "https://example.com/x.ttf",
        "file:///tmp/noext",
        None,
        123,
    ):
        assert bridge.loadDroppedFontFile(bad) is False
    assert captured == []


def test_text_and_font_share_path_parser():
    s = _read("src/backend/presentation/bridge.py")
    assert "def _dropped_file_path" in s
    assert 'self._dropped_file_path(url, (".txt",))' in s
    assert 'self._dropped_file_path(url, (".ttf", ".otf"))' in s
    # 字体对话框过滤器与拖放口径一致
    assert '"字体文件 (*.ttf *.otf)"' in s
