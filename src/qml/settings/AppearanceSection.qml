import QtQuick 2.15
import QtQuick.Layouts 1.15
import RinUI
import "../components"

// 外观设置区块：主题模式卡片 + 阅读字体卡片（含字体模型、选中索引、
// 字体加载/增删信号处理与字体管理对话框接线）。字体模型与选中索引
// 自洽于本组件，主页不再持有任何外观状态与字体信号处理；页面
// Component.onCompleted 只剩字提示加载，字体加载由本组件
// Component.onCompleted 触发（子组件先于页面完成，时序等价，
// 均为页面创建时一次性加载）。
// 约定与 UpdateSection 一致：根为 ColumnLayout，标题行在组件内，
// 桥接经上下文 appBridge 直引，不另设 bridge 属性。
ColumnLayout {
    id: root
    spacing: 4

    ListModel {
        id: readerFontModel
    }

    property int _selectedFontIndex: -1

    // ADR-630：字体三路失败文案（加载 / 添加 / 删除）——此前
    // fontsLoadFailed 无 QML 承接、fontAdded/fontRemoved 的失败
    // message 被丢弃：加载失败与「暂无字体」同貌、增删失败静默。
    // 文案进卡下错误行（对话框开着时经 fontErrorMessage 同步进
    // 对话框内错误行）；成功回包清。字体操作同步执行，无转圈。
    property string _fontErrorMessage: ""

    // ADR-725：直达面形状收口——只认有限 number / 严格数字串，
    // bool/数组/对象/十六进制串不强转；入口非数组收口、截断上限。
    function _finiteNumber(value) {
        if (typeof value === "number")
            return Number.isFinite(value) ? value : NaN
        if (typeof value === "string" && /^-?\d+(\.\d+)?([eE][+-]?\d+)?$/.test(value)) {
            var parsed = Number(value)
            return Number.isFinite(parsed) ? parsed : NaN
        }
        return NaN
    }
    function _isEntry(value) {
        return value !== null && typeof value === "object" && !(Array.isArray(value) || Object.prototype.toString.call(value) === "[object V4Sequence]")
    }
    function _cleanEntries(value, limit) {
        var kept = []
        if (!(Array.isArray(value) || Object.prototype.toString.call(value) === "[object V4Sequence]"))
            return kept
        var count = Math.min(value.length, limit)
        for (var i = 0; i < count; i++) {
            if (_isEntry(value[i]))
                kept.push(value[i])
        }
        return kept
    }
    function _countValue(value) {
        var v = _finiteNumber(value)
        return (Number.isFinite(v) && v >= 0 && v <= 1000000000) ? Math.floor(v) : 0
    }
    function _textValue(value) {
        return typeof value === "string" ? value : ""
    }

    function _setFontError(message, fallback) {
        root._fontErrorMessage = typeof message === "string" && message.length > 0
            ? message : fallback
    }

    Component.onCompleted: {
        if (appBridge) {
            appBridge.loadFonts()
        }
    }

    SettingSectionHeader {
        text: qsTr("外观")
    }

    SettingCard {
        Layout.fillWidth: true
        title: qsTr("主题模式")
        icon.name: "ic_fluent_dark_theme_20_regular"

        ComboBox {
            Accessible.name: qsTr("主题模式")
            id: themeComboBox
            model: [qsTr("亮色"), qsTr("暗色"), qsTr("跟随系统")]
            currentIndex: {
                var themeName = Theme.getTheme()
                if (themeName === "Light") return 0
                if (themeName === "Dark") return 1
                if (themeName === "Auto") return 2
                return 0
            }
            onCurrentIndexChanged: {
                var modes = ["Light", "Dark", "Auto"]
                if (currentIndex < 0 || currentIndex >= modes.length)
                    return
                var selected = modes[currentIndex]
                if (Theme.getTheme() !== selected) {
                    Theme.setTheme(selected)
                }
            }
        }
    }

    // ADR-803：减少动态效果——此前 Utils.reducedMotion 是死代码
    // （从未赋值、无设置项），前庭敏感用户无路可关动画。开关经
    // Theme 落盘 ui.reduced_motion 并同步 Utils，全仓 duration
    // 经 animationDuration 路由，开启即全部归零（加载指示的
    // 不确定态循环除外，见 ADR-803）。
    SettingCard {
        Layout.fillWidth: true
        title: qsTr("减少动态效果")
        icon.name: "ic_fluent_accessibility_20_regular"

        Switch {
            Accessible.name: qsTr("减少动态效果")
            checked: Utils.reducedMotion
            onCheckedChanged: {
                // 等值守卫同 TypingSection：绑定回写与信号同步
                // 形成反馈环时只在确有不一致时写回。
                if (checked !== Utils.reducedMotion)
                    Theme.setReducedMotion(checked)
            }
        }
    }

    // ADR-815：界面文字大小（WCAG 1.4.4）——此前字阶固定、
    // 界面文字放大只能靠 OS 显示缩放。档位经 Theme 落盘
    // ui.text_scale 并同步 Utils.textScale，typography 字阶
    // 全仓绑定随之缩放；跟打字号有自己的 Ctrl+加/减，不受
    // 此档位影响。
    SettingCard {
        Layout.fillWidth: true
        title: qsTr("界面文字大小")
        icon.name: "ic_fluent_text_font_size_20_regular"

        ComboBox {
            Accessible.name: qsTr("界面文字大小")
            id: textScaleComboBox
            model: ["100%", "125%", "150%", "200%"]
            currentIndex: {
                var steps = [1.0, 1.25, 1.5, 2.0]
                var idx = steps.indexOf(Utils.textScale)
                return idx >= 0 ? idx : 0
            }
            onCurrentIndexChanged: {
                var steps = [1.0, 1.25, 1.5, 2.0]
                if (currentIndex < 0 || currentIndex >= steps.length)
                    return
                if (Utils.textScale !== steps[currentIndex])
                    Theme.setTextScale(steps[currentIndex])
            }
        }
    }

    SettingCard {
        Layout.fillWidth: true
        title: qsTr("阅读字体")
        icon.name: "ic_fluent_text_font_20_regular"

        RowLayout {
            spacing: 8

            Text {
                id: currentFontLabel
                text: {
                    if (_selectedFontIndex >= 0 && _selectedFontIndex < readerFontModel.count) {
                        var item = readerFontModel.get(_selectedFontIndex);
                        return item ? item.label : qsTr("未选择");
                    }
                    return qsTr("未选择");
                }
                typography: Typography.Body
                elide: Text.ElideRight
                Layout.fillWidth: true
                Layout.minimumWidth: 0  // ADR-818：长字体名省略而非撑宽
                color: Theme.currentTheme.colors.textColor
            }

            Button {
                text: qsTr("管理")
                onClicked: fontManagerDialog.open()
            }
        }

        Connections {
            target: appBridge

            function onFontsLoaded(fonts) {
                // ADR-725：先清洗后写模型，null 元素/非数组不再
                // 清空旧模型后裸崩；isBundled 只认真 bool。
                var cleaned = _cleanEntries(fonts, 500);
                // ADR-630：成功回包清失败文案。
                root._fontErrorMessage = ""
                readerFontModel.clear();
                var currentPath = appBridge ? _textValue(appBridge.readerFontPath) : "";
                var idx = -1;
                for (var i = 0; i < cleaned.length; i++) {
                    var f = cleaned[i];
                    var name = _textValue(f.name);
                    var filePath = _textValue(f.filePath);
                    var bundled = f.isBundled === true;
                    readerFontModel.append({
                        label: name + (bundled ? qsTr(" (内置)") : ""),
                        name: name,
                        filePath: filePath,
                        isBundled: bundled
                    });
                    if (filePath === currentPath) {
                        idx = readerFontModel.count - 1;
                    }
                }
                _selectedFontIndex = idx;
                if (idx < 0 && readerFontModel.count > 0 && currentPath === "") {
                    _selectedFontIndex = 0;
                    if (appBridge) {
                        appBridge.setReaderFontPath(readerFontModel.get(0).filePath);
                    }
                }
            }

            function onFontsLoadFailed(message) {
                // ADR-630：加载失败进错误行，旧模型保留不清空；
                // 文案为空时兜底，防错误行整行收起又与空态同貌。
                root._setFontError(message, qsTr("字体加载失败"))
            }

            function onFontAdded(success, message) {
                // loadFonts() is already triggered by FontAdapter on success
                // ADR-630：添加失败文案进错误行（此前空实现静默丢弃）；
                // 成功清文案，随后同步 loadFonts 回包再定最终状态。
                if (success === true)
                    root._fontErrorMessage = ""
                else
                    root._setFontError(message, qsTr("字体添加失败"))
            }

            function onFontRemoved(success, message) {
                // loadFonts() is already triggered by FontAdapter on success
                // ADR-630：删除失败同上，文案进错误行不再丢弃。
                if (success === true)
                    root._fontErrorMessage = ""
                else
                    root._setFontError(message, qsTr("字体删除失败"))
                // ADR-451（R4 第三遍，I13）：删除回包两路清对话框级进行中
                // 标志 + 焦点回列表（失败时按钮恢复可用）。
                fontManagerDialog.notifyFontRemoved()
            }
        }
    }

    // ADR-630：字体失败反馈——错误行在卡下整行宽（SettingCard 内容
    // 区是右侧 RowLayout，塞卡内会挤压控件）；无错误整行收起不占位
    // （ADR-471 同款）。R2 例外：错误行动项，文案本身就是反馈。
    Text {
        objectName: "fontErrorText"
        Layout.fillWidth: true
        visible: root._fontErrorMessage.length > 0
        announceOnChange: true
        announcePriority: Accessible.Assertive
        text: root._fontErrorMessage
        typography: Typography.Caption
        color: Theme.currentTheme.colors.systemCriticalColor
        wrapMode: Text.Wrap
    }

    FontManagerDialog {
        id: fontManagerDialog
        fontModel: readerFontModel
        selectedFontIndex: _selectedFontIndex
        fontErrorMessage: root._fontErrorMessage
        onFontSelected: function(index, filePath) {
            if (typeof index !== "number" || !Number.isInteger(index)
                    || index < 0 || index >= readerFontModel.count
                    || typeof filePath !== "string")
                return
            _selectedFontIndex = index
            if (appBridge) appBridge.setReaderFontPath(filePath)
        }
    }
}
