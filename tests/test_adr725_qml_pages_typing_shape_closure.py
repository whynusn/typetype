"""ADR-725 A 组：QML pages/typing 直达面形状收口测试。

口径：bool 只认真 bool、校验在写状态/派发前、失败不写状态、
计数钳界、身份整串拒绝、合法语义逐字保留、不改可见文案。
以静态守卫断言为主：读 QML 断言守卫存在、危险旧式不存在，
并断言关键守卫排在写状态/派发之前。
"""

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PAGES = ROOT / "src" / "qml" / "pages"
TYPING = ROOT / "src" / "qml" / "typing"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _before(source: str, guard: str, action: str) -> bool:
    return (
        guard in source
        and action in source
        and source.index(guard) < source.index(action)
    )


# (文件, 必须存在的守卫片段)
GUARDS = [
    # 1 TypingEndedHandler
    (TYPING / "TypingEndedHandler.qml", 'typeof sliceMode !== "boolean"'),
    (TYPING / "TypingEndedHandler.qml", 'sliceResult !== "advance"'),
    (TYPING / "TypingEndedHandler.qml", 'onFailAction !== "retype"'),
    (TYPING / "TypingEndedHandler.qml", 'onFailAction !== "shuffle"'),
    (TYPING / "TypingEndedHandler.qml", "isWenlaiActive = isWenlaiActive === true;"),
    # 2 TypingPaneTextHandler
    (
        TYPING / "TypingPaneTextHandler.qml",
        'typeof plainText !== "string" || plainText.length === 0',
    ),
    (
        TYPING / "TypingPaneTextHandler.qml",
        'typeof upperText !== "string" || upperText.length === 0',
    ),
    (TYPING / "TypingPaneTextHandler.qml", 'typeof plainText !== "string") return;'),
    # 3 TextLoadHubPage
    (PAGES / "TextLoadHubPage.qml", "isPlainObject: function(value)"),
    (PAGES / "TextLoadHubPage.qml", "isSourceKey: function(key)"),
    (PAGES / "TextLoadHubPage.qml", "isSafeAuthority: function(value)"),
    (PAGES / "TextLoadHubPage.qml", 'value !== "__proto__"'),
    (PAGES / "TextLoadHubPage.qml", 'typeof params.fullText !== "boolean"'),
    (PAGES / "TextLoadHubPage.qml", "if (params.fullText === true)"),
    (PAGES / "TextLoadHubPage.qml", "!root._shape.isPlainObject(params)"),
    (PAGES / "TextLoadHubPage.qml", "!root._shape.isPlainObject(entry)"),
    (PAGES / "TextLoadHubPage.qml", 'typeof entry.content !== "string"'),
    (
        PAGES / "TextLoadHubPage.qml",
        "(SrcBehav.capabilities[root.currentSource] || {}).supportsPreview === true",
    ),
    (
        PAGES / "TextLoadHubPage.qml",
        "(SrcBehav.capabilities[root.currentSource] || {}).supportsEdit === true",
    ),
    (
        PAGES / "TextLoadHubPage.qml",
        "(SrcBehav.capabilities[root.currentSource] || {}).supportsRefresh === true",
    ),
    (
        PAGES / "TextLoadHubPage.qml",
        "(SrcBehav.capabilities[root.currentSource] || {}).supportsProgress === true",
    ),
    (PAGES / "TextLoadHubPage.qml", "if (!root._shape.isArrayValue(entries)) return"),
    (PAGES / "TextLoadHubPage.qml", "[object V4Sequence]"),
    (PAGES / "TextLoadHubPage.qml", "!root._shape.isPlainObject(entries[v])"),
    (PAGES / "TextLoadHubPage.qml", "var next = Object.create(null)"),
    (PAGES / "TextLoadHubPage.qml", "if (root._shape.isSourceKey(key))"),
    (PAGES / "TextLoadHubPage.qml", "success = success === true"),
    (PAGES / "TextLoadHubPage.qml", 'typeof content !== "string") return'),
    # 4 TypingPage / TypingHistoryHandler
    (PAGES / "TypingPage.qml", "Math.max(1, Math.min(10000, Math.floor(maxRows)))"),
    (PAGES / "TypingPage.qml", "historyArea.tableModel.rows.length === 0) return;"),
    (PAGES / "TypingPage.qml", "_trimGuard > _trimLimit"),
    (TYPING / "TypingHistoryHandler.qml", "Array.isArray(newRecord)"),
    (TYPING / "TypingHistoryHandler.qml", 'key === "__proto__"'),
    (
        TYPING / "TypingHistoryHandler.qml",
        "Math.max(1, Math.min(10000, Math.floor(root.maxRows)))",
    ),
    (TYPING / "TypingHistoryHandler.qml", 'typeof newRecord.segmentNo !== "string"'),
    # 5 UploadTextPage
    (PAGES / "UploadTextPage.qml", "success = success === true;"),
    (PAGES / "UploadTextPage.qml", 'if (typeof preview !== "string") preview = "";'),
    (PAGES / "UploadTextPage.qml", 'if (typeof path !== "string") return;'),
    # 6 WeakCharsPage
    (PAGES / "WeakCharsPage.qml", "var _bad = !Array.isArray(data)"),
    (PAGES / "WeakCharsPage.qml", "[object V4Sequence]"),
    (PAGES / "WeakCharsPage.qml", 'typeof row.ch !== "string"'),
    (PAGES / "WeakCharsPage.qml", 'weakCharsLoadStatus.failLoad("");'),
    # 7 TextSourceListPanel
    (TYPING / "TextSourceListPanel.qml", "if (!Array.isArray(sourceItems)"),
    (
        TYPING / "TextSourceListPanel.qml",
        'typeof candidate.title !== "string") return;',
    ),
    (
        TYPING / "TextSourceListPanel.qml",
        'typeof candidate.subtitle !== "string") return;',
    ),
    # 8 TypingActivationHandler
    (TYPING / "TypingActivationHandler.qml", "active = active === true;"),
    (TYPING / "TypingActivationHandler.qml", "hasBridge = hasBridge === true;"),
    (TYPING / "TypingActivationHandler.qml", "sliceMode = sliceMode === true;"),
    (TYPING / "TypingActivationHandler.qml", 'typeof startupKey !== "string") return;'),
    (
        TYPING / "TypingActivationHandler.qml",
        'typeof loadErrorMessage !== "string") return;',
    ),
    (TYPING / "TypingActivationHandler.qml", "!isFinite(upperTextLength)"),
    # 9 SliceCriteriaPanel
    (
        TYPING / "SliceCriteriaPanel.qml",
        "function _validExternal(value, minValue, maxValue)",
    ),
    (TYPING / "SliceCriteriaPanel.qml", "function _validOnFailAction(value)"),
    (
        TYPING / "SliceCriteriaPanel.qml",
        "function _parseDecimalText(text, maxValue, fallback)",
    ),
    (TYPING / "SliceCriteriaPanel.qml", r"/^\s*\d+(\.\d+)?\s*$/"),
    (TYPING / "SliceCriteriaPanel.qml", "_validExternal(keyStrokeMinValue, 0, 99.99)"),
    (TYPING / "SliceCriteriaPanel.qml", "_validExternal(passCountMinValue, 1, 9999)"),
    (TYPING / "SliceCriteriaPanel.qml", "visible: root.autoDecreaseEnabled === true"),
    (TYPING / "SliceCriteriaPanel.qml", "checked: root.autoDecreaseEnabled === true"),
    # 10 SegmentNavigator / LoadResultHandler / ZitiHint
    (TYPING / "TypingSegmentNavigator.qml", "wenlaiLoading = wenlaiLoading === true;"),
    (
        TYPING / "TypingSegmentNavigator.qml",
        "isWenlaiActive = isWenlaiActive === true;",
    ),
    (TYPING / "TypingLoadResultHandler.qml", "aiTextLoading = aiTextLoading === true;"),
    (
        TYPING / "TypingLoadResultHandler.qml",
        'typeof text !== "string" || text.length === 0',
    ),
    (TYPING / "TypingLoadResultHandler.qml", 'kind = "text";'),
    (TYPING / "TypingZitiHint.qml", "zitiEnabled = zitiEnabled === true;"),
    (TYPING / "TypingZitiHint.qml", 'typeof upperText !== "string"'),
    (TYPING / "TypingZitiHint.qml", "Math.floor(cursorPos) !== cursorPos"),
    (TYPING / "TypingZitiHint.qml", 'typeof hint === "string" ? hint : ""'),
    # 11 ShareFormatter / MainLayout / RestoreDialog / UpperPane / Notifier
    (TYPING / "TypingShareFormatter.qml", r"/^\d+\/\d+$/"),
    (
        TYPING / "TypingShareFormatter.qml",
        "sliceIndex = Math.max(1, Math.min(totalSliceCount, sliceIndex));",
    ),
    (
        TYPING / "TypingShareFormatter.qml",
        "seg = Math.max(1, Math.min(segTotal, seg));",
    ),
    (TYPING / "TypingShareFormatter.qml", 'title = typeof title === "string"'),
    (TYPING / "TypingShareFormatter.qml", 'text = typeof text === "string"'),
    (
        TYPING / "TypingMainLayout.qml",
        'typeof height !== "number" || !isFinite(height)) return;',
    ),
    (
        TYPING / "SliceProgressRestoreDialog.qml",
        'if (typeof title !== "string") return "";',
    ),
    (TYPING / "SliceProgressRestoreDialog.qml", "root._num(root._info.saved_ks)"),
    (TYPING / "UpperPane.qml", "Math.floor(cursorPos) !== cursorPos"),
    (TYPING / "TypingNotifier.qml", "!isFinite(duration)"),
    (
        TYPING / "TypingNotifier.qml",
        "Math.max(-1, Math.min(60000, Math.floor(duration)))",
    ),
]


