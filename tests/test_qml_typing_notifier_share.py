"""跟打页通知与发文格式子系统组件化接口测试（Phase 4-part5）。

无需 Qt 的静态接口交叉检查：TypingNotifier / TypingShareFormatter
两个组件的声明接口，必须与 TypingPage.qml 的实例与调用一一对应；
组件不得直引 appBridge / upperPane / toolLine（接口契约：通知参数与
发文输入一律由调用方供给，见 ADR-072/073/074/075 惯例）。

注意：这只是接口契约测试，不能替代冒烟/真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
TYPING_DIR = REPO_ROOT / "src/qml/typing"
PAGE = REPO_ROOT / "src/qml/pages/TypingPage.qml"
NOTIFIER = TYPING_DIR / "TypingNotifier.qml"
FORMATTER = TYPING_DIR / "TypingShareFormatter.qml"
QMLDIR = TYPING_DIR / "qmldir"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code_lines(source: str) -> list[str]:
    return [line for line in source.splitlines() if not line.strip().startswith("//")]


def test_components_and_qmldir_registration_exist():
    assert NOTIFIER.is_file(), "missing TypingNotifier.qml"
    assert FORMATTER.is_file(), "missing TypingShareFormatter.qml"
    qmldir = _read(QMLDIR)
    assert re.search(r"^TypingNotifier 254\.0 TypingNotifier\.qml$", qmldir, re.M)
    assert re.search(
        r"^TypingShareFormatter 254\.0 TypingShareFormatter\.qml$", qmldir, re.M
    )


def test_notifier_declares_expected_interface():
    source = _read(NOTIFIER)
    assert "function notifyError(title, message)" in source
    assert "function notifySuccess(message, duration)" in source
    # 原 _notifyError / _notifySuccess 行为逐字保留（qmlformat 后的换行形态）
    assert "Severity.Error, title, message, -1, {" in source
    assert "showCopy: true" in source
    assert 'Severity.Success, "", message, duration' in source
    assert "Window.window.appNotificationManager" in source
    # 通知组件不碰业务对象，只做展示
    code = "\n".join(_code_lines(source))
    assert "appBridge" not in code
    assert "upperPane" not in code
    assert "toolLine" not in code


def test_formatter_declares_expected_interface_and_keeps_all_branches():
    source = _read(FORMATTER)
    assert (
        "function buildSendText(title, text, sliceMode, isWenlaiActive, "
        "sliceIndex, totalSliceCount, wenlaiSegmentLabel, textId)" in source
    )
    # 标题回退与分片后缀去重、段号三路判定、段/字数元信息、首行与段尾格式
    assert 'var displayTitle = title || qsTr("未命名文本");' in source
    assert "displayTitle.replace(/ \\d+\\/\\d+(?:（乱序）)?$/, '');" in source
    assert "if (sliceMode && totalSliceCount > 0)" in source
    assert "else if (isWenlaiActive && wenlaiSegmentLabel)" in source
    assert "else if (textId && textId > 0)" in source
    assert 'metaParts.push(qsTr("段 %1/%2").arg(seg).arg(segTotal));' in source
    assert 'metaParts.push(qsTr("段 %1").arg(seg));' in source
    assert 'metaParts.push(qsTr("%1字").arg(charCount));' in source
    assert 'var firstLine = displayTitle + " [" + metaParts.join(" ") + "]";' in source
    assert 'var footer = "-----第" + seg + "段-TypeType";' in source
    assert 'return firstLine + "\\n" + text + "\\n" + footer;' in source
    # 纯函数组件：不得直引业务对象
    code = "\n".join(_code_lines(source))
    assert "appBridge" not in code
    assert "upperPane" not in code
    assert "copyToClipboard" not in code


def test_page_instances_both_components():
    page = _read(PAGE)
    notifier = re.search(r"TypingNotifier \{(.*?)\n    \}", page, re.S)
    assert notifier, "page has no TypingNotifier instance"
    assert "id: typingNotifier" in notifier.group(1)
    formatter = re.search(r"TypingShareFormatter \{(.*?)\n    \}", page, re.S)
    assert formatter, "page has no TypingShareFormatter instance"
    assert "id: typingShareFormatter" in formatter.group(1)


def test_page_routes_all_notification_calls_through_notifier():
    page = _read(PAGE)
    # Phase 4-part8：载文 Connections 的 4 处错误通知收敛为
    # TypingLoadResultHandler 的一路 onFailed 接线（标题判定入组件），
    # 加成绩复制与发文复制的 2 处成功通知
    assert page.count("typingNotifier.notifyError(") == 1
    assert page.count("typingNotifier.notifySuccess(") == 2
    assert "typingNotifier.notifyError(title, message)" in page
    # 四类失败标题判定在组件内，页面不再直写（见
    # test_qml_typing_load_result_handler.py 的标题映射断言）
    assert 'typingNotifier.notifyError(qsTr("载文失败"), message)' not in page
    assert 'typingNotifier.notifyError(qsTr("晴发文加载失败"), message)' not in page
    assert 'typingNotifier.notifyError(qsTr("AI 文本生成失败"), message)' not in page
    assert 'typingNotifier.notifyError(qsTr("本地文章加载失败"), message)' not in page
    assert 'typingNotifier.notifySuccess(qsTr("成绩已复制到剪贴板"), 1600)' in page
    assert 'typingNotifier.notifySuccess(qsTr("发文格式已复制到剪贴板"), 1600)' in page


def test_page_send_text_delegates_to_formatter():
    page = _read(PAGE)
    # Phase 4-part13：工具栏请求转发入 TypingToolRequests 组件，
    # 发文接线改走其 onSendTextRequested 信号（原 Connections 体逐字搬运）
    block = re.search(r"TypingToolRequests \{(.*?)\n    \}", page, re.DOTALL)
    assert block, "page has no TypingToolRequests instance"
    assert "onSendTextRequested:" in block.group(1)
    body = block.group(1)
    assert "typingShareFormatter.buildSendText(" in body
    for arg in (
        "appBridge.textTitle",
        "appBridge.sliceMode",
        "appBridge.isWenlaiActive",
        "appBridge.sliceIndex",
        "appBridge.totalSliceCount",
        "appBridge.wenlaiSegmentLabel",
        "appBridge.textId",
    ):
        assert arg in body, f"onRequestSendText lost formatter arg {arg}"
    assert "appBridge.copyToClipboard(output)" in body


def test_page_has_no_leftover_notify_or_format_blocks():
    page = _read(PAGE)
    assert "_notifyError" not in page
    assert "_notifySuccess" not in page
    assert "function _notify" not in page
    # 发文组装逻辑已整体迁出，页面只剩调用
    assert "metaParts" not in page
    assert "-----第" not in page
    assert "sender_content" not in page
    # 通知展示只存在于组件内，页面不再直接碰 Window.window 的通知管理器
    assert "appNotificationManager" not in page
    assert "Severity." not in page
