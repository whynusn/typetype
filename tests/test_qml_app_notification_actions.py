"""全局通知动作按钮接口测试（HCI H2，ADR-426）。

无需 Qt 的静态接口交叉检查：AppNotificationManager.show() 的 options
自 H1 起只支持 showCopy，toast 动作按钮（S-02 的「去确认信任」）
无处可挂——附录待核实项 1 的结论至此落实为一次通知 API 扩展：
AppNotification 接受 actions [{id, label}] 并把动作按钮渲染进
InfoBar 的 custom 行，点动作发 actionTriggered(id) 并关闭通知；
管理器把 options.actions / onAction 透传给动态创建的通知项，
回调归属调用方（管理器只按 id 转发，不解释动作语义）。

注意：这只是接口契约测试，不能替代冒烟/真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖，动作按钮渲染由场景
component-notification-actions 断言。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
NOTIFICATION = REPO_ROOT / "src/qml/components/AppNotification.qml"
MANAGER = REPO_ROOT / "src/qml/managers/AppNotificationManager.qml"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code(source: str) -> str:
    """去掉 // 行注释与 /* */ 块注释后的代码体。"""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


def test_notification_declares_actions_and_trigger_signal():
    code = _code(_read(NOTIFICATION))
    assert "property var actions: []" in code
    assert "signal actionTriggered(string actionId)" in code


def test_notification_renders_action_buttons_into_infobar_custom_row():
    code = _code(_read(NOTIFICATION))
    # Repeater 作 AppNotification 的直接子项，经 InfoBar 默认属性
    # customContent 进 custom 行；无 actions 时不渲染按钮。
    assert "Repeater {" in code
    assert "model: root.actions" in code
    assert 'objectName: "notificationActionButton"' in code
    assert 'text: (modelData && modelData.label) || ""' in code


def test_notification_action_click_emits_id_and_closes():
    code = _code(_read(NOTIFICATION))
    assert 'root.actionTriggered((modelData && modelData.id) || "")' in code
    # 点动作即关闭通知（不留着等超时），回调由管理器接线。
    assert "root.close()" in code
    # 不改既有行为：复制按钮与自动关闭原样保留。
    assert "showCopy: true" in code
    assert "timeout: duration" in code


def test_manager_passes_actions_and_callback_through():
    code = _code(_read(MANAGER))
    # ADR-814：actions 先解析成变量（Error/带动作常驻判定要用）
    assert (
        'var actions = (Array.isArray(opts.actions) || Object.prototype.toString.call(opts.actions) === "[object V4Sequence]") ? opts.actions : []'
        in code
    )
    assert "actions: actions," in code
    assert (
        'onAction: (typeof opts.onAction === "function") ? opts.onAction : null' in code
    )
    assert "actions: data.actions" in code
    # 动作点击只按 id 转发回调，不解释动作语义；回调缺失时静默。
    assert "obj.actionTriggered.connect(function(actionId) {" in code
    assert 'if (typeof data.onAction === "function") data.onAction(actionId)' in code


def test_manager_keeps_showcopy_and_queueing_unchanged():
    code = _code(_read(MANAGER))
    assert "showCopy: opts.showCopy === true" in code
    assert "showCopy: data.showCopy" in code
    assert "internal.pending.push(data)" in code
    assert "createNotification(data)" in code
