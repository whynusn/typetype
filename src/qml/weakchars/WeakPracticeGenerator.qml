import QtQuick 2.15
import QtQuick.Controls 2.15 as QQC
import QtQuick.Layouts 1.15
import RinUI

// 薄弱字练习材料生成器（见 WeakCharsPage.qml，Phase 5-part2）：
// 生成按钮 + 材料预览 + 开始练习三件套整体落在此组件，页面只做
// 实例化、输入供给（桥接 / 排序方式 / 权重对象均以绑定供给）与
// weakPracticeGenerated 接线（页面 Connections 直调 receiveMaterial），
// 不再持有生成与载入本体。
//
// 调用方供给（页面以绑定供给，调用时刻现取，不提前缓存）：
//   bridge：页面 appBridge，只作空守卫与本子系统本职的桥接调用；
//   sortBy：页面排序方式（error_rate / error_count / weighted）；
//   sortWeights：页面权重对象（与 WeakCharsWeightPanel 共享同一
//     var 对象，weighted 时原样透传，否则传空对象，与
//     WeakCharsReloader.reload() 的参数规则一致）。
//
// 生成语义（沿用 Phase 5-part1 后端链路，见 ADR-120；参数可调见
// Phase 5-part3 / ADR-122；失败路径见 Phase 5-part4 / ADR-123：
// Worker 失败经 weakPracticeFailed 到页面 Connections 再调本组件
// receiveFailure()，复位 generating 并记 practiceError，不清旧预览；
// 参数持久化见 Phase 5-part5 / ADR-124：创建时经桥接读回
// config.json 的 weak_practice 段，SpinBox 变更经桥接写回）：
//   generate() 按 practiceCharCount / repetitionsPerChar / lineLength
//   三个属性传参，默认值 10 / 5 / 20 与 part2 固定值一致，seed 不指定
//   （后端 Random(None) 每次不同顺序）；进行中置 generating，按钮
//   禁用、BusyIndicator 转动，重复点击不重复发请求；后端结果经
//   页面 Connections 交 receiveMaterial(data)，空材料（无薄弱字时
//   后端发空 dict）清掉旧预览，不残留上一轮材料。
//
// 载入语义（复用既有全文载入路径，不新增后端槽）：
//   startPractice() 先跳跟打页（与载文中心“先进入打字页再载文”
//   的顺序一致），再调 bridge.loadFullText(practiceText,
//   "weak_practice", "薄弱字练习")；跟打页载文接线无 active 守卫，
//   textLoaded 不会因页面尚未激活而丢失。材料不写盘、不记统计，
//   跟打该材料产生的击键统计自然经现有 CharStatsService 累积。
//
// 不做：排序值持有（页面 sortBy 属性）、薄弱字模型与桥接接线
// （页面持有，Connections 处理体仍在页面——信号处理器不是页面
// 具名函数）；分片载入（材料全文载入，分片模式由跟打页既有
// 设置另行控制，不在此处拼 sliceOptions）。
ColumnLayout {
    id: root
    spacing: 8

    Layout.fillWidth: true

    // 桥接与排序输入（页面绑定供给）。
    property var bridge: null
    property string sortBy: "error_rate"
    property var sortWeights

    // 生成参数（Phase 5-part3：面板可调，默认值与 part2 固定值一致；
    // Phase 5-part5：跨启动持久化，见 ADR-124——创建时由
    // loadPersistedParams() 经桥接读回，变更时由参数变更处理器经
    // persistParams() 写回 config.json 的 weak_practice 段；无存量
    // 配置时读回默认值，行为与 part3 会话内一致）。
    property int practiceCharCount: 10
    property int repetitionsPerChar: 5
    property int lineLength: 20

    // 读回抑制标志（Phase 5-part5）：loadPersistedParams() 批量赋值
    // 三个参数时不触发写回，否则一次启动要连写三次中间值；用户经
    // SpinBox 改值时标志为假，变更处理器正常写回。
    property bool _restoringParams: false

    // ---- 参数读回（Phase 5-part5：创建时调用一次；桥接无配置时
    // 返回默认值，缺失键只跳过该项，不碰其余参数）----
    function loadPersistedParams() {
        if (!bridge)
            return;
        var p = bridge.getWeakPracticeParams();
        if (!p)
            return;
        _restoringParams = true;
        if (p.charCount !== undefined)
            practiceCharCount = p.charCount;
        if (p.repetitionsPerChar !== undefined)
            repetitionsPerChar = p.repetitionsPerChar;
        if (p.lineLength !== undefined)
            lineLength = p.lineLength;
        _restoringParams = false;
    }

    // ---- 参数写回（Phase 5-part5：越界钳制与无变化不写盘均在
    // RuntimeConfig.update_weak_practice_config 内完成）----
    function persistParams() {
        if (bridge)
            bridge.setWeakPracticeParams(practiceCharCount, repetitionsPerChar, lineLength);
    }

    onPracticeCharCountChanged: { if (!_restoringParams) persistParams() }
    onRepetitionsPerCharChanged: { if (!_restoringParams) persistParams() }
    onLineLengthChanged: { if (!_restoringParams) persistParams() }

    Component.onCompleted: loadPersistedParams()

    // 生成结果（receiveMaterial 写入，预览与开始按钮绑定读取）。
    property string practiceText: ""
    property var practiceChars: []
    property int totalChars: 0
    property bool generating: false
    property bool hasMaterial: practiceText.length > 0

    // 生成失败信息（receiveFailure 写入，Phase 5-part4）：失败只复位
    // generating 并展示文案，不清旧预览——上一轮材料仍可开始练习；
    // 下一次 generate() 或成功落地时清掉。
    property string practiceError: ""

    // ---- 生成（原 QML 入口缺口，Phase 5-part2 新建；参数规则与
    // WeakCharsReloader.reload() 一致：取前 practiceCharCount 条、
    // weighted 时传权重对象否则传空对象；参数面板见 part3）----
    function generate() {
        if (bridge && !generating) {
            generating = true;
            practiceError = "";
            var w = sortBy === "weighted" ? sortWeights : {};
            bridge.generateWeakPractice(practiceCharCount, sortBy, w, repetitionsPerChar, lineLength);
        }
    }

    // ---- 结果落地（页面 Connections 接线调用；空材料清旧预览）----
    function receiveMaterial(data) {
        generating = false;
        practiceError = "";
        if (!data) {
            practiceText = "";
            practiceChars = [];
            totalChars = 0;
            return;
        }
        practiceText = data.text || "";
        practiceChars = data.chars || [];
        totalChars = data.totalChars || 0;
    }

    // ---- 生成失败落地（页面 Connections 接线调用，Phase 5-part4）----
    // 只复位 generating 并记错误文案：不碰 practiceText / practiceChars /
    // totalChars，上一轮材料仍可开始练习；空消息时用通用文案兜底。
    function receiveFailure(message) {
        generating = false;
        practiceError = message || qsTr("生成薄弱字练习失败，请重试");
    }

    // ---- 跟打页跳转（与 HubActivationHandler.navigateToTyping
    // 一致；Qt.resolvedUrl 以本文件所在 weakchars/ 目录为基准，
    // 故用 ../pages/ 拼出 pages/TypingPage.qml 绝对 URL）----
    function navigateToTyping() {
        if (Window.window && Window.window.navigationView)
            Window.window.navigationView.push(Qt.resolvedUrl("../pages/TypingPage.qml"));
    }

    // ---- 开始练习（先跳转再载文，见文件头载入语义）----
    function startPractice() {
        if (bridge && practiceText.length > 0) {
            navigateToTyping();
            bridge.loadFullText(practiceText, "weak_practice", qsTr("薄弱字练习"));
        }
    }

    // ---- 生成参数（Phase 5-part3：三组 SpinBox，范围见各 from/to；
    // onValueChanged 直写属性，generate() 调用时现取，不提前缓存）----
    RowLayout {
        Layout.fillWidth: true
        spacing: 16

        RowLayout {
            spacing: 4
            Text {
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("字数")
            }
            SpinBox {
                Layout.preferredWidth: 96
                Layout.preferredHeight: 30
                from: 1
                to: 50
                value: root.practiceCharCount
                editable: true
                onValueChanged: root.practiceCharCount = value
            }
        }

        RowLayout {
            spacing: 4
            Text {
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("每字遍数")
            }
            SpinBox {
                Layout.preferredWidth: 96
                Layout.preferredHeight: 30
                from: 1
                to: 20
                value: root.repetitionsPerChar
                editable: true
                onValueChanged: root.repetitionsPerChar = value
            }
        }

        RowLayout {
            spacing: 4
            Text {
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("每行字数")
            }
            SpinBox {
                Layout.preferredWidth: 96
                Layout.preferredHeight: 30
                from: 5
                to: 100
                stepSize: 5
                value: root.lineLength
                editable: true
                onValueChanged: root.lineLength = value
            }
        }
    }

    RowLayout {
        Layout.fillWidth: true
        spacing: 8

        Button {
            Layout.preferredHeight: 34
            text: qsTr("生成薄弱字练习")
            enabled: !root.generating
            onClicked: root.generate()
        }

        BusyIndicator {
            Layout.preferredWidth: 18
            Layout.preferredHeight: 18
            running: root.generating
            visible: running
        }

        Item { Layout.fillWidth: true }

        Button {
            Layout.preferredHeight: 34
            text: qsTr("开始练习")
            highlighted: root.hasMaterial
            enabled: root.hasMaterial
            onClicked: root.startPractice()
        }
    }

    Text {
        Layout.fillWidth: true
        typography: Typography.Caption
        color: Theme.currentTheme.colors.textSecondaryColor
        text: root.generating ? qsTr("正在生成…")
            : root.hasMaterial ? qsTr("共 %1 字 · %2 个薄弱字").arg(root.totalChars).arg(root.practiceChars.length)
            : qsTr("按当前排序取前 %1 个薄弱字，每字练 %2 遍").arg(root.practiceCharCount).arg(root.repetitionsPerChar)
        elide: Text.ElideRight
    }

    Text {
        visible: root.practiceError.length > 0
        Layout.fillWidth: true
        typography: Typography.Caption
        color: Theme.currentTheme.colors.systemCriticalColor
        text: root.practiceError
        elide: Text.ElideRight
    }

    Frame {
        visible: root.hasMaterial
        Layout.fillWidth: true
        Layout.preferredHeight: 120
        radius: 6
        hoverable: false

        QQC.ScrollView {
            anchors.fill: parent

            TextArea {
                readOnly: true
                wrapMode: TextArea.Wrap
                text: root.practiceText
                font.pixelSize: 14
            }
        }
    }
}
