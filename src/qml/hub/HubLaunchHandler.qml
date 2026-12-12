// HubLaunchHandler.qml — 载文中心启动编排子系统（Phase 4-part16）
// 从 TextLoadHubPage.qml 抽出：载文请求组装（buildLaunchRequest）、
// 分发（startTypingFromRequest）、分片源 / 联邦条目 / 物化文本三路
// 启动（startSegmentedSource / startFederatedEntry /
// startMaterializedText）与切片参数组装（setupSliceCriteria 的判定
// 部分）整体迁入，行为逐字保留。组件不直接碰 appBridge /
// sliceSettingsPanel / sliceCriteriaPanel / textLoadPanel / Window，
// 一律发信号，由 TextLoadHubPage 接信号后执行（与 Typing*
// handler 组件不直引业务对象的惯例一致，见 ADR-072 至 086）。
//
// 调用方供给（页面以绑定供给，启动时刻现取，不提前缓存）：
//   bridge：页面 appBridge，只作空守卫（原 loadSelectedItem /
//     startTypingFromRequest / setupSliceCriteria 的 !appBridge 守卫）；
//     桥接方法调用一律在页面信号接线里执行，组件内不调 bridge 方法。
//   currentSource / selectedItem / itemTitle：请求组装输入；itemTitle
//     由页面以 hubSelection.cardTitle() 供给（原 buildLaunchRequest
//     直接调 itemDisplayTitle()，语义不变）。
//   sliceModeChecked：全文 / 分片开关（原 root.sliceModeChecked）。
//   customText / customSourceKey / customSourceLabel：自定义来源三件套
//     （原 buildLaunchRequest 直接读 textLoadPanel，页面绑定时做
//     || 回退：sourceKey 回退 "custom"，sourceLabel 回退“自定义文本”）。
//   sliceSize / startSlice / totalSlices：分片设置面板三件套（原
//     sliceSettingsPanel.sliceSize / startSlice / totalSlices；
//     totalSlices 由面板按 cardCharCount 派生，页面只转发）。
//   conditionChecked / keyStrokeMin / speedMin / accuracyMin /
//     passCountMin / onFailAction / autoDecreaseEnabled /
//     keyStrokeDecrease / speedDecrease / accuracyDecrease /
//     advanceMode / fullShuffleChecked：切片达标面板与分片设置面板
//     的达标参数（原 sliceCriteriaPanel.* 与 sliceSettingsPanel
//     .fullShuffleChecked，页面只转发）。
//
// 信号与原内联实现一一对应（发射顺序即原执行顺序，页面接线同步
// 执行，Qt.callLater 的载文调用仍在页面接线里延迟，与原时序一致）：
//   launchError(message)：请求组装失败与不支持的载文方式（原直接写
//     root.errorMessage）；未知来源的 buildLaunchRequest 回退仍静默
//     返回 null（原行为：不写 errorMessage，start 直接返回）。
//   clearPendingRestoreRequested：rp 为空时清待恢复进度（原
//     startTypingFromRequest 首步 appBridge.clearPendingRestore）。
//   sliceCriteriaRequested(saveCriteria, setCriteria)：切片参数两路
//     桥接调用的入参（原 setupSliceCriteria 的 saveSliceMetricsPrefs
//     与 setSliceCriteria 两路；save 的 onFailAction 不受 criteriaOn
//     门控，set 的 onFailAction 在 criteriaOn 为假时为 "none"，与原
//     两路逐字一致；rp 覆盖字段与回退规则见 _criteriaFor）。
//   navigateRequested：进入跟打页（原 navigateToTyping，页面接线执行）。
//   federatedLoadingRequested：联邦载文 busy 置位与超时定时器重启
//     （原 federatedContentLoading = true 与 federatedLoadTimeoutTimer
//     .restart；分片联邦分支在 navigate 之后、inline 分支在 navigate
//     之前发射，与原两路顺序一致）。
//   segmentedLaunchRequested(params)：分片源启动（原 queueTextSession
//     入参；segmentIndex 已按 totalSlices 钳制，全文时 size = fullSize
//     且 index = 1）。
//   federatedSegmentedLaunchRequested(params)：联邦分片启动（原
//     loadFederatedEntrySegment 入参，segmentIndex 恒为 1，segmentSize
//     在分片时取 sliceSize、全文时取 totalChars）。
//   federatedInlineLaunchRequested(params)：联邦 inline 启动（原
//     loadFederatedInlineEntry 入参；sliceOpts 在分片时含 slice_size /
//     start_slice / restored_progress，全文时为空对象）。
//   materializedLaunchRequested(params)：物化文本启动（原 callLater 内
//     的 loadFullText / setupSliceMode 二选一入参；全文时 sliceSize =
//     文本长度且 startSlice = 1，达标参数取面板值、onFailAction 在
//     conditionChecked 为假时为 "none"，restoredJson 为 rp 的 JSON）。
import QtQuick 2.15
import "../helpers/TextSourceBehaviors.js" as SrcBehav
import "../helpers/SliceCriteria.js" as SliceCriteria

