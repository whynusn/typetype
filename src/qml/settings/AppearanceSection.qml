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
    spacing: 4

    ListModel {
        id: readerFontModel
    }

    property int _selectedFontIndex: -1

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
                var selected = modes[currentIndex]
                if (Theme.getTheme() !== selected) {
                    Theme.setTheme(selected)
                }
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
                readerFontModel.clear();
                var currentPath = appBridge ? appBridge.readerFontPath : "";
                var idx = -1;
                for (var i = 0; i < fonts.length; i++) {
                    var f = fonts[i];
                    readerFontModel.append({
                        label: f.name + (f.isBundled ? qsTr(" (内置)") : ""),
                        name: f.name,
                        filePath: f.filePath,
                        isBundled: f.isBundled
                    });
                    if (f.filePath === currentPath) {
                        idx = i;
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

            function onFontAdded(success, message) {
                // loadFonts() is already triggered by FontAdapter on success
            }

            function onFontRemoved(success, message) {
                // loadFonts() is already triggered by FontAdapter on success
                // ADR-451（R4 第三遍，I13）：删除回包两路清对话框级进行中
                // 标志 + 焦点回列表（失败时按钮恢复可用）。
                fontManagerDialog.notifyFontRemoved()
            }
        }
    }

    FontManagerDialog {
        id: fontManagerDialog
        fontModel: readerFontModel
        selectedFontIndex: _selectedFontIndex
        onFontSelected: function(index, filePath) {
            _selectedFontIndex = index
            if (appBridge) appBridge.setReaderFontPath(filePath)
        }
    }
}
