"""“布局自己会说话”新主线 R4 第一遍（功能确认，ADR-475）：
主壳（窗口 + 导航 + 全局通知）盘点。

无需 Qt 的静态契约测试，分两组断言：

1. 状态机不断言文案：主壳（Main.qml + shell/ + 通知基础设施
   AppNotificationManager / AppNotification）的窗口几何、导航分组、
   失活暂停、通知队列与更新守卫仍由状态属性驱动——第二遍改布局
   时这些条件必须原样保留。六个页面已由 ADR-437–474 收口，
   不在本轮范围内。
2. 盘点 pin（已翻面，ADR-476 第二遍）：盘点表中 verdict 为“改布局表达”
   的 1 条原文——更新通知正文里的寻路提示——已删；同时断言新短正文
   + 「去更新」动作按钮在位，不许静默漏改或误改。
"""

import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
QML_DIR = REPO_ROOT / "src/qml"
SHELL_DIR = QML_DIR / "shell"

MAIN = QML_DIR / "Main.qml"
NAVIGATION = SHELL_DIR / "MainNavigation.qml"
NOTIFIER = SHELL_DIR / "MainGlobalNotifier.qml"
MANAGER = QML_DIR / "managers" / "AppNotificationManager.qml"
NOTIFICATION = QML_DIR / "components" / "AppNotification.qml"

SHELL_FILES = (MAIN, NAVIGATION, NOTIFIER, MANAGER, NOTIFICATION)

# 盘点 pin（已翻面，ADR-476 第二遍改布局已落地：正文缩为「v%1 可用」
# + 动作按钮「去更新」；断言“已删”，即原文已不在代码里）。
INVENTORY_REMOVED_PINS = (
    # S7：更新通知正文「v%1 可用，前往「设置 → 关于与更新」下载安装」
    # （后半句是寻路提示文字，改布局表达）——已删。
    (
        NOTIFIER,
        'qsTr("v%1 可用，前往「设置 → 关于与更新」下载安装").arg(version)',
    ),
)


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code(source: str) -> str:
    """去掉 // 行注释与 /* */ 块注释后的代码体。"""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


# ---------------------------------------------------------------------------
# 1. 窗口与导航分组（断言状态，不断言文案）
# ---------------------------------------------------------------------------


def test_window_geometry_title_and_default_page():
    code = _code(_read(MAIN))
    # 窗口几何与初始页：1024×780、最小 560×520（ADR-817），初始页为跟打页。
    assert "width: 1024" in code
    assert "height: 780" in code
    assert "minimumWidth: 560"  # ADR-817 窄窗重排 in code
    assert "minimumHeight: 440" in code  # ADR-825 短窗重排
    assert 'defaultPage: Qt.resolvedUrl("pages/TypingPage.qml")' in code
    # 标题由桥接下发，桥接为空时兜底应用名（S0，保留）。
    assert 'title: appBridge ? appBridge.windowTitle : "TypeType"' in code
    # 主壳只做绑定：导航项来自 MainNavigation，通知别名经组件链转发。
    assert "navigationItems: mainNavigation.items" in code
    assert (
        "property alias appNotificationManager: globalNotifier.notificationManager"
        in code
    )


def test_navigation_five_items_grouped_by_position():
    code = _code(_read(NAVIGATION))
    # 五项导航：标题 / 页面 / 图标 / 位置整体在 MainNavigation（QtObject
    # 纯数据定义，不持有窗口状态、不直引 appBridge）。
    assert "QtObject {" in code
    assert "readonly property var items:" in code
    assert code.count("Qt.resolvedUrl(") == 5
    for title, page in (
        ("跟打", "TypingPage"),
        ("载文", "TextLoadHubPage"),
        ("薄弱字", "WeakCharsPage"),
        ("个人中心", "ProfilePage"),
        ("设置", "SettingsPage"),
    ):
        assert f'title: qsTr("{title}")' in code, f"missing nav {title}"
        assert f'page: Qt.resolvedUrl("../pages/{page}.qml")' in code
    # 位置分组即层级表达：Top 1 项（跟打，主功能）、None 2 项（载文、
    # 薄弱字）、Bottom 2 项（个人中心、设置，元页面）。
    assert code.count("position: Position.Top") == 1
    assert code.count("position: Position.None") == 2
    assert code.count("position: Position.Bottom") == 2


def test_window_deactivate_pauses_typing():
    code = _code(_read(MAIN))
    # 窗口失活暂停跟打：只在失活且桥接非空时调，激活时不做任何事。
    assert "onActiveChanged: {" in code
    assert "if (!active && appBridge" in code
    assert "typeof appBridge.pauseTypingFromWindowDeactivate" in code
    assert "appBridge.pauseTypingFromWindowDeactivate();" in code


# ---------------------------------------------------------------------------
# 2. 全局通知与更新提示
# ---------------------------------------------------------------------------


