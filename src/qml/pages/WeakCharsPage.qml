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

    function reloadWeakChars() {
        if (appBridge) {
            var w = sortBy === "weighted" ? sortWeights : {};
            appBridge.loadWeakChars(10, sortBy, w);
        }
    }

    // 排序条（见 weakchars/WeakCharsSortBar.qml，Phase 4-part37）：
    // 排序下拉整体迁入组件；页面只做排序值持有、切换与重载。
    WeakCharsSortBar {
        sortBy: weakCharsPage.sortBy
        onSortChanged: {
            weakCharsPage.sortBy = newSort;
            reloadWeakChars();
        }
    }

    // 权重面板（见 weakchars/WeakCharsWeightPanel.qml，Phase 4-part37）：
    // 三组权重下拉整体迁入组件；可见性按 sortBy === "weighted" 绑定，
    // 等价于原页面仅在排序切换分支内改 visible；页面只做重载。
    WeakCharsWeightPanel {
        visible: weakCharsPage.sortBy === "weighted"
        sortWeights: weakCharsPage.sortWeights
        onWeightChanged: reloadWeakChars()
    }

    // 薄弱字列表（见 weakchars/WeakCharsCharCard.qml，Phase 4-part37）：
    // 单字卡片整体迁入组件；页面只持有模型与桥接接线。
    Repeater {
        model: ListModel {
            id: weakCharsModel
        }

        WeakCharsCharCard {
            ch: model.ch
            errorCharCount: model.errorCharCount
            charCount: model.charCount
            avgMs: model.avgMs
            errorRate: model.errorRate
            lastSeen: model.lastSeen
        }
    }

    EmptyState {
        Layout.fillWidth: true
        Layout.topMargin: 40
        text: qsTr("暂无薄弱字记录，开始打字练习吧！")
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
        function onTypingEnded() {
            reloadWeakChars();
        }
    }

    onActiveChanged: {
        if (active && appBridge) {
            reloadWeakChars();
        }
    }
}
