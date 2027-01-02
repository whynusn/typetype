import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 2.15
import "../../themes"
import "../../components"


Dialog {
    id: root

    property bool titleBarVisible: false

    anchors.centerIn: Overlay.overlay  // Center in the overlay
    closePolicy: Popup.NoAutoClose  // 更符合fds规范

    // ADR-823（本地修改 34）：窗高 ≤640 时 chrome 紧凑化——200%×520
    // 最小窗高下上下 padding 48 + 页脚 101 + 标题 58+间距 12 = 219，
    // 占弹窗高 496 的 44%，源详情滚动视口只剩 102px。紧凑档上下
    // padding 16、标题间距 8（页脚 padding 同步见 DialogButtonBox），
    // 共还给内容约 44px；窗高 >640（含 100%×700 基线）几何不变。
    readonly property bool _compactChrome:
        Overlay.overlay ? Overlay.overlay.height <= 640 : false

    padding: 24
    topPadding: _compactChrome ? 16 : 24
    bottomPadding: _compactChrome ? 16 : 24
    // ADR-821（本地修改 32）：上限随文字倍率且不超 overlay 留边——
    // 此前固定 600 上限，200% 时内容隐式宽超限、弹窗被 overlay
    // 钳成满窗宽（560 窗 x=0 无边距），内容仍溢出被裁。
    implicitWidth: Math.max(Utils.dialogMinimumWidth,
        Math.min(implicitContentWidth + 48,
                 Utils.dialogMaximumWidth * Utils.textScale,
                 Overlay.overlay ? Overlay.overlay.width - 24
                                 : Utils.dialogMaximumWidth * Utils.textScale))
    // ADR-822（本地修改 33）：隐式高同样不超 overlay 留边——此前
    // 只有宽度钳制，200%×520 最小窗高下发现 Hub / 字体管理隐式高
    // 527/584 超窗，弹窗被钳成满高（y=0 无边距）。显式 height 的
    // 弹窗不受影响；内容超高由各弹窗内滚动区承接。
    implicitHeight: Math.min(
        implicitContentHeight + topPadding + bottomPadding
            + (header ? header.implicitHeight : 0)
            + (footer ? footer.implicitHeight : 0),
        Overlay.overlay ? Overlay.overlay.height - 24
                        : implicitContentHeight + topPadding + bottomPadding
                          + (header ? header.implicitHeight : 0)
                          + (footer ? footer.implicitHeight : 0))

    contentItem: ColumnLayout {
        spacing: root._compactChrome ? 8 : 12
        Text {
            Accessible.ignored: true // ADR-798：控件内层标签，名字由控件本体承载，避免重复播报
            Layout.fillWidth: true
            typography: Typography.Subtitle
            text: root.title
        }
    }


    header: Item {}

    // 定制footer
    footer: DialogButtonBox {
        id: buttonBox
        standardButtons: root.standardButtons
    }

    // 背景 + 阴影：阴影是背景矩形的独立兄弟项（z 在下），背景矩形本身
    // 不再挂 layer.effect。离屏渲染画不出 layer 层时，背景仍不透明；
    // 见 RinUI/LOCAL_MODIFICATIONS.md 修改 8。
    background: Item {
        anchors.fill: parent

        Shadow {
            style: "dialog"
            source: backgroundRect
        }

        Rectangle {
            id: backgroundRect
            anchors.fill: parent
            color: Theme.currentTheme.colors.backgroundAcrylicColor
            border.color: Theme.currentTheme.colors.windowBorderColor
            border.width: 1
            radius: Theme.currentTheme.appearance.windowRadius

            Behavior on color {
                ColorAnimation {
                    duration: Utils.animationDuration(Utils.backdropEnabled ? 0 : 150)
                }
            }
        }
    }

    Overlay.modal: Rectangle {
        color: Theme.currentTheme.colors.backgroundSmokeColor
    }

    // 动画 / Animation //
    enter: Transition {
        ParallelAnimation {
            NumberAnimation {
                target: root
                property: "opacity"
                from: 0
                to: 1
                duration: Utils.animationDuration(Utils.appearanceSpeed)
                easing.type: Easing.InOutQuart
            }
            NumberAnimation {
                target: root
                property: "scale"
                from: 1.1
                to: 1
                duration: Utils.animationDuration(Utils.animationSpeedMiddle)
                easing.type: Easing.OutQuint
            }
        }
    }

    exit: Transition {
        ParallelAnimation {
            NumberAnimation {
                target: root
                property: "opacity"
                from: 1
                to: 0
                duration: Utils.animationDuration(100)
                easing.type: Easing.InOutQuart
            }
            NumberAnimation {
                target: root
                property: "scale"
                from: 1
                to: 1.1
                duration: Utils.animationDuration(Utils.animationSpeedMiddle)
                easing.type: Easing.OutQuint
            }
        }
    }
}
