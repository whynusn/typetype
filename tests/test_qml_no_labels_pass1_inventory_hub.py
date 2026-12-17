"""“布局自己会说话”新主线 R4 第二遍（UI，ADR-456）：载文中心六 tab 删文字。

无需 Qt 的静态契约测试，分两组断言：

1. 状态机不断言文案：载文中心（TextLoadHubPage + hub/ 全部子系统 +
   InstantSourcePanel / WenlaiSourcePanel / AiSourcePanel + 本地文章管理
   两对话框）的加载 / 空 / 错三种状态仍由状态属性驱动——删文字后
   这些条件必须原样保留（加载态改由 BusyIndicator / 布局承接）。
2. 盘点消项：ADR-455 盘点表中 verdict 为“删”或“改布局表达”的
   10 条原文——删 6 条（H3/K1/K2/K5/M2/N2）+ 改布局表达 4 条
   （K3/K4/M4b/P4）——ADR-456 已全部删 / 改，INVENTORY_PINS_REMOVED_HUB
   逐条断言原文已不在代码体里（注释提及不计，_code() 去注释）。
"""

import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
PAGES_DIR = REPO_ROOT / "src/qml/pages"
HUB_DIR = REPO_ROOT / "src/qml/hub"
COMP_DIR = REPO_ROOT / "src/qml/components"

HUB_PAGE = PAGES_DIR / "TextLoadHubPage.qml"
SWITCHER = HUB_DIR / "HubSourceSwitcher.qml"
SOURCE_STACK = HUB_DIR / "HubSourceStack.qml"
MAIN_LAYOUT = HUB_DIR / "HubMainLayout.qml"
RIGHT_PANEL = HUB_DIR / "HubRightPanel.qml"
HEADER_BAR = HUB_DIR / "HubHeaderBar.qml"
ACTION_BAR = HUB_DIR / "HubActionBar.qml"
DISPATCHER = HUB_DIR / "HubLoadDispatcher.qml"
INSTANT_PANEL = COMP_DIR / "InstantSourcePanel.qml"
WENLAI_PANEL = COMP_DIR / "WenlaiSourcePanel.qml"
AI_PANEL = COMP_DIR / "AiSourcePanel.qml"
DELETE_DIALOG = HUB_DIR / "HubDeleteArticleDialog.qml"
RENAME_DIALOG = HUB_DIR / "HubRenameArticleDialog.qml"

