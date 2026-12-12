.pragma library
.import "CodePointText.js" as CodePointText

/**
 * TextSourceBehaviors — 载文来源的能力注册表 + 数据分派（QML 版 trait 的能力矩阵）。
 *
 * 两层抽象：
 *   1. capabilities[sourceKey]  → 每个来源能做什么（那张矩阵的权威来源）
 *   2. 分派函数（cardTitle / syncItems / loadList / itemsListPropertyName …）
 *      把 hub 的 switch 分支收进来，新增来源只加 1 条 entry。
 *
 * 职责边界：
 *   - capabilities：声明式，UI 直接读 flag 决定显隐。
 *   - 数据分派函数（cardXxx / syncItems / progressKeyAndId）：纯变换，无副作用。
 *   - loadList / syncItems：带 I/O，但把「调哪个 bridge 方法」的决定收进注册表，
 *     hub 只剩一行 dispatch：`var r = SrcBehav.syncItems(currentSource, rawData)`。
 */

var capabilities = {

    local: {
        supportsRefresh: true,
        supportsSearch: true,
        supportsProgress: true,
        supportsPreview: true,
        supportsShuffle: false,
        supportsEdit: true,
        supportsCountValidation: false,
        needsContentPrefetch: true,
        launchKind: "segmented_source",
        tier: "local",
        label: qsTr("本地文库"),
        icon: "ic_fluent_library_20_regular"
    },

    trainer: {
        supportsRefresh: true,
        supportsSearch: true,
        supportsProgress: true,
        supportsPreview: true,
        supportsShuffle: false,
        supportsEdit: false,
        supportsCountValidation: false,
        needsContentPrefetch: true,
        launchKind: "segmented_source",
        tier: "local",
        label: qsTr("练单器"),
        icon: "ic_fluent_apps_list_detail_20_regular"
    },

    custom: {
        supportsRefresh: false,
        supportsSearch: false,
        supportsProgress: false,
        supportsPreview: true,
        supportsShuffle: true,
        supportsEdit: false,
        supportsCountValidation: true,
        needsContentPrefetch: false,
        launchKind: "materialized_text",
        tier: "custom",
        label: qsTr("自定义"),
        icon: "ic_fluent_edit_20_regular"
    },

    wenlai: {
        supportsRefresh: false, supportsSearch: false, supportsProgress: false,
        supportsPreview: false, supportsShuffle: false, supportsEdit: false,
        supportsCountValidation: false, needsContentPrefetch: false,
        launchKind: "instant_source", tier: "instant",
        label: qsTr("晴发文"), icon: "ic_fluent_book_20_regular"
    },

    ai: {
        supportsRefresh: false, supportsSearch: false, supportsProgress: false,
        supportsPreview: false, supportsShuffle: false, supportsEdit: false,
        supportsCountValidation: false, needsContentPrefetch: false,
        launchKind: "instant_source", tier: "instant",
        label: qsTr("AI 推荐"), icon: "ic_fluent_sparkle_20_regular"
    },

    repos: {
        supportsRefresh: true,
        supportsSearch: true,
        supportsProgress: true,
        supportsPreview: true,
        supportsShuffle: false,
        supportsEdit: false,
        supportsCountValidation: false,
        needsContentPrefetch: false,
        launchKind: "federated_entry",
        tier: "repos",
        label: qsTr("开源文库"),
        icon: "ic_fluent_cloud_arrow_down_20_regular"
    }
}


/* =========================================================================
 * 形状守卫（ADR-725）：身份只认非空真字符串整串（容器强转的
 * "[object Object]" 不驻留、空 id 不互判），计数只认有限真数值并
 * 钳界，标题只认真字符串。capabilityFor 防原型键：sourceKey 为
 * "__proto__" / "constructor" / "toString" 时不得命中继承成员。
 * ========================================================================= */

function _isObject(v) {
    return v !== null && typeof v === "object" && !(Array.isArray(v) || Object.prototype.toString.call(v) === "[object V4Sequence]")
}

function _identity(v) {
    return typeof v === "string" && v.length > 0 && v.length <= 4096
        && v.indexOf("\u0000") === -1 ? v : ""
}

function _title(v) {
    return typeof v === "string" && v.length > 0 ? v.slice(0, 4096) : ""
}

function _count(v) {
    return typeof v === "number" && Number.isFinite(v)
        ? Math.max(0, Math.min(1000000000, Math.trunc(v))) : -1
}

function _firstIdentity(item, keys) {
    if (!_isObject(item)) return ""
    for (var i = 0; i < keys.length; i++) {
        var id = _identity(item[keys[i]])
        if (id) return id
    }
    return ""
}

function _firstTitle(item, keys) {
    if (!_isObject(item)) return ""
    for (var i = 0; i < keys.length; i++) {
        var t = _title(item[keys[i]])
        if (t) return t
    }
    return ""
}

