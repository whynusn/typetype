
import QtQuick 2.15
import "../themes"

QtObject {
    property string name: "Light"
    property bool isDark: false

    // Colors //
    property QtObject colors: QtObject {
        // Controls
        property color controlColor: Qt.alpha("#ffffff", 0.7)
        property color controlSecondaryColor: Qt.alpha("#F9F9F9", 0.5)
        property color controlTertiaryColor: Qt.alpha("#F9F9F9", 0.3)
        property color controlQuaternaryColor: Qt.alpha("#F3F3F3", 0.76)
        property color controlStrongColor: Qt.alpha("#000000", 0.4458)
        property color controlInputActiveColor: "#ffffff"

        property color controlAltSecondaryColor: Qt.alpha("#000000", 0.0241)
        property color controlAltTertiaryColor: Qt.alpha("#000000", 0.0578)
        property color controlAltQuaternaryColor: Qt.alpha("#000000", 0.0924)

        property color controlFillColor: Qt.alpha("#ffffff", 0.7)
        property color controlFillSecondaryColor: Qt.alpha("#F9F9F9", 0.5)
        property color controlFillTertiaryColor: Qt.alpha("#F9F9F9", 0.3)
        property color controlFillQuaternaryColor: Qt.alpha("#F3F3F3", 0.76)

        property color controlBorderColor: Qt.alpha("#000000", 0.06)
        property color controlBottomBorderColor: Qt.alpha("#000000", 0.16)
        property color controlAccentBottomBorderColor: Qt.alpha("#000000", 0.4)
        property color controlBorderStrongColor: Qt.alpha("#000000", 0.6063)
        property color controlBorderAccentColor: Qt.alpha("#000000", 0.3)
        property color textControlBorderColor: Qt.alpha("#000000", 0.45)
        property color textControlBorderFocusedColor: Utils.primaryColor
        property color flyoutBorderColor: Qt.alpha("#000000", 0.0578)

        property color controlSolidColor: "#ffffff"
        property color dividerBorderColor: Qt.alpha("#000000", 0.0803)
        // Accessibility
        property color focusBorderOuter: Qt.alpha("#000000", 0.8956)
        property color focusBorderInner: "#ffffff"

        // Card
        property color cardColor: Qt.alpha("#ffffff", 0.7)
        property color cardSecondaryColor: Qt.alpha("#F6F6F6", 0.5)
        property color cardTertiaryColor: Qt.alpha("#ffffff", 1)
        property color cardBorderColor: Qt.alpha("#000000", 0.0578)

        // Background
        property color backgroundColor: "#F3F3F3"
        property color windowBorderColor: Qt.alpha("#757575", 0.0924)
        property color backgroundAcrylicColor: "#F9F9F9"
        property color backgroundSmokeColor: Qt.alpha("#000000", 0.3)

        property color subtleColor: Qt.alpha("#ffffff", 0)
        property color subtleSecondaryColor: Qt.alpha("#000000", 0.0373)
        property color subtleTertiaryColor: Qt.alpha("#000000", 0.0241)
        property color captionCloseColor: "#c42b1c"
        property color captionCloseTextColor: "#ffffff"

        // Layer
        property color layerColor: Qt.alpha("#ffffff", 0.5)

        // Text
        property color textColor: "#1b1b1b"
        property color textSecondaryColor: Qt.alpha("#000000", 0.6063)
        // ADR-809：三级文字 alpha 0.4458 对浅底仅 3.25:1，
        // token 名为 text 却只够图形下限；提到 0.55（4.64:1）。
        property color textTertialyColor: Qt.alpha("#000000", 0.55)
        // ADR-809：强调文字比强调填充深一档——primary 原色作文字
        // 在悬停底 4.33:1、徽章 tint 底 3.72:1，均低于 AA 4.5；
        // darker(1.18) 后悬停 5.56 / tint 4.91 / 浅底 6.03。
        // 填充（按钮底+白字）仍用 primaryColor，不受影响。
        property color textAccentColor: Qt.color(primaryColor).darker(1.18)
        property color textOnAccentColor: "#ffffff"
        property color textSelectedColor: "#ffffff"

        property color primaryColor: Utils.primaryColor
        property color disabledColor: "#000000"

        // System Colors
        property color systemAttentionColor: primaryColor
        // ADR-809：系统色作徽章文字时底是同色 16-18% tint，旧值
        // 在 tint/浅底上 3.73-4.24:1（中性色纯文字 2.99:1），
        // Caption 小字不过 AA；按 0.85 等比加深（中性 #6e6e6e），
        // tint 上 4.67-4.80、白字填充 5.10-7.19。深色主题已过，不动。
        property color systemSuccessColor: "#0d690d"
        property color systemCautionColor: "#854f00"
        property color systemCriticalColor: "#a72518"
        property color systemNeutralColor: "#6e6e6e"

        property color systemAttentionBackgroundColor: "#fbfbfb"
        property color systemSuccessBackgroundColor: "#dff6dd"
        property color systemCautionBackgroundColor: "#fff4ce"
        property color systemCriticalBackgroundColor: "#fde7e9"
        property color systemNeutralBackgroundColor: "#f9f9f9"
    }

    // Appearance //
    property QtObject appearance: QtObject {
        property int buttonRadius: 5
        property int borderWidth: 1
        property real borderFactor: 0.9
        property real borderOnAccentFactor: 1.08
        property int smallRadius: 3

        property int dialogTitleBarHeight: 32
        property int windowTitleBarHeight: 48
        property int windowRadius: 7
        property int windowButtonWidth: 46

        property int scrollBarMinWidth: 2
        property int scrollBarWidth: 6
        property int scrollBarPadding: 3

        property int sliderHandleSize: 20
    }

    // Shadows //
    property var shadows: {
        "dialog": {
            "color": Qt.alpha("#000000", 0.19),  // 模糊颜色
            "blur": 64,  // 模糊度
            "offsetY": 32
        },
        "tooltip": {
            "color": Qt.alpha("#000000", 0.14),
            "blur": 8,
            "offsetY": 4
        },
        "cardRest": {
            "color": Qt.alpha("#000000", 0.04),
            "blur": 4,
            "offsetY": 2
        },
        "flyout": {
            "color": Qt.alpha("#000000", 0.14),
            "blur": 24,
            "offsetY": 8
        },
    }

    // Typography //
    property QtObject typography: QtObject {
        // property string fontFamily: "Segoe UI"
        // property string fontIcon: "FluentSystemIcons-Resizeable.ttf"  // 字体图标路径 / font icon (put it in the "assets/fonts" folder)
        // Font Sizes
        property int displaySize: Math.round(68 * Utils.textScale)
        property int titleLargeSize: Math.round(40 * Utils.textScale)
        property int titleSize: Math.round(28 * Utils.textScale)
        property int subtitleSize: Math.round(20 * Utils.textScale)
        property int bodyLargeSize: Math.round(18 * Utils.textScale)
        property int bodySize: Math.round(14 * Utils.textScale)
        property int bodyStrongSize: Math.round(14 * Utils.textScale)
        property int captionSize: Math.round(12 * Utils.textScale)
    }
}
