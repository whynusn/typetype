"""设置页字体/字提示失败反馈收口（ADR-630）。

全仓失败信号扫查（接 ADR-629）发现六路失败在设置页被丢弃或无
承接：fontsLoadFailed 无 QML 处理（加载失败与「暂无字体」同貌）、
fontAdded/fontRemoved 失败 message 被丢弃（增删失败静默）、
zitiSchemesLoadFailed 只清标志丢文案、zitiSchemeLoadFailed /
zitiSchemeImportFailed 无承接（导入静默；选方案失败时下拉显示
新名而实际方案未换）。本轮两卡各接一条卡下错误行（ADR-471
同款），字体对话框内同步错误行并门控空态，字提示加载失败回滚
下拉。断言状态不断言文案（R5），兜底文案只断言存在。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SETTINGS = REPO_ROOT / "src/qml/settings"
APPEARANCE = SETTINGS / "AppearanceSection.qml"
FONT_DIALOG = SETTINGS / "FontManagerDialog.qml"
ZITI = SETTINGS / "ZitiSection.qml"
BRIDGE = REPO_ROOT / "src/backend/presentation/bridge.py"


def _code(path: Path) -> str:
    source = path.read_text(encoding="utf-8")
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


def _handler_body(code: str, name: str) -> str:
    start = code.index(f"function {name}")
    brace = code.index("{", start)
    depth = 0
    for pos in range(brace, len(code)):
        if code[pos] == "{":
            depth += 1
        elif code[pos] == "}":
            depth -= 1
            if depth == 0:
                return code[start : pos + 1]
    raise AssertionError(f"handler {name} 未闭合")


def test_bridge_declares_font_and_ziti_failure_signals():
    code = BRIDGE.read_text(encoding="utf-8")
    for signal in (
        "fontsLoadFailed = Signal(str)",
        "zitiSchemeLoadFailed = Signal(str)",
        "zitiSchemeImportFailed = Signal(str)",
        "zitiSchemesLoadFailed = Signal(str)",
    ):
        assert signal in code


def test_font_load_failure_reaches_error_row():
    code = _code(APPEARANCE)
    assert 'property string _fontErrorMessage: ""' in code
    assert 'objectName: "fontErrorText"' in code
    assert "visible: root._fontErrorMessage.length > 0" in code
    body = _handler_body(code, "onFontsLoadFailed(message)")
    assert "root._setFontError(message" in body
    # 成功回包清文案
    loaded = _handler_body(code, "onFontsLoaded(fonts)")
    assert 'root._fontErrorMessage = ""' in loaded


def test_font_add_remove_failures_not_discarded():
    code = _code(APPEARANCE)
    for handler in (
        "onFontAdded(success, message)",
        "onFontRemoved(success, message)",
    ):
        body = _handler_body(code, handler)
        # ADR-725：成功标志只认真 bool。
        assert "if (success === true)" in body
        assert "root._setFontError(message" in body
    # 删除回包仍清进行中标志（ADR-451 行为不回退）
    assert "fontManagerDialog.notifyFontRemoved()" in code


def test_font_error_fallback_for_empty_message():
    """文案为空时兜底，防错误行整行收起又退回与空态同貌。"""
    code = _code(APPEARANCE)
    # ADR-725：失败文案只认非空 string。
    assert 'typeof message === "string" && message.length > 0' in code
    assert code.count("qsTr(") >= 3  # 三路兜底文案在位


def test_font_dialog_error_row_and_empty_state_gating():
    appearance = _code(APPEARANCE)
    assert "fontErrorMessage: root._fontErrorMessage" in appearance
    dialog = _code(FONT_DIALOG)
    assert 'property string fontErrorMessage: ""' in dialog
    assert 'objectName: "fontDialogErrorText"' in dialog
    assert "visible: root.fontErrorMessage.length > 0" in dialog
    # 空态只认无失败的真空，旧判据不在位
    # ADR-725：fontModel 为空同样算真空，仍须无失败文案才显空态。
    assert (
        "visible: (!root.fontModel || root.fontModel.count === 0)\n"
        "                && root.fontErrorMessage.length === 0" in dialog
    )


def test_ziti_refresh_failure_keeps_message_and_clears_flag():
    code = _code(ZITI)
    assert 'property string _zitiErrorMessage: ""' in code
    assert 'objectName: "zitiErrorText"' in code
    assert "visible: root._zitiErrorMessage.length > 0" in code
    body = _handler_body(code, "onZitiSchemesLoadFailed(message)")
    assert "root._refreshingSchemes = false" in body
    assert "root._setZitiError(message" in body
    # 派发清旧文案（刷新 / 选方案 / 导入三处）
    assert code.count('root._zitiErrorMessage = ""') >= 4


def test_ziti_scheme_load_failure_rolls_back_combo():
    code = _code(ZITI)
    body = _handler_body(code, "onZitiSchemeLoadFailed(message)")
    assert "root._setZitiError(message" in body
    assert "root._revertZitiComboToCurrent()" in body
    # 回滚在同步锁内改 index，不误派发新加载
    revert = code[code.index("function _revertZitiComboToCurrent()") :]
    revert = revert[: revert.index("\n    }")]
    assert "syncingZitiControls = true" in revert
    assert "appBridge.zitiCurrentScheme" in revert
    assert "syncingZitiControls = false" in revert


def test_ziti_import_failure_and_load_success():
    code = _code(ZITI)
    body = _handler_body(code, "onZitiSchemeImportFailed(message)")
    assert "root._setZitiError(message" in body
    loaded = _handler_body(code, "onZitiSchemeLoaded(name, count)")
    assert 'root._zitiErrorMessage = ""' in loaded
    assert "root._revertZitiComboToCurrent()" in loaded
