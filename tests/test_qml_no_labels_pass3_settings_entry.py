"""“布局自己会说话”新主线 R4 第三遍（设置页键盘入口收口，ADR-450）。

无需 Qt 的静态契约测试，断言状态与接线、不断言文案：

- I6：晴发文登录对话框——用户名框 Enter 进密码框；密码框 Enter 提交
  登录（与「登录」按钮同入口）；提交收敛为 `_submitWenlaiLogin` 唯一
  入口，空字段报错并把焦点送回对应输入框；进行中 `_loggingIn` 驱动
  按钮禁用 + 20px 占位行内转圈，回包两路清；失败时焦点回用户名框。
- I16：AI 服务配置两字段 Enter 即应用（与 aiMaxCharsField 同款）。
- I17a：注册链接改用可聚焦的 Hyperlink（此前是不可聚焦 Text 内嵌
  onLinkActivated，键盘够不到唯一注册入口）。
- I17b：五处开关标签收进 Accessible.name（视觉零变化，不补文字）；
  成绩文本动态开关同款（锁定开启的三项 disabled，Tab 跳过）。

行为断言由 ui-probe app 场景 app-settings-login-entry.yaml 覆盖：
用户名 Enter 进密码框、密码框 Enter（空用户名）报错并回焦点、
Tab 走到注册链接、AI 字段 Enter 应用。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SETTINGS_DIR = REPO_ROOT / "src/qml/settings"

WENLAI = SETTINGS_DIR / "WenlaiSection.qml"
AI = SETTINGS_DIR / "AiSection.qml"
NETWORK = SETTINGS_DIR / "NetworkSection.qml"
TYPING = SETTINGS_DIR / "TypingSection.qml"
SCORE_TEXT = SETTINGS_DIR / "ScoreTextSection.qml"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code(source: str) -> str:
    """去掉 // 行注释与 /* */ 块注释后的代码体。"""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


def _block(code: str, start: str, end: str = "\n            }\n") -> str:
    """取从 start 起到第一个 end 之间的代码段（QML 块内断言用）。"""
    i = code.index(start)
    j = code.index(end, i)
    return code[i : j + len(end)]


# ---------------------------------------------------------------------------
# I6a：登录提交唯一入口 + 两框 Enter
# ---------------------------------------------------------------------------


def test_i6_login_submit_is_single_entry():
    """I6a：登录提交收敛为 _submitWenlaiLogin，按钮与密码框 Enter 共用。"""
    code = _code(_read(WENLAI))
    assert "function _submitWenlaiLogin()" in code
    # 密码框 Enter 走同一入口；「登录」按钮 onClicked 也是它。
    assert "onAccepted: wenlaiLoginDialog._submitWenlaiLogin()" in code
    assert "onClicked: wenlaiLoginDialog._submitWenlaiLogin()" in code
    # 登录调用只在这一处（不在按钮 onClicked 里另起一套）。
    assert code.count("appBridge.loginWenlai(") == 1
    # 进行中防重入：提交时已在登录中直接返回。
    body = code[code.index("function _submitWenlaiLogin()") :]
    body = body[: body.index("appBridge.loginWenlai(")]
    assert "if (wenlaiLoginDialog._loggingIn)" in body
    assert "return" in body


def test_i6_username_enter_moves_to_password():
    """I6a：用户名框 Enter 进密码框（与同文件两配置字段的惯例一致）。"""
    code = _code(_read(WENLAI))
    username = _block(code, "id: wenlaiUsernameField")
    assert "onAccepted: wenlaiPasswordField.forceActiveFocus()" in username


def test_i6_empty_fields_error_and_focus_return():
    """I6a：空字段报错并把焦点送回对应输入框，不发登录请求。"""
    code = _code(_read(WENLAI))
    body = code[code.index("function _submitWenlaiLogin()") :]
    body = body[: body.index("appBridge.loginWenlai(")]
    assert 'qsTr("请输入用户名和密码")' in body
    assert "wenlaiLoginErrorText.visible = true" in body
    assert "wenlaiUsernameField.forceActiveFocus()" in body
    assert "wenlaiPasswordField.forceActiveFocus()" in body


# ---------------------------------------------------------------------------
# I6b/c：进行中标志 + 转圈 + 回包焦点
# ---------------------------------------------------------------------------


