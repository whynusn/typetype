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

    // 分片结算三路（fail / pass / advance-next）共用的清 pane 动作：
    // 下 pane 清空、上 pane 光标归 0 后清空；原 onTypingEnded 内三处
    // 逐字相同的代码块收敛于此，行为不变。
    function _clearTypingPanes() {
        lowerPane.suppressTextChanged = true;
        lowerPane.text = "";
        lowerPane.suppressTextChanged = false;
        upperPane.setCursorAndScroll(0, false);
        upperPane.text = "";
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

    // 跟打结束处理（见 TypingEndedHandler.qml）：分片结算 / 晴发文自动
    // 推进 / 正常复制成绩的分支判定整体迁入组件，页面只做分片结果
    // 收集与信号动作执行，不直写判定分支。
    // 分片导航触发（见 TypingSegmentNavigator.qml）：晴发文随机换段与
    // 上一段/下一段的 wenlaiLoading 守卫与晴发文段/分片段二选一判定
    // 整体迁入组件，页面只做判定输入供给与信号动作执行。
    TypingSegmentNavigator {
        id: typingSegmentNavigator
        onRandomRequested: {
            if (appBridge)
                appBridge.loadRandomWenlaiText();
        }
        onPrevWenlaiRequested: {
            if (appBridge)
                appBridge.loadPrevWenlaiSegment();
        }
        onPrevSliceRequested: {
            if (appBridge)
                appBridge.loadPrevSlice();
        }
        onNextWenlaiRequested: {
            if (appBridge)
                appBridge.loadNextWenlaiSegment();
        }
        onNextSliceRequested: {
            if (appBridge)
                appBridge.loadNextSlice();
        }
    }

    // 载文结果处理（见 TypingLoadResultHandler.qml）：载文成功、四类
    // 载文失败与 AI 局部文本的分发与失败标题判定整体迁入组件，页面
    // 只做信号动作执行与载文 Connections 转发，不直写六路处理分支。
    TypingLoadResultHandler {
        id: typingLoadResultHandler
        onLoaded: {
            applyLoadedText(text)
            typingPage.refreshZitiHint()
            if (appBridge && textId > 0) appBridge.setTextId(textId)
            if (appBridge && sourceLabel) appBridge.setTextTitle(sourceLabel)
        }
        onFailed: {
            typingPage.loadErrorMessage = message
            if (appBridge) appBridge.handleTextLoadFailed()
            typingNotifier.notifyError(title, message)
        }
        onAiPartial: {
            _setUpperTextSafe(text)
        }
    }

    TypingEndedHandler {
        id: typingEndedHandler
        onSliceFail: {
            typingPage._clearTypingPanes();
            appBridge.handleSliceRetype();
        }
        onSlicePass: {
            typingPage._clearTypingPanes();
            appBridge.handleSliceRetypeNoDecrease();
        }
        onSliceAdvanceNext: {
            typingPage._clearTypingPanes();
            appBridge.loadNextSlice();
        }
        // advance 且 onFailAction 为 none 的原分支与 handleRetypeRequest
        // 逐字等价（只清下 pane、重载当前上 pane 文本、延迟同步 lastText），
        // 直接复用，不再重复写一遍。
        onSliceAdvanceReload: typingPage.handleRetypeRequest()
        onWenlaiAutoNext: appBridge.loadNextWenlaiSegmentWithScore()
        onNormalFinish: {
            appBridge.copyScoreMessage();
            typingNotifier.notifySuccess(qsTr("成绩已复制到剪贴板"), 1600);
        }
    }

    // 载文结果必须始终处理，不守卫 active——否则异步载文完成时若页面恰好非活跃
    // （如窗口管理器短暂失焦），textLoaded 信号被静默丢弃，readOnly 卡在 true。
    // 用 Item 包裹 Connections，避免 Qt 在页面层级误报 Window.window 警告。
    // 六路处理只做转发，分发与失败标题判定见 TypingLoadResultHandler。
    Item {
        Connections {
            target: appBridge

            function onTextLoaded(text, textId, sourceLabel) {
                typingLoadResultHandler.handleLoaded(text, textId, sourceLabel)
            }

            function onTextLoadFailed(message) {
                typingLoadResultHandler.handleLoadFailed("text", message)
            }

            function onWenlaiLoadFailed(message) {
                typingLoadResultHandler.handleLoadFailed("wenlai", message)
            }

            function onAiTextPartial(text) {
                typingLoadResultHandler.handleAiPartial(text, appBridge ? appBridge.aiTextLoading : false)
            }
            function onAiTextFailed(message) {
                typingLoadResultHandler.handleLoadFailed("ai", message)
            }

            function onLocalArticleSegmentLoadFailed(message) {
                typingLoadResultHandler.handleLoadFailed("local", message)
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
            // 归一化与行数上限判定见 TypingHistoryHandler.handleRecord，
            // 插入与截断动作由组件信号接线执行。
            typingHistoryHandler.handleRecord(newRecord);
        }

        function onTypingEnded() {
            // 分片结果收集仍在页面（appBridge 编排调用）；分支判定见
            // TypingEndedHandler.handleEnded，动作由组件信号接线执行。
            if (appBridge && appBridge.sliceMode) {
                appBridge.collectSliceResult();
                var result = appBridge.checkSliceResult();
                typingEndedHandler.handleEnded(true, false, "", result, appBridge.getOnFailAction());
            } else {
                typingEndedHandler.handleEnded(false,
                    appBridge ? appBridge.isWenlaiActive : false,
                    appBridge ? appBridge.wenlaiSegmentMode : "", "", "");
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
            typingSegmentNavigator.requestRandom(appBridge ? appBridge.wenlaiLoading : false);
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
        onRandomRequested: typingSegmentNavigator.requestRandom(appBridge ? appBridge.wenlaiLoading : false)
        onPrevSegmentRequested: typingSegmentNavigator.requestPrev(appBridge ? appBridge.wenlaiLoading : false, appBridge ? appBridge.isWenlaiActive : false, appBridge ? appBridge.sliceMode : false)
        onNextSegmentRequested: typingSegmentNavigator.requestNext(appBridge ? appBridge.wenlaiLoading : false, appBridge ? appBridge.isWenlaiActive : false, appBridge ? appBridge.sliceMode : false)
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

    // 页面激活恢复（见 TypingActivationHandler.qml）：首次激活、
    // 焦点恢复、分片同步与 readOnly 恢复的判定整体迁入组件，页面
    // 只做判定输入供给与信号动作执行，不直写判定分支。两步调用
    // 的顺序不可调换：恢复分支必须读首次载文后的新鲜 textReadOnly
    // （见组件文件头），故先调 handleActivated、再调
    // handleReadOnlyRecovery。
    TypingActivationHandler {
        id: typingActivationHandler
        onFocusInputRequested: Qt.callLater(lowerPane.focusInput)
        onSliceSyncRequested: {
            typingPage.syncSliceStatus();
            typingPage.syncSliceCriteria();
        }
        onResetTitleAndIdRequested: {
            if (appBridge) {
                appBridge.setTextTitle(appBridge.defaultTextTitle);
                appBridge.setTextId(0);
            }
        }
        onLoadTextRequested: {
            if (appBridge)
                appBridge.requestLoadText(key);
        }
        onRetypeRequested: typingPage.handleRetypeRequest()
    }

    // 历史记录子系统（见 TypingHistoryHandler.qml）：segmentNo 归一化
    // 与 200 行上限判定整体迁入组件，页面只做信号动作执行；后台
    // 定时器守卫（Connections 的 enabled: active）仍在页面。
    TypingHistoryHandler {
        id: typingHistoryHandler
        onInsertRecordRequested: {
            historyArea.tableModel.insertRow(0, record);
        }
        onTrimRecordsRequested: {
            while (historyArea.tableModel.rows.length > maxRows) {
                historyArea.tableModel.removeRow(historyArea.tableModel.rows.length - 1);
            }
        }
    }

    onActiveChanged: {
        typingActivationHandler.handleActivated(
            active,
            appBridge ? true : false,
            appBridge ? appBridge.sliceMode : false,
            appBridge ? appBridge.startupTextSourceKey : "");
        typingActivationHandler.handleReadOnlyRecovery(
            active,
            appBridge ? true : false,
            appBridge ? appBridge.textReadOnly : false,
            typingPage.loadErrorMessage,
            upperPane.text.length,
            appBridge ? appBridge.startupTextSourceKey : "");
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