Item {
    id: root

    // 启动守卫：页面以 bridge: appBridge 供给，只判空，不调其方法。
    property var bridge: null

    // 请求组装输入（页面绑定供给）。
    property string currentSource: ""
    property var selectedItem: null
    property string itemTitle: ""
    property bool sliceModeChecked: true

    // 自定义来源输入（页面绑定供给，含 || 回退）。
    property string customText: ""
    property string customSourceKey: "custom"
    property string customSourceLabel: ""

    // 分片设置输入（页面从 sliceSettingsPanel 转发）。
    property int sliceSize: 100
    property int startSlice: 1
    property int totalSlices: 1

    // 切片达标输入（页面从 sliceCriteriaPanel / sliceSettingsPanel 转发）。
    property bool conditionChecked: true
    property double keyStrokeMin: 6.0
    property int speedMin: 100
    property int accuracyMin: 95
    property int passCountMin: 1
    property string onFailAction: "retype"
    property bool autoDecreaseEnabled: false
    property double keyStrokeDecrease: 0.0
    property int speedDecrease: 0
    property int accuracyDecrease: 0
    property string advanceMode: ""
    property bool fullShuffleChecked: false

    // 请求组装失败 / 不支持的载文方式（调用方写 errorMessage）。
    signal launchError(string message)

    // rp 为空时清待恢复进度（调用方调 bridge.clearPendingRestore）。
    signal clearPendingRestoreRequested

    // 切片参数两路调用入参（调用方调 bridge.saveSliceMetricsPrefs 与
    // bridge.setSliceCriteria，字段名与原调用入参一一对应）。
    signal sliceCriteriaRequested(var saveCriteria, var setCriteria)

    // 进入跟打页（调用方调 navigateToTyping）。
    signal navigateRequested

    // 联邦载文 busy 置位与超时定时器重启（调用方执行）。
    signal federatedLoadingRequested

    // 三路启动的桥接调用入参（调用方在 Qt.callLater 里执行）。
    signal segmentedLaunchRequested(var params)
    signal federatedSegmentedLaunchRequested(var params)
    signal federatedInlineLaunchRequested(var params)
    signal materializedLaunchRequested(var params)

    // ---- 请求组装（原 TextLoadHubPage.buildLaunchRequest，逐字搬运）----
    // ADR-725 数值/身份守卫：只认有限真数值并钳界，身份只认非空
    // 真字符串整串；恢复参数（rp）与条目字段均可被毒化直达。
    function _num(v, lo, hi, fallback) {
        return typeof v === "number" && Number.isFinite(v)
            ? Math.max(lo, Math.min(hi, v)) : fallback
    }
    function _int(v, lo, hi, fallback) {
        return typeof v === "number" && Number.isFinite(v)
            ? Math.max(lo, Math.min(hi, Math.trunc(v))) : fallback
    }
    function _identity(v) {
        return typeof v === "string" && v.length > 0 && v.length <= 4096
            ? v : ""
    }
    function _jsonOrEmpty(v) {
        if (!v) return ""
        try {
            var out = JSON.stringify(v)
            return typeof out === "string" && out.length <= 1000000
                ? out : ""
        } catch (e) {
            return ""
        }
    }

    function buildLaunchRequest() {
        var capability = SrcBehav.capabilityFor(root.currentSource)
            ? SrcBehav.capabilities[root.currentSource] : null
        if (!capability) return null

        if (root.currentSource === "custom") {
            if (!root.customText) {
                root.launchError(qsTr("请输入文本"))
                return null
            }
            return {
                source: "custom",
                launchKind: capability.launchKind,
                text: root.customText,
                sourceKey: root.customSourceKey,
                title: root.customSourceLabel,
                textId: 0
            }
        }

        if (!root.selectedItem || typeof root.selectedItem !== "object"
                || (Array.isArray(root.selectedItem) || Object.prototype.toString.call(root.selectedItem) === "[object V4Sequence]")) {
            root.launchError(qsTr("请选择一个项目"))
            return null
        }

        if (root.currentSource === "local") {
            var id = SrcBehav.articleId(root.selectedItem)
            if (!id) {
                root.launchError(qsTr("文章缺少 ID"))
                return null
            }
            return {
                source: "local",
                launchKind: capability.launchKind,
                identifier: id,
                title: root.itemTitle,
                fullSize: SrcBehav.articleCharCount(root.selectedItem)
            }
        }

        if (root.currentSource === "trainer") {
            var tid = SrcBehav.trainerId(root.selectedItem)
            if (!tid) {
                root.launchError(qsTr("词库缺少 ID"))
                return null
            }
            return {
                source: "trainer",
                launchKind: capability.launchKind,
                identifier: tid,
                title: root.itemTitle,
                fullSize: SrcBehav.trainerEntryCount(root.selectedItem)
            }
        }

        if (root.currentSource === "repos") {
            var entry = root.selectedItem
            var authority = root._identity(entry._authority)
                || root._identity(entry.authority)
            var entryId = root._identity(entry.entry_id)
            var revisionId = root._identity(entry.current_revision_id)
                || root._identity(entry.revision_id)
                || (entry.current_revision_id === undefined
                    && entry.revision_id === undefined ? "v1" : "")
            var totalChars = root._int(
                typeof entry.char_count === "number"
                    ? entry.char_count : entry.charCount,
                0, 1000000000, 0)
            var title = (typeof entry.title === "string" && entry.title)
                || (typeof entry.source_label === "string"
                    && entry.source_label) || qsTr("联邦文本")
            // 后端字段为 segment_size_hint（旧 source_segment_size /
            // segment_size 键从未存在）。
            var sourceSegmentSize = root._int(
                entry.segment_size_hint || 1000, 1, 1000000, 1000)
            if (!authority || !entryId || !revisionId) {
                root.launchError(qsTr("条目缺少 authority 或 entry_id"))
                return null
            }
            return {
                source: "repos",
                launchKind: capability.launchKind,
                authority: authority,
                entryId: entryId,
                revisionId: revisionId,
                title: title,
                totalChars: totalChars,
                sourceSegmentSize: sourceSegmentSize,
                contentMode: entry.content_mode === "segmented"
                    || entry.content_mode === "inline"
                    ? entry.content_mode || "inline" : "inline"
            }
        }

        return null
    }

    // ---- 切片参数判定（原 setupSliceCriteria 的判定部分，不调 bridge）----
    function _criteriaFor(rp) {
        // ADR-725：rp 毒化字段（condition_on="false" truthy 误启用、
        // 阈值 NaN/字符串/负数/超界、on_fail_action 异形）整字段剔除
        // 回退面板值，不驻留 save 落盘路；面板回退值同样钳界。
        var s = {}
        if (rp && typeof rp === "object" && !(Array.isArray(rp) || Object.prototype.toString.call(rp) === "[object V4Sequence]")) {
            var boolKeys = ["condition_on", "auto_decrease_enabled",
                            "full_shuffle"]
            for (var bi = 0; bi < boolKeys.length; bi++)
                if (typeof rp[boolKeys[bi]] === "boolean")
                    s[boolKeys[bi]] = rp[boolKeys[bi]]
            var numKeys = ["key_stroke_min", "speed_min", "accuracy_min",
                           "pass_count_min", "key_stroke_decrease",
                           "speed_decrease", "accuracy_decrease"]
            for (var ni = 0; ni < numKeys.length; ni++)
                if (typeof rp[numKeys[ni]] === "number"
                        && Number.isFinite(rp[numKeys[ni]]))
                    s[numKeys[ni]] = rp[numKeys[ni]]
            if (rp.on_fail_action === "retype"
                    || rp.on_fail_action === "shuffle"
                    || rp.on_fail_action === "none")
                s.on_fail_action = rp.on_fail_action
            if (rp.advance_mode === "sequential"
                    || rp.advance_mode === "random")
                s.advance_mode = rp.advance_mode
        }
        // ADR-696：0 是合法阈值，取值走 pickDefined 只对
        // 缺键回退面板值，不再用 || 把恢复的 0 吞回面板
        // 默认；save 路原样保存面板/恢复值 + 开关（关达标
        // 也不清零，下次打开面板还在），set 路才是会话
        // 生效值（关达标清零阈值、达标次数回 1、失败不重打）。
        var pick = SliceCriteria.pickDefined
        var criteriaOn = pick(s.condition_on, root.conditionChecked === true)
        var values = {
            keyStrokeMin: pick(s.key_stroke_min, root.keyStrokeMin),
            speedMin: pick(s.speed_min, root.speedMin),
            accuracyMin: pick(s.accuracy_min, root.accuracyMin),
            passCountMin: pick(s.pass_count_min, root.passCountMin),
            onFailAction: pick(s.on_fail_action, root.onFailAction),
            autoDecreaseEnabled: pick(s.auto_decrease_enabled, root.autoDecreaseEnabled === true),
            keyStrokeDecrease: pick(s.key_stroke_decrease, root.keyStrokeDecrease),
            speedDecrease: pick(s.speed_decrease, root.speedDecrease),
            accuracyDecrease: pick(s.accuracy_decrease, root.accuracyDecrease)
        }
        values.keyStrokeMin = root._num(values.keyStrokeMin, 0, 99.99, 6.0)
        values.speedMin = root._int(values.speedMin, 0, 10000, 100)
        values.accuracyMin = root._int(values.accuracyMin, 0, 100, 95)
        values.passCountMin = root._int(values.passCountMin, 1, 9999, 1)
        if (values.onFailAction !== "retype"
                && values.onFailAction !== "shuffle"
                && values.onFailAction !== "none")
            values.onFailAction = "retype"
        values.keyStrokeDecrease = root._num(
            values.keyStrokeDecrease, 0, 99.99, 0.0)
        values.speedDecrease = root._int(values.speedDecrease, 0, 999, 0)
        values.accuracyDecrease = root._int(
            values.accuracyDecrease, 0, 100, 0)
        var saveCriteria = {
            conditionOn: criteriaOn,
            keyStrokeMin: values.keyStrokeMin,
            speedMin: values.speedMin,
            accuracyMin: values.accuracyMin,
            passCountMin: values.passCountMin,
            onFailAction: values.onFailAction,
            autoDecreaseEnabled: values.autoDecreaseEnabled,
            keyStrokeDecrease: values.keyStrokeDecrease,
            speedDecrease: values.speedDecrease,
            accuracyDecrease: values.accuracyDecrease
        }
        var setCriteria = {
            keyStrokeMin: criteriaOn ? values.keyStrokeMin : 0,
            speedMin: criteriaOn ? values.speedMin : 0,
            accuracyMin: criteriaOn ? values.accuracyMin : 0,
            passCountMin: criteriaOn ? values.passCountMin : 1,
            onFailAction: criteriaOn ? values.onFailAction : "none",
            advanceMode: pick(s.advance_mode, root.advanceMode),
            fullShuffle: pick(s.full_shuffle, root.fullShuffleChecked),
            autoDecreaseEnabled: values.autoDecreaseEnabled,
            keyStrokeDecrease: values.keyStrokeDecrease,
            speedDecrease: values.speedDecrease,
            accuracyDecrease: values.accuracyDecrease
        }
        return { save: saveCriteria, set: setCriteria }
    }

    function _emitSliceCriteria(rp) {
        var criteria = _criteriaFor(rp)
        root.sliceCriteriaRequested(criteria.save, criteria.set)
    }

    // ---- 分发（原 startTypingFromRequest，逐字搬运）----
    function startTypingFromRequest(request, rp) {
        if (!root.bridge || !request || typeof request !== "object"
                || (Array.isArray(request) || Object.prototype.toString.call(request) === "[object V4Sequence]")) return
        if (!rp) root.clearPendingRestoreRequested()

        if (request.launchKind === "materialized_text") {
            startMaterializedText(request, rp)
        } else if (request.launchKind === "segmented_source") {
            startSegmentedSource(request, rp)
        } else if (request.launchKind === "federated_entry") {
            startFederatedEntry(request, rp)
        } else {
            root.launchError(qsTr("不支持的载文方式"))
        }
    }

    // ---- 分片源启动（原 startSegmentedSource，逐字搬运）----
    // 历史恢复（rp）优先：继续上次进度时用 rp 的每段字数与当前段，
    // 并按恢复后的段大小重算总段数再钳制段号；普通载入仍用面板值。
    // fullSize 未知时回退面板总段数，避免 NaN 钳制。
    function startSegmentedSource(request, rp) {
        if (!request || typeof request !== "object"
                || !root._identity(request.identifier)
                || (request.source !== "local"
                    && request.source !== "trainer")) {
            root.launchError(qsTr("请选择一个项目"))
            return
        }
        var fullText = root.sliceModeChecked !== true
        if (!rp || typeof rp !== "object" || (Array.isArray(rp) || Object.prototype.toString.call(rp) === "[object V4Sequence]")) rp = null
        var s = rp || {}
        if (typeof s.slice_size !== "number"
                || !Number.isFinite(s.slice_size)
                || s.slice_size < 1 || s.slice_size > 99999
                || typeof s.current_slice !== "number"
                || !Number.isFinite(s.current_slice)
                || s.current_slice < 1 || s.current_slice > 1000000)
            s = { slice_size: root._int(s.slice_size, 1, 99999, 0),
                  current_slice: root._int(s.current_slice, 1, 1000000, 0) }
        if (typeof root.sliceSize !== "number"
                || !Number.isFinite(root.sliceSize)
                || root.sliceSize < 1 || root.sliceSize > 99999)
            root.sliceSize = 100
        if (typeof root.startSlice !== "number"
                || !Number.isFinite(root.startSlice)
                || root.startSlice < 1 || root.startSlice > 1000000)
            root.startSlice = 1
        var size = s.slice_size > 0 ? s.slice_size : root.sliceSize
        var index = s.current_slice > 0 ? s.current_slice : root.startSlice
        var fullSize = root._int(request.fullSize, 0, 1000000000, 0)
        request = { source: request.source,
                    identifier: request.identifier, fullSize: fullSize }
        var totalSlices = request.fullSize > 0
            ? Math.max(1, Math.ceil(request.fullSize / size))
            : root._int(root.totalSlices, 1, 1000000, 1)
        index = Math.max(1, Math.min(index, totalSlices))
        if (request.fullSize <= 0) request.fullSize = size
        if (fullText) { size = request.fullSize; index = 1 }

        _emitSliceCriteria(rp)
        root.navigateRequested()
        root.segmentedLaunchRequested({
            source: request.source,
            identifier: request.identifier,
            segmentIndex: index,
            segmentSize: size
        })
    }

    // ---- 联邦条目启动（原 startFederatedEntry，逐字搬运）----
    function startFederatedEntry(request, rp) {
        if (!root.bridge || !request || typeof request !== "object") return
        // 校验在派发（达标参数/导航/busy）之前，身份毒化不假启动。
        if (!root._identity(request.authority)
                || !root._identity(request.entryId)
                || !root._identity(request.revisionId)) {
            root.launchError(qsTr("条目缺少 authority 或 entry_id"))
            return
        }
        request = { authority: request.authority,
                    entryId: request.entryId,
                    revisionId: request.revisionId,
                    contentMode: request.contentMode,
                    title: request.title,
                    totalChars: root._int(request.totalChars,
                        0, 1000000000, 0),
                    sourceSegmentSize: root._int(
                        request.sourceSegmentSize, 1, 1000000, 1000) }
        if (typeof root.sliceSize !== "number"
                || !Number.isFinite(root.sliceSize)
                || root.sliceSize < 1 || root.sliceSize > 99999)
            root.sliceSize = 100
        var totalChars = request.totalChars
        var sourceSegmentSize = request.sourceSegmentSize
        var restoredJson = root._jsonOrEmpty(rp)
        /* segmented：先进入打字页再加载分段（与 startSegmentedSource 一致），
           后端同步直发 textLoaded 后由 TypingPage applyLoadedText 落地 */
        if (request.contentMode === "segmented") {
            _emitSliceCriteria(rp)
            root.navigateRequested()
            root.federatedLoadingRequested()
            root.federatedSegmentedLaunchRequested({
                authority: request.authority,
                entryId: request.entryId,
                revisionId: request.revisionId,
                segmentSize: root.sliceModeChecked ? root.sliceSize : request.totalChars,
                totalChars: totalChars,
                sourceSegmentSize: sourceSegmentSize,
                title: request.title
            })
            return
        }
        /* inline（规则/脚本/桥接源）同步读取快照/拉取内容，后端直发
           textLoaded（镜像 loadFullText 链路）：先进入打字页再载文，
           busy 由 onTextLoaded 清除。开启分片设置时经 sliceOpts 由后端
           本地切分（setupSliceMode），进度键 ott:{authority}:{entry_id}@{revision_id} */
        root.federatedLoadingRequested()
        if (root.sliceModeChecked === true) _emitSliceCriteria(rp)
        root.navigateRequested()
        var s = rp && typeof rp === "object" ? rp : {}
        if (typeof s.current_slice !== "number"
                || !Number.isFinite(s.current_slice)
                || s.current_slice < 1 || s.current_slice > 1000000)
            s = { current_slice: root._int(s.current_slice, 1, 1000000, 0) }
        if (typeof root.startSlice !== "number"
                || !Number.isFinite(root.startSlice)
                || root.startSlice < 1 || root.startSlice > 1000000)
            root.startSlice = 1
        var sliceOpts = {}
        if (root.sliceModeChecked === true) {
            if (typeof root.sliceSize !== "number"
                    || !Number.isFinite(root.sliceSize)
                    || root.sliceSize < 1 || root.sliceSize > 99999)
                root.sliceSize = 100
            sliceOpts = {
                slice_size: root.sliceSize,
                start_slice: s.current_slice > 0 ? s.current_slice : root.startSlice,
                restored_progress: rp ? JSON.stringify(rp) : ""
            }
        }
        root.federatedInlineLaunchRequested({
            authority: request.authority,
            entryId: request.entryId,
            revisionId: request.revisionId,
            title: request.title,
            sliceOpts: sliceOpts
        })
    }

    // ---- 物化文本启动（原 startMaterializedText，逐字搬运）----
    function startMaterializedText(request, rp) {
        if (!root.bridge || !request || typeof request !== "object") return
        if (typeof request.text !== "string" || !request.text) return
        var restoredJson = root._jsonOrEmpty(rp)
        if (!restoredJson && rp && typeof rp === "object") rp = null

        var s = rp && typeof rp === "object" ? rp : {}
        var fullText = root.sliceModeChecked !== true
        var sliceSize = root._int(s.slice_size, 1, 99999,
                                  root._int(root.sliceSize, 1, 99999, 100))
        var startSlice = root._int(s.current_slice, 1, 1000000,
                                   root._int(root.startSlice, 1, 1000000, 1))
        if (fullText) { sliceSize = request.text.length; startSlice = 1 }

        // ADR-696：物化路径与其它启动路同口径，用 set 路
        // 生效值（恢复值优先、关达标清零），不再直取面板值
        // ——旧口径关达标也把面板阈值写进进度 metrics，
        // 恢复时被反推成达标开；恢复的 0 阈值也被面板覆盖。
        var criteria = _criteriaFor(rp)
        root.sliceCriteriaRequested(criteria.save, criteria.set)
        root.navigateRequested()
        root.materializedLaunchRequested({
            text: request.text,
            sourceKey: root._identity(request.sourceKey) || "custom",
            title: typeof request.title === "string" ? request.title : "",
            textId: root._int(request.textId, 0, 2147483647, 0),
            fullText: fullText,
            sliceSize: sliceSize,
            startSlice: startSlice,
            keyStrokeMin: criteria.set.keyStrokeMin,
            speedMin: criteria.set.speedMin,
            accuracyMin: criteria.set.accuracyMin,
            passCountMin: criteria.set.passCountMin,
            onFailAction: criteria.set.onFailAction,
            autoDecreaseEnabled: criteria.set.autoDecreaseEnabled,
            keyStrokeDecrease: criteria.set.keyStrokeDecrease,
            speedDecrease: criteria.set.speedDecrease,
            accuracyDecrease: criteria.set.accuracyDecrease,
            restoredJson: rp ? JSON.stringify(rp) : ""
        })
    }

    // ---- 入口（原 loadSelectedItem / startCustomTyping，同一路径）----
    function launch(rp) {
        startTypingFromRequest(buildLaunchRequest(), rp)
    }

    function launchCustom(rp) {
        launch(rp)
    }
}
