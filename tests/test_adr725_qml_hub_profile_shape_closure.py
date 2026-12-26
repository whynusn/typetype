"""ADR-725 D 组收口：QML hub/profile/weakchars/helpers/upload/shell
直达面形状收口。

探针（旧口径）：发现页/添加订阅状态表以 URL 为键，url="__proto__"
赋值只改原型丢状态、"constructor"/"toString" 命中继承成员冒充
已订阅，tag 同名被误判已见整条丢失；注册表 payload.hubs 为字符串
逐字成行、tags 为字符串时 delegate .join 裸崩、endorsements 为
Infinity 毒化排序；订阅派发抛错卡在 subscribing、添加订阅任一
reposChanged 冒充成功清等待态；启动 criteria condition_on="false"
truthy 误启用达标、阈值 NaN/字符串驻留落盘、slice_size=Infinity
派发、联邦身份毒化先导航后崩；选择下标 NaN 直达 items[NaN].raw
裸崩、恢复信息 JSON.parse 畸形中断继续流程；helpers 纯函数对
非字符串/非有限数值裸崩或强转（charAtUnit NaN 取首字、截断
NaN 绕上限、articleId 空 id 互判与 [object Object] 驻留、
syncItems 字符串逐字拆、isLoading "false" truthy）；profile
格式化 Number(true)/Number([5])/Infinity 冒充指标、趋势
Infinity 穿过 !isNaN 撑爆 axisMax；weakchars 持久参数/材料回包
毒化驻留、_restoringParams 抛错卡死、明细原型键冒充数值；
upload success="false" 冒充导入成功清表单。

口径与全仓一致：bool 只认 ===true，数组 Array.isArray 收口并
slice 上限，映射 hasOwnProperty/Object.create(null) 防原型键，
数值只认 typeof number 且 Number.isFinite 并钳界，校验在写
状态/清模型/派发之前、失败不写状态不清旧数据、同步标志
try/finally 复位，身份整串拒绝，parseFloat 整串正则。
合法语义逐字保留、不改可见文案。
"""

from pathlib import Path

import pytest
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QJSEngine

ROOT = Path(__file__).resolve().parents[1]


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


