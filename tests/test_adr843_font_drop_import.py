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
    assert "signal groupsDropped(var groups)" in s  # ADR-857 分组
    assert r"/\.(ttf|otf|ttc)$/i" in s  # ADR-848 扩认 .ttc
    # ADR-844：kind 由首个可认文件定，同批字体全收
    assert 'fileKind = "font"' in s
    assert 'fileKind = "text"' in s
    # 图标随类型切换，覆盖层仍无提示文字
    assert '"ic_fluent_text_font_20_regular"' in s
    assert '"ic_fluent_document_text_20_regular"' in s
    # ADR-844：角标数字是内容；qsTr 只许出现在角标读屏名
    assert s.count("qsTr") == 4  # ADR-864 角标读屏名文本/字体/快照/仓库四形
    assert "将导入 %1 个字体" in s


def test_main_drop_import_dispatches_by_kind():
    s = _read("src/qml/shell/MainDropImport.qml")
    # 字体：先 push 设置页后调桥接，push 后核对 currentPage
    push = s.index("root.navigationView.push(settingsPage)")
    load = s.index("appBridge.loadDroppedFontFiles(urls)")  # ADR-844 批量槽
    assert push < load
    assert "settingsPage.toString()" in s
    assert 'Qt.resolvedUrl("../pages/SettingsPage.qml")' in s
    assert 'typeof appBridge.loadDroppedFontFiles !== "function"' in s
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
    # ADR-844：单槽并入批量槽，单文件仍走 addFont 单加文案
    bridge, captured = _bridge_with_font_capture()
    assert bridge.loadDroppedFontFiles(["file:///tmp/my%20font.ttf"]) == 1
    assert captured == ["/tmp/my font.ttf"]
    assert bridge.loadDroppedFontFiles(["file:///tmp/B.OTF"]) == 1
    assert captured[-1] == "/tmp/B.OTF"
    # Windows 盘符形式去掉前导斜杠
    assert bridge.loadDroppedFontFiles(["file:///C:/fonts/a.ttf"]) == 1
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
        assert bridge.loadDroppedFontFiles([bad]) == 0
    assert captured == []


def test_text_and_font_share_path_parser():
    s = _read("src/backend/presentation/bridge.py")
    assert "def _dropped_file_path" in s
    # ADR-847：文本扩认 .md/.markdown
    assert 'self._dropped_file_path(url, (".txt", ".md", ".markdown"))' in s
    assert 'self._dropped_file_path(url, (".ttf", ".otf", ".ttc"))' in s  # ADR-848
    # 字体对话框过滤器与拖放口径一致
    assert (
        '"字体文件 (*.ttf *.otf *.ttc *.ttf.gz *.otf.gz *.ttc.gz *.ttf.bz2 *.otf.bz2 *.ttc.bz2 *.ttf.xz *.otf.xz *.ttc.xz *.ttf.Z *.otf.Z *.ttc.Z *.ttf.lzma *.otf.lzma *.ttc.lzma *.zip *.tar *.tar.gz *.tgz *.tar.bz2 *.tbz2 *.tbz *.tar.xz *.txz *.tar.Z *.taz *.tar.lzma *.zipx *.jar *.war *.ear *.aar *.apk *.ipa *.whl *.egg *.nupkg *.vsix *.xpi *.crx *.oxt *.appx *.msix *.alfredworkflow *.box *.crate *.deb *.rpm *.iso *.cab *.pkg *.xar *.7z *.ar *.a *.cpio *.cpio.gz *.cpio.bz2 *.cpio.xz *.cpio.Z *.cpio.lzma)"'
        in s
    )  # ADR-848
