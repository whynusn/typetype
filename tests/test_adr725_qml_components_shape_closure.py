"""ADR-725 B 组：QML components/managers 直达面形状收口静态守卫。

口径：bool 只认真 bool、校验在写状态/派发前、失败不写状态、
原型键不命中、容器只认真数组（不逐字拆）、合法语义保留、
不改可见文案。QML 无单测运行时，沿既有 QML 静态契约测试口径
断言守卫形状存在、旧裸读形状消失。
"""

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
COMPONENTS = ROOT / "src" / "qml" / "components"
MANAGERS = ROOT / "src" / "qml" / "managers"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


SOURCE_INFO = _read(COMPONENTS / "SourceInfoDialog.qml")
REPO_CONFIG = _read(COMPONENTS / "RepoConfigDialog.qml")
SUBSCRIPTIONS = _read(COMPONENTS / "SubscriptionsDialog.qml")
REPO_ENTRIES = _read(COMPONENTS / "RepoEntriesPanel.qml")
AI_PANEL = _read(COMPONENTS / "AiSourcePanel.qml")
WENLAI_PANEL = _read(COMPONENTS / "WenlaiSourcePanel.qml")
NOTIFY = _read(MANAGERS / "AppNotificationManager.qml")

# (源码, 必须存在的守卫形状) —— 每条即一个断言点。
GUARDS = [
    # 1 SourceInfoDialog：覆盖下标/间隔/模式/时间戳
    (SOURCE_INFO, "if (!Number.isInteger(index) || index < 0 || index > 4) return"),
    (SOURCE_INFO, 'typeof seconds !== "number" || !isFinite(seconds) || seconds <= 0'),
    (SOURCE_INFO, 'if (policy.mode === "interval")'),
    (SOURCE_INFO, 'if (policy.mode === "on_demand") return "manual"'),
    (SOURCE_INFO, 'if (policy.mode === "static") return "static"'),
    (SOURCE_INFO, 'override.mode === "on_demand" || override.mode === "static"'),
    (SOURCE_INFO, 'else if (override.mode === "interval")'),
    (SOURCE_INFO, "function _formatTimestamp(value)"),
    (SOURCE_INFO, 'typeof value !== "number" || !isFinite(value) || value <= 0'),
    (SOURCE_INFO, "isNaN(date.getTime())"),
    (SOURCE_INFO, "Array.isArray(appBridge.refreshingFederatedSources)"),
    (SOURCE_INFO, "Object.prototype.hasOwnProperty.call(statuses, root.authority)"),
    (SOURCE_INFO, "Object.prototype.hasOwnProperty.call(overrides, root.authority)"),
    (SOURCE_INFO, "Array.isArray(repos)"),
    (SOURCE_INFO, "root._isObject(repos[i])"),
    (SOURCE_INFO, "Array.isArray(repos)"),
    (SOURCE_INFO, 'typeof message === "string" && message.length > 0'),
    (SOURCE_INFO, "} finally {\n            root._syncingOverride = false"),
    # 2 AppNotificationManager：队列/duration/上限
    (NOTIFY, "if (idx < 0) return"),
    (NOTIFY, "internal.pending.unshift(next)"),
    (NOTIFY, "internal.pending.unshift(data)"),
    (NOTIFY, 'typeof duration !== "number" || !isFinite(duration)'),
    (NOTIFY, "(duration !== -1 && duration <= 0)"),
    (NOTIFY, "return Math.max(1, maxVisible)"),
    (NOTIFY, "readonly property int maxPending: 50"),
    (NOTIFY, "internal.pending.length < internal.maxPending"),
    (NOTIFY, "Array.isArray(opts.actions)"),
    (NOTIFY, "showCopy: opts.showCopy === true"),
    (NOTIFY, "return false"),
    (NOTIFY, "return true"),
    # 3 RepoConfigDialog：repos/清单/releases 段/pin
    (REPO_CONFIG, "Array.isArray(repos)"),
    (REPO_CONFIG, "root._isObject(repos[i])"),
    (REPO_CONFIG, "Array.isArray(root._repo.unsupported_sources)"),
    (REPO_CONFIG, "Array.isArray(root._repo.taken_down_sources)"),
    (REPO_CONFIG, "function _unsupportedText()"),
    (REPO_CONFIG, "function _takenDownSources()"),
    (REPO_CONFIG, "/^[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?$/.test(parts[3])"),
    (REPO_CONFIG, "/^[A-Za-z0-9._-]+$/.test(parts[4])"),
    (REPO_CONFIG, 'parts[4] !== "." && parts[4] !== ".."'),
    (REPO_CONFIG, 'if (typeof ref !== "string")'),
    (REPO_CONFIG, 'if (ref === "@"'),
    (REPO_CONFIG, r"/[\u0000-\u001f\u007f\ud800-\udfff]/.test(ref)"),
    (REPO_CONFIG, "if (!appBridge) return"),
    (REPO_CONFIG, "if (repo !== null && !root._isObject(repo)) repo = null"),
    # 4 RepoEntriesPanel：状态/刷新集合/筛选/条目/选中/bool 派发
    (REPO_ENTRIES, "Object.prototype.hasOwnProperty.call(root.sourceStatuses, key)"),
    (REPO_ENTRIES, "!root._isObject(root.sourceStatuses)"),
    (REPO_ENTRIES, "Array.isArray(root.refreshingSources)"),
    (REPO_ENTRIES, 'if (typeof key !== "string" || key === "") return false'),
    (REPO_ENTRIES, "Array.isArray(rawLabels)"),
    (REPO_ENTRIES, 'if (typeof rawLabels[j] === "string") labels.push(rawLabels[j])'),
    (REPO_ENTRIES, "} finally {\n            root._filterSyncing = false"),
    (REPO_ENTRIES, 'typeof entry.content === "string"'),
    (REPO_ENTRIES, 'typeof entry.preview === "string"'),
    (REPO_ENTRIES, "isFinite(entry.char_count)"),
    (REPO_ENTRIES, "isFinite(entry.charCount)"),
    (REPO_ENTRIES, 'if (typeof message !== "string") message = ""'),
    (REPO_ENTRIES, 'entry.entry_id === ""'),
    (REPO_ENTRIES, "loadDirect === true"),
    (REPO_ENTRIES, 'if (typeof want !== "boolean") return'),
    (REPO_ENTRIES, "expanded: item.rowGroupExpanded === true"),
    (REPO_ENTRIES, "Array.isArray(root.entries)"),
    # 5 SubscriptionsDialog：计数只认真数组、repos 过滤
    (SUBSCRIPTIONS, "Array.isArray(value)"),
    (SUBSCRIPTIONS, "root._listCount(repo.authorities)"),
    (SUBSCRIPTIONS, "root._listCount(repo.taken_down_sources)"),
    (SUBSCRIPTIONS, "root._listCount(modelData.taken_down_sources)"),
    (SUBSCRIPTIONS, "Array.isArray(repos)"),
    (SUBSCRIPTIONS, "if (root._isObject(repos[i])) rows.push(repos[i])"),
    (SUBSCRIPTIONS, "if (!root._isObject(repo)) return"),
    # 6 Ai/Wenlai：bool 只认真 bool
    (AI_PANEL, "appBridge.hasAiApiKey === true"),
    (AI_PANEL, "appBridge.aiTextLoading === true"),
    (WENLAI_PANEL, "appBridge.wenlaiLoggedIn === true"),
    (WENLAI_PANEL, "appBridge.wenlaiLoading === true"),
]


