"""“布局自己会说话”新主线——R4 第三遍收尾：组头刷新 / 详情按钮的键盘等价（ADR-444）静态契约测试。

ADR-439 收口时 I5 明确留待后续：组头刷新 / 详情按钮（面板 delegate 内）
键盘够不到；delegate 内按钮进 Tab 链会打乱 H9 的“列表整体进出”Tab 模型，
等价键位需另立决策。本轮的决策是行内快捷键（不等价进 Tab 链）：列表持有
键盘焦点时，R = 刷新当前行所属源，I = 打开当前行所属源的详情。

本文件锁死接线契约；行为由新 app 场景 app-open-library-group-shortcuts
覆盖（真实客户端、内置离线仓库）：组头行按 R 后条目行出现「刚检查，
内容无变化」（刷新成功的持久证据），组头行按 I 打开源详情弹窗、Esc 关窗。

1. R / I 接线：列表 Keys.onPressed 分发到两个新函数，调用后 accept。
2. R 的守卫与组头刷新按钮 enabled 绑定同款（列表加载中 / 该源正在刷新时不发请求）。
3. I 无守卫（详情按钮本身常时可用）。
4. 三种行通用：组头/条目/历史都带 rowGroupKey，焦点落在哪一行都能对所属源操作。
5. Tab 链不动（H9 模型）：两个组头按钮不进 Tab 链，列表仍整体进出。
6. 修饰键守卫：Ctrl/Alt/Meta 组合不吞；Shift+R 仍是 R。
7. 零新增文案：新函数与处理器里无 qsTr，两个按钮的 ToolTip 原文不动。
8. 无当前行时空操作，不抛错。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
PANEL = REPO_ROOT / "src/qml/components/RepoEntriesPanel.qml"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code(source: str) -> str:
    """去掉 // 行注释与 /* */ 块注释后的代码体。"""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


def _func_body(code: str, name: str) -> str:
    """取 `function <name>() { ... }` 的函数体（含起止花括号，花括号计数配对）。"""
    start = code.index(f"function {name}()")
    open_idx = code.index("{", start)
    depth = 0
    for idx in range(open_idx, len(code)):
        if code[idx] == "{":
            depth += 1
        elif code[idx] == "}":
            depth -= 1
            if depth == 0:
                return code[open_idx : idx + 1]
    raise AssertionError(f"函数 {name} 的花括号未配对")


def _handler_body(code: str) -> str:
    """取列表 Keys.onPressed 处理器的函数体。"""
    start = code.index("Keys.onPressed:")
    open_idx = code.index("{", start)
    depth = 0
    for idx in range(open_idx, len(code)):
        if code[idx] == "{":
            depth += 1
        elif code[idx] == "}":
            depth -= 1
            if depth == 0:
                return code[open_idx : idx + 1]
    raise AssertionError("Keys.onPressed 处理器花括号未配对")


# ---------------------------------------------------------------------------
# 1. R / I 接线：列表 Keys.onPressed 分发到两个新函数
# ---------------------------------------------------------------------------


def test_group_shortcuts_dispatched_from_list_keys():
    """列表 Keys.onPressed 接 R/I：R 刷新当前行所属源，I 打开其详情，调用后 accept。"""
    code = _code(_read(PANEL))
    assert "function _refreshCurrentRowGroup()" in code
    assert "function _openCurrentRowSourceInfo()" in code
    handler = _handler_body(code)
    assert "event.key === Qt.Key_R" in handler
    assert "event.key === Qt.Key_I" in handler
    assert "root._refreshCurrentRowGroup()" in handler
    assert "root._openCurrentRowSourceInfo()" in handler
    # 两个按键入口各恰好一处，分发后 accept（不冒泡到祖先）。
    assert code.count("root._refreshCurrentRowGroup()") == 1
    assert code.count("root._openCurrentRowSourceInfo()") == 1
    assert handler.count("event.accepted = true") == 2
    # R/I 之外的键不接、不 accept（搜索框等处不受影响，专用处理器不受干扰）。
    assert "} else if (event.key === Qt.Key_I) {" in handler


def test_refresh_shortcut_mirrors_button_guard():
    """R 的守卫与组头刷新按钮 enabled 绑定同款：列表加载中、该源正在刷新时不发请求。"""
    code = _code(_read(PANEL))
    body = _func_body(code, "_refreshCurrentRowGroup")
    assert "root._currentRowInfo()" in body
    assert "info.groupKey" in body
    assert "if (root.loading || root._isRefreshingKey(info.groupKey)) return" in body
    assert "root.refreshSourceRequested(info.groupKey)" in body
    # 按钮侧的 enabled 绑定原样（守卫单一事实源：同一判定，两处同款）。
    assert "enabled: !headerRect.refreshing && !root.loading" in code


