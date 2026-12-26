// TypingMainLayout.qml — 跟打页主布局（Phase 4-part41）
// 从 TypingPage.qml 抽出：页面最后的内联 ColumnLayout 整体迁入，
// 此后页面不再持有任何布局本体，只做组件实例化与信号接线。
// 布局本体逐字保留：ToolLine / AI 生成条 / 进度条 / 暂停条 /
// 左侧 Flickable（上 pane / 成绩区 / 字帖条 / 下 pane / 分片状态条 /
// 历史区）/ 底部合计条的顺序、尺寸与边距均与原内联一致。
// 根为 Item、内层 ColumnLayout 撑满父项：独立冒烟加载时根项
// 有确定尺寸，下 pane 文本区与历史表头不再以零宽求值。
//
// 输入（页面以绑定供给，组件内不读桥接与页面属性，
//   与 SliceStatusBar / TypingTotalsBar 等展示组件的约定一致）：
//   fontSize / fontFamily / lineHeight：字体配置（页面以
//     typingFontConfig 的共享字号 / 字体族 / 行高供给）；
//   wenlaiLoading / aiTextLoading：工具栏与 AI 生成条 / 下 pane
//     启用的输入（页面从桥接取值后以布尔值传入）；
//   typingProgress / progressVisible：进度条数值与可见性（页面
//     以桥接 typingProgress 与 charNum !== "0/0" 判定供给）；
//   typingPaused：暂停条可见性；
//   zitiVisible / zitiSchemeText / zitiHintText：字帖条可见性与
//     文案（页面以桥接 zitiEnabled 与 typingZitiHint.currentHint
//     派生供给）；
//   lowerPaneEnabled：下 pane 启用（页面以 !aiTextLoading 供给）；
//   sliceVisible / slicePrimaryText / sliceSecondaryText /
//     sliceCriteriaText / slicePassCount / sliceMode / sliceIndex /
//     totalSliceCount：分片状态条的可见性与展示输入（页面以
//     桥接分片字段与 typingSliceStatus 派生文本供给）；
//   totalsTitleText / totalsStatsText：底部合计条文案（页面以
//     桥接 windowTitle 与今日 / 总字数拼好后传入）。
//   loadErrorText：载文失败持久错误行文案（页面以 loadErrorMessage
//     供给；为空时错误行不占位，见 TypingLoadErrorBar.qml）。
//   focusAccentColor：拖动柄键盘焦点环颜色（页面以主题主色供给，
//     缺省 Fluent 蓝 #0078d4）。
//
// 输出（页面原先直引的布局内对象，id 不再对外可见，
//   故以属性别名转发，绑定链仍为直接 QML 属性读取，
//   不经 JS 库函数指针——见 AGENTS.md 相关陷阱）：
//   toolLine / upperPane / lowerPane / historyArea：页面其余接线
//     （工具栏请求转发、pane 文本生命周期、历史记录、桥接同步、
//     快捷键、激活恢复）仍以原名直引，页面以同名别名承接，
//     接线代码逐字不变；唯二例外是与别名同名的实例属性绑定
//     （TypingBridgeSync.lowerPane / TypingToolRequests.toolLine），
//     须显写 typingMainLayout.* 以避 Qt 自命名绑定环，见 ADR-112。
//
// 信号（页面接线执行原内联 onClicked / onRequestAiText 本体，
//   时序与守卫不变；组件内不直调桥接方法）：
//   aiTextRequested：ToolLine 的 AI 推荐请求（页面接线守卫桥接
//     非空后调 requestAiText）；
//   prevSliceRequested / randomSliceRequested / nextSliceRequested：
//     分片状态条的段间导航请求（页面接线守卫桥接非空后调
//     对应 load*Slice）。
//   loadErrorRetryRequested：错误行「重试」请求（页面接线按失败 kind
//     分发到上次载文入口，见 TypingPage.qml）。
// 注意：ScoreArea / HistoryArea / UpperPane / LowerPane 各自
//   内部仍经上下文直读桥接，那是各组件既有的实现，不在本轮
//   改动范围；本组件自身不新增任何桥接直引。
import QtQuick 2.15
import QtQuick.Layouts 1.15
import RinUI  // ADR-819：Utils.textScale（条高随倍率）
import "../helpers/FocusScroll.js" as FocusScroll

