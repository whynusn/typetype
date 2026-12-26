"""HCI H11（ADR-435）：P2 polish 下——目标放大、加载骨架、状态展开、Toast 加去向。

设计文档 S-10（另一半）：H-16 目标放大、H-20 加载骨架、H-21 状态展开、
H-23 Toast 加去向。本文件锁死 QML 层面的接线与文案，行为断言由
ui-probe 场景覆盖：目标尺寸与等待文案见 app-open-library-h11-polish.yaml
（真机离屏），加载骨架见 component_discovery_loading_skeleton.yaml
（组件模式，直接置 _loading）。

- 目标放大：开源文库列表头与组头的 28 px 按钮改 32 px（RinUI Button 下限），
  组头高 38 → 40 px（副行版 46 → 48 px），表头行高 28 → 32 px 容纳按钮；
  间距保持 8 px；本地文库的「导入文本」按钮不在本次审计范围内，不动。
- 加载骨架：发现页加载态从一行小字改为 3 行灰条占位；ADR-438（R4
  第二遍，A3）又删了骨架下的「正在加载注册表…」小字，三根灰条已
  说明正在加载一个列表；
  联邦载文 Busy 旁加「已等 N 秒」（1 秒计时，结束清零）。
- 状态展开：右栏状态文案从单行截断改为最多 2 行，超长截断时悬停看全文，
  错误文案旁加「复制」按钮（经信号链调 appBridge.copyToClipboard）。
- Toast 加去向：添加订阅的成功 toast 与发现页同款——4 秒 + 去向文案；
  失败没有 toast（H1 设计：行内红字 + 重试），故无处可改。
"""

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
QML_ROOT = REPO_ROOT / "src/qml"

PANEL = QML_ROOT / "components/RepoEntriesPanel.qml"
DISCOVERY = QML_ROOT / "hub/HubRegistryDiscoveryDialog.qml"
ACTION_BAR = QML_ROOT / "hub/HubActionBar.qml"
RIGHT_PANEL = QML_ROOT / "hub/HubRightPanel.qml"
MAIN_LAYOUT = QML_ROOT / "hub/HubMainLayout.qml"
HUB_PAGE = QML_ROOT / "pages/TextLoadHubPage.qml"
SOURCE_STACK = QML_ROOT / "hub/HubSourceStack.qml"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_group_and_header_targets_enlarged_to_32px():
    """H-16：开源文库列表头与组头的目标按钮一律 32 px，不留 28 px。"""
    panel = _read(PANEL)
    # 列表头「刷新全部源」按钮。
    assert 'objectName: "repoRefreshAll"' in panel
    assert "Layout.preferredWidth: 32" in panel
    assert "Layout.preferredHeight: 32" in panel
    # 组头刷新与详情按钮。
    assert 'objectName: "repoGroupRefresh"' in panel
    assert 'objectName: "repoGroupInfoButton"' in panel
    # 本面板内不再有 28 px 的布局尺寸（注释里写“28 → 32”的沿革不算；
    # 搜索框内 22 px 的 ✕ 是输入框附属按钮，不进本断言）。
    assert "Layout.preferredWidth: 28" not in panel
    assert "Layout.preferredHeight: 28" not in panel
    # 表头行高容纳 32 px 按钮。
    assert "Layout.preferredHeight: 32" in panel


def test_group_header_height_raised():
    """H-16：组头高 38 → 40 px，副行版 46 → 48 px，保持 8 px 差。"""
    panel = _read(PANEL)
    assert "? 48 : 40" in panel
    assert "? 46 : 38" not in panel


def test_local_library_add_button_out_of_scope():
    """H-16 作用域：本地文库的「导入文本」按钮不在本次审计范围内，不动。

    设计文档 S-10 的 H-16 针对开源文库组头/列表头；本地/练单器共用
    TextSourceListPanel 头部插槽，其 28 px 按钮改动会牵连本地文库，
    留待后续阶段评估，不在本阶段顺手改。
    """
    stack = _read(SOURCE_STACK)
    assert 'icon.name: "ic_fluent_add_20_regular"' in stack
    assert "Layout.preferredWidth: 28" in stack
    assert "Layout.preferredHeight: 28" in stack


