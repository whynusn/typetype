"""ADR-846：拖入纯文本载文（与 Ctrl+V 剪贴板载文同路）。

此前拖放只认文件（.txt/字体/.json），从浏览器/编辑器选中
文字拖到窗口被 entered 拒绝，只能先复制再 Ctrl+V。纯文本
拖入走剪贴板载文同一条路：发文标记解析、段号、不可打
字符剥离、不参与排行榜，来源标签记「拖放」。带 uri-list
的拖拽（链接/图片）不回落纯文本，地址不当正文。
"""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parents[1]


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def test_drop_area_recognizes_plain_text_but_not_links():
    s = _read("src/qml/upload/UploadDropArea.qml")
    assert 'keys: ["text/uri-list", "text/plain"]' in s
    assert "signal textDropped(string text)" in s
    # 文件优先；带 uri-list（链接/图片/不可认文件）不回落纯文本
    # （ADR-853 起仓库订阅链接例外认 repo，其余链接仍拒绝）
    assert s.index("root._droppableFiles(drag)") < s.index("drag.hasText")
    assert "if (drag.hasUrls) {" in s
    assert "root._repoUrl(lines[i].trim())" in s
    # 空白纯文本 entered 就拒绝
    assert 'text.trim() === ""' in s
    assert 'kind: "plain"' in s
    # 图标随类型切换：纯文本用剪贴板图标（与 Ctrl+V 同路）
    assert '"ic_fluent_clipboard_20_regular"' in s


def test_main_drop_import_routes_plain_text_to_typing_first():
    s = _read("src/qml/shell/MainDropImport.qml")
    assert "onTextDropped: function(text) {" in s
    assert s.index("root.navigationView.push(typingPage)") < s.index(
        "appBridge.loadDroppedText(text)"
    )
    assert "currentPage !== typingPage.toString()" in s


def _usecase():
    from src.backend.application.usecases.load_text_usecase import LoadTextUseCase

    return LoadTextUseCase.__new__(LoadTextUseCase)


def test_usecase_dropped_text_shares_clipboard_extraction():
    uc = _usecase()
    raw = "标题行\n正文内容\n-----第3段-----"
    result = uc.load_from_dropped_text(raw)
    assert result.success is True
    assert result.source_label == "拖放"
    assert result.text_id is None  # 不参与排行榜，与剪贴板一致
    assert result.segment_no == "3"
    assert "正文内容" in result.text


def test_usecase_dropped_text_rejects_empty():
    uc = _usecase()
    for raw in ("", None, 42):
        result = uc.load_from_dropped_text(raw)
        assert result.success is False
        assert result.error_message == "拖入的文本为空"


def _bridge():
    from PySide6.QtCore import QObject

    from src.backend.presentation.bridge import Bridge

    bridge = Bridge.__new__(Bridge)
    QObject.__init__(bridge)
    bridge._typing_adapter = MagicMock()
    bridge._typing_adapter.is_slice_mode.return_value = False
    bridge._coordinator = SimpleNamespace(
        invalidate_request=MagicMock(), pending_standard_source_key="x"
    )
    bridge._text_adapter = MagicMock()
    bridge._clear_wenlai_active = MagicMock()
    bridge._clear_local_article_active = MagicMock()
    bridge._clear_trainer_active = MagicMock()
    return bridge


def test_bridge_load_dropped_text_uses_clipboard_sequence():
    bridge = _bridge()
    assert bridge.loadDroppedText("要打的文字") is True
    bridge._text_adapter.loadTextFromDroppedText.assert_called_once_with("要打的文字")
    bridge._typing_adapter.setup_clipboard_session.assert_called_once_with()
    assert bridge._coordinator.pending_standard_source_key == ""


def test_bridge_load_dropped_text_rejects_blank_silently():
    bridge = _bridge()
    for text in ("", "   \n\t", None, 42):
        assert bridge.loadDroppedText(text) is False
    # 误拖不动当前会话：零调用
    bridge._text_adapter.loadTextFromDroppedText.assert_not_called()
    bridge._typing_adapter.setup_clipboard_session.assert_not_called()
    bridge._coordinator.invalidate_request.assert_not_called()
