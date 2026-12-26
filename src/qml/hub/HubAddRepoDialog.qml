// HubAddRepoDialog.qml — 载文中心添加订阅对话框子系统（Phase 4-part19）
// 从 TextLoadHubPage.qml 抽出：添加订阅 Dialog 本体整体迁入，含订阅
// Connections 三路（reposLoadFailed / reposChanged /
// repoManifestPreviewed）与 URL 输入、预览、目录仓库列表、错误提示
// 全部 UI，行为逐字保留。页面只留实例与信号接线，仍以
// addRepoDialog.open() 打开（RepoEntriesPanel 的 onAddRepoRequested 与
// HubRepoDialogs 转发的 SubscriptionsDialog onAddRequested 入口不变）。
//
// 信号与原内联实现一一对应（页面接线同步执行）：
//   subscriptionAddedRequested(url, name)：订阅添加成功（原写页面
//     statusMessage 并发成功通知；_awaitingAdd 守卫仍在组件内；目录直加行
//     自 HCI H1 起经 _markDirSubscribed 同样发此信号，见 ADR-425；
//     HCI H2（ADR-426）起带 url/name：页面据此查新订阅 trust_state，
//     pending 时改发信任引导 toast。URL 输入路径的 name 为 ""，页面
//     以 getRepos() 摘要的 name 回退）。
//   HCI H3（ADR-427）：URL 输入提交改走 _submitUrl()——先校验再提交；
//     对话框的「确定」按钮是自定义 footer 里的 ActionRole 按钮（见文件尾），
//     校验不通过时不调 accept()，对话框不关闭；onAccepted 只作兜底，
//     同样经 _submitUrl() 且有 _awaitingAdd 幂等守卫防重复提交。
//   previewStartedRequested / previewFinishedRequested：预览请求发出 /
//     结果到达（原置页面 repoManifestPreviewLoading 真 / 假；结果到达
//     的信号先于 _error / _preview 回写发射，与原先置标志的顺序一致）。
// 约定说明：对话框自身的 addRepo / previewRepoManifest 调用走 bridge
// 属性（页面供给 appBridge），这是对话框的本职操作，与 components/ 下
// RepoConfigDialog 直接走 appBridge 的惯例一致；页面级副作用一律走
// 信号，不直写页面属性、不调页面函数。失败重开（onReposLoadFailed 内
// root.open()）是对话框自身行为，留在组件内。
import QtQuick 2.15
import QtQuick.Controls 2.15 as QQC
import QtQuick.Layouts 1.15
import RinUI

