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
    // ADR-802：Subtitle 字级在本应用只作标题用（SettingSectionHeader
    // 11 处、InstantSourcePanel 标题、本地打字统计、ErrorPage；
    // Dialog 标题已 ignored 覆盖），给 Heading 角色让读屏能按标题
    // 跳转定位区块。Title/Display 不自动升标题——统计数字与薄弱字
    // 卡大字也是这两级，升了会报假标题；页面大标题在 FluentPage
    // 显式给 Heading。
    Accessible.role: typography === Typography.Subtitle
                     ? Accessible.Heading : Accessible.StaticText
    Accessible.name: text
    Accessible.ignored: text.length === 0 || !visible

    // ADR-808：状态/错误文案出现时读屏播报（WCAG 4.1.3 状态消息）。
    // 静态文字进无障碍树只解决「浏览得到」，操作后新出现的错误行/
    // 状态行焦点不转移、读屏无从得知。调用方对单例状态区显式开
    // announceOnChange（错误行配 Assertive，状态/成功 Polite）；
    // 默认关，普通动态文字（计数、进度百分比、行内状态）不播，
    // 防刷屏。500ms 防抖合并连续变化（校验文案随输入逐字变时只
    // 播停下来的最后一句）；初始文案不播（创建完成时已可见的记为
    // 已播）；清空后重置，同一句再次出现仍播；祖先隐藏
    // （弹窗未开/页面不在前台）时不播，旧状态不抢话。
    property bool announceOnChange: false
    property int announcePriority: Accessible.Polite
    property bool _announceReady: false
    property string _announcedText: ""

    function _effectivelyVisible() {
        var node = label
        while (node) {
            if (node.visible === false)
                return false
            node = node.parent
        }
        return true
    }

    function _scheduleAnnounce() {
        if (!label.announceOnChange || !label._announceReady)
            return
        if (label.text.length === 0) {
            label._announcedText = ""
            announceTimer.stop()
            return
        }
        // 文案先变、显隐后跟（错误行 visible 绑文案长度、保存状态
        // 先赋值再 visible=true）是常态，故调度时不查可见性，
        // 防抖到期时再查有效可见性（见 Timer）。
        announceTimer.restart()
    }

    // 只认文案变化，不认 visible 变化：visible 是有效可见性，
    // 祖先显隐（切页/开弹窗）同样触发，旧状态会抢话（探针实证）。
    // 常文案成功行靠调用方把文案绑成条件式（无结果时空串）走
    // 本通道。隐藏期间变的文案到期时被有效可见性挡下且不记已
    // 播，之后祖先显示也不补播——旧状态只留在无障碍树里可浏览。
    onTextChanged: label._scheduleAnnounce()
    Component.onCompleted: {
        label._announceReady = true
        if (label.announceOnChange && label.text.length > 0
                && label._effectivelyVisible())
            label._announcedText = label.text
    }

    Timer {
        id: announceTimer
        interval: 500
        onTriggered: {
            if (!label.announceOnChange || label.text.length === 0
                    || label.text === label._announcedText
                    || !label._effectivelyVisible())
                return
            label._announcedText = label.text
            label.Accessible.announce(label.text, label.announcePriority)
        }
    }

    color: targetColor
    linkColor: Theme.currentTheme.colors.primaryColor
    property color targetColor: Theme.currentTheme.colors.textColor  // 目标颜色，用于切换动画
    wrapMode: Text.WordWrap

    // 主题切换动画  TODO: 会坠机
    // Behavior on color {
    //     ColorAnimation {
    //         duration: Utils.animationDuration(Utils.appearanceSpeed)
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
