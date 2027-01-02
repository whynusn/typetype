// HubSelectionHandler.qml — 载文中心选择与展示子系统（Phase 4-part27）
// 从 TextLoadHubPage.qml 抽出：列表同步（_syncToCurrentList）、
// 选择（selectListItem，含去重守卫）、信息卡展示（itemDisplay*）、
// 进度 key / identifier（progressKeyType / progressIdentifier）、
// 进度检查（checkProgress）与继续上次进度编排
// （continueLastProgress）整体迁入，行为逐字保留。组件不直接碰
// appBridge 以外的页面对象（不直引对话框、启动编排、左右栏面板
// 与 Window），一律按以下约定与页面分工（与 HubLaunchHandler 的
// 信号约定、HubProgressRestoreDialog 的桥接约定一致，见 ADR-072
// 至 097）：
//
// 调用方供给（页面以绑定供给，调用时刻现取，不提前缓存）：
//   bridge：页面 appBridge，只作空守卫与本子系统本职的桥接调用
//     （进度检查的 hasSliceProgress / getProgressKey、继续进度的
//     getSliceProgressInfo / getProgressKey；与 HubProgressRestoreDialog
//     的对话框本职调用同类，不直引 appBridge 标识）；
//   currentSource / selectedItem / previewContent：选择与展示输入；
//   localItems / trainerItems：选择查表输入（selectListItem 仅被
//     本地 / 练单器两路调用，见下文映射说明）；
//   customText / customSourceLabel / customTextLength：自定义来源
//     三件套（原页面直接读 hubSourceStack 转发属性，页面绑定时原样
//     转发，不做 || 回退——cardTitle 的回退在 SrcBehav 内）。
//
// 选择（原 TextLoadHubPage.selectListItem，逐字搬运，唯返回值化）：
//   查表只映射 localItems / trainerItems：itemsListPropertyName 对
//     任意来源都返回 sourceKey + "Items"，但 selectListItem 只被本地 /
//     练单器两路点击调用（开源条目点击走 HubSourceStack 的
//     reposEntryClicked / reposEntryActivated 信号，不走本函数），
//     故其余来源无列表可查；原页面 root[propName] 对 local / trainer
//     以外同样取不到列表，映射与原行为等价，且避免在组件内用字符
//     串下标访问 QML 属性；
//   返回值（Phase 4-part45 起页面走 applySelection() 信号入口，
//   不再按返回值执行赋值；返回值契约本身不变，见信号说明）：
//     { applied: false, clearSelected: true }——下标越界：原体置
//     selectedItem = null、去重守卫清零后返回，页面只执行前者，
//     守卫清零已在组件内完成；
//     { applied: false, dedup: true }——重复点击同一项：原体直接
//     返回，页面不做任何赋值；
//     { applied: true, selected, statusMessage, needsPreview,
//       previewId }——选中：页面写 selectedItem / previewContent ""
//     / errorMessage "" / statusMessage / hasProgress false，
//     needsPreview 时有 previewId 则调 SrcBehav.startPreview、
//     否则调 checkProgress，无 needsPreview 时调 checkProgress
//     （分支与原体逐字一致；预览发起仍在页面，由页面调 SrcBehav，
//     组件不调桥接预览方法）；
//   去重守卫 _lastSelectedRaw 随选择本体迁入组件（原页面属性），
//     仅本函数读写：越界清零、选中更新；开源条目直接点击不走本
//     函数，故不更新守卫，与原行为一致。
//
// 展示与进度（原 itemDisplay* / progressKeyType /
// progressIdentifier / checkProgress，逐字搬运，唯入参改为组件
// 绑定属性）：
//   cardTitle / cardId / cardCharCount / cardContent：
//     直接调 SrcBehav.card*，入参与原页面调用一一对应
//     （cardId 恒返回 null）；
//   progressKey / progressIdentifier：直接调
//     SrcBehav.progressKeyAndId，取 key / identifier 分量；
//   checkProgress：桥接空守卫与选中项空守卫、identifier 为空时
//     false 的原体逻辑逐字保留，返回 bool，页面写 hasProgress。
//
// 继续上次进度（原 TextLoadHubPage.continueLastProgress，逐字搬运，
// 唯动作改为信号，页面接线执行）：
//   custom 分支：customText 为空时直接返回（不发信号、不写
//     errorMessage，与原体一致）；有恢复信息时发
//     continueRestoreRequested(currentSource, text, label,
//     parsedInfo)，无恢复信息时发 continueLaunchRequested；
//   非 custom 分支：未选中时发 continueError("请先选择一个项目")；
//     有恢复信息时发 continueRestoreRequested(currentSource, id,
//     title, parsedInfo)，无恢复信息时发 continueLaunchRequested；
//   页面接线：continueError 写 errorMessage，
//     continueLaunchRequested 调 hubLaunchHandler.launch()，
//     continueRestoreRequested 调 progressRestoreDialog.openRestore()
//     （入参与原体 openRestore 调用一一对应）。
import QtQuick 2.15
import "../helpers/TextSourceBehaviors.js" as SrcBehav

