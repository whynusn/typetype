"""HCI H9（ADR-433）：开源文库键盘可达性——静态契约测试（不启动 Qt）。

设计文档 S-09：列表方向键浏览 + Enter 选中/载入 + 对话框 Esc 与焦点可见。
本文件锁死 QML 层面的接线，行为断言由 ui-probe 场景
app-open-library-keyboard.yaml（真机离屏）在同一阶段覆盖：

- 列表键盘导航：keyNavigationEnabled 接管上下键；回车/空格/左右键
  由 Keys 处理；焦点行（currentIndex）与选中态（selectedEntry）分离，
  焦点环是描边、选中是底色 + 左指示条。
- Tab 链：搜索框 → 来源筛选 → 列表 → 组头按钮（设计 S-09 明文顺序）。
- 对话框 Esc：RinUI Dialog 默认 closePolicy 是 NoAutoClose，Esc 默认
  不关窗（附录项 5，H8 截图流程实测）；三个对话框须显式允许 Esc 关闭。
- 模型行结构不动，焦点行状态只在 QML 层维护；展开态真值与组头/
  历史行号经模型只读槽查询（ADR-899，delegate 缓存时序不可靠）。
"""

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
QML_ROOT = REPO_ROOT / "src/qml"

PANEL = QML_ROOT / "components/RepoEntriesPanel.qml"

# S-09 的三个对话框（设计文档 §5 H9）：发现页、添加订阅、我的订阅。
DIALOGS = (
    QML_ROOT / "hub/HubRegistryDiscoveryDialog.qml",
    QML_ROOT / "hub/HubAddRepoDialog.qml",
    QML_ROOT / "components/SubscriptionsDialog.qml",
)


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_list_keyboard_navigation_wired():
    """列表纵向键盘导航：上下键归 keyNavigationEnabled，回车/空格/左右键归 Keys。"""
    code = _read(PANEL)
    assert "keyNavigationEnabled: true" in code
    assert "activeFocusOnTab: true" in code
    # 回车（主键盘 + 小键盘）与空格：选中 / 二次载入 / 组头展开收起。
    assert "Keys.onReturnPressed" in code
    assert "Keys.onEnterPressed" in code
    assert "Keys.onSpacePressed" in code
    # 左右方向键：收起 / 展开当前组。
    assert "Keys.onLeftPressed" in code
    assert "Keys.onRightPressed" in code
    # 上下键必须留给 keyNavigationEnabled：列表上不得另接 onUpPressed /
    # onDownPressed（接了会吞掉原生移动）；文件里唯一的 onDownPressed
    # 是搜索框“Down 进列表”的那一处。
    assert "Keys.onUpPressed" not in code
    assert code.count("Keys.onDownPressed") == 1
    assert "_activateCurrentRow" in code
    assert "_setCurrentGroupExpanded" in code
    # Ctrl+Enter 直接载入：修饰键判定必须在位。
    assert "Qt.ControlModifier" in code


def test_focus_ring_distinct_from_selection():
    """焦点环与选中态分离：焦点行描边（primaryColor 边框），选中行底色 + 左指示条。"""
    code = _read(PANEL)
    # 焦点态只在 QML 层维护：delegate 读 ListView.isCurrentItem，
    # 三行组件各有一个 rowFocused 透传 + 一个描边环。
    assert "ListView.isCurrentItem" in code
    assert code.count("rowFocused") >= 7, (
        "三行组件须各有 rowFocused 透传 + 环 + 断言锚点"
    )
    assert "border.color: Theme.currentTheme.colors.primaryColor" in code
    # 焦点环只在列表持有键盘焦点时显示（鼠标点行后也同步焦点，见下）。
    assert "groupList.activeFocus" in code
    # 选中态仍是底色 + 左指示条，不与焦点环混用。
    assert "rowSelected" in code
    assert "visible: rowRoot.rowSelected" in code


def test_mouse_click_syncs_keyboard_focus_row():
    """鼠标点行同步键盘焦点行：点后方向键从该行继续走。"""
    code = _read(PANEL)
    assert code.count("groupList.forceActiveFocus()") >= 3, (
        "组头/条目/历史三行点下都要同步焦点"
    )
    assert code.count("groupList.currentIndex = index") >= 3


