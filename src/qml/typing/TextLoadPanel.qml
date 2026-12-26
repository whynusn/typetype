import QtQuick 2.15
import QtQuick.Controls 2.15 as QQC
import QtQuick.Layouts 1.15
import RinUI

/**
 * 自定义文本输入面板（载文中心「自定义」tab 专用）。
 *
 * 仅承载「粘贴/输入文本 + 乱序」。来源选择与分片设置由 hub 页面的
 * 共享组件承担（历史遗留的 compactMode/hubMode 双模式已收敛删除）。
 */
Item {
    id: root
    implicitHeight: contentColumn.implicitHeight

    // --- Outputs ---
    readonly property string contentText: contentTextArea.text.trim()
    readonly property int contentLength: contentText.length

    // 自定义文本无来源；保留属性维持 hub 调用契约（恒空，hub 走自定义兜底）
    readonly property string selectedSourceKey: ""
    readonly property string selectedSourceLabel: ""

    ColumnLayout {
        id: contentColumn
        width: parent.width
        spacing: 12

        // --- 文本内容输入 ---
        Frame {
            Layout.fillWidth: true
            Layout.preferredHeight: 160
            radius: Utils.radiusControl
            hoverable: false

            ColumnLayout {
                anchors.fill: parent
                spacing: 4

                RowLayout {
                    Layout.fillWidth: true
                    Item { Layout.fillWidth: true }
                    Button {
                        text: qsTr("乱序")
                        onClicked: {
                            // ADR-689：簇级乱序走后端单点；JS split('')
                            // 按 UTF-16 码元打乱会拆散代理对/组合序列
                            var t = contentTextArea.text;
                            if (t.length > 0 && appBridge)
                                contentTextArea.text = appBridge.shuffleText(t);
                        }
                    }
                }

                QQC.ScrollView {
                    Layout.fillWidth: true; Layout.fillHeight: true
                    TextArea {
                        Accessible.name: qsTr("自定义文本")
                        id: contentTextArea
                        objectName: "customTextInput"  // 验收场景与辅助技术稳定指认（同页有多个输入区）
                        wrapMode: TextArea.Wrap
                        selectByMouse: true
                        // RinUI TextArea 无 typography 属性（仅 Text/TextInput 有），直接设字号
                        font.pixelSize: Theme.currentTheme.typography.bodyLargeSize
                    }
                }
            }
        }
    }
}
