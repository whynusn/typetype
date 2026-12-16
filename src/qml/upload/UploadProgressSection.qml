import QtQuick 2.15
import QtQuick.Layouts 1.15
import RinUI

// UploadProgressSection.qml — 导入文本上传进度区（Phase 4-part44）
// 从 UploadTextPage.qml 抽出：原页面内联的不确定进度条与撑满填充
// 整体迁入，行为逐字保留。根为 Item、内层 ColumnLayout 撑满父项，
// 与 HubMainLayout / TypingMainLayout 的根结构同构；页面实例以
// Layout.fillWidth / Layout.fillHeight 参与外层列布局。
// 布局等价性：进度条仍为不确定模式、可见性仍绑定 uploading（隐藏时
// 在布局中不占位）；填充仍为 Layout.fillHeight 的空 Item，始终把
// 其后的按钮行顶到底部——上传中与否，按钮行位置与原页面一致。
// 组件不直接碰 appBridge 与页面属性：上传中状态只由页面传入。
Item {
    id: root

    property bool uploading: false

    ColumnLayout {
        anchors.fill: parent
        spacing: 4

        // 上传进度
        ProgressBar {
            Accessible.name: qsTr("上传进度")
            Layout.fillWidth: true
            visible: root.uploading
            indeterminate: true
        }

        // 按钮区
        Item {
            Layout.fillHeight: true
        }
    }
}