function _firstCount(item, keys) {
    if (!_isObject(item)) return 0
    for (var i = 0; i < keys.length; i++) {
        var n = _count(item[keys[i]])
        if (n >= 0) return n
    }
    return 0
}

function capabilityFor(sourceKey) {
    return typeof sourceKey === "string"
        && Object.prototype.hasOwnProperty.call(capabilities, sourceKey)
        ? capabilities[sourceKey] : null
}

/* =========================================================================
 * 预览分派 — 统一处理所有来源的异步预览加载与去重
 * ========================================================================= */

// 对于每个需要 async prefetch 的来源，提取用于预览请求的标识
function previewId(sourceKey, item) {
    if (!item) return ""
    switch (sourceKey) {
    case "local":    return articleId(item)
    case "trainer":  return trainerId(item)
    }
    return ""
}

// 通过 bridge 发起异步预览请求，统一分派
function startPreview(bridge, sourceKey, id) {
    if (!bridge || !_identity(id)) return false
    try {
        switch (sourceKey) {
        case "local":
            if (typeof bridge.loadLocalArticlePreview !== "function")
                return false
            bridge.loadLocalArticlePreview(id)
            return true
        case "trainer":
            if (typeof bridge.loadTrainerPreview !== "function")
                return false
            bridge.loadTrainerPreview(id)
            return true
        }
    } catch (e) {
        return false
    }
    return false
}

/* =========================================================================
 * 公共辅助（纯变换）
 * ========================================================================= */

function articleId(article) {
    return _firstIdentity(article,
        ["articleId", "article_id", "id", "client_id"])
}

function articleTitle(article) {
    if (!_isObject(article)) return qsTr("未选择文章")
    return _firstTitle(article, ["title", "name", "filename"])
        || qsTr("未命名文章")
}
function articleCharCount(article) {
    return _firstCount(article,
        ["charCount", "char_count", "contentLength", "content_length", "length"])
}

function trainerId(item) {
    return _firstIdentity(item, ["trainerId", "trainer_id", "id"])
}
function trainerTitle(item) {
    if (!_isObject(item)) return qsTr("未选择词库")
    return _firstTitle(item, ["title", "name"]) || trainerId(item)
        || qsTr("未命名词库")
}
function trainerEntryCount(item) {
    return _firstCount(item, ["entryCount", "entry_count", "count"])
}



/* =========================================================================
 * 数据分派 —— 信息卡（cardTitle / cardCharCount / ...）
 * ========================================================================= */

function cardTitle(sourceKey, item, previewContent, customLabel) {
    if (sourceKey === "custom")
        return _title(customLabel) || qsTr("自定义文本")
    if (!_isObject(item)) return qsTr("未选择文本")

    switch (sourceKey) {
    case "local":    return articleTitle(item)
    case "trainer":  return trainerTitle(item)
    case "repos":    return _firstTitle(item, ["title", "source_label"])
                            || qsTr("开源文本")
    }
    return qsTr("未选择文本")
}

function cardCharCount(sourceKey, item, previewContent, customLen) {
    if (sourceKey === "custom") {
        var n = _count(customLen)
        return n >= 0 ? n : 0
    }
    if (!_isObject(item)) return 0

    switch (sourceKey) {
    case "local":    return articleCharCount(item)
    case "trainer":  return trainerEntryCount(item)
    case "repos":    return _firstCount(item, ["char_count", "charCount"])
    }
    return 0
}

function cardContent(sourceKey, item, previewContent, customText) {
    switch (sourceKey) {
    // ADR-690：预览截前 1000 字按码点，码元截断会拆代理对产孤立代理。
    case "custom":   return CodePointText.truncateToCodePoints(customText || "", 1000)
    case "local":    return CodePointText.truncateToCodePoints(previewContent || "", 1000)
    case "trainer":  return CodePointText.truncateToCodePoints(previewContent || "", 1000)
    case "repos":    return (_isObject(item) ? CodePointText.truncateToCodePoints(
        typeof item.content === "string" ? item.content
        : typeof item.preview === "string" ? item.preview : "", 1000) : "")
    }
    return ""
}

function progressKeyAndId(sourceKey, item, previewContent, customText) {
    switch (sourceKey) {
    case "local":
        return { key: "local_article", identifier: articleId(item) || "" }
    case "trainer":
        return { key: "trainer", identifier: trainerId(item) || "" }
    case "custom":
        return { key: "custom_text",
                 identifier: typeof customText === "string" ? customText : "" }
    case "repos":
        // 进度键格式：ott:{authority}:{entry_id}@{revision_id}
        var authority = _firstIdentity(item, ["_authority", "authority"])
        var entryId = _firstIdentity(item, ["entry_id"])
        var revisionId = _isObject(item)
                ? (_firstIdentity(item, ["current_revision_id", "revision_id"])
                   || (item.current_revision_id === undefined
                       && item.revision_id === undefined ? "v1" : ""))
                : ""
        if (authority && entryId && revisionId) {
            return {
                key: "ott",
                identifier: authority + ":" + entryId + "@" + revisionId
            }
        }
        return { key: "", identifier: "" }
    }
    return { key: "", identifier: "" }
}

