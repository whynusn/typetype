"""HCI H10（ADR-434）：P2 polish 上——搜索清除、双击提示、订阅行可点、拒绝说明、刷新改名。

设计文档 S-10（一半）：H-12 双击提示、H-15 订阅行可点、H-18 搜索清除、
H-19 拒绝说明、H-22 刷新改名。本文件锁死 QML 层面的接线与文案，行为断言由
ui-probe 场景覆盖：搜索清除与双击提示见 app-open-library-h10-polish.yaml
（真机离屏），拒绝说明与已下架清单见 component-repo-config-h10.yaml
（组件模式，直接注入摘要）。

- 刷新改名：三处刷新统一措辞——列表头「刷新全部源」、组头「只刷新这个源」、
  详情「立即刷新这个源」；超时报错里指的组头按钮同步改名。
- 搜索清除：RinUI TextField 自带清除按钮但只在获焦时显示（附录项 7 已核实），
  不符合“有词才显示”；本阶段关掉内置、改用行内覆盖的 ✕ 按钮 + 无匹配态
  「清除搜索」按钮；Tab 链（H9）与去抖恢复全表的机制不变。
- 双击提示：条目行悬停提示 + 选中后右栏补一句；键盘的 Enter 二次载入
  （H9）是同一手势的键盘等价，不动。
- 订阅行可点：整行 MouseArea 与「管理」同一入口；已下架徽章点开直达
  管理弹窗的「已下架的源」清单（focusTakenDown）；下架原因取不到——
  manifest rights 只有 license / provenance / status（附录项 6 闭环），
  清单只列源名 + 「已下架」状态。
- 拒绝说明：点「拒绝」后行内小字（设计文档 S-10 原文）+ 信任/拒绝按钮
  悬停后果说明；信任模型本身不动（拒绝仅对 pending 生效 → unverified
  并清固定公钥，下次刷新重新评估又回待确认，见 ott_sdk.trust）。
"""

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
QML_ROOT = REPO_ROOT / "src/qml"

PANEL = QML_ROOT / "components/RepoEntriesPanel.qml"
SUBSCRIPTIONS = QML_ROOT / "components/SubscriptionsDialog.qml"
REPO_CONFIG = QML_ROOT / "components/RepoConfigDialog.qml"
SOURCE_INFO = QML_ROOT / "components/SourceInfoDialog.qml"
ACTION_BAR = QML_ROOT / "hub/HubActionBar.qml"
REPO_DIALOGS = QML_ROOT / "hub/HubRepoDialogs.qml"
HUB_PAGE = QML_ROOT / "pages/TextLoadHubPage.qml"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_refresh_buttons_renamed_by_scope():
    """H-22：三处刷新按作用域改名，旧名全仓消失。"""
    panel = _read(PANEL)
    assert 'qsTr("刷新全部源")' in panel
    assert 'qsTr("只刷新这个源")' in panel
    # ott-instance 组头刷新：作用域名不变，保留“内容未变不刷新时间”的行为说明。
    assert 'qsTr("只刷新这个源（内容未变不刷新时间）")' in panel
    assert 'qsTr("立即刷新这个源")' in _read(SOURCE_INFO)
    # 旧名不得残留（注释同步改名，见 HubActionBar / TextLoadHubPage）。
    for path in (PANEL, SOURCE_INFO, ACTION_BAR, HUB_PAGE):
        code = _read(path)
        assert 'qsTr("刷新全部")' not in code
        assert 'qsTr("刷新该源")' not in code
        assert 'qsTr("立即刷新该源")' not in code
        assert "「刷新该源」" not in code
        assert "「刷新全部」" not in code
    # 超时报错里指的组头按钮同步改名，否则指着一个不存在的按钮名。
    assert "「只刷新这个源」" in _read(HUB_PAGE)
    # 右栏「刷新」按钮在 repos 时继续隐藏（已有约定，不动）。
    assert 'visible: root.supportsRefresh && root.currentSource !== "repos"' in _read(
        ACTION_BAR
    )