Item {
    id: root
    objectName: "typingMainLayout"

    // ---- 字体与状态输入 ----
    property int fontSize: 40
    property string fontFamily: typeof systemFixedFontFamily !== "undefined" ? systemFixedFontFamily : "monospace"
    property real lineHeight: 0
    property bool wenlaiLoading: false
    property bool aiTextLoading: false
    property real typingProgress: 0.0
    property bool progressVisible: false
    property bool typingPaused: false
    property bool zitiVisible: false
    property string zitiSchemeText: ""
    property string zitiHintText: ""
    property bool lowerPaneEnabled: true
    property bool sliceVisible: false
    property string slicePrimaryText: ""
    property string sliceSecondaryText: ""
    property string sliceCriteriaText: ""
    property int slicePassCount: 0
    property bool sliceMode: false
    property int sliceIndex: 0
    property int totalSliceCount: 0
    property string totalsTitleText: "TypeType"
    property string totalsStatsText: ""
    property string loadErrorText: ""
    // focusAccentColor：拖动柄键盘焦点环颜色（页面以主题主色供给，缺省
    // Fluent 蓝；本文件不直读主题，见分隔线回退灰同款约定）。
    property color focusAccentColor: "#0078d4"

    // 跟打区高度拖动（ADR-146 子部分 2，fork 3679751 拖动部分重实现）：
    // 上 pane 高度默认 4 倍行高，拖动后显式赋值会断开该初始绑定，
    // 此后行高变化不再自动重置用户拖出的高度，与 fork 行为一致。
    property real upperPaneHeight: root.lineHeight > 0 ? root.lineHeight * 4 : 80
    readonly property real upperPaneMinHeight: root.lineHeight > 0 ? root.lineHeight * 2 : 80
    readonly property real upperPaneMaxHeight: 600
    property bool resizingUpperPane: false

    function setUpperPaneHeight(height) {
        // ADR-725：有限数才接受，NaN/Infinity 不驻留；
        // 当前高度已被毒化时先自愈回最小高度。
        if (typeof root.upperPaneHeight !== "number"
                || !isFinite(root.upperPaneHeight))
            upperPaneHeight = upperPaneMinHeight;
        if (typeof height !== "number" || !isFinite(height)) return;
        upperPaneHeight = Math.max(upperPaneMinHeight,
            Math.min(upperPaneMaxHeight, height));
    }

    // ADR-804：分隔条读屏描述的单一事实源——行高已知时报行数
    // （与键盘步长同口径），未知时报像素；高度被毒化时不报假数。
    function upperPaneHeightDescription() {
        if (typeof root.upperPaneHeight !== "number"
                || !isFinite(root.upperPaneHeight))
            return "";
        if (root.lineHeight > 0 && isFinite(root.lineHeight))
            return qsTr("约 %1 行").arg(
                Math.round(root.upperPaneHeight / root.lineHeight));
        return qsTr("%1 像素").arg(Math.round(root.upperPaneHeight));
    }

    // ---- 布局内对象转发（别名）----
    property alias toolLine: toolLineItem
    property alias upperPane: upperPaneItem
    property alias lowerPane: lowerPaneItem
    property alias historyArea: historyAreaItem

    // ---- 分发信号 ----
    signal aiTextRequested()
    signal prevSliceRequested()
    signal randomSliceRequested()
    signal nextSliceRequested()
    signal loadErrorRetryRequested()

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        ToolLine {
            id: toolLineItem
            Layout.fillWidth: true
            Layout.preferredHeight: implicitHeight
            Layout.minimumHeight: implicitHeight
            wenlaiLoading: root.wenlaiLoading
            aiTextLoading: root.aiTextLoading
            onRequestAiText: {
                root.aiTextRequested();
            }
        }

        // ADR-451（R4 第三遍，I10）：载文失败持久错误行——此前失败只存
        // loadErrorMessage + 瞬时 toast，toast 一过无迹可寻；本行在工具
        // 栏下常驻错误信息 +「重试」按钮，下次成功载文时清掉。
        TypingLoadErrorBar {
            Layout.fillWidth: true
            Layout.topMargin: 4
            Layout.bottomMargin: 4
            errorText: root.loadErrorText
            onRetryRequested: root.loadErrorRetryRequested()
        }

        AiLoadingBar {
            Layout.fillWidth: true
            Layout.preferredHeight: 28
            Layout.minimumHeight: 28
            visible: root.aiTextLoading
        }

        TypingProgressBar {
            Layout.fillWidth: true
            Layout.topMargin: 2
            Layout.bottomMargin: 2
            progress: root.typingProgress
            visible: root.progressVisible
        }

        PausedBar {
            Layout.fillWidth: true
            Layout.preferredHeight: 28
            Layout.minimumHeight: 28
            visible: root.typingPaused
        }

        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 8

            // 左侧主要内容区
            Flickable {
                id: leftFlickable
                objectName: "typingLeftFlickable"
                Layout.fillWidth: true
                Layout.fillHeight: true
                contentHeight: Math.max(leftColumn.implicitHeight, leftFlickable.height)
                clip: true
                // ADR-830：左栏翻页键（口径见
                // FocusScroll.handleScrollKey；打字输入区/
                // 历史表自有按键先接受，不冒泡到这里）。
                Keys.onPressed: function(event) {
                    FocusScroll.handleScrollKey(leftFlickable, event)
                }

                // ADR-791：焦点跟随滚动——小窗口下左栏内容超高时，
                // Tab 获焦的后代（拖动柄/分片按钮/历史表）不会被
                // Flickable 自动滚回视口，焦点落在视口外看不见。
                // 本组件不碰 Window 附加属性（纯布局约定），由栏内
                // 各可聚焦区块在获焦时调本函数做最小滚动
                // （FocusScroll 单点；Pane 根能感知内部焦点，
                // 分片条经 focusEntered 信号）。
                function ensureItemVisible(item) {
                    if (!item || !FocusScroll.isDescendantOf(item, leftColumn))
                        return
                    var p = item.mapToItem(leftFlickable.contentItem, 0, 0)
                    leftFlickable.contentY = FocusScroll.ensureVisibleY(
                        p.y, item.height, leftFlickable.contentY,
                        leftFlickable.height, leftFlickable.contentHeight)
                }

                ColumnLayout {
                    id: leftColumn
                    width: leftFlickable.width
                    height: Math.max(implicitHeight, leftFlickable.height)
                    spacing: 0

                    UpperPane {
                        id: upperPaneItem
                        fontSize: root.fontSize
                        fontFamily: root.fontFamily
                        Layout.fillWidth: true
                        Layout.preferredHeight: root.upperPaneHeight
                        Layout.minimumHeight: root.upperPaneMinHeight
                        // ADR-791：获焦跟随滚动（见 leftFlickable）。
                        onActiveFocusChanged: {
                            if (activeFocus)
                                leftFlickable.ensureItemVisible(upperPaneItem)
                        }
                    }

                    Rectangle {
                        id: upperPaneResizeHandle
                        Layout.fillWidth: true
                        Layout.preferredHeight: 1
                        // ADR-813：拖动柄上下各溢出 5px，后置兄弟
                        // ScoreArea 会盖住下半抓取区（探针实证：
                        // 下半点击/按下无反应，拖拽实际只有上半
                        // 5px 能抓）。分隔线提一层 z，抓取区完整；
                        // 1px 线与焦点环的绘制位置不变。
                        z: 1
                        // 本文件未引 RinUI（布局组件不直读主题），分隔线用
                        // fork 的回退灰，避免新增主题依赖。
                        color: "#c8c8c8"

                        // ADR-452（R4 第三遍，I18b）：键盘焦点环——获焦时在
                        // 分隔线上叠一条 3px 主色带（子项溢出绘制，不改布局
                        // 高度、不推挤上下内容）；颜色由页面以主题主色供给。
                        Rectangle {
                            objectName: "upperPaneResizeFocusRing"
                            anchors.left: parent.left
                            anchors.right: parent.right
                            anchors.verticalCenter: parent.verticalCenter
                            height: 3
                            color: root.focusAccentColor
                            visible: resizeArea.activeFocus
                        }

                        MouseArea {
                            id: resizeArea
                            objectName: "upperPaneResizeHandle"
                            anchors.left: parent.left
                            anchors.right: parent.right
                            anchors.verticalCenter: parent.verticalCenter
                            height: 10
                            acceptedButtons: Qt.LeftButton
                            preventStealing: true
                            hoverEnabled: true
                            cursorShape: Qt.SizeVerCursor
                            property real dragStartPageY: 0
                            property real dragStartHeight: 0

                            // ADR-452（R4 第三遍，I18b）：拖动柄进 Tab 链——
                            // 此前纯鼠标拖动，键盘用户够不到高度调节；现上 /
                            // 下键按一行行高调高度（行高为 0 时退 10px），
                            // Shift 按住时步长 ×5（ADR-458 I18b 加速：从默认
                            // 4 行调到上限不再需要按几十次，拖动仍是连续
                            // 调节的快路）；鼠标点柄同步键盘焦点（ADR-449
                            // I4 同款）。
                            activeFocusOnTab: true
                            // ADR-804：拖动柄是 Tab 站，此前 MouseArea
                            // 无读屏接口、获焦静默、当前高度无从得知。
                            // Splitter 角色 + 名 + 高度描述；键盘调
                            // 高度后主动播报新高度（无 value 接口，
                            // description 变化读屏不会自己念），
                            // 钳制到界、高度没变时不播免刷屏。
                            Accessible.role: Accessible.Splitter
                            Accessible.name: qsTr("上栏高度")
                            Accessible.description:
                                root.upperPaneHeightDescription()
                            // ADR-839：Splitter 的读屏增减动作与
                            // 上/下键同路（同粒度、真变才播报）；
                            // 此前只有角色+名+描述，读屏调不了高度。
                            // Increase = 高度增大 = 下键方向。
                            Accessible.onIncreaseAction:
                                _adjustByKeyboard(1, Qt.NoModifier)
                            Accessible.onDecreaseAction:
                                _adjustByKeyboard(-1, Qt.NoModifier)
                            // ADR-791：获焦跟随滚动（见 leftFlickable；
                            // 以分隔线整行判定，拖动柄只有 10px 高）。
                            onActiveFocusChanged: {
                                if (activeFocus)
                                    leftFlickable.ensureItemVisible(upperPaneResizeHandle)
                            }
                            // ADR-813（WCAG 2.5.7 拖拽替代）：键盘
                            // 步进不满足单指针非拖拽替代——不能拖
                            // 的指针用户此前无路可走。步进逻辑抽
                            // 成键盘/点击共用：点击柄上半步减、
                            // 下半步增（与上/下键同方向同粒度，
                            // Shift 同样 ×5），连点可达任意高度；
                            // 真拖动（位移 >4px）不触发点击步进。
                            property bool _dragMoved: false
                            function _stepHeight(direction, modifiers) {
                                var step = (root.lineHeight > 0 ? root.lineHeight : 10)
                                    * (modifiers & Qt.ShiftModifier ? 5 : 1)
                                var before = root.upperPaneHeight
                                root.setUpperPaneHeight(before + direction * step)
                                return root.upperPaneHeight !== before
                            }
                            function _adjustByKeyboard(direction, modifiers) {
                                // ADR-804：真变了才播报新高度。
                                if (_stepHeight(direction, modifiers)) {
                                    var message =
                                        root.upperPaneHeightDescription()
                                    if (message.length > 0)
                                        Accessible.announce(message,
                                                            Accessible.Polite)
                                }
                            }
                            Keys.onUpPressed: function(event) {
                                if ((event.modifiers & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier)) !== 0) return
                                _adjustByKeyboard(-1, event.modifiers)
                                event.accepted = true
                            }
                            Keys.onDownPressed: function(event) {
                                if ((event.modifiers & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier)) !== 0) return
                                _adjustByKeyboard(1, event.modifiers)
                                event.accepted = true
                            }

                            onPressed: function(mouse) {
                                resizeArea.forceActiveFocus()
                                dragStartPageY = resizeArea.mapToItem(
                                    root, mouse.x, mouse.y).y;
                                dragStartHeight = root.upperPaneHeight;
                                _dragMoved = false;
                                root.resizingUpperPane = true;
                            }
                            onPositionChanged: function(mouse) {
                                if (pressed) {
                                    var pageY = resizeArea.mapToItem(
                                        root, mouse.x, mouse.y).y;
                                    if (Math.abs(pageY - dragStartPageY) > 4)
                                        _dragMoved = true;
                                    root.setUpperPaneHeight(
                                        dragStartHeight + pageY - dragStartPageY);
                                }
                            }
                            onClicked: function(mouse) {
                                // ADR-813：无拖动位移的点击按落点
                                // 半区步进；鼠标路径视觉反馈已足够，
                                // 不播报（ADR-804 同口径）。
                                if (!_dragMoved) {
                                    _stepHeight(
                                        mouse.y < resizeArea.height / 2
                                            ? -1 : 1,
                                        mouse.modifiers);
                                }
                            }
                            onReleased: root.resizingUpperPane = false
                            onCanceled: root.resizingUpperPane = false
                        }
                    }

                    ScoreArea {
                        Layout.fillWidth: true
                        // ADR-819：换行后高度随行数，不再钉死 36。
                        Layout.preferredHeight: implicitHeight
                        Layout.minimumHeight: implicitHeight
                    }

                    ZitiHintBar {
                        Layout.fillWidth: true
                        Layout.preferredHeight: 30 * Utils.textScale  // ADR-819
                        Layout.minimumHeight: 30 * Utils.textScale
                        Layout.maximumHeight: 30 * Utils.textScale
                        visible: root.zitiVisible
                        schemeText: root.zitiSchemeText
                        hintText: root.zitiHintText
                    }

                    LowerPane {
                        id: lowerPaneItem
                        fontSize: root.fontSize
                        fontFamily: root.fontFamily
                        Layout.fillWidth: true
                        enabled: root.lowerPaneEnabled
                        // ADR-791：获焦跟随滚动（见 leftFlickable）。
                        onActiveFocusChanged: {
                            if (activeFocus)
                                leftFlickable.ensureItemVisible(lowerPaneItem)
                        }
                        // 固定高度：2倍字体高
                        Layout.preferredHeight: root.lineHeight > 0 ? root.lineHeight * 3 : 80
                        Layout.minimumHeight: root.lineHeight > 0 ? root.lineHeight * 2 : 80 // 保证最少能显示2行
                    }

                    SliceStatusBar {
                        id: sliceStatusBarItem
                        Layout.fillWidth: true
                        Layout.topMargin: 8
                        Layout.bottomMargin: 8
                        Layout.preferredHeight: 40 * Utils.textScale  // ADR-819
                        Layout.minimumHeight: 40 * Utils.textScale
                        visible: root.sliceVisible
                        primaryText: root.slicePrimaryText
                        secondaryText: root.sliceSecondaryText
                        criteriaText: root.sliceCriteriaText
                        passCount: root.slicePassCount
                        sliceMode: root.sliceMode
                        sliceIndex: root.sliceIndex
                        totalSliceCount: root.totalSliceCount
                        onPrevSliceRequested: {
                            root.prevSliceRequested();
                        }
                        onRandomSliceRequested: {
                            root.randomSliceRequested();
                        }
                        onNextSliceRequested: {
                            root.nextSliceRequested();
                        }
                        // ADR-791：获焦跟随滚动（见 leftFlickable）。
                        onFocusEntered: {
                            leftFlickable.ensureItemVisible(sliceStatusBarItem)
                        }
                    }

                    HistoryArea {
                        id: historyAreaItem
                        Layout.fillWidth: true
                        Layout.fillHeight: true  // 拿走所有剩余空间
                        Layout.minimumHeight: 72  // 最小高度保证至少能看到一条历史记录
                        // ADR-791：获焦跟随滚动（见 leftFlickable）。
                        onActiveFocusChanged: {
                            if (activeFocus)
                                leftFlickable.ensureItemVisible(historyAreaItem)
                        }
                    }
                }
            }
        }

        TypingTotalsBar {
            Layout.fillWidth: true
            Layout.preferredHeight: 30 * Utils.textScale  // ADR-819
            Layout.minimumHeight: 30 * Utils.textScale
            Layout.maximumHeight: 30 * Utils.textScale
            titleText: root.totalsTitleText
            statsText: root.totalsStatsText
        }
    }

    // 拖动期间覆盖整个布局，避免文本区等子项改写光标样式。
    MouseArea {
        anchors.fill: parent
        z: 999
        visible: root.resizingUpperPane
        enabled: visible
        hoverEnabled: true
        acceptedButtons: Qt.NoButton
        cursorShape: Qt.SizeVerCursor
    }
}
