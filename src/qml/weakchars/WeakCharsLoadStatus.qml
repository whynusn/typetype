// WeakCharsLoadStatus.qml — 薄弱字加载三态（ADR-629）
//
// 查询走 worker 异步往返，此前页面只有“模型为空”一个判据：
// 未回包时空态先亮（把“还没查完”说成“无记录”），失败无信号
// 到 QML、与空态同貌或静默保留旧列表。本组件持有三态状态位
// 与 loading / error 两行渲染，页面只做接线（派发 / 成功 /
// 失败三处各调一个方法）；空态本体仍在页面（位置在列表之后），
// 可见条件绑本组件的 showEmptyState——只认“成功回包且为空”。
//
// 失败时旧列表由页面保留不清空，错误行说明它为何没更新；
// 新一轮派发与成功回包时清错误。错误文案为空时兜底一句，
// 防错误行因空文案整行收起、又退回与空态同貌。
import QtQuick 2.15
import QtQuick.Layouts 1.15
import RinUI

ColumnLayout {
    id: root
    spacing: 4

    property bool loading: false
    property bool loadedOnce: false
    property string errorMessage: ""
    // 页面以绑定供给模型条数（调用时刻现取，不缓存）。
    property int modelCount: 0
    readonly property bool showEmptyState: loadedOnce
        && errorMessage.length === 0 && modelCount === 0

    function beginLoad() {
        loading = true;
        errorMessage = "";
    }

    function finishLoad() {
        loading = false;
        loadedOnce = true;
        errorMessage = "";
    }

    function failLoad(message) {
        loading = false;
        errorMessage = typeof message === "string" && message.length > 0
            ? message.slice(0, 2000) : qsTr("薄弱字加载失败");
    }

    // 加载转圈——占位固定 20px，出现/消失不推挤列表
    // （ADR-451 键盘刷新转圈同款）；无文字，布局自己说话（R1）。
    Item {
        Layout.fillWidth: true
        Layout.preferredHeight: 20

        BusyIndicator {
            Accessible.name: qsTr("正在加载薄弱字…")
            objectName: "weakCharsLoadingIndicator"
            anchors.centerIn: parent
            width: 16
            height: 16
            running: root.loading
            visible: running
        }
    }

    // 查询失败反馈——失败信号带文案，接一个错误行；无错误时
    // 整行收起，不占位（ADR-471 键盘刷新错误行同款：Caption +
    // systemCriticalColor + 可见条件绑文案长度）。R2 例外：
    // 错误行动项，文案本身就是反馈，不可删。
    Text {
        objectName: "weakCharsErrorText"
        Layout.fillWidth: true
        visible: root.errorMessage.length > 0
        announceOnChange: true
        announcePriority: Accessible.Assertive
        text: root.errorMessage
        typography: Typography.Caption
        color: Theme.currentTheme.colors.systemCriticalColor
        wrapMode: Text.Wrap
    }
}
