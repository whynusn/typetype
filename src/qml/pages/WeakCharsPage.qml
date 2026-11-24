import QtQuick 2.15
import QtQuick.Layouts 1.15
import RinUI
import "../components"
import "../weakchars"

FluentPage {
    id: weakCharsPage
    property bool active: false  // 由 NavigationView 注入
    title: qsTr("薄弱字")

    property string sortBy: "error_rate"
    property var sortWeights: ({ "error_rate": 0.6, "total_count": 0.2, "error_count": 0.2 })

    // 重载（见 weakchars/WeakCharsReloader.qml，Phase 4-part46）：
    // 原 reloadWeakChars() 整体迁入组件；页面只做实例化、输入供给
    // （桥接 / 排序方式 / 权重对象均以绑定供给，调用时现取）与
    // 四处调用点改调 weakCharsReloader.reload()，不再持有重载本体。
    WeakCharsReloader {
        id: weakCharsReloader
        bridge: appBridge
        sortBy: weakCharsPage.sortBy
        sortWeights: weakCharsPage.sortWeights
    }

    // 排序条（见 weakchars/WeakCharsSortBar.qml，Phase 4-part37）：
    // 排序下拉整体迁入组件；页面只做排序值持有、切换与重载。
    WeakCharsSortBar {
        sortBy: weakCharsPage.sortBy
        onSortChanged: function(newSort) {
            weakCharsPage.sortBy = newSort;
            weakCharsReloader.reload();
        }
    }

    // 权重面板（见 weakchars/WeakCharsWeightPanel.qml，Phase 4-part37）：
    // 三组权重下拉整体迁入组件；可见性按 sortBy === "weighted" 绑定，
    // 等价于原页面仅在排序切换分支内改 visible；页面只做重载。
    WeakCharsWeightPanel {
        visible: weakCharsPage.sortBy === "weighted"
        sortWeights: weakCharsPage.sortWeights
        // Phase 5-part7：权重原地变异，页面直调 markMaterialStale() 补标记（ADR-126）。
        onWeightChanged: { weakCharsReloader.reload(); weakPracticeGenerator.markMaterialStale(); }
    }

    // 练习材料生成器（见 weakchars/WeakPracticeGenerator.qml，Phase 5-part2）：
    // 生成与载入本体整体迁入组件；页面只做实例化、输入供给与接线。
    WeakPracticeGenerator {
        id: weakPracticeGenerator
        bridge: appBridge
        sortBy: weakCharsPage.sortBy
        sortWeights: weakCharsPage.sortWeights
    }

    // 薄弱字列表（见 weakchars/WeakCharsCharCard.qml，Phase 4-part37，Phase 46-part1 补 totalMs 接线）：单字卡片整体迁入组件；页面只持有模型与桥接接线。
    Repeater {
        model: ListModel {
            id: weakCharsModel
        }

        WeakCharsCharCard {
            ch: model.ch
            errorCharCount: model.errorCharCount
            charCount: model.charCount
            avgMs: model.avgMs
            totalMs: model.totalMs
            errorRate: model.errorRate
            lastSeen: model.lastSeen
        }
    }

    EmptyState {
        Layout.fillWidth: true
        Layout.topMargin: 40
        text: qsTr("暂无薄弱字记录")
        visible: weakCharsModel.count === 0
    }

    Connections {
        target: appBridge
        enabled: weakCharsPage.active
        function onWeakestCharsLoaded(data) {
            weakCharsModel.clear()
            for (var i = 0; i < data.length; i++) {
                weakCharsModel.append(data[i])
            }
        }
        function onWeakPracticeGenerated(data) { weakPracticeGenerator.receiveMaterial(data) }
        function onWeakPracticeFailed(message) { weakPracticeGenerator.receiveFailure(message) }
        function onTypingEnded() {
            weakCharsReloader.reload();
        }
    }

    onActiveChanged: {
        if (active && appBridge) {
            weakCharsReloader.reload();
        }
    }
}
