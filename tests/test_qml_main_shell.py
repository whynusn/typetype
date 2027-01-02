"""主壳组件化接口测试（Phase 4-part39）。

无需 Qt 的静态接口交叉检查：Main.qml 的导航定义与全局通知子系统
必须整体位于 shell/ 新组件内，主壳只持有窗口属性、失活暂停接线、
两组件实例与绑定。

关键语义（逐字保留原主壳实现，仅两处等价改动）：
- 导航定义：五项标题 / 页面 / 图标 / 位置整体迁入 MainNavigation，
  页面 URL 仍用 Qt.resolvedUrl 解析——组件位于 src/qml/shell/，故
  用 "../pages/..."，解析后的绝对 URL 与原 Main.qml 的 "pages/..."
  完全一致，共用 NavigationView 单实例缓存；
- 全局通知：AppNotificationManager 实例 + 更新提示 Connections 整体
  迁入 MainGlobalNotifier，锚定 / 边距 / 宽度 / z 值逐字一致（父级
  由窗口换为组件根 Item，主壳以 anchors.fill: parent 实例化，相对
  窗口的几何不变）；更新提示处理器直接调组件内 id，不经
  Window.window（Connections 不是 Item，附加属性无从解析）；
- 主壳保留：窗口尺寸 / 最小尺寸 / 标题、失活暂停接线
  （pauseTypingFromWindowDeactivate）、appNotificationManager 别名
  （经组件别名链到管理器实例，各页调用不变）、defaultPage。

注意：这只是接口契约测试，不能替代冒烟 / 真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SHELL_DIR = REPO_ROOT / "src/qml/shell"
MAIN = REPO_ROOT / "src/qml/Main.qml"
NAVIGATION = SHELL_DIR / "MainNavigation.qml"
NOTIFIER = SHELL_DIR / "MainGlobalNotifier.qml"
QMLDIR = SHELL_DIR / "qmldir"

NAV_ITEMS = [
    ("跟打", "TypingPage", "ic_fluent_keyboard_20_regular", "Position.Top"),
    ("载文", "TextLoadHubPage", "ic_fluent_document_text_20_regular", "Position.None"),
    ("薄弱字", "WeakCharsPage", "ic_fluent_text_quote_20_regular", "Position.None"),
    ("个人中心", "ProfilePage", "ic_fluent_person_20_regular", "Position.Bottom"),
    ("设置", "SettingsPage", "ic_fluent_settings_20_regular", "Position.Bottom"),
]


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code(source: str) -> str:
    """去掉 // 行注释与 /* */ 块注释后的代码体。"""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


def test_components_and_qmldir_registration_exist():
    for component in (NAVIGATION, NOTIFIER):
        assert component.is_file(), f"missing {component.name}"
    qmldir = _read(QMLDIR)
    assert "module shell" in qmldir
    for name in ("MainNavigation", "MainGlobalNotifier"):
        assert re.search(
            rf"^{name} 254\.0 {name}\.qml$",
            qmldir,
            re.MULTILINE,
        ), f"missing qmldir registration for {name}"


def test_navigation_holds_all_five_items():
    code = _code(_read(NAVIGATION))
    assert "QtObject {" in code
    assert "readonly property var items:" in code
    for title, page, icon, position in NAV_ITEMS:
        assert f'title: qsTr("{title}")' in code
        assert f'page: Qt.resolvedUrl("../pages/{page}.qml")' in code
        assert f'icon: "{icon}"' in code
        assert f"position: {position}" in code
    assert code.count("Qt.resolvedUrl(") == 5
    for forbidden in ("appBridge", "FluentWindow", "navigationItems", "defaultPage"):
        assert forbidden not in code, f"navigation must not reference {forbidden}"


def test_notifier_holds_manager_and_update_wiring():
    code = _code(_read(NOTIFIER))
    assert "Item {" in code
    assert "property alias notificationManager: appNotificationManager" in code
    assert "AppNotificationManager {" in code
    assert "id: appNotificationManager" in code
    assert "anchors.top: parent.top" in code
    assert "anchors.topMargin: 12" in code
    assert "anchors.horizontalCenter: parent.horizontalCenter" in code
    assert "width: Math.min(parent.width - 48, 420)" in code
    assert "z: 999" in code
    assert "target: appBridge" in code
    assert "enabled: appBridge !== null" in code
    assert "function onUpdateCheckFinished(available, version, error)" in code
    assert "if (available && version)" in code
    assert "appNotificationManager.show(" in code
    assert "Severity.Info" in code
    assert 'qsTr("发现新版本")' in code
    # S7（ADR-476，R4 第二遍）：正文缩为短句，寻路提示改由「去更新」动作
    # 按钮承接，点后推设置页；6000ms 保留（够点与否第三遍复核）。
    assert 'qsTr("v%1 可用").arg(version)' in code
    assert (
        'qsTr("v%1 可用，前往「设置 → 关于与更新」下载安装").arg(version)' not in code
    )
    assert '{id: "go-update", label: qsTr("去更新")}' in code
    assert "onAction: root._onUpdateAction" in code
    assert "6000" in code
    # Window.window 只许出现在根 Item 的 _onUpdateAction 回调里，
    # Connections 块内不得出现（AGENTS.md 陷阱）。
    connections = re.search(r"Connections\s*\{(.*?)\n    \}", code, flags=re.DOTALL)
    assert connections is not None, "Connections block not found"
    assert "Window.window" not in connections.group(1)
    assert "function _onUpdateAction(actionId) {" in code
    for forbidden in (
        "pauseTypingFromWindowDeactivate",
        "navigationItems",
        "defaultPage",
    ):
        assert forbidden not in code, f"notifier must not reference {forbidden}"


def test_main_shell_only_holds_window_props_and_wiring():
    code = _code(_read(MAIN))
    assert "FluentWindow {" in code
    assert "width: 1024" in code
    assert "height: 780" in code
    assert "minimumWidth: 560"  # ADR-817 窄窗重排 in code
    assert "minimumHeight: 440" in code  # ADR-825 短窗重排
    assert 'title: appBridge ? appBridge.windowTitle : "TypeType"' in code
    assert (
        "property alias appNotificationManager: globalNotifier.notificationManager"
        in code
    )
    assert "onActiveChanged" in code
    assert "pauseTypingFromWindowDeactivate" in code
    assert "MainGlobalNotifier {" in code
    assert "id: globalNotifier" in code
    assert "anchors.fill: parent" in code
    assert "navigationItems: mainNavigation.items" in code
    assert "MainNavigation {" in code
    assert "id: mainNavigation" in code
    assert 'defaultPage: Qt.resolvedUrl("pages/TypingPage.qml")' in code
    for forbidden in (
        "AppNotificationManager {",
        "onUpdateCheckFinished",
        "发现新版本",
        'title: qsTr("跟打")',
        'title: qsTr("载文")',
        'title: qsTr("设置")',
        "ic_fluent_keyboard_20_regular",
    ):
        assert forbidden not in code, f"Main must no longer hold {forbidden}"
