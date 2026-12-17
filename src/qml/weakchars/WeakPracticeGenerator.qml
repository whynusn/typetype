import QtQuick 2.15
import QtQuick.Controls 2.15 as QQC
import QtQuick.Layouts 1.15
import RinUI

// 薄弱字练习材料生成器（见 WeakCharsPage.qml，Phase 5-part2）：
// 生成按钮 + 材料预览 + 开始练习 + 复制材料整体落在此组件，页面只做
// 实例化、输入供给（桥接 / 排序方式 / 权重对象均以绑定供给）与
// weakPracticeGenerated 接线（页面 Connections 直调 receiveMaterial），
// 不再持有生成与载入本体。
//
// 调用方供给（页面以绑定供给，调用时刻现取，不提前缓存）：
//   bridge：页面 appBridge，只作空守卫与本子系统本职的桥接调用；
//   sortBy：页面排序方式（error_rate / error_count / weighted）；
//   sortWeights：页面权重对象（与 WeakCharsWeightPanel 共享同一
//     var 对象，weighted 时原样透传，否则传空对象，与
//     WeakCharsReloader.reload() 的参数规则一致）。
//
// 生成语义（沿用 Phase 5-part1 后端链路，见 ADR-120；参数可调见
// Phase 5-part3 / ADR-122；失败路径见 Phase 5-part4 / ADR-123：
// Worker 失败经 weakPracticeFailed 到页面 Connections 再调本组件
// receiveFailure()，复位 generating 并记 practiceError，不清旧预览；
// 参数持久化见 Phase 5-part5 / ADR-124：创建时经桥接读回
// config.json 的 weak_practice 段，SpinBox 变更经桥接写回；
// 种子控制见 Phase 5-part6 / ADR-125：practiceSeed 为 -1 时每次
// 随机顺序，>= 0 时固定种子——同一种子同字集恒得同一材料，
// QML 传 -1、Bridge 在槽边界翻译为后端 None，种子本身亦持久化；
// 材料过期提示见 Phase 5-part7 / ADR-126：参数 / 排序 / 种子变更后
// 旧预览不再对应当前设置时标 materialStale 并出黄字提示，权重对象
// 为原地变异、绑定感知不到，故权重变更由页面 onWeightChanged 直调
// markMaterialStale() 补标记，开始练习不拦截——旧材料仍可练）：
//   generate() 按 practiceCharCount / repetitionsPerChar / lineLength
//   三个属性与 practiceSeed 传参，默认值 10 / 5 / 20 / -1；进行中置
//   禁用、BusyIndicator 转动，重复点击不重复发请求；后端结果经
//   页面 Connections 交 receiveMaterial(data)，空材料（无薄弱字时
//   后端发空 dict）清掉旧预览，不残留上一轮材料。
//
// 载入语义（复用既有全文载入路径，不新增后端槽）：
//   startPractice() 先跳跟打页（与载文中心“先进入打字页再载文”
//   的顺序一致），再调 bridge.loadFullText(practiceText,
//   "weak_practice", "薄弱字练习")；跟打页载文接线无 active 守卫，
//   textLoaded 不会因页面尚未激活而丢失。材料不写盘、不记统计，
//   跟打该材料产生的击键统计自然经现有 CharStatsService 累积。
//
// 复制语义（Phase 5-part8，见 ADR-127）：
//   copyMaterial() 经既有 Bridge copyToClipboard 槽把当前预览全文
//   写入剪贴板，不新增后端槽；无桥接或无材料时静默不做，按钮只守
//   hasMaterial（生成途中仍可复制旧预览）；复制成功记 materialCopied，
//   按钮文案切为“已复制”，下一轮生成或新材料落地时清零，失败不碰
//   该标志（预览未变，已复制状态仍有效）。
//
// 加权遍数（Phase 5-part9，见 ADR-128）：
//   weightedRepetitions 开关控制每字遍数是否按错误率加权：关闭时
//   每字等遍数（part1 语义不变），开启时遍数按错误率在基准的一半
//   到一倍间缩放、错得越多练得越多；开关本身参与持久化与过期判定
//   （与种子同款 pendingWeighted / usedWeighted 快照），状态行明示
//   当前预览是否加权；加权只改遍数分配，不改字集、行长与种子语义。
//
// 逐字明细（Phase 5-part10，见 ADR-129）：
//   receiveMaterial() 落地时同步存 practiceCounts / practiceErrorRates
//   （后端材料 counts / errorRates 原样透传，空材料清零），明细本体
//   整体落 weakchars/WeakPracticeBreakdown.qml 组件——按错误率降序
//   展示“字 错误率%×遍数遍”，加权结果可见可核；生成器只做实例化
//   与输入供给，页面零改动。
//
// 不做：排序值持有（页面 sortBy 属性）、薄弱字模型与桥接接线
// （页面持有，Connections 处理体仍在页面——信号处理器不是页面
// 具名函数）；分片载入（材料全文载入，分片模式由跟打页既有
// 设置另行控制，不在此处拼 sliceOptions）。
ColumnLayout {
    id: root
    spacing: 8

    // ADR-819：参数行换行开关（口径同 ADR-818 设置页）——
    // 200%×560 四行全溢窗、内容列被撑到 778px；窄/大字改
    // GridLayout 换列，标签与控件对应关系由同行位置表达。
    readonly property bool wrapRows: width > 0
        && width < 404 * Utils.textScale

    Layout.fillWidth: true
    Layout.minimumWidth: 0  // ADR-819：不以隐式宽撑出页面列

    // 桥接与排序输入（页面绑定供给）。
    property var bridge: null
    property string sortBy: "error_rate"
    property var sortWeights

    // 生成参数（Phase 5-part3：面板可调，默认值与 part2 固定值一致；
    // Phase 5-part5：跨启动持久化，见 ADR-124——创建时由
    // loadPersistedParams() 经桥接读回，变更时由参数变更处理器经
    // persistParams() 写回 config.json 的 weak_practice 段；无存量
    // 配置时读回默认值，行为与 part3 会话内一致；Phase 5-part6：
    // 种子 practiceSeed（-1 随机 / >= 0 固定）同属持久化参数，
    // 种子行见文件下方的种子 RowLayout，见 ADR-125）。
    property int practiceCharCount: 10
    property int repetitionsPerChar: 5
    property int lineLength: 20

    // 生成顺序种子（Phase 5-part6）：-1 表示每次随机，>= 0 表示
    // 固定种子；种子本身参与持久化，见 loadPersistedParams /
    // persistParams。seedDraft 是种子输入框的编辑缓冲：随机模式下
    // 仍保留上次填过的种子值，点“固定顺序”即按该值固定，不必重填；
    // 输入框改值即视为选固定种子（practiceSeed 随之改值）。
    property int practiceSeed: -1
    property int seedDraft: 0

    // 生成时的种子快照（Phase 5-part6）：generate() 记录 pendingSeed，
    // receiveMaterial() 落地时才记为 usedSeed——失败不覆盖旧预览的
    // 种子说明，状态行展示的始终是当前预览实际所用的种子模式。
    property int pendingSeed: -1
    property int usedSeed: -1

    // 加权遍数开关（Phase 5-part9）：false 为每字等遍数（默认，
    // part1 语义），true 为按错误率加权遍数；开关参与持久化与过期
    // 判定，pendingWeighted / usedWeighted 与种子快照同款语义。
    property bool weightedRepetitions: false
    property bool pendingWeighted: false
    property bool usedWeighted: false

    // 生成请求与落地快照（Phase 5-part7）：generate() 记录请求时刻的
    // 参数 / 排序（pending*），receiveMaterial() 落地时先比对当前值
    // 再记 used*——生成途中改了参数，落地材料按请求时刻判定过期，
    // 改回原值则不误判；used* 默认值与面板默认值一致。
    property int pendingCharCount: 10
    property int pendingRepetitions: 5
    property int pendingLineLength: 20
    property string pendingSortBy: "error_rate"
    property int usedCharCount: 10
    property int usedRepetitions: 5
    property int usedLineLength: 20
    property string usedSortBy: "error_rate"

    // 材料过期标志（Phase 5-part7）：true 表示当前预览不是按当前
    // 参数 / 排序 / 种子 / 权重生成的，横幅提示重新生成；旧材料仍
    // 可开始练习，不拦截。_weightsStalePending 只记生成进行中的
    // 权重变更（落地时并入过期判定后清零），其余变更由落地比对覆盖。
    property bool materialStale: false
    property bool _weightsStalePending: false

    // 读回抑制标志（Phase 5-part5）：loadPersistedParams() 批量赋值
    // 三个参数时不触发写回，否则一次启动要连写三次中间值；用户经
    // SpinBox 改值时标志为假，变更处理器正常写回。
    property bool _restoringParams: false

    // ---- 参数读回（Phase 5-part5：创建时调用一次；桥接无配置时
    // 返回默认值，缺失键只跳过该项，不碰其余参数）----
    function loadPersistedParams() {
        if (!bridge) return;
        if (typeof bridge.getWeakPracticeParams !== "function")
            return;
        var p = null;
        try { p = bridge.getWeakPracticeParams(); } catch (e) { return; }
        if (!p || typeof p !== "object" || (Array.isArray(p) || Object.prototype.toString.call(p) === "[object V4Sequence]"))
            return;
        // ADR-725：逐字段定型钳界（字符串/NaN/负数/超界不驻留、
        // weighted 只认真 bool），抑制标志 try/finally 复位防卡死。
        function intIn(v, lo, hi) {
            return typeof v === "number" && Number.isFinite(v)
                ? Math.max(lo, Math.min(hi, Math.trunc(v))) : null;
        }
        if (intIn(p.charCount, 1, 50) === null)
            p.charCount = practiceCharCount;
        else p.charCount = intIn(p.charCount, 1, 50);
        if (intIn(p.repetitionsPerChar, 1, 20) === null)
            p.repetitionsPerChar = repetitionsPerChar;
        else p.repetitionsPerChar = intIn(p.repetitionsPerChar, 1, 20);
        if (intIn(p.lineLength, 5, 100) === null)
            p.lineLength = lineLength;
        else p.lineLength = intIn(p.lineLength, 5, 100);
        if (intIn(p.seed, -1, 999999) === null)
            p.seed = practiceSeed;
        else p.seed = intIn(p.seed, -1, 999999);
        if (typeof p.weightedRepetitions !== "boolean")
            p.weightedRepetitions = weightedRepetitions;
        _restoringParams = true;
        try {
            practiceCharCount = p.charCount;
            repetitionsPerChar = p.repetitionsPerChar;
            lineLength = p.lineLength;
            practiceSeed = p.seed;
            // seedDraft 是编辑缓冲：随机模式（-1）不覆盖，
            // 否则 SpinBox 拿到 -1、「固定顺序」切换不动。
            if (p.seed >= 0)
                seedDraft = p.seed;
            weightedRepetitions = p.weightedRepetitions;
        } finally {
            _restoringParams = false;
        }
    }

    // ---- 参数写回（Phase 5-part5：越界钳制与无变化不写盘均在
    // RuntimeConfig.update_weak_practice_config 内完成；Phase 5-part6
    // 起四参写回，种子一并持久化，三参旧调用在 Bridge 侧保持现种子）----
    function persistParams() {
        if (bridge && typeof bridge.setWeakPracticeParams === "function")
            bridge.setWeakPracticeParams(practiceCharCount, repetitionsPerChar, lineLength, practiceSeed, weightedRepetitions);
    }

    onPracticeCharCountChanged: { if (!_restoringParams) { persistParams(); noteParamChanged(); } }
    onRepetitionsPerCharChanged: { if (!_restoringParams) { persistParams(); noteParamChanged(); } }
    onLineLengthChanged: { if (!_restoringParams) { persistParams(); noteParamChanged(); } }
    onPracticeSeedChanged: { if (!_restoringParams) { persistParams(); noteParamChanged(); } }
    onWeightedRepetitionsChanged: { if (!_restoringParams) { persistParams(); noteParamChanged(); } }
    onSortByChanged: { noteParamChanged(); }

    // ---- 参数变更记录（Phase 5-part7：参数 / 排序 / 种子自带变更
    // 信号，改动时若已有材料且不在生成途中，直接标过期；生成途中
    // 的改动不由这里标——落地时 pending 快照比对会判定，避免改回
    // 原值后仍误标。读回期间 _restoringParams 为真，调用方不进此函数）----
    function noteParamChanged() {
        if (root.hasMaterial && !root.generating)
            root.materialStale = true;
    }

    // ---- 权重变更标记（Phase 5-part7：权重对象由页面持有、面板
    // 原地改字段，绑定感知不到字段变异，故页面 onWeightChanged 直调
    // 本函数补标记；已有材料时直接标过期，生成途中则记待处理标志，
    // 落地时并入判定——无材料时两路均为无操作，不空挂横幅）----
    function markMaterialStale() {
        if (root.hasMaterial)
            root.materialStale = true;
        if (root.generating)
            root._weightsStalePending = true;
    }

    Component.onCompleted: loadPersistedParams()

    // 生成结果（receiveMaterial 写入，预览与开始按钮绑定读取）。
    property string practiceText: ""
    property var practiceChars: []
    property var practiceCounts: ({})
    property var practiceErrorRates: ({})
    property int totalChars: 0
    property bool generating: false
    property bool hasMaterial: practiceText.length > 0

    // 生成失败信息（receiveFailure 写入，Phase 5-part4）：失败只复位
    // generating 并展示文案，不清旧预览——上一轮材料仍可开始练习；
    // 下一次 generate() 或成功落地时清掉。
    property string practiceError: ""

    // 复制反馈（Phase 5-part8）：copyMaterial() 成功后为真，按钮文案
    // 切为“已复制”；下一轮生成或新材料落地时清零，失败不碰该标志。
    property bool materialCopied: false

    // ---- 生成（原 QML 入口缺口，Phase 5-part2 新建；参数规则与
    // WeakCharsReloader.reload() 一致：取前 practiceCharCount 条、
    // weighted 时传权重对象否则传空对象；参数面板见 part3）----
    function generate() {
        if (bridge
                && typeof bridge.generateWeakPractice !== "function")
            bridge = null
        if (bridge && !generating) {
            var prevStale = materialStale;
            generating = true;
            practiceError = "";
            materialCopied = false;
            pendingSeed = practiceSeed;
            pendingWeighted = weightedRepetitions;
            pendingCharCount = practiceCharCount;
            pendingRepetitions = repetitionsPerChar;
            pendingLineLength = lineLength;
            pendingSortBy = sortBy;
            materialStale = false;
            _weightsStalePending = false;
            var cleanSortBy = sortBy === "error_count"
                    || sortBy === "weighted" ? sortBy : "error_rate";
            pendingSortBy = cleanSortBy;
            if (sortBy !== cleanSortBy) sortBy = cleanSortBy;
            if (!sortWeights || typeof sortWeights !== "object"
                    || (Array.isArray(sortWeights) || Object.prototype.toString.call(sortWeights) === "[object V4Sequence]")) sortWeights = {};
            var w = sortBy === "weighted" ? sortWeights : {};
            try {
                bridge.generateWeakPractice(practiceCharCount, sortBy, w, repetitionsPerChar, lineLength, practiceSeed, weightedRepetitions);
            } catch (e) {
                generating = false;
                materialStale = prevStale;
                practiceError = qsTr("生成薄弱字练习失败，请重试");
            }
        }
    }

    // ---- 结果落地（页面 Connections 接线调用；空材料清旧预览；
    // Phase 5-part7：落地时记 used* 快照并按 pending* 比对当前参数 /
    // 排序 / 种子判定过期，生成途中的权重变更经 _weightsStalePending
    // 并入判定后清零；空材料无预览可言，过期标志直接清零）----
    function receiveMaterial(data) {
        // ADR-725：校验在写状态之前——畸形回包（非对象、text 非
        // 字符串/超长）不覆盖旧材料、不写 used* 快照，只报失败；
        // 空 dict 仍是后端「无薄弱字」语义，清旧预览。counts /
        // errorRates 逐键清洗拷贝（原型键/异形数值不驻留明细）。
        if (data !== null && data !== undefined
                && (typeof data !== "object" || (Array.isArray(data) || Object.prototype.toString.call(data) === "[object V4Sequence]")
                    || (Object.keys(data).length > 0
                        && (typeof data.text !== "string"
                            || data.text.length > 100000)))) {
            generating = false;
            practiceError = qsTr("生成薄弱字练习失败，请重试");
            return;
        }
        generating = false;
        practiceError = "";
        materialCopied = false;
        usedSeed = pendingSeed;
        usedWeighted = pendingWeighted;
        if (data && Object.keys(data).length === 0) data = null;
        if (!data) {
            practiceText = "";
            practiceChars = [];
            practiceCounts = {};
            practiceErrorRates = {};
            totalChars = 0;
            materialStale = false;
            _weightsStalePending = false;
            return;
        }
        var cleanChars = [];
        if ((Array.isArray(data.chars) || Object.prototype.toString.call(data.chars) === "[object V4Sequence]")) {
            for (var ci = 0; ci < data.chars.length
                    && cleanChars.length < 500; ci++)
                if (typeof data.chars[ci] === "string" && data.chars[ci])
                    cleanChars.push(data.chars[ci].slice(0, 10));
        }
        function cleanMap(map, hi) {
            var out = Object.create(null);
            if (map && typeof map === "object" && !(Array.isArray(map) || Object.prototype.toString.call(map) === "[object V4Sequence]")) {
                var keys = Object.keys(map);
                for (var i = 0; i < keys.length && i < 1000; i++) {
                    var v = map[keys[i]];
                    if (typeof v === "number" && Number.isFinite(v))
                        out[keys[i]] = Math.max(0, Math.min(hi, v));
                }
            }
            return out;
        }
        data = { text: data.text, chars: cleanChars,
                 counts: cleanMap(data.counts, 1000),
                 errorRates: cleanMap(data.errorRates, 100),
                 totalChars: typeof data.totalChars === "number"
                     && Number.isFinite(data.totalChars)
                     ? Math.max(0, Math.min(100000,
                         Math.trunc(data.totalChars)))
                     : data.text.length }
        practiceText = data.text || "";
        practiceChars = data.chars || [];
        practiceCounts = data.counts || {};
        practiceErrorRates = data.errorRates || {};
        totalChars = data.totalChars || 0;
        usedCharCount = pendingCharCount;
        usedRepetitions = pendingRepetitions;
        usedLineLength = pendingLineLength;
        usedSortBy = pendingSortBy;
        materialStale = practiceText.length > 0
            && (practiceCharCount !== pendingCharCount
                || repetitionsPerChar !== pendingRepetitions
                || lineLength !== pendingLineLength
                || sortBy !== pendingSortBy
                || practiceSeed !== pendingSeed
                || weightedRepetitions !== pendingWeighted
                || _weightsStalePending);
        _weightsStalePending = false;
    }

    // ---- 生成失败落地（页面 Connections 接线调用，Phase 5-part4）----
    // 只复位 generating 并记错误文案：不碰 practiceText / practiceChars /
    // totalChars，上一轮材料仍可开始练习；空消息时用通用文案兜底。
    function receiveFailure(message) {
        generating = false;
        if (typeof message !== "string" || !message)
            message = qsTr("生成薄弱字练习失败，请重试")
        practiceError = message.slice(0, 2000);
    }

    // ---- 跟打页跳转（与 HubActivationHandler.navigateToTyping
    // 一致；Qt.resolvedUrl 以本文件所在 weakchars/ 目录为基准，
    // 故用 ../pages/ 拼出 pages/TypingPage.qml 绝对 URL）----
    function navigateToTyping() {
        if (Window.window && Window.window.navigationView)
            Window.window.navigationView.push(Qt.resolvedUrl("../pages/TypingPage.qml"));
    }

    // ---- 开始练习（先跳转再载文，见文件头载入语义）----
    function startPractice() {
        if (bridge && typeof bridge.loadFullText !== "function")
            bridge = null
        if (bridge && practiceText.length > 0) {
            navigateToTyping();
            bridge.loadFullText(practiceText, "weak_practice", qsTr("薄弱字练习"));
        }
    }

    // ---- 复制材料（Phase 5-part8：经既有 Bridge 剪贴板槽，不新增
    // 后端槽；无桥接或无材料时静默不做，不改过期 / 错误标志）----
    function copyMaterial() {
        if (bridge && typeof bridge.copyToClipboard !== "function")
            bridge = null
        if (bridge && practiceText.length > 0) {
            // ADR-639：复制真落地才切「已复制」，失败保持可重试原样。
            materialCopied = bridge.copyToClipboard(practiceText);
        }
    }

    // ---- 生成参数（Phase 5-part3：三组 SpinBox，范围见各 from/to；
    // onValueChanged 直写属性，generate() 调用时现取，不提前缓存）----
    GridLayout {  // ADR-819
        Layout.fillWidth: true
        Layout.minimumWidth: 0
        columnSpacing: 16
        rowSpacing: 8
        columns: !root.wrapRows ? 3
            : root.width >= 260 * Utils.textScale ? 2 : 1

        RowLayout {
            spacing: 4
            Layout.minimumWidth: 0  // ADR-819
            Text {
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("字数")
            }
            SpinBox {
                Accessible.name: qsTr("字数")
                Layout.preferredWidth: 96 * Utils.textScale  // ADR-819
                Layout.preferredHeight: 30 * Utils.textScale
                from: 1
                to: 50
                value: root.practiceCharCount
                editable: true
                onValueChanged: root.practiceCharCount = value
            }
        }

        RowLayout {
            spacing: 4
            Layout.minimumWidth: 0  // ADR-819
            Text {
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("每字遍数")
            }
            SpinBox {
                Accessible.name: qsTr("每字遍数")
                Layout.preferredWidth: 96 * Utils.textScale  // ADR-819
                Layout.preferredHeight: 30 * Utils.textScale
                from: 1
                to: 20
                value: root.repetitionsPerChar
                editable: true
                onValueChanged: root.repetitionsPerChar = value
            }
        }

        RowLayout {
            spacing: 4
            Layout.minimumWidth: 0  // ADR-819
            Text {
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("每行字数")
            }
            SpinBox {
                Accessible.name: qsTr("每行字数")
                Layout.preferredWidth: 96 * Utils.textScale  // ADR-819
                Layout.preferredHeight: 30 * Utils.textScale
                from: 5
                to: 100
                stepSize: 5
                value: root.lineLength
                editable: true
                onValueChanged: root.lineLength = value
            }
        }
    }

    // ---- 生成顺序种子（Phase 5-part6：种子输入框 + 模式切换按钮；
    // 输入框改值即选固定种子，按钮在“随机顺序 / 固定顺序”间切换，
    // 固定时沿用输入框的 seedDraft，不必重填；种子模式由状态行明示）----
    GridLayout {  // ADR-819
        Layout.fillWidth: true
        Layout.minimumWidth: 0
        columnSpacing: 16
        rowSpacing: 8
        columns: root.wrapRows ? 2 : 3

        RowLayout {
            spacing: 4
            Layout.minimumWidth: 0  // ADR-819
            Text {
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("种子")
            }
            SpinBox {
                Accessible.name: qsTr("种子")
                Layout.preferredWidth: 120 * Utils.textScale  // ADR-819
                Layout.preferredHeight: 30 * Utils.textScale
                from: 0
                to: 999999
                value: root.seedDraft
                editable: true
                onValueChanged: { root.seedDraft = value; root.practiceSeed = value }
            }
        }

        Button {
            Layout.preferredHeight: 30 * Utils.textScale  // ADR-819
            text: root.practiceSeed >= 0 ? qsTr("随机顺序") : qsTr("固定顺序")
            onClicked: root.practiceSeed = root.practiceSeed >= 0 ? -1 : root.seedDraft
        }

        Text {
            typography: Typography.Caption
            color: Theme.currentTheme.colors.textSecondaryColor
            // ADR-454（R4 第二遍）：定义句删，只留短状态词；当前模式由
            // 短状态词 + 种子框数值表达，按钮仍显示切换目标动作。
            text: root.practiceSeed >= 0 ? qsTr("固定种子 %1").arg(root.practiceSeed) : qsTr("每次随机顺序")
            elide: Text.ElideRight
            Layout.minimumWidth: 0  // ADR-819
            Layout.fillWidth: true
            Layout.columnSpan: root.wrapRows ? 2 : 1
        }
    }

    // ---- 加权遍数开关（Phase 5-part9：Switch 直写 weightedRepetitions
    // 属性，generate() 调用时现取；说明文案明示缩放区间与方向）----
    GridLayout {  // ADR-819
        Layout.fillWidth: true
        Layout.minimumWidth: 0
        columnSpacing: 8
        rowSpacing: 4
        columns: root.width < 760 * Utils.textScale ? 2 : 3

        Switch {
            Accessible.name: qsTr("按错误率加权遍数")
            checked: root.weightedRepetitions
            onCheckedChanged: root.weightedRepetitions = checked
        }

        Text {
            typography: Typography.Caption
            color: Theme.currentTheme.colors.textSecondaryColor
            text: qsTr("按错误率加权遍数")
        }

        Text {
            typography: Typography.Caption
            color: Theme.currentTheme.colors.textSecondaryColor
            // ADR-454（R4 第二遍）：说明缩成短公式行，同 S48；区间与方向
            // 两点保留，其余通用行为删。
            text: qsTr("遍数 = 基准 × 0.5～1，错得越多越接近 1 倍")
            elide: Text.ElideRight
            Layout.minimumWidth: 0  // ADR-819
            Layout.fillWidth: true
            Layout.columnSpan: root.width < 760 * Utils.textScale ? 2 : 1
        }
    }

    GridLayout {  // ADR-819
        Layout.fillWidth: true
        Layout.minimumWidth: 0
        columnSpacing: 8
        rowSpacing: 8
        columns: root.width < 300 * Utils.textScale + 40 ? 3 : 5

        Button {
            Layout.preferredHeight: 34 * Utils.textScale
            text: qsTr("生成薄弱字练习")
            enabled: !root.generating
            onClicked: root.generate()
        }

        BusyIndicator {
            Accessible.name: qsTr("正在生成薄弱字练习…")
            Layout.preferredWidth: 18
            Layout.preferredHeight: 18
            running: root.generating
            visible: running
        }

        Item { Layout.fillWidth: true }

        Button {
            Layout.preferredHeight: 34 * Utils.textScale  // ADR-819
            text: root.materialCopied ? qsTr("已复制") : qsTr("复制材料")
            enabled: root.hasMaterial
            onClicked: root.copyMaterial()
        }

        Button {
            Layout.preferredHeight: 34 * Utils.textScale  // ADR-819
            text: qsTr("开始练习")
            highlighted: root.hasMaterial
            enabled: root.hasMaterial
            onClicked: root.startPractice()
        }
    }

    // 状态行（ADR-454，R4 第二遍）：生成中与无材料时空着（生成态由
    // 生成按钮旁的 BusyIndicator 表达，无材料时参数行已展示全部设置，
    // 同 S12）；有材料时展示落地快照摘要。
    Text {
        visible: root.hasMaterial && !root.generating
        Layout.fillWidth: true
        typography: Typography.Caption
        color: Theme.currentTheme.colors.textSecondaryColor
        text: qsTr("共 %1 字 · %2 个薄弱字").arg(root.totalChars).arg(root.practiceChars.length) + (root.usedSeed >= 0 ? qsTr(" · 固定种子 %1").arg(root.usedSeed) : qsTr(" · 随机顺序")) + (root.usedWeighted ? qsTr(" · 加权遍数") : qsTr(" · 等遍数"))
        elide: Text.ElideRight
    }

    // ---- 逐字明细（Phase 5-part10：本体整体落组件，生成器只做
    // 实例化与输入供给；无材料时组件自身不可见，不占行高）----
    WeakPracticeBreakdown {
        chars: root.practiceChars
        counts: root.practiceCounts
        errorRates: root.practiceErrorRates
    }

    Text {
        visible: root.materialStale && root.hasMaterial
        Layout.fillWidth: true
        typography: Typography.Caption
        color: Theme.currentTheme.colors.systemCautionColor
        text: qsTr("参数或排序已变更，当前预览为旧参数生成，请重新生成")
        elide: Text.ElideRight
    }

    Text {
        visible: root.practiceError.length > 0
        Layout.fillWidth: true
        typography: Typography.Caption
        color: Theme.currentTheme.colors.systemCriticalColor
        announceOnChange: true
        announcePriority: Accessible.Assertive
        text: root.practiceError
        elide: Text.ElideRight
    }

    Frame {
        visible: root.hasMaterial
        Layout.fillWidth: true
        Layout.preferredHeight: 120
        radius: 6
        hoverable: false

        QQC.ScrollView {
            anchors.fill: parent

            TextArea {
                Accessible.name: qsTr("薄弱字练习材料预览")
                readOnly: true
                wrapMode: TextArea.Wrap
                text: root.practiceText
                // ADR-815：预览正文随界面文字大小缩放。
                font.pixelSize: Theme.currentTheme.typography.bodySize
            }
        }
    }
}