def test_info_shortcut_has_no_guard():
    """I 无守卫：详情按钮本身常时可用，键盘等价同样直达。"""
    code = _code(_read(PANEL))
    body = _func_body(code, "_openCurrentRowSourceInfo")
    assert "root._currentRowInfo()" in body
    assert "info.groupKey" in body
    assert "root.sourceInfoRequested(info.groupKey)" in body
    assert "root.loading" not in body
    assert "_isRefreshingKey" not in body


def test_shortcuts_work_from_any_row_kind():
    """三种行通用：组头/条目/历史都经 _currentRowInfo() 取所属组，Loader 统一暴露 rowGroupKey。"""
    code = _code(_read(PANEL))
    # _currentRowInfo 一次性读出三种行的身份（ADR-439 H9 接线）。
    info_body = _func_body(code, "_currentRowInfo")
    # ADR-725：kind/groupKey 只认 string，异形回落空串（合法语义不变）。
    assert 'kind: typeof item.rowKind === "string" ? item.rowKind : ""' in info_body
    assert (
        'groupKey: typeof item.rowGroupKey === "string" ? item.rowGroupKey : ""'
        in info_body
    )
    # delegate 根 Loader 统一暴露 rowGroupKey（三种行组件共用）。
    assert 'readonly property string rowGroupKey: model.groupKey || ""' in code
    # 两个新函数都只依赖 _currentRowInfo，不按行种分支。
    for name in ("_refreshCurrentRowGroup", "_openCurrentRowSourceInfo"):
        body = _func_body(code, name)
        assert "rowKind" not in body
        assert "kind ===" not in body


# ---------------------------------------------------------------------------
# 2. Tab 链与修饰键：H9 模型不动，Ctrl/Alt/Meta 不吞
# ---------------------------------------------------------------------------


def test_group_buttons_stay_out_of_tab_chain():
    """两个组头按钮不进 Tab 链：H9“列表整体进出”模型不动，列表仍整体进出。"""
    code = _code(_read(PANEL))
    # 列表本身的 Tab 接线原样。
    assert "keyNavigationEnabled: true" in code
    assert "activeFocusOnTab: true" in code
    assert "KeyNavigation.backtab: sourceFilterCombo" in code
    # 两个组头按钮块内无 KeyNavigation（不在 Tab 链里）。
    for marker in (
        'objectName: "repoGroupRefresh"',
        'objectName: "repoGroupInfoButton"',
    ):
        at = code.index(marker)
        # 按钮块止于下一个同级 ToolButton/BusyIndicator；取其后 400 字符断言。
        assert "KeyNavigation" not in code[at : at + 400], marker
    # 其余专用按键处理器原样（R/I 是新增，不挤占 Enter/Space/方向键）。
    assert "Keys.onReturnPressed" in code
    assert "Keys.onEnterPressed" in code
    assert "Keys.onSpacePressed" in code
    assert "Keys.onLeftPressed" in code
    assert "Keys.onRightPressed" in code
    assert "Keys.onUpPressed" not in code
    assert code.count("Keys.onDownPressed") == 1  # 仍只是搜索框“Down 进列表”那一处


def test_modifier_guard_lets_ctrl_alt_meta_through():
    """修饰键守卫：Ctrl/Alt/Meta 组合不吞（留给以后）；Shift 除外，Shift+R 仍是 R。"""
    code = _code(_read(PANEL))
    handler = _handler_body(code)
    assert (
        "if ((event.modifiers & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier)) !== 0) return"
        in handler
    )
    assert "Qt.ShiftModifier" not in handler


# ---------------------------------------------------------------------------
# 3. 零新增文案 + 无当前行时空操作
# ---------------------------------------------------------------------------


def test_no_new_visible_text():
    """零新增文案：新函数与处理器里无 qsTr；两个按钮的 ToolTip 原文不动。"""
    code = _code(_read(PANEL))
    for name in ("_refreshCurrentRowGroup", "_openCurrentRowSourceInfo"):
        assert "qsTr" not in _func_body(code, name)
    assert "qsTr" not in _handler_body(code)
    # 刷新按钮 ToolTip 是三元分支（ott-instance 一句、其余一句），两句原文都在；
    # 详情按钮 ToolTip 原文不动。
    assert ': qsTr("只刷新这个源")' in code
    assert 'qsTr("只刷新这个源（内容未变不刷新时间）")' in code
    assert 'text: qsTr("源详情与订阅管理")' in code


def test_no_current_row_is_noop():
    """无当前行时空操作：两个函数都在无 info / 无 groupKey 时直接返回，不抛错。"""
    code = _code(_read(PANEL))
    for name in ("_refreshCurrentRowGroup", "_openCurrentRowSourceInfo"):
        body = _func_body(code, name)
        assert "if (!info || !info.groupKey) return" in body
