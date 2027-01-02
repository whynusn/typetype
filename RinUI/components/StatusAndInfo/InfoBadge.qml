import QtQuick 2.15
import QtQuick.Controls.Basic 2.15
import QtQuick.Layouts 2.15
import "../../themes"
import "../../components"


Rectangle {
    id: root
    property int count: -1
    property string text: {
        if (root.count < 0)
            return ""
        else if (root.count > maxCount)
            return maxCount + "+"
        else
            return count.toString()
    }
    property int maxCount: 99
    property string icon: {
        switch (severity) {
            case Severity.Info: return "ic_fluent_text_asterisk_20_filled";
            case Severity.Success: return "ic_fluent_checkmark_20_filled";
            case Severity.Warning: return "!";
            case Severity.Error: return "ic_fluent_dismiss_20_filled";
            default: return "";
        }
    }
    property bool dot: false
    property int severity: Severity.Info

    // ADR-805：徽章是纯展示——此前本体无无障碍接口，计数靠内层
    // Text 散读成裸数字（「5」是什么无从得知），图标形态（severity
    // 图标）内层 Icon 已 ignored、读屏全静默。本体给 StaticText +
    // 名：有计数报计数（调用方应覆盖 Accessible.name 补语义，
    // 如「错 5 次」），无计数报 severity 词；dot 纯装饰不进树。
    // 内层 Text ignored，避免与本体名重复播报。
    Accessible.role: Accessible.StaticText
    Accessible.name: root.text !== "" ? root.text
        : root.severity === Severity.Success ? qsTr("成功")
        : root.severity === Severity.Warning ? qsTr("警告")
        : root.severity === Severity.Error ? qsTr("错误")
        : qsTr("提示")
    Accessible.ignored: root.dot

    property bool solid: true
    property color primaryColor: {
        switch (severity) {
            case Severity.Info: return Theme.currentTheme.colors.systemAttentionColor;
            case Severity.Success: return Theme.currentTheme.colors.systemSuccessColor;
            case Severity.Warning: return Theme.currentTheme.colors.systemCautionColor;
            case Severity.Error: return Theme.currentTheme.colors.systemCriticalColor;
            default: return Theme.currentTheme.colors.systemNeutralColor;
        }
    }

    width: dot ? 4 : Math.max(contents.width + 6, 16) + !solid * 2
    height: dot ? 4 : 16 + !solid * 2
    radius: height / 2

    RowLayout {
        id: contents
        anchors.centerIn: parent
        spacing: 4
        visible: !root.dot

        IconWidget {
            icon: root.icon
            size: 10
            color: solid ? Theme.currentTheme.colors.textOnAccentColor : primaryColor
            visible: !root.text
        }

        Text {
            Accessible.ignored: true // ADR-805：计数由徽章本体名承载，避免裸数字重复播报
            typography: Typography.Caption
            text: root.text
            // ADR-809：非实心 Info 文字是 primary 原色，tint/悬停底不过 AA，走 textAccent
            color: solid ? Theme.currentTheme.colors.textOnAccentColor
                         : severity === Severity.Info ? Theme.currentTheme.colors.textAccentColor
                         : primaryColor
            visible: root.text
        }
    }

    color: solid ? primaryColor : "transparent"
    border.width: Theme.currentTheme.appearance.borderWidth
    border.color: solid ? "transparent" : primaryColor

    Behavior on color {
        ColorAnimation {
            duration: Utils.animationDuration(Utils.appearanceSpeed)
            easing.type: Easing.OutQuint
        }
    }
}
