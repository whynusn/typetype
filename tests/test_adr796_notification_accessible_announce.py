"""ADR-796：全局通知无障碍收口（创建即播报 + AlertMessage 名）。

探针实证（QAccessible 激活后查接口）：AppNotification 是 RinUI
InfoBar（Frame），role=Border、Name/Description 均空，标题/正文在
内层 Text 不在无障碍树，子节点只有复制钮（有名）与关闭钮（无名）；
通知自动关闭后读屏用户无从得知发生过什么，错误通知（duration=-1
常驻）同样静默。Accessible.announce 在 Qt 6.10 可用
（Polite=0 / Assertive=1），ADR-795 因刷屏不用在加载转圈上，
通知恰是用户动作的结果反馈，播报是其本职。

决策：AppNotification 给 AlertMessage 角色 + 完整名称（严重度
前缀仅 Warning/Error，带动作时附动作名），Component.onCompleted
播报（排队通知真正显示时才创建、才播报；空通知不播）；
Error/Warning Assertive，Success/Info Polite。InfoBar 关闭钮
补名「关闭通知」+ 获焦提示（LOCAL_MODIFICATIONS 15）。
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NOTIFICATION = ROOT / "src/qml/components/AppNotification.qml"
INFOBAR = ROOT / "RinUI/components/StatusAndInfo/InfoBar.qml"


def test_notification_alert_role_and_name():
    code = NOTIFICATION.read_text(encoding="utf-8")
    assert "Accessible.role: Accessible.AlertMessage" in code
    assert "Accessible.name: root._announceText()" in code


def test_announce_text_carries_severity_title_text_actions():
    code = NOTIFICATION.read_text(encoding="utf-8")
    assert 'parts.push(qsTr("错误"))' in code
    assert 'parts.push(qsTr("警告"))' in code
    assert "if (root.title.length > 0)" in code
    assert "if (root.text.length > 0)" in code
    assert 'qsTr("可操作：%1")' in code


def test_announce_on_creation_with_severity_priority():
    code = NOTIFICATION.read_text(encoding="utf-8")
    assert "Component.onCompleted: {" in code
    assert "Accessible.announce(message," in code
    assert "? Accessible.Assertive : Accessible.Polite" in code
    # 空通知不播报
    assert "if (message.length > 0)" in code


def test_infobar_close_button_named_and_focus_tooltip():
    code = INFOBAR.read_text(encoding="utf-8")
    assert 'Accessible.name: qsTr("关闭通知")' in code
    assert 'text: qsTr("关闭通知")' in code
    # ADR-793 同款：delay + !pressed，提示不吃点击
    assert "delay: 600" in code
    assert "&& !parent.pressed" in code
