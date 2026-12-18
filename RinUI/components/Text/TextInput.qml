import QtQuick 2.15
import Qt5Compat.GraphicalEffects
import QtQuick.Controls.Basic 2.15
import "../../themes"
import "../../components"


TextInput {
    id: root
    property int typography: Typography.Body
    selectByMouse: true

    color: Theme.currentTheme.colors.textColor
    selectionColor: Theme.currentTheme.colors.primaryColor

    // Menu
    TextInputMenu {
        id: contextMenu
    }

    // ADR-840：编辑菜单键盘打开（Shift+F10 / Menu 键，
    // 与 TextField 同口径；SpinBox 内层文本走此路）。
    Keys.onPressed: function(event) {
        if ((event.key === Qt.Key_Menu
                && (event.modifiers === Qt.NoModifier
                    || event.modifiers === Qt.KeypadModifier))
            || (event.key === Qt.Key_F10
                && event.modifiers === Qt.ShiftModifier)) {
            event.accepted = true
            if (!event.isAutoRepeat)
                contextMenu.popupAtCursor()
        }
    }

    MouseArea {
        anchors.fill: parent
        // ADR-840：z 抬到文本本体之上（同 TextField），
        // 此前 SpinBox 内层右键打不开编辑菜单；只接
        // 右键，左键点选不受影响，坐标父项相对。
        z: 1
        acceptedButtons: Qt.RightButton
        // ADR-840：右键不继续传播——此前 propagate +
        // accepted=false 让同一按压被当作弹窗外按压，
        // 菜单刚打开就关（与 TextField/TextArea 同口径）。
        propagateComposedEvents: false
        onPressed: (mouse) => {
            if (mouse.button === Qt.RightButton)
                contextMenu.popup(mouse.x, mouse.y)
            mouse.accepted = true
        }

        // 鼠标
        cursorShape: Qt.IBeamCursor
    }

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
}