/* =========================================================================
 * 列表同步分派 —— syncItems(sourceKey, rawData) → { items, statusMessage }
 * 把「原始 bridge 数据 → 统一的 { title, subtitle, raw } 列表」的 per-source
 * 变换收进注册表。新增来源只需加一个 convertXxx 函数。
 * ========================================================================= */

function _syncLocal(articles) {
    var arr = []
    if ((Array.isArray(articles) || Object.prototype.toString.call(articles) === "[object V4Sequence]")) {
        var n = Math.min(articles.length, 20000)
        for (var i = 0; i < n; i++) {
            var a = articles[i]
            if (!_isObject(a)) continue
            arr.push({ title: articleTitle(a), subtitle: qsTr("%1 字").arg(articleCharCount(a)), raw: a })
        }
    }
    var message = arr.length > 0 ? qsTr("已加载 %1 篇本地文章").arg(arr.length) : qsTr("未找到本地文章")
    return { items: arr, statusMessage: message }
}

function _syncTrainer(items) {
    var arr = []
    if ((Array.isArray(items) || Object.prototype.toString.call(items) === "[object V4Sequence]")) {
        var n = Math.min(items.length, 20000)
        for (var i = 0; i < n; i++) {
            var it = items[i]
            if (!_isObject(it)) continue
            arr.push({ title: trainerTitle(it), subtitle: qsTr("%1 项").arg(trainerEntryCount(it)), raw: it })
        }
    }
    var message = arr.length > 0 ? qsTr("已加载 %1 个词库").arg(arr.length) : qsTr("未找到练单器词库")
    return { items: arr, statusMessage: message }
}

function _syncEntries(entries) {
    var arr = []
    if ((Array.isArray(entries) || Object.prototype.toString.call(entries) === "[object V4Sequence]")) {
        var n = Math.min(entries.length, 20000)
        for (var i = 0; i < n; i++) {
            var e = entries[i]
            if (!_isObject(e)) continue
            var count = _firstCount(e, ["char_count", "charCount"])
            var subtitleParts = []
            if (_title(e.source_label)) subtitleParts.push(_title(e.source_label))
            if (count > 0) subtitleParts.push(qsTr("%1 字").arg(count))
            arr.push({
                title: _firstTitle(e, ["title", "source_label"]) || qsTr("开源文本"),
                subtitle: subtitleParts.join(" · "),
                raw: e
            })
        }
    }
    var message = arr.length > 0 ? qsTr("已加载 %1 条开源文本").arg(arr.length) : qsTr("暂无可加载的开源文本")
    return { items: arr, statusMessage: message }
}

function syncItems(sourceKey, rawData) {
    switch (sourceKey) {
    case "local":    return _syncLocal(rawData)
    case "trainer":  return _syncTrainer(rawData)
    case "repos":    return _syncEntries(rawData)
    }
    return { items: [], statusMessage: "" }
}


/* =========================================================================
 * 列表加载分派 —— loadList(bridge, sourceKey) → 发出对应 bridge 调用 + 状态消息
 * custom 无列表，返回 null。
 * ========================================================================= */

function loadList(bridge, sourceKey) {
    if (!bridge) return null
    try {
        switch (sourceKey) {
        case "local":
            if (typeof bridge.loadLocalArticles !== "function") return null
            bridge.loadLocalArticles()
            return qsTr("正在扫描本地文库...")
        case "trainer":
            if (typeof bridge.loadTrainers !== "function") return null
            bridge.loadTrainers()
            return qsTr("正在扫描练单器词库...")
        case "repos":
            if (typeof bridge.loadFederatedEntries !== "function") return null
            bridge.loadFederatedEntries()  // 同步读取已存快照，零网络
            return qsTr("正在读取开源文库...")
        }
    } catch (e) {
        return null
    }
    return null  // custom 无列表加载
}


/* =========================================================================
 * 加载中继 —— isLoading(sourceKey, bridge, hub)
 * ========================================================================= */

function isLoading(sourceKey, bridge, hub) {
    if (!bridge) return false
    switch (sourceKey) {
    case "local":    return bridge.localArticleLoading === true
    case "trainer":  return bridge.trainerLoading === true
    case "repos":    return bridge.federatedEntriesLoading === true
    case "custom":   return false
    }
    return false
}


/* =========================================================================
 * 当前来源列表属性名 —— 供 selectListItem 统一读取
 * ========================================================================= */

function itemsListPropertyName(sourceKey) {
    return typeof sourceKey === "string" && sourceKey.length > 0
        && sourceKey.length <= 64 ? sourceKey + "Items" : ""
}