# 静态守卫点：(文件, 必须存在的守卫子串)
GUARDS = [
    # ---- hub：发现页 ----
    ("src/qml/hub/HubRegistryDiscoveryDialog.qml", "Object.create(null)"),
    (
        "src/qml/hub/HubRegistryDiscoveryDialog.qml",
        "hasOwnProperty.call(root._subStates, url)",
    ),
    (
        "src/qml/hub/HubRegistryDiscoveryDialog.qml",
        "hasOwnProperty.call(\n                    root._subscribedUrls, url)",
    ),
    (
        "src/qml/hub/HubRegistryDiscoveryDialog.qml",
        "root._subscribedUrls[url] === true",
    ),
    ("src/qml/hub/HubRegistryDiscoveryDialog.qml", "var seen = Object.create(null)"),
    ("src/qml/hub/HubRegistryDiscoveryDialog.qml", "function _cleanHub(h)"),
    ("src/qml/hub/HubRegistryDiscoveryDialog.qml", "Array.isArray(payload.hubs)"),
    (
        "src/qml/hub/HubRegistryDiscoveryDialog.qml",
        "Math.min(payload.hubs.length, 5000)",
    ),
    (
        "src/qml/hub/HubRegistryDiscoveryDialog.qml",
        'typeof root.bridge.addRepo !== "function"',
    ),
    ("src/qml/hub/HubRegistryDiscoveryDialog.qml", "} finally {"),
    ("src/qml/hub/HubRegistryDiscoveryDialog.qml", "Array.isArray(repos)"),
    ("src/qml/hub/HubRegistryDiscoveryDialog.qml", "Array.isArray(entries)"),
    # ---- hub：添加订阅 ----
    ("src/qml/hub/HubAddRepoDialog.qml", "Object.create(null)"),
    (
        "src/qml/hub/HubAddRepoDialog.qml",
        "hasOwnProperty.call(\n                    root._dirSubStates, url)",
    ),
    ("src/qml/hub/HubAddRepoDialog.qml", "s.length <= 4096"),
    ("src/qml/hub/HubAddRepoDialog.qml", "if (!found) return"),
    ("src/qml/hub/HubAddRepoDialog.qml", "Array.isArray(result.repositories)"),
    ("src/qml/hub/HubAddRepoDialog.qml", "typeof root.bridge.previewRepoManifest"),
    # ---- hub：启动/选择/分派 ----
    ("src/qml/hub/HubLaunchHandler.qml", "SrcBehav.capabilityFor(root.currentSource)"),
    ("src/qml/hub/HubLaunchHandler.qml", 'typeof rp[boolKeys[bi]] === "boolean"'),
    ("src/qml/hub/HubLaunchHandler.qml", "root.conditionChecked === true"),
    (
        "src/qml/hub/HubLaunchHandler.qml",
        "values.accuracyMin = root._int(values.accuracyMin, 0, 100, 95)",
    ),
    ("src/qml/hub/HubLaunchHandler.qml", "root._int(s.slice_size, 1, 99999"),
    ("src/qml/hub/HubLaunchHandler.qml", "root._jsonOrEmpty(rp)"),
    (
        "src/qml/hub/HubSelectionHandler.qml",
        "Math.trunc(originalIndex) !== originalIndex",
    ),
    ("src/qml/hub/HubSelectionHandler.qml", "SrcBehav.capabilityFor(source)"),
    ("src/qml/hub/HubSelectionHandler.qml", "function _parseProgressInfo(infoJson)"),
    ("src/qml/hub/HubSelectionHandler.qml", "cardTitle()) === true"),
    (
        "src/qml/hub/HubLoadDispatcher.qml",
        'typeof rawPrefs.key_stroke_min !== "number"',
    ),
    ("src/qml/hub/HubLoadDispatcher.qml", "Array.isArray(prefs)"),
    # ---- hub：同步/激活/弹窗 ----
    ("src/qml/hub/HubBridgeSync.qml", "success === true"),
    ("src/qml/hub/HubBridgeSync.qml", "Array.isArray(articles)"),
    ("src/qml/hub/HubFederatedSync.qml", "Array.isArray(entries)"),
    ("src/qml/hub/HubActivationHandler.qml", "Array.isArray(repos)"),
    ("src/qml/hub/HubActivationHandler.qml", "Array.isArray(actions)"),
    ("src/qml/hub/HubRepoDialogs.qml", "focusTrust === true"),
    ("src/qml/hub/HubProgressRestoreDialog.qml", "Array.isArray(progressInfo)"),
    (
        "src/qml/hub/HubSourceStack.qml",
        "root.bridge.localArticleLoading : false) === true",
    ),
    # ---- profile ----
    ("src/qml/profile/ProfileTrendChart.qml", "Array.isArray(trendData)"),
    ("src/qml/profile/ProfileTrendChart.qml", "Math.min(trendData.length, 1000)"),
    ("src/qml/profile/ProfileTrendChart.qml", "Number.isFinite(v)"),
    (
        "src/qml/profile/ProfileTrendChart.qml",
        "currentIndex >= metricGroupFlatIndices.length",
    ),
    (
        "src/qml/profile/ProfileRecentResults.qml",
        'typeof seconds !== "number" || !Number.isFinite(seconds)',
    ),
    (
        "src/qml/profile/ProfileRecentResults.qml",
        'typeof charNum !== "number" || !Number.isFinite(charNum)',
    ),
    ("src/qml/profile/ProfileRecentResults.qml", "Array.isArray(typingHistoryRecords)"),
    ("src/qml/profile/ProfileRecentResults.qml", "copied === true"),
    (
        "src/qml/profile/ProfileSnapshot.qml",
        "Array.isArray(appBridge.typingHistoryRecords)",
    ),
    (
        "src/qml/profile/ProfileSnapshot.qml",
        "root._isRate(appBridge.typingHistoryAverageAccuracy)",
    ),
    (
        "src/qml/profile/ProfileStatsCards.qml",
        'typeof seconds !== "number" || !Number.isFinite(seconds)',
    ),
    # ---- weakchars ----
    (
        "src/qml/weakchars/WeakPracticeGenerator.qml",
        'typeof p.weightedRepetitions !== "boolean"',
    ),
    ("src/qml/weakchars/WeakPracticeGenerator.qml", "data.text.length > 100000"),
    ("src/qml/weakchars/WeakPracticeGenerator.qml", "Object.create(null)"),
    ("src/qml/weakchars/WeakPracticeBreakdown.qml", "hasOwnProperty.call(map, key)"),
    ("src/qml/weakchars/WeakPracticeBreakdown.qml", "Array.isArray(chars)"),
    (
        "src/qml/weakchars/WeakCharsWeightPanel.qml",
        '/^(0|0\\.[0-9]|1)$/.test(model[currentIndex] || "")',
    ),
    (
        "src/qml/weakchars/WeakCharsReloader.qml",
        'typeof bridge.loadWeakChars === "function"',
    ),
    (
        "src/qml/weakchars/WeakCharsLoadStatus.qml",
        'typeof message === "string" && message.length > 0',
    ),
    # ---- helpers ----
    ("src/qml/helpers/CodePointText.js", 'typeof text === "string" ? text : ""'),
    ("src/qml/helpers/CodePointText.js", "!Number.isFinite(unitPos)"),
    ("src/qml/helpers/CodePointText.js", "!Number.isFinite(maxCodePoints)"),
    ("src/qml/helpers/SearchText.js", 'typeof text === "string" ? text : ""'),
    ("src/qml/helpers/SearchText.js", "tokens.length < 64"),
    ("src/qml/helpers/NaturalSort.js", 'typeof a === "string" ? a : ""'),
    ("src/qml/helpers/SliceCriteria.js", "value !== value"),
    ("src/qml/helpers/SourceBadges.js", 'typeof claimedBy === "string"'),
    ("src/qml/helpers/TextSourceBehaviors.js", "function capabilityFor(sourceKey)"),
    (
        "src/qml/helpers/TextSourceBehaviors.js",
        "hasOwnProperty.call(capabilities, sourceKey)",
    ),
    ("src/qml/helpers/TextSourceBehaviors.js", "Array.isArray(articles)"),
    ("src/qml/helpers/TextSourceBehaviors.js", "bridge.localArticleLoading === true"),
    ("src/qml/helpers/TextSourceBehaviors.js", 'typeof sourceKey === "string"'),
    # ---- upload / shell ----
    ("src/qml/upload/UploadBridgeSync.qml", "success === true"),
    ("src/qml/upload/UploadBridgeSync.qml", 'typeof preview !== "string"'),
    ("src/qml/upload/UploadSubmitHandler.qml", "onMaxContentLengthChanged"),
    ("src/qml/upload/UploadNotifier.qml", "Number.isFinite(severity)"),
    ("src/qml/shell/MainGlobalNotifier.qml", "available === true"),
    ("src/qml/Main.qml", "typeof appBridge.pauseTypingFromWindowDeactivate"),
]


