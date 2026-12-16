"""键盘设备对话框空态门控（ADR-631）。

ADR-629/630 把“空态只认成功回包”推广到薄弱字与字体对话框后，
复扫 EmptyState 使用点发现键盘设备对话框仍是旧判据
``deviceListModel.count === 0``：首扫未回包、刷新在飞、扫描失败
三种状态下空态「未发现输入设备」都与转圈/错误行同屏，把
“还没查完 / 查失败了”说成“没有设备”。本轮空态改认
“已落定且无失败的真空”，首扫派发同步置刷新标志，未派发
（无 key listener / 无桥接）直接落定，失败文案为空时兜底。
断言状态不断言文案（R5），兜底文案只断言存在。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
KEYBOARD = REPO_ROOT / "src/qml/settings/KeyboardDevicesSection.qml"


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


def test_empty_state_gated_on_settled_no_failure():
    code = _code(KEYBOARD)
    assert 'objectName: "keyboardDevicesEmptyState"' in code
    assert (
        "visible: deviceListModel.count === 0\n"
        "                    && _deviceListLoaded\n"
        "                    && !keyboardManagerDialog._refreshingDevices\n"
        "                    && keyboardManagerDialog._refreshErrorMessage.length === 0"
        in code
    )
    # 旧判据（count 单独决定空态）不在位
    assert "visible: deviceListModel.count === 0\n                Layout" not in code


def test_first_scan_dispatch_sets_refreshing_flag():
    """首扫在飞时打开对话框看到转圈，而不是空态冒充真空。"""
    code = _code(KEYBOARD)
    # ADR-725：_refreshDeviceList 拆为 try/finally 包装 + Inner 本体，
    # 派发逻辑在 Inner，包装保证 _populatingDeviceList 必复位。
    wrapper = _handler_body(code, "_refreshDeviceList()")
    assert "_refreshDeviceListInner()" in wrapper
    assert "_populatingDeviceList = false" in wrapper
    body = _handler_body(code, "_refreshDeviceListInner()")
    assert "var dispatched = appBridge.refreshInputDevices()" in body
    assert "if (dispatched === true)" in body
    assert "keyboardManagerDialog._refreshingDevices = true" in body


def test_undispatched_first_scan_settles_empty_state():
    """无 key listener / 无桥接时无信号可等，直接落定显示真空。"""
    code = _code(KEYBOARD)
    body = _handler_body(code, "_refreshDeviceListInner()")
    # 无桥接落定 + 未派发落定（Inner 内两处，ADR-725 拆分后口径）
    assert body.count("_deviceListLoaded = true") == 2


def test_refresh_button_undispatched_settles():
    """首扫失败后监听器消失：点刷新未派发也落定，空态不被永久门控。"""
    code = _code(KEYBOARD)
    # 落定点共四处：无桥接、首扫未派发、刷新按钮未派发、成功回包
    assert code.count("_deviceListLoaded = true") == 4
    button = code[code.index('text: qsTr("刷新")') :]
    button = button[: button.index("恢复自动发现")]
    assert "if (dispatched !== true)" in button
    assert "_deviceListLoaded = true" in button


def test_refresh_failure_fallback_for_empty_message():
    """文案为空时兜底，防错误行收起、空态被门控、只剩空白。"""
    code = _code(KEYBOARD)
    body = _handler_body(code, "onKeyboardDevicesRefreshFailed(message)")
    assert "keyboardManagerDialog._refreshingDevices = false" in body
    assert 'typeof message === "string" && message.length > 0' in body
    assert "qsTr(" in body  # 兜底文案在位


def test_success_reply_clears_error_and_settles():
    code = _code(KEYBOARD)
    body = _handler_body(code, "onKeyboardDevicesChanged()")
    assert "_deviceListLoaded = true" in body
    assert 'keyboardManagerDialog._refreshErrorMessage = ""' in body
    assert "keyboardManagerDialog._refreshingDevices = false" in body
