.pragma library

/**
 * SearchText — QML 侧搜索折叠单点（ADR-691）。
 *
 * 与后端 utils.text_normalize.fold_for_search 同口径：NFKC +
 * casefold，只用于查找匹配。旧口径只做 toLowerCase 子串：
 * 中文输入法打出的全角「ＴＡＮＧ」搜不到半角标题、NFD 标题
 * （macOS 侧文本常见）搜不到 NFC 查询、多词换序（「李白
 * 唐诗」）整串子串永不命中。折叠后全角/半角、NFC/NFD、
 * 兼容字（ﬁ/①）同查；多词为 AND 语义，词可落在不同字段。
 *
 * JS 无 casefold：toLowerCase 后补两处与 Python casefold 的
 * 已知差异——ß→ss（ẞ 先 lower 成 ß 再补）、词尾 ς→σ
 * （toLowerCase 的上下文词尾形）。零宽空格/BOM 视作词界
 * 空格（粘贴文本常见），与后端一致。改一处须同步另一处，
 * 收口测试以样本表锁死双实现一致。
 */

function foldForSearch(text) {
    return (typeof text === "string" ? text : "")
        .normalize("NFKC")
        .toLowerCase()
        .replace(/ß/g, "ss")
        .replace(/ς/g, "σ")
        .replace(/[\u200b\ufeff]/g, " ");
}

// 查询切词：折叠后按任意空白（半角/全角/NBSP 等）切分。
function searchTokens(query) {
    var parts = foldForSearch(query).split(/\s+/);
    var tokens = [];
    for (var i = 0; i < parts.length && tokens.length < 64; i++) {
        if (parts[i])
            tokens.push(parts[i]);
    }
    return tokens;
}

// 每词都是折叠后 haystack 的子串才命中；空查询恒命中。
function matchesSearch(haystack, query) {
    var tokens = searchTokens(query);
    if (tokens.length === 0)
        return true;
    var folded = foldForSearch(haystack);
    for (var i = 0; i < tokens.length; i++) {
        if (folded.indexOf(tokens[i]) === -1)
            return false;
    }
    return true;
}
