import QtQuick
import QtQuick.Controls
import "../../themes"
import "../../utils"

Text {
    id: label
    property int typography: -1

    // ADR-798：RinUI Text 是全应用的静态文字（src 399 处），此前
    // 基于 QtQuick Text、无无障碍接口，弹窗正文、设置说明、成绩
    // 数字等读屏全静默（QQC Label 自带 StaticText，Text 没有）。
    // 默认给 StaticText + 全文名（elide 截断不影响读屏）；空文本
    // 与自隐藏不进无障碍树（探针实证：visible:false 仍留在树里，
    // 须靠 ignored 排除；父级隐藏 Qt 树自动排除）。控件内层标签
    // （按钮/导航/开关等，名字已由控件本体承载）在各控件里显式
    // Accessible.ignored: true 覆盖此默认，避免重复播报。
    Accessible.role: Accessible.StaticText
    Accessible.name: text
    Accessible.ignored: text.length === 0 || !visible

    color: targetColor
    linkColor: Theme.currentTheme.colors.primaryColor
    property color targetColor: Theme.currentTheme.colors.textColor  // 目标颜色，用于切换动画
    wrapMode: Text.WordWrap

    // 主题切换动画  TODO: 会坠机
    // Behavior on color {
    //     ColorAnimation {
    //         duration: Utils.appearanceSpeed
    //         easing.type: Easing.OutQuart
    //     }
    // }

    font.pixelSize: {
        switch (typography) {
            case Typography.Display: return Theme.currentTheme.typography.displaySize;
            case Typography.TitleLarge: return Theme.currentTheme.typography.titleLargeSize;
            case Typography.Title: return Theme.currentTheme.typography.titleSize;
            case Typography.Subtitle: return Theme.currentTheme.typography.subtitleSize;
            case Typography.Body: return Theme.currentTheme.typography.bodySize;
            case Typography.BodyStrong: return Theme.currentTheme.typography.bodyStrongSize;
            case Typography.BodyLarge: return Theme.currentTheme.typography.bodyLargeSize;
            case Typography.Caption: return Theme.currentTheme.typography.captionSize;
            default: return Theme.currentTheme.typography.bodySize;
        }
    }

    font.family: Utils.fontFamily

    font.weight: {
        switch (typography) {
            case Typography.Display:
            case Typography.TitleLarge:
            case Typography.Title:
            case Typography.Subtitle:
            case Typography.BodyLarge:
            case Typography.BodyStrong:
                return Font.DemiBold;
            case Typography.Body:
            case Typography.Caption:
                return Font.Normal;
            default:
                return font.weight;
        }
    }
}