Dialog {
    id: root
    objectName: "addRepoDialog"
    title: qsTr("添加订阅")
    modal: true
    // HCI H3（ADR-427）：不用标准按钮——标准「确定」点下即 accept()，
    // onAccepted 里拦不住关闭（实测：accept() 在发 accepted 信号后才关窗，
    // 信号里再 open() 也无用；见 ADR-427「已核实」）。改用自定义 footer：
    // 「确定」是 ActionRole 按钮，校验通过才显式 accept()。
    standardButtons: Dialog.NoButton
    // HCI H9（ADR-433）：打开即获焦点——键盘用户不用先点框内控件
    // 就能 Tab 进对话框、Esc 关对话框（见下 closePolicy）。
    focus: true
    // HCI H9（ADR-433）：RinUI Dialog 默认 closePolicy 是 NoAutoClose，
    // Esc 不关窗（附录项 5 已核实，见 ADR-433）。注意 Dialog 是 Popup
    // 不是 Item，不能直接挂 Keys（会报 "Could not attach Keys property
    // ... is not an Item"）；Esc 只靠 closePolicy + 内容根的 Keys 兜底。
    closePolicy: QQC.Popup.CloseOnEscape
    property string _error: ""
    property bool _awaitingAdd: false
    // ADR-439（R4 第三遍）：预览进行中——预览按钮禁用防重复点，转圈占位。
    property bool _previewing: false
    property string _awaitingUrl: ""  // HCI H2：URL 输入路径待确认的订阅地址
    // ADR-853：拖入/粘贴仓库链接的预填地址——openWithUrl
    // 写入、onOpened 消费（填框 + 自动预览），普通 open()
    // 不带预填、行为逐字不变。
    property string _prefillUrl: ""
    // ADR-864 多仓库链接确认队列：拖放/粘贴/命令行给的
    // 多个链接逐个预填预览确认（与文本导入队列同口径）。
    // 对话框已打开（或提交在飞、队列非空）时新到的链接
    // 进 _urlQueue 排队，不打断当前确认；关窗（确认提交
    // /取消/Esc）推进下一个。提交后对话框先关、结果后
    // 到：_advanceAfterAdd 表示等添加结果再推进——成功
    // 打开下一个，失败重开当前（队列暂停，用户再关窗
    // 才推进）；结果 60 秒不到超时推进不堵死队列。
    property var _urlQueue: []
    property bool _advanceAfterAdd: false
    // 队列占用标志：分发层同步连发多个链接时，第一个
    // open() 的 opened 还没置位（探针实证第二个会覆盖
    // 第一个预填），靠本标志判定「队列正在走」；队列
    // 排空关窗后清零，手动打开不置位。
    property bool _queueActive: false
    property var _preview: null
    property var _directoryRepos: []

    // 桥接（页面以 bridge: appBridge 供给；对话框自身 addRepo /
    // previewRepoManifest 调用的接收方；订阅 Connections 的 target
    // 直接走 appBridge，见下）。
    property var bridge: null

    // 订阅添加成功（原写页面 statusMessage 并发成功通知，页面接线执行；
    // HCI H2 起带 url/name，见文件头信号说明）。
    signal subscriptionAddedRequested(string url, string name)
    // 浏览注册表（页面接线打开 HubRegistryDiscoveryDialog）。
    signal discoveryRequested()
    // 预览请求发出 / 预览结果到达（原置页面 repoManifestPreviewLoading
    // 真 / 假，页面接线执行；本组件内只维护 _error / _preview /
    // _directoryRepos 三项自身状态）。
    signal previewStartedRequested()
    signal previewFinishedRequested()

    // 目录行订阅状态机（HCI H1，见 ADR-425）：url → "subscribing" |
    // "subscribed" | "failed"；_dirSubErrors 存失败行展示文案；var 对象
    // 改写时整体克隆重赋（见 HubRegistryDiscoveryDialog 同款约定）。
    property var _dirSubStates: ({})
    property var _dirSubErrors: ({})

    // ADR-725：同发现页——URL 键只认非空真字符串整串，状态表克隆
    // 走无原型对象（"__proto__" 赋值不丢状态），读侧 hasOwnProperty
    // 防原型键命中，状态值白名单、错误文案只认真字符串。
    function _validUrl(url) {
        return typeof url === "string" && url.length > 0 && url.length <= 4096
    }

    function _cloneMap(map) {
        var m = Object.create(null)
        if (map && typeof map === "object" && !(Array.isArray(map) || Object.prototype.toString.call(map) === "[object V4Sequence]")) {
            var keys = Object.keys(map)
            for (var i = 0; i < keys.length && i < 10000; i++)
                m[keys[i]] = map[keys[i]]
        }
        return m
    }

    function _dirSubState(url) {
        if (!root._validUrl(url)
                || !Object.prototype.hasOwnProperty.call(
                    root._dirSubStates, url))
            return ""
        var v = root._dirSubStates[url]
        return v === "subscribing" || v === "subscribed" || v === "failed"
            ? v : ""
    }

    function _dirSubError(url) {
        if (!root._validUrl(url)
                || !Object.prototype.hasOwnProperty.call(
                    root._dirSubErrors, url))
            return ""
        var v = root._dirSubErrors[url]
        return typeof v === "string" ? v : ""
    }

    function _setDirSubState(url, state) {
        if (!root._validUrl(url)) return
        if (state !== "" && state !== "subscribing"
                && state !== "subscribed" && state !== "failed") return
        var m = root._cloneMap(root._dirSubStates)
        if (state === "") delete m[url]
        else m[url] = state
        root._dirSubStates = m
    }

    function _setDirSubError(url, message) {
        if (!root._validUrl(url) || typeof message !== "string") return
        var m = root._cloneMap(root._dirSubErrors)
        if (message === "") delete m[url]
        else m[url] = message.slice(0, 2000)
        root._dirSubErrors = m
    }

    function _dirSubscribeButtonText(entry) {
        var ok = entry && typeof entry === "object" && !(Array.isArray(entry) || Object.prototype.toString.call(entry) === "[object V4Sequence]")
        var label = ok
            ? ((typeof entry.label === "string" && entry.label)
               || (typeof entry.url === "string" && entry.url) || "") : ""
        var s = root._dirSubState(ok ? entry.url : "")
        if (s === "subscribing") return label + qsTr("（正在订阅…）")
        if (s === "subscribed") return label + qsTr("（已订阅）")
        return label
    }

    function _subscribeDirRepo(url) {
        if (!root.bridge || typeof root.bridge.addRepo !== "function"
                || !root._validUrl(url)) return
        if (root._dirSubState(url) === "subscribing"
                || root._dirSubState(url) === "subscribed") return
        root._setDirSubError(url, "")
        root._setDirSubState(url, "subscribing")
        try {
            root.bridge.addRepo(url)
        } catch (e) {
            root._setDirSubError(url, qsTr("订阅失败"))
            root._setDirSubState(url, "failed")
        }
    }

    function _markDirSubscribed(url) {
        if (root._dirSubState(url) === "subscribing") {
            root._setDirSubState(url, "subscribed")
            root.subscriptionAddedRequested(url, root._dirRepoName(url))
        }
    }

    // 目录行展示名（HCI H2）：按 URL 在预览目录里找 label，找不到回 ""。
    function _dirRepoName(url) {
        if (!root._validUrl(url) || !(Array.isArray(root._directoryRepos) || Object.prototype.toString.call(root._directoryRepos) === "[object V4Sequence]"))
            return ""
        var n = Math.min(root._directoryRepos.length, 5000)
        for (var i = 0; i < n; i++) {
            var e = root._directoryRepos[i]
            if (e && typeof e === "object" && e.url === url)
                return typeof e.label === "string" ? e.label : ""
        }
        return ""
    }

    // ADR-850/851：GitHub 仓库主页/clone/blob/tree、Gitee/
    // GitLab blob/tree 地址转 raw manifest 地址，与后端
    // normalize_repo_subscription_url 同口径（后端还会再转
    // 一次兜底；这里先转是为了提交前校验与 _awaitingUrl
    // 等待匹配都按规范形走）。转不了的原样返回，交
    // _urlValidationError 拒绝。GitHub 主页形默认分支未知
    // 用 HEAD（download_url 同形）；Gitee raw 无 HEAD 写法、
    // GitLab 项目可嵌套子组，两家主页/clone 形不猜。
    function _normalizeRepoUrl(u) {
        var s = (typeof u === "string" ? u : "").trim()
        if (s.length === 0 || s.length > 4096 || /[\s\u0000-\u001f\u007f]/.test(s))
            return s
        var reserved = ["about","account","collections","contact",
            "customer-stories","dashboard","enterprise","events",
            "explore","features","gist","import","issues","join",
            "login","logout","marketplace","new","notifications",
            "orgs","pricing","pulls","readme","search","security",
            "settings","signup","site","sponsors","team","topics",
            "trending","users"]
        function pair(owner, repo) {
            if (repo.slice(-4) === ".git") repo = repo.slice(0, -4)
            if (reserved.indexOf(owner.toLowerCase()) >= 0) return null
            if (!/^[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?$/.test(owner)
                    || owner.length > 39) return null
            if (repo === "" || repo === "." || repo === ".."
                    || !/^[A-Za-z0-9._-]+$/.test(repo)
                    || repo.length > 100) return null
            return [owner, repo]
        }
        var m = s.match(/^git@github\.com:([^\/]+)\/([^\/]+)\/?$/)
        if (m) {
            var cp = pair(m[1], m[2])
            return cp ? "https://raw.githubusercontent.com/" + cp[0]
                + "/" + cp[1] + "/HEAD/ott-repo.json" : s
        }
        m = s.match(/^ssh:\/\/git@github\.com\/([^\/]+)\/([^\/]+)\/?$/)
        if (m) {
            var sp = pair(m[1], m[2])
            return sp ? "https://raw.githubusercontent.com/" + sp[0]
                + "/" + sp[1] + "/HEAD/ott-repo.json" : s
        }
        var segOk2 = function (x) {
            return x !== "." && x !== ".."
                && /^[A-Za-z0-9._~+@%()-]+$/.test(x)
        }
        function blobTree(raw, kind, rest) {
            if (kind === "blob" && rest.length >= 2
                    && rest[rest.length - 1] === "ott-repo.json"
                    && /^[A-Za-z0-9._~+@-]+$/.test(rest[0])
                    && rest[0] !== "." && rest[0] !== ".."
                    && rest.slice(1).every(segOk2))
                return raw + "/" + rest.join("/")
            if (kind === "tree" && rest.length >= 1
                    && /^[A-Za-z0-9._~+@-]+$/.test(rest[0])
                    && rest[0] !== "." && rest[0] !== ".."
                    && rest.slice(1).every(segOk2))
                return raw + "/" + rest.join("/") + "/ott-repo.json"
            return null
        }
        m = s.match(/^https?:\/\/gitee\.com\/([^\/?#]+)\/([^\/?#]+)\/(blob|tree)\/([^?#]+)$/)
        if (m) {
            var gReserved = ["about","api","explore","help",
                "login","search","signup"]
            if (gReserved.indexOf(m[1].toLowerCase()) >= 0
                    || !/^[A-Za-z0-9][A-Za-z0-9_-]*$/.test(m[1])
                    || m[1].length > 64
                    || m[2] === "." || m[2] === ".."
                    || !/^[A-Za-z0-9._-]+$/.test(m[2])
                    || m[2].length > 100)
                return s
            var gRest = m[4].split("/").filter(function (x) { return x !== "" })
            var gRaw = blobTree("https://gitee.com/" + m[1] + "/" + m[2]
                + "/raw", m[3], gRest)
            return gRaw === null ? s : gRaw
        }
        m = s.match(/^https?:\/\/gitlab\.com\/(.+?)\/-\/(blob|tree)\/([^?#]+?)(?:\?ref_type=(?:heads|tags))?(?:#L[0-9]+(?:-L[0-9]+)?)?$/)
        if (m) {
            var proj = m[1].split("/")
            if (proj.length < 2 || !proj.every(function (x) {
                    return x !== "." && x !== ".."
                        && /^[A-Za-z0-9._-]+$/.test(x) && x.length <= 255
                }))
                return s
            var lRest = m[3].split("/").filter(function (x) { return x !== "" })
            var lRaw = blobTree("https://gitlab.com/" + proj.join("/")
                + "/-/raw", m[2], lRest)
            return lRaw === null ? s : lRaw
        }
        m = s.match(/^https?:\/\/(?:www\.)?github\.com\/([^\/?#]+)\/([^\/?#]+)(\/[^?#]*)?(?:[?#].*)?$/)
        if (!m) return s
        var pr = pair(m[1], m[2])
        if (!pr) return s
        var raw = "https://raw.githubusercontent.com/" + pr[0] + "/" + pr[1]
        var rest = (m[3] || "").split("/").filter(function (x) { return x !== "" })
        if (rest.length === 0)
            return raw + "/HEAD/ott-repo.json"
        if (/[?#]/.test(s)) return s
        var segOk = function (x) {
            return x !== "." && x !== ".."
                && /^[A-Za-z0-9._~+@%()-]+$/.test(x)
        }
        if (rest[0] === "blob" && rest.length >= 3
                && rest[rest.length - 1] === "ott-repo.json"
                && /^[A-Za-z0-9._~+@-]+$/.test(rest[1])
                && rest.slice(2).every(segOk))
            return raw + "/" + rest.slice(1).join("/")
        if (rest[0] === "tree" && rest.length >= 2
                && /^[A-Za-z0-9._~+@-]+$/.test(rest[1])
                && rest.slice(2).every(segOk))
            return raw + "/" + rest.slice(1).join("/") + "/ott-repo.json"
        return s
    }

    // HCI H3（ADR-427）：订阅地址前端校验——空输入与格式非法在提交前拦住，
    // 不再静默关窗。规则（见设计文档 S-03）：以 https:// 开头且以
    // ott-repo.json 结尾（末尾斜杠先去掉，与后端 addRepo 的 rstrip("/")
    // 同口径）。file:// 是后端实支持的本地订阅形态（见
    // ott_repo_manifest.file:// 直读；H2 截图流程即经本对话框重订
    // file:// 演示仓库），与 https:// 同列合法，不因“不是 https”误拦。
    // 后端 addRepo 不做格式校验（任意非空串都入库），格式门禁只在展示层。
    // 返回 "" 表示通过，否则返回要显示的红字文案。
    function _urlValidationError(u) {
        var s = root._normalizeRepoUrl(
            (typeof u === "string" ? u : "").trim()).replace(/\/+$/, "")
        if (s.length === 0)
            return qsTr("请先粘贴订阅地址")
        // ADR-725：整串拒绝——空白/控制字符、超长、无主机段的
        // "https://ott-repo.json" 不得冒充合法订阅地址派发。
        if (s.length <= 4096 && !/[\s\u0000-\u001f\u007f]/.test(s)
                && s.endsWith("ott-repo.json")
                && ((s.indexOf("https://") === 0
                        && /^https:\/\/[^\/]+\/(?:.*\/)?ott-repo\.json$/.test(s))
                    || (s.indexOf("file://") === 0
                        && /^file:\/\/(?:[^\/]+)?\/(?:.*\/)?ott-repo\.json$/.test(s))))
            return ""
        return qsTr("地址格式不对：请粘贴以 ott-repo.json 结尾的订阅地址，或 GitHub 仓库主页地址、Gitee/GitLab 文件页地址")
    }

    // HCI H3：URL 输入的唯一提交入口（「确定」按钮与输入框回车共用；
    // onAccepted 只作兜底）。校验不过写 _error 返回 false，对话框不关闭；
    // 通过则记 _awaitingAdd/_awaitingUrl、调 bridge.addRepo，返回 true。
    // _awaitingAdd 为真时直接返回 false：accept() 触发的 onAccepted 会重入
    // 本函数，守卫保证 addRepo 只发一次；同时提交中的回车/确定不再触发
    // accept()（ADR-439：提交中锁定，见下「确定」按钮与输入框）。
    function _submitUrl() {
        if (root._awaitingAdd) return false
        var u = root._normalizeRepoUrl(addRepoUrlField.text.trim())
        var err = root._urlValidationError(u)
        if (err !== "") {
            root._error = err
            return false
        }
        if (!root.bridge || typeof root.bridge.addRepo !== "function")
            return false
        root._error = ""
        root._awaitingAdd = true
        root._awaitingUrl = u
        try {
            root.bridge.addRepo(u)
        } catch (e) {
            // 派发抛错复位等待标志，否则对话框永久锁定（ADR-725）。
            root._awaitingAdd = false
            root._awaitingUrl = ""
            root._error = qsTr("订阅失败")
            return false
        }
        return true
    }

    // ADR-853：拖入/粘贴仓库链接打开——预填规范形地址，
    // onOpened 填框后自动预览（只预览不自动订阅，确认
    // 与信任门仍归用户）；非串/空串回落普通打开。
    function openWithUrl(url) {
        root._prefillUrl = typeof url === "string" ? url : ""
        root.open()
    }

    // ADR-864：队列推进——取下一个链接预填打开；队列空
    // 只清推进标志。打开前停超时计时（新一轮确认开始）。
    function _advanceUrlQueue() {
        root._advanceAfterAdd = false
        repoQueueTimer.stop()
        if (root._urlQueue.length === 0) {
            root._queueActive = false
            return
        }
        root._queueActive = true
        var next = root._urlQueue[0]
        root._urlQueue = root._urlQueue.slice(1)
        root.openWithUrl(next)
    }

    // ADR-864：新链接到达（openAddRepoRequested）——
    // 对话框空闲直接预填打开；已打开/提交在飞/队列
    // 非空则排队（去重、队列至多 20 个，超限丢弃同
    // 拖放封顶），当前确认不被打断、不被覆盖。
    function _enqueueUrl(url) {
        if (typeof url !== "string" || url === "")
            return
        if (!root.opened && !root._awaitingAdd
                && !root._queueActive
                && root._urlQueue.length === 0) {
            root._queueActive = true
            root.openWithUrl(url)
            return
        }
        if (root._urlQueue.indexOf(url) >= 0
                || root._urlQueue.length >= 20)
            return
        root._urlQueue = root._urlQueue.concat([url])
    }

    // ADR-864：添加结果超时——成功/失败信号 60 秒不到
    // （与快照阶段同口径）清等待态推进队列，不让一个
    // 丢失的结果堵死后面全部链接。
    Timer {
        id: repoQueueTimer
        interval: 60000
        repeat: false
        onTriggered: {
            root._awaitingAdd = false
            root._awaitingUrl = ""
            root._advanceUrlQueue()
        }
    }

    // 预览入口（预览按钮与 ADR-853 预填自动预览共用）：
    // 校验口径与按钮 enabled 同款——空输入/无桥接/预览
    // 中不派发。
    function _startPreview() {
        if (!root.bridge
                || typeof root.bridge.previewRepoManifest !== "function")
            return
        if (addRepoUrlField.text.trim().length === 0 || root._previewing)
            return
        root._error = ""
        root._preview = null
        root._directoryRepos = []
        root._previewing = true
        root.previewStartedRequested()
        try {
            root.bridge.previewRepoManifest(
                root._normalizeRepoUrl(addRepoUrlField.text.trim()))
        } catch (e) {
            root._previewing = false
            root.previewFinishedRequested()
            root._error = qsTr("订阅失败")
        }
    }

    onOpened: {
        // ADR-864：等添加结果期间用户手动打开（无预填）
        // 是接管对话框——作废排队链接，不在用户手输时
        // 突然被队列的下一个覆盖。失败重开在发 open 前
        // 已清 _advanceAfterAdd，不误触发本作废。
        if (root._advanceAfterAdd && root._prefillUrl === "") {
            root._urlQueue = []
            root._advanceAfterAdd = false
            root._queueActive = false
            repoQueueTimer.stop()
        }
        addRepoUrlField.text = root._prefillUrl
        root._prefillUrl = ""
        root._error = ""
        root._preview = null
        root._directoryRepos = []
        root._dirSubStates = ({})
        root._dirSubErrors = ({})
        // ADR-439（R4 第三遍）：每次打开都是全新提交/预览态。
        root._previewing = false
        addRepoUrlField.forceActiveFocus()
        // ADR-853：预填打开即预览，用户落眼就看到这是
        // 什么源，再决定订不订。
        if (addRepoUrlField.text.trim().length > 0)
            root._startPreview()
    }
    // HCI H3：accept 的唯一入口是自定义 footer 的「确定」按钮（已校验），
    // 此处只作兜底——其他路径触发 accept 时同样先校验再提交；对话框已在
    // 关闭，校验失败也只写 _error，不重开（重开是失败信号的职责，见下）。
    onAccepted: {
        root._submitUrl()
    }

    // ADR-864：关窗推进队列——取消/Esc 直接打开下一个
    // （跳过当前）；提交关窗时添加在飞，等结果信号
    // （成功推进、失败重开暂停，见 Connections）或
    // 60 秒超时推进。队列空时关窗行为逐字不变。
    onClosed: {
        if (root._urlQueue.length === 0) {
            root._queueActive = false
            return
        }
        if (root._awaitingAdd) {
            root._advanceAfterAdd = true
            repoQueueTimer.restart()
        } else {
            root._advanceUrlQueue()
        }
    }

    // 添加失败（网络/校验）→ 弹窗内提示，不关闭
    // 目录直加反馈闭环（HCI H1，ADR-425）：reposChanged 含某目录 URL →
    // 该行已订阅并请页面发成功通知；reposLoadFailed → 正在订阅的目录行
    // 转失败（同时保留原 _error 弹窗内提示与重开）；物化失败 →
    // 对应行转失败；物化成功（registryFederatedEntriesLoaded 带该 URL
    // 的 _repo_url）→ 正在订阅的行转已订阅（并发刷新顶掉 reposChanged
    // 时的补位）。
    // 订阅 Connections 的 target 直接走 appBridge 上下文属性（与
    // RepoConfigDialog / SubscriptionsDialog 的惯例一致）。不要写
    // target: root.bridge：离屏真机验证（HCI H2）表明，经 bridge var
    // 属性间接指向的 Connections 收不到任何桥接信号（预览结果、
    // reposLoadFailed、reposChanged 均不到达），而直接指向 appBridge
    // 的同款 Connections 正常触发；bridge 属性只留给对话框自身的
    // addRepo / previewRepoManifest 调用。
    Connections {
        target: appBridge
        // ADR-853：拖入/粘贴仓库链接路由到载文页后桥接
        // 发此信号——预填规范形打开并自动预览。挂在对话
        // 框自身 Connections（常驻、无 active 守卫）：页面
        // 已创建但不在前台时信号也不丢。
        function onOpenAddRepoRequested(url) {
            // ADR-864：多链接逐个到达，对话框忙时排队
            // 逐个确认（_enqueueUrl），不再覆盖当前预填。
            root._enqueueUrl(url)
        }
        function onReposLoadFailed(message) {
            // ADR-636：只承接自己发起的添加——无等待中添加且无订阅中
            // 目录行时，这是别的弹窗的操作失败（启停/钉扎/刷新），
            // 不重开添加弹窗冒充添加失败。
            if (typeof message !== "string") message = ""
            var urls = root._dirSubStates
                && typeof root._dirSubStates === "object"
                ? Object.keys(root._dirSubStates) : []
            var subscribing = false
            for (var j = 0; j < urls.length; j++)
                if (root._dirSubState(urls[j]) === "subscribing")
                    subscribing = true
            if (!root._awaitingAdd && !subscribing) return
            root._awaitingAdd = false
            root._awaitingUrl = ""
            // ADR-864：失败重开当前链接，队列暂停——先清
            // 等结果推进标志再 open（onOpened 的手动接管
            // 作废不误触发），用户关窗时 onClosed 推进。
            root._advanceAfterAdd = false
            repoQueueTimer.stop()
            root._error = message
            for (var i = 0; i < urls.length; i++) {
                if (root._dirSubState(urls[i]) === "subscribing") {
                    root._setDirSubError(urls[i], message || qsTr("订阅失败"))
                    root._setDirSubState(urls[i], "failed")
                }
            }
            root.open()
        }
        function onReposChanged(repos) {
            if (!(Array.isArray(repos) || Object.prototype.toString.call(repos) === "[object V4Sequence]")) return
            var n = Math.min(repos.length, 10000)
            for (var i = 0; i < n; i++)
                if (repos[i] && typeof repos[i] === "object")
                    root._markDirSubscribed(repos[i].url || "")
            if (!root._awaitingAdd) return
            // ADR-725：只有列表里真出现待确认 URL 才算添加成功——
            // 无关的 reposChanged（启停/刷新）不得冒充成功清等待态，
            // 否则真失败到达时已被 ADR-636 守卫吞掉。末尾斜杠与
            // 后端 rstrip("/") 同口径归一后比对。
            var awaiting = root._awaitingUrl.replace(/\/+$/, "")
            var found = false
            for (var j = 0; j < n; j++) {
                var ru = repos[j] && typeof repos[j] === "object"
                    ? repos[j].url : ""
                if (typeof ru === "string"
                        && ru.replace(/\/+$/, "") === awaiting)
                    found = true
            }
            if (!found) return
            root._awaitingAdd = false
            var u = root._awaitingUrl
            root._awaitingUrl = ""
            root.subscriptionAddedRequested(u, "")
            // ADR-864：提交关窗后等的结果到了——打开队列
            // 下一个链接逐个确认（对话框仍开着时不抢，
            // 关窗自会推进）。
            if (root._advanceAfterAdd && !root.opened)
                root._advanceUrlQueue()
        }
        function onRepoMaterializeFailed(url, message) {
            var s = root._dirSubState(url)
            if (s !== "subscribing" && s !== "subscribed") return
            root._setDirSubError(
                url,
                qsTr("订阅失败：未能拉取到该源的文本，请检查网络后点「重试」"))
            root._setDirSubState(url, "failed")
        }
        function onRegistryFederatedEntriesLoaded(entries) {
            if (!(Array.isArray(entries) || Object.prototype.toString.call(entries) === "[object V4Sequence]")) return
            var n = Math.min(entries.length, 20000)
            for (var i = 0; i < n; i++)
                if (entries[i] && typeof entries[i] === "object")
                    root._markDirSubscribed(entries[i]._repo_url || "")
        }
        function onRepoManifestPreviewed(result) {
            // ADR-439（R4 第三遍）：预览结果到达（成功或失败）即结束
            // 进行中反馈，预览按钮恢复可点。
            root._previewing = false
            root.previewFinishedRequested()
            // ADR-725：畸形结果不写预览/目录状态（不清旧行、不把
            // 字符串/数组当预览对象驻留），只报失败。
            if (!result || typeof result !== "object"
                    || (Array.isArray(result) || Object.prototype.toString.call(result) === "[object V4Sequence]")) {
                root._error = qsTr("订阅失败")
                return
            }
            if (typeof result.error === "string" && result.error) {
                root._error = result.error
            } else if (result.error) {
                root._error = qsTr("订阅失败")
            } else {
                root._preview = {
                    name: typeof result.name === "string"
                        ? result.name.slice(0, 500) : "",
                    description: typeof result.description === "string"
                        ? result.description.slice(0, 2000) : "",
                    type: typeof result.type === "string" ? result.type : ""
                }
                if (result.type === "directory"
                        && (Array.isArray(result.repositories) || Object.prototype.toString.call(result.repositories) === "[object V4Sequence]")) {
                    var repos = []
                    var rn = Math.min(result.repositories.length, 5000)
                    for (var i = 0; i < rn; i++) {
                        var e = result.repositories[i]
                        if (e && typeof e === "object" && !(Array.isArray(e) || Object.prototype.toString.call(e) === "[object V4Sequence]")
                                && root._validUrl(e.url))
                            repos.push({
                                url: e.url,
                                label: typeof e.label === "string"
                                    ? e.label.slice(0, 500) : ""
                            })
                    }
                    root._directoryRepos = repos
                    root._dirSubStates = ({})
                    root._dirSubErrors = ({})
                } else {
                    // 非目录预览：清掉上一次目录预览残留的行，否则旧目录
                    // 行会一直留在对话框里（点旧行还会订阅旧地址）。
                    // ADR-436 新增场景 component-add-repo-directory-preview
                    // 发现：此前只在点「预览」按钮时清空，不在结果到达时清。
                    root._directoryRepos = []
                }
            }
        }
    }

    ColumnLayout {
        // ADR-821：列宽随倍率、overlay 留边（100% 仍 420）。
        width: Math.min(420 * Utils.textScale,
                        QQC.Overlay.overlay
                        ? QQC.Overlay.overlay.width - 72
                        : 420 * Utils.textScale)
        spacing: 8
        // HCI H9（ADR-433）：Esc 关窗兜底（见发现页同款注释）。
        Keys.onEscapePressed: function(event) { if (event.modifiers !== Qt.NoModifier && event.modifiers !== Qt.KeypadModifier) return; root.close(); event.accepted = true }

        // ADR-438（R4 第二遍，C1）：输入框上方的长句说明删了——输入框
        // placeholder 已有格式示例（https://example.com/ott-repo.json）。
        TextField {
            Accessible.name: qsTr("订阅源地址")
            id: addRepoUrlField
            inputMethodHints: Qt.ImhUrlCharactersOnly | Qt.ImhNoAutoUppercase | Qt.ImhNoPredictiveText
            objectName: "addRepoUrlField"
            Layout.fillWidth: true
            placeholderText: "https://example.com/ott-repo.json"
            // ADR-439（R4 第三遍）：提交中锁定输入——地址已发出，改了也
            // 只是改个不会被提交的文本；只读仍可获焦，焦点不丢；失败重开
            // 时 _awaitingAdd 已清零，自动恢复可编辑。
            readOnly: root._awaitingAdd
            // HCI H3：回车与「确定」同一提交入口；输入改到合法后，
            // 上次的校验红字即清（后端失败红字同理：换了地址即旧文案失效）。
            onAccepted: {
                if (root._submitUrl()) root.accept()
            }
            onTextChanged: {
                if (root._error !== ""
                        && root._urlValidationError(text.trim()) === "")
                    root._error = ""
            }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 8

            Button {
                objectName: "previewRepoButton"
                text: qsTr("预览")
                flat: true
                // ADR-439（R4 第三遍）：预览进行中禁用，防重复点（H1 订阅
                // 按钮同款防重入）；结果到达即恢复（见 onRepoManifestPreviewed）。
                enabled: addRepoUrlField.text.trim().length > 0 && root.bridge !== null
                         && !root._previewing
                onClicked: root._startPreview()
            }

            // ADR-439（R4 第三遍）：预览进行中的转圈——占位固定 20 px，
            // 出现/消失不推挤后面的按钮（面板组头刷新叠放同款思路）。
            Item {
                Layout.preferredWidth: 20
                Layout.preferredHeight: 20

                BusyIndicator {
                    Accessible.name: qsTr("正在预览订阅…")
                    anchors.centerIn: parent
                    width: 16
                    height: 16
                    running: root._previewing
                    visible: running
                }
            }

            // HCI H6：发现入口是新用户主旅程第一步，改成主按钮样式
            //（highlighted），与「预览」（flat）拉开主次。
            Button {
                objectName: "addRepoBrowseRegistryButton"
                text: qsTr("浏览注册表")
                highlighted: true
                onClicked: root.discoveryRequested()
            }

            Text {
                Layout.fillWidth: true
                visible: root._preview !== null
                text: root._preview
                      ? (root._preview.name + (root._preview.description ? " — " + root._preview.description : ""))
                      : ""
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                elide: Text.ElideRight
            }
        }

        // 目录 manifest：列出可添加的仓库引用（不自动订阅）
        // ADR-438（R4 第二遍，C4/D2）：目录说明句删了——目录行按钮列表
        // 在对话框内分组出现即说明；每行按钮文案即仓库名。
        ColumnLayout {
            visible: root._directoryRepos.length > 0
            Layout.fillWidth: true
            spacing: 4

            // 目录 manifest：列出可添加的仓库引用（不自动订阅）。
            // 每行订阅状态机（H1）：点后行内转圈、不关对话框，成功变
            // 「已订阅」、失败行内恢复按钮 + 行下红字 + 「重试」。
            Repeater {
                model: root._directoryRepos
                delegate: ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 2
                    property string repoUrl: modelData.url || ""
                    objectName: "directoryRepoRow"

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 8

                        Button {
                            Layout.fillWidth: true
                            objectName: "directorySubscribeButton"
                            property string repoUrl: modelData.url || ""
                            text: root._dirSubscribeButtonText(modelData)
                            flat: true
                            enabled: root.bridge !== null
                                     && root._dirSubState(modelData.url) !== "subscribing"
                                     && root._dirSubState(modelData.url) !== "subscribed"
                            onClicked: root._subscribeDirRepo(modelData.url)
                        }

                        BusyIndicator {
                            Accessible.ignored: true
                            Layout.preferredWidth: 20
                            Layout.preferredHeight: 20
                            running: root._dirSubState(modelData.url) === "subscribing"
                            visible: running
                        }
                    }

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 8
                        visible: root._dirSubState(modelData.url) === "failed"

                        Text {
                            Layout.fillWidth: true
                            objectName: "directorySubscribeError"
                            property string repoUrl: modelData.url || ""
                            typography: Typography.Caption
                            color: Theme.currentTheme.colors.systemCriticalColor
                            wrapMode: Text.Wrap
                            text: root._dirSubError(modelData.url)
                        }

                        Button {
                            objectName: "directorySubscribeRetryButton"
                            property string repoUrl: modelData.url || ""
                            text: qsTr("重试")
                            flat: true
                            onClicked: root._subscribeDirRepo(modelData.url)
                        }
                    }
                }
            }
        }

        Text {
            Layout.fillWidth: true
            typography: Typography.Caption
            color: Theme.currentTheme.colors.systemCriticalColor
            announceOnChange: true
            announcePriority: Accessible.Assertive
            text: root._error
            wrapMode: Text.Wrap
            visible: text.length > 0
        }
    }

    // HCI H3（ADR-427）：自定义 footer——标准按钮的「确定」点下即
    // accept()，校验拦不住（见 Dialog 头注释）。「确定」用 ActionRole：
    // DialogButtonBox 不会对 ActionRole 按钮自动 accept，对话框只在
    // _submitUrl() 通过后才显式 accept()；校验不过只写 _error、不关闭。
    // 「取消」保持 RejectRole（点下即 reject 关窗）。两按钮沿用标准
    // delegate 的版式（各占 footer 一半宽、右对齐），「确定」保持高亮。
    footer: DialogButtonBox {
        id: footerBox

        Button {
            objectName: "addRepoCancelButton"
            text: qsTr("取消")
            Layout.alignment: Qt.AlignRight
            Layout.preferredWidth: footerBox.availableWidth / 2
            QQC.DialogButtonBox.buttonRole: QQC.DialogButtonBox.RejectRole
        }

        Button {
            objectName: "addRepoOkButton"
            text: qsTr("确定")
            highlighted: true
            // ADR-439（R4 第三遍）：提交中禁用——防重复提交，也防提交未决
            // 时二次 accept 把对话框关掉；失败重开时 _awaitingAdd 已清零，
            // 自动恢复可点。
            enabled: !root._awaitingAdd
            Layout.alignment: Qt.AlignRight
            Layout.preferredWidth: footerBox.availableWidth / 2
            QQC.DialogButtonBox.buttonRole: QQC.DialogButtonBox.ActionRole
            onClicked: {
                if (root._submitUrl()) root.accept()
            }
        }
    }
}
