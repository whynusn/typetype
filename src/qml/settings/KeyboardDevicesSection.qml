import QtQuick 2.15
import QtQuick.Controls 2.15 as QQC
import QtQuick.Layouts 1.15
import RinUI
import "../components"
import "../helpers/FocusScroll.js" as FocusScroll

// 键盘设备设置区块：设备卡片 + 管理对话框（勾选监听设备/恢复自动发现）。
// 设备列表模型与勾选回写（_populatingDeviceList 锁）自洽于本组件。
ColumnLayout {
    spacing: 4

    property bool _populatingDeviceList: false
    // ADR-470：首扫完成标志——首次填表时缓存未建，派发异步刷新、
    // 等 keyboardDevicesChanged 回包再填表（回包处理里置 true）。
    property bool _deviceListLoaded: false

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

    ListModel {
        id: deviceListModel
    }

    function _deviceTypeLabel(type) {
        var labels = {
            "keyboard": qsTr("键盘"),
            "mouse": qsTr("鼠标"),
            "touchpad/gamepad": qsTr("触摸板/手柄"),
            "non-keyboard": qsTr("非键盘"),
            "ambiguous": qsTr("类型不明"),
            "unknown": qsTr("未知"),
        }
        // ADR-725：原型键（constructor 等）不返回对象，非 string 收口。
        if (typeof type !== "string")
            return ""
        return Object.prototype.hasOwnProperty.call(labels, type) ? labels[type] : type
    }

    function _refreshDeviceList() {
        _populatingDeviceList = true
        try {
            _refreshDeviceListInner()
        } finally {
            _populatingDeviceList = false
        }
    }

    function _refreshDeviceListInner() {
        deviceListModel.clear()
        if (!appBridge) {
            // ADR-631：无桥接即已落定，空态是真空、不是未加载。
            _deviceListLoaded = true
            return
        }
        if (!_deviceListLoaded) {
            // ADR-470：首次填表不再同步首扫——缓存未建时派发异步刷新，
            // 等 keyboardDevicesChanged 回包再填表（回包处理置
            // _deviceListLoaded 并重调本函数）。
            // ADR-631：派发成功同步置刷新标志——首扫在飞时打开对话框
            // 应看到转圈，而不是空态冒充真空；未派发（无 key
            // listener）无信号可等，直接落定，空态如实显示。
            var dispatched = appBridge.refreshInputDevices()
            if (dispatched === true)
                keyboardManagerDialog._refreshingDevices = true
            else
                _deviceListLoaded = true
            return
        }
        // ADR-725：非数组/null 元素先清洗再 sort，bool 只认真 bool。
        var devices = _cleanEntries(appBridge.listAvailableInputDevices(), 500)
        if (devices.length === 0) {
            return
        }
        // 排序：活动设备 → 键盘 → 其他
        devices.sort(function(a, b) {
            var aActive = a.active === true
            var bActive = b.active === true
            if (aActive !== bActive) return aActive ? -1 : 1
            var aKeyboard = a.is_keyboard === true
            var bKeyboard = b.is_keyboard === true
            if (aKeyboard !== bKeyboard) return aKeyboard ? -1 : 1
            return 0
        })
        for (var i = 0; i < devices.length; i++) {
            deviceListModel.append({
                path: _textValue(devices[i].path),
                name: _textValue(devices[i].name),
                type: _textValue(devices[i].type),
                is_keyboard: devices[i].is_keyboard === true,
                selected: devices[i].selected === true,
                active: devices[i].active === true,
            })
        }
    }

    function _applyDeviceSelection() {
        var paths = []
        for (var i = 0; i < deviceListModel.count; i++) {
            var entry = deviceListModel.get(i)
            if (entry && entry.selected === true
                    && typeof entry.path === "string" && entry.path.length > 0) {
                paths.push(entry.path)
            }
        }
        if (!appBridge)
            return
        if (paths.length > 0) {
            appBridge.setKeyboardDevices(paths)
        } else {
            appBridge.resetKeyboardAutoDetect()
        }
    }

    // 延迟加载键盘设备列表，避免 evdev 扫描阻塞首次页面渲染
    Component.onCompleted: Qt.callLater(_refreshDeviceList)

    SettingSectionHeader {
        text: qsTr("键盘设备")
    }

    SettingCard {
        id: keyboardDeviceCard
        Layout.fillWidth: true
        title: appBridge && appBridge.hasManualKeyboardDevices
            ? qsTr("键盘设备（手动选择）")
            : qsTr("键盘设备（自动发现）")
        icon.name: "ic_fluent_keyboard_20_regular"

        Button {
            text: qsTr("管理")
            onClicked: keyboardManagerDialog.open()
        }
    }

    Dialog {
        id: keyboardManagerDialog
        title: qsTr("管理键盘设备")
        modal: true
        // HCI H9（ADR-433）：打开即获焦点——键盘用户不用先点框内控件
        // 就能 Tab 进对话框、Esc 关对话框（见下 closePolicy；ADR-448 补三件套）。
        focus: true
        // HCI H9（ADR-433）：RinUI Dialog 默认 closePolicy 是 NoAutoClose，
        // Esc 不关窗；Dialog 是 Popup 不是 Item，不能直接挂 Keys；
        // Esc 只靠 closePolicy + 内容根的 Keys 兜底。
        closePolicy: QQC.Popup.CloseOnEscape
        width: 420

        // ADR-470（收口 ADR-451 I14a）：刷新进行中标志——扫描已走 worker
        // （bridge.refreshInputDevices 异步派发，完成后发
        // keyboardDevicesChanged / keyboardDevicesRefreshFailed），
        // 标志改由回包信号清（见文末 Connections）；调用返回 bool：
        // 未派发（无 key listener）时无信号可等，立即清标志。
        property bool _refreshingDevices: false

        // ADR-471：刷新失败文案——keyboardDevicesRefreshFailed 带文案
        // （BaseWorker “操作失败”前缀），接错误行展示；成功或新一轮
        // 刷新时清掉；对话框重开不主动清（文案反映上一次刷新结果，
        // 列表同时保持上一次缓存，两者一致）。
        property string _refreshErrorMessage: ""

        contentItem: ColumnLayout {
            spacing: 12
            // ADR-448（R4 第三遍，I1）：Esc 关窗兜底——closePolicy 只在
            // 对话框本身获焦时生效；框内控件获焦时按 Esc，事件经冒泡到达
            // 内容根（Item，可挂 Keys），在这里关窗（H9 同款）。
            Keys.onEscapePressed: function(event) { if (event.modifiers !== Qt.NoModifier && event.modifiers !== Qt.KeypadModifier) return; keyboardManagerDialog.close(); event.accepted = true }

            RowLayout {
                spacing: 8
                Layout.fillWidth: true

                Button {
                    text: qsTr("刷新")
                    enabled: !keyboardManagerDialog._refreshingDevices
                    onClicked: {
                        if (keyboardManagerDialog._refreshingDevices) return
                        keyboardManagerDialog._refreshingDevices = true
                        // ADR-471：新一轮刷新先清掉上一次失败文案。
                        keyboardManagerDialog._refreshErrorMessage = ""
                        // ADR-470：调用即返回（扫描在 worker 线程跑），
                        // 不再需要 Qt.callLater 递延；未派发时立即清标志。
                        var dispatched = appBridge
                            ? appBridge.refreshInputDevices()
                            : false
                        if (dispatched !== true) {
                            keyboardManagerDialog._refreshingDevices = false
                            // ADR-631：未派发无信号可等，直接落定——
                            // 首扫失败后监听器消失时空态不被永久门控。
                            _deviceListLoaded = true
                        }
                    }
                }

                // ADR-451（R4 第三遍，I14a）：刷新进行中的转圈——占位固定
                // 20 px，出现/消失不推挤两边按钮（ADR-439 C / ADR-450 I6b 同款）。
                Item {
                    Layout.preferredWidth: 20
                    Layout.preferredHeight: 20

                    BusyIndicator {
                        Accessible.name: qsTr("正在刷新键盘设备…")
                        anchors.centerIn: parent
                        width: 16
                        height: 16
                        running: keyboardManagerDialog._refreshingDevices
                        visible: running
                    }
                }

                Button {
                    text: qsTr("恢复自动发现")
                    enabled: appBridge && appBridge.hasManualKeyboardDevices
                    onClicked: {
                        if (appBridge)
                            appBridge.resetKeyboardAutoDetect()
                    }
                }
            }

            // ADR-471：刷新失败反馈——失败信号带文案，接一个错误行；
            // 无错误时整行收起，不占位（InstantSourcePanel / UpdateSection
            // 同款：Caption + systemCriticalColor + 可见条件绑文案长度）。
            // R2 例外：错误行动项，文案本身就是反馈，不可删。
            Text {
                id: refreshErrorText
                objectName: "keyboardRefreshErrorText"
                Layout.fillWidth: true
                visible: keyboardManagerDialog._refreshErrorMessage.length > 0
                announceOnChange: true
                announcePriority: Accessible.Assertive
                text: keyboardManagerDialog._refreshErrorMessage
                typography: Typography.Caption
                color: Theme.currentTheme.colors.systemCriticalColor
                wrapMode: Text.Wrap
            }

            QQC.ScrollView {
                id: deviceScrollView
                objectName: "keyboardDeviceScrollView"
                Layout.fillWidth: true
                Layout.preferredHeight: Math.min(deviceListModel.count * 36 + 4, 240)
                clip: true
                visible: deviceListModel.count > 0

                // ADR-791：焦点跟随滚动——ScrollView 不会把 Tab
                // 获焦的后代滚回视口（探针实证焦点落在视口外
                // 数百像素、contentY 不动），设备多于一屏时键盘
                // 用户看不见自己勾的是哪台。滚动走内部 Flickable
                // （ScrollView 本身无 contentY，AGENTS.md 陷阱），
                // 几何走 FocusScroll 单点最小滚动。
                function ensureItemVisible(item) {
                    var flick = deviceScrollView.contentItem
                    if (!item || !flick || !flick.contentItem)
                        return
                    var p = item.mapToItem(flick.contentItem, 0, 0)
                    flick.contentY = FocusScroll.ensureVisibleY(
                        p.y, item.height, flick.contentY,
                        flick.height, flick.contentHeight)
                }

                ColumnLayout {
                    spacing: 2
                    width: parent.width
                    // ADR-830：设备列表翻页键（口径见
                    // FocusScroll.handleScrollKey）。
                    Keys.onPressed: function(event) {
                        FocusScroll.handleScrollKey(
                            deviceScrollView.contentItem, event)
                    }

                    Repeater {
                        model: deviceListModel

                        delegate: Rectangle {
                            id: devDlgDelegate
                            property int devIndex: index
                            property string devName: typeof model.name === "string" ? model.name : ""
                            property string devType: typeof model.type === "string" ? model.type : ""
                            property bool devSelected: model.selected === true
                            property bool devActive: model.active === true

                            Layout.fillWidth: true
                            Layout.preferredHeight: 36
                            radius: 4
                            color: devActive
                                ? Theme.currentTheme.colors.cardColor
                                : "transparent"

                            RowLayout {
                                anchors.fill: parent
                                anchors.leftMargin: 8
                                anchors.rightMargin: 8
                                spacing: 8

                                CheckBox {
                                    Accessible.name: devDlgDelegate.devName
                                    checked: devDlgDelegate.devSelected
                                    implicitHeight: 20
                                    implicitWidth: 20
                                    padding: 0
                                    // ADR-791：获焦把整行滚回视口
                                    // （以行高判定，勾选框本身只有
                                    // 20px，贴边时行文字不能出界）。
                                    onActiveFocusChanged: {
                                        if (activeFocus)
                                            deviceScrollView.ensureItemVisible(devDlgDelegate)
                                    }
                                    onCheckedChanged: {
                                        if (_populatingDeviceList)
                                            return
                                        deviceListModel.setProperty(devDlgDelegate.devIndex, "selected", checked)
                                        _applyDeviceSelection()
                                    }
                                }

                                Rectangle {
                                    width: 6
                                    height: 6
                                    radius: 3
                                    visible: devDlgDelegate.devActive
                                    color: Theme.currentTheme.colors.systemSuccessColor
                                }

                                Text {
                                    text: devDlgDelegate.devName
                                    typography: Typography.Body
                                    elide: Text.ElideRight
                                    Layout.fillWidth: true
                                    opacity: devDlgDelegate.devActive ? 1.0 : 0.6
                                }

                                Text {
                                    text: devDlgDelegate.devActive
                                        ? qsTr("活动中")
                                        : _deviceTypeLabel(devDlgDelegate.devType)
                                    typography: Typography.Caption
                                    opacity: devDlgDelegate.devActive ? 1.0 : 0.5
                                }
                            }
                        }
                    }
                }
            }

            // ADR-631：空态只认“已落定且无失败的真空”——首扫未回包、
            // 刷新在飞或失败文案在位时不显示，免得加载/失败冒充
            // “未发现输入设备”（ADR-629/630 同款门控）。
            EmptyState {
                objectName: "keyboardDevicesEmptyState"
                text: qsTr("未发现输入设备")
                visible: deviceListModel.count === 0
                    && _deviceListLoaded
                    && !keyboardManagerDialog._refreshingDevices
                    && keyboardManagerDialog._refreshErrorMessage.length === 0
                Layout.fillWidth: true
            }

            Button {
                text: qsTr("关闭")
                Layout.alignment: Qt.AlignRight
                onClicked: keyboardManagerDialog.close()
            }
        }
    }

    Connections {
        target: appBridge
        enabled: appBridge !== null

        function onKeyboardDevicesChanged() {
            // ADR-470：回包即首扫完成，置标志、清刷新进行中标志、填表。
            // set/reset 选择也发本信号，彼时刷新标志本就为 false，清之无害；
            // 刷新在飞时若用户改勾选（也发本信号），标志会提前清、按钮恢复
            // 可点，再点时在飞守卫返回 True、标志重新置位，自愈。
            _deviceListLoaded = true
            keyboardManagerDialog._refreshingDevices = false
            // ADR-471：成功清掉失败文案。
            keyboardManagerDialog._refreshErrorMessage = ""
            _refreshDeviceList()
        }

        function onKeyboardDevicesChangeFailed(message) {
            // ADR-637：选择写失败进同一错误行（勾选已由先到的
            // keyboardDevicesChanged 回滚到实际选择）。
            keyboardManagerDialog._refreshErrorMessage =
                typeof message === "string" && message.length > 0
                    ? message
                    : qsTr("键盘设备设置失败")
        }

        function onKeyboardDevicesRefreshFailed(message) {
            // ADR-471：扫描失败也清标志，不卡死；失败文案进错误行展示，
            // 列表保持上一次缓存（见 bridge 失败处理）。
            keyboardManagerDialog._refreshingDevices = false
            // ADR-631：文案为空时兜底，防错误行收起、空态又被门控，
            // 对话框只剩一片空白（ADR-629/630 同款）。
            keyboardManagerDialog._refreshErrorMessage =
                typeof message === "string" && message.length > 0
                    ? message
                    : qsTr("键盘设备扫描失败")
        }
    }
}
