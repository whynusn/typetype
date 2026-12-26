"""“布局自己会说话”新主线 R4 第三遍（交互：ADR-439）——静态契约测试。

只动交互，不动功能逻辑、不动文案（R4 第三遍：焦点顺序、键盘可达、
反馈时序、三种状态）。本文件锁死四页的交互接线，行为断言由 ui-probe
组件场景（发现页/订阅管理键盘）与既有 app 场景覆盖：

1. 发现页列表键盘可达：此前 H9 只做了面板列表，发现页列表只能鼠标
   点「订阅」；本遍补方向键浏览 + Enter/Space 订阅 + 焦点环。
2. 订阅管理列表键盘可达：此前列表只能鼠标点行内开关/按钮；本遍补
   方向键浏览 + Enter 管理（pending 行直达信任确认）+ Space 切换启用
   + 焦点环。
3. 添加订阅反馈时序：预览进行中（按钮禁用 + 转圈）与提交中锁定
   （「确定」禁用、URL 输入只读），防重复提交与提交未决时二次 accept。
4. 焦点回归：会消失/禁用的按钮（清除筛选/清除搜索/刷新/错误重试）
   点下后焦点有确定去向，不滑到对话框根/面板根。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
HUB_DIR = REPO_ROOT / "src/qml/hub"
COMP_DIR = REPO_ROOT / "src/qml/components"
DISCOVERY = HUB_DIR / "HubRegistryDiscoveryDialog.qml"
ADD_REPO = HUB_DIR / "HubAddRepoDialog.qml"
SUBSCRIPTIONS = COMP_DIR / "SubscriptionsDialog.qml"
PANEL = COMP_DIR / "RepoEntriesPanel.qml"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code(source: str) -> str:
    """去掉 // 行注释与 /* */ 块注释后的代码体。"""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


# ---------------------------------------------------------------------------
# 1. 发现页：列表键盘可达 + 焦点环 + Enter/Space 订阅
# ---------------------------------------------------------------------------


def test_discovery_list_keyboard_navigation_wired():
    """发现页列表方向键浏览 + Enter/Space 订阅（H9 只做了面板列表）。"""
    code = _read(DISCOVERY)
    # 纵向导航归 keyNavigationEnabled；Tab 进列表；焦点行从首行起。
    assert "keyNavigationEnabled: true" in code
    assert "activeFocusOnTab: true" in code
    assert "KeyNavigation.backtab: sortCombo" in code
    assert "KeyNavigation.tab: discoveryList" in code
    assert "if (discoveryList.currentIndex < 0 && discoveryList.count > 0)" in code
    # 回车（主键盘 + 小键盘）与空格：订阅当前行；上下键留给原生导航。
    assert "Keys.onReturnPressed" in code
    assert "Keys.onEnterPressed" in code
    assert "Keys.onSpacePressed" in code
    assert "Keys.onUpPressed" not in code
    # 文件里唯一的 onDownPressed 是搜索框“Down 进列表”的那一处。
    assert code.count("Keys.onDownPressed") == 1
    assert "discoveryList.forceActiveFocus()" in code
    # Tab 链 pin 住：搜索框 → 标签筛选 → 排序 → 列表。
    assert "KeyNavigation.tab: sortCombo" in code
    assert "KeyNavigation.backtab: tagFilterCombo" in code


def test_discovery_subscribe_current_row_guards():
    """键盘订阅当前行：只对未订阅且不在订阅中的行发订阅；失败行再按即重试。"""
    code = _read(DISCOVERY)
    assert "function _subscribeCurrentRow()" in code
    body = code[code.index("function _subscribeCurrentRow()") :]
    body = body[: body.index("}", body.index("root._subscribeHub(url)")) + 1]
    assert "discoveryList.currentIndex" in body
    assert "root._visibleHubs[idx]" in body
    assert "manifest_url" in body
    # 已订阅 / 正在订阅不做事（不重复发 addRepo）。
    assert 'root._subState(url) === "subscribing"' in body
    assert "root._isSubscribed(url)" in body
    assert "root._subscribeHub(url)" in body
    # 三个按键入口都调同一函数（行为单一事实源）。
    # ADR-839：读屏 Press 是第四个入口，同样调同一函数。
    assert code.count("root._subscribeCurrentRow()") == 4  # 3 按键 + 读屏 Press


def test_discovery_focus_ring_distinct_from_subscribed_state():
    """发现页焦点环与「已订阅」禁用态分离：焦点行描边，焦点在列表不在按钮上。"""
    code = _read(DISCOVERY)
    assert "ListView.isCurrentItem && discoveryList.activeFocus" in code
    assert "rowFocused" in code
    assert "border.color: Theme.currentTheme.colors.primaryColor" in code
    assert "visible: rowFocused" in code
    # delegate 改 Item 包裹（环才能叠在内容上），行高仍由内容决定。
    assert "delegate: Item {" in code
    assert "height: rowCol.implicitHeight" in code
    assert 'objectName: "discoveryHubRow"' in code