def test_static_guards_present():
    assert len(GUARDS) >= 50
    for rel, needle in GUARDS:
        assert needle in _read(rel), (rel, needle)


def test_no_prototype_unsafe_state_clone_left():
    for rel in (
        "src/qml/hub/HubRegistryDiscoveryDialog.qml",
        "src/qml/hub/HubAddRepoDialog.qml",
    ):
        code = _read(rel)
        assert "JSON.parse(JSON.stringify(root._sub" not in code
        assert "JSON.parse(JSON.stringify(root._dirSub" not in code


@pytest.fixture(scope="module")
def engine():
    app = QGuiApplication.instance() or QGuiApplication([])
    eng = QJSEngine()
    prelude = (
        "function qsTr(s) { return s; }\n"
        "String.prototype.arg = function (v) "
        "{ return this.replace('%1', String(v)); };\n"
    )
    assert not eng.evaluate(prelude).isError()
    for name in (
        "CodePointText",
        "SearchText",
        "NaturalSort",
        "SliceCriteria",
        "SourceBadges",
    ):
        source = _read(f"src/qml/helpers/{name}.js").replace(".pragma library", "", 1)
        result = eng.evaluate(source)
        assert not result.isError(), (name, result.toString())
    result = eng.evaluate(
        "var CodePointText = { truncateToCodePoints: truncateToCodePoints };"
    )
    assert not result.isError(), result.toString()
    source = _read("src/qml/helpers/TextSourceBehaviors.js")
    source = source.replace(".pragma library", "", 1)
    source = "\n".join(
        line for line in source.splitlines() if not line.startswith(".import")
    )
    result = eng.evaluate(source)
    assert not result.isError(), result.toString()
    yield eng
    del app


def _eval(engine, expr):
    result = engine.evaluate(expr)
    assert not result.isError(), (expr, result.toString())
    return result


def test_code_point_text_poison(engine):
    assert _eval(engine, "codePointCount(123)").toNumber() == 0
    assert _eval(engine, "codePointCount({})").toNumber() == 0
    assert _eval(engine, "charAtUnit('abc', NaN)").toString() == ""
    assert _eval(engine, "charAtUnit('abc', '1')").toString() == ""
    assert _eval(engine, "charAtUnit(123, 0)").toString() == ""
    assert _eval(engine, "truncateToCodePoints('abcdef', NaN)").toString() == ""
    assert _eval(engine, "truncateToCodePoints('abcdef', Infinity)").toString() == ""
    assert _eval(engine, "truncateToCodePoints('abcdef', 3)").toString() == "abc"
    assert _eval(engine, "commonPrefixUnits({}, 'ab')").toNumber() == 0
    assert _eval(engine, "commonPrefixUnits('abc', 'abd')").toNumber() == 2


