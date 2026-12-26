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
    // ADR-451（R4 第三遍，I10）：上次载文失败的 kind（text / wenlai /
    // ai / local，见 TypingLoadResultHandler）——错误行「重试」按 kind
    // 分发到上次载文入口；与 loadErrorMessage 成对清掉。
    property string loadErrorKind: ""
    // ADR-451（R4 第三遍，I10）：上次标准载文入口的 source key（页面
    // 激活 / 恢复载文时记录）——「重试」走 requestLoadText(key)。
    property string _lastLoadSourceKey: ""

    // 主布局内对象转发（见 TypingMainLayout.qml）：页面同名别名
    // 承接布局组件的别名，绑定链为直接属性读取；实例在文件尾，
    // 前向 id 引用在 QML 作用域内解析。
    property alias toolLine: typingMainLayout.toolLine
    property alias upperPane: typingMainLayout.upperPane
    property alias lowerPane: typingMainLayout.lowerPane
    property alias historyArea: typingMainLayout.historyArea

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
    // 页面只做组件实例化与信号接线；布局编排整体迁入
    // TypingMainLayout（见该文件头），pane 以页面同名别名透出，
    // 其余接线仍以原名直引 upperPane / lowerPane / toolLine /
    // historyArea，接线代码逐字不变。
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
        onNavigationBlockedWhileLoading: typingNotifier.notifyInfo(qsTr("正在加载，请稍候"), 1600)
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
        onLoaded: function(text, textId, sourceLabel) {
            typingPaneTextHandler.applyLoadedText(text)
            typingZitiHint.refresh(
                appBridge ? appBridge.zitiEnabled : false,
                appBridge ? appBridge.getCursorPos() : -1,
                upperPane.text,
                function(ch) { return appBridge ? appBridge.getZitiHint(ch) : ""; })
            if (appBridge && textId > 0) appBridge.setTextId(textId)
            if (appBridge && sourceLabel) appBridge.setTextTitle(sourceLabel)
        }
        onFailed: function(title, message, kind) {
            typingPage.loadErrorMessage = message
            typingPage.loadErrorKind = kind
            if (appBridge) appBridge.handleTextLoadFailed()
            typingNotifier.notifyError(title, message)
        }
        onAiPartial: function(text) {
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
            // ADR-639：复制真落地才报成功，失败报失败不再假成功。
            if (appBridge.copyScoreMessage())
                typingNotifier.notifySuccess(qsTr("成绩已复制到剪贴板"), 1600);
            else
                typingNotifier.notifyInfo(qsTr("成绩复制失败"), 1600);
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
        onTextLoaded: function(text, textId, sourceLabel) { typingLoadResultHandler.handleLoaded(text, textId, sourceLabel) }
        onTextLoadFailed: function(message) { typingLoadResultHandler.handleLoadFailed("text", message) }
        onWenlaiLoadFailed: function(message) { typingLoadResultHandler.handleLoadFailed("wenlai", message) }
        onAiTextPartial: function(text) { typingLoadResultHandler.handleAiPartial(text, appBridge ? appBridge.aiTextLoading : false) }
        onAiTextFailed: function(message) { typingLoadResultHandler.handleLoadFailed("ai", message) }
        onLocalSegmentLoadFailed: function(message) { typingLoadResultHandler.handleLoadFailed("local", message) }
        onHistoryRecordUpdated: function(newRecord) { typingHistoryHandler.handleRecord(newRecord) }
        onAiTextLoadingFinished: {
            // ADR-448（R4 第三遍，I9）：AI 生成结束焦点回归——生成一开始
            // 下 pane 整个禁用，正在输入区打字的用户焦点当场滑走；生成结束
            // pane 恢复可用，但焦点不回来。生成结束时若焦点已不在本页任何
            // 控件上（滑到了页面根），回落到下 pane 输入区；用户生成期间
            // 已自行走开时不抢焦点（ADR-439 D 同款条件）。callLater 是为
            // 等 lowerPaneEnabled 绑定先生效（与页面激活恢复同款）。
            if (!typingMainLayout.activeFocus)
                Qt.callLater(lowerPane.focusInput)
        }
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
        lowerPane: typingMainLayout.lowerPane
        active: typingPage.active
        onLowerPaneFocusRequested: function(hasFocus) { appBridge.setLowerPaneFocused(hasFocus) }
        onSliceStatusRequested: function(status) { typingSliceStatus.sliceStatusText = status; }
        onSliceModeRequested: {
            typingSliceStatus.sync(
                appBridge ? appBridge.getSliceStatus() : "",
                appBridge ? appBridge.getSliceCriteria() : "");
        }
        onDarkModeRequested: function(dark) { if (appBridge) appBridge.setDarkMode(dark) }  // ADR-806 主题深浅同步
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
        onLoadTextRequested: function(key) {
            // ADR-725：载文 key 只认非空 string，校验在写状态前。
            if (typeof key !== "string" || key.length === 0) return;
            // ADR-451（R4 第三遍，I10）：记下本次标准载文入口，错误行
            // 「重试」走它（requestLoadText(key)）。
            typingPage._lastLoadSourceKey = key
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
        onInsertRecordRequested: function(record) {
            // ADR-725：只认普通对象，毒行不插入。
            if (typeof record !== "object" || record === null
                    || Array.isArray(record)
                    || Object.prototype.toString.call(record)
                        === "[object V4Sequence]") return;
            historyArea.tableModel.insertRow(0, record);
        }
        onTrimRecordsRequested: function(maxRows) {
            // ADR-725：maxRows 有限整数钳 [1, 10000]（-1 不死循环、
            // 0 不清空）；空表退出；removeRow 不缩表时迭代上限兜底。
            maxRows = (typeof maxRows === "number" && isFinite(maxRows))
                ? Math.max(1, Math.min(10000, Math.floor(maxRows))) : 200;
            if (!historyArea.tableModel.rows
                    || historyArea.tableModel.rows.length === 0) return;
            var _trimGuard = 0;
            var _trimLimit = historyArea.tableModel.rows.length;
            while (historyArea.tableModel.rows.length > maxRows) {
                if (++_trimGuard > _trimLimit) break;
                historyArea.tableModel.removeRow(historyArea.tableModel.rows.length - 1);
            }
        }
    }

    // pane 文本生命周期（见 TypingPaneTextHandler.qml）：载文落地、
    // 重打、清 pane、安全设上文四路编排整体迁入组件，页面只做
    // pane 原语执行；信号按发出顺序同步执行，顺序即语义。
    TypingPaneTextHandler {
        id: typingPaneTextHandler
        onClearLoadErrorRequested: {
            typingPage.loadErrorMessage = ""
            typingPage.loadErrorKind = ""
        }
        onClearLowerPaneRequested: {
            lowerPane.suppressTextChanged = true;
            lowerPane.text = "";
            lowerPane.suppressTextChanged = false;
        }
        onSetUpperTextRequested: function(text) {
            upperPane.setCursorAndScroll(0, false);
            upperPane.text = text;
        }
        onLoadedTextRequested: function(text) {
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
    // target 的五路请求转发整体迁入组件，页面只做信号动作执行，
    // 不直写转发接线；转发开关以 typingPage.active 供给（页面非
    // 活跃时不转发，与原 Connections 的 enabled 守卫等价）。
    // ToolLine 的 requestAiText 从未进过原 Connections，仍由实例
    // 自身的 onRequestAiText 直调，不在本组件内。
    TypingToolRequests {
        id: typingToolRequests
        toolLine: typingMainLayout.toolLine
        active: typingPage.active
        onShuffleRequested: appBridge.requestShuffle()
        onClipboardLoadRequested: {
            // 剪贴板载文，不提交成绩（text_id 为 None）
            appBridge.loadTextFromClipboard();
        }
        onWenlaiRequested: typingSegmentNavigator.requestRandom(appBridge ? appBridge.wenlaiLoading : false)
        onRetypeRequested: typingPaneTextHandler.handleRetypeRequest(upperPane.text)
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
            if (appBridge.copyToClipboard(output))
                typingNotifier.notifySuccess(qsTr("发文格式已复制到剪贴板"), 1600)
            else
                typingNotifier.notifyInfo(qsTr("发文格式复制失败"), 1600)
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

    // 主布局（见 TypingMainLayout.qml）：页面最后的内联
    // ColumnLayout 整体迁入组件，此后页面不再持有任何布局本体，
    // 只做实例化、输入供给与信号接线。输入均由页面现取后以
    // 属性传入，动作由信号接线执行原内联本体与守卫。
    TypingMainLayout {
        id: typingMainLayout
        anchors.fill: parent
        fontSize: typingFontConfig.sharedFontSize
        fontFamily: typingFontConfig.fontFamily
        lineHeight: typingFontConfig.lineHeight
        wenlaiLoading: appBridge ? appBridge.wenlaiLoading : false
        aiTextLoading: appBridge ? appBridge.aiTextLoading : false
        typingProgress: appBridge ? appBridge.typingProgress : 0.0
        progressVisible: appBridge && appBridge.charNum !== "0/0"
        typingPaused: appBridge ? appBridge.typingPaused : false
        zitiVisible: appBridge && appBridge.zitiEnabled && typingZitiHint.currentHint.length > 0
        zitiSchemeText: appBridge ? appBridge.zitiCurrentScheme : ""
        zitiHintText: typingZitiHint.currentHint
        lowerPaneEnabled: !(appBridge && appBridge.aiTextLoading)
        sliceVisible: appBridge && appBridge.sliceMode
        slicePrimaryText: typingSliceStatus.primaryText
        sliceSecondaryText: typingSliceStatus.secondaryText
        sliceCriteriaText: typingSliceStatus.sliceCriteriaText
        slicePassCount: appBridge ? appBridge.slicePassCount : 0
        sliceMode: appBridge ? appBridge.sliceMode : false
        sliceIndex: appBridge ? appBridge.sliceIndex : 0
        totalSliceCount: appBridge ? appBridge.totalSliceCount : 0
        totalsTitleText: appBridge ? appBridge.windowTitle : "TypeType"
        totalsStatsText: appBridge
            ? qsTr("今日字数: ") + appBridge.todayTypedChars + qsTr("  总字数: ") + appBridge.totalTypedChars
            : ""
        loadErrorText: typingPage.loadErrorMessage
        // ADR-452（R4 第三遍，I18b）：拖动柄键盘焦点环用主题主色。
        focusAccentColor: Theme.currentTheme ? Theme.currentTheme.colors.primaryColor : "#0078d4"
        onAiTextRequested: {
            if (appBridge)
                appBridge.requestAiText();
        }
        onLoadErrorRetryRequested: {
            // ADR-451（R4 第三遍，I10）：重试走上次载文入口——晴发文重抽
            // 一段、AI 重新生成、本地分片重打当前片（handleSliceRetype-
            // NoDecrease：on_fail_action 为 retype 时重载当前片；shuffle
            // 时换一段；advance/none 时无动作——该角无现成重载入口，见
            // ADR-451 已知局限）、其余走上次标准载文入口；入口 key 都
            // 没有时不发请求（剪贴板载文失败不走本信号链）。
            if (typingPage.loadErrorKind === "wenlai") {
                if (appBridge) appBridge.loadRandomWenlaiText();
            } else if (typingPage.loadErrorKind === "ai") {
                if (appBridge) appBridge.requestAiText();
            } else if (typingPage.loadErrorKind === "local" && appBridge && appBridge.sliceMode) {
                appBridge.handleSliceRetypeNoDecrease();
            } else if (appBridge) {
                var key = typingPage._lastLoadSourceKey || appBridge.startupTextSourceKey;
                if (key) appBridge.requestLoadText(key);
            }
        }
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
}