def test_discovery_focus_returns_after_transient_buttons():
    """发现页焦点回归：刷新按钮禁用期、清除筛选/清除搜索按钮消失后，
    焦点有确定去向，不滑到对话框根。"""
    code = _read(DISCOVERY)
    assert "property string _focusReturnTarget" in code
    assert "function _maybeRestoreFocus()" in code
    # 刷新点下记目标；索引到达/失败两路都回落焦点。
    assert 'root._focusReturnTarget = "refresh"' in code
    # ADR-725 新增畸形载荷 + 同步抛错两路，同样回落焦点，共四路。
    assert code.count("root._maybeRestoreFocus()") == 4
    # 回落只在焦点已不在对话框内时发生（用户加载期间走开不抢焦点）。
    assert "searchField.activeFocus" in code
    assert "discoveryList.activeFocus" in code
    assert "refreshButton.forceActiveFocus()" in code
    assert "id: refreshButton" in code
    assert 'objectName: "discoveryRefreshButton"' in code
    # 清除筛选 / 清除搜索点下后焦点回搜索框。
    assert code.count("searchField.forceActiveFocus()") == 2  # 清除筛选 + 清除搜索
    clear_at = code.index('objectName: "discoveryClearFiltersButton"')
    clear_body = code[clear_at : code.index("ListView {", clear_at)]
    assert "searchField.forceActiveFocus()" in clear_body


# ---------------------------------------------------------------------------
# 2. 订阅管理：列表键盘可达 + 焦点环 + Enter 管理 / Space 切换启用
# ---------------------------------------------------------------------------


def test_subscriptions_list_keyboard_navigation_wired():
    """订阅管理列表方向键浏览 + Enter 管理 + Space 切换启用。"""
    code = _read(SUBSCRIPTIONS)
    assert "keyNavigationEnabled: true" in code
    assert "activeFocusOnTab: true" in code
    assert "KeyNavigation.backtab: subscriptionAddButton" in code
    assert "KeyNavigation.tab: repoList" in code
    assert "repoList.currentIndex < 0 && repoList.count > 0" in code
    assert "Keys.onReturnPressed" in code
    assert "Keys.onEnterPressed" in code
    assert "Keys.onSpacePressed" in code
    assert "Keys.onUpPressed" not in code
    assert "Keys.onDownPressed" not in code
    assert "root._activateCurrentRow()" in code
    assert "root._toggleCurrentRowEnabled()" in code
    # Tab 链 pin 住：添加订阅 → 列表。
    assert "id: subscriptionAddButton" in code


def test_subscriptions_activate_current_row_routes():
    """Enter 的去向：pending 行直达信任确认（「去确认」的键盘等价），
    其余行打开管理；Space 调与 Switch 同款 setRepoEnabled。"""
    code = _read(SUBSCRIPTIONS)
    assert "function _activateCurrentRow()" in code
    body = code[code.index("function _activateCurrentRow()") :]
    body = body[: body.index("function _toggleCurrentRowEnabled()")]
    assert "root._repos[repoList.currentIndex]" in body
    # ADR-725：repo_id 只认 string，异形回落空串。
    assert (
        'root.manageRequested(typeof row.repo_id === "string" ? row.repo_id : ""'
        in body
    )
    assert '(row.trust_state || "") === "pending"' in body
    toggle = code[code.index("function _toggleCurrentRowEnabled()") :]
    toggle = toggle[: toggle.index("onOpened:")]
    assert "appBridge.setRepoEnabled(row.url" in toggle
    assert "row.enabled !== true" in toggle


def test_subscriptions_focus_ring_and_mouse_sync():
    """订阅管理焦点环与选中态分离；鼠标点行同步键盘焦点行（H9 面板同款）。"""
    code = _read(SUBSCRIPTIONS)
    assert "ListView.isCurrentItem && repoList.activeFocus" in code
    assert "rowFocused" in code
    assert "border.color: Theme.currentTheme.colors.primaryColor" in code
    assert "visible: row.rowFocused" in code
    assert code.count("repoList.forceActiveFocus()") >= 1
    assert code.count("repoList.currentIndex = index") >= 1


# ---------------------------------------------------------------------------
# 3. 添加订阅：预览进行中反馈 + 提交中锁定
# ---------------------------------------------------------------------------


