// HubRepoDialogs.qml — 载文中心订阅管理对话框组子系统（Phase 4-part24）
// 从 TextLoadHubPage.qml 抽出：页面此前最后三块内联对话框——订阅源配置
// （RepoConfigDialog）、源详情（SourceInfoDialog）、我的订阅
// （SubscriptionsDialog）整体迁入，行为逐字保留。页面只留实例与
// 一个信号接线，对话框区至此全部组件化（添加订阅见 HubAddRepoDialog、
// 本地文章管理见 HubDeleteArticleDialog / HubRenameArticleDialog、
// 进度恢复见 HubProgressRestoreDialog）。
//
// 三个对话框的互联接线随本体一并迁入组件内，不再散落在页面：
//   源详情「管理该源」与我的订阅每行「管理」都先给订阅源配置
//   对话框写 repoId / repoUrl 再打开（原页面两处接线体逐字相同，
//   收敛为 openRepoConfig 一次调用）；
//   我的订阅「添加订阅」不是本组本职（打开的是添加订阅对话框），
//   故只发 addRepoRequested 信号，由页面接线打开 addRepoDialog。
//
// 打开入口（页面 / 左栏以方法调用，不再直写对话框 id 与字段）：
//   openRepoConfig(repoId, url, focusTrust, focusTakenDown)：源组头「管理该源」与上述两路
//     管理入口的统一打开路径（字段赋值顺序与原接线一致：
//     先 repoId 后 repoUrl，再 open()；focusTrust 为真时打开后定位到
//     信任行，见 HCI H2，缺省为假；focusTakenDown 为真时高亮「已下架
//     的源」一节，见 HCI H10，缺省为假）；
//   openSourceInfo(authority, sourceLabel, sourceType, repoId, repoUrl,
//     rightsLicense, rightsProvenance, rightsStatus, claimedBy)：
//     开源文库条目来源信息入口（页面仍在左栏处理器里按 authority
//     查条目、取 _source_label / _source_type / _repo_id / _repo_url /
//     _rights_* / _claimed_by 回退，查不到条目时各字段回退 authority / ""，与原内联一致，
//     查条目本身不是对话框本职，故留在页面）；
//   openSubscriptions()：我的订阅列表入口（原 subscriptionsDialog.open()）。
//
// 约定说明：三个对话框本体仍直接走全局 appBridge（components/ 下
// 对话框的既有惯例，与 HubAddRepoDialog 的桥接约定一致），本组件
// 不新增 bridge 属性、不调桥接方法、不读页面函数与选中项；对话框
// 自身的启用 / 信任 / 删除 / 刷新覆盖操作仍在各自本体里。
import QtQuick 2.15
import "../components"

Item {
    id: root

    // 我的订阅「添加订阅」（页面接线打开 addRepoDialog）。
    signal addRepoRequested()

    // 统一管理入口：先写 repoId / repoUrl，再打开订阅源配置对话框。
    // HCI H2（ADR-426）：focusTrust 为真时配置弹窗打开后定位到信任行
    // （高亮 + 聚焦「信任」按钮）；缺省为假，保持原行为。
    // HCI H10（ADR-434）：focusTakenDown 为真时高亮「已下架的源」一节
    // （从「我的订阅」已下架徽章点进来）；缺省为假。
    function openRepoConfig(repoId, url, focusTrust, focusTakenDown) {
        // ADR-725：url 是订阅身份，只认非空真字符串整串；repoId
        // 可为空（manifest 无 repo_id / 拉取失败的订阅合法为空），
        // 只拒非字符串与超长。畸形不写字段不开窗。
        if (typeof repoId !== "string" || repoId.length > 4096
                || typeof url !== "string" || !url || url.length > 4096)
            return
        repoConfigDialog.repoId = repoId
        repoConfigDialog.repoUrl = url
        repoConfigDialog.focusTrust = focusTrust === true
        repoConfigDialog.focusTakenDown = focusTakenDown === true
        repoConfigDialog.open()
    }

    // 源详情入口：九字段一次写齐再打开（页面供给已回退后的取值）。
    function openSourceInfo(authority, sourceLabel, sourceType, repoId, repoUrl,
                            rightsLicense, rightsProvenance, rightsStatus, claimedBy) {
        function str(v) {
            return typeof v === "string" ? v.slice(0, 4096) : ""
        }
        authority = str(authority); sourceLabel = str(sourceLabel)
        sourceType = str(sourceType); repoId = str(repoId)
        repoUrl = str(repoUrl); rightsLicense = str(rightsLicense)
        rightsProvenance = str(rightsProvenance)
        rightsStatus = str(rightsStatus); claimedBy = str(claimedBy)
        sourceInfoDialog.authority = authority
        sourceInfoDialog.sourceLabel = sourceLabel
        sourceInfoDialog.sourceType = sourceType
        sourceInfoDialog.repoId = repoId
        sourceInfoDialog.repoUrl = repoUrl
        sourceInfoDialog.rightsLicense = rightsLicense || ""
        sourceInfoDialog.rightsProvenance = rightsProvenance || ""
        sourceInfoDialog.rightsStatus = rightsStatus || ""
        sourceInfoDialog.claimedBy = claimedBy || ""
        sourceInfoDialog.open()
    }

    // 我的订阅列表入口。
    function openSubscriptions() {
        subscriptionsDialog.open()
    }

    // 订阅源配置弹窗（开源文库源组头「管理该源」入口）。
    RepoConfigDialog {
        id: repoConfigDialog
    }

    // 源详情弹窗（类型 / 健康状态 / 刷新频率覆盖）。
    SourceInfoDialog {
        id: sourceInfoDialog
        onManageRepoRequested: function(repoId, url) {
            root.openRepoConfig(repoId, url)
        }
    }

    // 我的订阅：订阅级列表（含无条目组的订阅），每行进 RepoConfigDialog。
    SubscriptionsDialog {
        id: subscriptionsDialog
        onManageRequested: function(repoId, url, focusTrust, focusTakenDown) {
            root.openRepoConfig(repoId, url, focusTrust, focusTakenDown)
        }
        onAddRequested: root.addRepoRequested()
    }
}
