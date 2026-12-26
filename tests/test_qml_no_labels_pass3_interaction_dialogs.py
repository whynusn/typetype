"""“布局自己会说话”新主线 R4 第三遍（交互：ADR-442）——静态契约测试。

只动交互，不动功能逻辑、不动文案（R4 第三遍：焦点顺序、键盘可达、
反馈时序、三种状态）。本文件锁死两下钻弹窗（RepoConfigDialog 订阅源
配置 / SourceInfoDialog 源详情）的交互接线，行为断言由 ui-probe
组件场景（钉扎提交进行中、源刷新进行中）与 app 场景（Tab 走查、
焦点回归）覆盖：

1. 拒绝按钮点下后消失 → 焦点落到信任行剩下的「信任」按钮（回头路
   本身就是焦点去向）。
2. 信任确认后按钮组消失 → 摘要回包到 _setRepo 时焦点回落到启用开关；
   两点击回路中回到 pending / 拒绝态时按钮仍在、标志保留。
3. 钉扎提交进行中：钉扎/清除按钮禁用 + 输入框只读；回包两路
   （_setRepo 成功 / onReposLoadFailed 失败）清标志。
4. 删除确认取消 / Esc 后焦点回到删除按钮。
5. 源详情「立即刷新这个源」进行中：按钮禁用 + 转圈；进行中状态由
   后端既有 refreshingFederatedSources 派生（组头刷新动画同款口径），
   不另立本地标志。
6. 附带修复 J6：SubscriptionsDialog 的 manageRequested 四路发射点
   补齐第 4 参（H10 加 focusTakenDown 后少传一参，信号根本不发）。
7. 附带修复 J8：订阅行点按的 `index` 未定义（Qt 6 required property
   规则）——行空白处点按自 ADR-439 起就是断的，ui_probe 实测复现。
"""

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
COMP_DIR = REPO_ROOT / "src/qml/components"
REPO_CONFIG = COMP_DIR / "RepoConfigDialog.qml"
SOURCE_INFO = COMP_DIR / "SourceInfoDialog.qml"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# 1. 拒绝：按钮消失后焦点落到「信任」按钮（J1）
# ---------------------------------------------------------------------------


def test_reject_click_moves_focus_to_trust_button():
    """点「拒绝」后焦点去向：拒绝按钮只在 pending 时出现，点下后
    消失；焦点直接落到信任行剩下的「信任」按钮（ADR-441 E11 的回头路）。"""
    code = _read(REPO_CONFIG)
    reject_at = code.index('objectName: "trustRejectButton"')
    reject_body = code[reject_at : code.index("ToolTip {", reject_at)]
    assert "root._trustRejected = true" in reject_body
    assert "trustConfirmButton.forceActiveFocus()" in reject_body
    # 先立标志、再送焦点、最后调后端（H10 的时序不变）。
    assert reject_body.index("root._trustRejected = true") < reject_body.index(
        "trustConfirmButton.forceActiveFocus()"
    )
    assert reject_body.index(
        "trustConfirmButton.forceActiveFocus()"
    ) < reject_body.index("appBridge.rejectRepoTrust(root.repoUrl)")


# ---------------------------------------------------------------------------
# 2. 信任确认：按钮组消失后焦点回落到启用开关（J2）
# ---------------------------------------------------------------------------


def test_trust_confirm_remembers_focus_return():
    """点「信任」即记焦点回落；摘要回包到 _setRepo 时，按钮组消失
    才回落到启用开关，两点击回路中回到 pending / 拒绝态时标志保留。"""
    code = _read(REPO_CONFIG)
    assert "property bool _trustFocusReturn: false" in code
    # 点下即记（在调后端之前）。
    confirm_at = code.index('objectName: "trustConfirmButton"')
    confirm_body = code[confirm_at : code.index("ToolTip {", confirm_at)]
    assert "root._trustFocusReturn = true" in confirm_body
    assert confirm_body.index("root._trustFocusReturn = true") < confirm_body.index(
        "appBridge.confirmRepoTrust(root.repoUrl)"
    )
    # 回落逻辑在 _setRepo（摘要回写的唯一入口，H10 的 _trustRejected
    # 生命周期同款位置）：按钮消失才清标志、才送焦点。
    set_repo = code[
        code.index("function _setRepo(repo)") : code.index(
            "function _pinFormatErrorFor"
        )
    ]
    assert "if (root._trustFocusReturn)" in set_repo
    assert 'var buttonsGone = !(trustState === "pending"' in set_repo
    assert '(root._trustRejected && trustState === "unverified")' in set_repo
    assert "root._trustFocusReturn = false" in set_repo
    assert "if (trustConfirmButton.activeFocus)" in set_repo
    assert "enableRepoSwitch.forceActiveFocus()" in set_repo
    # 启用开关有 id + objectName（焦点落点锚点）；关窗清标志。
    assert "id: enableRepoSwitch" in code
    assert 'objectName: "repoConfigEnableSwitch"' in code
    closed = code[code.index("onClosed:") : code.index("Connections {")]
    assert "root._trustFocusReturn = false" in closed


