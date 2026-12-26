// TypingShortcuts.qml — 跟打页键盘快捷键子系统（Phase 4-part3）
// 从 TypingPage.qml 抽出：WindowShortcut 块 + Keys 按键分发函数整体迁入，
// 行为逐字保留。组件不直接碰 appBridge / typingPage 函数 / toolLine，
// 一律发信号，由 TypingPage 接信号后转发（与 SliceStatusBar 等 typing
// 组件不直引 appBridge 的惯例一致）。
//
// 焦点链路注意：Keys 事件从输入区沿祖先链冒泡到 TypingPage 根，
// 不会横向到达兄弟组件；因此 TypingPage 根仍保留一行 Keys.onPressed
// 分发（调用本组件的 handleKeyPress），Shortcut（WindowShortcut 上下文）
// 则不依赖焦点，放在本组件内即可生效。
import QtQuick 2.15

Item {
    id: root

    // 由 TypingPage 传入 typingPage.active：页面非活跃时窗口级快捷键不触发
    property bool active: false

    // 窗口级快捷键请求（调用方转发给 trigger* / toolLine / appBridge）
    signal randomRequested
    signal prevSegmentRequested
    signal nextSegmentRequested
    signal sendTextRequested
    signal aiTextRequested

    // 按键分发请求（调用方转发给 appBridge / 页面函数 / 字体配置）
    signal pauseToggled
    signal zoomInRequested
    signal zoomOutRequested
    signal sliceConfigRequested
    signal retypeRequested
    signal shuffleRequested
    signal clipboardLoadRequested

    // 由 TypingPage 的 Keys.onPressed 调用：保留原 handleKeyPressEvent 的
    // 全部分支与守卫，只把动作换成信号。
    function handleKeyPress(event) {
        // ADR-838：修饰键口径与 ADR-832/835 对齐——Enter/F2/F3/F4
        // 只认无修饰（此前 Alt+F4 乱序而不是关窗、Shift+F3 重打、
        // Ctrl+Enter 暂停，探针实证）；Ctrl 组合须恰为 Ctrl 或
        // Meta 单独（此前 Ctrl+Shift+V 粘贴纯文本惯例组合被当
        // 剪贴板载文、Ctrl+Alt+V 同样误触）。缩放键例外放行
        // Shift：+ 号本身在多数布局要 Shift 才能打出。
        var plain = event.modifiers === Qt.NoModifier
            || event.modifiers === Qt.KeypadModifier;
        var shortcutPressed = event.modifiers === Qt.ControlModifier
            || event.modifiers === Qt.MetaModifier;
        var zoomPressed = shortcutPressed
            || event.modifiers === (Qt.ControlModifier | Qt.ShiftModifier)
            || event.modifiers === (Qt.MetaModifier | Qt.ShiftModifier);

        // --- Enter 暂停 / 继续 ---
        if (plain && (event.key === Qt.Key_Return || event.key === Qt.Key_Enter)) {
            root.pauseToggled();
            event.accepted = true;
            return;
        }

        // 检测是否按下了平台快捷键修饰键（Windows/Linux: Ctrl, macOS: Command）
        if (zoomPressed) {
            if (event.key === Qt.Key_Plus || event.key === Qt.Key_Equal) {
                // 放大
                root.zoomInRequested();
                event.accepted = true;
            } else if (event.key === Qt.Key_Minus) {
                // 缩小
                root.zoomOutRequested();
                event.accepted = true;
            }
        }

        // --- F2 按键响应（载文设置）---
        if (plain && event.key === Qt.Key_F2) {
            root.sliceConfigRequested();
            event.accepted = true;
        }

        // --- F3 按键响应 ---
        if (plain && event.key === Qt.Key_F3) {
            root.retypeRequested();
            event.accepted = true;
        }

        // --- F4 按键响应 ---
        if (plain && event.key === Qt.Key_F4) {
            root.shuffleRequested();
            event.accepted = true;
        }

        // --- Ctrl+L 乱序 ---
        if (shortcutPressed && event.key === Qt.Key_L) {
            root.shuffleRequested();
            event.accepted = true;
        }

        // --- Ctrl+V 剪贴板载文 ---
        if (shortcutPressed && event.key === Qt.Key_V) {
            root.clipboardLoadRequested();
            event.accepted = true;
        }

        // 注意：Ctrl+R/O/U/D/P/E 由下方 Shortcut（WindowShortcut 上下文）统一接管，
        // shortcut-override 优先于 item 按键分发，此处不要再写同名分支（会成死代码并漂移）。
    }

    Shortcut {
        sequence: "Ctrl+R"
        context: Qt.WindowShortcut
        enabled: root.active
        onActivated: root.randomRequested()
    }

    Shortcut {
        sequence: "Meta+R"
        context: Qt.WindowShortcut
        enabled: root.active
        onActivated: root.randomRequested()
    }

    Shortcut {
        sequence: "Ctrl+O"
        context: Qt.WindowShortcut
        enabled: root.active
        onActivated: root.prevSegmentRequested()
    }

    Shortcut {
        sequence: "Meta+O"
        context: Qt.WindowShortcut
        enabled: root.active
        onActivated: root.prevSegmentRequested()
    }

    Shortcut {
        sequence: "Ctrl+D"
        context: Qt.WindowShortcut
        enabled: root.active
        onActivated: root.sendTextRequested()
    }

    Shortcut {
        sequence: "Ctrl+U"
        context: Qt.WindowShortcut
        enabled: root.active
        onActivated: root.prevSegmentRequested()
    }

    Shortcut {
        sequence: "Meta+U"
        context: Qt.WindowShortcut
        enabled: root.active
        onActivated: root.prevSegmentRequested()
    }

    Shortcut {
        sequence: "Ctrl+P"
        context: Qt.WindowShortcut
        enabled: root.active
        onActivated: root.nextSegmentRequested()
    }

    Shortcut {
        sequence: "Meta+P"
        context: Qt.WindowShortcut
        enabled: root.active
        onActivated: root.nextSegmentRequested()
    }

    Shortcut {
        sequence: "Ctrl+E"
        context: Qt.WindowShortcut
        enabled: root.active
        onActivated: root.aiTextRequested()
    }

    Shortcut {
        sequence: "Meta+E"
        context: Qt.WindowShortcut
        enabled: root.active
        onActivated: root.aiTextRequested()
    }
}
