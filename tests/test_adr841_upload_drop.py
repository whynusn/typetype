"""ADR-841：导入文本页拖放 .txt 导入。

此前导入本地文本只有「从文件导入」对话框一条路，全仓无
DropArea，拖文件到窗口毫无反应。本轮：UploadDropArea 覆盖
导入页（拖入描边+填充+文档图标，无提示文字），非 .txt 在
entered 阶段拒绝；桥接 loadDroppedTextFile 只认 file:// 的
.txt 并与对话框共用 _emit_text_file_preview 预览回流。
"""

from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def test_drop_area_component_contract():
    s = _read("src/qml/upload/UploadDropArea.qml")
    assert 'keys: ["text/uri-list", "text/plain"]' in s  # ADR-846 扩纯文本
    # 取 uri-list 编码原文，桥接 unquote 还原空格/# 等字符
    assert 'getDataAsString("text/uri-list")' in s
    assert "signal filesDropped(var urls, string kind)" in s  # ADR-844 批量列表
    # 非可认文件在 entered 拒绝（禁止光标），不进 dropped
    # （ADR-843 起可认 = .txt/.ttf/.otf）
    assert "drag.accepted = hit !== null" in s
    assert "visible: root.containsDrag" in s
    # 布局自己会说话：覆盖层无提示文字
    assert "Text {" not in s
    # ADR-844：qsTr 只许角标读屏名一处（数字是内容）
    assert s.count("qsTr") == 2  # ADR-856 角标读屏名字体/文本两形


def test_upload_page_wires_drop_area():
    # ADR-842：拖放区提升到窗口级（shell/MainDropImport），
    # 导入页不再自带 DropArea，避免双触发。
    s = _read("src/qml/pages/UploadTextPage.qml")
    assert "UploadDropArea {" not in s
    shell = _read("src/qml/shell/MainDropImport.qml")
    assert "UploadDropArea {" in shell
    assert "appBridge.loadDroppedTextFile(url)" in shell  # ADR-844
    qmldir = _read("src/qml/upload/qmldir")
    assert "UploadDropArea 254.0 UploadDropArea.qml" in qmldir


def _bridge_with_capture():
    from src.backend.presentation.bridge import Bridge

    bridge = Bridge.__new__(Bridge)
    captured = []
    bridge._emit_text_file_preview = captured.append
    return bridge, captured


def test_load_dropped_accepts_txt_urls():
    bridge, captured = _bridge_with_capture()
    assert bridge.loadDroppedTextFile("file:///tmp/hello%20world%23tag.txt")
    assert captured == ["/tmp/hello world#tag.txt"]
    assert bridge.loadDroppedTextFile("file:///tmp/B.TXT")
    assert captured[-1] == "/tmp/B.TXT"
    # Windows 盘符形式去掉前导斜杠
    assert bridge.loadDroppedTextFile("file:///C:/texts/a.txt")
    assert captured[-1] == "C:/texts/a.txt"


def test_load_dropped_rejects_without_signals():
    bridge, captured = _bridge_with_capture()
    for bad in (
        "",
        "file:///tmp/readme.pdf",  # ADR-847 起 .md 已扩认
        "https://example.com/x.txt",
        "file:///tmp/noext",
        None,
        123,
    ):
        assert bridge.loadDroppedTextFile(bad) is False
    assert captured == []


def test_emit_preview_shared_with_dialog(tmp_path):
    from src.backend.presentation.bridge import Bridge

    target = tmp_path / "a.txt"
    target.write_text("第一行\n第二行\n", encoding="utf-8")
    loaded, paths = [], []
    fake = SimpleNamespace(
        textFileLoaded=SimpleNamespace(emit=loaded.append),
        textFilePathLoaded=SimpleNamespace(emit=paths.append),
    )
    Bridge._emit_text_file_preview(fake, str(target))
    assert loaded == ["第一行\n第二行"]
    assert paths == [str(target)]
    # 读失败发空串对（页面弹导入失败，与对话框一致）
    Bridge._emit_text_file_preview(fake, str(tmp_path / "missing.txt"))
    assert loaded[-1] == "" and paths[-1] == ""


def test_dialog_and_drop_share_preview_path():
    s = _read("src/backend/presentation/bridge.py")
    assert s.count("self._emit_text_file_preview(") == 2
    assert "def loadDroppedTextFile" in s
