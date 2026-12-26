import QtQuick 2.15
import QtQuick.Layouts 1.15
import RinUI

// 导入文本按钮区（见 UploadTextPage.qml，Phase 4-part38）：原页面
// 取消 / 导入按钮行整体迁入，上传中状态由页面传入（导入按钮禁用
// 与上传中绑定）；两按钮点击只发信号，页面负责清空与导入校验、
// 桥接调用——与原页面 onClicked 分支逐字等价。
RowLayout {
    property bool uploading: false
    signal cancelRequested()
    signal uploadRequested()

    Layout.fillWidth: true
    spacing: 8

    Item { Layout.fillWidth: true }

    Button {
        text: qsTr("取消")
        onClicked: cancelRequested()
    }

    Button {
        text: qsTr("导入")
        highlighted: true
        enabled: !uploading
        onClicked: uploadRequested()
    }
}
