import QtQuick 2.15
import QtQuick.Controls 2.15 as QQC
import QtQuick.Layouts 1.15
import RinUI
import "../helpers/SourceBadges.js" as Badges
import "../helpers/FocusScroll.js" as FocusScroll

/**
 * 开源文库条目列表面板（联邦聚合条目的统一展示）。
 *
 * 分组 / 筛选 / 搜索 / 展开状态全部在 Python 侧的 OpenLibraryListModel
 * （appBridge.openLibraryModel）：本面板只把 entries 喂给模型，再用**单个
 * ListView** 渲染扁平行（header / entry / history）。
 *
 * - 虚拟化：只实例化可视区内的行。旧结构「Column + Repeater 全量实例化每组
 *   每条」在条目多时首屏成本线性增长（2026-10-18 review P2）。
 * - 增量：展开/收起、历史切换由模型对该组做行插入/删除，其余 delegate 不动。
 * - 展开状态：用户切换过的组会记住（持久化）；没切换过的组——第一组
 *   展开，其余收起（HCI H6，ADR-430）；搜索时命中组自动展开，仍可逐组收起。
 * - 组头精简：源名 + 条目数 + 刷新 + 详情；订阅名只在多个订阅并存时显示，
 *   信任徽章只在待确认/验证失败时显示，tier 与上限细节进源详情弹窗。
 * - 随机源（rule/script/bridge）默认只显示最新一条，组尾「显示更早 N 条」。
 * - 状态叠加：加载中 / 错误(重试) / 空（引导添加订阅）/ 无匹配
 * - 选中高亮由父级通过 selectedEntry 驱动（entry_id + authority 相等判定）
 *
 * ⚠️ delegate 用 Loader 切三种行组件，组件必须声明为 Loader 的直接子项
 * （否则加载项看不到 delegate 的 model 上下文，见 AGENTS.md 陷阱）。
 */
