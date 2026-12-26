"""ADR-831：侧边导航键盘收口（单 Tab 停点 + 方向键移焦 + Enter 激活）。

五项导航此前各占一个 Tab 站、Up/Down/Home/End 无人接，键盘
穿过侧栏要连按五次 Tab（离屏探针实证：聚焦首项四键焦点纹丝
不动，Tab 序列逐项停）；Enter 也不激活（QQC Button 原生只有
Space）。改与 Segmented（ADR-792）/ ListView（ADR-829）同
口径：整组单停点（roving，跟随上次获焦项，页面切换后回到
当前页项、无当前页项落首项）、Up/Down/Home/End 组内移焦只
移焦不激活、Enter 补激活、折叠态获焦出标题提示。停点赋值
延到下一 tick——焦点转移同 tick 内改旧焦点项的
activeFocusOnTab 会被吞、绑定滞后一项成双停点（探针实证）。
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BAR = (ROOT / "RinUI/components/Navigation/NavigationBar.qml").read_text(
    encoding="utf-8"
)
ITEM = (ROOT / "RinUI/components/Navigation/NavigationItem.qml").read_text(
    encoding="utf-8"
)


def test_single_roving_tab_stop():
    # 项侧直读停点状态绑定，不再无条件进 Tab 链
    assert "activeFocusOnTab: navigationBar._navStopItem === navigationItems" in ITEM
    assert "activeFocusOnTab: true" not in ITEM
    # 获焦记为停点（roving），页面切换/定义变化重解析到当前页项
    assert "navigationBar.deferNavStop(navigationItems)" in ITEM
    assert "onCurrentPageChanged: Qt.callLater(resolveNavStop)" in BAR
    assert "onNavigationItemsChanged: Qt.callLater(resolveNavStop)" in BAR
    assert "function resolveNavStop()" in BAR
    assert "items[i].highlighted" in BAR


def test_stop_assignment_deferred_past_focus_transition():
    # 同 tick 赋值会被吞成双停点，赋值一律 callLater
    assert "function deferNavStop(item)" in BAR
    assert "Qt.callLater(function() { _navStopItem = item })" in BAR
    # 移焦先行、停点后记
    assert "items[target].focusButton()" in BAR
    assert "deferNavStop(items[target])" in BAR


def test_arrow_home_end_move_focus_without_activating():
    for key in ("Qt.Key_Up", "Qt.Key_Down", "Qt.Key_Home", "Qt.Key_End"):
        assert key in BAR
    # 两端钳制不回绕（ListView 口径）
    assert "Math.max(0, index - 1)" in BAR
    assert "Math.min(items.length - 1, index + 1)" in BAR
    # Alt/Meta 不接，处理了才 accepted
    assert "Qt.AltModifier | Qt.MetaModifier" in BAR
    assert "navigationBar.moveNavFocus(navigationItems, event.key," in ITEM
    # 移焦带 TabFocusReason，焦点环随行（FocusIndicator 只认 Tab 获焦）
    assert "itemBtn.forceActiveFocus(Qt.TabFocusReason)" in ITEM


def test_enter_activates_like_click():
    # 激活本体单点，鼠标与 Enter 共用；Space 原生不变（不吞）
    assert "function activateItem()" in ITEM
    assert "onClicked: navigationItems.activateItem()" in ITEM
    # ADR-832：Enter 分支收口到 RinUI Button 基类单点，导航项
    # 不再重复接（防双触发），click() 落 onClicked -> activateItem
    assert "event.key === Qt.Key_Return" not in ITEM
    assert "navigationItems.activateItem()" in ITEM
    assert "Qt.Key_Space" not in ITEM


def test_collapsed_focus_shows_title_tooltip():
    # 折叠态只剩图标，键盘获焦须出标题（与折叠钮同口径）
    assert "itemBtn.hovered || itemBtn.activeFocus" in ITEM
