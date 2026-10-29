import QtQuick 2.15
import QtQuick.Controls 2.15 as QQC
import QtQuick.Layouts 1.15
import RinUI
import "../typing"
import "../components"

Item {
    id: typingPage
    property bool active: false  // 由 NavigationView 注入
    property string sliceStatusText: ""
    property string sliceCriteriaText: ""
    property string currentZitiHint: ""
    property string loadErrorMessage: ""
    readonly property int historyMaxRows: 200

    //=====================================
    // 函数
    //=====================================

    function handleRetypeRequest() {
        lowerPane.suppressTextChanged = true;
        lowerPane.text = "";
        lowerPane.suppressTextChanged = false;
        if (appBridge)
            appBridge.handleLoadedText(upperPane.textDocument, upperPane.text);
        Qt.callLater(function() {
            lowerPane.lastText = lowerPane.text;
        });
    }

    // 赋新文本前先把光标归 0：旧文长光标靠后、新文更短时，
    // 赋值瞬间 cursorPosition 越界（QTextCursor::setPosition 越界警告）。
    function _setUpperTextSafe(plainText) {
        upperPane.setCursorAndScroll(0, false);
        upperPane.text = plainText;
    }

    function applyLoadedText(plainText) {
        typingPage.loadErrorMessage = "";
        lowerPane.suppressTextChanged = true;
        lowerPane.text = "";
        lowerPane.suppressTextChanged = false;
        _setUpperTextSafe(plainText);
        appBridge.handleLoadedText(upperPane.textDocument, plainText);
        upperPane.setCursorAndScroll(0, true);
        // handleLoadedText 完成后，延迟到当前事件循环末尾再同步 lastText。
        // 这样可以捕获所有异步 onTextChanged 事件（如 IME preedit 清除），
        // 确保 lastText 始终与 lowerPane.text 一致。
        Qt.callLater(function() {
            lowerPane.lastText = lowerPane.text;
        });
    }

    function syncSliceStatus() {
        typingPage.sliceStatusText = appBridge ? appBridge.getSliceStatus() : "";
    }

    function syncSliceCriteria() {
        typingPage.sliceCriteriaText = appBridge ? appBridge.getSliceCriteria() : "";
    }

    function openSliceConfig() {
        if (Window.window && Window.window.navigationView) {
            var nav = Window.window.navigationView
            // NavigationView 按 URL 缓存页面实例，重复 push 不重新应用 properties；
            // 先直接写回 initialSource，让缓存的 hub 实例切到 custom 页签
            var instances = nav.pageInstances
            var keys = Object.keys(instances)
            for (var i = 0; i < keys.length; i++) {
                var instance = instances[keys[i]]
                if (instance && instance.objectName === "TextLoadHubPage") {
                    instance.initialSource = "custom"
                    break
                }
            }
            // 与 Main.qml navigationItems 解析到同一绝对 URL（src/qml/pages/TextLoadHubPage.qml），共用单实例缓存
            nav.push(Qt.resolvedUrl("TextLoadHubPage.qml"), { initialSource: "custom" });
        }
    }

    function refreshZitiHint() {
        if (!appBridge || !appBridge.zitiEnabled) {
            typingPage.currentZitiHint = "";
            return;
        }
        var pos = appBridge.getCursorPos();
        var ch = pos >= 0 && pos < upperPane.text.length ? upperPane.text.charAt(pos) : "";
        typingPage.currentZitiHint = ch ? appBridge.getZitiHint(ch) : "";
    }

    function sliceStatusPrimaryText() {
        var parts = typingPage.sliceStatusText.split("  |  ");
        return parts.length > 0 ? parts[0] : "";
    }

    function sliceStatusSecondaryText() {
        var parts = typingPage.sliceStatusText.split("  |  ");
        return parts.length > 1 ? parts[1] : "";
    }

    function triggerRandomWenlaiText() {
        if (appBridge && appBridge.wenlaiLoading)
            return;
        if (appBridge)
            appBridge.loadRandomWenlaiText();
    }

    function triggerPrevSegment() {
        if (appBridge && appBridge.wenlaiLoading)
            return;
        if (appBridge) {
            if (appBridge.isWenlaiActive && !appBridge.sliceMode) {
                appBridge.loadPrevWenlaiSegment();
            } else {
                appBridge.loadPrevSlice();
            }
        }
    }

    function triggerNextSegment() {
        if (appBridge && appBridge.wenlaiLoading)
            return;
        if (appBridge) {
            if (appBridge.isWenlaiActive && !appBridge.sliceMode) {
                appBridge.loadNextWenlaiSegment();
            } else {
                appBridge.loadNextSlice();
            }
        }
    }

    //======================================

    // 监听键盘按键
    focus: true

    // 字体加载与配置（阅读/跟打专用）：见 TypingFontConfig.qml。
    // 共享字号 / 字体族 / 行高一律经 typingFontConfig 访问。
    TypingFontConfig {
        id: typingFontConfig
        readerFontPath: appBridge ? appBridge.readerFontPath : ""
    }

    // 通知子系统（见 TypingNotifier.qml）：Connections 里不得直接写
    // Window.window（Connections 不是 Item，附加属性无从解析，每次信号
    // 分发报一次警告）；一律调本组件的 Item 作用域函数。
    TypingNotifier {
        id: typingNotifier
    }

    // 发文格式构建（见 TypingShareFormatter.qml）：纯函数组件，不碰
    // appBridge，输入由调用方以参数传入。
    TypingShareFormatter {
        id: typingShareFormatter
    }

    // 载文结果必须始终处理，不守卫 active——否则异步载文完成时若页面恰好非活跃
    // （如窗口管理器短暂失焦），textLoaded 信号被静默丢弃，readOnly 卡在 true。
    // 用 Item 包裹 Connections，避免 Qt 在页面层级误报 Window.window 警告
    Item {
        Connections {
            target: appBridge

            function onTextLoaded(text, textId, sourceLabel) {
                applyLoadedText(text)
                typingPage.refreshZitiHint()
                if (appBridge && textId > 0) appBridge.setTextId(textId)
                if (appBridge && sourceLabel) appBridge.setTextTitle(sourceLabel)
            }

            function onTextLoadFailed(message) {
                typingPage.loadErrorMessage = message
                if (appBridge) appBridge.handleTextLoadFailed()
                typingNotifier.notifyError(qsTr("载文失败"), message)
            }

            function onWenlaiLoadFailed(message) {
                typingPage.loadErrorMessage = message
                if (appBridge) appBridge.handleTextLoadFailed()
                typingNotifier.notifyError(qsTr("晴发文加载失败"), message)
            }

            function onAiTextPartial(text) {
                if (appBridge && appBridge.aiTextLoading)
                    _setUpperTextSafe(text)
            }
            function onAiTextFailed(message) {
                typingPage.loadErrorMessage = message
                if (appBridge) appBridge.handleTextLoadFailed()
                typingNotifier.notifyError(qsTr("AI 文本生成失败"), message)
            }

            function onLocalArticleSegmentLoadFailed(message) {
                typingPage.loadErrorMessage = message
                if (appBridge) appBridge.handleTextLoadFailed()
                typingNotifier.notifyError(qsTr("本地文章加载失败"), message)
            }
        }
    }

    // 光标/字体状态变化需要守卫，防止页面切换后旧事件干扰
    Connections {
        target: appBridge
        enabled: typingPage.active

        function onCursorPosChanged(newPos) {
            typingPage.refreshZitiHint();
        }

        function onZitiStateChanged() {
            typingPage.refreshZitiHint();
        }
    }

    // typingEnded/historyRecordUpdated 来自后台定时器，需要守卫防止旧实例重复弹窗
    Connections {
        target: appBridge
        enabled: typingPage.active

        function onHistoryRecordUpdated(newRecord) {
            // 确保 segmentNo 键始终存在，避免 TableModel role 警告
            if (newRecord.segmentNo === undefined) {
                newRecord.segmentNo = "";
            }
            historyArea.tableModel.insertRow(0, newRecord);
            while (historyArea.tableModel.rows.length > typingPage.historyMaxRows) {
                historyArea.tableModel.removeRow(historyArea.tableModel.rows.length - 1);
            }
        }

        function onTypingEnded() {
            if (appBridge && appBridge.sliceMode) {
                appBridge.collectSliceResult();
                var result = appBridge.checkSliceResult();
                if (result === "fail") {
                    // 基础指标未达标：降击 + 重打
                    lowerPane.suppressTextChanged = true;
                    lowerPane.text = "";
                    lowerPane.suppressTextChanged = false;
                    upperPane.setCursorAndScroll(0, false);
                    upperPane.text = "";
                    appBridge.handleSliceRetype();
                } else if (result === "pass") {
                    // 基础指标达标，但连达标次数未满：重打，不降击
                    lowerPane.suppressTextChanged = true;
                    lowerPane.text = "";
                    lowerPane.suppressTextChanged = false;
                    upperPane.setCursorAndScroll(0, false);
                    upperPane.text = "";
                    appBridge.handleSliceRetypeNoDecrease();
                } else {
                    // advance：连达标次数已满，推进下一段
                    if (appBridge.getOnFailAction() !== "none") {
                        lowerPane.suppressTextChanged = true;
                        lowerPane.text = "";
                        lowerPane.suppressTextChanged = false;
                        upperPane.setCursorAndScroll(0, false);
                        upperPane.text = "";
                        appBridge.loadNextSlice();
                    } else {
                        lowerPane.suppressTextChanged = true;
                        lowerPane.text = "";
                        lowerPane.suppressTextChanged = false;
                        appBridge.handleLoadedText(upperPane.textDocument, upperPane.text);
                        Qt.callLater(function() {
                            lowerPane.lastText = lowerPane.text;
                        });
                    }
                }
            } else if (appBridge && appBridge.isWenlaiActive && appBridge.wenlaiSegmentMode === "auto") {
                appBridge.loadNextWenlaiSegmentWithScore();
            } else {
                // 正常模式：复制成绩，不弹结束窗
                appBridge.copyScoreMessage();
                typingNotifier.notifySuccess(qsTr("成绩已复制到剪贴板"), 1600)
            }
        }
    }

    // 同步 LowerPane 焦点状态到 Bridge
    Connections {
        target: lowerPane
        enabled: typingPage.active

        function onLowerPaneFocusChanged(hasFocus) {
            appBridge.setLowerPaneFocused(hasFocus);
        }
    }

    Connections {
        target: toolLine
        enabled: typingPage.active

        function onRequestShuffle() {
            appBridge.requestShuffle();
        }

        function onRequestLoadTextFromClipboard() {
            // 剪贴板载文，不提交成绩（text_id 为 None）
            appBridge.loadTextFromClipboard();
        }

        function onRequestLoadWenlai() {
            typingPage.triggerRandomWenlaiText();
        }

        function onRequestRetype() {
            handleRetypeRequest();
        }

        function onRequestOpenSliceConfig() {
            typingPage.openSliceConfig();
        }

        function onRequestSendText() {
            if (!appBridge || !upperPane) return;
            var text = upperPane.text;
            if (!text || text.length === 0) return;

            // 发文格式组装见 TypingShareFormatter.qml；此处只传参、复制、通知
            var output = typingShareFormatter.buildSendText(
                appBridge.textTitle, text, appBridge.sliceMode,
                appBridge.isWenlaiActive, appBridge.sliceIndex,
                appBridge.totalSliceCount, appBridge.wenlaiSegmentLabel,
                appBridge.textId);
            appBridge.copyToClipboard(output);
            typingNotifier.notifySuccess(qsTr("发文格式已复制到剪贴板"), 1600)
        }
    }

    // 监听 sliceStatusChanged 更新状态栏 & 上传结果
    Connections {
        target: appBridge
        enabled: appBridge !== null

        function onSliceStatusChanged(status) {
            typingPage.sliceStatusText = status;
        }

        function onSliceModeChanged() {
            typingPage.syncSliceStatus();
            typingPage.syncSliceCriteria();
        }
    }

    Keys.onPressed: function (event) {
        typingShortcuts.handleKeyPress(event);
    }

    // 键盘快捷键子系统：WindowShortcut + 按键分发（见 TypingShortcuts.qml）。
    // 按键事件沿祖先链冒泡到页面根，故分发仍由页面根的按键入口触发，
    // 组件内只放 Shortcut（WindowShortcut 上下文不依赖焦点）。
    TypingShortcuts {
        id: typingShortcuts
        active: typingPage.active
        onRandomRequested: typingPage.triggerRandomWenlaiText()
        onPrevSegmentRequested: typingPage.triggerPrevSegment()
        onNextSegmentRequested: typingPage.triggerNextSegment()
        onSendTextRequested: toolLine.requestSendText()
        onAiTextRequested: { if (appBridge) appBridge.requestAiText(); }
        onPauseToggled: { if (appBridge) appBridge.toggleTypingPause(); }
        onZoomInRequested: typingFontConfig.sharedFontSize = Math.min(72, typingFontConfig.sharedFontSize + 2)
        onZoomOutRequested: typingFontConfig.sharedFontSize = Math.max(8, typingFontConfig.sharedFontSize - 2)
        onSliceConfigRequested: typingPage.openSliceConfig()
        onRetypeRequested: typingPage.handleRetypeRequest()
        onShuffleRequested: { if (appBridge) appBridge.requestShuffle(); }
        onClipboardLoadRequested: { if (appBridge) appBridge.loadTextFromClipboard(); }
    }

    property bool firstActivation: true

    onActiveChanged: {
        if (active) {
            // 切回本页就把焦点交回输入区：否则 F2/F3/F4 全靠"先点一下输入区"
            // 才生效。用 callLater——页面刚激活时输入区可能还没完成布局/启用。
            Qt.callLater(lowerPane.focusInput);
            typingPage.syncSliceStatus();
            typingPage.syncSliceCriteria();
            if (appBridge && !appBridge.sliceMode && firstActivation) {
                firstActivation = false;
                appBridge.setTextTitle(appBridge.defaultTextTitle);
                appBridge.setTextId(0);
                // 同步调用（不用 Qt.callLater）：让 prepare_for_text_load() 立即设置
                // readOnly=true，使下方恢复代码在同一次 onActiveChanged 中就能看到
                // 正确的 textReadOnly 状态。requestLoadText 内部仅做计划+启动后台
                // Worker，不阻塞 UI。没有可用本地来源时跳过自动载文，避免空 key
                // 触发“未知文本来源()”误报。
                if (appBridge.startupTextSourceKey)
                    appBridge.requestLoadText(appBridge.startupTextSourceKey);
            }
            // 恢复：载文期间/之后 readOnly 可能仍为 true（信号丢失、用户切走再回来等）。
            if (appBridge && appBridge.textReadOnly) {
                if (typingPage.loadErrorMessage.length === 0 && upperPane.text.length > 0) {
                    handleRetypeRequest();
                } else if (typingPage.loadErrorMessage.length === 0 && appBridge.startupTextSourceKey) {
                    appBridge.requestLoadText(appBridge.startupTextSourceKey);
                }
            }
        }
    }

    ColumnLayout {
        id: columnLayout
        anchors.fill: parent
        spacing: 0

        ToolLine {
            id: toolLine
            Layout.fillWidth: true
            Layout.preferredHeight: implicitHeight
            Layout.minimumHeight: implicitHeight
            wenlaiLoading: appBridge ? appBridge.wenlaiLoading : false
            aiTextLoading: appBridge ? appBridge.aiTextLoading : false
            onRequestAiText: {
                if (appBridge)
                    appBridge.requestAiText();
            }
        }

        AiLoadingBar {
            Layout.fillWidth: true
            Layout.preferredHeight: 28
            Layout.minimumHeight: 28
            visible: appBridge && appBridge.aiTextLoading
        }

        TypingProgressBar {
            id: typingProgressBar
            Layout.fillWidth: true
            Layout.topMargin: 2
            Layout.bottomMargin: 2
            progress: appBridge ? appBridge.typingProgress : 0.0
            visible: appBridge && appBridge.charNum !== "0/0"
        }

        PausedBar {
            Layout.fillWidth: true
            Layout.preferredHeight: 28
            Layout.minimumHeight: 28
            visible: appBridge && appBridge.typingPaused
        }

        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 8

            // 左侧主要内容区
            Flickable {
                id: leftFlickable
                Layout.fillWidth: true
                Layout.fillHeight: true
                contentHeight: Math.max(leftColumn.implicitHeight, leftFlickable.height)
                clip: true

                ColumnLayout {
                    id: leftColumn
                    width: leftFlickable.width
                    height: Math.max(implicitHeight, leftFlickable.height)
                    spacing: 0

                    UpperPane {
                        id: upperPane
                        fontSize: typingFontConfig.sharedFontSize  // 绑定到共享属性
                        fontFamily: typingFontConfig.fontFamily
                        Layout.fillWidth: true
                        Layout.preferredHeight: typingFontConfig.lineHeight * 4
                        Layout.minimumHeight: typingFontConfig.lineHeight > 0 ? typingFontConfig.lineHeight * 2 : 80
                    }

                    ScoreArea {
                        id: scoreArea
                        Layout.fillWidth: true
                        Layout.preferredHeight: 36
                        Layout.minimumHeight: 36
                        Layout.maximumHeight: 36
                    }

                    ZitiHintBar {
                        id: zitiHintBar
                        Layout.fillWidth: true
                        Layout.preferredHeight: 30
                        Layout.minimumHeight: 30
                        Layout.maximumHeight: 30
                        visible: appBridge && appBridge.zitiEnabled && typingPage.currentZitiHint.length > 0
                        schemeText: appBridge ? appBridge.zitiCurrentScheme : ""
                        hintText: typingPage.currentZitiHint
                    }

                    LowerPane {
                        id: lowerPane
                        fontSize: typingFontConfig.sharedFontSize  // 绑定到共享属性
                        fontFamily: typingFontConfig.fontFamily
                        Layout.fillWidth: true
                        enabled: !(appBridge && appBridge.aiTextLoading)
                        // 固定高度：2倍字体高
                        Layout.preferredHeight: typingFontConfig.lineHeight > 0 ? typingFontConfig.lineHeight * 3 : 80
                        Layout.minimumHeight: typingFontConfig.lineHeight > 0 ? typingFontConfig.lineHeight * 2 : 80 // 保证最少能显示2行
                    }

                    SliceStatusBar {
                        id: sliceStatusBar
                        Layout.fillWidth: true
                        Layout.topMargin: 8
                        Layout.bottomMargin: 8
                        Layout.preferredHeight: 40
                        Layout.minimumHeight: 40
                        visible: appBridge && appBridge.sliceMode
                        primaryText: typingPage.sliceStatusPrimaryText()
                        secondaryText: typingPage.sliceStatusSecondaryText()
                        criteriaText: typingPage.sliceCriteriaText
                        passCount: appBridge ? appBridge.slicePassCount : 0
                        sliceMode: appBridge ? appBridge.sliceMode : false
                        sliceIndex: appBridge ? appBridge.sliceIndex : 0
                        totalSliceCount: appBridge ? appBridge.totalSliceCount : 0
                        onPrevSliceRequested: {
                            if (appBridge)
                                appBridge.loadPrevSlice();
                        }
                        onRandomSliceRequested: {
                            if (appBridge)
                                appBridge.loadRandomSlice();
                        }
                        onNextSliceRequested: {
                            if (appBridge)
                                appBridge.loadNextSlice();
                        }
                    }

                    HistoryArea {
                        id: historyArea
                        Layout.fillWidth: true
                        Layout.fillHeight: true  // 拿走所有剩余空间
                        Layout.minimumHeight: 72  // 最小高度保证至少能看到一条历史记录
                    }
                }
            }
        }

        TypingTotalsBar {
            id: typingTotalsBar
            Layout.fillWidth: true
            Layout.preferredHeight: 30
            Layout.minimumHeight: 30
            Layout.maximumHeight: 30
            titleText: appBridge ? appBridge.windowTitle : "TypeType"
            statsText: appBridge
                ? qsTr("今日字数: ") + appBridge.todayTypedChars + qsTr("  总字数: ") + appBridge.totalTypedChars
                : ""
        }
    }
}
