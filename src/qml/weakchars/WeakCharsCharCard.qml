import QtQuick 2.15
import QtQuick.Layouts 1.15
import RinUI

// 薄弱字单字卡片（见 WeakCharsPage.qml，Phase 4-part37）：原页面
// Repeater 委托 Frame 整体迁入。七个模型角色改为同名组件属性，
// 由页面委托按 model.<角色> 供给；字色 / 徽章 severity / 进度条色
// 的错误率阈值（>20 严重、>10 注意）与尺寸（高 72、字宽 48）逐字保留。
// Phase 46-part1：新增 totalMs 属性（Phase 45 起 Worker 载体已含
// 该字段，本轮只补展示），显示在第二行错误率之后、lastSeen 之前，
// 卡片高度与首行布局不动。
Frame {
    property string ch: ""
    property int errorCharCount: 0
    property int charCount: 0
    property int avgMs: 0
    property real totalMs: 0
    property real errorRate: 0
    property string lastSeen: ""

    // ADR-725：real 属性可被 NaN/Infinity/负数毒化（进度条与
    // 错误率文案直显 NaN），变更时钳回合法区间。
    onErrorRateChanged: {
        if (!Number.isFinite(errorRate) || errorRate < 0 || errorRate > 100)
            errorRate = Number.isFinite(errorRate)
                ? Math.max(0, Math.min(100, errorRate)) : 0;
    }
    onTotalMsChanged: {
        if (!Number.isFinite(totalMs) || totalMs < 0)
            totalMs = Number.isFinite(totalMs) ? Math.max(0, totalMs) : 0;
    }

    Layout.fillWidth: true
    Layout.minimumWidth: 0  // ADR-819
    radius: 8
    hoverable: false
    height: 72 * Utils.textScale  // ADR-819：大字时卡高随倍率

    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: 16
        anchors.rightMargin: 16
        spacing: 16

        Text {
            Layout.preferredWidth: 48 * Utils.textScale  // ADR-819
            Layout.preferredHeight: 48 * Utils.textScale
            Layout.alignment: Qt.AlignVCenter
            horizontalAlignment: Qt.AlignHCenter
            verticalAlignment: Qt.AlignVCenter
            typography: Typography.Display
            font.weight: Font.DemiBold
            font.family: Utils.fontFamily
            color: errorRate > 20 ? Theme.currentTheme.colors.systemCriticalColor : (errorRate > 10 ? Theme.currentTheme.colors.systemCautionColor : Theme.currentTheme.colors.systemSuccessColor)
            text: ch
        }

        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 6

            RowLayout {
                Layout.fillWidth: true
                spacing: 8

                InfoBadge {
                    // ADR-805：徽章裸数字补语义——此前读屏只听「5」，
                    // 不知道是该字错的次数（相邻文字只有已打次数/
                    // 平均耗时/错误率，错次只在徽章里）。
                    Accessible.name: qsTr("%1 错 %2 次").arg(ch).arg(errorCharCount)
                    count: errorCharCount
                    severity: errorRate > 20 ? Severity.Error : (errorRate > 10 ? Severity.Warning : Severity.Success)
                    Layout.alignment: Qt.AlignVCenter
                }

                Text {
                    Layout.fillWidth: true
                    Layout.alignment: Qt.AlignVCenter
                    typography: Typography.Caption
                    color: Theme.currentTheme.colors.textSecondaryColor
                    text: qsTr("已打 %1 次").arg(charCount)
                    elide: Text.ElideRight  // ADR-819
                    Layout.minimumWidth: 0
                }

                Text {
                    Layout.alignment: Qt.AlignVCenter
                    typography: Typography.Caption
                    color: Theme.currentTheme.colors.textSecondaryColor
                    text: qsTr("平均 %1 ms").arg(avgMs)
                    elide: Text.ElideRight  // ADR-819
                    Layout.minimumWidth: 0
                }
            }

            ProgressBar {
                Accessible.name: qsTr("%1 错误率").arg(ch)
                Layout.fillWidth: true
                Layout.preferredHeight: 6
                from: 0
                to: 100
                value: errorRate
                primaryColor: errorRate > 20 ? Theme.currentTheme.colors.systemCriticalColor : (errorRate > 10 ? Theme.currentTheme.colors.systemCautionColor : Theme.currentTheme.colors.systemSuccessColor)
            }

            RowLayout {
                Layout.fillWidth: true

                Text {
                    typography: Typography.Caption
                    color: Theme.currentTheme.colors.textSecondaryColor
                    text: qsTr("错误率: %1%").arg(errorRate)
                    elide: Text.ElideRight  // ADR-819
                    Layout.minimumWidth: 0
                }

                Text {
                    typography: Typography.Caption
                    color: Theme.currentTheme.colors.textSecondaryColor
                    text: qsTr("总耗时 %1 ms").arg(totalMs || 0)
                    elide: Text.ElideRight  // ADR-819
                    Layout.minimumWidth: 0
                }

                Item {
                    Layout.fillWidth: true
                }

                Text {
                    typography: Typography.Caption
                    color: Theme.currentTheme.colors.textSecondaryColor
                    text: lastSeen
                    elide: Text.ElideRight  // ADR-819
                    Layout.minimumWidth: 0
                    visible: lastSeen.length > 0
                }
            }
        }
    }
}
