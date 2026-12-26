// HubRegistryDiscoveryDialog.qml — 联邦注册表发现页对话框（D1-part2，
// HCI H1 订阅反馈闭环，见 ADR-425）
// 客户端发现页只读展示：打开时经 bridge.refreshRegistryIndex() 拉取
// 注册表索引（ott_sdk.registry 校验 + 验签口径），列出 hub（名称 /
// 状态 / 描述 / 标签 / 背书数 / 背书人 / 无效背书提示 / manifest 地址），
// 不自动订阅任何东西。背书数与背书人只取验签通过的（D3-part1 后端已验，
// D3-part2 本页展示）；无效背书只显示计数、不列名单。
//
// 订阅反馈闭环（H1）：点「订阅」后对话框不再静默关闭，行内进入
// 「正在订阅…」（BusyIndicator + 按钮禁用防重复点）→ 后端确认
// （reposChanged 含该 URL，或物化成功时条目信号带该 URL 的
// _repo_url）→ 行内变「已订阅 ✓」（禁用态）并经
// subscriptionAddedRequested 信号请页面发 4 秒成功 toast；物化失败
// （repoMaterializeFailed）或订阅确认失败（reposLoadFailed）→ 行内
// 恢复「订阅」按钮 + 行下红字 + 「重试」按钮。订阅本身仍走既有
// bridge.addRepo（拉 manifest → 验该 hub 自己的签名 → TOFU → 用户
// 显式确认），与目录 manifest 直加按钮的语义相同。
//
// 发现可找（H5，ADR-429）：搜索框 + tag 筛选 + 排序 + 「已订阅」态。
// 过滤与排序只在展示层做（_visibleHubs 派生自 _hubs），不动
// ott_sdk.registry.list_hubs 的后端排序口径（active 在前、
// unmaintained 在后、按 repo_id）；「已订阅」态取自 bridge.getRepos()
// 的 URL 集合（去重口径与 runtime_config.add_source_repo 一致：
// 同 URL 即已订阅），按钮变禁用态「已订阅 ✓」，不再静默重订。
// Repeater 换 ListView（H-17）：注册表 hub 数增长后只实例化可见行。
//
// 只读保证：本组件不调用 removeRepo / setRepoEnabled / confirmRepoTrust
// 等任何写操作；suspended 的 hub 由后端 list_hubs 默认过滤，不到本页。
import QtQuick 2.15
import QtQuick.Controls 2.15 as QQC
import QtQuick.Layouts 1.15
import RinUI
import "../helpers/SearchText.js" as SearchText
import "../helpers/NaturalSort.js" as NaturalSort
import "../helpers/FocusScroll.js" as FocusScroll