def test_search_and_sort_poison(engine):
    assert _eval(engine, "foldForSearch(123)").toString() == ""
    assert _eval(engine, "searchTokens(null).length").toNumber() == 0
    assert _eval(engine, "matchesSearch(123, 'x')").toBool() is False
    assert _eval(engine, "matchesSearch('Tang Shi', 'shi tang')").toBool() is True
    assert _eval(engine, "compareNatural(123, 'a')").toNumber() == -1
    assert _eval(engine, "compareNatural(null, null)").toNumber() == 0
    assert _eval(engine, "compareNatural('hub2', 'hub10')").toNumber() == -1
    assert _eval(engine, "pickDefined(NaN, 5)").toNumber() == 5
    assert _eval(engine, "pickDefined(0, 5)").toNumber() == 0
    assert _eval(engine, "pickDefined(false, true)").toBool() is False


def test_source_badges_poison(engine):
    assert _eval(engine, "trustColor('verified', null) === undefined").toBool()
    assert _eval(engine, "rightsStatusColor('disputed', 'x') === undefined").toBool()
    assert _eval(engine, "claimedStatusText({length: 3})").toString() != ""
    assert "undefined" not in _eval(engine, "claimedStatusText(123)").toString()


def test_text_source_identity_and_counts(engine):
    assert _eval(engine, "articleId({articleId: '', id: 'x1'})").toString() == "x1"
    assert _eval(engine, "articleId({id: {}})").toString() == ""
    assert _eval(engine, "articleId({id: 42})").toString() == ""
    assert _eval(engine, "articleId('str')").toString() == ""
    assert _eval(engine, "trainerId({trainerId: null, id: 't1'})").toString() == "t1"
    assert (
        _eval(engine, "articleCharCount({charCount: '5', char_count: 7})").toNumber()
        == 7
    )
    assert _eval(engine, "articleCharCount({charCount: Infinity})").toNumber() == 0
    assert _eval(engine, "articleCharCount({charCount: -3})").toNumber() == 0
    assert _eval(engine, "cardCharCount('custom', null, '', '9')").toNumber() == 0
    assert _eval(engine, "cardCharCount('custom', null, '', 9)").toNumber() == 9


def test_text_source_prototype_keys(engine):
    assert _eval(engine, "capabilityFor('__proto__') === null").toBool()
    assert _eval(engine, "capabilityFor('constructor') === null").toBool()
    assert _eval(engine, "capabilityFor('toString') === null").toBool()
    assert _eval(engine, "capabilityFor('local').tier").toString() == "local"
    assert _eval(engine, "itemsListPropertyName({})").toString() == ""
    assert _eval(engine, "itemsListPropertyName('local')").toString() == "localItems"


def test_text_source_sync_and_dispatch(engine):
    assert _eval(engine, "syncItems('local', 'abc').items.length").toNumber() == 0
    assert _eval(engine, "syncItems('local', null).items.length").toNumber() == 0
    assert (
        _eval(
            engine,
            "syncItems('repos', [null, {title: 't', char_count: '5'}]).items.length",
        ).toNumber()
        == 1
    )
    assert (
        _eval(
            engine, "syncItems('local', [{title: 'a'}, null]).items.length"
        ).toNumber()
        == 1
    )
    assert _eval(engine, "loadList(null, 'local') === null").toBool()
    assert _eval(engine, "loadList({}, 'local') === null").toBool()
    assert (
        _eval(engine, "isLoading('local', {localArticleLoading: 'false'})").toBool()
        is False
    )
    assert (
        _eval(engine, "isLoading('local', {localArticleLoading: true})").toBool()
        is True
    )
    assert _eval(engine, "startPreview(null, 'local', 'x')").toBool() is False
    assert _eval(engine, "startPreview({}, 'local', 'x')").toBool() is False
    assert (
        _eval(
            engine, "progressKeyAndId('repos', {_authority: 'a', entry_id: {}}).key"
        ).toString()
        == ""
    )
    assert (
        _eval(
            engine,
            "progressKeyAndId('repos', {_authority: 'a', entry_id: 'e'}).identifier",
        ).toString()
        == "a:e@v1"
    )
    assert (
        _eval(engine, "progressKeyAndId('custom', null, '', {}).identifier").toString()
        == ""
    )


def test_every_array_check_also_accepts_bridge_v4sequence():
    """桥接 list 进 QML 是 V4Sequence 不是 JS Array（实测
    Signal(list)/Property/QVariant/dict 内嵌 list 皆然），
    单判 Array.isArray 会误杀全部合法回包。每处数组判定
    必须双认：文件内 Array.isArray 与 V4Sequence 计数相等
    （注释提及亦计入双认说明）。"""
    root = Path(__file__).resolve().parents[1] / "src" / "qml"
    offenders = []
    for path in sorted([*root.rglob("*.qml"), *root.rglob("*.js")]):
        text = path.read_text(encoding="utf-8")
        if text.count("Array.isArray(") != text.count("[object V4Sequence]"):
            offenders.append(path.relative_to(root).as_posix())
    assert offenders == []
