import QtQuick 2.15
import QtQuick.Controls 2.15 as QQC
import QtQuick.Layouts 1.15
import RinUI
import "../helpers/CodePointText.js" as CodePointText

// 导入文本内容显示区（见 UploadTextPage.qml，Phase 4-part38）：原页面
// 内容显示区 ColumnLayout 整体迁入——已导入文件名 + 文件预览（只读，
// 前 20 行）+ 手动输入区（含字数截断与字数统计）三组；文件路径与
// 字数上限由页面传入，手动输入与预览文本以别名转发，字数截断时只发
// limitReached 信号，页面负责弹字数限制提示——与原页面 onTextChanged
// 分支逐字等价（截断后光标取 min(原光标, 上限）不变）。
//
// ADR-454（R4 第二遍）：文件提示行改只放文件名（basename，预览内容
// 本身说明前 20 行；“上传时直接传输文件”是实现细节，删）；手动输入
// placeholder 删（卡片标题“内容”+ 大文本区自明）；字数上限两句提示删，
// 上限由计数行自身变色承接（≥90% 警告色、100% critical 色）。
ColumnLayout {
    property string filePath: ""
    property int maxContentLength: 10000

    // ADR-725：同 UploadSubmitHandler，上限毒化钳回默认。
    onMaxContentLengthChanged: {
        if (maxContentLength <= 0 || maxContentLength > 1000000)
            maxContentLength = 10000;
    }
    property alias contentText: contentArea.text
    property alias previewText: previewArea.text
    signal limitReached()

    Layout.fillWidth: true
    spacing: 4

    // 已导入文件名（只放 filePath 的 basename；组件内取，不新增桥接）
    Text {
        visible: filePath !== ""
        Layout.fillWidth: true
        typography: Typography.Caption
        color: Theme.currentTheme ? Theme.currentTheme.colors.textSecondaryColor : Utils.fallbackSecondaryTextColor
        text: filePath.split(/[/\\]/).pop()
        elide: Text.ElideRight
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
                Accessible.name: qsTr("导入文件预览")
                id: previewArea
                readOnly: true
                wrapMode: TextArea.Wrap
                text: ""
                font.pixelSize: Theme.currentTheme.typography.bodySize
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
                    Accessible.name: qsTr("内容")
                    id: contentArea
                    wrapMode: TextArea.Wrap
                    font.pixelSize: Theme.currentTheme.typography.bodySize
                    onTextChanged: {
                        // ADR-690：上限是字数（码点口径）——码元口径下
                        // 星平面字算两个、截断还会拆代理对产孤立代理。
                        if (CodePointText.codePointCount(text) > maxContentLength) {
                            var cursorPos = cursorPosition;
                            text = CodePointText.truncateToCodePoints(
                                text, maxContentLength);
                            cursorPosition = Math.min(cursorPos, text.length);
                            limitReached();
                        }
                    }
                }
            }
        }

        // 字数统计（ADR-454：上限由计数行自身变色承接——≥90% 警告色、
        // 100% critical 色；两句上限提示已删）
        Text {
            Layout.fillWidth: true
            typography: Typography.Caption
            color: CodePointText.codePointCount(contentArea.text) >= maxContentLength ? Theme.currentTheme.colors.systemCriticalColor : CodePointText.codePointCount(contentArea.text) >= maxContentLength * 0.9 ? Theme.currentTheme.colors.systemCautionColor : Theme.currentTheme.colors.textSecondaryColor
            text: CodePointText.codePointCount(contentArea.text) + "/" + maxContentLength
        }
    }
}