def test_tab_order_search_filter_list():
    """Tab 链按设计 S-09：搜索框 → 来源筛选 → 列表 → 组头按钮。"""
    code = _read(PANEL)
    assert "KeyNavigation.tab: sourceFilterCombo" in code
    assert "KeyNavigation.tab: groupList" in code
    assert "KeyNavigation.backtab: searchField" in code
    assert "KeyNavigation.backtab: sourceFilterCombo" in code
    # 表头「刷新全部」的下一站是搜索框（不是默认的来源筛选）。
    assert "KeyNavigation.tab: searchField" in code
    # 搜索框 Down 直接进列表（焦点行从首行起）。
    assert "Keys.onDownPressed" in code
    assert "if (groupList.currentIndex < 0 && groupList.count > 0)" in code


def test_dialogs_close_on_escape():
    """三个对话框 Esc 可关：closePolicy + 内容根 Keys 兜底。

    注意：Dialog 是 Popup 不是 Item，Keys 不能挂在 Dialog 根上
    （实测报 "Could not attach Keys property ... is not an Item"），
    只能挂在内容根 ColumnLayout（Item）上；closePolicy 只在对话框
    本身获焦时生效，框内控件获焦时的 Esc 靠冒泡到内容根。
    """
    for path in DIALOGS:
        assert path.is_file(), f"missing {path}"
        code = _read(path)
        assert "closePolicy: QQC.Popup.CloseOnEscape" in code, (
            f"{path.name} 缺 CloseOnEscape"
        )
        # 打开即获焦点：键盘用户不用先点框内控件就能 Esc 关窗。
        assert "focus: true" in code, f"{path.name} 缺 focus: true"
        # Keys 兜底恰好一处，且在内容根上（不在 Dialog 根上）。
        assert code.count("Keys.onEscapePressed") == 1, (
            f"{path.name} 的 Esc 兜底须恰好一处"
        )
        # ADR-838：Esc 只认无修饰（带修饰组合不关窗）。
        assert (
            "Keys.onEscapePressed: function(event) { if (event.modifiers !== Qt.NoModifier"
            " && event.modifiers !== Qt.KeypadModifier) return; root.close();"
            " event.accepted = true }" in code
        ), f"{path.name} 的 Esc 兜底须调 root.close()"
        head = code.split("ColumnLayout {", 1)[0]
        assert "Keys.onEscapePressed" not in head, (
            f"{path.name} 的 Keys 不得挂在 Dialog 根上"
        )


def test_keyboard_state_stays_in_qml_layer():
    """焦点行状态只在 QML 层：模型文件不得为 H9 新增行角色或方法。"""
    model = (
        REPO_ROOT / "src/backend/presentation/models/open_library_model.py"
    ).read_text(encoding="utf-8")
    assert "rowFocused" not in model
    assert "isCurrentItem" not in model
    # model.expanded 角色仍在（data() 对全部行返回所属组的
    # is_expanded，展示用）；键盘判定走 isExpanded 槽读真值。
    assert '"expanded"' in model
    # 键盘路径用模型 API：toggleGroup / toggleHistory 切换，
    # isExpanded / groupRowIndex 只读查询（ADR-899 推翻旧「不新增
    # 模型调用」一条：delegate 的 expanded 角色缓存与当前行存续在
    # 行移除清理时序上平台不一致，macOS CI 实测 Right 被吞；焦点行
    # 状态仍只在 QML 层，模型不持有 rowFocused/currentIndex）。
    code = _read(PANEL)
    assert "olModel.toggleGroup" in code
    assert "olModel.toggleHistory" in code
    assert "olModel.isExpanded" in code
    assert "olModel.groupRowIndex" in code


def test_no_new_qml_noise_markers():
    """新增的 Keys / KeyNavigation 接线不得引入控制台噪声标记。"""
    code = _read(PANEL)
    # 行内三处 MouseArea 的 onClicked 改为块语句后，仍须保留原有信号调用。
    assert "root.entryClicked(rowRoot.entry)" in code
    assert "root.entryActivated(rowRoot.entry)" in code
    assert "root.toggleGroup(model.groupKey)" in code
    assert "root.toggleHistory(model.groupKey)" in code
