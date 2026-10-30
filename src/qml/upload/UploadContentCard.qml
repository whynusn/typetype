import QtQuick 2.15
import QtQuick.Layouts 1.15
import RinUI

// 导入文本内容卡片（见 UploadTextPage.qml，Phase 4-part38）：原页面
// 内容 SettingCard 整体迁入，字数上限由页面传入；文件导入按钮点击
// 只发 importRequested 信号，页面负责调 appBridge.openTextFileDialog
// ——与原页面 onClicked 分支逐字等价。
SettingCard {
    property int maxContentLength: 10000
    signal importRequested()

    Layout.fillWidth: true
    title: qsTr("内容")
    description: qsTr("文件导入无大小限制，手动输入限 " + maxContentLength + " 字")
    icon.name: "ic_fluent_document_text_20_regular"

    Button {
        text: qsTr("从文件导入")
        icon.name: "ic_fluent_folder_open_20_regular"
        onClicked: importRequested()
    }
}
