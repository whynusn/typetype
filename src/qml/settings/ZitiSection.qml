import QtQuick 2.15
import QtQuick.Controls 2.15 as QQC
import QtQuick.Layouts 1.15
import RinUI
import "../components"

// 字提示设置区块：字提示方案卡片（含启用开关、方案下拉、刷新按钮）
// + 方案模型与同步函数 + 两路字提示信号处理。方案模型、同步锁与
// 信号处理自洽于本组件，主页不再持有任何字提示状态与接线；字提示
// 加载由本组件 Component.onCompleted 触发（子组件先于页面完成，
// 时序等价，均为页面创建时一次性加载）。
// 约定与 AppearanceSection / NetworkSection 一致：根为 ColumnLayout，
// 标题行在组件内（共享 SettingSectionHeader，字级与上下间距与原
// 页面标题行一致），桥接经上下文 appBridge 直引，不另设 bridge 属性。
// 注意：启用开关的 objectName 是 ui_probe 设置场景按名查找的关键
// 交互节点，迁移时必须保留，见 tools/ui_probe/scenarios/
// app_settings_interactions.yaml。
ColumnLayout {
    id: root
    spacing: 4

    // ADR-818：多控件行换行开关（口径同 CharStatsSyncSection）。
    readonly property bool wrapRows: width > 0
        && (width < 520 ? width - 30 : width - 156)
            < Math.max(288 + 140 * Utils.textScale,
                       100 + 284 * Utils.textScale)

    property bool syncingZitiControls: false

    // ADR-451（R4 第三遍，I14b）：刷新进行中标志——刷新走 worker 异步
    // （ZitiAdapter.loadSchemes），此前按钮无禁用、无转圈、可重复点。
    // 本轮按钮禁用 + 行内转圈，回包两路清（loaded / loadFailed）。
    property bool _refreshingSchemes: false

    // ADR-630：字提示三路失败文案（列表刷新 / 方案加载 / 导入）——
    // 此前刷新失败只清标志丢文案、加载与导入失败无 QML 承接：
    // 导入失败静默、选方案失败时下拉显示新名而实际方案未换（界面
    // 说谎）。文案进卡下错误行；新一轮派发清、方案加载成功清。
    property string _zitiErrorMessage: ""

    // ADR-725：直达面形状收口——只认有限 number / 严格数字串，
    // bool/数组/对象/十六进制串不强转；入口非数组收口、截断上限。
    function _finiteNumber(value) {
        if (typeof value === "number")
            return Number.isFinite(value) ? value : NaN
        if (typeof value === "string" && /^-?\d+(\.\d+)?([eE][+-]?\d+)?$/.test(value)) {
            var parsed = Number(value)
            return Number.isFinite(parsed) ? parsed : NaN
        }
        return NaN
    }
    function _isEntry(value) {
        return value !== null && typeof value === "object" && !(Array.isArray(value) || Object.prototype.toString.call(value) === "[object V4Sequence]")
    }
    function _cleanEntries(value, limit) {
        var kept = []
        if (!(Array.isArray(value) || Object.prototype.toString.call(value) === "[object V4Sequence]"))
            return kept
        var count = Math.min(value.length, limit)
        for (var i = 0; i < count; i++) {
            if (_isEntry(value[i]))
                kept.push(value[i])
        }
        return kept
    }
    function _countValue(value) {
        var v = _finiteNumber(value)
        return (Number.isFinite(v) && v >= 0 && v <= 1000000000) ? Math.floor(v) : 0
    }
    function _textValue(value) {
        return typeof value === "string" ? value : ""
    }

    function _setZitiError(message, fallback) {
        root._zitiErrorMessage = typeof message === "string" && message.length > 0
            ? message : fallback
    }

    // ADR-630：方案加载失败后下拉回滚到实际当前方案（同步锁内
    // 改 index，不触发 onCurrentIndexChanged 误派发新加载）。
    function _revertZitiComboToCurrent() {
        if (!appBridge) return
        syncingZitiControls = true
        try {
            var selectedIndex = -1
            for (var i = 0; i < zitiSchemeModel.count; i++) {
                if (zitiSchemeModel.get(i).nameValue === appBridge.zitiCurrentScheme) {
                    selectedIndex = i
                    break
                }
            }
            zitiSchemeCombo.currentIndex = selectedIndex
        } finally {
            syncingZitiControls = false
        }
    }

    function _requestZitiSchemes() {
        if (!appBridge || root._refreshingSchemes) return
        root._refreshingSchemes = true
        root._zitiErrorMessage = ""
        appBridge.loadZitiSchemes()
    }

    ListModel {
        id: zitiSchemeModel
    }

    function syncZitiSchemeModel(items) {
        // ADR-725：先清洗后写模型，entryCount 只认有限数取整，
        // 锁 try/finally 复位，崩后不再卡死设置。
        var cleaned = _cleanEntries(items, 500)
        syncingZitiControls = true
        try {
            zitiSchemeModel.clear()
            for (var i = 0; i < cleaned.length; i++) {
                var count = _countValue(cleaned[i].entryCount)
                var name = _textValue(cleaned[i].name)
                var label = name
                if (count > 0)
                    label = label + " (" + count + qsTr("字") + ")"
                zitiSchemeModel.append({
                    nameValue: name,
                    label: label
                })
            }
            var selectedIndex = -1
            for (var j = 0; j < zitiSchemeModel.count; j++) {
                if (zitiSchemeModel.get(j).nameValue === appBridge.zitiCurrentScheme) {
                    selectedIndex = j
                    break
                }
            }
            zitiSchemeCombo.currentIndex = selectedIndex
        } finally {
            syncingZitiControls = false
        }
    }

    Component.onCompleted: {
        root._requestZitiSchemes()
    }

    SettingSectionHeader {
        text: qsTr("字提示")
    }

    SettingCard {
        Layout.fillWidth: true
        title: qsTr("字提示方案")
        icon.name: "ic_fluent_text_grammar_wand_20_regular"
        // S41（ADR-447）：未加载时 description 为空（开关 + 方案下拉 +
        // 打字页提示条自明）；已加载时仍显示“方案名，N 字”数据句。
        description: appBridge && appBridge.zitiLoadedCount > 0
            ? appBridge.zitiCurrentScheme + qsTr("，") + appBridge.zitiLoadedCount + qsTr(" 字")
            : ""

        GridLayout {  // ADR-818：窄/大字时换列
            Layout.fillWidth: root.wrapRows
            columns: root.wrapRows ? 2 : 5
            columnSpacing: 8
            rowSpacing: 8

            Switch {
                Accessible.name: qsTr("字提示")
                id: zitiEnabledSwitch
                // 命名关键交互节点：页面里同源 Switch 有多个（AI/键盘/…），
                // 自动化验收靠 objectName 才指得准，只按类型+顺序会点到别的开关
                objectName: "zitiEnabledSwitch"
                checked: appBridge ? appBridge.zitiEnabled : false
                onCheckedChanged: {
                    if (appBridge && !syncingZitiControls)
                        appBridge.setZitiEnabled(checked)
                }
            }

            ComboBox {
                Accessible.name: qsTr("字提示方案")
                id: zitiSchemeCombo
                implicitWidth: 180
                model: zitiSchemeModel
                textRole: "label"
                onCurrentIndexChanged: {
                    if (!appBridge || syncingZitiControls)
                        return
                    if (currentIndex >= 0 && currentIndex < zitiSchemeModel.count) {
                        root._zitiErrorMessage = ""
                        appBridge.loadZitiScheme(zitiSchemeModel.get(currentIndex).nameValue)
                    }
                }
            }

            Button {
                text: qsTr("刷新")
                enabled: !root._refreshingSchemes
                onClicked: root._requestZitiSchemes()
            }

            // ADR-451（R4 第三遍，I14b）：刷新进行中的转圈——占位固定
            // 20 px，出现/消失不推挤两边按钮（ADR-439 C / ADR-450 I6b 同款）。
            Item {
                Layout.preferredWidth: 20
                Layout.preferredHeight: 20

                BusyIndicator {
                    Accessible.name: qsTr("正在刷新字提示方案…")
                    anchors.centerIn: parent
                    width: 16
                    height: 16
                    running: root._refreshingSchemes
                    visible: running
                }
            }

            Button {
                text: qsTr("导入方案")
                onClicked: {
                    if (appBridge) {
                        root._zitiErrorMessage = ""
                        appBridge.openZitiFileDialog()
                    }
                }
            }
        }
    }

    // ADR-630：字提示失败反馈——卡下整行宽错误行，无错误整行收起
    // 不占位（ADR-471 同款）。R2 例外：错误行动项不可删。
    Text {
        objectName: "zitiErrorText"
        Layout.fillWidth: true
        visible: root._zitiErrorMessage.length > 0
        announceOnChange: true
        announcePriority: Accessible.Assertive
        text: root._zitiErrorMessage
        typography: Typography.Caption
        color: Theme.currentTheme.colors.systemCriticalColor
        wrapMode: Text.Wrap
    }

    Connections {
        target: appBridge
        enabled: appBridge !== null

        function onZitiSchemesLoaded(items) {
            try {
                syncZitiSchemeModel(items)
            } finally {
                // ADR-451（R4 第三遍，I14b）：刷新回包清进行中标志。
                root._refreshingSchemes = false
            }
        }

        function onZitiSchemesLoadFailed(message) {
            // ADR-451（R4 第三遍，I14b）：刷新失败同样清标志——否则按钮
            // 永久禁用（loadSchemes 失败只发本信号，不发 loaded）。
            root._refreshingSchemes = false
            // ADR-630：失败文案进错误行，不再丢弃；旧列表保留。
            root._setZitiError(message, qsTr("字提示方案加载失败"))
        }

        function onZitiSchemeLoaded(name, count) {
            // ADR-630：方案加载成功清失败文案，并把下拉同步到实际
            // 当前方案——导入后列表回包与方案回包竞速时，列表同步
            // 可能先于 currentScheme 更新，下拉会停在旧方案。
            root._zitiErrorMessage = ""
            root._revertZitiComboToCurrent()
        }

        function onZitiSchemeLoadFailed(message) {
            // ADR-630：加载失败进错误行 + 下拉回滚到实际方案，
            // 不让下拉显示未生效的新名。
            root._setZitiError(message, qsTr("字提示加载失败"))
            root._revertZitiComboToCurrent()
        }

        function onZitiSchemeImportFailed(message) {
            // ADR-630：导入失败进错误行（此前无承接、静默无事发生）。
            root._setZitiError(message, qsTr("字提示方案导入失败"))
        }

        function onZitiEnabledChangeFailed(message) {
            // ADR-635：无适配器时开关翻转不生效——状态变更已让开关
            // 回滚到实际值，失败文案进错误行说明原因。
            root._setZitiError(message, qsTr("字提示不可用"))
        }

        function onZitiStateChanged() {
            syncingZitiControls = true
            try {
                zitiEnabledSwitch.checked = appBridge.zitiEnabled === true
            } finally {
                syncingZitiControls = false
            }
        }
    }
}
