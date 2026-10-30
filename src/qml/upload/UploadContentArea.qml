import QtQuick 2.15
import QtQuick.Controls 2.15 as QQC
import QtQuick.Layouts 1.15
import RinUI

// 导入文本内容显示区（见 UploadTextPage.qml，Phase 4-part38）：原页面
// 内容显示区 ColumnLayout 整体迁入——文件导入提示 + 文件预览（只读，
// 前 20 行）+ 手动输入区（含字数截断与字数统计）三组；文件路径与
// 字数上限由页面传入，手动输入与预览文本以别名转发，字数截断时只发
// limitReached 信号，页面负责弹字数限制提示——与原页面 onTextChanged
// 分支逐字等价（截断后光标取 min(原光标, 上限）不变）。
ColumnLayout {
    property string filePath: ""
    property int maxContentLength: 10000
    property alias contentText: contentArea.text
    property alias previewText: previewArea.text
    signal limitReached()

    Layout.fillWidth: true
    spacing: 4

    // 文件导入提示
    Text {
        visible: filePath !== ""
        typography: Typography.Caption
        color: Theme.currentTheme ? Theme.currentTheme.colors.textSecondaryColor : Utils.fallbackSecondaryTextColor
        text: qsTr("已导入文件（仅显示前 20 行预览，上传时直接传输文件）")
    }

    // 文件预览（只读）
    Frame {
        visible: filePath !== ""
        Layout.fillWidth: true
        Layout.preferredHeight: 200
        radius: 6
        hoverable: false

        QQC.ScrollView {
            anchors.fill: parent

            TextArea {
                id: previewArea
                readOnly: true
                wrapMode: TextArea.Wrap
                text: ""
                font.pixelSize: 14
            }
        }
    }

    // 手动输入区（无文件时显示）
    ColumnLayout {
        visible: filePath === ""
        Layout.fillWidth: true
        spacing: 4

        Frame {
            Layout.fillWidth: true
            Layout.preferredHeight: 200
            radius: 6
            hoverable: false

            QQC.ScrollView {
                anchors.fill: parent

                TextArea {
                    id: contentArea
                    placeholderText: qsTr("请输入文本内容")
                    wrapMode: TextArea.Wrap
                    font.pixelSize: 14
                    onTextChanged: {
                        if (text.length > maxContentLength) {
                            var cursorPos = cursorPosition;
                            text = text.substring(0, maxContentLength);
                            cursorPosition = Math.min(cursorPos, maxContentLength);
                            limitReached();
                        }
                    }
                }
            }
        }

        // 字数统计
        RowLayout {
            Layout.fillWidth: true

            Text {
                typography: Typography.Caption
                color: contentArea.text.length >= maxContentLength ? Theme.currentTheme.colors.systemCriticalColor : Theme.currentTheme.colors.textSecondaryColor
                text: contentArea.text.length + "/" + maxContentLength
            }

            Item { Layout.fillWidth: true }

            Text {
                visible: contentArea.text.length >= maxContentLength * 0.9
                typography: Typography.Caption
                color: Theme.currentTheme.colors.systemCriticalColor
                text: contentArea.text.length >= maxContentLength
                      ? qsTr("已达字数上限，请精简内容或使用文件导入")
                      : qsTr("即将达到字数上限")
            }
        }
    }
}
