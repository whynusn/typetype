import QtQuick 2.15
import QtQuick.Controls 2.15
import "../../themes"
import "../../components"


// Menu
Menu {
    id: contextMenu
    position: -1

    property var target: parent

    // ADR-840：关菜单后焦点归还输入框（Esc/Tab 移焦
    // 基准），选区与光标不动。
    returnFocusItem: target

    // ADR-840：键盘打开（Shift+F10 / Menu 键）落在
    // 光标下方并聚焦首个可用项；popup 坐标是父项
    // （输入框）相对坐标，cursorRectangle 同系。
    function popupAtCursor() {
        contextMenu.focusFirstItemOnOpen = true
        var rect = target && target.cursorRectangle
            ? target.cursorRectangle : null
        if (rect)
            contextMenu.popup(rect.x, rect.y + rect.height)
        else
            contextMenu.popup()
    }

    onAboutToShow: {
        if (target) target.forceActiveFocus()
    }

    function canEdit() {
        if (target === null || target === undefined) return false
        if (target.editable !== undefined) return target.editable
        if (target.readOnly !== undefined) return !target.readOnly
        return true
    }

    Action {
        icon.name: "ic_fluent_cut_20_regular"
        text: qsTr("Cut")
        shortcut: "Ctrl+X"
        enabled: target && target.selectedText && target.selectedText.length > 0 && canEdit()
        onTriggered: {
            if (!target || !target.selectedText || target.selectedText.length === 0) return
            target.forceActiveFocus()
            target.cut()
        }
    }
    Action {
        icon.name: "ic_fluent_copy_20_regular"
        text: qsTr("Copy")
        shortcut: "Ctrl+C"
        enabled: target && target.selectedText && target.selectedText.length > 0
        onTriggered: {
            if (!target || !target.selectedText || target.selectedText.length === 0) return
            target.forceActiveFocus()
            target.copy()
        }
    }
    Action {
        icon.name: "ic_fluent_clipboard_paste_20_regular"
        text: qsTr("Paste")
        shortcut: "Ctrl+V"
        enabled: canEdit()
        onTriggered: {
            if (!target) return
            target.forceActiveFocus()
            target.paste()
        }
    }
    Action {
        icon.name: " "
        text: qsTr("Select All")
        shortcut: "Ctrl+A"
        onTriggered: {
            if (!target) return
            target.forceActiveFocus()
            target.selectAll()
        }
    }
}