# ---------------------------------------------------------------------------
# 3. 钉扎提交进行中：按钮禁用 + 输入框只读（J3）
# ---------------------------------------------------------------------------


def test_pin_apply_sets_applying_flag_after_validation():
    """钉扎提交进行中标志：格式通过后才置（非法输入不调后端，
    H7 守卫顺序不变）；清除钉扎同一后端路径，同款处理。"""
    code = _read(REPO_CONFIG)
    assert "property bool _pinApplying: false" in code
    apply = code[
        code.index("function _applyPin()") : code.index("function _clearPin()")
    ]
    assert "root._pinApplying = true" in apply
    # 置标志在格式校验与空值拦截之后、调后端之前。
    assert apply.index(
        "root._pinFormatError = root._pinFormatErrorFor(ref)"
    ) < apply.index("root._pinApplying = true")
    assert apply.index("root._pinApplying = true") < apply.index(
        "appBridge.setRepoPinnedRef(root.repoUrl, ref)"
    )
    clear = code[
        code.index("function _clearPin()") : code.index("// 打开时重新匹配摘要")
    ]
    assert "root._pinApplying = true" in clear
    assert clear.index("root._pinApplying = true") < clear.index(
        "appBridge.setRepoPinnedRef(root.repoUrl, "
    )


def test_pin_applying_cleared_on_both_reply_paths():
    """进行中标志的回包两路：成功（摘要回写 _setRepo）与失败
    （onReposLoadFailed）都清掉，不会卡死在禁用态。"""
    code = _read(REPO_CONFIG)
    set_repo = code[
        code.index("function _setRepo(repo)") : code.index(
            "function _pinFormatErrorFor"
        )
    ]
    assert "root._pinApplying = false" in set_repo
    failed_at = code.index("function onReposLoadFailed(message)")
    failed_body = code[failed_at : code.index("}", failed_at) + 1]
    assert "root._pinError = message" in failed_body
    assert "root._pinApplying = false" in failed_body


def test_pin_controls_locked_while_applying():
    """提交中锁定：钉扎/清除按钮禁用、输入框只读（只读仍可获焦，
    焦点不丢；失败重开时标志已清，自动恢复可编辑）。"""
    code = _read(REPO_CONFIG)
    apply_at = code.index('objectName: "pinRefApplyButton"')
    apply_body = code[
        apply_at : code.index("}", code.index("onClicked:", apply_at)) + 1
    ]
    assert "enabled: !root._pinApplying" in apply_body
    field_at = code.index("id: pinRefInput")
    field_body = code[field_at : code.index("RowLayout {", field_at)]
    assert "readOnly: root._pinApplying" in field_body
    clear_at = code.index('objectName: "pinRefClearButton"')
    clear_body = code[
        clear_at : code.index("}", code.index("onClicked:", clear_at)) + 1
    ]
    assert "enabled: !root._pinApplying" in clear_body


# ---------------------------------------------------------------------------
# 4. 删除确认：取消 / Esc 后焦点回到删除按钮（J4）
# ---------------------------------------------------------------------------


def test_delete_confirm_reject_returns_focus_to_delete_button():
    """删除确认弹窗取消 / Esc 后焦点回到打开它的删除按钮
    （确认弹窗关掉后焦点无默认去向，不锁死会滑到对话框根）。"""
    code = _read(REPO_CONFIG)
    assert "id: deleteRepoButton" in code
    assert 'objectName: "repoConfigDeleteButton"' in code
    # 嵌套确认弹窗有 objectName（ui_probe 断言其 visible 关窗态的锚点；
    # 内容节点关窗后仍在对象树里，exists 断言不适用）。
    assert 'objectName: "removeConfirmDialog"' in code
    confirm_at = code.index("id: removeConfirmDialog")
    confirm_body = code[confirm_at:]
    assert "onRejected: deleteRepoButton.forceActiveFocus()" in confirm_body
    # 确认仍是接受即删并关窗（onAccepted 路径不变）。
    assert "appBridge.removeRepo(root.repoUrl)" in confirm_body
    assert "root.close()" in confirm_body