HUB_FILES = (
    HUB_PAGE,
    SWITCHER,
    SOURCE_STACK,
    MAIN_LAYOUT,
    RIGHT_PANEL,
    HEADER_BAR,
    ACTION_BAR,
    DISPATCHER,
    INSTANT_PANEL,
    WENLAI_PANEL,
    AI_PANEL,
    DELETE_DIALOG,
    RENAME_DIALOG,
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
# 1a. 页本体：六来源编排 + 就绪判定 + 45 秒联邦超时
# ---------------------------------------------------------------------------


def test_hub_page_composes_all_subsystems():
    code = _code(_read(HUB_PAGE))
    for component in (
        "HubActivationHandler",
        "HubLoadDispatcher",
        "HubSelectionHandler",
        "HubLaunchHandler",
        "HubMainLayout",
        "HubRepoDialogs",
        "HubAddRepoDialog",
        "HubRegistryDiscoveryDialog",
        "HubDeleteArticleDialog",
        "HubRenameArticleDialog",
        "HubProgressRestoreDialog",
        "HubBridgeSync",
        "HubFederatedSync",
    ):
        assert component in code, f"missing {component}"
    assert 'title: qsTr("载文")' in code
    # 默认来源本地文库；就绪 = 可载入 + 当前来源不在加载 + 达标校验通过。
    assert 'property string currentSource: initialSource || "local"' in code
    assert (
        "property bool readyForLoad: hubLoadDispatcher.canLoad() "
        "&& !hubLoadDispatcher.currentSourceLoading() "
        "&& !hubRightPanel.validationMessage" in code
    )


def test_hub_federated_timeout_45s_single_shot():
    dispatcher = _code(_read(DISPATCHER))
    # 单发 45 秒定时器（与后端 RegistryAdapter._ENTRIES_REFRESH_TIMEOUT_S
    # = 45 对齐）；超时只发信号，不直接写页面属性。
    assert "interval: 45000" in dispatcher
    assert "repeat: false" in dispatcher
    assert "onTriggered: root.federatedLoadTimedOut()" in dispatcher
    assert "function restartFederatedTimeout()" in dispatcher
    assert "function stopFederatedTimeout()" in dispatcher
    page = _code(_read(HUB_PAGE))
    # 页面接线：超时清 busy、写 H4 错误、清状态；只在载入进行中才处理。
    assert "onFederatedLoadTimedOut: {" in page
    assert "if (root.federatedContentLoading) {" in page
    assert "root.federatedContentLoading = false" in page
    assert "载入超过 45 秒没回来" in page
    assert "只刷新这个源" in page


def test_hub_federated_entries_loading_writes_no_status():
    # ADR-456（R2，H3）：联邦条目加载中不再写「正在加载条目…」状态；
    # 加载态由左栏 RepoEntriesPanel 的 BusyIndicator 表达（加载守卫见
    # test_hub_source_stack_list_states）；页面接线与组件内信号转发
    # 一路整体移除（其唯一消费就是 H3 的状态写入），不是留空接线。
    page = _code(_read(HUB_PAGE))
    assert "正在加载条目…" not in page
    assert "onFederatedEntriesLoadingChangedRequested" not in page
    sync = _code(_read(HUB_DIR / "HubFederatedSync.qml"))
    assert "federatedEntriesLoadingChangedRequested" not in sync
    assert "onRegistryFederatedEntriesLoadingChanged" not in sync


def test_hub_dispatcher_ready_and_continue():
    code = _code(_read(DISPATCHER))
    # 自定义来源就绪只看字数（直接读 QML 属性，不经 JS 库函数指针，
    # 见 AGENTS.md 陷阱）；其余来源就绪看选中项；无桥接不可载入。
    assert "if (!root.bridge) return false" in code
    assert (
        'if (root.currentSource === "custom") return root.customTextLength > 0' in code
    )
    assert "return root.selectedItem !== null" in code
    # 继续上次进度 = 有进度 + 可载入。
    assert "return root.hasProgress && canLoad()" in code
    # 当前来源加载中经 TextSourceBehaviors 能力位判定。
    assert "return SrcBehav.isLoading(root.currentSource, root.bridge, null)" in code


# ---------------------------------------------------------------------------
# 1b. 左栏来源栈：三列表加载 / 空 / 错 + 即时源错误写入
# ---------------------------------------------------------------------------


def test_hub_source_stack_list_states():
    code = _code(_read(SOURCE_STACK))
    # 六面板顺序：本地 / 开源文库 / 练单器 / 晴发文 / AI / 自定义。
    for panel in (
        "TextSourceListPanel",
        "RepoEntriesPanel",
        "WenlaiSourcePanel",
        "AiSourcePanel",
        "TextLoadPanel",
    ):
        assert panel in code, f"missing {panel}"
    # 本地 / 练单器：加载守卫含 currentSource（切源不串扰）+ 空态句
    # + 错误 prop；刷新与导入只发信号。
    assert (
        'loading: root.currentSource === "local" && (root.bridge ? root.bridge.localArticleLoading : false)'
        in code
    )
    assert 'emptyText: qsTr("暂无本地文章")' in code
    assert "errorText: root.localListError" in code
    assert (
        'loading: root.currentSource === "trainer" && (root.bridge ? root.bridge.trainerLoading : false)'
        in code
    )
    assert 'emptyText: qsTr("暂无练单器词库")' in code
    assert "errorText: root.trainerListError" in code
    assert 'title: qsTr("文章")' in code
    assert 'title: qsTr("词库")' in code
    assert "onClicked: root.importRequested()" in code
    # 开源文库：加载守卫 + 错误 prop；双击 = 选中 + 载入跟打。
    assert (
        'loading: root.currentSource === "repos" && (root.bridge ? root.bridge.federatedEntriesLoading : false)'
        in code
    )
    assert "errorText: root.reposEntriesError" in code
    assert (
        "onEntryActivated: function(entry) { root.reposEntryActivated(entry) }" in code
    )
    # 即时源错误写入：联邦接线写错入口；本面板主操作先清错再发信号。
    assert "function setWenlaiError(message) {" in code
    assert "function setAiError(message) {" in code
    assert "wenlaiPanel.errorText = message" in code
    assert "aiPanel.errorText = message" in code


def test_hub_source_switcher_six_sources():
    code = _code(_read(SWITCHER))
    # 六来源键唯一定义，顺序与 tab 一一对应；tab 名 + 图标共同标识。
    assert (
        'readonly property var sourceKeys: ["local", "repos", "trainer", "wenlai", "ai", "custom"]'
        in code
    )
    for label in (
        'qsTr("本地文库")',
        'qsTr("开源文库")',
        'qsTr("练单器")',
        'qsTr("晴发文")',
        'qsTr("AI 推荐")',
        'qsTr("自定义")',
    ):
        assert label in code, f"missing {label}"
    assert "signal sourceSelected(string key)" in code
    # 切源守卫：越界不发；页面写回后 currentSourceIndex 算回同一
    # 下标，不构成绑定环。
    assert "if (currentIndex >= 0 && currentIndex < root.sourceKeys.length)" in code
    assert "root.sourceSelected(root.sourceKeys[currentIndex])" in code


def test_hub_main_layout_breakpoint_and_right_panel_visibility():
    code = _code(_read(MAIN_LAYOUT))
    # 宽窄断点两列 / 一列；右栏只在列表来源可见（晴发文 / AI 全宽）。
    assert "columns: hubLayout.wideMode ? 2 : 1" in code
    assert "visible: hubLayout.isListSource" in code
    assert "property alias hubSourceStack: sourceStack" in code
    assert "property alias hubRightPanel: rightPanel" in code


# ---------------------------------------------------------------------------
# 1c. 右栏：标题行 + 信息卡可见性 + 分片开关 + 操作区接线
# ---------------------------------------------------------------------------


def test_hub_header_bar_edit_buttons():
    code = _code(_read(HEADER_BAR))
    # ADR-457 H6：重命名 / 删除行只禁用不消失——行只在可编辑来源出现
    # （visible 只取 supportsEdit），未选中时按钮置灰；内置项禁用。
    assert "visible: root.supportsEdit" in code
    assert "visible: root.supportsEdit && root.hasSelected" not in code
    assert "enabled: root.hasSelected && !root.selectedIsBundled" in code
    assert (
        'ToolTip { id: renameTip; text: qsTr("重命名"); delay: 600; '
        "visible: (parent.hovered || parent.activeFocus"
        " || renameTip.hovered) && !parent.pressed }" in code
    )
    assert (
        'ToolTip { id: deleteTip; text: qsTr("删除"); delay: 600; '
        "visible: (parent.hovered || parent.activeFocus"
        " || deleteTip.hovered) && !parent.pressed }" in code
    )


def test_hub_right_panel_wiring():
    code = _code(_read(RIGHT_PANEL))
    for component in (
        "HubHeaderBar",
        "TextInfoCard",
        "SliceSettingsPanel",
        "SliceCriteriaPanel",
        "HubActionBar",
    ):
        assert component in code, f"missing {component}"
    # 分片开关默认开，组件自有属性（不用别名，见文件头陷阱说明）；
    # 达标面板只在分片开时可见；校验文案只读别名透传给页面就绪判定。
    assert "property bool sliceModeChecked: true" in code
    assert "visible: root.sliceModeChecked" in code
    assert "sliceModeChecked: root.sliceModeChecked" in code
    assert (
        "readonly property alias validationMessage: sliceCriteriaPanel.validationMessage"
        in code
    )


def test_hub_action_bar_load_hint_priority():
    code = _code(_read(ACTION_BAR))
    # ADR-456（R2）：loadHint 只剩校验不通过一支——校验文案本身；
    # 联邦载入中 / 来源加载中 / 未选中三句人话已删，改由布局表达
    # （同行 Busy + 已等秒数 / 左栏列表头 Busy / 左栏未选中态 +
    # 信息卡缺席 + 按钮置灰）。状态文案优先级仍为错误 > 原因 > 状态；
    # 原因与状态皆空时状态行收起（visible 挂行上）。
    assert "readonly property string loadHint:" in code
    load_hint_block = code.split("readonly property string loadHint:", 1)[1].split(
        "property string currentSource", 1
    )[0]
    assert "? root.validationMessage" in load_hint_block
    assert load_hint_block.rstrip().endswith(': ""')
    for gone in (
        "正在载入文本，请稍候…",
        "正在加载条目，请稍候",
        "先在左侧输入框里输入或粘贴文本",
        "先在左侧列表里点一条文本",
    ):
        assert gone not in code, f"ADR-456 已删文字仍在：{gone}"
    assert "root.federatedContentLoading" not in load_hint_block
    assert "root.currentSourceLoading" not in load_hint_block
    assert "!root.readyForLoad" not in load_hint_block
    assert 'root.currentSource === "custom"' not in load_hint_block
    assert (
        "text: root.errorMessage.length > 0 ? root.errorMessage : root.loadHint.length > 0 ? root.loadHint : root.statusMessage"
        in code
    )
    assert "visible: root.errorMessage.length > 0" in code
    # K5 双击提示行整体已删（ADR-456；双击行为本身仍在，见
    # test_hub_source_stack_list_states 的 onEntryActivated 接线）。
    assert "actionBarDoubleClickHint" not in code
    assert "双击条目可直接载入" not in code
    # 禁用按钮悬停层：loadHint 为空时 tooltip 隐藏，不留空 tooltip。
    assert (
        "visible: (parent.containsMouse || loadTip.hovered)"
        " && root.loadHint.length > 0" in code
    )
    # 三按钮使能 / 可见：刷新加载中禁用（开源文库右栏不重复刷新）；
    # 继续只禁用不消失（ADR-457 H4）；载入跟打就绪 + 非联邦载入中才可点。
    assert "enabled: !root.currentSourceLoading" in code
    assert 'visible: root.supportsRefresh && root.currentSource !== "repos"' in code
    assert "visible: root.supportsProgress" in code
    assert "visible: root.supportsProgress && root.canContinue" not in code
    assert "enabled: root.canContinue" in code
    assert "enabled: root.readyForLoad && !root.federatedContentLoading" in code
    assert "highlighted: root.readyForLoad && !root.federatedContentLoading" in code
    # 联邦载入等待计时：Busy 只在载入中出现，1 秒计时，结束清零。
    assert "running: root.federatedContentLoading" in code
    assert "interval: 1000" in code
    assert "if (!root.federatedContentLoading) root._federatedWaitSeconds = 0" in code
    assert 'qsTr("已等 %1 秒").arg(root._federatedWaitSeconds)' in code


# ---------------------------------------------------------------------------
# 1d. 即时源面板：骨架 + 晴发文登录行 / 配置卡 + AI 未配置引导
# ---------------------------------------------------------------------------


def test_instant_source_panel_skeleton_states():
    code = _code(_read(INSTANT_PANEL))
    # 错误行只在有错时出现；主操作行可整体隐藏；按钮禁用态 = 未就绪或加载中。
    assert "visible: root.errorText.length > 0" in code
    assert "visible: root.actionVisible" in code
    assert "enabled: root.actionEnabled && !root.loading" in code
    assert "running: root.loading" in code
    # 配置入口统一跳设置页；来源特有内容经默认插槽注入。
    assert (
        'Window.window.navigationView.push(Qt.resolvedUrl("../pages/SettingsPage.qml"))'
        in code
    )
    assert "default property alias panelContent: contentSlot.data" in code


def test_wenlai_panel_login_and_config_card():
    code = _code(_read(WENLAI_PANEL))
    # ADR-456（R2）：M2 描述句已删（骨架描述行随之收起，见
    # test_instant_source_panel_description_collapses）；M4b 缩为
    # 「未登录」，受限由锁形图标表达（未登录才出现）。
    assert "每次从晴发文随机获取一篇文章" not in code
    assert "description:" not in code
    # 登录状态行：已登录显用户名，未登录显「未登录」+ 锁图标；按钮随登录态切换。
    assert (
        '? qsTr("已登录：%1").arg(typeof appBridge.wenlaiCurrentUser === "string" ? appBridge.wenlaiCurrentUser : "")'
        in code
    )
    assert ': qsTr("未登录")' in code
    assert "未登录（部分书库受限）" not in code
    assert 'icon: "ic_fluent_lock_closed_20_regular"' in code
    assert "visible: !(appBridge && appBridge.wenlaiLoggedIn === true)" in code
    assert (
        'text: (appBridge && appBridge.wenlaiLoggedIn === true) ? qsTr("账号设置") : qsTr("去登录")'
        in code
    )
    # 配置摘要卡四行：长度 / 难度 / 分类 / 分段模式；未设置显默认值。
    for label in ('qsTr("长度")', 'qsTr("难度")', 'qsTr("分类")', 'qsTr("分段模式")'):
        assert label in code, f"missing {label}"
    assert 'qsTr("自动分段")' in code
    assert 'qsTr("手动分段")' in code
    assert 'text: qsTr("随机一篇")' in code or 'actionText: qsTr("随机一篇")' in code


def test_ai_panel_unconfigured_guide_and_config_card():
    code = _code(_read(AI_PANEL))
    # ADR-456（R2）：N2 描述句已删（骨架描述行随之收起）。
    assert "由大模型即时生成一篇练习文本。" not in code
    assert "description:" not in code
    # 未配置 API Key：只显引导（短句 + 「去配置」），主操作行整体隐藏；
    # 已配置：显模型 / 长度上限摘要卡。
    assert "visible: !(appBridge && appBridge.hasAiApiKey === true)" in code
    assert "actionVisible: !!(appBridge && appBridge.hasAiApiKey === true)" in code
    assert 'text: qsTr("尚未配置 API Key")' in code
    assert 'text: qsTr("去配置")' in code
    assert "visible: !!(appBridge && appBridge.hasAiApiKey === true)" in code
    for label in ('qsTr("模型")', 'qsTr("长度上限")'):
        assert label in code, f"missing {label}"
    assert 'actionText: qsTr("生成一篇")' in code


def test_instant_source_panel_description_collapses():
    code = _code(_read(INSTANT_PANEL))
    # ADR-456（R2）：M2/N2 两处描述已删后，骨架 description 默认为空；
    # 描述行只在 description 非空时出现，不留空行占位。
    assert 'property string description: ""' in code
    assert "visible: root.description.length > 0" in code


# ---------------------------------------------------------------------------
# 1e. 本地文章管理两对话框：删除确认 + 重命名预填
# ---------------------------------------------------------------------------


def test_delete_article_dialog_confirmation():
    code = _code(_read(DELETE_DIALOG))
    assert 'title: qsTr("确认删除")' in code
    # 确认句含文章名 + 不可撤销；确认后经桥接删除，不直写页面属性。
    assert "确定要删除文章" in code
    assert "此操作不可撤销。" in code
    assert "root.bridge.deleteLocalArticle(id)" in code


def test_rename_article_dialog_prefill_and_submit():
    code = _code(_read(RENAME_DIALOG))
    assert 'title: qsTr("重命名")' in code
    # ADR-456（R2，P4）：「新名称：」标签已删；对话框标题「重命名」+
    # 预填现名的输入框自明，输入框独占一行。
    assert "新名称：" not in code
    assert "renameTextField" in code
    # 打开时预填现名 + 全选 + 聚焦；确认取 trim 后新名经桥接重命名。
    assert "renameTextField.text = SrcBehav.articleTitle(root.selectedItem)" in code
    assert "renameTextField.selectAll()" in code
    assert "renameTextField.forceActiveFocus()" in code
    assert "var newName = renameTextField.text.trim()" in code
    assert "root.bridge.renameLocalArticle(id, newName)" in code


def test_hub_pages_keyboard_reachability_default():
    # 12 个盘点文件均无 focusPolicy: NoFocus：切换 / 搜索框 / 列表 /
    # 按钮 / 对话框字段默认进 Tab 链（第三遍再逐项核对焦点顺序）。
    for path in HUB_FILES:
        assert "focusPolicy" not in _code(_read(path)), f"{path.name} 改了焦点策略"


# ---------------------------------------------------------------------------
# 2. 盘点消项（已删 / 已改）：ADR-455 表中“删 / 改布局表达”的 10 条原文
#    已不在代码体里（注释提及不计）；删 6 条 + 改布局表达 4 条 = 10 条。
# ---------------------------------------------------------------------------

# (盘点编号, 文件, 原文针)——针取自 ADR-455 盘点表原文。
INVENTORY_PINS_REMOVED_HUB = [
    ("H3", HUB_PAGE, "正在加载条目…"),
    ("K1", ACTION_BAR, "正在载入文本，请稍候…"),
    ("K2", ACTION_BAR, "正在加载条目，请稍候"),
    ("K3", ACTION_BAR, "先在左侧输入框里输入或粘贴文本，再点「载入跟打」。"),
    ("K4", ACTION_BAR, "先在左侧列表里点一条文本，再点「载入跟打」。"),
    ("K5", ACTION_BAR, "双击条目可直接载入"),
    ("M2", WENLAI_PANEL, "每次从晴发文随机获取一篇文章，分段连载，即点即打。"),
    ("M4b", WENLAI_PANEL, "未登录（部分书库受限）"),
    ("N2", AI_PANEL, "由大模型即时生成一篇练习文本。"),
    ("P4", RENAME_DIALOG, "新名称："),
]


@pytest.mark.parametrize("item_id,path,needle", INVENTORY_PINS_REMOVED_HUB)
def test_inventory_pin_removed(item_id, path, needle):
    """ADR-456 盘点消项：原文已不在代码体，第二遍逐条消项完成。"""
    assert needle not in _code(_read(path)), (
        f"pin {item_id} 仍在 {path.name}（ADR-456 应已删 / 改）"
    )


def test_inventory_pin_count_matches_adr455():
    """pin 数与 ADR-455 盘点表一致：删 6 条 + 改 4 条 = 10 条。"""
    assert len(INVENTORY_PINS_REMOVED_HUB) == 10
