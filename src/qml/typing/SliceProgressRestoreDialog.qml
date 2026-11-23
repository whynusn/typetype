import QtQuick 2.15
import QtQuick.Controls 2.15 as QQC
import QtQuick.Layouts 1.15
import RinUI

Dialog {
    id: root
    modal: true
    title: qsTr("发现历史进度")
    // HCI H9（ADR-433）：打开即获焦点——键盘用户不用先点框内控件
    // 就能 Tab 进对话框、Esc 关对话框（见下 closePolicy；ADR-448 补三件套）。
    focus: true
    // HCI H9（ADR-433）：RinUI Dialog 默认 closePolicy 是 NoAutoClose，
    // Esc 不关窗；Dialog 是 Popup 不是 Item，不能直接挂 Keys；
    // Esc 只靠 closePolicy + 内容根的 Keys 兜底。
    closePolicy: QQC.Popup.CloseOnEscape
    width: 380

    property var progressInfo: ({})
    signal startFresh()
    signal restoreAccepted()
    signal restoreRejected()

    function advanceModeText(mode) {
        if (mode === "random") return qsTr("随机下一段");
        return qsTr("顺序下一段");
    }

    function cleanTitle(title) {
        return title.replace(/（乱序）$/, "").replace(/\(乱序\)$/, "");
    }

    function onFailText(action) {
        if (action === "retype") return qsTr("重打");
        if (action === "shuffle") return qsTr("乱序重打");
        return qsTr("无动作");
    }

    contentItem: ColumnLayout {
        spacing: 12
        // ADR-448（R4 第三遍，I1）：Esc 关窗兜底——closePolicy 只在
        // 对话框本身获焦时生效；框内控件获焦时按 Esc，事件经冒泡到达
        // 内容根（Item，可挂 Keys），在这里关窗（H9 同款）。
        Keys.onEscapePressed: function(event) { root.close(); event.accepted = true }

        GridLayout {
            columns: 2
            columnSpacing: 12
            rowSpacing: 8
            Layout.fillWidth: true

            Text {
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("文本")
            }
            Text {
                Layout.fillWidth: true
                typography: Typography.Caption
                text: root.cleanTitle(root.progressInfo.saved_title || "")
                elide: Text.ElideRight
            }

            Text {
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("分段进度")
            }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 4
                Text {
                    typography: Typography.Caption
                    text: qsTr("恢复点: 第 %1 / %2 段").arg(root.progressInfo.resume_slice || root.progressInfo.saved_slice || 0).arg(root.progressInfo.saved_total || 0)
                }
                Text {
                    visible: (root.progressInfo.resume_slice || 0) !== (root.progressInfo.saved_slice || 0)
                    typography: Typography.Caption
                    color: Theme.currentTheme.colors.textSecondaryColor
                    text: qsTr("(当前浏览: 第 %1 段)").arg(root.progressInfo.saved_slice || 0)
                }
                ProgressBar {
                    Layout.fillWidth: true
                    from: 0
                    to: Math.max(1, root.progressInfo.saved_total || 0)
                    value: root.progressInfo.resume_slice || root.progressInfo.saved_slice || 0
                }
            }

            Text {
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("每段字数")
            }
            Text {
                typography: Typography.Caption
                text: root.progressInfo.slice_size || 0
            }

            Text {
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("推进模式")
            }
            Text {
                typography: Typography.Caption
                text: root.advanceModeText(root.progressInfo.advance_mode || "sequential")
            }

            Text {
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("上次访问")
            }
            Text {
                Layout.fillWidth: true
                typography: Typography.Caption
                text: root.progressInfo.last_accessed || "-"
                elide: Text.ElideRight
            }
        }

        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 1
            color: Theme.currentTheme.colors.cardBorderColor
        }

        GridLayout {
            columns: 2
            columnSpacing: 12
            rowSpacing: 8
            Layout.fillWidth: true

            Text {
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("本段达标")
            }
            Text {
                typography: Typography.Caption
                text: (root.progressInfo.saved_pass_count_min || 1) > 1
                    ? qsTr("%1 / %2 次").arg(root.progressInfo.current_pass_count || 0).arg(root.progressInfo.saved_pass_count_min || 1)
                    : qsTr("需达标 1 次")
            }

            Text {
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("达标要求")
            }
            Text {
                Layout.fillWidth: true
                typography: Typography.Caption
                text: {
                    var parts = [];
                    if ((root.progressInfo.saved_ks || 0) > 0)
                        parts.push(qsTr("击键≥%1").arg(root.progressInfo.saved_ks.toFixed(1)));
                    if ((root.progressInfo.saved_spd || 0) > 0)
                        parts.push(qsTr("速度≥%1").arg(root.progressInfo.saved_spd));
                    if ((root.progressInfo.saved_acc || 0) > 0)
                        parts.push(qsTr("准确≥%1%").arg(root.progressInfo.saved_acc));
                    return parts.length > 0 ? parts.join("  ") : qsTr("无");
                }
            }

            Text {
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("失败处理")
            }
            Text {
                typography: Typography.Caption
                text: root.onFailText(root.progressInfo.saved_onfail || "retype")
            }
        }
    }

    footer: DialogButtonBox {
        Button {
            text: qsTr("取消")
            QQC.DialogButtonBox.buttonRole: QQC.DialogButtonBox.RejectRole
        }
        Button {
            text: qsTr("重新开始")
            onClicked: {
                root.close();
                root.startFresh();
            }
        }
        Button {
            text: qsTr("继续上次进度")
            QQC.DialogButtonBox.buttonRole: QQC.DialogButtonBox.AcceptRole
        }

        onAccepted: {
            root.close();
            root.restoreAccepted();
        }
        onRejected: {
            root.close();
            root.restoreRejected();
        }
    }
}
