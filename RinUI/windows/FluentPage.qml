import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 2.15
import QtQuick.Window 2.15
import "../themes"
import "../components"
import "../windows"

// 内容层 / Content Area
Page {
    id: fluentPage
    default property alias content: container.data
    property alias contentHeader: headerContainer.data
    // Backward compatibility for apps that still assign `pageFooter: Item { ... }`.
    property alias pageFooter: fluentPage.footer
    property alias customHeader: headerRow.data
    property alias extraHeaderItems: extraHeaderRow.data
    property int radius: Theme.currentTheme.appearance.windowRadius
    property int wrapperWidth: 1000
    horizontalPadding: 56
    bottomPadding: 24
    // StackView.onRemoved: destroy()
    spacing: 0
    property alias contentSpacing: container.spacing


    // 头部 / Header //
    header: Item {
        height: fluentPage.title !== "" ? 36 + 44 : 0

        RowLayout {
            id: headerRow
            width: Math.min(fluentPage.width - fluentPage.horizontalPadding * 2, fluentPage.wrapperWidth)  // 限制最大宽度
            anchors.horizontalCenter: parent.horizontalCenter
            height: parent.height

            Text {
                // ADR-802：页面大标题是全页一级标题（Title 字级在
                // 别处是统计数字，不能靠字级自动判定，见 Text.qml）。
                Accessible.role: Accessible.Heading
                // anchors.left: parent.left
                // anchors.bottom: parent.bottom
                Layout.alignment: Qt.AlignLeft | Qt.AlignBottom
                typography: Typography.Title
                text: fluentPage.title
                visible: fluentPage.title !== ""  // 标题
            }

            Row {
                id: extraHeaderRow
                spacing: 4
                Layout.alignment: Qt.AlignRight | Qt.AlignBottom
            }
        }
    }


    background: Item {}

    // ADR-813（WCAG 2.4.11 焦点不被遮挡）：页面 Flickable 此前
    // 不把 Tab 获焦的后代滚回视口（ADR-791 只收了三处局部
    // 滚动容器，漏了五页共用的本组件）——设置页 Tab 到折叠
    // 线以下的控件时焦点整个落在视口外（离屏探针：视口高
    // 359、焦点 y=1352、contentY 纹丝不动）。页眉在
    // Flickable 之外（Page.header），视口即未遮挡区；获焦
    // 后代最小滚动进视口（口径同 ADR-791 ensureVisibleY：
    // 已完整可见不动、出界最小滚动、项比视口高时部分可见
    // 不动/完全出界贴上沿、两端钳制），上下各留 4px 给
    // 焦点环（环在控件外扩 2px，贴边会被 clip 裁掉）。
    // 弹窗/菜单内焦点不在 Flickable 子树内，不触发；页眉
    // 附加项同理（页眉恒可见）。窗口引用先落到本页属性再
    // 给 Connections（Connections 不是 Item，作用域里没有
    // Window 附加属性，见 AGENTS.md 陷阱）。
    property var _focusWindow: Window.window

    function _ensureFocusVisible() {
        if (!fluentPage.visible || !fluentPage._focusWindow)
            return
        var item = fluentPage._focusWindow.activeFocusItem
        if (!item || item === fluentPage)
            return
        var ancestor = item.parent
        var depth = 0
        while (ancestor && ancestor !== contentFlickable && depth < 64) {
            ancestor = ancestor.parent
            depth++
        }
        if (ancestor !== contentFlickable)
            return
        var viewport = contentFlickable.height
        if (!(viewport > 0) || !(item.height > 0))
            return
        var top = item.mapToItem(contentFlickable.contentItem, 0, 0).y - 4
        var height = item.height + 8
        if (!isFinite(top) || !isFinite(height))
            return
        var current = contentFlickable.contentY
        var target = current
        if (height >= viewport) {
            if (top + height <= current || top >= current + viewport)
                target = top
        } else if (top < current) {
            target = top
        } else if (top + height > current + viewport) {
            target = top + height - viewport
        }
        var maxY = Math.max(0, contentFlickable.contentHeight - viewport)
        contentFlickable.contentY = Math.max(0, Math.min(maxY, target))
    }

    Connections {
        target: fluentPage._focusWindow
        function onActiveFocusItemChanged() {
            fluentPage._ensureFocusVisible()
        }
    }

    // 页面切回可见时焦点可能已停在折叠线以下（焦点变化时
    // 本页不可见被上面的 visible 守卫挡掉），补查一次。
    onVisibleChanged: {
        if (visible)
            Qt.callLater(fluentPage._ensureFocusVisible)
    }

    Flickable {
        id: contentFlickable
        anchors.fill: parent
        clip: true
        ScrollBar.vertical: ScrollBar {}

        // ADR-830：页面翻页键——长页面（设置页 contentH
        // 4046、视口 623）此前只有 Tab 获焦跟随滚动
        // （ADR-813），PageUp/PageDown/Home/End 无人接，
        // 键盘用户只能逐个 Tab 走遍每个控件（探针实证
        // 四键 contentY 纹丝不动）。口径同应用侧
        // FocusScroll.handleScrollKey/keyScrollY（翻页
        // 步长视口 90% 保留一行上下文、两端钳制、Alt/
        // Meta 不吞、Ctrl/Shift/无修饰同义）；vendored
        // 库不反向依赖应用 helpers（ADR-813 同款内联）。
        // 控件先接受的键不冒泡到这里（探针实证：
        // ComboBox/TextField 的 Home/End、ListView/
        // 历史表的翻页键自有处理），无人接的键
        // （ComboBox/TextField 的 PageUp/PageDown）
        // 落到页面只滚页面、控件状态不变。上下键不碰。
        Keys.onPressed: function(event) {
            if ((event.modifiers & (Qt.AltModifier | Qt.MetaModifier)) !== 0)
                return
            var viewport = contentFlickable.height
            var maxY = Math.max(0, contentFlickable.contentHeight - viewport)
            var page = viewport > 0 ? Math.max(48, viewport * 0.9) : 48
            var target = contentFlickable.contentY
            if (event.key === Qt.Key_PageDown)
                target += page
            else if (event.key === Qt.Key_PageUp)
                target -= page
            else if (event.key === Qt.Key_Home)
                target = 0
            else if (event.key === Qt.Key_End)
                target = maxY
            else
                return
            contentFlickable.contentY = Math.max(0, Math.min(maxY, target))
            event.accepted = true
        }
        // +8：末项获焦时焦点环下沿的滚动余量（ADR-813，
        // 否则 contentY 钳到上限时环底边贴视口边被裁）。
        contentHeight: container.height + 18 + headerContainer.height + 8

        // ADR-824：此前 width: fluentPage.width——本 Row 在
        // Flickable 内，Flickable 已被 Page 的 leftPadding
        // （默认 56，个人中心/载文页 20）偏移，再取整页宽
        // 右缘就宽出窗口 padding-5px（默认档 51px，历轮
        // 探针残差）。当前无页面用 contentHeader、Row 高 0
        // 且 Flickable clip，无可见溢出；但一旦放入内容，
        // 右段会被裁且无横向滚动可达。改与内容列同 x 同宽，
        // 头部与正文左右缘对齐（wrapperWidth 封顶居中时同理）。
        Row {
            id: headerContainer
            objectName: "fluentPageHeaderContainer"
            x: container.x
            width: container.width
        }

        ColumnLayout {
            id: container
            y: headerContainer.height + 18
            x: (parent.width - width) / 2
            width: Math.min(fluentPage.width - fluentPage.horizontalPadding * 2, fluentPage.wrapperWidth)
            spacing: 14
        }
    }

    // anchors.fill: parent
}