# ---------------------------------------------------------------------------
# 5. 源详情：刷新进行中由后端状态派生（K1）
# ---------------------------------------------------------------------------


def test_source_info_refresh_busy_derived_from_bridge():
    """「立即刷新这个源」进行中状态不另立本地标志：由后端既有
    refreshingFederatedSources 派生（组头刷新动画同款口径；适配器在
    完成/失败/超时三路都清状态，按钮不会卡死在禁用态）。"""
    code = _read(SOURCE_INFO)
    assert "readonly property bool _refreshing:" in code
    refreshing = code[
        code.index("readonly property bool _refreshing:") : code.index(
            "signal manageRepoRequested"
        )
    ]
    assert "appBridge.refreshingFederatedSources" in refreshing
    assert (
        "appBridge.refreshingFederatedSources.indexOf(root.authority) !== -1"
        in refreshing
    )
    # mock bridge 未定义该属性时守卫回落为 false（组件场景不断言
    # visible，只断言派生属性与按钮使能）。
    assert (
        "? appBridge.refreshingFederatedSources.indexOf(root.authority) !== -1"
        in refreshing
    )
    assert ": false" in refreshing


def test_source_info_refresh_locked_while_refreshing():
    """刷新进行中：按钮禁用防重复点 + 行内转圈（占位 20 px，
    出现/消失不推挤后面的按钮）。"""
    code = _read(SOURCE_INFO)
    assert "id: refreshSourceButton" in code
    button_at = code.index('objectName: "sourceInfoRefreshButton"')
    button_body = code[
        button_at : code.index("}", code.index("onClicked:", button_at)) + 1
    ]
    assert "enabled: !root._refreshing" in button_body
    assert "appBridge.refreshFederatedSource(root.authority)" in button_body
    spinner_at = code.index('objectName: "sourceInfoRefreshSpinner"')
    spinner_body = code[spinner_at : code.index("}", spinner_at) + 1]
    assert "running: root._refreshing" in spinner_body
    assert "visible: running" in spinner_body


# ---------------------------------------------------------------------------
# 6. Esc 关窗：H9 同款接线（J7）
# ---------------------------------------------------------------------------


def test_dialogs_escape_to_close_wired_like_h9():
    """两下钻弹窗此前无 Esc 关窗：RinUI Dialog 默认 closePolicy 是
    NoAutoClose，Esc 按下毫无反应（探针核实：嵌套确认弹窗 Esc 后仍
    可见）。本遍补 H9 同款三件套——打开即获焦点 + CloseOnEscape +
    内容根 Keys 兜底；嵌套确认弹窗同款（内容无可聚焦子项，Keys 兜底
    不适用，只补 closePolicy）。"""
    for path in (REPO_CONFIG, SOURCE_INFO):
        code = _read(path)
        assert "focus: true" in code
        assert "closePolicy: QQC.Popup.CloseOnEscape" in code
        assert (
            "Keys.onEscapePressed: function(event) { if (event.modifiers !== Qt.NoModifier && event.modifiers !== Qt.KeypadModifier) return; root.close(); event.accepted = true }"
            in code
        )
    # 嵌套删除确认弹窗：closePolicy 同款；内容只有一个 Text（无可聚焦
    # 子项），Keys 兜底不适用、不加。
    code = _read(REPO_CONFIG)
    confirm_at = code.index("id: removeConfirmDialog")
    confirm_body = code[confirm_at:]
    assert "closePolicy: QQC.Popup.CloseOnEscape" in confirm_body
    assert confirm_body.count("Keys.onEscapePressed") == 0


# ---------------------------------------------------------------------------
# 7. 回归守卫：H2/H10 接线与关窗语义不受本遍影响
# ---------------------------------------------------------------------------


def test_h2_trust_guide_wiring_untouched():
    """H2 信任引导原样保留：focusTrust 且 pending 时摘要到达即聚焦
    「信任」按钮；_trustRejected 生命周期（回到非 unverified 即清）
    原样保留。"""
    code = _read(REPO_CONFIG)
    assert 'if (root.focusTrust && (repos[i].trust_state || "") === "pending")' in code
    assert "trustConfirmButton.forceActiveFocus()" in code
    assert 'if (repo && (repo.trust_state || "") !== "unverified")' in code
    assert "root._trustRejected = false" in code