def test_add_repo_preview_feedback_timing():
    """预览进行中：按钮禁用防重复点 + 转圈占位；结果到达即恢复。"""
    code = _read(ADD_REPO)
    assert "property bool _previewing: false" in code
    # 预览按钮启用条件含“不在预览中”；点下即置进行中。
    preview_at = code.index('objectName: "previewRepoButton"')
    preview_body = code[
        preview_at : code.index('objectName: "addRepoBrowseRegistryButton"', preview_at)
    ]
    assert "!root._previewing" in preview_body
    # ADR-853：预览派发抽 _startPreview（按钮与预填自动
    # 预览共用），点下即置进行中在该函数体内。
    assert "onClicked: root._startPreview()" in preview_body
    start = code.index("function _startPreview()")
    start_body = code[start : code.index("onOpened:", start)]
    assert "root._previewing = true" in start_body
    # 转圈由 _previewing 驱动；结果到达（成功或失败）即清掉。
    assert "running: root._previewing" in code
    # onOpened + 结果到达 + ADR-725 同步抛错清标志，共三处。
    assert code.count("root._previewing = false") == 3
    # 打开对话框即全新预览态。
    opened = code[code.index("onOpened:") : code.index("onAccepted:")]
    assert "root._previewing = false" in opened


def test_add_repo_submit_lock_while_awaiting():
    """提交中锁定：「确定」禁用、URL 输入只读；失败重开自动恢复。"""
    code = _read(ADD_REPO)
    ok_at = code.index('objectName: "addRepoOkButton"')
    ok_body = code[ok_at:]
    assert "enabled: !root._awaitingAdd" in ok_body
    field_at = code.index("id: addRepoUrlField")
    field_body = code[field_at : code.index("RowLayout {", field_at)]
    assert "readOnly: root._awaitingAdd" in field_body
    # 等待中 _submitUrl 返回 false：提交中的回车/确定不再触发 accept()，
    # 对话框不会在提交未决时被二次 accept 关掉（防重入语义不变）。
    assert "if (root._awaitingAdd) return false" in code


def test_add_repo_directory_rows_stay_tab_reachable():
    """目录行按钮仍是 Tab 可达的 Button（Repeater 内按钮默认进 Tab 链），
    本遍未改目录区结构，只加了预览/提交的时序反馈。"""
    code = _read(ADD_REPO)
    assert 'objectName: "directorySubscribeButton"' in code
    assert 'objectName: "directorySubscribeRetryButton"' in code


# ---------------------------------------------------------------------------
# 4. 面板：加载后焦点回归 + 清除搜索后焦点回归
# ---------------------------------------------------------------------------


def test_panel_focus_returns_after_loading():
    """面板加载后焦点回归：刷新/重试点下记目标，加载结束按结果回落，
    焦点已在面板内时不抢。"""
    code = _read(PANEL)
    assert "property string _focusReturnTarget" in code
    assert "function _panelFocusInside()" in code
    assert "function _maybeRestoreFocus()" in code
    assert "onLoadingChanged: if (!root.loading) root._maybeRestoreFocus()" in code
    # 刷新全部与错误重试点下都记目标。
    assert 'root._focusReturnTarget = "refreshAll"' in code
    assert 'root._focusReturnTarget = "errorRetry"' in code
    assert "id: errorRetryButton" in code
    assert 'objectName: "repoErrorRetryButton"' in code
    # 回落分三路：刷新按钮 / 错误还在回重试 / 错没了回列表或空态按钮。
    assert "repoRefreshAll.forceActiveFocus()" in code
    assert "errorRetryButton.forceActiveFocus()" in code
    assert "groupList.forceActiveFocus()" in code
    assert "emptyAddRepoButton.forceActiveFocus()" in code
    assert "id: emptyAddRepoButton" in code


def test_panel_clear_search_returns_focus():
    """无匹配「清除搜索」点下后焦点回搜索框（按钮随清空隐藏）。"""
    code = _read(PANEL)
    clear_at = code.index('objectName: "repoClearSearchButton"')
    clear_body = code[
        clear_at : code.index("}", code.index("onClicked:", clear_at)) + 1
    ]
    assert "searchField.text = " in clear_body
    assert "searchField.forceActiveFocus()" in clear_body


# ---------------------------------------------------------------------------
# 5. 回归守卫：H9 接线与 H1 关窗语义不受本遍影响
# ---------------------------------------------------------------------------


def test_h9_panel_wiring_untouched():
    """面板 H9 接线原样保留：上下键仍归 keyNavigationEnabled，列表上
    不得另接 onUp/onDown；文件里唯一的 onDownPressed 仍是搜索框那一处。"""
    code = _read(PANEL)
    assert "Keys.onUpPressed" not in code
    assert code.count("Keys.onDownPressed") == 1
    assert "Keys.onReturnPressed" in code
    assert "Keys.onEnterPressed" in code
    assert "Keys.onSpacePressed" in code


def test_h1_dialog_close_semantics_untouched():
    """三个对话框的 root.close() 仍恰好一处且只在 Esc 处理器里
    （H1 订阅不静默关窗语义不变；本遍只加焦点管理，不加关窗路径）。"""
    for path in (DISCOVERY, ADD_REPO, SUBSCRIPTIONS):
        code = _read(path)
        assert code.count("root.close()") == 1, (
            f"{path.name} 的 root.close() 须恰好一处"
        )
        assert code.index("root.close()") > code.index("Keys.onEscapePressed")
