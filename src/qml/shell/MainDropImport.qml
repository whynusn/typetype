import QtQuick 2.15
import "../upload"

// MainDropImport.qml — 全窗口拖放导入（ADR-842）
// ADR-841 的拖放区只覆盖导入文本页：应用默认停在跟打页，
// 把 .txt 拖到窗口上仍毫无反应，用户得先自己找到导入页
// 才拖得进去。本组件把同一 UploadDropArea 提升到窗口级
// （Main 的 freeContainer 覆盖全窗，含导航栏）：任意页
// 拖入 .txt，覆盖层整窗描边 + 文档图标（无提示文字，
// R2）；松手先 push 导入文本页、再调桥接
// loadDroppedTextFile 走既有预览回流。顺序不可换：导入页
// onActiveChanged 会清表单，先激活清完、后回流填预览；
// 已在导入页时 push 是 NavigationView 的同页早退（不
// 触发 active 切换），表单不被清、预览直接填。push 后
// 核对 currentPage 真到了导入页才调桥接——页面创建失败
// 时预览信号无人接收，不白读文件、不把 filePath 写进
// 隐藏的缓存页。页级 DropArea 已移除，窗口级是唯一
// 拖放区，不存在双触发。DropArea 不吃点击，全窗覆盖
// 不挡任何按钮/输入框。
UploadDropArea {
    id: root

    // Main 注入的 NavigationView（root.navigationView 别名）。
    property var navigationView: null

    anchors.fill: parent
    z: 9999

    onFileDropped: function(url) {
        if (!appBridge
                || typeof appBridge.loadDroppedTextFile !== "function")
            return;
        var uploadPage = Qt.resolvedUrl("../pages/UploadTextPage.qml");
        if (root.navigationView)
            root.navigationView.push(uploadPage);
        if (root.navigationView
                && root.navigationView.currentPage !== uploadPage.toString())
            return;
        appBridge.loadDroppedTextFile(url);
    }
}
