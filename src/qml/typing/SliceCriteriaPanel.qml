import QtQuick 2.15
import QtQuick.Controls 2.15 as QQC
import QtQuick.Layouts 1.15
import RinUI

Frame {
    id: root
    radius: 6
    hoverable: false
    padding: 8

    // --- 外部可读写属性 ---
    property double keyStrokeMinValue: 6.0
    property int speedMinValue: 100
    property int accuracyMinValue: 95
    property int passCountMinValue: 1
    property string onFailActionValue: "retype"
    property bool autoDecreaseEnabled: false
    property double keyStrokeDecreaseValue: 0.0
    property int speedDecreaseValue: 0
    property int accuracyDecreaseValue: 0

    readonly property string validationMessage: _buildValidationMessage()

    // ADR-725：外部值进控件前先验有限+区间，白名单外不回写；
    // 毒值恢复为控件当前值，不被 SpinBox 洗白后落盘。
    property bool _externalApplied: false
    function _validExternal(value, minValue, maxValue) {
        return typeof value === "number" && isFinite(value)
            && value >= minValue && value <= maxValue;
    }
    function _validOnFailAction(value) {
        return value === "shuffle" || value === "retype" || value === "none";
    }
    function _parseDecimalText(text, maxValue, fallback) {
        // 整串正则：parseFloat('6abc') 部分解析不接受。
        if (typeof text !== "string"
                || !/^\s*\d+(\.\d+)?\s*$/.test(text)) return fallback;
        var parsed = parseFloat(text);
        if (!isFinite(parsed) || parsed < 0 || parsed > maxValue)
            return fallback;
        return Math.round(parsed * 100);
    }

    // 别名属性
    property alias conditionChecked: conditionCheck.checked
    property alias advanceModeValue: advanceModeCombo.currentValue

    function _buildValidationMessage() {
        var ks = keyStrokeMinSpin.value / 100;
        if (isNaN(ks) || ks < 0 || ks > 999)
            return "击键阈值必须在 0 到 999 之间";

        var spd = speedMinSpin.value;
        if (spd < 0 || spd > 999)
            return "速度阈值必须在 0 到 999 之间";

        var acc = accuracyMinSpin.value;
        if (acc < 0 || acc > 100)
            return "键准阈值必须在 0 到 100 之间";

        var pc = passCountMinSpin.value;
        if (pc < 1 || pc > 9999)
            return "达标次数必须在 1 到 9999 之间";

        if (autoDecreaseEnabled === true) {
            var kd = keyStrokeDecreaseSpin.value / 100;
            if (isNaN(kd) || kd < 0 || kd > 100)
                return "击键降低值必须在 0 到 100 之间";

            var sd = speedDecreaseSpin.value;
            if (sd < 0 || sd > 999)
                return "速度降低值必须在 0 到 999 之间";

            var ad = accuracyDecreaseSpin.value;
            if (ad < 0 || ad > 100)
                return "键准降低值必须在 0 到 100 之间";
        }

        return "";
    }

    // --- 初始化：外部属性 → 控件 ---
    Component.onCompleted: {
        _applyExternalValues();
    }

    // --- 外部属性变化时同步到控件（避免回写循环）---
    onKeyStrokeMinValueChanged: {
        if (!_validExternal(keyStrokeMinValue, 0, 99.99)) { keyStrokeMinValue = keyStrokeMinSpin.value / 100; return; }
        var expected = Math.round(keyStrokeMinValue * 100);
        if (keyStrokeMinSpin.value !== expected) keyStrokeMinSpin.value = expected;
    }
    onSpeedMinValueChanged: {
        if (!_validExternal(speedMinValue, 0, 999)) { speedMinValue = speedMinSpin.value; return; }
        if (speedMinSpin.value !== speedMinValue) speedMinSpin.value = speedMinValue;
    }
    onAccuracyMinValueChanged: {
        if (!_validExternal(accuracyMinValue, 0, 100)) { accuracyMinValue = accuracyMinSpin.value; return; }
        if (accuracyMinSpin.value !== accuracyMinValue) accuracyMinSpin.value = accuracyMinValue;
    }
    onPassCountMinValueChanged: {
        if (!_validExternal(passCountMinValue, 1, 9999)) { passCountMinValue = passCountMinSpin.value; return; }
        if (passCountMinSpin.value !== passCountMinValue) passCountMinSpin.value = passCountMinValue;
    }
    onKeyStrokeDecreaseValueChanged: {
        if (!_validExternal(keyStrokeDecreaseValue, 0, 100)) { keyStrokeDecreaseValue = keyStrokeDecreaseSpin.value / 100; return; }
        var expected = Math.round(keyStrokeDecreaseValue * 100);
        if (keyStrokeDecreaseSpin.value !== expected) keyStrokeDecreaseSpin.value = expected;
    }
    onSpeedDecreaseValueChanged: {
        if (!_validExternal(speedDecreaseValue, 0, 999)) { speedDecreaseValue = speedDecreaseSpin.value; return; }
        if (speedDecreaseSpin.value !== speedDecreaseValue) speedDecreaseSpin.value = speedDecreaseValue;
    }
    onAccuracyDecreaseValueChanged: {
        if (!_validExternal(accuracyDecreaseValue, 0, 100)) { accuracyDecreaseValue = accuracyDecreaseSpin.value; return; }
        if (accuracyDecreaseSpin.value !== accuracyDecreaseValue) accuracyDecreaseSpin.value = accuracyDecreaseValue;
    }
    onOnFailActionValueChanged: {
        // ADR-725：未知 onFailAction 不驻留，恢复控件现值/默认。
        if (!_validOnFailAction(onFailActionValue)) {
            onFailActionValue = (_externalApplied
                    && _validOnFailAction(onFailActionCombo.currentValue))
                ? onFailActionCombo.currentValue : "retype";
            return;
        }
        if (onFailActionCombo.currentValue !== onFailActionValue) {
            for (var i = 0; i < onFailActionCombo.count; i++) {
                if (onFailActionCombo.model.get(i).value === onFailActionValue) {
                    onFailActionCombo.currentIndex = i;
                    break;
                }
            }
        }
    }

    function _applyExternalValues() {
        // ADR-725：逐项验有限+区间后才进控件，不过不回写落盘。
        if (_validExternal(keyStrokeMinValue, 0, 99.99))
            keyStrokeMinSpin.value = Math.round(keyStrokeMinValue * 100);
        else
            keyStrokeMinValue = keyStrokeMinSpin.value / 100;
        if (_validExternal(speedMinValue, 0, 999))
            speedMinSpin.value = speedMinValue;
        else
            speedMinValue = speedMinSpin.value;
        if (_validExternal(accuracyMinValue, 0, 100))
            accuracyMinSpin.value = accuracyMinValue;
        else
            accuracyMinValue = accuracyMinSpin.value;
        if (_validExternal(passCountMinValue, 1, 9999))
            passCountMinSpin.value = passCountMinValue;
        else
            passCountMinValue = passCountMinSpin.value;
        if (_validExternal(keyStrokeDecreaseValue, 0, 100))
            keyStrokeDecreaseSpin.value = Math.round(keyStrokeDecreaseValue * 100);
        else
            keyStrokeDecreaseValue = keyStrokeDecreaseSpin.value / 100;
        if (_validExternal(speedDecreaseValue, 0, 999))
            speedDecreaseSpin.value = speedDecreaseValue;
        else
            speedDecreaseValue = speedDecreaseSpin.value;
        if (_validExternal(accuracyDecreaseValue, 0, 100))
            accuracyDecreaseSpin.value = accuracyDecreaseValue;
        else
            accuracyDecreaseValue = accuracyDecreaseSpin.value;
        if (!_validOnFailAction(onFailActionValue))
            onFailActionValue = "retype";
        for (var i = 0; i < onFailActionCombo.count; i++) {
            if (onFailActionCombo.model.get(i).value === onFailActionValue) {
                onFailActionCombo.currentIndex = i;
                break;
            }
        }
        _externalApplied = true;
    }

    // --- 控件 → 外部属性（单向，无回写）---
    function _syncFromControls() {
        // ADR-725：控件值非有限时整组不回写。
        if (!isFinite(keyStrokeMinSpin.value)
                || !isFinite(speedMinSpin.value)
                || !isFinite(accuracyMinSpin.value)
                || !isFinite(passCountMinSpin.value)
                || !isFinite(keyStrokeDecreaseSpin.value)
                || !isFinite(speedDecreaseSpin.value)
                || !isFinite(accuracyDecreaseSpin.value)) return;
        root.keyStrokeMinValue = keyStrokeMinSpin.value / 100;
        root.speedMinValue = speedMinSpin.value;
        root.accuracyMinValue = accuracyMinSpin.value;
        root.passCountMinValue = passCountMinSpin.value;
        root.keyStrokeDecreaseValue = keyStrokeDecreaseSpin.value / 100;
        root.speedDecreaseValue = speedDecreaseSpin.value;
        root.accuracyDecreaseValue = accuracyDecreaseSpin.value;
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 8

        RowLayout {
            Layout.fillWidth: true

            Text {
                typography: Typography.BodyStrong
                text: qsTr("自动推进")
            }

            Item { Layout.fillWidth: true }

            CheckBox {
                Accessible.name: qsTr("自动推进")
                id: conditionCheck
                text: qsTr("开启")
            }
        }

        RowLayout {
            visible: conditionCheck.checked
            Layout.fillWidth: true
            spacing: 8

            ComboBox {
                Accessible.name: qsTr("自动推进方式")
                id: advanceModeCombo
                model: ListModel {
                    ListElement { text: qsTr("顺序下一段"); value: "sequential" }
                    ListElement { text: qsTr("随机下一段"); value: "random" }
                }
                textRole: "text"
                valueRole: "value"
            }

            Item { Layout.fillWidth: true }
        }

        RowLayout {
            visible: conditionCheck.checked
            Layout.fillWidth: true
            spacing: 6

            Text { typography: Typography.Body; text: qsTr("击键 ≥") }
            SpinBox {
                Accessible.name: qsTr("击键 ≥（次/秒）")
                id: keyStrokeMinSpin
                Layout.preferredWidth: 128
                Layout.preferredHeight: 34
                from: 0; to: 9999; value: 600; stepSize: 1; editable: true
                textFromValue: function(value, locale) {
                    return (value / 100).toFixed(2);
                }
                valueFromText: function(text, locale) {
                    return root._parseDecimalText(text, 99.99, keyStrokeMinSpin.value);
                }
                onValueChanged: root._syncFromControls()
            }
            Text { typography: Typography.Caption; text: qsTr("次/秒") }

            Text {
                visible: root.autoDecreaseEnabled === true
                typography: Typography.Caption
                text: qsTr("失败降")
                color: Theme.currentTheme ? Theme.currentTheme.colors.textAccentColor : Utils.fallbackPrimaryColor
            }
            SpinBox {
                Accessible.name: qsTr("击键失败降低值")
                id: keyStrokeDecreaseSpin
                visible: root.autoDecreaseEnabled === true
                Layout.preferredWidth: 100
                Layout.preferredHeight: 34
                from: 0; to: 10000; value: 0; stepSize: 1; editable: true
                textFromValue: function(value, locale) {
                    return (value / 100).toFixed(2);
                }
                valueFromText: function(text, locale) {
                    return root._parseDecimalText(text, 100, keyStrokeDecreaseSpin.value);
                }
                onValueChanged: root._syncFromControls()
            }

            Item { Layout.fillWidth: true }
        }

        RowLayout {
            visible: conditionCheck.checked
            Layout.fillWidth: true
            spacing: 6

            Text { typography: Typography.Body; text: qsTr("速度 ≥") }
            SpinBox {
                Accessible.name: qsTr("速度 ≥（字/分）")
                id: speedMinSpin
                Layout.preferredWidth: 128
                Layout.preferredHeight: 34
                from: 0; to: 999; value: 100; stepSize: 10; editable: true
                onValueChanged: root._syncFromControls()
            }
            Text { typography: Typography.Caption; text: qsTr("字/分") }

            Text {
                visible: root.autoDecreaseEnabled === true
                typography: Typography.Caption
                text: qsTr("失败降")
                color: Theme.currentTheme ? Theme.currentTheme.colors.textAccentColor : Utils.fallbackPrimaryColor
            }
            SpinBox {
                Accessible.name: qsTr("速度失败降低值")
                id: speedDecreaseSpin
                visible: root.autoDecreaseEnabled === true
                Layout.preferredWidth: 100
                Layout.preferredHeight: 34
                from: 0; to: 999; value: 0; stepSize: 1; editable: true
                onValueChanged: root._syncFromControls()
            }
            Text {
                visible: root.autoDecreaseEnabled === true
                typography: Typography.Caption
                text: qsTr("字/分")
            }

            Item { Layout.fillWidth: true }
        }

        RowLayout {
            visible: conditionCheck.checked
            Layout.fillWidth: true
            spacing: 6

            Text { typography: Typography.Body; text: qsTr("键准 ≥") }
            SpinBox {
                Accessible.name: qsTr("键准 ≥（%）")
                id: accuracyMinSpin
                Layout.preferredWidth: 128
                Layout.preferredHeight: 34
                from: 0; to: 100; value: 95; stepSize: 5; editable: true
                onValueChanged: root._syncFromControls()
            }
            Text { typography: Typography.Caption; text: "%" }

            Text {
                visible: root.autoDecreaseEnabled === true
                typography: Typography.Caption
                text: qsTr("失败降")
                color: Theme.currentTheme ? Theme.currentTheme.colors.textAccentColor : Utils.fallbackPrimaryColor
            }
            SpinBox {
                Accessible.name: qsTr("键准失败降低值")
                id: accuracyDecreaseSpin
                visible: root.autoDecreaseEnabled === true
                Layout.preferredWidth: 100
                Layout.preferredHeight: 34
                from: 0; to: 100; value: 0; stepSize: 1; editable: true
                onValueChanged: root._syncFromControls()
            }
            Text {
                visible: root.autoDecreaseEnabled === true
                typography: Typography.Caption
                text: "%"
            }

            Item { Layout.fillWidth: true }
        }

        RowLayout {
            visible: conditionCheck.checked
            Layout.fillWidth: true
            spacing: 6

            Text { typography: Typography.Body; text: qsTr("连达标 ≥") }
            SpinBox {
                Accessible.name: qsTr("连达标 ≥（次）")
                id: passCountMinSpin
                Layout.preferredWidth: 128
                Layout.preferredHeight: 34
                from: 1; to: 9999; value: 1; stepSize: 1; editable: true
                onValueChanged: root._syncFromControls()
            }
            Text { typography: Typography.Caption; text: qsTr("次") }
            Text {
                typography: Typography.Caption
                color: Theme.currentTheme ? Theme.currentTheme.colors.textSecondaryColor : Utils.fallbackSecondaryTextColor
                text: qsTr("无错字")
            }
            Item { Layout.fillWidth: true }
        }

        RowLayout {
            visible: conditionCheck.checked
            Layout.fillWidth: true
            spacing: 8

            Text { typography: Typography.Body; text: qsTr("未达标/有错字") }

            ComboBox {
                Accessible.name: qsTr("未达标/有错字")
                id: onFailActionCombo
                model: ListModel {
                    ListElement { text: qsTr("乱序重打"); value: "shuffle" }
                    ListElement { text: qsTr("重打"); value: "retype" }
                    ListElement { text: qsTr("无动作"); value: "none" }
                }
                textRole: "text"
                valueRole: "value"
                onCurrentIndexChanged: {
                    if (currentIndex >= 0 && currentIndex < count)
                        root.onFailActionValue = model.get(currentIndex).value;
                }
            }

            Item { Layout.fillWidth: true }
        }

        RowLayout {
            visible: conditionCheck.checked
            Layout.fillWidth: true
            spacing: 8

            CheckBox {
                id: autoDecreaseCheck
                text: qsTr("未达标自动降指标")
                checked: root.autoDecreaseEnabled === true
                onCheckedChanged: root.autoDecreaseEnabled = checked
            }

            Item { Layout.fillWidth: true }
        }

        Text {
            visible: root.validationMessage !== ""
            text: root.validationMessage
            typography: Typography.Caption
            color: Theme.currentTheme ? Theme.currentTheme.colors.systemCriticalColor : "#d13438"
            wrapMode: Text.Wrap
            Layout.fillWidth: true
        }
    }
}
