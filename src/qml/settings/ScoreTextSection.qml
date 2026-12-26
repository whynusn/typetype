import QtQuick 2.15
import QtQuick.Layouts 1.15
import RinUI
import "../components"

// 成绩文本设置区块（ADR-148）：复制/分享的成绩文本可选项。
// 约定与 TypingSection 一致：根为 ColumnLayout，标题行在组件内，
// 桥接经上下文 appBridge 直引，不另设 bridge 属性。
// 可选项列表由桥接供给（getScoreTextOptions），每项开关写回桥接；
// 慢字词上限 1–10，默认 10；速度/击键/码长三项恒显，不在列表中。
ColumnLayout {
    spacing: 4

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

    function _scoreOptions() {
        var options = appBridge ? _cleanEntries(appBridge.getScoreTextOptions(), 100) : []
        var kept = []
        for (var i = 0; i < options.length; i++) {
            if (typeof options[i].key === "string" && typeof options[i].label === "string")
                kept.push(options[i])
        }
        return kept
    }

    SettingSectionHeader {
        text: qsTr("成绩文本")
    }

    SettingCard {
        Layout.fillWidth: true
        title: qsTr("成绩文本可选项")
        icon.name: "ic_fluent_clipboard_20_regular"

        ColumnLayout {
            spacing: 8

            // S49（ADR-447）：始终包含的三项做成锁定开启的选项行——
            // 开关选中且禁用即“不可关”，与下方可选项同形、同列对齐；
            // 三项 key 见 SCORE_TEXT_REQUIRED_KEYS（speed / key_stroke /
            // code_length），描述已删。
            Repeater {
                model: [
                    { "label": qsTr("速度") },
                    { "label": qsTr("击键") },
                    { "label": qsTr("码长") },
                ]

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8

                    Text {
                        typography: Typography.Body
                        text: modelData.label
                        Layout.preferredWidth: 72
                    }

                    Switch {
                        checked: true
                        enabled: false
                    }

                    Item { Layout.fillWidth: true }
                }
            }

            Repeater {
                model: _scoreOptions()

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8

                    Text {
                        typography: Typography.Body
                        text: modelData.label
                        Layout.preferredWidth: 72
                    }

                    Switch {
                        // ADR-450（R4 第三遍，I17b）：动态开关标签收进
                        // Accessible.name（锁定开启的三项 disabled，Tab
                        // 跳过，不另加；此处只覆盖可聚焦的动态项）。
                        Accessible.name: modelData.label
                        checked: appBridge ? appBridge.isScoreTextItemEnabled(modelData.key) === true : false
                        onCheckedChanged: {
                            if (appBridge && checked !== (appBridge.isScoreTextItemEnabled(modelData.key) === true))
                                appBridge.setScoreTextItemEnabled(modelData.key, checked)
                        }
                    }

                    Item { Layout.fillWidth: true }
                }
            }

            RowLayout {
                spacing: 8

                Text {
                    typography: Typography.Body
                    text: qsTr("慢字词上限")
                }

                SpinBox {
                    Accessible.name: qsTr("慢字词上限")
                    from: 1
                    to: 10
                    value: appBridge ? appBridge.scoreTextSlowCharsLimit : 10
                    onValueModified: {
                        if (appBridge) appBridge.setScoreTextSlowCharsLimit(value)
                    }
                }

                Text {
                    typography: Typography.Caption
                    text: qsTr("条")
                }

                Item { Layout.fillWidth: true }
            }
        }
    }
}
