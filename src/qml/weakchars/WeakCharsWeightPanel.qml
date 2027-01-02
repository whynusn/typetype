import QtQuick 2.15
import QtQuick.Controls 2.15 as QQC
import QtQuick.Layouts 1.15
import RinUI

// 薄弱字加权权重面板（见 WeakCharsPage.qml，Phase 4-part37）：
// 错误率 / 出现频率 / 错误次数三组权重下拉。权重对象由页面持有并
// 传入（共享同一 var 对象，字段赋值直接改页面对象）；任一权重变化
// 只发 weightChanged 信号，页面负责重载——与原页面三组
// onCurrentIndexChanged 分支逐字等价（模型 0~1 步进 0.1、初始索引
// 6/2/2 不变）。可见性由页面按 sortBy === "weighted" 绑定，等价于
// 原页面仅在排序切换分支内改 visible。
GridLayout {  // ADR-819：窄/大字换列
    id: root
    property var sortWeights
    signal weightChanged()

    Layout.fillWidth: true
    Layout.minimumWidth: 0  // ADR-819
    columnSpacing: 12
    rowSpacing: 8
    columns: width >= 348 * Utils.textScale ? 3
        : width >= 224 * Utils.textScale ? 2 : 1

    // 错误率 weight
    RowLayout {
        spacing: 4
        Layout.minimumWidth: 0  // ADR-819
        Text { text: qsTr("错误率"); color: Theme.currentTheme.colors.textColor; typography: Typography.Body }
        ComboBox {
            Accessible.name: qsTr("错误率权重")
            id: errorRateWeight
            Layout.preferredWidth: 56 * Utils.textScale  // ADR-819
            model: ["0", "0.1", "0.2", "0.3", "0.4", "0.5", "0.6", "0.7", "0.8", "0.9", "1"]
            currentIndex: 6
            onCurrentIndexChanged: { if (sortWeights && typeof sortWeights === "object" && /^(0|0\.[0-9]|1)$/.test(model[currentIndex] || "")) { sortWeights.error_rate = parseFloat(model[currentIndex]); weightChanged(); } }
        }
    }
    // 出现频率 weight
    RowLayout {
        spacing: 4
        Layout.minimumWidth: 0  // ADR-819
        Text { text: qsTr("出现频率"); color: Theme.currentTheme.colors.textColor; typography: Typography.Body }
        ComboBox {
            Accessible.name: qsTr("出现频率权重")
            id: totalCountWeight
            Layout.preferredWidth: 56 * Utils.textScale  // ADR-819
            model: ["0", "0.1", "0.2", "0.3", "0.4", "0.5", "0.6", "0.7", "0.8", "0.9", "1"]
            currentIndex: 2
            onCurrentIndexChanged: { if (sortWeights && typeof sortWeights === "object" && /^(0|0\.[0-9]|1)$/.test(model[currentIndex] || "")) { sortWeights.total_count = parseFloat(model[currentIndex]); weightChanged(); } }
        }
    }
    // 错误次数 weight
    RowLayout {
        spacing: 4
        Layout.minimumWidth: 0  // ADR-819
        Text { text: qsTr("错误次数"); color: Theme.currentTheme.colors.textColor; typography: Typography.Body }
        ComboBox {
            Accessible.name: qsTr("错误次数权重")
            id: errorCountWeight
            Layout.preferredWidth: 56 * Utils.textScale  // ADR-819
            model: ["0", "0.1", "0.2", "0.3", "0.4", "0.5", "0.6", "0.7", "0.8", "0.9", "1"]
            currentIndex: 2
            onCurrentIndexChanged: { if (sortWeights && typeof sortWeights === "object" && /^(0|0\.[0-9]|1)$/.test(model[currentIndex] || "")) { sortWeights.error_count = parseFloat(model[currentIndex]); weightChanged(); } }
        }
    }
}
