"""ADR-476（主壳 R4 第二遍，S7）：更新通知正文缩短 + 「去更新」动作按钮。

静态契约测试（无需 Qt），锁死 S7 改布局表达的接线：

- 正文缩为「v%1 可用」，旧寻路提示全句不在代码里；
- 动作按钮 id 为 go-update、文案「去更新」，经 show() 第 5 参 options
  传入（ADR-426 的 actions + onAction 机制，「去确认信任」同款）；
- onAction 回调 _onUpdateAction 定义在通知组件根 Item 上（Connections
  不是 Item，词法作用域里没有 Window 附加属性，AGENTS.md 陷阱），
  只在 actionId 为 go-update 时推设置页（InstantSourcePanel 同款跳转）；
- 停留 6000ms 保留（够点与否第三遍复核）；标题「发现新版本」保留
  （无标题的 InfoBar 只剩版本号，事件本身丢了）。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
NOTIFIER = REPO_ROOT / "src/qml/shell/MainGlobalNotifier.qml"

OLD_BODY = 'qsTr("v%1 可用，前往「设置 → 关于与更新」下载安装").arg(version)'
NEW_BODY = 'qsTr("v%1 可用").arg(version)'


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code(source: str) -> str:
    """去掉 // 行注释与 /* */ 块注释后的代码体。"""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


def _connections_block(code: str) -> str:
    match = re.search(r"Connections\s*\{(.*?)\n    \}", code, flags=re.DOTALL)
    assert match is not None, "Connections block not found"
    return match.group(1)


def test_short_body_replaces_wayfinding_text():
    code = _code(_read(NOTIFIER))
    assert NEW_BODY in code
    assert OLD_BODY not in code
    # 旧正文的寻路片段也不得残留在任何字符串里。
    assert "前往「设置 → 关于与更新」下载安装" not in code


def test_go_update_action_wired_through_show_options():
    code = _code(_read(NOTIFIER))
    # show() 第 5 参 options：actions + onAction（ADR-426 机制）。
    assert '{id: "go-update", label: qsTr("去更新")}' in code
    assert "onAction: root._onUpdateAction" in code
    # 标题仍是事件本身（S6，保留）；停留 6000ms 保留。
    assert 'qsTr("发现新版本")' in code
    assert "6000" in code


def test_action_callback_defined_on_root_item_not_in_connections():
    code = _code(_read(NOTIFIER))
    # 回调不得写进 Connections 处理函数里（词法作用域无 Window 附加属性）。
    assert "Window.window" not in _connections_block(code)
    # 回调定义不得在 Connections 内；块内引用 root._onUpdateAction
    # （经 show() 的 options.onAction 传入）正是合法接线。
    assert "function _onUpdateAction" not in _connections_block(code)
    # 回调定义在根 Item 上：在 AppNotificationManager 之前，且在
    # Connections 之前（根级函数，不是 Connections 内联函数）。
    root_fn = code.index("function _onUpdateAction(actionId) {")
    assert code.index("AppNotificationManager {") > root_fn
    assert code.index("Connections {") > root_fn


def test_action_callback_pushes_settings_page_only_for_go_update():
    code = _code(_read(NOTIFIER))
    # 只在 go-update 时跳转；非该 id 不做任何事（防未来多动作串扰）。
    assert (
        'if (actionId === "go-update" && Window.window && Window.window.navigationView) {'
        in code
    )
    assert (
        'Window.window.navigationView.push(Qt.resolvedUrl("../pages/SettingsPage.qml"))'
        in code
    )
    # 跳转目标与导航定义一致（MainNavigation 的设置项同款 URL）。
    nav = _code(
        (REPO_ROOT / "src/qml/shell/MainNavigation.qml").read_text(encoding="utf-8")
    )
    assert 'page: Qt.resolvedUrl("../pages/SettingsPage.qml")' in nav
