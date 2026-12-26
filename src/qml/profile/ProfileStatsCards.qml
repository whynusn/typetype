import QtQuick 2.15
import QtQuick.Layouts 1.15
import RinUI

// 个人中心统计卡片区块：今日字数 / 总字数 / 平均速度 / 最高速度 /
// 平均键准 / 总场次 / 总耗时 / 总错误字数 / 总正确字数 / 最高峰值速度 /
// 平均正确率 / 平均峰值速度十二张卡片。卡片模型与取值公式整体自洽于本组件，
// 页面不再持有该区块；桥接经上下文 appBridge 直引，不另设 bridge 属性
// （与 settings/ 区块及 ProfileTrendChart 约定一致）。
// 间距常量取自原页面根属性：__xs 为 4、__sm 为 8、__md 为 16，组件内自给。
// 原页面列数判定用页面根宽（root.width >= 760 时 3 列否则 2 列）；
// 组件根宽即布局分配宽，与原页面内容宽等价，故改用自身 width 判定。
GridLayout {
    // 快照输入（ADR-146 子部分 3）：页面持有活动期快照并下发，
    // 本组件不再直绑桥接历史属性，避免缓存页面在离开后重算。
    property int todayTypedChars: 0
    property int totalTypedChars: 0
    property real typingHistoryAverageSpeed: 0
    property real typingHistoryMaxSpeed: 0
    property real typingHistoryAverageKeyAccuracy: 0
    property int typingHistoryCount: 0
    // 总耗时（秒，Phase 50-part1）：历史记录单场 time 原值加总，
    // 1 位小数，不由平均速度反推；缺失以 0 兜底。
    property real typingHistoryTotalTimeSeconds: 0
    // 总错误字数（Phase 57-part1）：历史记录单场 wrongNum 原值相加，
    // int，不由字数或平均速度反推；缺失以 0 兜底。
    property int typingHistoryTotalErrorChars: 0
    // 总正确字数（Phase 59-part1）：历史记录单场正确字数（已归一的
    // 单场字数减错误字数，下限钳制为 0）相加，int，不由字数或平均
    // 速度反推；缺失以 0 兜底。
    property int typingHistoryTotalCorrectChars: 0
    // 最高峰值速度（Phase 66-part1）：历史记录各场 peakSpeed 原值的
    // 最大值，取整 1 位小数，不是最高速度 maxSpeed（各场 speed 原值
    // 的最大值）；无有效峰值的库为 0.0，缺失以 0 兜底。
    property real typingHistoryMaxPeakSpeed: 0
    // 平均正确率（Phase 67-part1）：历史记录各场正确率原值的均值，
    // 单场正确率 = 单场正确字数 / 单场字数 × 100，取整 2 位小数，
    // 不是平均键准（键准是击键准确率，正确率是字符正确字数占比）；
    // 无有效场（空库或全部场字数为 0）的库为 0.0，缺失以 0 兜底。
    property real typingHistoryAverageAccuracy: 0
    // 平均峰值速度（Phase 70-part1）：历史记录各场 peakSpeed 原值的
    // 均值，取整 1 位小数，不是最高峰值速度（各场 peakSpeed 原值的
    // 最大值）；无有效峰值的库为 0.0，缺失以 0 兜底。
    property real typingHistoryAveragePeakSpeed: 0

    // 总耗时分档显示：<60 秒按秒、<3600 秒按分钟、其余按小时，
    // 数值 1 位小数；单位与数值分离，沿用既有 {value, unit} 模型。
    function _totalTimeValue(seconds) {
        if (typeof seconds !== "number" || !Number.isFinite(seconds)
                || seconds < 0) seconds = 0;
        if (seconds > 315360000000) seconds = 315360000000;
        var s = seconds || 0;
        if (s < 60) return s.toFixed(1);
        if (s < 3600) return (s / 60).toFixed(1);
        return (s / 3600).toFixed(1);
    }
    function _totalTimeUnit(seconds) {
        if (typeof seconds !== "number" || !Number.isFinite(seconds)
                || seconds < 0) seconds = 0;
        var s = seconds || 0;
        if (s < 60) return qsTr("秒");
        if (s < 3600) return qsTr("分钟");
        return qsTr("小时");
    }

    // ADR-725：real/int 卡片值被 NaN/Infinity/负数毒化时钳回
    // 合法区间，toFixed 不直显 NaN/Infinity。
    onTypingHistoryAverageSpeedChanged: {
        if (!Number.isFinite(typingHistoryAverageSpeed)
                || typingHistoryAverageSpeed < 0)
            typingHistoryAverageSpeed = 0;
    }
    onTypingHistoryMaxSpeedChanged: {
        if (!Number.isFinite(typingHistoryMaxSpeed)
                || typingHistoryMaxSpeed < 0)
            typingHistoryMaxSpeed = 0;
    }
    onTypingHistoryAverageKeyAccuracyChanged: {
        if (!Number.isFinite(typingHistoryAverageKeyAccuracy)
                || typingHistoryAverageKeyAccuracy < 0
                || typingHistoryAverageKeyAccuracy > 100)
            typingHistoryAverageKeyAccuracy = Number.isFinite(
                typingHistoryAverageKeyAccuracy)
                ? Math.max(0, Math.min(100,
                    typingHistoryAverageKeyAccuracy)) : 0;
    }
    onTypingHistoryMaxPeakSpeedChanged: {
        if (!Number.isFinite(typingHistoryMaxPeakSpeed)
                || typingHistoryMaxPeakSpeed < 0)
            typingHistoryMaxPeakSpeed = 0;
    }
    onTypingHistoryAverageAccuracyChanged: {
        if (!Number.isFinite(typingHistoryAverageAccuracy)
                || typingHistoryAverageAccuracy < 0
                || typingHistoryAverageAccuracy > 100)
            typingHistoryAverageAccuracy = Number.isFinite(
                typingHistoryAverageAccuracy)
                ? Math.max(0, Math.min(100,
                    typingHistoryAverageAccuracy)) : 0;
    }
    onTypingHistoryAveragePeakSpeedChanged: {
        if (!Number.isFinite(typingHistoryAveragePeakSpeed)
                || typingHistoryAveragePeakSpeed < 0)
            typingHistoryAveragePeakSpeed = 0;
    }

    readonly property int __xs: 4
    readonly property int __sm: 8
    readonly property int __md: 16
    columnSpacing: __md
    rowSpacing: __md
    columns: width >= 760 ? 3 : 2

    Repeater {
        model: [
            { label: qsTr("今日字数"), value: todayTypedChars, unit: qsTr("字"), icon: "ic_fluent_calendar_20_regular" },
            { label: qsTr("总字数"), value: totalTypedChars, unit: qsTr("字"), icon: "ic_fluent_autosum_20_regular" },
            { label: qsTr("平均速度"), value: typingHistoryAverageSpeed.toFixed(0), unit: qsTr("字/分"), icon: "ic_fluent_gauge_20_regular" },
            { label: qsTr("最高速度"), value: typingHistoryMaxSpeed.toFixed(0), unit: qsTr("字/分"), icon: "ic_fluent_flash_20_regular" },
            { label: qsTr("平均键准"), value: typingHistoryAverageKeyAccuracy.toFixed(1), unit: qsTr("%"), icon: "ic_fluent_target_arrow_20_regular" },
            { label: qsTr("总场次"), value: typingHistoryCount, unit: qsTr("场"), icon: "ic_fluent_trophy_20_regular" },
            { label: qsTr("总耗时"), value: _totalTimeValue(typingHistoryTotalTimeSeconds), unit: _totalTimeUnit(typingHistoryTotalTimeSeconds), icon: "ic_fluent_history_20_regular" },
            { label: qsTr("总错误字数"), value: typingHistoryTotalErrorChars, unit: qsTr("字"), icon: "ic_fluent_dismiss_20_regular" },
            { label: qsTr("总正确字数"), value: typingHistoryTotalCorrectChars, unit: qsTr("字"), icon: "ic_fluent_checkmark_20_regular" },
            { label: qsTr("最高峰值速度"), value: typingHistoryMaxPeakSpeed.toFixed(1), unit: qsTr("字/分"), icon: "ic_fluent_arrow_trending_20_regular" },
            { label: qsTr("平均正确率"), value: typingHistoryAverageAccuracy.toFixed(1), unit: qsTr("%"), icon: "ic_fluent_checkmark_circle_20_regular" },
            { label: qsTr("平均峰值速度"), value: typingHistoryAveragePeakSpeed.toFixed(1), unit: qsTr("字/分"), icon: "ic_fluent_arrow_trending_20_regular" }
        ]

        Frame {
            Layout.fillWidth: true
            radius: 8
            hoverable: false
            padding: __md

            ColumnLayout {
                anchors.fill: parent
                spacing: __sm

                RowLayout {
                    Layout.fillWidth: true
                    spacing: __sm

                    IconWidget {
                        icon: modelData.icon
                        Layout.preferredWidth: 16
                        Layout.preferredHeight: 16
                        Layout.alignment: Qt.AlignVCenter
                        color: Theme.currentTheme.colors.primaryColor
                    }
                    Text {
                        Layout.fillWidth: true
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textSecondaryColor
                        text: modelData.label
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: __xs
                    Layout.leftMargin: 22  // 与标签行的 icon+spacing 对齐

                    Text {
                        typography: Typography.Title
                        color: Theme.currentTheme.colors.textAccentColor
                        text: String(modelData.value)
                    }
                    Text {
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textSecondaryColor
                        text: modelData.unit
                    }
                    Item { Layout.fillWidth: true }
                }
            }
        }
    }
}