Dialog {
    id: root
    objectName: "discoveryDialog"
    title: qsTr("发现 Hub")
    modal: true
    standardButtons: Dialog.Close
    // HCI H9（ADR-433）：打开即获焦点——键盘用户不用先点框内控件
    // 就能 Tab 进对话框、Esc 关对话框（见下 closePolicy）。
    focus: true
    // HCI H9（ADR-433）：RinUI Dialog 默认 closePolicy 是 NoAutoClose，
    // Esc 不关窗（附录项 5 已核实，见 ADR-433）。注意 Dialog 是 Popup
    // 不是 Item，不能直接挂 Keys（会报 "Could not attach Keys property
    // ... is not an Item"）；Esc 只靠 closePolicy + 内容根的 Keys 兜底。
    closePolicy: QQC.Popup.CloseOnEscape
    property var _hubs: []
    property string _registryName: ""
    property string _signatureStatus: ""
    property bool _loading: false
    property string _error: ""
    // 每行订阅状态机（manifest_url → "subscribing" | "subscribed" |
    // "failed"，缺键 = 未订阅）；_subErrors 存失败行展示文案。
    // var 对象原地改写不触发绑定，改写时整体克隆重赋。
    property var _subStates: ({})
    property var _subErrors: ({})
    // 发现可找（H5）：搜索 / tag 筛选 / 排序 / 已订阅态。
    property string _searchText: ""
    property string _tagFilter: ""  // "" = 全部标签
    property string _sortMode: "endorsements"  // "endorsements" 背书最多 | "name" 名称
    property var _subscribedUrls: ({})  // 已订阅 manifest_url 集合（bridge.getRepos）
    property bool _filterSyncing: false  // tag 模型重建期间抑制 ComboBox 回调
    property var _visibleHubs: root._computeVisibleHubs()
    // ADR-439（R4 第三遍）：刷新点下后焦点回归目标（"" | "refresh"）——
    // 刷新按钮在加载期禁用，焦点会滑走；加载结束时焦点若已不在对话框
    // 内则回落到它。
    property string _focusReturnTarget: ""

    // 桥接（页面以 bridge: appBridge 供给；拉取与订阅调用的接收方）。
    property var bridge: null

    // 订阅确认成功（页面接线发 4 秒成功 toast，见 ADR-425）。
    signal subscriptionAddedRequested(string url, string name)

    // ADR-725：状态表键是外部 URL——只认非空真字符串整串，克隆走
    // 无原型对象（url 为 "__proto__" 时普通对象赋值只改原型、状态
    // 丢失；读侧 hasOwnProperty 防 "constructor"/"toString" 命中继承
    // 成员冒充已订阅）。状态值白名单、错误文案只认真字符串。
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

    function _subState(url) {
        if (!root._validUrl(url)
                || !Object.prototype.hasOwnProperty.call(root._subStates, url))
            return ""
        var v = root._subStates[url]
        return v === "subscribing" || v === "subscribed" || v === "failed"
            ? v : ""
    }

    function _subError(url) {
        if (!root._validUrl(url)
                || !Object.prototype.hasOwnProperty.call(root._subErrors, url))
            return ""
        var v = root._subErrors[url]
        return typeof v === "string" ? v : ""
    }

    function _setSubState(url, state) {
        if (!root._validUrl(url)) return
        if (state !== "" && state !== "subscribing"
                && state !== "subscribed" && state !== "failed") return
        var m = root._cloneMap(root._subStates)
        if (state === "") delete m[url]
        else m[url] = state
        root._subStates = m
    }

    function _setSubError(url, message) {
        if (!root._validUrl(url) || typeof message !== "string") return
        var m = root._cloneMap(root._subErrors)
        if (message === "") delete m[url]
        else m[url] = message.slice(0, 2000)
        root._subErrors = m
    }

    // 注册表条目清洗（ADR-725）：只留展示字段且逐字段定型——tags /
    // endorsed_by 为字符串时 delegate 的 .join 裸崩，endorsements
    // 为 Infinity/字符串时排序与展示毒化，null 元素让绑定整行崩。
    function _cleanHub(h) {
        if (!h || typeof h !== "object" || (Array.isArray(h) || Object.prototype.toString.call(h) === "[object V4Sequence]")) return null
        function str(v) { return typeof v === "string" ? v.slice(0, 4096) : "" }
        function strList(v) {
            var out = []
            if ((Array.isArray(v) || Object.prototype.toString.call(v) === "[object V4Sequence]")) {
                for (var i = 0; i < v.length && out.length < 200; i++)
                    if (typeof v[i] === "string" && v[i])
                        out.push(v[i].slice(0, 200))
            }
            return out
        }
        function count(v) {
            return typeof v === "number" && Number.isFinite(v)
                ? Math.max(0, Math.min(1000000000, Math.trunc(v))) : 0
        }
        return {
            name: str(h.name), repo_id: str(h.repo_id),
            description: str(h.description), maintainer: str(h.maintainer),
            manifest_url: str(h.manifest_url), status: str(h.status),
            tags: strList(h.tags), endorsed_by: strList(h.endorsed_by),
            endorsements: count(h.endorsements),
            endorsements_invalid: count(h.endorsements_invalid)
        }
    }

    function _hubName(url) {
        if (!root._validUrl(url)) return ""
        if ((Array.isArray(root._hubs) || Object.prototype.toString.call(root._hubs) === "[object V4Sequence]")) {
            var n = Math.min(root._hubs.length, 5000)
            for (var i = 0; i < n; i++) {
                var h = root._hubs[i]
                if (h && typeof h === "object" && h.manifest_url === url)
                    return (typeof h.name === "string" && h.name)
                        || (typeof h.repo_id === "string" && h.repo_id) || url
            }
        }
        return url
    }

    function _subscribeButtonText(url) {
        var s = root._subState(url)
        if (s === "subscribing") return qsTr("正在订阅…")
        if (s === "subscribed" || root._isSubscribed(url)) return qsTr("已订阅 ✓")
        return qsTr("订阅")
    }

    // ---- 发现可找（H5） ----
    // 已订阅集合取自 bridge.getRepos() 的 url 字段（订阅摘要与
    // reposChanged 同形）；打开时与每次订阅列表变化时刷新。getRepos
    // 是只读快照调用，不走网络。
    function _refreshSubscribed() {
        var urls = Object.create(null)
        if (root.bridge && typeof root.bridge.getRepos === "function") {
            var repos = null
            try { repos = root.bridge.getRepos() } catch (e) { repos = null }
            if ((Array.isArray(repos) || Object.prototype.toString.call(repos) === "[object V4Sequence]")) {
                var n = Math.min(repos.length, 10000)
                for (var i = 0; i < n; i++) {
                    var u = repos[i] && typeof repos[i] === "object"
                        ? repos[i].url : ""
                    if (root._validUrl(u)) urls[u] = true
                }
            }
        }
        root._subscribedUrls = urls
    }

    // 已订阅 = 打开前就订过（_subscribedUrls）或本轮刚订成（_subState）。
    function _isSubscribed(url) {
        return (root._validUrl(url)
                && Object.prototype.hasOwnProperty.call(
                    root._subscribedUrls, url)
                && root._subscribedUrls[url] === true)
            || root._subState(url) === "subscribed"
    }

    function _allTags() {
        // seen 无原型：tag 为 "constructor"/"toString" 时普通对象
        // 继承成员为真、标签会被误判已见而整条丢失（ADR-725）。
        var seen = Object.create(null), out = []
        if (!(Array.isArray(root._hubs) || Object.prototype.toString.call(root._hubs) === "[object V4Sequence]")) return out
        var n = Math.min(root._hubs.length, 5000)
        for (var i = 0; i < n; i++) {
            var h = root._hubs[i]
            var tags = h && typeof h === "object" && (Array.isArray(h.tags) || Object.prototype.toString.call(h.tags) === "[object V4Sequence]")
                ? h.tags : []
            for (var j = 0; j < tags.length && out.length < 1000; j++) {
                var tag = tags[j]
                if (typeof tag === "string" && tag && !seen[tag]) {
                    seen[tag] = true; out.push(tag)
                }
            }
        }
        out.sort(NaturalSort.compareNatural)
        return out
    }

    // tag 下拉模型重建（RepoEntriesPanel 来源筛选同款）：重建期间
    // _filterSyncing 抑制 onCurrentIndexChanged；重建后恢复当前选中
    // 的 tag（不存在则回「全部标签」）。
    function _rebuildTagModel() {
        root._filterSyncing = true
        try {
            tagFilterModel.clear()
            tagFilterModel.append({"label": qsTr("全部标签")})
            var tags = root._allTags()
            var sel = 0
            for (var i = 0; i < tags.length; i++) {
                tagFilterModel.append({"label": tags[i]})
                if (tags[i] === root._tagFilter) sel = i + 1
            }
            tagFilterCombo.currentIndex = sel
        } finally {
            // 中途抛错也复位，否则 ComboBox 回调被永久抑制（ADR-725）。
            root._filterSyncing = false
        }
    }

    function _matchesSearch(hub) {
        // ADR-691：搜索折叠单点（NFKC + casefold + 多词 AND），
        // 全角输入/NFD 名称/词序调换都命中，与后端同口径。
        if (!hub || typeof hub !== "object") return false
        function str(v) { return typeof v === "string" ? v : "" }
        function strList(v) {
            return (Array.isArray(v) || Object.prototype.toString.call(v) === "[object V4Sequence]")
                ? v.filter(function (x) { return typeof x === "string" })
                     .slice(0, 200).join(" ") : ""
        }
        var hay = [str(hub.name), str(hub.repo_id), str(hub.description),
                   str(hub.maintainer), strList(hub.tags),
                   strList(hub.endorsed_by)]
            .join(" ")
        return SearchText.matchesSearch(hay, root._searchText || "")
    }

    // 展示层排序：名称走自然序单点（ADR-692，不依赖
    // localeCompare 的引擎差异，行为确定、可测）；背书并列时
    // 按名称，名称并列时按背书数。
    function _compareHubs(a, b) {
        function nameOf(h) {
            return h && typeof h === "object"
                ? ((typeof h.name === "string" && h.name)
                   || (typeof h.repo_id === "string" && h.repo_id) || "")
                : ""
        }
        function endorsementsOf(h) {
            var v = h && typeof h === "object" ? h.endorsements : 0
            return typeof v === "number" && Number.isFinite(v)
                ? Math.max(0, Math.min(1000000000, v)) : 0
        }
        var an = nameOf(a), bn = nameOf(b)
        if (root._sortMode === "name") {
            var byName = NaturalSort.compareNatural(an, bn)
            if (byName !== 0) return byName
            return endorsementsOf(b) - endorsementsOf(a)
        }
        var e = endorsementsOf(b) - endorsementsOf(a)
        if (e !== 0) return e
        return NaturalSort.compareNatural(an, bn)
    }

    // 过滤 + 排序后的可见 hub：绑定依赖 _hubs / _searchText /
    // _tagFilter / _sortMode，任一变化即重算；返回新数组再排序，
    // 不改 _hubs 本身。
    function _computeVisibleHubs() {
        var out = []
        if (!(Array.isArray(root._hubs) || Object.prototype.toString.call(root._hubs) === "[object V4Sequence]")) return out
        var n = Math.min(root._hubs.length, 5000)
        for (var i = 0; i < n; i++) {
            var h = root._hubs[i]
            if (!h || typeof h !== "object" || (Array.isArray(h) || Object.prototype.toString.call(h) === "[object V4Sequence]")) continue
            if (root._tagFilter
                    && (!(Array.isArray(h.tags) || Object.prototype.toString.call(h.tags) === "[object V4Sequence]")
                        || h.tags.indexOf(root._tagFilter) < 0)) continue
            if (!root._matchesSearch(h)) continue
            out.push(h)
        }
        out.sort(root._compareHubs)
        return out
    }

    function _isFiltering() {
        return (root._searchText || "").trim().length > 0 || root._tagFilter.length > 0
    }

    function _clearFilters() {
        searchField.text = ""
        root._searchText = ""
        root._tagFilter = ""
        root._sortMode = "endorsements"
        sortCombo.currentIndex = 0
        root._rebuildTagModel()
    }

    function _subscribeHub(url) {
        if (!root.bridge || typeof root.bridge.addRepo !== "function"
                || !root._validUrl(url)) return
        if (root._subState(url) === "subscribing"
                || root._isSubscribed(url)) return
        root._setSubError(url, "")
        root._setSubState(url, "subscribing")
        try {
            root.bridge.addRepo(url)
        } catch (e) {
            // 派发抛错不卡在 subscribing：转失败行可重试（ADR-725）。
            root._setSubError(url, qsTr("订阅失败"))
            root._setSubState(url, "failed")
        }
    }

    // ADR-439（R4 第三遍）：键盘订阅当前行——Enter/Space 等价于点该行
    // 「订阅」按钮；已订阅 / 正在订阅的行不做事；失败行再按一次即重试
    // （_subscribeHub 会清掉旧错重发）。
    function _subscribeCurrentRow() {
        var idx = discoveryList.currentIndex
        if (!(Array.isArray(root._visibleHubs) || Object.prototype.toString.call(root._visibleHubs) === "[object V4Sequence]")
                || typeof idx !== "number" || !Number.isFinite(idx)
                || Math.trunc(idx) !== idx
                || idx < 0 || idx >= root._visibleHubs.length) return
        var hub = root._visibleHubs[idx]
        var url = hub && typeof hub === "object" ? hub.manifest_url : ""
        if (!root._validUrl(url)) return
        if (root._subState(url) === "subscribing" || root._isSubscribed(url)) return
        root._subscribeHub(url)
    }

    // ADR-439（R4 第三遍）：刷新结束后的焦点回归——刷新按钮在加载期
    // 禁用，焦点会滑走；加载结束时若焦点已不在对话框的任何可获焦控件
    // 上（滑到了对话框根），把它送回刷新按钮；焦点若在搜索框等处，
    // 说明用户加载期间已自行走开，不抢。
    function _maybeRestoreFocus() {
        if (root._focusReturnTarget === "") return
        var target = root._focusReturnTarget
        root._focusReturnTarget = ""
        if (searchField.activeFocus || tagFilterCombo.activeFocus
                || sortCombo.activeFocus || discoveryList.activeFocus) return
        if (target === "refresh") refreshButton.forceActiveFocus()
    }

    function _markSubscribed(url) {
        if (root._subState(url) === "subscribing") {
            root._setSubState(url, "subscribed")
            root.subscriptionAddedRequested(url, root._hubName(url))
        }
    }

    // ADR-438（R4 第二遍，A2）：状态词即内容，“注册表签名：”前缀是
    // 次要标签，删掉；状态词 + 颜色表达信任状态，见页头签名行。
    function _signatureText() {
        if (root._signatureStatus === "signed-valid")
            return qsTr("已验证")
        if (root._signatureStatus === "signed-invalid")
            return qsTr("无效（内容不可信，仅作参考）")
        if (root._signatureStatus === "unsigned")
            return qsTr("未签名（仅作发现参考）")
        return qsTr("未知")
    }

    // HCI H8（ADR-432）：“未维护”是行话。行内状态只留短句“很久没更新”，
    // 完整解释（内容还能用、但可能过时）放悬停提示，不挤占行内空间。
    function _statusText(status) {
        if (status === "unmaintained")
            return qsTr("很久没更新")
        if (status === "suspended")
            return qsTr("已下架")
        return qsTr("正常")
    }

    // ADR-807：状态短句的完整解释此前只有悬停提示能看到，键盘/读屏
    // 只有行名里的短句。解释抽单一事实源，悬停提示与行
    // Accessible.description 共用；无解释的状态返回空串。
    function _statusExplanation(status) {
        if (status === "unmaintained")
            return qsTr("内容还能用，但可能过时")
        return ""
    }

    // 注册表加载失败：后端信号原文（registry_adapter.py）保持不动，
    // 只在展示层转述成人话（S-08 约束：后端信号原文不动，断言见
    // tests/test_qml_hci_h8_plain_language.py）。注意生产路径的消息带
    // BaseWorker 的 error_prefix 前缀（“加载注册表索引失败：<原文>”），
    // 故按子串匹配原文、不按全等匹配；未知文案原样透传，不把未来的
    // 后端消息吞掉。
    function _plainRegistryError(message) {
        if (typeof message !== "string") message = ""
        if ((message || "").indexOf("注册表索引加载失败（网络不可达、索引无效或签名不通过）") !== -1
                || (message || "") === "")
            return qsTr("注册表打不开。先检查网络；网络没问题就点「刷新」再试一次；反复失败可能是注册表本身有问题，稍后再试")
        return message
    }

    onOpened: {
        root._hubs = []
        root._error = ""
        root._loading = true
        root._subStates = ({})
        root._subErrors = ({})
        root._refreshSubscribed()
        root._rebuildTagModel()
        if (root.bridge
                && typeof root.bridge.refreshRegistryIndex === "function") {
            try {
                root.bridge.refreshRegistryIndex(false)
            } catch (e) {
                root._loading = false
                root._error = root._plainRegistryError("")
            }
        } else
            root._loading = false
    }

    // 注册表索引到达 / 失败（HubAddRepoDialog 的 Connections 惯例）。
    // 订阅反馈闭环（H1）：reposChanged 含某 URL → 该行已订阅；
    // reposLoadFailed → 正在订阅的行转失败（对话框 modal，期间无其他
    // 订阅写操作能触发本信号，归属正在订阅的行是安全的）；物化失败
    // （repoMaterializeFailed）→ 对应行转失败；物化成功
    // （registryFederatedEntriesLoaded 带该 URL 的 _repo_url）→ 正在
    // 订阅的行转已订阅（refreshRepos 被并发刷新顶掉未发 reposChanged
    // 时的补位；空源无条目，仍以 reposChanged 为主路径）。
    Connections {
        target: root.bridge
        function onRegistryIndexLoaded(payload) {
            root._loading = false
            // 畸形载荷不写状态、不清旧列表，按加载失败呈现（ADR-725）。
            if (!payload || typeof payload !== "object"
                    || (Array.isArray(payload) || Object.prototype.toString.call(payload) === "[object V4Sequence]")
                    || !(Array.isArray(payload.hubs) || Object.prototype.toString.call(payload.hubs) === "[object V4Sequence]")) {
                root._error = root._plainRegistryError("")
                root._maybeRestoreFocus()
                return
            }
            var hubs = []
            var n = Math.min(payload.hubs.length, 5000)
            for (var i = 0; i < n; i++) {
                var cleaned = root._cleanHub(payload.hubs[i])
                if (cleaned) hubs.push(cleaned)
            }
            root._error = ""
            root._registryName = typeof payload.name === "string"
                ? payload.name.slice(0, 500) : ""
            root._signatureStatus = typeof payload.signature_status === "string"
                ? payload.signature_status : ""
            root._hubs = hubs
            root._rebuildTagModel()
            // ADR-439（R4 第三遍）：加载结束，焦点若已滑走则回落到刷新按钮。
            root._maybeRestoreFocus()
        }
        function onRegistryIndexFailed(message) {
            root._loading = false
            root._error = root._plainRegistryError(message)
            // ADR-439（R4 第三遍）：同上（失败态同样回落焦点）。
            root._maybeRestoreFocus()
        }
        function onReposChanged(repos) {
            root._refreshSubscribed()
            if (!(Array.isArray(repos) || Object.prototype.toString.call(repos) === "[object V4Sequence]")) return
            var n = Math.min(repos.length, 10000)
            for (var i = 0; i < n; i++)
                if (repos[i] && typeof repos[i] === "object")
                    root._markSubscribed(repos[i].url || "")
        }
        function onReposLoadFailed(message) {
            if (typeof message !== "string") message = ""
            var urls = root._subStates && typeof root._subStates === "object"
                ? Object.keys(root._subStates) : []
            for (var i = 0; i < urls.length; i++) {
                if (root._subState(urls[i]) === "subscribing") {
                    root._setSubError(urls[i], message || qsTr("订阅失败"))
                    root._setSubState(urls[i], "failed")
                }
            }
        }
        function onRepoMaterializeFailed(url, message) {
            var s = root._subState(url)
            if (s !== "subscribing" && s !== "subscribed") return
            root._setSubError(
                url,
                qsTr("订阅失败：未能拉取到该源的文本，请检查网络后点「重试」"))
            root._setSubState(url, "failed")
        }
        // 注意：Bridge 转发的条目信号叫 registryFederatedEntriesLoaded
        //（adapter 的 entriesLoaded 只在后端侧），此处须用转发名。
        function onRegistryFederatedEntriesLoaded(entries) {
            if (!(Array.isArray(entries) || Object.prototype.toString.call(entries) === "[object V4Sequence]")) return
            var n = Math.min(entries.length, 20000)
            for (var i = 0; i < n; i++)
                if (entries[i] && typeof entries[i] === "object")
                    root._markSubscribed(entries[i]._repo_url || "")
        }
    }

    ColumnLayout {
        id: discoveryColumn
        // ADR-821：列宽随倍率、overlay 留边（100% 仍 460）；此前
        // 固定 460 + Dialog 600 上限，200%×560 弹窗满窗、筛选行重叠。
        width: Math.min(460 * Utils.textScale,
                        QQC.Overlay.overlay
                        ? QQC.Overlay.overlay.width - 72
                        : 460 * Utils.textScale)
        readonly property bool _filterStacked:
            width < 430 * Utils.textScale
        spacing: 8
        // HCI H9（ADR-433）：Esc 关窗兜底——closePolicy 只在对话框本身
        // 获焦时生效；框内控件获焦时按 Esc，事件经冒泡到达内容根（Item，
        // 可挂 Keys），在这里关窗。层叠对话框逐层关：顶层关后焦点回到
        // 下一层，再按 Esc 同样从这里关。
        Keys.onEscapePressed: function(event) { if (event.modifiers !== Qt.NoModifier && event.modifiers !== Qt.KeypadModifier) return; root.close(); event.accepted = true }

        // ADR-438（R4 第二遍，A1）：删掉页头“注册表只做发现，不做
        // 信任”长句——信任关系由布局说：签名状态行置顶（本列第一项）
        // 加视觉权重（Body + 主文字色），订阅确认流程本身即“验签 +
        // 确认”。
        RowLayout {
            Layout.fillWidth: true
            spacing: 8

            Text {
                Layout.fillWidth: true
                typography: Typography.Body
                color: Theme.currentTheme.colors.textColor
                elide: Text.ElideRight
                text: root._registryName + " · " + root._signatureText()
                visible: root._registryName.length > 0
            }

            Button {
                id: refreshButton
                objectName: "discoveryRefreshButton"
                text: qsTr("刷新")
                flat: true
                enabled: root.bridge !== null && !root._loading
                onClicked: {
                    // ADR-439（R4 第三遍）：记下焦点回归目标，加载结束
                    // 时焦点若滑走则回落到本按钮。
                    if (!root.bridge
                            || typeof root.bridge.refreshRegistryIndex
                                !== "function") return
                    root._focusReturnTarget = "refresh"
                    root._loading = true
                    root._error = ""
                    try {
                        root.bridge.refreshRegistryIndex(true)
                    } catch (e) {
                        root._loading = false
                        root._error = root._plainRegistryError("")
                        root._maybeRestoreFocus()
                    }
                }
            }
        }

        // HCI H11（ADR-435）：加载骨架（H-20）——加载态不再只有一行小字，
        // 改为 3 行灰条占位，用户一眼看出“正在加载一个列表”，而不是
        // “页面空了”。ADR-438（R4 第二遍，A3）：骨架下的小字
        // “正在加载注册表…”也删了——三根灰条已说明正在加载一个列表。
        // 骨架只占位、不进 Tab 链。
        ColumnLayout {
            objectName: "discoveryLoadingSkeleton"
            Layout.fillWidth: true
            spacing: 8
            visible: root._loading

            // 三根不等长灰条，像列表行的标题 + 副行，免得看起来像实线。
            // H5 的「Repeater 换 ListView」断言禁对话框内再出现 Repeater，
            // 故三根灰条显式写出，不用 Repeater 循环。
            Rectangle {
                objectName: "discoverySkeletonBar"
                Layout.fillWidth: true
                Layout.preferredHeight: 14
                radius: 4
                color: Theme.currentTheme.colors.subtleSecondaryColor
            }
            Rectangle {
                objectName: "discoverySkeletonBar"
                Layout.fillWidth: true
                Layout.preferredHeight: 14
                Layout.rightMargin: 48
                radius: 4
                color: Theme.currentTheme.colors.subtleSecondaryColor
            }
            Rectangle {
                objectName: "discoverySkeletonBar"
                Layout.fillWidth: true
                Layout.preferredHeight: 14
                Layout.rightMargin: 96
                radius: 4
                color: Theme.currentTheme.colors.subtleSecondaryColor
            }
        }

        // 发现可找（H5）：搜索 + tag 筛选 + 排序 + 计数；过滤与排序
        // 只在展示层做（_visibleHubs），后端 list_hubs 口径不动。
        RowLayout {
            Layout.fillWidth: true
            spacing: 8

            TextField {
                Accessible.name: qsTr("搜索")
                id: searchField
                objectName: "discoverySearchField"
                // ADR-834：有词时 Esc 先清空不关窗，空框 Esc 关窗。
                escapeClearEnabled: true
                Layout.fillWidth: true
                Layout.preferredHeight: 30
                // ADR-438（R4 第二遍，A4）：搜索框 placeholder 删了——
                // 搜索框在筛选行首位，上下文自明。
                // ADR-439（R4 第三遍）：Down 直接把焦点送进列表（焦点行
                // 从首行起），与 RepoEntriesPanel 搜索框同款。
                Keys.onDownPressed: function(event) {
                    if ((event.modifiers & (Qt.AltModifier | Qt.MetaModifier)) !== 0) return
                    discoveryList.forceActiveFocus()
                    if (discoveryList.currentIndex < 0 && discoveryList.count > 0)
                        discoveryList.currentIndex = 0
                    event.accepted = true
                }
                // 去抖：发现页过滤是纯 QML 计算，200ms 合并连续输入，
                // 与 RepoEntriesPanel 搜索同款节奏。
                onTextChanged: searchDebounce.restart()

                Timer {
                    id: searchDebounce
                    interval: 200
                    onTriggered: root._searchText = searchField.text
                }
            }

            ToolButton {
                objectName: "discoverySearchClearButton"
                text: qsTr("✕")
                // ADR-793：「✕」字形不是名称，读屏名另给。
                Accessible.name: qsTr("清除搜索")
                flat: true
                visible: searchField.text.length > 0
                onClicked: {
                    searchField.text = ""
                    root._searchText = ""
                    // ADR-439（R4 第三遍）：按钮随清空隐藏，焦点回搜索框，
                    // 不让它滑到对话框根。
                    searchField.forceActiveFocus()
                }
            }
        }

        // ADR-821：筛选行窄/大字时计数落第二行（ADR-818 换列口径），
        // 两下拉各占一列不重叠；100% 单行三列几何不变。
        GridLayout {
            Layout.fillWidth: true
            columns: discoveryColumn._filterStacked ? 2 : 3
            columnSpacing: 8
            rowSpacing: 8

            ListModel { id: tagFilterModel }

            ComboBox {
                Accessible.name: qsTr("标签筛选")
                id: tagFilterCombo
                objectName: "discoveryTagFilter"
                Layout.preferredWidth: 150 * Utils.textScale
                Layout.fillWidth: discoveryColumn._filterStacked
                Layout.minimumWidth: 0
                model: tagFilterModel
                textRole: "label"
                // ADR-439（R4 第三遍）：Tab 链 pin 住——搜索框 → 标签筛选
                // → 排序 → 列表（默认顺序本就如此，显式写死防后续改版滑走）。
                KeyNavigation.tab: sortCombo
                onCurrentIndexChanged: {
                    // textRole 下 onActivated 不触发，统一走 currentIndex；
                    // 模型重建期间（_filterSyncing）不响应（RepoEntriesPanel 同款）。
                    if (root._filterSyncing) return
                    if (currentIndex > 0 && currentIndex < tagFilterModel.count)
                        root._tagFilter = tagFilterModel.get(currentIndex).label
                    else
                        root._tagFilter = ""
                }
            }

            ComboBox {
                Accessible.name: qsTr("排序")
                id: sortCombo
                objectName: "discoverySortCombo"
                Layout.preferredWidth: 120 * Utils.textScale
                Layout.fillWidth: discoveryColumn._filterStacked
                Layout.minimumWidth: 0
                model: [qsTr("推荐最多"), qsTr("名称")]
                // ADR-439（R4 第三遍）：排序的下一站是列表（Tab 进列表
                // 后方向键浏览、Enter 订阅）。
                KeyNavigation.tab: discoveryList
                KeyNavigation.backtab: tagFilterCombo
                onCurrentIndexChanged: {
                    root._sortMode = currentIndex === 1 ? "name" : "endorsements"
                }
            }

            Text {
                Layout.fillWidth: true
                Layout.minimumWidth: 0
                Layout.columnSpan: discoveryColumn._filterStacked ? 2 : 1
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                elide: Text.ElideRight
                text: root._isFiltering()
                      ? qsTr("共 %1 个 Hub（全部 %2 个）").arg(root._visibleHubs.length).arg(root._hubs.length)
                      : qsTr("共 %1 个 Hub").arg(root._hubs.length)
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

        // ADR-438（R4 第二遍，A7）：空态说明句删了——空列表 + 头行
        // 「刷新」按钮已说明；空态本身由列表为空表达（_hubs 为空时
        // 列表不显示，见 discoveryList 的 visible 条件）。
        // 无匹配态（H5）：有 hub 但搜索/筛选后一条不剩，给清除筛选回头路。
        // ADR-438（R4 第二遍，A8）：解释句删了——「清除筛选」按钮本身
        // 就是回头路；无匹配态由列表为空 + 该按钮表达。
        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            visible: !root._loading && root._error.length === 0
                     && root._hubs.length > 0 && root._visibleHubs.length === 0

            Item { Layout.fillWidth: true }

            Button {
                objectName: "discoveryClearFiltersButton"
                text: qsTr("清除筛选")
                flat: true
                onClicked: {
                    root._clearFilters()
                    // ADR-439（R4 第三遍）：按钮随无匹配态消失，焦点回
                    // 搜索框（自然的下一步是重输关键词），不让它滑走。
                    searchField.forceActiveFocus()
                }
            }
        }

        // 只读列表：每行订阅按钮只交 manifest_url 给既有订阅流程；
        // 订阅状态机（H1）：点「订阅」后行内转圈、不关对话框，成功变
        // 「已订阅 ✓」，失败行内恢复按钮 + 行下红字 + 「重试」。
        // H5：Repeater 换 ListView（H-17，只实例化可见行）+ 已订阅态
        // （H-06，_isSubscribed：打开前订过的也显示「已订阅 ✓」且不可重复点）。
        ListView {
            id: discoveryList
            objectName: "discoveryHubList"
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(360, Math.max(120, root._visibleHubs.length * 120))
            visible: root._visibleHubs.length > 0
            clip: true
            spacing: 4
            model: root._visibleHubs
            QQC.ScrollBar.vertical: QQC.ScrollBar { policy: QQC.ScrollBar.AsNeeded }

            // ADR-439（R4 第三遍）：列表键盘可达——方向键浏览（H9 只做
            // 了面板列表，发现页列表此前只能鼠标点「订阅」）；Tab 链
            // 排序 → 列表；焦点行从首行起。
            keyNavigationEnabled: true
            activeFocusOnTab: true
            KeyNavigation.backtab: sortCombo
            Accessible.name: qsTr("Hub 发现列表")
            // ADR-797：键盘移行播报行名——焦点在列表本体、行内
            // Text 不在无障碍树，不播报读屏用户不知道移到了哪行；
            // 鼠标点行先设 currentIndex 后 forceActiveFocus，未获焦
            // 时不播。获焦时已有焦点行也播一次（Tab 进列表定位）。
            onCurrentIndexChanged: {
                if (activeFocus && currentItem && currentItem.Accessible.name)
                    Accessible.announce(currentItem.Accessible.name,
                                        Accessible.Polite)
            }
            onActiveFocusChanged: {
                if (!activeFocus) return
                if (currentIndex < 0 && count > 0)
                    currentIndex = 0
                else if (currentItem && currentItem.Accessible.name)
                    Accessible.announce(currentItem.Accessible.name,
                                        Accessible.Polite)
            }
            // ADR-789：模型在获焦后才到/重建时同样补焦点行。
            onCountChanged: {
                if (activeFocus && currentIndex < 0 && count > 0)
                    currentIndex = 0
            }
            // Enter/Space：订阅当前行（失败行再按即重试）；上下键留给
            // keyNavigationEnabled，不另接 onUp/onDown。
            Keys.onReturnPressed: function(event) {
                if (event.modifiers !== Qt.NoModifier && event.modifiers !== Qt.KeypadModifier) return
                root._subscribeCurrentRow()
                event.accepted = true
            }
            Keys.onEnterPressed: function(event) {
                if (event.modifiers !== Qt.NoModifier && event.modifiers !== Qt.KeypadModifier) return
                root._subscribeCurrentRow()
                event.accepted = true
            }
            Keys.onSpacePressed: function(event) {
                if (event.modifiers !== Qt.NoModifier && event.modifiers !== Qt.KeypadModifier) return
                root._subscribeCurrentRow()
                event.accepted = true
            }
            // ADR-829：PageUp/PageDown 翻页、Home/End 首末行
            // （keyNavigationEnabled 只接上下单步）。
            Keys.onPressed: function(event) {
                FocusScroll.handleListNavKey(discoveryList, event, ListView.Contain)
            }

            delegate: Item {
                width: ListView.view.width
                height: rowCol.implicitHeight
                property string hubUrl: modelData.manifest_url || ""
                property int rowIndex: index
                objectName: "discoveryHubRow"
                // ADR-439（R4 第三遍）：键盘焦点态（H9 面板列表同款）。
                readonly property bool rowFocused:
                    ListView.isCurrentItem && discoveryList.activeFocus
                // ADR-797：Item 行此前无无障碍接口，行名取可见名称 +
                // 状态 + 推荐数（与行内三处 Text 同源）。
                Accessible.role: Accessible.ListItem
                Accessible.name: (modelData.name || modelData.repo_id)
                    + "，" + root._statusText(modelData.status)
                    + "，" + qsTr("被 %1 个 Hub 推荐").arg(modelData.endorsements || 0)
                Accessible.selectable: true
                Accessible.selected: ListView.isCurrentItem
                Accessible.description: root._statusExplanation(modelData.status)
                // ADR-839：读屏 Press 与 Enter/Space 同义（订阅
                // 当前行，守卫在 _subscribeCurrentRow 内：订阅中/
                // 已订阅不重复）；先同步焦点行再订阅。
                Accessible.onPressAction: {
                    discoveryList.currentIndex = rowIndex
                    root._subscribeCurrentRow()
                }

                ColumnLayout {
                    id: rowCol
                        anchors.fill: parent
                        spacing: 2

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 8

                        Text {
                            Layout.fillWidth: true
                            typography: Typography.Body
                            color: Theme.currentTheme.colors.textColor
                            elide: Text.ElideRight
                            text: modelData.name || modelData.repo_id
                        }

                        Text {
                            typography: Typography.Caption
                            color: Theme.currentTheme.colors.textSecondaryColor
                            text: root._statusText(modelData.status)

                            // HCI H8（ADR-432）：状态短句“很久没更新”的完整解释
                            // 放悬停提示（RepoEntriesPanel 失败 chip 同款写法）。
                            ToolTip {
                                id: statusTip
                                text: root._statusExplanation(modelData.status)
                                visible: (statusHover.hovered || statusTip.hovered) && modelData.status === "unmaintained"
                            }
                            HoverHandler { id: statusHover }
                        }

                        Text {
                            typography: Typography.Caption
                            color: Theme.currentTheme.colors.textSecondaryColor
                            // HCI H8（ADR-432）：“背书”是行话，换成人话。
                            text: qsTr("被 %1 个 Hub 推荐").arg(modelData.endorsements || 0)
                        }

                        BusyIndicator {
                            Accessible.name: qsTr("正在订阅%1…").arg(modelData.name || modelData.repo_id)
                            Layout.preferredWidth: 20
                            Layout.preferredHeight: 20
                            running: root._subState(modelData.manifest_url) === "subscribing"
                            visible: running
                        }

                        Button {
                            objectName: "discoverySubscribeButton"
                            property string hubUrl: modelData.manifest_url || ""
                            text: root._subscribeButtonText(modelData.manifest_url)
                            flat: true
                            enabled: root.bridge !== null
                                     && modelData.status !== "suspended"
                                     && root._subState(modelData.manifest_url) !== "subscribing"
                                     && !root._isSubscribed(modelData.manifest_url)
                            onClicked: root._subscribeHub(modelData.manifest_url)
                        }
                    }

                    // 订阅失败行（H1）：红字 + 「重试」，不再把用户拽回
                    // 「添加订阅」对话框；重试走同一 _subscribeHub。
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 8
                        visible: root._subState(modelData.manifest_url) === "failed"

                        Text {
                            Layout.fillWidth: true
                            objectName: "discoverySubscribeError"
                            property string hubUrl: modelData.manifest_url || ""
                            typography: Typography.Caption
                            color: Theme.currentTheme.colors.systemCriticalColor
                            wrapMode: Text.Wrap
                            text: root._subError(modelData.manifest_url)
                        }

                        Button {
                            objectName: "discoverySubscribeRetryButton"
                            property string hubUrl: modelData.manifest_url || ""
                            text: qsTr("重试")
                            flat: true
                            onClicked: root._subscribeHub(modelData.manifest_url)
                        }
                    }

                    Text {
                        Layout.fillWidth: true
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textSecondaryColor
                        elide: Text.ElideRight
                        text: modelData.description || ""
                        visible: (modelData.description || "").length > 0
                    }

                    Text {
                        Layout.fillWidth: true
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textSecondaryColor
                        elide: Text.ElideRight
                        text: (modelData.tags || []).join(" · ")
                        visible: (modelData.tags || []).length > 0
                    }

                    // D3-part2：背书人明细（只列验签通过的背书人 repo_id）与无效提示。
                    // 无效背书只有计数、没有名单——不给伪造者曝光位，也不让它抬高展示数。
                    Text {
                        Layout.fillWidth: true
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textSecondaryColor
                        elide: Text.ElideRight
                        // HCI H8（ADR-432）：“背书”换成“推荐”，与页头说明
                        // “有人推荐这个 Hub”统一措辞。
                        text: qsTr("由 %1 推荐").arg((modelData.endorsed_by || []).join("、"))
                        visible: (modelData.endorsed_by || []).length > 0
                    }

                    Text {
                        Layout.fillWidth: true
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.systemCriticalColor
                        wrapMode: Text.Wrap
                        text: qsTr("%1 条推荐未通过验证，已忽略").arg(modelData.endorsements_invalid || 0)
                        visible: (modelData.endorsements_invalid || 0) > 0
                    }

                    Text {
                        Layout.fillWidth: true
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textSecondaryColor
                        elide: Text.ElideRight
                        text: modelData.manifest_url || ""
                    }
                }

                // ADR-439（R4 第三遍）：键盘焦点环——焦点行描边，与
                // 「已订阅」禁用态区分；焦点在列表不在行内按钮上，订阅
                // 按钮禁用时焦点不丢。
                Rectangle {
                    anchors.fill: parent
                    anchors.margins: 1
                    color: "transparent"
                    border.width: 2
                    border.color: Theme.currentTheme.colors.primaryColor
                    radius: 6
                    visible: rowFocused
                }
            }
        }
    }
}