@pytest.mark.parametrize("path,guard", GUARDS, ids=[g[1][:48] for g in GUARDS])
def test_guard_present(path, guard):
    assert guard in _read(path), f"{path.name} missing guard: {guard}"


# (文件, 不得再出现的危险旧式)
FORBIDDEN = [
    (
        PAGES / "TextLoadHubPage.qml",
        "SrcBehav.capabilities[root.currentSource].supports",
    ),
    (PAGES / "TextLoadHubPage.qml", "if (params.fullText)"),
    (PAGES / "TextLoadHubPage.qml", "var next = {}"),
    (TYPING / "SliceCriteriaPanel.qml", "Math.round(parseFloat(text) * 100)"),
    (TYPING / "SliceProgressRestoreDialog.qml", "root.progressInfo.saved_ks.toFixed"),
    (TYPING / "SliceProgressRestoreDialog.qml", "root.progressInfo."),
    (
        TYPING / "TypingShareFormatter.qml",
        "parseInt(wenlaiParts[0]) || 1;\n            segTotal = parseInt(wenlaiParts[1]) || 0;\n        } else if (textId && textId > 0) {\n            seg = textId;\n        }\n        // 段号信息",
    ),
]


@pytest.mark.parametrize("path,old", FORBIDDEN, ids=[f[1][:48] for f in FORBIDDEN])
def test_dangerous_old_form_absent(path, old):
    assert old not in _read(path), f"{path.name} still has: {old}"