def test_notifier_manager_geometry_and_alias():
    code = _code(_read(NOTIFIER))
    # 管理器锚定：顶部居中、上边距 12、宽 min(parent.width - 48, 420)、z 999。
    assert "property alias notificationManager: appNotificationManager" in code
    assert "AppNotificationManager {" in code
    assert "id: appNotificationManager" in code
    assert "anchors.top: parent.top" in code
    assert "anchors.topMargin: 12" in code
    assert "anchors.horizontalCenter: parent.horizontalCenter" in code
    assert "width: Math.min(parent.width - 48, 420)" in code
    assert "z: 999" in code


def test_notifier_update_guard_and_duration():
    code = _code(_read(NOTIFIER))
    # 更新提示由 appBridge 非空门控；只在有新版本且版本号非空时弹通知。
    assert "target: appBridge" in code
    assert "enabled: appBridge !== null" in code
    assert "function onUpdateCheckFinished(available, version, error)" in code
    assert "if (available && version) {" in code
    assert "appNotificationManager.show(" in code
    assert "Severity.Info" in code
    # 标题是事件本身（S6，保留）；正文已缩为短句（S7，改布局表达已落地，
    # ADR-476）：寻路提示改由「去更新」动作按钮承接，点后推设置页。
    assert 'qsTr("发现新版本")' in code
    assert 'qsTr("v%1 可用").arg(version)' in code
    assert (
        'qsTr("v%1 可用，前往「设置 → 关于与更新」下载安装").arg(version)' not in code
    )
    assert '{id: "go-update", label: qsTr("去更新")}' in code
    assert "onAction: root._onUpdateAction" in code
    assert "6000" in code


def test_notifier_no_window_reference_in_connections():
    # Connections 不是 Item，词法作用域里没有 Window 附加属性（AGENTS.md
    # 陷阱）；S7 的 onAction 回调定义在根 Item 上（_onUpdateAction），
    # 不得写进 Connections 处理函数里——只查 Connections 块内，根回调
    # 用 Window.window 推设置页是合法的。
    code = _code(_read(NOTIFIER))
    connections = re.search(r"Connections\s*\{(.*?)\n    \}", code, flags=re.DOTALL)
    assert connections is not None, "Connections block not found"
    assert "Window.window" not in connections.group(1)
    assert "function _onUpdateAction(actionId) {" in code
    assert (
        'Window.window.navigationView.push(Qt.resolvedUrl("../pages/SettingsPage.qml"))'
        in code
    )


def test_notification_manager_queue_and_actions():
    code = _code(_read(MANAGER))
    # 队列：同时最多 3 条，超出进 pending；一条销毁时取下一条顶上。
    assert "property int maxVisible: 3" in code
    assert "internal.pending.push(data)" in code
    assert "internal.pending.shift()" in code
    # 动作按钮机制（HCI H2，ADR-426；S7 第二遍的承接点）：show() 第 5 参
    # options 支持 actions + onAction 回调，无 actions 时行为与旧版一致。
    # ADR-814：actions 先解析成变量（Error/带动作常驻判定要用），
    # 再进 data
    assert (
        'var actions = (Array.isArray(opts.actions) || Object.prototype.toString.call(opts.actions) === "[object V4Sequence]") ? opts.actions : []'
        in code
    )
    assert "actions: actions," in code
    assert (
        'onAction: (typeof opts.onAction === "function") ? opts.onAction : null' in code
    )
    assert "obj.actionTriggered.connect(function(actionId) {" in code


def test_notification_item_actions_and_copy():
    code = _code(_read(NOTIFICATION))
    # 通知项：超时自动关闭、可手动关闭、可复制正文；动作按钮渲染进
    # InfoBar custom 行，点某动作发 actionTriggered 并关闭本通知。
    assert "timeout: duration" in code
    assert "closable: true" in code
    assert "showCopy: true" in code
    assert "copyText: root.text" in code
    assert 'objectName: "notificationActionButton"' in code
    assert 'root.actionTriggered((modelData && modelData.id) || "")' in code
    assert "root.close()" in code


# ---------------------------------------------------------------------------
# 3. 键盘可达性与加载态现状（附带确认）
# ---------------------------------------------------------------------------


def test_shell_files_have_no_focus_policy():
    # 主壳五文件均无 focusPolicy：导航是 QtObject 纯数据定义，通知组件
    # 是裸 Item，焦点在 NavigationView 与各页内，由 RinUI 框架提供；
    # 主壳代码无自定义焦点链。
    for path in SHELL_FILES:
        assert "focusPolicy" not in _code(_read(path)), f"{path.name} has focusPolicy"


def test_shell_files_have_no_loading_state():
    # 主壳是静态 chrome（窗口 + 导航 + 通知槽位），无异步取数、无显式
    # 加载态；各页自己的加载态由各页拥有。
    for path in SHELL_FILES:
        code = _code(_read(path))
        assert "BusyIndicator" not in code, f"{path.name} has BusyIndicator"
        assert "ProgressBar" not in code, f"{path.name} has ProgressBar"
        assert "isLoading" not in code, f"{path.name} has isLoading"


# ---------------------------------------------------------------------------
# 4. 盘点 pin
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("path,pin", INVENTORY_REMOVED_PINS)
def test_inventory_pin_removed(path, pin):
    assert pin not in _code(_read(path)), f"pin still present in {path.name}: {pin}"


def test_inventory_pin_count():
    assert len(INVENTORY_REMOVED_PINS) == 1
