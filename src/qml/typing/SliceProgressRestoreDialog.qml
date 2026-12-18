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
    // ADR-821：宽随倍率、overlay 留边（100% 仍 380）。
    width: Math.min(380 * Utils.textScale,
                    Math.max(300, (QQC.Overlay.overlay
                                   ? QQC.Overlay.overlay.width : 404) - 24))

    property var progressInfo: ({})
    // ADR-725：progressInfo 非普通对象时绑定走空对象，不裸崩；
    // 数值/文本字段逐个验型（saved_ks 非 number 不调 toFixed）。
    readonly property var _info: (typeof progressInfo === "object"
            && progressInfo !== null && !Array.isArray(progressInfo)
            && Object.prototype.toString.call(progressInfo)
                !== "[object V4Sequence]")
        ? progressInfo : ({})
    function _num(value) {
        return (typeof value === "number" && isFinite(value) && value > 0)
            ? Math.min(1000000000, value) : 0;
    }
    function _str(value) {
        return typeof value === "string" ? value : "";
    }
    signal startFresh()
    signal restoreAccepted()

    function advanceModeText(mode) {
        if (mode === "random") return qsTr("随机下一段");
        return qsTr("顺序下一段");
    }

    function cleanTitle(title) {
        // ADR-725：cleanTitle 只认 string。
        if (typeof title !== "string") return "";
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
        Keys.onEscapePressed: function(event) { if (event.modifiers !== Qt.NoModifier && event.modifiers !== Qt.KeypadModifier) return; root.close(); event.accepted = true }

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
                text: root.cleanTitle(root._str(root._info.saved_title))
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
                    text: qsTr("恢复点: 第 %1 / %2 段").arg(root._num(root._info.resume_slice) || root._num(root._info.saved_slice)).arg(root._num(root._info.saved_total))
                }
                Text {
                    visible: root._num(root._info.resume_slice) !== root._num(root._info.saved_slice)
                    typography: Typography.Caption
                    color: Theme.currentTheme.colors.textSecondaryColor
                    text: qsTr("(当前浏览: 第 %1 段)").arg(root._num(root._info.saved_slice))
                }
                ProgressBar {
                    Accessible.name: qsTr("分段进度")
                    Layout.fillWidth: true
                    from: 0
                    to: Math.max(1, root._num(root._info.saved_total))
                    value: root._num(root._info.resume_slice) || root._num(root._info.saved_slice)
                }
            }

            Text {
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("每段字数")
            }
            Text {
                typography: Typography.Caption
                text: root._num(root._info.slice_size)
            }

            Text {
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("推进模式")
            }
            Text {
                typography: Typography.Caption
                text: root.advanceModeText(root._str(root._info.advance_mode) || "sequential")
            }

            Text {
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("上次访问")
            }
            Text {
                Layout.fillWidth: true
                typography: Typography.Caption
                text: root._str(root._info.last_accessed) || "-"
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
                text: (root._num(root._info.saved_pass_count_min) || 1) > 1
                    ? qsTr("%1 / %2 次").arg(root._num(root._info.current_pass_count)).arg(root._num(root._info.saved_pass_count_min) || 1)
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
                    if (root._num(root._info.saved_ks) > 0)
                        parts.push(qsTr("击键≥%1").arg(root._num(root._info.saved_ks).toFixed(1)));
                    if (root._num(root._info.saved_spd) > 0)
                        parts.push(qsTr("速度≥%1").arg(root._num(root._info.saved_spd)));
                    if (root._num(root._info.saved_acc) > 0)
                        parts.push(qsTr("准确≥%1%").arg(root._num(root._info.saved_acc)));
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
                text: root.onFailText(root._str(root._info.saved_onfail) || "retype")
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
        }
    }
}