@pytest.mark.parametrize("source,needle", GUARDS, ids=[n[:48] for _, n in GUARDS])
def test_adr725_guard_present(source, needle):
    assert needle in source


def test_adr725_guard_count_at_least_40():
    assert len(GUARDS) >= 40


# 旧裸读形状必须消失（毒化入口）。
ABSENT = [
    (SOURCE_INFO, "statuses[root.authority] || null"),
    (SOURCE_INFO, "new Date(root._status.last_checked_at * 1000)"),
    (SOURCE_INFO, "override.interval_seconds <= 3600"),
    (NOTIFY, "if (internal.active.length < maxVisible)"),
    (REPO_CONFIG, "root._repo.unsupported_sources.join"),
    (REPO_CONFIG, 'ref = (ref || "").trim()'),
    (REPO_ENTRIES, "return entry.content || entry.preview"),
    (REPO_ENTRIES, "return entry.char_count || entry.charCount"),
    (REPO_ENTRIES, "(key in root.sourceStatuses)"),
    (REPO_ENTRIES, "if (loadDirect || root._isSelected(info.entry))"),
    (SUBSCRIPTIONS, "repo.authorities ? repo.authorities.length : 0"),
    (SUBSCRIPTIONS, "root._repos = repos || []"),
    (AI_PANEL, "appBridge && appBridge.hasAiApiKey)"),
    (WENLAI_PANEL, "appBridge && appBridge.wenlaiLoggedIn)"),
]


@pytest.mark.parametrize("source,needle", ABSENT, ids=[n[:48] for _, n in ABSENT])
def test_adr725_poison_shape_absent(source, needle):
    assert needle not in source


def test_apply_override_guard_precedes_dispatch():
    body = SOURCE_INFO[SOURCE_INFO.index("function _applyOverride(index)") :]
    assert body.index("Number.isInteger(index)") < body.index(
        "appBridge.setSourceRefreshOverride"
    )
    assert body.index("Number.isInteger(index)") < body.index(
        "appBridge.clearSourceRefreshOverride"
    )


def test_pin_applying_set_only_after_bridge_check():
    for func in ("function _applyPin()", "function _clearPin()"):
        body = REPO_CONFIG[REPO_CONFIG.index(func) :]
        assert body.index("if (!appBridge) return") < body.index(
            "root._pinApplying = true"
        )


def test_notification_destroyed_guard_precedes_queue_drain():
    body = NOTIFY[NOTIFY.index("function onNotificationDestroyed(obj)") :]
    assert body.index("if (idx < 0) return") < body.index("internal.pending.shift()")


def test_legal_semantics_preserved():
    # 合法路径文案/派发不变：覆盖五档、通知默认时长、钉扎入口。
    assert (
        "appBridge.setSourceRefreshOverride(root.authority, mode, seconds)"
        in SOURCE_INFO
    )
    assert "duration = 2500" in NOTIFY
    assert "appBridge.setRepoPinnedRef(root.repoUrl, ref)" in REPO_CONFIG
    assert "root.entryActivated(info.entry)" in REPO_ENTRIES
    assert "root.entryClicked(info.entry)" in REPO_ENTRIES