def test_discovery_loading_skeleton():
    """H-20：发现页加载态是 3 行骨架，不再只有一行小字；ADR-438（R4
    第二遍，A3）：骨架下的「正在加载注册表…」小字也删了，三根灰条
    已说明正在加载一个列表。"""
    dialog = _read(DISCOVERY)
    assert 'objectName: "discoveryLoadingSkeleton"' in dialog
    assert "visible: root._loading" in dialog
    # 三根显式灰条（不用 Repeater：H5 的「Repeater 换 ListView」断言
    # 禁对话框内再出现 Repeater，见 ADR-435「已核实」）。
    assert dialog.count('objectName: "discoverySkeletonBar"') == 3
    # 注释里提 Repeater 不算；组件实例化（Repeater {）不得出现。
    assert "Repeater {" not in dialog
    # 加载小字已删：骨架块内只有三根灰条，不再有提示文案。
    skeleton = dialog[dialog.index('objectName: "discoveryLoadingSkeleton"') :]
    assert 'qsTr("正在加载注册表…")' not in skeleton
    assert dialog.count('qsTr("正在加载注册表…")') == 0


def test_federated_wait_seconds():
    """H-20：联邦载文 Busy 旁报「已等 N 秒」，1 秒计时，结束清零。"""
    bar = _read(ACTION_BAR)
    assert 'objectName: "federatedWaitText"' in bar
    assert 'qsTr("已等 %1 秒")' in bar
    assert "visible: root.federatedContentLoading" in bar
    # 1 秒 Timer 只在载入进行中走。
    assert "interval: 1000" in bar
    assert "running: root.federatedContentLoading" in bar
    assert "root._federatedWaitSeconds += 1" in bar
    # 载入结束清零，不留陈旧秒数。
    assert "onFederatedContentLoadingChanged" in bar
    assert "root._federatedWaitSeconds = 0" in bar


def test_status_text_expands_to_two_lines():
    """H-21：右栏状态文案最多 2 行，固定单行高取消，超长截断悬停看全文。"""
    bar = _read(ACTION_BAR)
    assert 'objectName: "actionBarStatusText"' in bar
    assert "wrapMode: Text.Wrap" in bar
    assert "maximumLineCount: 2" in bar
    # 固定高 24 px 是单行时代的残留，展开后不得再有（否则第二行被压住）。
    assert "Layout.preferredHeight: 24" not in bar
    # 悬停看全文：只在被截断时弹（Text.truncated 判定），不常驻。
    assert "statusText.truncated" in bar
    assert "(statusHover.hovered || statusTip.hovered) && statusText.truncated" in bar
    # 回归锁：ToolTip 不挂在 MouseArea 下面（AGENTS.md 陷阱：吞点击）。
    # 状态区的 ToolTip 挂在 Text 本身，可见条件走 HoverHandler。
    assert "HoverHandler { id: statusHover }" in bar


def test_status_copy_button_and_signal_chain():
    """H-21：错误文案旁「复制」按钮，经信号链调 appBridge.copyToClipboard。"""
    bar = _read(ACTION_BAR)
    assert 'objectName: "actionBarCopyStatusButton"' in bar
    assert 'icon.name: "ic_fluent_copy_20_regular"' in bar
    # 只在有错误时出现，平时不占位。
    assert "visible: root.errorMessage.length > 0" in bar
    assert "signal copyStatusRequested(string text)" in bar
    assert "root.copyStatusRequested(statusText.text)" in bar
    # 信号链：操作区 → 右栏 → 主布局 → 页面（组件不直引桥接）。
    right = _read(RIGHT_PANEL)
    assert "signal copyStatusRequested(string text)" in right
    assert (
        "onCopyStatusRequested: function(text) { root.copyStatusRequested(text) }"
        in right
    )
    layout = _read(MAIN_LAYOUT)
    assert "signal copyStatusRequested(string text)" in layout
    assert (
        "onCopyStatusRequested: function(text) { hubLayout.copyStatusRequested(text) }"
        in layout
    )
    page = _read(HUB_PAGE)
    assert "onCopyStatusRequested: function(text) {" in page
    assert "appBridge.copyToClipboard(text)" in page


def test_subscribe_success_toast_unified_to_4s_with_destination():
    """H-23：两路订阅成功 toast 统一 4 秒 + 去向文案。"""
    page = _read(HUB_PAGE)
    # 添加订阅路径：与发现页同款（原 1800 ms + 短文案）。
    assert 'qsTr("订阅添加成功，正在拉取文本，稍后在开源文库列表里出现")' in page
    assert "1800" not in page
    # 发现页路径：4 秒 + 去向文案（H1/H2 已落地，本阶段确认不回退）。
    assert 'qsTr("已订阅%1，正在拉取文本，稍后在开源文库列表里出现")' in page
    assert page.count("4000") >= 2