def test_search_clear_button_shows_whenever_text_present():
    """H-18：搜索框 ✕ 有词才显示（不限获焦），点后清空、去抖恢复全表。"""
    panel = _read(PANEL)
    # 内置清除按钮只在获焦时显示（RinUI TextField clearBtn），关掉它，
    # 否则两个 ✕ 会叠在一起。
    assert "clearEnabled: false" in panel
    assert 'objectName: "repoSearchClearButton"' in panel
    assert "visible: searchField.text.length > 0" in panel
    assert 'onClicked: searchField.text = ""' in panel
    # 不进 Tab 链（H9 的搜索框 → 来源筛选 → 列表顺序不变）。
    assert "focusPolicy: Qt.NoFocus" in panel
    # 文字不跑到按钮底下：右内边距留出按钮位。
    assert "rightPadding: 30" in panel
    # 无匹配态的「清除搜索」按钮：只在搜索框有词时出现。
    assert 'objectName: "repoClearSearchButton"' in panel
    assert 'text: qsTr("清除搜索")' in panel


def test_entry_row_double_click_hint():
    """H-12：条目行悬停“双击直接载入跟打”提示已删（ADR-438 R4 第二遍，
    B13）——双击行为由交互本身 + 选中高亮表达；双击可载入仍由右栏
    提示区在选中后补一句（见下则 actionBarDoubleClickHint），双击
    手势本身不动。"""
    panel = _read(PANEL)
    assert 'qsTr("双击直接载入跟打")' not in panel
    assert "HoverHandler { id: rowHover }" not in panel
    # 双击手势本身不动（仍是选中 + 直接载入）。
    assert "onDoubleClicked: root.entryActivated(rowRoot.entry)" in panel
    # 回归锁：行内其余 ToolTip（标题/新鲜度徽章）绝不能是行 MouseArea
    # 的子项——实测 QQC2 ToolTip 挂在 MouseArea 下面会吞掉点击
    # （条目点不中，选中失效；H10 首轮 app-open-library 场景因此失败）。
    mouse_area = panel[
        panel.index("id: rowMouse") : panel.index(
            "onDoubleClicked: root.entryActivated(rowRoot.entry)"
        )
        + 60
    ]
    assert "ToolTip {" not in mouse_area


def test_action_bar_double_click_hint_after_selection():
    """H-12（ADR-434）→ ADR-456 已取代：右栏「双击条目可直接载入」
    提示行已删（K5，R2）；双击行为本身仍在——条目行 onEntryActivated
    接线见 test_qml_no_labels_pass1_inventory_hub 的左栏断言，选中高亮
    仍由行自身表达。"""
    bar = _read(ACTION_BAR)
    assert 'objectName: "actionBarDoubleClickHint"' not in bar
    assert 'qsTr("双击条目可直接载入")' not in bar


def test_subscription_row_clickable_with_same_entry_as_manage():
    """H-15：订阅行整行可点，与「管理」同一入口；开关与按钮在上层优先响应。"""
    code = _read(SUBSCRIPTIONS)
    assert (
        "signal manageRequested(string repoId, string url, bool focusTrust, bool focusTakenDown)"
        in code
    )
    # 行级 MouseArea 垫在最底层（RowLayout 之前声明），点行空白处进管理。
    assert "id: rowMouse" in code
    # ADR-442 J8：Qt 6 里 delegate 声明 required property 后隐式 index
    # 即被收回，须显式声明——否则行点按抛 ReferenceError（ui_probe 实测）。
    assert "required property int index" in code
    assert (
        'root.manageRequested(typeof row.modelData.repo_id === "string" ? row.modelData.repo_id : "", row.url, false, false)'
        in code
    )
    # 悬停底色微变，提示“这行能点”。
    assert "rowMouse.containsMouse" in code
    # 「去确认」与「管理」同为 4 参调用（ADR-442 J6：三参调用时 QML 报
    # "Insufficient arguments"、信号根本不发，行点按/「去确认」/「管理」
    # 自 H10 起全断，只有已下架徽章的 4 参调用能进管理）。
    assert (
        'root.manageRequested(typeof row.modelData.repo_id === "string" ? row.modelData.repo_id : "", row.url, true, false)'
        in code
    )


def test_taken_down_badge_opens_taken_down_section():
    """H-15：已下架徽章点开直达管理弹窗的「已下架的源」清单。"""
    code = _read(SUBSCRIPTIONS)
    assert 'objectName: "subscriptionTakenDownBadge"' in code
    assert (
        'root.manageRequested(typeof row.modelData.repo_id === "string" ? row.modelData.repo_id : "", row.url, false, true)'
        in code
    )
    # 接线：徽章的 focusTakenDown 一路透传到 RepoConfigDialog。
    dialogs = _read(REPO_DIALOGS)
    assert "function openRepoConfig(repoId, url, focusTrust, focusTakenDown)" in dialogs
    assert "repoConfigDialog.focusTakenDown = focusTakenDown === true" in dialogs
    assert "function(repoId, url, focusTrust, focusTakenDown)" in dialogs