def test_i6_logging_in_flag_drives_button_and_spinner():
    """I6b：_loggingIn 驱动按钮禁用 + 行内转圈；提交置真。"""
    code = _code(_read(WENLAI))
    assert "property bool _loggingIn: false" in code
    assert "wenlaiLoginDialog._loggingIn = true" in code
    assert "wenlaiLoginButton.enabled = false" in code
    spinner = _block(code, "BusyIndicator {")
    assert "running: wenlaiLoginDialog._loggingIn" in spinner
    assert "visible: running" in spinner
    # 20px 固定占位：出现/消失不推挤两边按钮（ADR-439 C 同款）。
    assert "Layout.preferredWidth: 20" in code


def test_i6_login_result_clears_flag_and_returns_focus_on_failure():
    """I6b/c：回包两路清 _loggingIn；失败时焦点回用户名框。"""
    code = _code(_read(WENLAI))
    handler = code[code.index("function onWenlaiLoginResult") :]
    handler = handler[: handler.index("function onWenlaiDifficultiesLoaded")]
    assert "wenlaiLoginDialog._loggingIn = false" in handler
    assert "wenlaiLoginButton.enabled = true" in handler
    assert "wenlaiLoginDialog.close()" in handler
    # 失败分支：错误文案 + 焦点回用户名框。
    assert "wenlaiLoginErrorText.visible = true" in handler
    assert handler.count("wenlaiUsernameField.forceActiveFocus()") == 1


# ---------------------------------------------------------------------------
# I16：AI 服务配置字段 Enter 应用
# ---------------------------------------------------------------------------


def test_i16_ai_config_fields_accept_on_enter():
    """I16：AI 地址/模型字段 Enter 即应用，与 aiMaxCharsField 同款。"""
    code = _code(_read(AI))
    base = _block(code, "id: aiBaseUrlField")
    assert "onAccepted: applyAiConfig()" in base
    model = _block(code, "id: aiModelField")
    assert "onAccepted: applyAiConfig()" in model


# ---------------------------------------------------------------------------
# I17a：注册链接可聚焦
# ---------------------------------------------------------------------------


def test_i17a_register_link_is_focusable_hyperlink():
    """I17a：注册链接是可聚焦的 Hyperlink，旧 Text 内嵌链接已移除。"""
    code = _code(_read(WENLAI))
    assert "onLinkActivated" not in code
    link = _block(code, "Hyperlink {")
    assert 'qsTr("没有账号？请先在「晴跟打」注册")' in link
    assert 'url: "https://github.com/a810439322/TypeSunny"' in link
    assert 'objectName: "wenlaiRegisterLink"' in link


# ---------------------------------------------------------------------------
# I17b：开关标签进 Accessible.name
# ---------------------------------------------------------------------------


def test_i17b_switch_labels_are_accessible_names():
    """I17b：五处开关标签收进 Accessible.name，视觉零变化。"""
    wenlai = _code(_read(WENLAI))
    assert 'Accessible.name: qsTr("自动换段")' in wenlai
    assert 'Accessible.name: qsTr("精确")' in wenlai
    network = _code(_read(NETWORK))
    assert 'Accessible.name: qsTr("远程脚本")' in network
    typing = _code(_read(TYPING))
    assert 'Accessible.name: qsTr("和弦模式")' in typing
    assert 'Accessible.name: qsTr("错一罚五")' in typing
    # 标签 Text 本身保留在位（只是补关联，不删文案、不改布局）。
    assert 'text: qsTr("自动换段")' in wenlai
    assert 'text: qsTr("精确")' in wenlai
    assert 'text: qsTr("远程脚本")' in network
    assert 'text: qsTr("和弦模式")' in typing
    assert 'text: qsTr("错一罚五")' in typing


def test_i17b_score_text_dynamic_switches_have_accessible_names():
    """I17b：成绩文本动态开关标签收进 Accessible.name。"""
    code = _code(_read(SCORE_TEXT))
    assert "Accessible.name: modelData.label" in code


# ---------------------------------------------------------------------------
# 探针定位：objectName pin
# ---------------------------------------------------------------------------


def test_probe_object_names_pinned():
    """探针定位：登录对话框与字段、AI 字段均有 objectName。"""
    wenlai = _code(_read(WENLAI))
    for name in (
        "wenlaiLoginDialog",
        "wenlaiUsernameField",
        "wenlaiPasswordField",
        "wenlaiRegisterLink",
        "wenlaiLoginButton",
        "wenlaiLoginErrorText",
    ):
        assert f'objectName: "{name}"' in wenlai
    ai = _code(_read(AI))
    assert 'objectName: "aiBaseUrlField"' in ai
    assert 'objectName: "aiModelField"' in ai
