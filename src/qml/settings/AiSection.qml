import QtQuick 2.15
import QtQuick.Layouts 1.15
import RinUI
import "../components"

// AI 智能推荐设置区块：API 地址/模型/请求格式、API Key 保存、目标字数。
// syncingAiControls 锁 + onAiConfigChanged 回写模式自洽于本组件。
ColumnLayout {
    id: root
    spacing: 4

    // ADR-818：多控件行换行开关（口径同 CharStatsSyncSection）。
    readonly property bool wrapRows: width > 0
        && (width < 520 ? width - 30 : width - 156)
            < Math.max(288 + 140 * Utils.textScale,
                       100 + 284 * Utils.textScale,
                       560 + 40 * Utils.textScale)  // ADR-818：AI 配置行更宽

    property bool syncingAiControls: false
    // ADR-637：配置写失败错误行（成功回写时清；失败信号在回滚之后到）。
    property string _aiConfigErrorText: ""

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

    function applyAiConfig() {
        if (!appBridge || syncingAiControls)
            return
        var baseUrl = aiBaseUrlField.text.trim()
        var model = aiModelField.text.trim()
        // 空输入 = 保持当前配置并回显原值（后端空串会产生非法请求 URL
        // 如 "/chat/completions"，不能写空；旧实现静默丢弃用户输入）
        if (baseUrl) {
            appBridge.updateAiBaseUrl(baseUrl)
        } else {
            aiBaseUrlField.text = appBridge.aiBaseUrl
        }
        if (model) {
            appBridge.updateAiModel(model)
        } else {
            aiModelField.text = appBridge.aiModel
        }
    }

    function applyAiMaxChars() {
        if (!appBridge || syncingAiControls)
            return
        // ADR-725：全串数字才认（"50abc"/"0x32" 部分解析拒绝），
        // 上限与后端 AiConfig 值域对齐（≤100000）；非法回显原值。
        var text = aiMaxCharsField.text.trim()
        var value = /^\d+$/.test(text) ? parseInt(text, 10) : NaN
        if (Number.isInteger(value) && value >= 50 && value <= 100000) {
            appBridge.updateAiMaxChars(value)
        } else {
            aiMaxCharsField.text = String(appBridge.aiMaxChars)
        }
    }

    SettingSectionHeader {
        text: qsTr("AI 智能推荐")
    }

    SettingCard {
        Layout.fillWidth: true
        title: qsTr("AI 服务配置")
        icon.name: "ic_fluent_lightbulb_20_regular"

        GridLayout {  // ADR-818：窄/大字时单列
            Layout.fillWidth: root.wrapRows
            columns: root.wrapRows ? 2 : 4
            columnSpacing: 8
            rowSpacing: 8

            TextField {
                Accessible.name: qsTr("API Base URL")
                id: aiBaseUrlField
                inputMethodHints: Qt.ImhUrlCharactersOnly | Qt.ImhNoAutoUppercase | Qt.ImhNoPredictiveText
                objectName: "aiBaseUrlField"
                implicitWidth: 220
                Layout.fillWidth: true
                Layout.minimumWidth: 140  // ADR-818：换列后可收缩
                text: appBridge ? appBridge.aiBaseUrl : ""
                placeholderText: qsTr("API Base URL")
                // ADR-450（R4 第三遍，I16）：Enter 即应用，与同文件
                // aiMaxCharsField 的 onAccepted 惯例一致（此前漏网）。
                onAccepted: applyAiConfig()
            }

            TextField {
                Accessible.name: qsTr("模型名称")
                id: aiModelField
                objectName: "aiModelField"
                implicitWidth: 140
                Layout.fillWidth: true
                Layout.minimumWidth: 100  // ADR-818：换列后可收缩
                text: appBridge ? appBridge.aiModel : ""
                placeholderText: qsTr("模型名称")
                // ADR-450（R4 第三遍，I16）：同上。
                onAccepted: applyAiConfig()
            }

            ComboBox {
                Accessible.name: qsTr("AI 请求格式")
                id: aiApiFormatCombo
                implicitWidth: 160
                Layout.fillWidth: true
                Layout.minimumWidth: 120  // ADR-818：换列后可收缩
                model: ListModel {
                    ListElement { name: "Chat Completions"; value: "openai_chat" }
                    ListElement { name: "Responses API"; value: "openai_response" }
                    ListElement { name: "Anthropic"; value: "anthropic" }
                }
                textRole: "name"
                onCurrentIndexChanged: {
                    if (appBridge && !syncingAiControls
                            && currentIndex >= 0 && currentIndex < model.count) {
                        appBridge.updateAiApiFormat(model.get(currentIndex).value)
                    }
                }
            }

            Button {
                text: qsTr("应用")
                onClicked: applyAiConfig()
            }
        }
    }

    SettingCard {
        Layout.fillWidth: true
        title: qsTr("AI API Key")
        icon.name: "ic_fluent_key_20_regular"
        description: appBridge && appBridge.hasAiApiKey
            ? qsTr("已配置")
            : qsTr("未配置")

        RowLayout {
            spacing: 8

            TextField {
                Accessible.name: qsTr("AI API Key")
                id: aiApiKeyField
                inputMethodHints: Qt.ImhSensitiveData | Qt.ImhNoAutoUppercase | Qt.ImhNoPredictiveText
                implicitWidth: 300
                echoMode: TextInput.Password
            }

            Button {
                text: qsTr("保存")
                highlighted: true
                onClicked: {
                    if (!appBridge) return
                    var key = aiApiKeyField.text.trim()
                    if (!key) return
                    if (appBridge.updateAiApiKey(key)) {
                        aiApiKeyStatus.text = qsTr("已保存")
                        aiApiKeyStatus.color = Theme.currentTheme ? Theme.currentTheme.colors.systemSuccessColor : "#107c10"
                        aiApiKeyField.text = ""
                    } else {
                        aiApiKeyStatus.text = qsTr("保存失败")
                        aiApiKeyStatus.color = Theme.currentTheme ? Theme.currentTheme.colors.systemCriticalColor : "#c42b1c"
                    }
                    aiApiKeyStatus.visible = true
                }
            }

            Text {
                announceOnChange: true
                id: aiApiKeyStatus
                visible: false
                typography: Typography.Caption
            }
        }
    }

    SettingCard {
        Layout.fillWidth: true
        title: qsTr("生成参数")
        icon.name: "ic_fluent_options_20_regular"

        RowLayout {
            spacing: 8

            Text {
                typography: Typography.Caption
                text: qsTr("目标字数")
            }

            TextField {
                Accessible.name: qsTr("目标字数")
                id: aiMaxCharsField
                inputMethodHints: Qt.ImhDigitsOnly
                implicitWidth: 80
                text: appBridge ? String(appBridge.aiMaxChars) : "300"
                onAccepted: applyAiMaxChars()
            }

            Button {
                text: qsTr("应用")
                onClicked: applyAiMaxChars()
            }
        }
    }

    Text {
        objectName: "aiConfigErrorText"
        Layout.fillWidth: true
        visible: text.length > 0
        announceOnChange: true
        announcePriority: Accessible.Assertive
        text: _aiConfigErrorText
        color: Theme.currentTheme.colors.systemCriticalColor
        typography: Typography.Caption
        wrapMode: Text.WordWrap
    }

    Connections {
        target: appBridge
        enabled: appBridge !== null

        function onAiConfigChangeFailed(message) {
            _aiConfigErrorText = typeof message === "string" && message.length > 0
                ? message : qsTr("AI 设置保存失败")
        }

        function onAiConfigChanged() {
            _aiConfigErrorText = ""
            syncingAiControls = true
            try {
                aiBaseUrlField.text = _textValue(appBridge.aiBaseUrl)
                aiModelField.text = _textValue(appBridge.aiModel)
                aiMaxCharsField.text = String(appBridge.aiMaxChars)
                var f = appBridge.aiApiFormat
                if (f === "openai_response") aiApiFormatCombo.currentIndex = 1
                else if (f === "anthropic") aiApiFormatCombo.currentIndex = 2
                else aiApiFormatCombo.currentIndex = 0
            } finally {
                syncingAiControls = false
            }
        }
    }
}
