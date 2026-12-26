import QtQuick 2.15
import QtQuick.Controls 2.15 as QQC
import QtQuick.Layouts 1.15
import RinUI
import "../components"

// 晴发文设置区块：服务地址与登录、载文参数（字数/难度/分类/换段模式/精确长度），
// 以及登录对话框。syncingWenlaiControls 锁 + syncXxxModel
// 填充 + 选中回写模式自洽于本组件，主页不含任何晴发文状态。
// S32（ADR-447）：手动换段说明弹窗已删——换段快捷键改由打字页分段导航
// 按钮后缀（上一段[C^O] / 随机段[C^R] / 下一段[C^P]）表达，开关本身
// 即当前模式；切到手动不再弹窗。
ColumnLayout {
    id: root
    spacing: 4

    // ADR-818：多控件行换行开关（口径同 CharStatsSyncSection）。
    readonly property bool wrapRows: width > 0
        && (width < 520 ? width - 30 : width - 156)
            < Math.max(288 + 140 * Utils.textScale,
                       100 + 284 * Utils.textScale,
                       520 * Utils.textScale)  // ADR-818：载文参数行更宽

    property int selectedWenlaiDifficultyLevel: appBridge ? appBridge.wenlaiDifficultyLevel : 0
    property string selectedWenlaiCategory: appBridge ? appBridge.wenlaiCategory : ""
    property bool syncingWenlaiControls: false
    // ADR-633：难度/分类刷新失败的卡下错误行（分开记，成功只清自己那路；
    // 此前失败串到载文错误、设置页下拉只剩占位项与未加载同貌）。
    property string wenlaiDifficultiesErrorText: ""
    property string wenlaiCategoriesErrorText: ""
    // ADR-637：设置/退出写失败错误行（成功回写时清；失败在回滚之后到）。
    property string wenlaiSettingsErrorText: ""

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
        id: wenlaiDifficultyModel
    }

    ListModel {
        id: wenlaiCategoryModel
    }

    function syncWenlaiDifficultyModel(items) {
        // ADR-725：先清洗后写模型；count/id 只认有限数（字符串数字
        // 取整归一，选中比较不再永不匹配），锁 try/finally 复位。
        var cleaned = _cleanEntries(items, 500)
        syncingWenlaiControls = true
        try {
            wenlaiDifficultyModel.clear()
            var totalCount = 0
            var hasStats = cleaned.length > 0
            for (var i = 0; i < cleaned.length; i++) {
                totalCount += _countValue(cleaned[i].count)
            }
            wenlaiDifficultyModel.append({
                idValue: 0,
                name: hasStats ? qsTr("随机") + " (" + totalCount + qsTr("段") + ")" : qsTr("随机")
            })
            for (var k = 0; k < cleaned.length; k++) {
                var count = _countValue(cleaned[k].count)
                var label = _textValue(cleaned[k].name)
                var rawCount = _finiteNumber(cleaned[k].count)
                if (Number.isFinite(rawCount) && rawCount >= 0)
                    label = label + " (" + count + qsTr("段") + ")"
                wenlaiDifficultyModel.append({
                    idValue: _countValue(cleaned[k].id),
                    name: label
                })
            }
            var selectedIndex = 0
            for (var j = 0; j < wenlaiDifficultyModel.count; j++) {
                if (wenlaiDifficultyModel.get(j).idValue === selectedWenlaiDifficultyLevel) {
                    selectedIndex = j
                    break
                }
            }
            wenlaiDifficultyCombo.currentIndex = selectedIndex
        } finally {
            syncingWenlaiControls = false
        }
    }

    function syncWenlaiCategoryModel(items) {
        var cleaned = _cleanEntries(items, 500)
        syncingWenlaiControls = true
        try {
            wenlaiCategoryModel.clear()
            wenlaiCategoryModel.append({ codeValue: "", name: qsTr("全部") })
            for (var i = 0; i < cleaned.length; i++) {
                var code = _textValue(cleaned[i].code)
                wenlaiCategoryModel.append({
                    codeValue: code,
                    name: _textValue(cleaned[i].name) || code
                })
            }
            var selectedIndex = 0
            for (var j = 0; j < wenlaiCategoryModel.count; j++) {
                if (wenlaiCategoryModel.get(j).codeValue === selectedWenlaiCategory) {
                    selectedIndex = j
                    break
                }
            }
            wenlaiCategoryCombo.currentIndex = selectedIndex
        } finally {
            syncingWenlaiControls = false
        }
    }

    function applyWenlaiConfig() {
        if (!appBridge || syncingWenlaiControls)
            return
        // ADR-725：全串数字才认、设上限；非法回显原值而非静默改 0。
        var lengthText = wenlaiLengthField.text.trim()
        var lengthValue = 0
        if (lengthText.length > 0) {
            var parsed = /^\d+$/.test(lengthText) ? parseInt(lengthText, 10) : NaN
            if (Number.isInteger(parsed) && parsed <= 1000000) {
                lengthValue = parsed
            } else {
                lengthValue = _countValue(appBridge.wenlaiLength)
                wenlaiLengthField.text = lengthValue > 0 ? String(lengthValue) : ""
            }
        }
        appBridge.updateWenlaiConfig(
            wenlaiBaseUrlField.text.trim(),
            lengthValue,
            selectedWenlaiDifficultyLevel,
            selectedWenlaiCategory,
            wenlaiAutoSegmentSwitch.checked ? "auto" : "manual",
            wenlaiStrictLengthSwitch.checked
        )
    }

    Component.onCompleted: {
        syncWenlaiDifficultyModel([])
        syncWenlaiCategoryModel([])
        if (appBridge && appBridge.wenlaiLoggedIn) {
            appBridge.refreshWenlaiDifficulties()
            appBridge.refreshWenlaiCategories()
        }
    }

    SettingSectionHeader {
        text: qsTr("晴发文")
    }

    SettingCard {
        Layout.fillWidth: true
        title: qsTr("晴发文服务")
        icon.name: "ic_fluent_cloud_20_regular"
        description: appBridge && appBridge.wenlaiLoggedIn
            ? qsTr("已登录：") + appBridge.wenlaiCurrentUser
            : qsTr("未登录")

        GridLayout {  // ADR-818：窄/大字时换列
            Layout.fillWidth: root.wrapRows
            columns: root.wrapRows ? 2 : 3
            columnSpacing: 8
            rowSpacing: 8

            TextField {
                Accessible.name: qsTr("晴发文服务地址")
                id: wenlaiBaseUrlField
                inputMethodHints: Qt.ImhUrlCharactersOnly | Qt.ImhNoAutoUppercase | Qt.ImhNoPredictiveText
                implicitWidth: 260
                text: appBridge ? appBridge.wenlaiBaseUrl : "https://qingfawen.fcxxz.com"
                placeholderText: "https://qingfawen.fcxxz.com"
                onAccepted: applyWenlaiConfig()
            }

            Button {
                text: qsTr("应用")
                onClicked: applyWenlaiConfig()
            }

            Button {
                text: appBridge && appBridge.wenlaiLoggedIn ? qsTr("退出") : qsTr("登录")
                highlighted: !(appBridge && appBridge.wenlaiLoggedIn)
                onClicked: {
                    if (!appBridge)
                        return
                    if (appBridge.wenlaiLoggedIn) {
                        appBridge.logoutWenlai()
                    } else {
                        wenlaiLoginDialog.open()
                    }
                }
            }
        }
    }

    SettingCard {
        Layout.fillWidth: true
        title: qsTr("晴发文载文")
        icon.name: "ic_fluent_document_text_20_regular"

        GridLayout {  // ADR-818：窄/大字时换列
            Layout.fillWidth: root.wrapRows
            columns: root.wrapRows ? 3 : 7
            columnSpacing: 8
            rowSpacing: 8

            TextField {
                Accessible.name: qsTr("晴发文载文长度")
                id: wenlaiLengthField
                inputMethodHints: Qt.ImhDigitsOnly
                implicitWidth: 90
                text: appBridge && appBridge.wenlaiLength > 0 ? String(appBridge.wenlaiLength) : ""
                placeholderText: qsTr("不限制")
                onAccepted: applyWenlaiConfig()
            }

            ComboBox {
                Accessible.name: qsTr("晴发文难度")
                id: wenlaiDifficultyCombo
                implicitWidth: 130
                model: wenlaiDifficultyModel
                textRole: "name"
                onCurrentIndexChanged: {
                    if (currentIndex >= 0 && currentIndex < wenlaiDifficultyModel.count) {
                        selectedWenlaiDifficultyLevel = wenlaiDifficultyModel.get(currentIndex).idValue
                        applyWenlaiConfig()
                    }
                }
            }

            ComboBox {
                Accessible.name: qsTr("晴发文分类")
                id: wenlaiCategoryCombo
                implicitWidth: 110
                model: wenlaiCategoryModel
                textRole: "name"
                onCurrentIndexChanged: {
                    if (currentIndex >= 0 && currentIndex < wenlaiCategoryModel.count) {
                        selectedWenlaiCategory = wenlaiCategoryModel.get(currentIndex).codeValue
                        applyWenlaiConfig()
                    }
                }
            }

            Text {
                typography: Typography.Caption
                text: qsTr("自动换段")
            }

            Switch {
                id: wenlaiAutoSegmentSwitch
                // ADR-450（R4 第三遍，I17b）：开关标签收进 Accessible.name——
                // 键盘 Tab 到开关时读屏/探针能拿到标签；视觉零变化，不补文字。
                Accessible.name: qsTr("自动换段")
                checked: appBridge ? appBridge.wenlaiSegmentMode === "auto" : false
                onCheckedChanged: applyWenlaiConfig()
            }

            Text {
                typography: Typography.Caption
                text: qsTr("精确")
            }

            Switch {
                id: wenlaiStrictLengthSwitch
                // ADR-450（R4 第三遍，I17b）：同上，标签进 Accessible.name。
                Accessible.name: qsTr("精确")
                checked: appBridge ? appBridge.wenlaiStrictLength : false
                onCheckedChanged: applyWenlaiConfig()
            }
        }
    }

    Text {
        id: wenlaiOptionsErrorText
        objectName: "wenlaiOptionsErrorText"
        Layout.fillWidth: true
        visible: text.length > 0
        announceOnChange: true
        announcePriority: Accessible.Assertive
        text: wenlaiDifficultiesErrorText && wenlaiCategoriesErrorText
            ? wenlaiDifficultiesErrorText + "\n" + wenlaiCategoriesErrorText
            : (wenlaiDifficultiesErrorText || wenlaiCategoriesErrorText)
        color: Theme.currentTheme.colors.systemCriticalColor
        typography: Typography.Caption
        wrapMode: Text.WordWrap
    }

    Text {
        objectName: "wenlaiSettingsErrorText"
        Layout.fillWidth: true
        visible: text.length > 0
        announceOnChange: true
        announcePriority: Accessible.Assertive
        text: wenlaiSettingsErrorText
        color: Theme.currentTheme.colors.systemCriticalColor
        typography: Typography.Caption
        wrapMode: Text.WordWrap
    }

    Dialog {
        id: wenlaiLoginDialog
        objectName: "wenlaiLoginDialog"
        title: qsTr("晴发文登录")
        modal: true
        // ADR-450（R4 第三遍，I6b）：登录进行中标志——驱动按钮禁用 +
        // 行内转圈，回包两路清（成功关窗 / 失败回焦点，见 Connections）。
        property bool _loggingIn: false
        // HCI H9（ADR-433）：打开即获焦点——键盘用户不用先点框内控件
        // 就能 Tab 进对话框、Esc 关对话框（见下 closePolicy；ADR-448 补三件套）。
        focus: true
        // HCI H9（ADR-433）：RinUI Dialog 默认 closePolicy 是 NoAutoClose，
        // Esc 不关窗；Dialog 是 Popup 不是 Item，不能直接挂 Keys；
        // Esc 只靠 closePolicy + 内容根的 Keys 兜底。
        closePolicy: QQC.Popup.CloseOnEscape

        // ADR-450（R4 第三遍，I6a）：登录提交唯一入口——「登录」按钮
        // 与密码框 Enter 共用；空字段报错并把焦点送回对应输入框。
        function _submitWenlaiLogin() {
            if (wenlaiLoginDialog._loggingIn)
                return
            var username = wenlaiUsernameField.text.trim()
            var password = wenlaiPasswordField.text
            if (!username) {
                wenlaiLoginErrorText.text = qsTr("请输入用户名和密码")
                wenlaiLoginErrorText.visible = true
                wenlaiUsernameField.forceActiveFocus()
                return
            }
            if (!password) {
                wenlaiLoginErrorText.text = qsTr("请输入用户名和密码")
                wenlaiLoginErrorText.visible = true
                wenlaiPasswordField.forceActiveFocus()
                return
            }
            // ADR-812：隐藏时连文案一起清——announceOnChange 只认
            // 文案变化，留着旧文案同句错误再现时不会再播。
            wenlaiLoginErrorText.text = ""
            wenlaiLoginErrorText.visible = false
            wenlaiLoginDialog._loggingIn = true
            wenlaiLoginButton.enabled = false
            appBridge.loginWenlai(username, password)
        }

        // ADR-448（R4 第三遍，I1）：打开即把焦点给用户名输入框。
        onOpened: {
            // ADR-812：重开不带上次的错误行（旧状态不抢话，
            // ADR-808 同口径）；清文案也保证同句错误再现仍播。
            wenlaiLoginErrorText.text = ""
            wenlaiLoginErrorText.visible = false
            wenlaiUsernameField.forceActiveFocus()
        }
        ColumnLayout {
            width: 300
            spacing: 12
            // ADR-448（R4 第三遍，I1）：Esc 关窗兜底——closePolicy 只在
            // 对话框本身获焦时生效；框内控件获焦时按 Esc，事件经冒泡到达
            // 内容根（Item，可挂 Keys），在这里关窗（H9 同款）。
            Keys.onEscapePressed: function(event) { if (event.modifiers !== Qt.NoModifier && event.modifiers !== Qt.KeypadModifier) return; wenlaiLoginDialog.close(); event.accepted = true }

            TextField {
                Accessible.name: qsTr("用户名")
                id: wenlaiUsernameField
                // ADR-814（WCAG 1.3.5 输入用途）：此前全仓无 inputMethodHints，
                // 输入法对用户名/密码/URL 一律当普通文本（自动大写、
                // 联想预测）。按用途声明，桌面端不限制实际输入。
                inputMethodHints: Qt.ImhNoAutoUppercase | Qt.ImhNoPredictiveText
                objectName: "wenlaiUsernameField"
                placeholderText: qsTr("用户名")
                Layout.fillWidth: true
                // ADR-450（R4 第三遍，I6a）：用户名框 Enter 进密码框，
                // 与同文件 wenlaiBaseUrlField / wenlaiLengthField 的
                // onAccepted 惯例一致（此前两框漏网）。
                onAccepted: wenlaiPasswordField.forceActiveFocus()
            }

            TextField {
                Accessible.name: qsTr("密码")
                id: wenlaiPasswordField
                inputMethodHints: Qt.ImhSensitiveData | Qt.ImhNoAutoUppercase | Qt.ImhNoPredictiveText
                objectName: "wenlaiPasswordField"
                placeholderText: qsTr("密码")
                echoMode: TextInput.Password
                Layout.fillWidth: true
                // ADR-450（R4 第三遍，I6a）：密码框 Enter 即提交登录，
                // 与「登录」按钮同入口，不必 Tab 到按钮。
                onAccepted: wenlaiLoginDialog._submitWenlaiLogin()
            }

            // ADR-450（R4 第三遍，I17a）：注册链接改用可聚焦的
            // Hyperlink（flat Button）——此前是不可聚焦的 Text 内嵌
            // onLinkActivated，键盘用户够不到这个唯一注册入口。
            // Button 文本居中，与旧居中 Text 视觉一致。
            Hyperlink {
                objectName: "wenlaiRegisterLink"
                Layout.fillWidth: true
                text: qsTr("没有账号？请先在「晴跟打」注册")
                url: "https://github.com/a810439322/TypeSunny"
            }

            Text {
                id: wenlaiLoginErrorText
                objectName: "wenlaiLoginErrorText"
                // ADR-812：登录错误行补播报——ADR-808 清单漏了这处
                // 命令式赋值 + visible 切换的错误行，读屏用户提交后
                // 只知焦点跳走、不知为什么（WCAG 3.3.1/4.1.3）。
                announceOnChange: true
                announcePriority: Accessible.Assertive
                visible: false
                color: Theme.currentTheme.colors.systemCriticalColor
                typography: Typography.Caption
                Layout.fillWidth: true
                horizontalAlignment: Qt.AlignCenter
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: 8

                Button {
                    text: qsTr("取消")
                    Layout.fillWidth: true
                    onClicked: wenlaiLoginDialog.close()
                }

                // ADR-450（R4 第三遍，I6b）：登录进行中的转圈——占位固定
                // 20 px，出现/消失不推挤两边按钮（ADR-439 C 同款）。
                Item {
                    Layout.preferredWidth: 20
                    Layout.preferredHeight: 20

                    BusyIndicator {
                        Accessible.name: qsTr("正在登录…")
                        anchors.centerIn: parent
                        width: 16
                        height: 16
                        running: wenlaiLoginDialog._loggingIn
                        visible: running
                    }
                }

                Button {
                    id: wenlaiLoginButton
                    objectName: "wenlaiLoginButton"
                    text: qsTr("登录")
                    highlighted: true
                    Layout.fillWidth: true
                    onClicked: wenlaiLoginDialog._submitWenlaiLogin()
                }
            }
        }
    }

    Connections {
        target: appBridge
        enabled: appBridge !== null

        function onWenlaiLoginResult(success, message) {
            // ADR-450（R4 第三遍，I6b/c）：回包两路清进行中标志；失败时
            // 焦点回用户名输入框（成功关窗走 Qt 焦点恢复）。
            wenlaiLoginDialog._loggingIn = false
            wenlaiLoginButton.enabled = true
            if (success === true) {
                wenlaiLoginDialog.close()
            } else {
                // ADR-633：空文案兜底，防失败只剩空白行（ADR-630 同款）。
                wenlaiLoginErrorText.text = typeof message === "string" && message.length > 0 ? message : qsTr("晴发文登录失败")
                wenlaiLoginErrorText.visible = true
                wenlaiUsernameField.forceActiveFocus()
            }
        }

        function onWenlaiDifficultiesLoaded(items) {
            wenlaiDifficultiesErrorText = ""
            syncWenlaiDifficultyModel(items)
        }

        function onWenlaiCategoriesLoaded(items) {
            wenlaiCategoriesErrorText = ""
            syncWenlaiCategoryModel(items)
        }

        function onWenlaiOptionsLoadFailed(kind, message) {
            var text = typeof message === "string" && message.length > 0 ? message
                : (kind === "categories" ? qsTr("晴发文分类加载失败")
                                         : qsTr("晴发文难度加载失败"))
            if (kind === "categories")
                wenlaiCategoriesErrorText = text
            else
                wenlaiDifficultiesErrorText = text
        }

        function onWenlaiSettingsChangeFailed(message) {
            wenlaiSettingsErrorText = typeof message === "string" && message.length > 0
                ? message : qsTr("晴发文设置保存失败")
        }

        function onWenlaiLoginStateChanged() {
            wenlaiSettingsErrorText = ""
        }

        function onWenlaiConfigChanged() {
            wenlaiSettingsErrorText = ""
            syncingWenlaiControls = true
            try {
                wenlaiBaseUrlField.text = _textValue(appBridge.wenlaiBaseUrl)
                var length = _countValue(appBridge.wenlaiLength)
                wenlaiLengthField.text = length > 0 ? String(length) : ""
                selectedWenlaiDifficultyLevel = _countValue(appBridge.wenlaiDifficultyLevel)
                selectedWenlaiCategory = _textValue(appBridge.wenlaiCategory)
                wenlaiAutoSegmentSwitch.checked = appBridge.wenlaiSegmentMode === "auto"
                wenlaiStrictLengthSwitch.checked = appBridge.wenlaiStrictLength === true
            } finally {
                syncingWenlaiControls = false
            }
        }
    }
}