Item {
    id: root

    // 桥接（页面以 bridge: appBridge 供给，只作空守卫与本子系统
    // 本职的进度 / 恢复信息调用，不直引 appBridge 标识）。
    property var bridge: null

    // 选择与展示输入（页面绑定供给）。
    property string currentSource: ""
    property var selectedItem: null
    property string previewContent: ""
    property var localItems: []
    property var trainerItems: []

    // 自定义来源输入（页面从 hubSourceStack 原样转发）。
    property string customText: ""
    property string customSourceLabel: ""
    property int customTextLength: 0

    // 去重守卫：防止重复点击同一项（原页面 _lastSelectedRaw）。
    property var _lastSelectedRaw: null

    // 继续上次进度动作（页面接线执行对话框打开 / 启动 / 报错）。
    signal continueError(string message)
    signal continueLaunchRequested()
    signal continueRestoreRequested(string source, string restoreId, string restoreTitle, var progressInfo)

    // 选择应用动作（Phase 4-part45：页面薄转发函数区收敛）：
    // applySelection() 包住 selectListItem() 的返回值，改以信号
    // 回页面——选中发 selectionApplied（页面写 selectedItem /
    // previewContent "" / errorMessage "" / statusMessage /
    // hasProgress false，再按 needsPreview / previewId 分支发起
    // 预览或进度检查），越界发 selectionCleared（页面只清
    // selectedItem），去重不发信号（页面不做任何赋值）。页面
    // 因此不再持有 selectListItem 薄转发函数，调用点直调
    // applySelection，selectListItem 本身的返回值契约不变，
    // 仍供测试与组件内复用。
    signal selectionApplied(string source, var selected, string statusMessage, bool needsPreview, string previewId)
    signal selectionCleared()

    // ---- 列表同步（原 _syncToCurrentList，返回值化）----
    function syncToCurrentList(rawData) {
        var propName = SrcBehav.itemsListPropertyName(root.currentSource)
        if (!propName) return { propName: null, items: [], statusMessage: "" }
        var result = SrcBehav.syncItems(root.currentSource, rawData)
        if (!result || !(Array.isArray(result.items) || Object.prototype.toString.call(result.items) === "[object V4Sequence]"))
            return { propName: propName, items: [], statusMessage: "" }
        return { propName: propName, items: result.items,
                 statusMessage: typeof result.statusMessage === "string"
                     ? result.statusMessage : "" }
    }

    // ---- 选择（原 selectListItem，返回值化，见文件头）----
    function selectListItem(source, originalIndex) {
        var propName = SrcBehav.itemsListPropertyName(source)
        var items = []
        if (propName === "localItems") items = root.localItems
        else if (propName === "trainerItems") items = root.trainerItems
        // ADR-725：下标只认有限整数（NaN 比较全假曾直达
        // items[NaN].raw 裸崩、1.5/"1" 异形强转），列表只认数组，
        // 元素/raw 只认对象——校验在写去重守卫之前。
        if (!(Array.isArray(items) || Object.prototype.toString.call(items) === "[object V4Sequence]")) items = []
        if (typeof originalIndex !== "number"
                || !Number.isFinite(originalIndex)
                || Math.trunc(originalIndex) !== originalIndex) {
            root._lastSelectedRaw = null
            return { applied: false, clearSelected: true }
        }
        if (originalIndex < 0 || originalIndex >= items.length) {
            root._lastSelectedRaw = null
            return { applied: false, clearSelected: true }
        }
        var entry = items[originalIndex]
        if (!entry || typeof entry !== "object" || (Array.isArray(entry) || Object.prototype.toString.call(entry) === "[object V4Sequence]")
                || !entry.raw || typeof entry.raw !== "object"
                || (Array.isArray(entry.raw) || Object.prototype.toString.call(entry.raw) === "[object V4Sequence]")) {
            root._lastSelectedRaw = null
            return { applied: false, clearSelected: true }
        }
        var raw = entry.raw
        // 去重：点击同一项不做重复操作。
        if (raw === root._lastSelectedRaw && source === root.currentSource)
            return { applied: false, dedup: true }
        root._lastSelectedRaw = raw

        // 原体先写 selectedItem = raw、previewContent = "" 再算标题：
        // 标题按 root.currentSource（非 source 入参）与新选中项、空预览
        // 内容算，与原 itemDisplayTitle() 调用时刻的入参逐字一致。
        var statusMessage = qsTr("已选择：%1").arg(
            SrcBehav.cardTitle(root.currentSource, raw, "", root.customSourceLabel))

        // needsContentPrefetch == true 的来源点选即异步拉取内容预览
        // （原体三条件：能力位、选中项、桥接均具备，否则走 checkProgress）。
        if (SrcBehav.capabilityFor(source)
                && SrcBehav.capabilities[source].needsContentPrefetch && raw && root.bridge) {
            var pid = SrcBehav.previewId(source, raw)
            return {
                applied: true, selected: raw, statusMessage: statusMessage,
                needsPreview: true, previewId: pid
            }
        }
        return {
            applied: true, selected: raw, statusMessage: statusMessage,
            needsPreview: false, previewId: ""
        }
    }

    // ---- 选择应用（信号化入口，见上方信号说明）----
    function applySelection(source, originalIndex) {
        var result = selectListItem(source, originalIndex)
        if (!result || typeof result !== "object") return
        if (result.clearSelected) { root.selectionCleared(); return }
        if (!result.applied) return
        root.selectionApplied(source, result.selected, result.statusMessage,
                              result.needsPreview, result.previewId)
    }

    // ---- 信息卡展示（原 itemDisplay*，入参改为绑定属性）----
    function cardTitle() {
        return SrcBehav.cardTitle(root.currentSource, root.selectedItem,
                                  root.previewContent, root.customSourceLabel)
    }
    function cardId() {
        return null
    }
    function cardCharCount() {
        return SrcBehav.cardCharCount(root.currentSource, root.selectedItem,
                                      root.previewContent, root.customTextLength)
    }
    function cardContent() {
        return SrcBehav.cardContent(root.currentSource, root.selectedItem,
                                    root.previewContent, root.customText)
    }

    // ---- 进度 key / identifier（原 progressKeyType / progressIdentifier）----
    function progressKey() {
        return SrcBehav.progressKeyAndId(root.currentSource, root.selectedItem,
                                         root.previewContent, root.customText).key
    }
    function progressIdentifier() {
        return SrcBehav.progressKeyAndId(root.currentSource, root.selectedItem,
                                         root.previewContent, root.customText).identifier
    }

    // ---- 进度检查（原 checkProgress，返回值化）----
    function checkProgress() {
        if (!root.bridge || !root.selectedItem) return false
        if (typeof root.selectedItem !== "object") return false
        if (typeof root.bridge.hasSliceProgress !== "function"
                || typeof root.bridge.getProgressKey !== "function")
            return false
        var id = progressIdentifier()
        if (typeof id === "string" && id.length > 0) {
            try {
                return root.bridge.hasSliceProgress(
                    root.bridge.getProgressKey(progressKey(), id),
                    cardTitle()) === true
            } catch (e) {
                return false
            }
        }
        return false
    }

    // ADR-725：恢复信息只认 JSON 对象整串——畸形/异形回包不派发
    // 恢复（JSON.parse 裸崩曾中断继续流程），按无恢复信息启动。
    function _parseProgressInfo(infoJson) {
        if (typeof infoJson !== "string" || !infoJson
                || infoJson.length > 1000000) return null
        try {
            var parsed = JSON.parse(infoJson)
            return parsed && typeof parsed === "object"
                && !(Array.isArray(parsed) || Object.prototype.toString.call(parsed) === "[object V4Sequence]") ? parsed : null
        } catch (e) {
            return null
        }
    }

    // ---- 继续上次进度（原 continueLastProgress，动作改为信号）----
    function continueLastProgress() {
        if (!root.bridge
                || typeof root.bridge.getSliceProgressInfo !== "function"
                || typeof root.bridge.getProgressKey !== "function")
            return
        if (root.currentSource === "custom") {
            var text = root.customText
            if (!text) return
            var customInfo = null
            try {
                customInfo = root._parseProgressInfo(
                    root.bridge.getSliceProgressInfo(
                        root.bridge.getProgressKey("custom_text", text),
                        root.customSourceLabel || ""))
            } catch (e) { customInfo = null }
            if (!customInfo) { root.continueLaunchRequested(); return }
            root.continueRestoreRequested(
                root.currentSource, text, root.customSourceLabel || "",
                customInfo)
            return
        }
        if (!root.selectedItem || typeof root.selectedItem !== "object") {
            root.continueError(qsTr("请先选择一个项目"))
            return
        }
        var id = progressIdentifier()
        if (typeof id !== "string" || !id) {
            root.continueError(qsTr("请先选择一个项目"))
            return
        }
        var title = cardTitle()
        var info = null
        try {
            info = root._parseProgressInfo(
                root.bridge.getSliceProgressInfo(
                    root.bridge.getProgressKey(progressKey(), id), title))
        } catch (e) { info = null }
        if (!info) { root.continueLaunchRequested(); return }
        root.continueRestoreRequested(
            root.currentSource, id, title, info)
    }
}
