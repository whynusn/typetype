.pragma library

/**
 * SourceBadges — 开源文库源的 trust/tier/rights 徽章文案与配色单一事实源。
 *
 * 使用方：RepoEntriesPanel（组头徽章）、RepoConfigDialog（信任状态行）、
 * SourceInfoDialog（tier 标签 / 权利信息）。新增 trust_state / source_type /
 * rights_status 时只改这里。
 *
 * 注意：.pragma library 无法访问 RinUI Theme 单例，配色函数由调用方
 * 传入 Theme.currentTheme.colors。
 */

// ---- 信任状态 ----

// 未知/空状态返回 ""（调用方据此隐藏徽章）
function trustLabel(state) {
    if (state === "verified") return qsTr("已验证")
    if (state === "pending") return qsTr("待确认")
    if (state === "failed") return qsTr("验证失败")
    if (state === "unverified") return qsTr("未验证")
    return ""
}

function trustColor(state, colors) {
    var c = colors && typeof colors === "object" ? colors : {}
    if (state === "verified") return c.systemSuccessColor
    if (state === "pending") return c.systemCautionColor
    if (state === "failed") return c.systemCriticalColor
    return c.textSecondaryColor
}

// ---- 源类型 tier ----

// 短标签（组头徽章）
function tierShort(type) {
    if (type === "ott-instance") return "L0"
    if (type === "ott-rule") return "L1"
    if (type === "ott-bridge") return "L2"
    if (type === "ott-script") return "L3"
    return ""
}

// 长标签（详情弹窗）
// HCI H8（ADR-432）：行话换成人话——L0/L1/L2/L3 是内部层级代号，
// 用户只关心“这是什么样的文本来源”，故只留人话标签。
function tierLabel(type) {
    if (type === "ott-instance") return qsTr("静态文本")
    if (type === "ott-rule") return qsTr("规则抓取")
    if (type === "ott-bridge") return qsTr("在线接口")
    if (type === "ott-script") return qsTr("脚本（需签名）")
    return qsTr("未知类型")
}

// ---- 源级权利状态（D6） ----

// active / 未知 / 空返回 ""（调用方据此隐藏徽章）；只有 disputed /
// taken-down / unmaintained 需要提醒用户
function rightsStatusLabel(status) {
    if (status === "disputed") return qsTr("权利争议")
    if (status === "taken-down") return qsTr("已下架")
    if (status === "unmaintained") return qsTr("无人维护")
    return ""
}

function rightsStatusColor(status, colors) {
    var c = colors && typeof colors === "object" ? colors : {}
    if (status === "disputed") return c.systemCautionColor
    if (status === "taken-down") return c.systemCriticalColor
    // ADR-462：unmaintained 降级展示——次要色弱化，不用警告色（继续服务，
    // 只是没人盯着上游变化）；与发现页「很久没更新」行同款弱化处理。
    if (status === "unmaintained") return c.textSecondaryColor
    return c.textSecondaryColor
}

// 详情弹窗里的状态长文案（active 返回 ""，调用方据此隐藏该行）
function rightsStatusText(status) {
    if (status === "disputed") return qsTr("存在权利争议，内容继续提供，请注意甄别")
    if (status === "taken-down") return qsTr("已被下架，不再提供新内容")
    if (status === "unmaintained") return qsTr("无人维护，内容继续提供，但可能过时")
    return ""
}

// ---- 认领中间态（ADR-465） ----

// 组头徽章短标签：只在 rights.status == unmaintained 且已认领时用，
// 替代「无人维护」——有人接手了，只是 manifest 状态还没改回。
function claimedBadgeLabel() {
    return qsTr("已认领")
}

// 详情弹窗里的认领长文案（claimedBy 为空时不带 handle）。
// 颜色沿用 unmaintained 的次要色（内容仍在服务、可能过时，认领只说明
// 有人盯着了，不代表已更新）。
function claimedStatusText(claimedBy) {
    if (typeof claimedBy === "string" && claimedBy.length > 0)
        return qsTr("已由 @%1 认领，源信息待更新").arg(claimedBy.slice(0, 200))
    return qsTr("已有人认领，源信息待更新")
}