def test_dialog_close_semantics_untouched():
    """两弹窗的 root.close() 关窗路径：RepoConfigDialog 恰好两处——
    内容根 Esc 处理器（J7，H9 同款）与删除确认接受；SourceInfoDialog
    恰好两处——内容根 Esc 处理器（J7）与「管理所属订阅」转场。
    本遍不加别的关窗路径。"""
    expectations = {
        REPO_CONFIG: ("Keys.onEscapePressed", "onAccepted"),
        SOURCE_INFO: ("Keys.onEscapePressed", "manageRepoRequested"),
    }
    for path, markers in expectations.items():
        code = _read(path)
        assert code.count("root.close()") == 2, (
            f"{path.name} 的 root.close() 须恰好 2 处"
        )
        esc_at = code.index("Keys.onEscapePressed")
        assert code.index("root.close()", esc_at) < code.index(
            "event.accepted = true", esc_at
        )
        assert markers[1] in code


# ---------------------------------------------------------------------------
# 8. 附带修复：SubscriptionsDialog 的 manageRequested 参差（J6）
# ---------------------------------------------------------------------------


def _manage_requested_arg_counts(code: str) -> list[int]:
    """扫出全部 manageRequested( 发射点的顶层实参数（信号声明与
    onManageRequested 接线不计入）：按括号配对切出调用文本，再按
    顶层逗号计数。"""
    counts = []
    needle = "manageRequested("
    start = 0
    while True:
        at = code.find(needle, start)
        if at < 0:
            return counts
        depth = 0
        commas = 0
        i = at + len(needle) - 1
        while i < len(code):
            ch = code[i]
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    break
            elif ch == "," and depth == 1:
                commas += 1
            i += 1
        counts.append(commas + 1)
        start = i + 1


def test_subscriptions_manage_requested_arity():
    """附带修复（J6）：manageRequested 是 4 参信号（H10 加
    focusTakenDown），少传一参 QML 报 "Insufficient arguments"、
    信号根本不发——行点按、键盘 Enter、「去确认」「管理」四路自
    H10 起全断，只有已下架徽章（4 参）能进管理。本遍补齐 4 处，
    此测试锁死全部 5 个发射点均为 4 参。"""
    subs = REPO_ROOT / "src/qml/components" / "SubscriptionsDialog.qml"
    code = _read(subs)
    assert (
        "signal manageRequested(string repoId, string url, bool focusTrust, bool focusTakenDown)"
        in code
    )
    counts = _manage_requested_arg_counts(code)
    # 声明 1 处 + 发射点 5 处，共 6 处，须全部为 4 参。
    assert len(counts) == 6, f"声明 + 发射点须恰好 6 处，实际 {counts}"
    assert all(n == 4 for n in counts), f"全部须为 4 参，实际 {counts}"
    # 「去确认」仍带 focusTrust=true（H2 引导落点不丢）。
    assert "row.url, true, false)" in code
    # 已下架徽章仍带 focusTakenDown=true（H10 高亮不丢）。
    assert "row.url, false, true)" in code


# ---------------------------------------------------------------------------
# 9. 附带修复：订阅行点按的 index 未定义（J8）
# ---------------------------------------------------------------------------


def test_subscription_row_click_index_declared():
    """附带修复（J8）：delegate 声明了 required property var modelData，
    Qt 6 即收回隐式的 index 上下文属性——行点按 onClicked 里的
    `repoList.currentIndex = index` 抛 ReferenceError，整行点按自
    ADR-439 起就是断的（ui_probe 实测：点行只报 212 行错、管理弹窗
    打不开；行为断言由 app 场景覆盖）。本遍显式声明 index。"""
    subs = REPO_ROOT / "src/qml/components" / "SubscriptionsDialog.qml"
    code = _read(subs)
    delegate_at = code.index('objectName: "subscriptionRow"')
    delegate_head = code[
        delegate_at : code.index("readonly property string url", delegate_at)
    ]
    assert "required property var modelData" in delegate_head
    assert "required property int index" in delegate_head
    # 行点按仍用 index 同步键盘焦点行，再进管理（4 参，J6 同款）。
    row_mouse = code[
        code.index("id: rowMouse") : code.index(
            "RowLayout {", code.index("id: rowMouse")
        )
    ]
    assert "repoList.currentIndex = index" in row_mouse
    assert "repoList.forceActiveFocus()" in row_mouse
    # ADR-725：repo_id 只认 string，异形回落空串。
    assert (
        'root.manageRequested(typeof row.modelData.repo_id === "string" ? row.modelData.repo_id : "", row.url, false, false)'
        in row_mouse
    )
