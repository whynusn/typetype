// qml/LowerPane.qml
import QtQuick 2.15
import QtQuick.Controls 2.15 as QQC
import RinUI as Rin
import "../helpers/CodePointText.js" as CodePointText

QQC.Pane {
    id: root
    property alias text: textArea.text
    property alias fontSize: textArea.font.pixelSize
    property alias fontFamily: textArea.font.family

    // 记录上一次的文本长度，用于计算增量
    property string lastText: ""
    property bool isSpecialPlatform: appBridge ? appBridge.isSpecialPlatform : false
    // 程序化设置文本时为 true，抑制 onTextChanged 中的统计逻辑
    property bool suppressTextChanged: false
    property string lastPreeditText: ""
    // 预编辑退格可能同时触发 Keys.onPressed 与 onTextChanged，用于避免重复统计退格。
    property bool preeditBackspaceCountedOnPressed: false

    // 信号：通知 Bridge 焦点变化
    signal lowerPaneFocusChanged(bool hasFocus)

    // 把键盘焦点交回输入区。
    //
    // 为什么要显式做：从别的页面切回跟打页时，焦点仍停在导航项上，而
    // F2/F3/F4 这类快捷键挂在页面的 Keys.onPressed 上——焦点不在本页子树里，
    // 事件就到不了，用户看到的是"快捷键失灵"（必须先在输入区点一下才有效）。
    // 场景验收实测：切回后不点输入区直接按 F3，重打不生效。
    function focusInput() {
        if (!textArea.readOnly && textArea.enabled) textArea.forceActiveFocus()
    }

    background: Rectangle {
        color: Rin.Theme.currentTheme ? Rin.Theme.currentTheme.colors.cardColor : Rin.Utils.fallbackSurfaceColor
        border.color: Rin.Theme.currentTheme ? Rin.Theme.currentTheme.colors.dividerBorderColor : Rin.Utils.fallbackSecondaryTextColor
        border.width: 1
        radius: Rin.Utils.radiusSmall
    }

    QQC.ScrollView {
        id: scrollView
        anchors.fill: parent
        clip: true // 确保文字不超出 Pane 的边界

        // 在 Qt 6 中，ScrollBar 应该附加给 ScrollView
        QQC.ScrollBar.horizontal: QQC.ScrollBar {
            policy: QQC.ScrollBar.AlwaysOff
        }

        QQC.ScrollBar.vertical: QQC.ScrollBar {
            policy: QQC.ScrollBar.AsNeeded
        }

        QQC.TextArea {
            Accessible.name: qsTr("下栏打字输入")
            id: textArea
            // 命名关键交互节点：自动化验收（tools/ui_probe）靠 objectName 稳定
            // 指认输入区——本项目 QML 习惯不设 objectName，靠类型/位置定位在
            // 打完锁定等状态切换后会失配（readOnly 一变角色就变了）。
            objectName: "typingInput"
            wrapMode: TextEdit.Wrap
            font.pixelSize: 14
            verticalAlignment: TextInput.AlignTop // 文字靠上
            width: scrollView.width // 宽度绑定到 scrollView，保证换行正确
            color: Rin.Theme.currentTheme ? Rin.Theme.currentTheme.colors.textColor : Rin.Utils.fallbackTextColor
            background: Rectangle {
                color: "transparent"
            }

            // AI 流式生成期间也锁定输入：chunk 会持续覆盖 UpperPane，
            // 此时打字既对着旧文档计分、又会在生成完成时被静默清空。
            readOnly: appBridge ? (appBridge.textReadOnly || appBridge.aiTextLoading) : true

            onReadOnlyChanged: {
                if (!readOnly) {
                    root.lastText = text;
                    root.lastPreeditText = "";
                }
            }

            // Linux/Wayland 回退路径下 QML 可能收不到 Keys.onPressed。
            // 预编辑串缩短表示用户在输入法候选/拼音中按了 Backspace：只计退格，不计回改。
            // 已提交正文删除由 growLength < 0 处理：只计回改，不计退格。
            function isPreeditBackspace(preedit, growLength) {
                if (root.isSpecialPlatform || growLength !== 0)
                    return false;
                if (root.lastPreeditText.length === 0)
                    return false;
                if (preedit.length >= root.lastPreeditText.length)
                    return false;
                return root.lastPreeditText.indexOf(preedit) === 0;
            }

            function estimatedKeyCount(preedit, growLength) {
                if (root.isSpecialPlatform)
                    return 0;
                if (isPreeditBackspace(preedit, growLength))
                    return 1;
                if (preedit.length > 0) {
                    if (root.lastPreeditText.length === 0)
                        return preedit.length;
                    if (preedit.indexOf(root.lastPreeditText) === 0)
                        return preedit.length - root.lastPreeditText.length;
                    if (preedit !== root.lastPreeditText)
                        return 1;
                    return 0;
                }
                if (growLength > 0)
                    return 1;
                if (growLength < 0)
                    return 1;
                return 0;
            }

            Keys.onPressed: function(event) {
                // ADR-830：翻页/首末键归打字区所有——空文本
                // 时 TextArea 不接受这四键，事件冒泡到左栏/
                // 页面滚动面会让打字视图跳走（探针实证
                // contentY 10→388）。光标本就钉在文末
                // （中段编辑被还原逻辑拉回），吞键无功能损失。
                if (event.key === Qt.Key_PageUp
                        || event.key === Qt.Key_PageDown
                        || event.key === Qt.Key_Home
                        || event.key === Qt.Key_End) {
                    event.accepted = true;
                    return;
                }
                // ADR-838：Enter 暂停只认无修饰、Ctrl 组合须恰为
                // Ctrl/Meta 单独（口径见 TypingShortcuts.handleKeyPress）。
                if ((event.modifiers === Qt.NoModifier
                        || event.modifiers === Qt.KeypadModifier)
                        && (event.key === Qt.Key_Return || event.key === Qt.Key_Enter)) {
                    event.accepted = true;
                    if (appBridge)
                        appBridge.toggleTypingPause();
                    return;
                }
                if (event.key === Qt.Key_Backspace && appBridge && !appBridge.isSpecialPlatform && preeditText.length > 0) {
                    appBridge.accumulateBackspace();
                    root.preeditBackspaceCountedOnPressed = true;
                }
                // Ctrl+R/O/U/P 由 TypingPage 的 Shortcut（WindowShortcut）接管，此处只保留
                // 未被 Shortcut 声明的 V/L；同名分支会被 shortcut-override 遮蔽成死代码。
                var shortcutPressed = event.modifiers === Qt.ControlModifier
                    || event.modifiers === Qt.MetaModifier;
                if (shortcutPressed) {
                    if (event.key === Qt.Key_V) {
                        event.accepted = true;
                        if (appBridge)
                            appBridge.loadTextFromClipboard();
                    } else if (event.key === Qt.Key_L) {
                        event.accepted = true;
                        if (appBridge)
                            appBridge.requestShuffle();
                    }
                }
            }

            onActiveFocusChanged: {
                root.lowerPaneFocusChanged(activeFocus);
            }

            onCursorPositionChanged: {
                //console.log("cursorPosition =", cursorPosition);
                if (appBridge) {
                    appBridge.setCursorPos(cursorPosition);
                }
            }

            // ==========================================
            // 监听“正在输入的拼音/预编辑内容”
            // ==========================================
            /*
            onPreeditTextChanged: {
                // 这个参数就是输入法浮窗里显示的拼音（比如 "hao" 或 "hao ma"）
                //console.log("预编辑内容变化:", preeditText);
                if (preeditText === "") {
                    //console.log("这是空, 说明此时可能有上屏行为");
                }

                if (appBridge) {
                    // 你可以把拼音传给后端，做一些实时反馈（比如高亮匹配项）
                    //appBridge.handlePinyin(preeditText);
                }
            }
            */

            // ==========================================
            // 捕获上屏字符
            // ==========================================
            onTextChanged: {
                // 程序化设置文本时只更新 lastText，不触发统计逻辑
                var currentText = text;
                if (root.suppressTextChanged) {
                    root.lastText = currentText;
                    root.lastPreeditText = preeditText;
                    return;
                }

                // The backend scores a sequential suffix only. A middle-cursor edit
                // cannot be represented safely by that state machine, so restore the
                // previous text instead of submitting the whole tail as new input.
                if (textArea.cursorPosition < currentText.length) {
                    root.suppressTextChanged = true;
                    textArea.text = root.lastText;
                    root.suppressTextChanged = false;
                    textArea.cursorPosition = textArea.length;
                    return;
                }

                // 注意：这里需要处理"用户删字"的情况
                var startPos = textArea.cursorPosition;
                var growLength = currentText.length - root.lastText.length;
                if (growLength > 0)
                    startPos -= growLength;
                var committedText = currentText.substring(startPos);
                // ADR-687：等长替换（选中末尾错字改打）growLength=0，
                // 旧门控 if (growLength) 永不通知后端——下 pane 全对
                // 后端仍记错字且不完成。按公共前缀 diff 取替换尾段
                // 上报，growLength 仍为 0（后端按尾段位置回算）。
                var isEqualReplace = false;
                if (growLength === 0 && currentText !== root.lastText) {
                    // ADR-690：公共前缀不落在代理对中间——两星平面字
                    // 共享高代理时码元 diff 尾段是孤立低代理。
                    var prefix = CodePointText.commonPrefixUnits(
                        currentText, root.lastText);
                    committedText = currentText.substring(prefix);
                    isEqualReplace = committedText.length > 0;
                }

                if (appBridge) {
                    //==============================================
                    // 处理按键事件
                    //==============================================
                    if (preeditText === '' && currentText === '') {
                        if (qmlDebug)
                            console.debug("typing.lowerPane.startStatus=false reason=empty_input");
                        appBridge.handleStartStatus(false);
                    } else if (!appBridge.isStart() && !appBridge.isReadOnly()) {
                        if (qmlDebug)
                            console.debug("typing.lowerPane.startStatus=true source=textChanged");
                        appBridge.handleStartStatus(true);
                        if (root.isSpecialPlatform) {
                            appBridge.handlePressed(); // 第一下按键别忘了统计, 后续按键由全局监听器统计
                        }
                    }

                    //console.log("平台特殊性已暴露到qml中：" + root.isSpecialPlatform);
                    if (!root.isSpecialPlatform) {
                        var keyCount = estimatedKeyCount(preeditText, growLength);
                        var preeditBackspace = isPreeditBackspace(preeditText, growLength);
                        if (keyCount > 0) {
                            for (var i = 0; i < keyCount; i++)
                                appBridge.handlePressed();
                        }
                        if (preeditBackspace && !root.preeditBackspaceCountedOnPressed) {
                            appBridge.accumulateBackspace();
                        }
                    }
                    //==============================================

                    //==============================================
                    // 处理字符增删事件
                    //==============================================
                    if (growLength || isEqualReplace) {
                        appBridge.handleCommittedText(committedText, growLength);
                        if (growLength < 0) {
                            appBridge.accumulateCorrection();
                        }
                    }
                    //==============================================
                }

                root.lastText = currentText;
                root.lastPreeditText = preeditText;
                root.preeditBackspaceCountedOnPressed = false;
            }
        }
    }

    Rin.FocusIndicator {
        control: textArea
    }
}
