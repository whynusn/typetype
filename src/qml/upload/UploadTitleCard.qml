import QtQuick 2.15
import QtQuick.Layouts 1.15
import RinUI

// 导入文本标题卡片（见 UploadTextPage.qml，Phase 4-part38）：原页面
// 标题 SettingCard 整体迁入，标题文本以别名转发，页面以别名读写、
// 清空——与原页面 titleField.text 读写逐字等价。
SettingCard {
    property alias titleText: titleField.text

    Layout.fillWidth: true
    title: qsTr("标题")
    description: qsTr("文本的显示名称")
    icon.name: "ic_fluent_text_font_20_regular"

    TextField {
        id: titleField
        Layout.preferredWidth: 260
        placeholderText: qsTr("请输入文本标题")
    }
}
