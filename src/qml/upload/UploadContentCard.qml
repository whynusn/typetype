import QtQuick 2.15
import QtQuick.Layouts 1.15
import RinUI

// 导入文本内容卡片（见 UploadTextPage.qml，Phase 4-part38）：原页面
// 内容 SettingCard 整体迁入；文件导入按钮点击只发 importRequested
// 信号，页面负责调 appBridge.openTextFileDialog——与原页面 onClicked
// 分支逐字等价。字数上限不在本卡：由 UploadContentArea（截断 + 计
// 数）与 UploadSubmitHandler（超限校验）持有（ADR-458：本卡的
// maxContentLength 属性自始未被卡片自身使用，删属性、页面不再传入）。
SettingCard {
    signal importRequested()

    Layout.fillWidth: true
    title: qsTr("内容")
    icon.name: "ic_fluent_document_text_20_regular"

    Button {
        text: qsTr("从文件导入")
        icon.name: "ic_fluent_folder_open_20_regular"
        onClicked: importRequested()
    }
}