Frame {
    id: root
    objectName: "repoEntriesPanel"  // ui-probe 场景定位锚点

    // ---- 输入 ----
    property var entries: []            // 联邦聚合的原始条目 dict
    property bool loading: false
    property string errorText: ""
    property var selectedEntry: null    // 由父级设置，用于条目高亮
    // 正在刷新的源 authority（'' = 无）：驱动「源组头」刷新动画（一份）。
    // 与 loading 分层：列表级刷新（顶部/右侧）盖整列表动画，源级刷新
    // 只在对应源组头转圈，列表保持可交互。
    property string refreshingSource: ""
    // 并发刷新集合（authority 列表）：多源同时刷新时各自组头各播一份动画
    property var refreshingSources: []
    // authority -> {state: "ok"|"failed", message, checked_at}（源健康芯片）
    property var sourceStatuses: ({})

    // ---- 输出 ----
    signal entryClicked(var entry)      // 点击条目，透传原始条目对象
    signal entryActivated(var entry)    // 双击条目：选中并直接载入跟打
    signal refreshRequested()           // 顶部刷新 / 错误态重试
    signal addRepoRequested()           // 「添加订阅」按钮（空态）
    signal subscriptionsRequested()     // 「我的订阅」：订阅级列表（含无条目的订阅）
    signal discoveryRequested()         // 空态「浏览注册表」：直达发现页（HCI H6）
    signal refreshSourceRequested(string authority)  // 源（authority）级刷新请求
    signal sourceInfoRequested(string authority)    // 打开源详情弹窗
    signal manageRepoRequested(string repoId, string url)  // 进入该源所属订阅源管理

    // ---- 内部 ----
    readonly property var olModel: appBridge ? appBridge.openLibraryModel : null
    property bool _filterSyncing: false  // ComboBox 模型重建去重守卫
    // ADR-439（R4 第三遍）：加载后焦点回归目标（"" | "refreshAll" |
    // "errorRetry"）——刷新/重试点下后按钮禁用或隐藏，焦点会滑走；
    // 加载结束时焦点若已不在面板内则回落到发起处。
    property string _focusReturnTarget: ""

    // ADR-439（R4 第三遍）：焦点是否还在面板的可获焦控件上——在，说
    // 明用户加载期间已自行走开，不抢焦点；不在（滑到了面板根），才按
    // _focusReturnTarget 回落。
    function _panelFocusInside() {
        return repoRefreshAll.activeFocus || searchField.activeFocus
            || sourceFilterCombo.activeFocus || groupList.activeFocus
            || errorRetryButton.activeFocus
    }

    // ADR-439（R4 第三遍）：加载结束后的焦点回落——刷新全部回刷新按钮；
    // 错误重试：错还在回重试按钮，错没了回列表首行，列表也空了回空态
    // 「添加订阅」按钮；焦点已在面板内时不做任何事。
    function _maybeRestoreFocus() {
        if (root._focusReturnTarget === "") return
        var target = root._focusReturnTarget
        root._focusReturnTarget = ""
        if (root._panelFocusInside()) return
        if (target === "refreshAll") {
            repoRefreshAll.forceActiveFocus()
        } else if (target === "errorRetry") {
            if (errorRetryButton.visible) errorRetryButton.forceActiveFocus()
            else if (groupList.visible && groupList.count > 0) groupList.forceActiveFocus()
            else if (emptyAddRepoButton.visible) emptyAddRepoButton.forceActiveFocus()
        }
    }

    // ADR-439（R4 第三遍）：加载结束 → 按 _focusReturnTarget 回落焦点。
    onLoadingChanged: if (!root.loading) root._maybeRestoreFocus()


    Layout.fillHeight: true
    Layout.fillWidth: true
    Layout.minimumWidth: 220
    radius: 6
    hoverable: false
    padding: 8

    function _isObject(value) {
        return value !== null && typeof value === "object" && !(Array.isArray(value) || Object.prototype.toString.call(value) === "[object V4Sequence]")
    }

    // 列表预览：inline 全文（rule/script/bridge）优先，instance 用 preview 摘要；
    // 只认字符串，对象不显示 [object Object]。
    function entryPreview(entry) {
        if (!root._isObject(entry)) return ""
        if (typeof entry.content === "string" && entry.content !== "")
            return entry.content
        return typeof entry.preview === "string" ? entry.preview : ""
    }

    // 权利行（D4-part2，ADR-421）：摘要透传的 author / license 只读展示，
    // 如“李白 · 公有领域”；缺失任一字段即不显示该行。source（出处说明）
    // 较长，只在详情 JSON 里，不进列表行。
    function _rightsCaption(entry) {
        if (!root._isObject(entry)) return ""
        var author = typeof entry.author === "string" ? entry.author : ""
        var license = typeof entry.license === "string" ? entry.license : ""
        if (!author && !license) return ""
        var label = license === "public-domain" ? qsTr("公有领域")
            : license === "original" ? qsTr("作者原创") : license
        if (author && label) return author + " · " + label
        return author || label
    }

    function _charCount(entry) {
        if (!root._isObject(entry)) return 0
        // 字数只认有限正数；Inf/负数/字符串不遮蔽另一个合法字段。
        if (typeof entry.char_count === "number" && isFinite(entry.char_count)
                && entry.char_count > 0)
            return entry.char_count
        if (typeof entry.charCount === "number" && isFinite(entry.charCount)
                && entry.charCount > 0)
            return entry.charCount
        return 0
    }

    // 选中判定：entry_id + authority 同时相等才视为同一条目
    function _isSelected(entry) {
        if (!root._isObject(root.selectedEntry) || !root._isObject(entry))
            return false
        // 空身份不互判选中（否则 Enter 会误载入无身份条目）。
        if (typeof entry.entry_id !== "string" || entry.entry_id === "")
            return false
        if (typeof root.selectedEntry.entry_id !== "string"
                || root.selectedEntry.entry_id === "")
            return false
        return root.selectedEntry.entry_id === entry.entry_id
            && (typeof root.selectedEntry.authority === "string"
                ? root.selectedEntry.authority : "")
               === (typeof entry.authority === "string" ? entry.authority : "")
    }

    // 组刷新动画判定：并发集合优先；单值属性作为旧绑定回退
    function _isRefreshingKey(key) {
        if (typeof key !== "string" || key === "") return false
        // 集合只认真数组：字符串不做子串匹配、{length} 不崩。
        if ((Array.isArray(root.refreshingSources) || Object.prototype.toString.call(root.refreshingSources) === "[object V4Sequence]")
                && root.refreshingSources.length > 0)
            return root.refreshingSources.indexOf(key) !== -1
        return typeof root.refreshingSource === "string"
            && root.refreshingSource.length > 0 && root.refreshingSource === key
    }

    // 源健康状态（sourceStatuses 映射；不存在 = 尚未有手动刷新结果）
    function _statusOf(key) {
        if (typeof key !== "string" || !root._isObject(root.sourceStatuses))
            return null
        // 原型键（constructor/toString 等）不命中，只认自有属性。
        if (!Object.prototype.hasOwnProperty.call(root.sourceStatuses, key))
            return null
        var status = root.sourceStatuses[key]
        return root._isObject(status) ? status : null
    }

    // HCI H8（ADR-432）：源级刷新失败的悬停说明换成人话。后端信号原文
    // （registry_adapter.py 的“刷新失败（网络不可达或源不可用），当前显示
    // 的是缓存快照”）保持不动，只在展示层转述；按子串匹配（worker 失败
    // 路径可能带 error_prefix 前缀）；未知文案原样透传。
    function _plainSourceStatusMessage(message) {
        if (typeof message !== "string") message = ""
        if (message.indexOf("刷新失败（网络不可达或源不可用），当前显示的是缓存快照") !== -1)
            return qsTr("这次没刷到新内容，下面是上次缓存的旧内容")
        if (message === "")
            return qsTr("这次没刷到新内容，下面是上次缓存的旧内容")
        return message
    }

    // ADR-807：悬停提示里的解释此前只有鼠标悬停能看到——键盘焦点行
    // 播报只有行名（ADR-797），读屏用户拿不到失败全文 / 缓存上限 /
    // 新鲜度解释，组头徽章状态也不在行名里。解释文案抽单一事实源，
    // 悬停提示与行 Accessible.description 共用同一句，不各写一份。
    function _cacheExplanation(cnt, maxN) {
        return maxN > 0
            ? qsTr("当前缓存 %1 条，仓库声明上限 %2 条").arg(cnt).arg(maxN)
            : qsTr("当前缓存 %1 条").arg(cnt)
    }

    function _freshnessExplanation(fr) {
        if (fr === "on_demand")
            return qsTr("每次返回随机内容，可在源组头点刷新抽新")
        if (fr === "stale")
            return qsTr("内容已过期，可在源组头点刷新获取最新")
        if (typeof fr === "string" && fr !== "")
            return qsTr("内容为最新")
        return ""
    }

    // 组头行 description：副行（所属订阅）+ 只在需要注意时出现的
    // 信任/权利徽章 + 刷新失败全文 + 缓存上限；无附加信息时为空串，
    // 不报假信息。徽章出现条件与组头徽章 visible 同口径。
    function _headerRowDescription(subtitle, trustState, rightsStatus,
                                   claimedBy, count, maxEntries, groupKey) {
        var parts = []
        if (typeof subtitle === "string" && subtitle.length > 0)
            parts.push(subtitle)
        if (trustState === "pending" || trustState === "failed")
            parts.push(Badges.trustLabel(trustState))
        if (rightsStatus === "disputed" || rightsStatus === "unmaintained")
            parts.push(rightsStatus === "unmaintained"
                       && typeof claimedBy === "string" && claimedBy.length > 0
                       ? Badges.claimedBadgeLabel()
                       : Badges.rightsStatusLabel(rightsStatus))
        var status = root._statusOf(groupKey)
        if (status !== null && status.state === "failed")
            parts.push(root._plainSourceStatusMessage(
                           typeof status.message === "string"
                           ? status.message : ""))
        if (typeof maxEntries === "number" && maxEntries > 0)
            parts.push(root._cacheExplanation(count, maxEntries))
        return parts.join("；")
    }

    // 条目行 description：分段徽章 + 新鲜度解释（徽章短词的展开）。
    function _entryRowDescription(entry) {
        if (!root._isObject(entry)) return ""
        var parts = []
        if (entry.content_mode === "segmented")
            parts.push(qsTr("分段"))
        var fresh = root._freshnessExplanation(
            typeof entry.freshness === "string" ? entry.freshness : "")
        if (fresh.length > 0)
            parts.push(fresh)
        return parts.join("；")
    }

    // 先落地尚在去抖中的搜索词：否则「清空搜索后立刻点组头」会把切换记到
    // 搜索态里，随后去抖触发、搜索态清空，这次点击就丢了
    function _flushSearch() {
        if (searchDebounce.running) {
            searchDebounce.stop()
            if (root.olModel) root.olModel.setSearch(searchField.text)
        }
    }

    function toggleGroup(key) {
        if (typeof key !== "string" || key === "") return
        root._flushSearch()
        if (root.olModel) root.olModel.toggleGroup(key)
    }
    function toggleHistory(key) {
        if (typeof key !== "string" || key === "") return
        if (root.olModel) root.olModel.toggleHistory(key)
    }

    // HCI H9（ADR-433）：键盘操作当前行。焦点行状态只在 QML 层维护，
    // 不改 OpenLibraryListModel 的行结构；展开态真值与组头/历史行号
    // 问模型只读槽（ADR-899），delegate 的 expanded 角色只作展示。
    function _currentRowInfo() {
        var item = groupList.currentItem
        if (!item) return null
        return { kind: typeof item.rowKind === "string" ? item.rowKind : "",
                 entry: root._isObject(item.rowEntry) ? item.rowEntry : null,
                 groupKey: typeof item.rowGroupKey === "string" ? item.rowGroupKey : "",
                 expanded: item.rowGroupExpanded === true,
                 historyExpanded: item.rowHistoryExpanded === true }
    }

    // ADR-899：键盘切换展开/历史后，焦点行确定地落回组头/历史行。
    // 收起会删掉当前条目行，ListView 的 currentIndex/currentItem
    // 清理时序平台间不一致（macOS CI 实测：Left 收起后 Right 被吞、
    // 焦点行丢失）；行号问模型（groupRowIndex），不依赖 delegate
    // 是否已创建或已清理。多组时也落回本组组头，不是列表首行。
    function _restoreKeyboardRow(key, kind) {
        if (!root.olModel) return
        var idx = root.olModel.groupRowIndex(key, kind)
        if (idx >= 0) groupList.currentIndex = idx
        groupList.forceActiveFocus()
    }

    // Enter：条目行——未选中先选中、已选中再按一次直接载入（双击的
    // 键盘等价）；Ctrl+Enter：条目行直接载入；组头行——展开/收起；
    // 历史行——展开/收起历史。Space 与 Enter 同义。
    function _activateCurrentRow(loadDirect) {
        var info = root._currentRowInfo()
        if (!info) return
        if (info.kind === "entry" && info.entry) {
            if (loadDirect === true || root._isSelected(info.entry))
                root.entryActivated(info.entry)
            else
                root.entryClicked(info.entry)
        } else if (info.kind === "header" && info.groupKey) {
            root.toggleGroup(info.groupKey)
            root._restoreKeyboardRow(info.groupKey, "header")
        } else if (info.kind === "history" && info.groupKey) {
            root.toggleHistory(info.groupKey)
            root._restoreKeyboardRow(info.groupKey, "history")
        }
    }

    // 左/右方向键：只在当前态与目标不一致时切换（已收起时按左不做事，
    // 避免误触把组翻个面）。当前态问模型真值（isExpanded），不读
    // delegate 的 expanded 角色缓存——行移除清理未完时它可能是旧值
    // （ADR-899，macOS CI 实测 Right 被吞）。切换后焦点行落回组头：
    // 在条目行按 Left 收起，当前行随即被删，焦点不能跟着消失。
    function _setCurrentGroupExpanded(want) {
        if (typeof want !== "boolean") return
        var info = root._currentRowInfo()
        if (!info || !info.groupKey) return
        var expanded = root.olModel
            ? root.olModel.isExpanded(info.groupKey) : info.expanded
        if (expanded === want) return
        root.toggleGroup(info.groupKey)
        root._restoreKeyboardRow(info.groupKey, "header")
    }

    // ADR-444（I5 收口）：组头刷新/详情按钮的键盘等价——行内快捷键。
    // R：刷新当前行所属源（与组头刷新按钮同一入口 + 同一使能守卫）；
    // I：打开当前行所属源的详情（与组头详情按钮同一入口）。
    // 三种行（组头/条目/历史）都带 rowGroupKey，故焦点落在哪一行都能
    // 对所属源操作，不必先把焦点移到组头。只在列表持有键盘焦点时生
    // 效——搜索框里敲字母不受影响；Tab 链不动（H9“列表整体进出”模型），
    // delegate 里的两个按钮本身不进 Tab 链；零文案改动（R2：不补提示文字，
    // 快捷键只记在 ADR 与测试里，与 ADR-439 的 Enter/Space 同款处理）。
    function _refreshCurrentRowGroup() {
        var info = root._currentRowInfo()
        if (!info || !info.groupKey) return
        // 与组头刷新按钮 enabled 绑定同款守卫：列表级加载中、该源正在
        // 刷新时不发请求（重复按 R 不重复刷新）。
        if (root.loading || root._isRefreshingKey(info.groupKey)) return
        root.refreshSourceRequested(info.groupKey)
    }
    function _openCurrentRowSourceInfo() {
        var info = root._currentRowInfo()
        if (!info || !info.groupKey) return
        root.sourceInfoRequested(info.groupKey)
    }

    // 来源筛选模型跟随 olModel.sourceLabels；保留之前选中的 label
    function rebuildSourceFilter() {
        var prev = (sourceFilterCombo.currentIndex > 0 && sourceFilterCombo.currentIndex < sourceFilterModel.count)
                   ? sourceFilterModel.get(sourceFilterCombo.currentIndex).label : ""
        if (typeof prev !== "string") prev = ""
        // labels 只认字符串数组：字符串不逐字拆、null 不崩后卡死标志。
        var rawLabels = root.olModel ? root.olModel.sourceLabels : []
        var labels = []
        if ((Array.isArray(rawLabels) || Object.prototype.toString.call(rawLabels) === "[object V4Sequence]")) {
            for (var j = 0; j < rawLabels.length; j++)
                if (typeof rawLabels[j] === "string") labels.push(rawLabels[j])
        }
        root._filterSyncing = true
        try {
            sourceFilterModel.clear()
            sourceFilterModel.append({ label: qsTr("全部来源") })
            var idx = 0
            for (var i = 0; i < labels.length; i++) {
                sourceFilterModel.append({ label: labels[i] })
                if (labels[i] === prev) idx = i + 1
            }
            sourceFilterCombo.currentIndex = idx
        } finally {
            root._filterSyncing = false
        }
    }

    function _pushEntries() {
        if (root.olModel)
            root.olModel.setEntries((Array.isArray(root.entries) || Object.prototype.toString.call(root.entries) === "[object V4Sequence]") ? root.entries : [])
    }

    onEntriesChanged: Qt.callLater(_pushEntries)
    Component.onCompleted: { _pushEntries(); rebuildSourceFilter() }

    Connections {
        target: root.olModel
        function onSourceLabelsChanged() { root.rebuildSourceFilter() }
    }


    ColumnLayout {
        anchors.fill: parent
        spacing: 8

        // ---- 头部：标题 + 添加订阅 + 刷新 ----
        // HCI H11（ADR-435）：行高 28 → 32 px，容纳 32 px 的刷新按钮。
        RowLayout {
            Layout.fillWidth: true
            Layout.preferredHeight: 32 * Utils.textScale  // ADR-820
            spacing: 8

            IconWidget {
                Layout.preferredWidth: 18 * Utils.textScale  // ADR-820
                Layout.preferredHeight: 18 * Utils.textScale  // ADR-820
                icon: "ic_fluent_cloud_arrow_down_20_regular"
                color: Theme.currentTheme.colors.primaryColor
            }

            Text {
                Layout.fillWidth: true
                Layout.minimumWidth: 0
                typography: Typography.BodyStrong
                text: qsTr("开源文本")
                wrapMode: Text.NoWrap
                elide: Text.ElideRight
            }

            BusyIndicator {
                Accessible.ignored: true
                Layout.preferredWidth: 18 * Utils.textScale  // ADR-820
                Layout.preferredHeight: 18 * Utils.textScale  // ADR-820
                running: root.loading
                visible: running
            }

            Item { Layout.fillWidth: true }

            // 订阅级入口：待信任 / 失败 / 已禁用 / 空源的订阅没有条目组，
            // 只能在这里看到和管理（添加订阅也在其中）
            Button {
                objectName: "repoSubscriptionsButton"
                text: qsTr("我的订阅")
                icon.name: "ic_fluent_settings_20_regular"
                flat: true
                onClicked: root.subscriptionsRequested()
            }

            // HCI H11（ADR-435）：列表头目标放大到 32 px（RinUI
            // Button 下限，Fitts 定律），与组头按钮同尺寸。
            ToolButton {
                id: repoRefreshAll
                objectName: "repoRefreshAll"
                Layout.preferredWidth: 32
                Layout.preferredHeight: 32
                icon.name: "ic_fluent_arrow_sync_20_regular"
                flat: true
                enabled: !root.loading
                onClicked: {
                    // ADR-439（R4 第三遍）：记下焦点回归目标——加载期按钮
                    // 禁用、焦点滑走，加载结束时回落到本按钮。
                    root._focusReturnTarget = "refreshAll"
                    root.refreshRequested()
                }
                // ADR-793：图标按钮无文字，提示即其唯一名称——获焦时
                // 也显示（ADR-457 同款），并收进 Accessible.name 供读屏；
                // pressed 时隐藏 + delay 600：否则提示在按下/松开间
                // 弹出吃掉点击、源详情弹窗打不开（场景
                // app-open-library-dialogs-keyboard 实证，单加
                // !pressed 守卫不够，退出动画期 overlay 仍吃松开）。
                Accessible.name: qsTr("刷新全部源")
                ToolTip { id: refreshAllTip; text: qsTr("刷新全部源"); delay: 600; visible: (parent.hovered || parent.activeFocus || refreshAllTip.hovered) && !parent.pressed }
                // HCI H9（ADR-433）：Tab 链按设计 S-09 走——搜索框 →
                // 来源筛选 → 列表 → 组头按钮 → 底部操作；表头按钮的
                // 下一站是搜索框（不是默认的来源筛选，见下）。
                KeyNavigation.tab: searchField
            }
        }

        // ---- 筛选行：来源 + 搜索 ----
        // ADR-438（R4 第二遍，B9）：「来源筛选」标签删了——下拉框位置 +
        // 选项自明；Tab 链不变（搜索框 → 来源筛选下拉框 → 列表）。
        RowLayout {
            Layout.fillWidth: true
            spacing: 8

            ListModel { id: sourceFilterModel }

            ComboBox {
                Accessible.name: qsTr("来源筛选")
                id: sourceFilterCombo
                Layout.preferredWidth: 150
                model: sourceFilterModel
                textRole: "label"
                // HCI H9（ADR-433）：Tab 链——搜索框 → 本筛选 → 列表。
                KeyNavigation.tab: groupList
                KeyNavigation.backtab: searchField
                onCurrentIndexChanged: {
                    // textRole/valueRole 下 onActivated 不触发，统一走 currentIndex；
                    // 模型重建期间（_filterSyncing）不响应，防止重复重建
                    if (root._filterSyncing) return
                    if (root.olModel)
                        root.olModel.setSourceFilter((currentIndex > 0 && currentIndex < sourceFilterModel.count)
                                                     ? sourceFilterModel.get(currentIndex).label : "")
                }
            }

            TextField {
                Accessible.name: qsTr("搜索")
                id: searchField
                objectName: "repoSearchField"
                Layout.fillWidth: true
                Layout.preferredHeight: 30
                // ADR-438（R4 第二遍，B8）：搜索框 placeholder 删了——
                // 搜索框在筛选行内，上下文自明；同发现页 A4。
                // HCI H10（ADR-434）：RinUI TextField 自带清除按钮
                // （clearBtn），但只在获焦时才显示——输完词点进列表后 ✕
                // 就消失，用户想清空得先点回输入框。附录项 7 已核实：
                // 现成能力有，但焦点门控不符合“有词才显示”。故关掉内置
                // （clearEnabled: false），改用行内覆盖的 ✕ 按钮：有词
                // 就显示，点后清空并经去抖恢复全表；右内边距同步留出
                // 30 px，免得文字跑到按钮底下。
                clearEnabled: false
                // ADR-834：Esc 清空（清除钮 NoFocus 不进 Tab 链，
                // 键盘清空靠 Esc；空框 Esc 不接管）。
                escapeClearEnabled: true
                rightPadding: 30
                // HCI H9（ADR-433）：Tab 链——表头按钮 → 本框 → 来源
                // 筛选 → 列表；Down 直接把焦点送进列表（焦点行从首行起），
                // Tab 到搜索框后不用再 Tab 一次就能方向键浏览条目。
                KeyNavigation.tab: sourceFilterCombo
                KeyNavigation.backtab: repoRefreshAll
                Keys.onDownPressed: function(event) {
                    if ((event.modifiers & (Qt.AltModifier | Qt.MetaModifier)) !== 0) return
                    groupList.forceActiveFocus()
                    if (groupList.currentIndex < 0 && groupList.count > 0)
                        groupList.currentIndex = 0
                    event.accepted = true
                }
                // 去抖：搜索变化 = 模型整表 reset，200ms 合并连续输入
                onTextChanged: {
                    searchDebounce.restart()
                }

                Timer {
                    id: searchDebounce
                    interval: 200
                    onTriggered: if (root.olModel) root.olModel.setSearch(searchField.text)
                }

                // HCI H10（ADR-434）：搜索清除按钮（见上 clearEnabled
                // 注释）。覆盖在输入框右端，不进 Tab 链（NoFocus，H9
                // 的 Tab 链不变）；点后清空文本，去抖随后把全表恢复。
                ToolButton {
                    id: searchClearButton
                    objectName: "repoSearchClearButton"
                    anchors.right: parent.right
                    anchors.rightMargin: 2
                    anchors.verticalCenter: parent.verticalCenter
                    // ADR-810：清除钮 22x22 < WCAG 2.5.8 下限 24，
                    // 提到 28x28（搜索框高 32 内，图标不变）。
                    width: 28
                    height: 28
                    icon.name: "ic_fluent_dismiss_20_regular"
                    flat: true
                    focusPolicy: Qt.NoFocus
                    visible: searchField.text.length > 0
                    onClicked: searchField.text = ""
                    Accessible.name: qsTr("清除搜索")
                    ToolTip { id: clearSearchTip; text: qsTr("清除搜索"); delay: 600; visible: (parent.hovered || parent.activeFocus || clearSearchTip.hovered) && !parent.pressed }
                }
            }
        }

        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 1
            color: Theme.currentTheme.colors.cardBorderColor
        }

        // ---- 列表区（状态叠加） ----
        Item {
            Layout.fillWidth: true
            Layout.fillHeight: true
            ListView {
                id: groupList
                objectName: "repoGroupList"
                anchors.fill: parent
                clip: true
                model: root.olModel
                spacing: 0
                reuseItems: false
                boundsBehavior: Flickable.StopAtBounds
                visible: !root.loading && root.errorText.length === 0 && count > 0
                QQC.ScrollBar.vertical: QQC.ScrollBar { policy: QQC.ScrollBar.AsNeeded }

                // HCI H9（ADR-433）：键盘可达。keyNavigationEnabled 只
                // 接管上下方向键（纵向列表），左右/回车/空格由下方 Keys
                // 处理；焦点行（currentIndex）与选中态（selectedEntry）
                // 是两回事——焦点行只画描边环，选中行是底色 + 左指示条。
                keyNavigationEnabled: true
                activeFocusOnTab: true
                KeyNavigation.backtab: sourceFilterCombo
                Accessible.name: qsTr("开源文本列表")
                // ADR-797：键盘移行播报行名（焦点在列表本体、行内
                // Text 不在无障碍树）；鼠标点行先设 currentIndex 后
                // forceActiveFocus，未获焦时不播。获焦时已有焦点行
                // 也播一次（Tab 进列表定位）。
                onCurrentIndexChanged: {
                    if (activeFocus && currentItem && currentItem.Accessible.name)
                        Accessible.announce(currentItem.Accessible.name,
                                            Accessible.Polite)
                }
                // Tab 进列表时焦点行从首行起（currentIndex 为 -1 时
                // 下方向键也会落到首行，这里只是让焦点环立刻可见）。
                onActiveFocusChanged: {
                    if (!activeFocus) return
                    if (currentIndex < 0 && count > 0)
                        currentIndex = 0
                    else if (currentItem && currentItem.Accessible.name)
                        Accessible.announce(currentItem.Accessible.name,
                                            Accessible.Polite)
                }
                // ADR-789：模型在获焦后才到/重建时同样补焦点行。
                onCountChanged: {
                    if (activeFocus && currentIndex < 0 && count > 0)
                        currentIndex = 0
                }
                // Enter/Space：选中 / 二次载入 / 组头展开收起（见
                // _activateCurrentRow）；Ctrl+Enter：条目直接载入。
                // 注意：这里不接 Up/Down——纵向列表的上下导航由
                // keyNavigationEnabled 负责，接了反而会吞掉原生移动。
                Keys.onReturnPressed: function(event) {
                    if (event.modifiers !== Qt.NoModifier
                            && event.modifiers !== Qt.KeypadModifier
                            && event.modifiers !== Qt.ControlModifier) return
                    root._activateCurrentRow(
                        (event.modifiers & Qt.ControlModifier) !== 0)
                    event.accepted = true
                }
                Keys.onEnterPressed: function(event) {
                    if (event.modifiers !== Qt.NoModifier
                            && event.modifiers !== Qt.KeypadModifier
                            && event.modifiers !== Qt.ControlModifier) return
                    root._activateCurrentRow(
                        (event.modifiers & Qt.ControlModifier) !== 0)
                    event.accepted = true
                }
                Keys.onSpacePressed: function(event) {
                    if (event.modifiers !== Qt.NoModifier && event.modifiers !== Qt.KeypadModifier) return
                    root._activateCurrentRow(false)
                    event.accepted = true
                }
                Keys.onLeftPressed: function(event) {
                    if (event.modifiers !== Qt.NoModifier && event.modifiers !== Qt.KeypadModifier) return
                    root._setCurrentGroupExpanded(false)
                    event.accepted = true
                }
                Keys.onRightPressed: function(event) {
                    if (event.modifiers !== Qt.NoModifier && event.modifiers !== Qt.KeypadModifier) return
                    root._setCurrentGroupExpanded(true)
                    event.accepted = true
                }
                // R / I：组头刷新 / 详情按钮的键盘等价（ADR-444，I5 收口）。
                // 只接无修饰键（Shift 除外：Shift+R 仍是 R）；Ctrl/Alt/Meta
                // 组合不吞，留给以后。Return/Space/方向键走各自的专用处理
                // 器，不进这里（专用处理先接、接了就不再进 onPressed）。
                Keys.onPressed: function(event) {
                    // ADR-829：PageUp/PageDown 翻页、Home/End 首末行
                    // （keyNavigationEnabled 只接上下单步）。
                    if (FocusScroll.handleListNavKey(groupList, event, ListView.Contain)) return
                    if ((event.modifiers & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier)) !== 0) return
                    if (event.key === Qt.Key_R) {
                        root._refreshCurrentRowGroup()
                        event.accepted = true
                    } else if (event.key === Qt.Key_I) {
                        root._openCurrentRowSourceInfo()
                        event.accepted = true
                    }
                }

                // 展开/收起：后续行位移平滑（插入行不做 opacity 入场——
                // 动画未跑完前行 opacity=0，被 ui-probe 与辅助功能视为不可见）
                displaced: Transition {
                    NumberAnimation { property: "y"
                        duration: Utils.animationDuration(Utils.animationSpeed); easing.type: Easing.OutQuint }
                }

                delegate: Loader {
                    id: rowLoader
                    width: groupList.width
                    // header 行之间留组间距（第一组除外）
                    readonly property real topGap: (model.kind === "header" && index > 0) ? 8 : 0
                    height: item ? item.height : 0
                    // HCI H9（ADR-433）：键盘操作的行身份——model 角色只
                    // 在 delegate 上下文里可读，这里一次性读出来供
                    // _currentRowInfo() 与焦点环使用；rowFocused 是焦点行
                    // （currentIndex）且列表正持有键盘焦点，与选中态无关。
                    readonly property string rowKind: model.kind || ""
                    readonly property var rowEntry: model.kind === "entry" ? model.entry : null
                    readonly property string rowGroupKey: model.groupKey || ""
                    readonly property bool rowGroupExpanded: !!model.expanded
                    readonly property bool rowHistoryExpanded: !!model.historyExpanded
                    readonly property bool rowFocused:
                        ListView.isCurrentItem && groupList.activeFocus
                    // ADR-797：行名挂在 Loader 上统一三类行（组头/
                    // 条目/历史切换），取各自可见主文字；组头展开态
                    // 视觉靠 chevron 旋转、Qt Accessible 无 expanded
                    // 位，写进行名。selected 只给条目的持久选中态
                    // （底色 + 指示条），组头/历史行不冒充选中。
                    Accessible.role: Accessible.ListItem
                    Accessible.name: model.kind === "header"
                        ? qsTr("%1，%2 条，%3").arg(model.name).arg(model.count)
                              .arg(model.expanded ? qsTr("已展开") : qsTr("已收起"))
                        : model.kind === "entry"
                          ? ((model.entry && typeof model.entry.title === "string" && model.entry.title)
                             || (model.entry && typeof model.entry.entry_id === "string" ? model.entry.entry_id : ""))
                          : (model.historyExpanded
                             ? qsTr("收起历史")
                             : qsTr("显示更早 %1 条").arg(model.historyCount))
                    Accessible.selectable: model.kind === "entry"
                    Accessible.selected: model.kind === "entry"
                        && root._isSelected(rowLoader.rowEntry)
                    // ADR-839：读屏 Press 与 Enter 同义（条目选中/
                    // 二次载入、组头与历史行展开收起）；先同步
                    // 焦点行，_activateCurrentRow 读的是 currentItem。
                    Accessible.onPressAction: {
                        groupList.currentIndex = index
                        root._activateCurrentRow(false)
                    }
                    // ADR-807：悬停专属解释（失败全文/缓存上限/新鲜度）
                    // 与徽章状态进 description，键盘/读屏与悬停同信息。
                    Accessible.description: model.kind === "header"
                        ? root._headerRowDescription(
                              model.subtitle, model.trustState,
                              model.rightsStatus, model.claimedBy,
                              model.count, model.maxEntries, model.groupKey)
                        : model.kind === "entry"
                          ? root._entryRowDescription(model.entry)
                          : ""
                    sourceComponent: model.kind === "header" ? headerComp
                                   : model.kind === "entry" ? entryComp
                                   : historyComp

                    // ================= 组头 =================
                    Component {
                        id: headerComp

                        Item {
                            width: rowLoader.width
                            height: rowLoader.topGap + headerRect.height

                            Rectangle {
                                id: headerRect
                                // 验收锚点（ui-probe 场景按 objectName + groupKey 定位）
                                objectName: "repoGroupHeader"
                                readonly property string groupKey: model.groupKey
                                readonly property bool groupExpanded: model.expanded
                                readonly property var status: root._statusOf(model.groupKey)
                                readonly property bool refreshing: root._isRefreshingKey(model.groupKey)
                                // HCI H9（ADR-433）：键盘焦点态（供焦点环与场景断言）。
                                readonly property bool rowFocused: rowLoader.rowFocused
                                y: rowLoader.topGap
                                width: parent.width
                                // HCI H11（ADR-435）：组头高 38 → 40 px
                                //（副行版 46 → 48 px，保持 8 px 差），
                                //给 32 px 目标留出上下各 4 px 呼吸。
                                height: model.subtitle.length > 0 || (status !== null && status.state === "failed") ? 48 : 40
                                radius: 6
                                color: headerHover.containsMouse
                                       ? Theme.currentTheme.colors.subtleSecondaryColor
                                       : Theme.currentTheme.colors.controlColor
                                border.color: Theme.currentTheme.colors.cardBorderColor
                                border.width: 1
                                Behavior on color {
                                    ColorAnimation {
                                        duration: Utils.animationDuration(Utils.appearanceSpeed)
                                        easing.type: Easing.OutQuad
                                    }
                                }

                                // 整行点击 = 展开/收起（按钮子项位于其上方优先响应）
                                MouseArea {
                                    id: headerHover
                                    anchors.fill: parent
                                    cursorShape: Qt.PointingHandCursor
                                    hoverEnabled: true
                                    // HCI H9：鼠标点行也同步键盘焦点行，
                                    // 点后方向键从该行继续走。
                                    onClicked: {
                                        groupList.currentIndex = index
                                        groupList.forceActiveFocus()
                                        root.toggleGroup(model.groupKey)
                                    }
                                }

                                RowLayout {
                                    anchors.left: parent.left
                                    anchors.right: parent.right
                                    anchors.verticalCenter: parent.verticalCenter
                                    anchors.leftMargin: 10
                                    anchors.rightMargin: 8
                                    spacing: 8

                                    IconWidget {
                                        Layout.preferredWidth: 16 * Utils.textScale  // ADR-820
                                        Layout.preferredHeight: 16 * Utils.textScale  // ADR-820
                                        icon: "ic_fluent_chevron_right_20_regular"
                                        color: Theme.currentTheme.colors.textSecondaryColor
                                        transform: Rotation {
                                            angle: headerRect.groupExpanded ? 90 : 0
                                            origin.x: 8
                                            origin.y: 8
                                            Behavior on angle {
                                                NumberAnimation {
                                                    duration: Utils.animationDuration(Utils.animationSpeed)
                                                    easing.type: Easing.OutQuint
                                                }
                                            }
                                        }
                                    }

                                    ColumnLayout {
                                        Layout.fillWidth: true
                                        Layout.minimumWidth: 0
                                        spacing: 0

                                        RowLayout {
                                            Layout.fillWidth: true
                                            spacing: 6

                                            Text {
                                                Layout.fillWidth: true
                                                Layout.minimumWidth: 0
                                                text: model.name
                                                typography: Typography.BodyStrong
                                                color: Theme.currentTheme.colors.textColor
                                                wrapMode: Text.NoWrap
                                                elide: Text.ElideRight
                                                HoverHandler { id: groupNameHover }
                                                ToolTip {
                                                    id: groupNameTip
                                                    text: model.subtitle.length > 0
                                                          ? model.name + " · " + model.subtitle : model.name
                                                    visible: groupNameHover.hovered || groupNameTip.hovered
                                                }
                                            }

                                            // 信任徽章只在需要注意时出现（待确认 / 验证失败）
                                            Rectangle {
                                                visible: model.trustState === "pending" || model.trustState === "failed"
                                                Layout.preferredWidth: trustBadgeText.implicitWidth + 8
                                                Layout.preferredHeight: 16 * Utils.textScale  // ADR-820
                                                radius: 8 * Utils.textScale  // ADR-820
                                                readonly property color trustColor:
                                                    Badges.trustColor(model.trustState, Theme.currentTheme.colors)
                                                color: Qt.rgba(trustColor.r, trustColor.g, trustColor.b, 0.16)
                                                Text {
                                                    id: trustBadgeText
                                                    anchors.centerIn: parent
                                                    text: Badges.trustLabel(model.trustState)
                                                    typography: Typography.Caption
                                                    color: parent.trustColor
                                                }
                                            }

                                            // 权利争议 / 无人维护徽章（D6 / ADR-462）：
                                            // disputed 与 unmaintained 的源继续服务，
                                            // 但组头明确提醒（unmaintained 为次要色弱化展示）。
                                            // ADR-465：unmaintained 且已认领时显示「已认领」
                                            // （认领中间态：有人接手、状态待改回），颜色不变。
                                            Rectangle {
                                                visible: model.rightsStatus === "disputed" || model.rightsStatus === "unmaintained"
                                                Layout.preferredWidth: rightsBadgeText.implicitWidth + 8
                                                Layout.preferredHeight: 16 * Utils.textScale  // ADR-820
                                                radius: 8 * Utils.textScale  // ADR-820
                                                readonly property color rightsColor:
                                                    Badges.rightsStatusColor(model.rightsStatus, Theme.currentTheme.colors)
                                                color: Qt.rgba(rightsColor.r, rightsColor.g, rightsColor.b, 0.16)
                                                Text {
                                                    id: rightsBadgeText
                                                    anchors.centerIn: parent
                                                    text: (model.rightsStatus === "unmaintained" && model.claimedBy && model.claimedBy.length > 0)
                                                          ? Badges.claimedBadgeLabel()
                                                          : Badges.rightsStatusLabel(model.rightsStatus)
                                                    typography: Typography.Caption
                                                    color: parent.rightsColor
                                                }
                                            }
                                        }

                                        RowLayout {
                                            Layout.fillWidth: true
                                            spacing: 6
                                            visible: model.subtitle.length > 0
                                                     || (headerRect.status !== null && headerRect.status.state === "failed")

                                            // 所属订阅：仅在多个订阅并存时显示（模型给空串即隐藏）
                                            Text {
                                                Layout.fillWidth: true
                                                Layout.minimumWidth: 0
                                                visible: model.subtitle.length > 0
                                                text: model.subtitle
                                                typography: Typography.Caption
                                                color: Theme.currentTheme.colors.textSecondaryColor
                                                wrapMode: Text.NoWrap
                                                elide: Text.ElideRight
                                            }

                                            // 源级健康芯片：失败时明确「正在显示缓存」，不盖整列表
                                            Rectangle {
                                                visible: headerRect.status !== null && headerRect.status.state === "failed"
                                                Layout.preferredHeight: 16 * Utils.textScale  // ADR-820
                                                Layout.preferredWidth: failText.implicitWidth + 10
                                                radius: 8 * Utils.textScale  // ADR-820
                                                color: Qt.rgba(Theme.currentTheme.colors.systemCautionColor.r,
                                                               Theme.currentTheme.colors.systemCautionColor.g,
                                                               Theme.currentTheme.colors.systemCautionColor.b, 0.18)
                                                Text {
                                                    id: failText
                                                    objectName: "repoGroupFailed"
                                                    anchors.centerIn: parent
                                                    // HCI H8（ADR-432）：“刷新失败 · 显示缓存”是
                                                    // 行话；chip 只留短句，完整解释放悬停提示。
                                                    text: qsTr("这次没刷到新内容")
                                                    typography: Typography.Caption
                                                    color: Theme.currentTheme.colors.systemCautionColor
                                                }
                                                ToolTip {
                                                    id: failTip
                                                    text: root._plainSourceStatusMessage(
                                                              headerRect.status ? headerRect.status.message : "")
                                                    visible: failHover.hovered || failTip.hovered
                                                }
                                                HoverHandler { id: failHover }
                                            }
                                            Item { Layout.fillWidth: model.subtitle.length === 0 }
                                        }
                                    }

                                    // 条目数：只在接近/超过仓库声明上限时带出上限（琥珀/红）
                                    Text {
                                        visible: root.width >= 300
                                        readonly property int cnt: model.count
                                        readonly property int maxN: model.maxEntries
                                        readonly property bool nearMax: maxN > 0 && cnt / maxN >= 0.8
                                        text: nearMax ? qsTr("%1 / %2 条").arg(cnt).arg(maxN) : qsTr("%1 条").arg(cnt)
                                        typography: Typography.Caption
                                        wrapMode: Text.NoWrap
                                        color: maxN > 0 && cnt > maxN ? Theme.currentTheme.colors.systemCriticalColor
                                               : nearMax ? Theme.currentTheme.colors.systemCautionColor
                                               : Theme.currentTheme.colors.textSecondaryColor
                                        HoverHandler { id: countHover }
                                        ToolTip {
                                            id: countTip
                                            text: root._cacheExplanation(parent.cnt, parent.maxN)
                                            visible: countHover.hovered || countTip.hovered
                                        }
                                    }

                                    // 源级刷新：按钮与 BusyIndicator 叠放（opacity 切换），不闪跳
                                    // HCI H11（ADR-435）：目标放大到 32 px。
                                    Item {
                                        Layout.preferredWidth: 32
                                        Layout.preferredHeight: 32

                                        ToolButton {
                                            objectName: "repoGroupRefresh"
                                            readonly property string groupKey: model.groupKey
                                            anchors.fill: parent
                                            icon.name: "ic_fluent_arrow_sync_20_regular"
                                            flat: true
                                            opacity: headerRect.refreshing ? 0 : 1
                                            enabled: !headerRect.refreshing && !root.loading
                                            Behavior on opacity {
                                                NumberAnimation {
                                                    duration: Utils.animationDuration(Utils.animationSpeedFaster)
                                                }
                                            }
                                            onClicked: root.refreshSourceRequested(model.groupKey)
                                            Accessible.name: model.sourceType === "ott-instance"
                                                ? qsTr("只刷新这个源（内容未变不刷新时间）")
                                                : qsTr("只刷新这个源")
                                            ToolTip {
                                                id: refreshGroupTip
                                                text: model.sourceType === "ott-instance"
                                                      ? qsTr("只刷新这个源（内容未变不刷新时间）")
                                                      : qsTr("只刷新这个源")
                                                delay: 600
                                                visible: (parent.hovered || parent.activeFocus || refreshGroupTip.hovered) && !parent.pressed
                                            }
                                        }
                                        BusyIndicator {
                                            Accessible.name: qsTr("正在刷新%1…").arg(model.name)
                                            anchors.centerIn: parent
                                            width: 16
                                            height: 16
                                            running: headerRect.refreshing
                                            visible: running
                                        }
                                    }

                                    // 源详情（类型/健康/调度覆盖 + 所属订阅管理）
                                    // HCI H11（ADR-435）：目标放大到 32 px。
                                    ToolButton {
                                        objectName: "repoGroupInfoButton"
                                        Layout.preferredWidth: 32
                                        Layout.preferredHeight: 32
                                        icon.name: "ic_fluent_info_20_regular"
                                        flat: true
                                        onClicked: root.sourceInfoRequested(model.groupKey)
                                        Accessible.name: qsTr("源详情与订阅管理")
                                        ToolTip { id: sourceInfoTip; text: qsTr("源详情与订阅管理"); delay: 600; visible: (parent.hovered || parent.activeFocus || sourceInfoTip.hovered) && !parent.pressed }
                                    }
                                }

                                // HCI H9（ADR-433）：键盘焦点环——焦点行描边，
                                // 与选中态（底色）区分；只在列表持有键盘焦点时显示。
                                // 纯 Rectangle 不拦截鼠标，点按仍落在下方 MouseArea。
                                Rectangle {
                                    anchors.fill: parent
                                    anchors.margins: 1
                                    color: "transparent"
                                    border.width: 2
                                    border.color: Theme.currentTheme.colors.primaryColor
                                    radius: 6
                                    visible: headerRect.rowFocused
                                }
                            }
                        }
                    }

                    // ================= 条目行（自绘，仿本地文库 ListViewDelegate 样式） =================
                    Component {
                        id: entryComp

                        Rectangle {
                            id: rowRoot
                            objectName: "repoEntryRow"
                            readonly property var entry:
                                root._isObject(model.entry) ? model.entry : ({})
                            readonly property string entryId: model.entryId
                            readonly property string groupKey: model.groupKey
                            readonly property bool rowSelected: root._isSelected(rowRoot.entry)
                            // HCI H9（ADR-433）：键盘焦点态（供焦点环与场景断言）。
                            readonly property bool rowFocused: rowLoader.rowFocused
                            width: rowLoader.width
                            height: rowLayout.implicitHeight + 12
                            color: (rowMouse.containsMouse && !rowRoot.rowSelected)
                                   ? Theme.currentTheme.colors.subtleSecondaryColor
                                   : (rowRoot.rowSelected
                                      ? Theme.currentTheme.colors.subtleTertiaryColor
                                      : "transparent")
                            Behavior on color {
                                ColorAnimation {
                                    duration: Utils.animationDuration(Utils.appearanceSpeed)
                                    easing.type: Easing.OutQuad
                                }
                            }

                            RowLayout {
                                id: rowLayout
                                anchors.left: parent.left
                                anchors.right: parent.right
                                anchors.verticalCenter: parent.verticalCenter
                                anchors.leftMargin: 18
                                anchors.rightMargin: 14
                                spacing: 8

                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 2

                                    Text {
                                        Layout.fillWidth: true
                                        Layout.minimumWidth: 0
                                        typography: Typography.Body
                                        text: (typeof rowRoot.entry.title === "string" && rowRoot.entry.title)
                                              || (typeof rowRoot.entry.entry_id === "string" ? rowRoot.entry.entry_id : "")
                                        color: Theme.currentTheme.colors.textColor
                                        wrapMode: Text.NoWrap
                                        elide: Text.ElideRight
                                        HoverHandler { id: entryTitleHover }
                                        ToolTip {
                                            id: entryTitleTip
                                            text: (typeof rowRoot.entry.title === "string" && rowRoot.entry.title)
                                              || (typeof rowRoot.entry.entry_id === "string" ? rowRoot.entry.entry_id : "")
                                            visible: entryTitleHover.hovered || entryTitleTip.hovered
                                        }
                                    }

                                    Text {
                                        Layout.fillWidth: true
                                        Layout.minimumWidth: 0  // ADR-820
                                        typography: Typography.Caption
                                        color: Theme.currentTheme.colors.textSecondaryColor
                                        text: root.entryPreview(rowRoot.entry)
                                        wrapMode: Text.Wrap
                                        maximumLineCount: 2
                                        elide: Text.ElideRight
                                        visible: text.length > 0
                                    }

                                    Text {
                                        Layout.fillWidth: true
                                        Layout.minimumWidth: 0  // ADR-820
                                        typography: Typography.Caption
                                        color: Theme.currentTheme.colors.textSecondaryColor
                                        text: root._rightsCaption(rowRoot.entry)
                                        wrapMode: Text.NoWrap
                                        elide: Text.ElideRight
                                        visible: text.length > 0
                                    }
                                }

                                ColumnLayout {
                                    Layout.alignment: Qt.AlignVCenter
                                    // ADR-820：元信息列随倍率（固定 112 在
                                    // 200% 把「N 字 · 内容 刚刚」左省略成
                                    // 「…容 刚刚」），上限为行宽一半保左列。
                                    Layout.maximumWidth: Math.min(132 * Utils.textScale,
                                                                  rowLayout.width / 2)
                                    Layout.preferredWidth: Math.min(112 * Utils.textScale,
                                                                    rowLayout.width / 2)
                                    Layout.minimumWidth: Math.min(112 * Utils.textScale,
                                                                  rowLayout.width / 2)
                                    spacing: 3

                                    RowLayout {
                                        Layout.alignment: Qt.AlignRight
                                        spacing: 4

                                        Rectangle {
                                            visible: rowRoot.entry.content_mode === "segmented"
                                            Layout.preferredWidth: segBadgeText.implicitWidth + 10
                                            Layout.preferredHeight: 18 * Utils.textScale  // ADR-820
                                            radius: 9 * Utils.textScale  // ADR-820
                                            color: Qt.rgba(Theme.currentTheme.colors.systemCautionColor.r,
                                                           Theme.currentTheme.colors.systemCautionColor.g,
                                                           Theme.currentTheme.colors.systemCautionColor.b, 0.16)
                                            Text {
                                                id: segBadgeText
                                                anchors.centerIn: parent
                                                text: qsTr("分段")
                                                typography: Typography.Caption
                                                color: Theme.currentTheme.colors.systemCautionColor
                                            }
                                        }

                                        // 新鲜度（on_demand 随机 / stale 可刷新 / fresh 最新）
                                        Rectangle {
                                            readonly property string fr: typeof rowRoot.entry.freshness === "string" ? rowRoot.entry.freshness : ""
                                            visible: fr !== ""
                                            Layout.preferredWidth: freshBadgeText.implicitWidth + 12
                                            Layout.preferredHeight: 18 * Utils.textScale  // ADR-820
                                            radius: 9 * Utils.textScale  // ADR-820
                                            readonly property color freshColor:
                                                fr === "on_demand" ? Theme.currentTheme.colors.primaryColor
                                                : fr === "stale" ? Theme.currentTheme.colors.systemCautionColor
                                                : Theme.currentTheme.colors.systemSuccessColor
                                            color: Qt.rgba(freshColor.r, freshColor.g, freshColor.b, 0.16)
                                            Text {
                                                id: freshBadgeText
                                                anchors.centerIn: parent
                                                text: parent.fr === "on_demand" ? qsTr("随机")
                                                      : parent.fr === "stale" ? qsTr("可刷新")
                                                      : qsTr("最新")
                                                typography: Typography.Caption
                                                // ADR-809：随机徽章文字走 textAccent（tint 底上 primary 原色 3.72:1）
                                                color: parent.fr === "on_demand"
                                                       ? Theme.currentTheme.colors.textAccentColor
                                                       : parent.freshColor
                                            }
                                            HoverHandler { id: freshHover }
                                            ToolTip {
                                                id: freshTip
                                                text: root._freshnessExplanation(parent.fr)
                                                visible: freshHover.hovered || freshTip.hovered
                                            }
                                        }
                                    }

                                    Text {
                                        Layout.fillWidth: true
                                        Layout.minimumWidth: 0
                                        Layout.alignment: Qt.AlignRight
                                        visible: text.length > 0
                                        text: {
                                            var suffix = ""
                                            if (rowRoot.entry.checked_without_change === true)
                                                suffix = " · " + qsTr("刚检查，内容无变化")
                                            else if (typeof rowRoot.entry.last_fetched_relative === "string" && rowRoot.entry.last_fetched_relative)
                                                suffix = " · " + qsTr("内容 %1").arg(rowRoot.entry.last_fetched_relative)
                                            var count = root._charCount(rowRoot.entry)
                                            return count > 0 ? (count + " 字" + suffix) : suffix
                                        }
                                        typography: Typography.Caption
                                        color: Theme.currentTheme.colors.textSecondaryColor
                                        wrapMode: Text.NoWrap
                                        elide: Text.ElideLeft
                                    }
                                }
                            }

                            MouseArea {
                                id: rowMouse
                                anchors.fill: parent
                                cursorShape: Qt.PointingHandCursor
                                hoverEnabled: true
                                // HCI H9：鼠标点行也同步键盘焦点行，
                                // 点后方向键从该行继续走。
                                onClicked: {
                                    groupList.currentIndex = index
                                    groupList.forceActiveFocus()
                                    root.entryClicked(rowRoot.entry)
                                }
                                onDoubleClicked: root.entryActivated(rowRoot.entry)
                            }

                            // ADR-438（R4 第二遍，B13）：行悬停“双击直接
                            // 载入跟打”提示删了——双击行为由交互本身 + 选中
                            // 高亮表达；双击可载入仍由右栏提示区在选中后
                            // 补一句（见 ActionBar actionBarDoubleClickHint），
                            // 双击手势本身不动。

                            // 选中指示条（左竖条，仿本地文库 Indicator）
                            Rectangle {
                                anchors.left: parent.left
                                anchors.verticalCenter: parent.verticalCenter
                                width: 3
                                height: parent.height - 14
                                radius: 1.5
                                color: Theme.currentTheme.colors.primaryColor
                                visible: rowRoot.rowSelected
                            }

                            // HCI H9（ADR-433）：键盘焦点环——焦点行描边，
                            // 与选中态（底色 + 左指示条）区分；只在列表持有
                            // 键盘焦点时显示。
                            Rectangle {
                                anchors.fill: parent
                                anchors.margins: 1
                                color: "transparent"
                                border.width: 2
                                border.color: Theme.currentTheme.colors.primaryColor
                                radius: 6
                                visible: rowRoot.rowFocused
                            }
                        }
                    }

                    // ================= 历史行：「显示更早 N 条」/「收起历史」 =================
                    Component {
                        id: historyComp

                        Rectangle {
                            id: historyRow
                            objectName: "repoHistoryToggle"
                            readonly property string groupKey: model.groupKey
                            readonly property bool collapseMode: model.historyExpanded
                            // HCI H9（ADR-433）：键盘焦点态（供焦点环与场景断言）。
                            readonly property bool rowFocused: rowLoader.rowFocused
                            width: rowLoader.width
                            height: 36
                            color: historyMouse.containsMouse
                                   ? Theme.currentTheme.colors.subtleSecondaryColor
                                   : "transparent"

                            Rectangle {
                                anchors.left: parent.left
                                anchors.right: parent.right
                                anchors.top: parent.top
                                anchors.leftMargin: 18
                                anchors.rightMargin: 18
                                height: 1
                                color: Theme.currentTheme.colors.cardBorderColor
                            }

                            RowLayout {
                                anchors.centerIn: parent
                                spacing: 6

                                Text {
                                    text: historyRow.collapseMode
                                          ? qsTr("收起历史")
                                          : qsTr("显示更早 %1 条").arg(model.historyCount)
                                    typography: Typography.Caption
                                    color: Theme.currentTheme.colors.textAccentColor
                                }

                                IconWidget {
                                    Layout.preferredWidth: 12
                                    Layout.preferredHeight: 12
                                    icon: historyRow.collapseMode
                                          ? "ic_fluent_chevron_up_20_regular"
                                          : "ic_fluent_chevron_down_20_regular"
                                    color: Theme.currentTheme.colors.primaryColor
                                }
                            }

                            MouseArea {
                                id: historyMouse
                                anchors.fill: parent
                                cursorShape: Qt.PointingHandCursor
                                hoverEnabled: true
                                // HCI H9：鼠标点行也同步键盘焦点行，
                                // 点后方向键从该行继续走。
                                onClicked: {
                                    groupList.currentIndex = index
                                    groupList.forceActiveFocus()
                                    root.toggleHistory(model.groupKey)
                                }
                            }

                            // HCI H9（ADR-433）：键盘焦点环（见条目行同款注释）。
                            Rectangle {
                                anchors.fill: parent
                                anchors.margins: 1
                                color: "transparent"
                                border.width: 2
                                border.color: Theme.currentTheme.colors.primaryColor
                                radius: 6
                                visible: historyRow.rowFocused
                            }
                        }
                    }
                }
            }

            // 加载中：只有转圈——BusyIndicator 已说明加载态
            //（ADR-438 R4 第二遍 B15：删“正在聚合开源文本...”小字）。
            ColumnLayout {
                anchors.centerIn: parent
                spacing: 10
                visible: root.loading

                BusyIndicator {
                    Accessible.name: qsTr("正在聚合开源文本…")
                    Layout.alignment: Qt.AlignHCenter
                    Layout.preferredWidth: 24
                    Layout.preferredHeight: 24
                    running: root.loading
                }
            }

            // 错误
            ColumnLayout {
                anchors.centerIn: parent
                width: parent.width - 32
                spacing: 10
                visible: !root.loading && root.errorText.length > 0

                Text {
                    Layout.fillWidth: true
                    typography: Typography.Body
                    color: Theme.currentTheme.colors.systemCriticalColor
                    announceOnChange: true
                    announcePriority: Accessible.Assertive
                    text: root.errorText
                    wrapMode: Text.Wrap
                    horizontalAlignment: Text.AlignHCenter
                }

                Button {
                    id: errorRetryButton
                    objectName: "repoErrorRetryButton"
                    Layout.alignment: Qt.AlignHCenter
                    text: qsTr("重试")
                    onClicked: {
                        // ADR-439（R4 第三遍）：记下焦点回归目标——错态
                        // 按钮随加载隐藏、焦点滑走，加载结束时按结果回落
                        // （错还在回本按钮，错没了回列表/空态按钮）。
                        root._focusReturnTarget = "errorRetry"
                        root.refreshRequested()
                    }
                }
            }

            // 空（无任何条目）
            ColumnLayout {
                anchors.centerIn: parent
                width: parent.width - 32
                spacing: 10
                visible: !root.loading && root.errorText.length === 0
                         && (!(Array.isArray(root.entries) || Object.prototype.toString.call(root.entries) === "[object V4Sequence]") || root.entries.length === 0)

                Text {
                    Layout.fillWidth: true
                    Layout.alignment: Qt.AlignHCenter
                    typography: Typography.Body
                    color: Theme.currentTheme.colors.textColor
                    text: qsTr("暂无可用条目")
                    horizontalAlignment: Text.AlignHCenter
                }

                // ADR-438（R4 第二遍，B17）：空态第二句提示文字删了——
                // 标题是状态锚点，保留；三按钮本身说明去向（添加订阅 /
                // 浏览注册表 / 我的订阅），保留。

                RowLayout {
                    Layout.alignment: Qt.AlignHCenter
                    spacing: 8
                    Button {
                        id: emptyAddRepoButton
                        objectName: "emptyAddRepoButton"
                        text: qsTr("添加订阅")
                        onClicked: root.addRepoRequested()
                    }
                    // HCI H6：空态直达发现页——不会粘贴 URL 的新用户
                    // 不必先经过「添加订阅」对话框。
                    Button {
                        objectName: "emptyBrowseRegistryButton"
                        text: qsTr("浏览注册表")
                        flat: true
                        onClicked: root.discoveryRequested()
                    }
                    // 有订阅但全部禁用 / 待信任 / 拉取失败时，空态也要能进管理
                    Button {
                        objectName: "emptySubscriptionsButton"
                        text: qsTr("我的订阅")
                        flat: true
                        onClicked: root.subscriptionsRequested()
                    }
                }
            }

            // 无匹配（过滤后为空）
            ColumnLayout {
                anchors.centerIn: parent
                width: parent.width - 24
                spacing: 10
                visible: !root.loading && root.errorText.length === 0
                         && groupList.count === 0 && (Array.isArray(root.entries) || Object.prototype.toString.call(root.entries) === "[object V4Sequence]") && root.entries.length > 0

                Text {
                    Layout.fillWidth: true
                    typography: Typography.Body
                    color: Theme.currentTheme.colors.textSecondaryColor
                    text: qsTr("无匹配条目")
                    horizontalAlignment: Text.AlignHCenter
                }

                // HCI H10（ADR-434）：无匹配时给一键清除搜索——搜完
                // 不必手动全选删除；只在搜索框有词时出现（源筛选导致
                // 的无匹配与此无关）。
                Button {
                    objectName: "repoClearSearchButton"
                    Layout.alignment: Qt.AlignHCenter
                    text: qsTr("清除搜索")
                    flat: true
                    visible: searchField.text.length > 0
                    onClicked: {
                        searchField.text = ""
                        // ADR-439（R4 第三遍）：按钮随清空隐藏，焦点回
                        // 搜索框（自然的下一步是重输关键词），不让它滑走。
                        searchField.forceActiveFocus()
                    }
                }
            }
        }
    }
}