def test_ended_guard_before_dispatch():
    src = _read(TYPING / "TypingEndedHandler.qml")
    assert _before(src, 'typeof sliceMode !== "boolean"', "root.sliceAdvanceNext();")
    assert _before(
        src, "isWenlaiActive = isWenlaiActive === true;", "root.wenlaiAutoNext();"
    )


def test_pane_text_guard_before_clearing():
    src = _read(TYPING / "TypingPaneTextHandler.qml")
    assert _before(
        src, "plainText.length === 0) return;", "root.clearLoadErrorRequested();"
    )
    retype = src[src.index("function handleRetypeRequest") :]
    assert _before(
        retype, "upperText.length === 0) return;", "root.clearLowerPaneRequested();"
    )


def test_hub_entry_guard_before_selected_item_write():
    src = _read(PAGES / "TextLoadHubPage.qml")
    assert _before(
        src, "!root._shape.isPlainObject(entry)", "root.selectedItem = entry"
    )
    assert _before(src, "typeof params.fullText", "appBridge.loadFullText(")
    assert _before(
        src,
        "if (!root._shape.isArrayValue(entries)) return",
        "root.federatedEntries = entries || []",
    )
    assert _before(
        src, "!root._shape.isSafeAuthority(authority)", "next[authority] = status"
    )


def test_weak_chars_validation_before_finish_and_clear():
    src = _read(PAGES / "WeakCharsPage.qml")
    assert _before(
        src, "var _bad = !Array.isArray(data)", "weakCharsLoadStatus.finishLoad();"
    )
    assert _before(src, 'typeof row.ch !== "string"', "weakCharsModel.clear()")


def test_source_list_validation_before_clear():
    src = _read(TYPING / "TextSourceListPanel.qml")
    assert _before(src, "if (!Array.isArray(sourceItems)", "listModel.clear()")


def test_activation_startup_key_before_first_activation_consume():
    src = _read(TYPING / "TypingActivationHandler.qml")
    assert _before(
        src, 'typeof startupKey !== "string") return;', "root.firstActivation = false;"
    )


def test_history_guard_before_insert():
    src = _read(TYPING / "TypingHistoryHandler.qml")
    assert _before(
        src, "Array.isArray(newRecord)", "root.insertRecordRequested(newRecord);"
    )


def test_upload_success_normalized_before_clearing_form():
    src = _read(PAGES / "UploadTextPage.qml")
    handler = src[src.index("onUploadResultReceived") :]
    assert _before(handler, "success = success === true;", 'titleCard.titleText = "";')
    assert _before(
        src, 'typeof preview !== "string"', "contentArea.previewText = preview;"
    )


def test_slice_criteria_guard_before_spin_write():
    src = _read(TYPING / "SliceCriteriaPanel.qml")
    assert _before(
        src,
        "_validExternal(keyStrokeMinValue, 0, 99.99)",
        "keyStrokeMinSpin.value = Math.round(keyStrokeMinValue * 100);",
    )
    assert src.count("_validExternal(") >= 14  # 7 个 handler + 7 处 apply
    assert src.count("root._parseDecimalText(text,") == 2


def test_legit_branch_lines_preserved():
    """合法语义逐字保留：原分支/派发行仍在。"""
    ended = _read(TYPING / "TypingEndedHandler.qml")
    assert 'else if (onFailAction !== "none")' in ended
    assert 'else if (isWenlaiActive && wenlaiSegmentMode === "auto")' in ended
    share = _read(TYPING / "TypingShareFormatter.qml")
    assert "if (sliceMode && totalSliceCount > 0)" in share
    assert "else if (isWenlaiActive && wenlaiSegmentLabel)" in share
    hub = _read(PAGES / "TextLoadHubPage.qml")
    assert "root.federatedEntries = entries || []" in hub
    assert "root.selectedItem = entry" in hub
