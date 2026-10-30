import QtQuick 2.15
import QtQuick.Controls 2.15 as QQC
import QtQuick.Layouts 1.15
import RinUI
import "../typing"
import "../components"

Item {
    id: typingPage
    property bool active: false  // 由 NavigationView 注入
    property string loadErrorMessage: ""

    //=====================================
    // 页面不再定义具名自有函数：全部页面逻辑均已抽成 typing 组件
    // （根 Keys 处理仍是一行分发，见 TypingShortcuts.qml 注释）
    // （pane 文本生命周期见 TypingPaneTextHandler.qml；
    // 分片状态同步与切分见 TypingSliceStatus.qml；
    // LowerPane 焦点同步与分片状态同步接线见 TypingBridgeSync.qml；
    // 光标位置与字帖状态同步见 TypingCursorSync.qml；
    // 分片配置跳转见 TypingHubNavigator.qml；
    // 字帖提示见 TypingZitiHint.qml；
    // 工具栏请求转发见 TypingToolRequests.qml）。
    // 页面只做组件实例化、信号接线与布局编排。
    //=====================================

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
    // 只做信号动作执行与接线组件的信号接线，不直写六路处理分支。
    TypingLoadResultHandler {
        id: typingLoadResultHandler
        onLoaded: {
            typingPaneTextHandler.applyLoadedText(text)
            typingZitiHint.refresh(
                appBridge ? appBridge.zitiEnabled : false,
                appBridge ? appBridge.getCursorPos() : -1,
                upperPane.text,
                function(ch) { return appBridge ? appBridge.getZitiHint(ch) : ""; })
            if (appBridge && textId > 0) appBridge.setTextId(textId)
            if (appBridge && sourceLabel) appBridge.setTextTitle(sourceLabel)
        }
        onFailed: {
            typingPage.loadErrorMessage = message
            if (appBridge) appBridge.handleTextLoadFailed()
            typingNotifier.notifyError(title, message)
        }
        onAiPartial: {
            typingPaneTextHandler.setUpperTextSafe(text)
        }
    }

    TypingEndedHandler {
        id: typingEndedHandler
        onSliceFail: {
            typingPaneTextHandler.clearTypingPanes();
            appBridge.handleSliceRetype();
        }
        onSlicePass: {
            typingPaneTextHandler.clearTypingPanes();
            appBridge.handleSliceRetypeNoDecrease();
        }
        onSliceAdvanceNext: {
            typingPaneTextHandler.clearTypingPanes();
            appBridge.loadNextSlice();
        }
        // advance 且 onFailAction 为 none 的原分支与重打请求
        // 逐字等价（只清下 pane、重载当前上 pane 文本、延迟同步 lastText），
        // 直接复用，不再重复写一遍。
        onSliceAdvanceReload: typingPaneTextHandler.handleRetypeRequest(upperPane.text)
        onWenlaiAutoNext: appBridge.loadNextWenlaiSegmentWithScore()
        onNormalFinish: {
            appBridge.copyScoreMessage();
            typingNotifier.notifySuccess(qsTr("成绩已复制到剪贴板"), 1600);
        }
    }

    // 信号接线收尾（见 TypingSignalConnections.qml）：页面最后两处
    // 内联接线整体迁入组件，此后页面不再持有任何接线本体，只做
    // 实例化与信号接线。载文六路只做转发，分发与失败标题判定见
    // TypingLoadResultHandler；载文结果始终处理不守卫 active 的原因
    // 与结束 / 历史接线的 active 守卫见组件文件头。
    TypingSignalConnections {
        id: typingSignalConnections
        bridge: appBridge
        active: typingPage.active
        onTextLoaded: typingLoadResultHandler.handleLoaded(text, textId, sourceLabel)
        onTextLoadFailed: typingLoadResultHandler.handleLoadFailed("text", message)
        onWenlaiLoadFailed: typingLoadResultHandler.handleLoadFailed("wenlai", message)
        onAiTextPartial: typingLoadResultHandler.handleAiPartial(text, appBridge ? appBridge.aiTextLoading : false)
        onAiTextFailed: typingLoadResultHandler.handleLoadFailed("ai", message)
        onLocalSegmentLoadFailed: typingLoadResultHandler.handleLoadFailed("local", message)
        onHistoryRecordUpdated: typingHistoryHandler.handleRecord(newRecord)
        onTypingEnded: {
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

    // 光标/字帖同步（见 TypingCursorSync.qml）：光标位置变化与
    // 字帖状态变化两路原体逐字相同，均调一次字帖刷新，故合并为
    // 一路 zitiRefreshRequested 信号，页面只写一次刷新接线；守卫
    // 仍为 typingPage.active，刷新输入在信号到达时从 appBridge /
    // upperPane 现取，与原两路调用点时序一致。
    TypingCursorSync {
        id: typingCursorSync
        bridge: appBridge
        active: typingPage.active
        onZitiRefreshRequested: {
            typingZitiHint.refresh(
                appBridge ? appBridge.zitiEnabled : false,
                appBridge ? appBridge.getCursorPos() : -1,
                upperPane.text,
                function(ch) { return appBridge ? appBridge.getZitiHint(ch) : ""; });
        }
    }

    // 结束 / 历史接线已随上方的 TypingSignalConnections 实例迁入组件
    // （active 守卫在组件内，防后台定时器旧实例重复弹窗）；此处不再
    // 残留第二处接线块。

    // 桥接同步接线（见 TypingBridgeSync.qml）：LowerPane 焦点同步与
    // 分片状态同步整体迁入组件，页面只做信号动作执行，不直写
    // Connections 接线；两处守卫各不相同（焦点同步守卫 active，
    // 分片状态同步只守卫 bridge 非空），不可合并为一路。
    TypingBridgeSync {
        id: typingBridgeSync
        bridge: appBridge
        lowerPane: lowerPane
        active: typingPage.active
        onLowerPaneFocusRequested: appBridge.setLowerPaneFocused(hasFocus)
        onSliceStatusRequested: {
            typingSliceStatus.sliceStatusText = status;
        }
        onSliceModeRequested: {
            typingSliceStatus.sync(
                appBridge ? appBridge.getSliceStatus() : "",
                appBridge ? appBridge.getSliceCriteria() : "");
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
        onSliceConfigRequested: typingHubNavigator.openSliceConfig()
        onRetypeRequested: typingPaneTextHandler.handleRetypeRequest(upperPane.text)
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
            typingSliceStatus.sync(
                appBridge ? appBridge.getSliceStatus() : "",
                appBridge ? appBridge.getSliceCriteria() : "");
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
        onRetypeRequested: typingPaneTextHandler.handleRetypeRequest(upperPane.text)
    }

    // 历史记录子系统（见 TypingHistoryHandler.qml）：segmentNo 归一化
    // 与 200 行上限判定整体迁入组件，页面只做信号动作执行；后台
    // 定时器守卫（enabled: active）已随接线迁入 TypingSignalConnections，
    // 仍守卫 active，转发入口见上方组件实例的 onHistoryRecordUpdated。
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

    // pane 文本生命周期（见 TypingPaneTextHandler.qml）：载文落地、
    // 重打、清 pane、安全设上文四路编排整体迁入组件，页面只做
    // pane 原语执行；信号按发出顺序同步执行，顺序即语义。
    TypingPaneTextHandler {
        id: typingPaneTextHandler
        onClearLoadErrorRequested: typingPage.loadErrorMessage = ""
        onClearLowerPaneRequested: {
            lowerPane.suppressTextChanged = true;
            lowerPane.text = "";
            lowerPane.suppressTextChanged = false;
        }
        onSetUpperTextRequested: {
            upperPane.setCursorAndScroll(0, false);
            upperPane.text = text;
        }
        onLoadedTextRequested: {
            if (appBridge)
                appBridge.handleLoadedText(upperPane.textDocument, text);
        }
        onScrollUpperToTopRequested: upperPane.setCursorAndScroll(0, true);
        onSyncLastTextRequested: Qt.callLater(function() { lowerPane.lastText = lowerPane.text; })
    }

    // 分片状态同步与切分（见 TypingSliceStatus.qml）：状态文本与达标
    // 条件文本成对同步、按 "  |  " 切分主/副文本整体迁入组件，页面
    // 只做同步输入供给（appBridge 取值）与派生属性绑定，不直写
    // 同步与切分逻辑；分片状态信号到达时只改状态文本。
    TypingSliceStatus {
        id: typingSliceStatus
    }

    // 分片配置跳转（见 TypingHubNavigator.qml）：写回缓存 hub 实例
    // initialSource 再 push 同一绝对 URL 的两步跳转整体迁入组件，
    // 页面只做调用点转发，不直写导航逻辑。
    TypingHubNavigator {
        id: typingHubNavigator
    }

    // 字帖提示（见 TypingZitiHint.qml）：字帖开关守卫、光标位置取字
    // 与查帖整体迁入组件，页面只做刷新输入供给（appBridge 取值与
    // 上 pane 文本）与提示文本绑定，不直写刷新逻辑；查帖回调随
    // 每次 refresh 调用以函数参数传入（要查的字符由组件内判定
    // 产出，调用方事前无法算出；不存为 var 属性，避免 qmllint
    // use-proper-function 警告）。
    TypingZitiHint {
        id: typingZitiHint
    }

    // 工具栏请求转发（见 TypingToolRequests.qml）：以 ToolLine 为
    // target 的六路请求转发整体迁入组件，页面只做信号动作执行，
    // 不直写转发接线；转发开关以 typingPage.active 供给（页面非
    // 活跃时不转发，与原 Connections 的 enabled 守卫等价）。
    // ToolLine 的 requestAiText 从未进过原 Connections，仍由实例
    // 自身的 onRequestAiText 直调，不在本组件内。
    TypingToolRequests {
        id: typingToolRequests
        toolLine: toolLine
        active: typingPage.active
        onShuffleRequested: appBridge.requestShuffle()
        onClipboardLoadRequested: {
            // 剪贴板载文，不提交成绩（text_id 为 None）
            appBridge.loadTextFromClipboard();
        }
        onWenlaiRequested: typingSegmentNavigator.requestRandom(appBridge ? appBridge.wenlaiLoading : false)
        onRetypeRequested: typingPaneTextHandler.handleRetypeRequest(upperPane.text)
        onSliceConfigRequested: typingHubNavigator.openSliceConfig()
        onSendTextRequested: {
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
                        visible: appBridge && appBridge.zitiEnabled && typingZitiHint.currentHint.length > 0
                        schemeText: appBridge ? appBridge.zitiCurrentScheme : ""
                        hintText: typingZitiHint.currentHint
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
                        primaryText: typingSliceStatus.primaryText
                        secondaryText: typingSliceStatus.secondaryText
                        criteriaText: typingSliceStatus.sliceCriteriaText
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
