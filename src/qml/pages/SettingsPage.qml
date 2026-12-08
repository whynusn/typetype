import QtQuick 2.15
import QtQuick.Controls 2.15 as QQC
import QtQuick.Layouts 1.15
import RinUI
import "../components"
import "../settings"

FluentPage {
    title: qsTr("设置")
    contentSpacing: 4

    // 八个区块（外观 / 网络 / 字符统计同步 / 晴发文 / AI / 字提示 /
    // 键盘设备 / 关于与更新）已全部拆到 settings/ 子组件，状态自洽
    // 于各自组件；本页只做区块编排，不再持有任何区块状态、模型与信号处理。

    // 外观（见 settings/AppearanceSection.qml，Phase 4-part32）：
    // 主题模式卡片 + 阅读字体卡片（含字体模型、选中索引、字体信号
    // 处理与字体管理对话框接线）整体迁入组件；页面只做实例化，
    // 不再持有外观状态与字体信号处理。
    AppearanceSection {
        Layout.fillWidth: true
    }

    // 网络（见 settings/NetworkSection.qml，Phase 4-part33）：
    // 打字历史卡片 + 开源文库卡片（远程脚本开关与免责说明）
    // 整体迁入组件；页面只做实例化，不再持有网络卡片状态。
    NetworkSection {
        Layout.fillWidth: true
    }

    // 字符统计同步（见 settings/CharStatsSyncSection.qml，Phase 7-part1）：
    // 快照导出 / 导入卡片整体在组件内；页面只做实例化。
    CharStatsSyncSection {
        Layout.fillWidth: true
    }

    WenlaiSection {
        Layout.fillWidth: true
    }

    AiSection {
        Layout.fillWidth: true
    }

    // 字提示（见 settings/ZitiSection.qml，Phase 4-part34）：
    // 字提示方案卡片 + 方案模型与同步函数 + 两路字提示信号处理
    // 整体迁入组件；页面只做实例化，不再持有字提示状态与接线。
    ZitiSection {
        Layout.fillWidth: true
    }

    KeyboardDevicesSection {
        Layout.fillWidth: true
    }

    // 打字统计（见 settings/TypingSection.qml，ADR-145）：
    // 和弦模式开关卡片整体在组件内；页面只做实例化。
    TypingSection {
        Layout.fillWidth: true
    }

    // 成绩文本（见 settings/ScoreTextSection.qml，ADR-148）：
    // 复制/分享成绩文本的可选项与慢字词上限整体在组件内；页面只做实例化。
    ScoreTextSection {
        Layout.fillWidth: true
    }

    // 关于与更新（见 settings/UpdateSection.qml，Phase 4-part31）：
    // 当前版本卡片 + 更新状态卡片 + 三路更新信号处理整体迁入组件；
    // 页面只做实例化，不再持有更新状态与更新信号处理。
    UpdateSection {
        Layout.fillWidth: true
    }
}