def test_repo_config_taken_down_section():
    """H-15：管理弹窗「已下架的源」清单——源名 + 「已下架」状态，不编造原因。"""
    code = _read(REPO_CONFIG)
    assert 'objectName: "takenDownSection"' in code
    assert "property bool focusTakenDown: false" in code
    assert "root._repo.taken_down_sources" in code
    assert 'Badges.rightsStatusLabel("taken-down")' in code
    # 组件模式下 Dialog 未打开、有效可见性恒为假，场景改断言这个锚点。
    assert "readonly property int takenDownCount" in code
    # 清单只列源名 + 状态：下架原因字段后端没有（manifest rights 只有
    # license / provenance / status），文案里不得出现“原因”二字。
    start = code.index('objectName: "takenDownSection"')
    end = code.index("// ---- 启用/禁用 ----", start)
    assert "原因" not in code[start:end]
    # focusTakenDown 打开时本节亮起临界色边框（与 H2 的信任引导同款）。
    assert "root.focusTakenDown" in code
    # 关窗即清，下次普通打开不残留（与 focusTrust 同款）。
    assert "root.focusTakenDown = false" in code


def test_reject_state_keeps_trust_button():
    """H-19（ADR-441 替代 H10 的拒绝说明小字）：点「拒绝」后信任行
    只留「信任」按钮，回头路由按钮本身表达。

    ADR-440 E11：拒绝说明小字已删；拒绝态（本次打开内刚拒绝且状态
    仍是 unverified）信任行保留「信任」按钮，拒绝按钮只在 pending
    时出现。点「信任」触发刷新重评估回 pending，再点一次即确认
    （ott_sdk.trust：拒绝只清固定公钥，有签名 manifest 刷新即重新
    固定回 pending；无签名源信任本无意义）。
    """
    code = _read(REPO_CONFIG)
    # 拒绝说明小字与锚点已删。
    assert 'objectName: "trustRejectedNote"' not in code
    assert (
        'qsTr("已拒绝信任：脚本类文本不会启用，想改主意可随时点「信任」")' not in code
    )
    # 拒绝标志仍是会话内标志：先立标志再调后端，不依赖回包时序。
    assert "root._trustRejected" in code
    assert "root._trustRejected = true" in code
    # 按钮行：pending 成对出现，拒绝态只留「信任」；拒绝按钮 pending 门控。
    assert 'objectName: "trustConfirmButton"' in code
    assert 'objectName: "trustRejectButton"' in code
    assert (
        '(root._trustRejected && (root._repo.trust_state || "") === "unverified")'
        in code
    )
    assert 'visible: root._repo && (root._repo.trust_state || "") === "pending"' in code
    # 信任/拒绝按钮悬停说明后果（E10 保留，悬停提示不占版面）。
    assert 'qsTr("确认后，这个订阅里的脚本类文本就能启用")' in code
    assert 'qsTr("拒绝后，脚本类文本保持不启用；下次刷新时会重新问你")' in code
    # 关窗清标志；状态回到非 unverified 也清（下次刷新重新评估又回待确认）。
    assert "root._trustRejected = false" in code


def test_trust_model_untouched():
    """H-19 不改信任模型：本阶段只在展示层加说明，不新增后端 Slot，不碰状态机。"""
    import re

    config = _read(REPO_CONFIG)
    assert "appBridge.confirmRepoTrust(root.repoUrl)" in config
    assert "appBridge.rejectRepoTrust(root.repoUrl)" in config
    # 对话框调的后端入口固定是这七个（注释里提到的 getRepos 也在内）；
    # 出现第八个名字即说明本阶段偷偷加了后端能力。
    called = set(re.findall(r"appBridge\.(\w+)\(", config))
    assert called == {
        "getRepos",
        "refreshRepos",
        "confirmRepoTrust",
        "rejectRepoTrust",
        "setRepoEnabled",
        "setRepoPinnedRef",
        "removeRepo",
    }, called
