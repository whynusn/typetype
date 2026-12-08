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
    // 重载本体在 WeakCharsReloader（Phase 4-part46）；页面只做实例化、
    // 输入供给与四处调用点。ADR-629：派发通知接三态组件 beginLoad。
    WeakCharsReloader {
        id: weakCharsReloader
        bridge: appBridge
        sortBy: weakCharsPage.sortBy
        sortWeights: weakCharsPage.sortWeights
        onReloadRequested: weakCharsLoadStatus.beginLoad()
    }
    // 排序条本体在 WeakCharsSortBar（Phase 4-part37）；页面持有排序值。
    WeakCharsSortBar {
        sortBy: weakCharsPage.sortBy
        onSortChanged: function(newSort) {
            weakCharsPage.sortBy = newSort;
            weakCharsReloader.reload();
        }
    }
    // 权重面板本体在 WeakCharsWeightPanel；可见性绑 sortBy === "weighted"。
    WeakCharsWeightPanel {
        visible: weakCharsPage.sortBy === "weighted"
        sortWeights: weakCharsPage.sortWeights
        // Phase 5-part7：权重原地变异，页面直调 markMaterialStale() 补标记（ADR-126）。
        onWeightChanged: { weakCharsReloader.reload(); weakPracticeGenerator.markMaterialStale(); }
    }
    // 练习材料生成器本体在 WeakPracticeGenerator（Phase 5-part2）。
    WeakPracticeGenerator {
        id: weakPracticeGenerator
        bridge: appBridge
        sortBy: weakCharsPage.sortBy
        sortWeights: weakCharsPage.sortWeights
    }
    // 加载三态（ADR-629）：转圈 / 错误行 / 空态门控在 WeakCharsLoadStatus，
    // 页面只供给模型条数并在回包时调 finishLoad / failLoad。
    WeakCharsLoadStatus {
        id: weakCharsLoadStatus
        Layout.fillWidth: true
        modelCount: weakCharsModel.count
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
        // ADR-629：空态只认“成功回包且为空”，未回包与失败不冒充无记录。
        visible: weakCharsLoadStatus.showEmptyState
    }

    Connections {
        target: appBridge
        enabled: weakCharsPage.active
        function onWeakestCharsLoaded(data) {
            weakCharsLoadStatus.finishLoad();
            weakCharsModel.clear()
            for (var i = 0; i < data.length; i++) {
                weakCharsModel.append(data[i])
            }
        }
        function onWeakestCharsLoadFailed(message) { weakCharsLoadStatus.failLoad(message) }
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
