"""跟打页主布局组件化接口测试（Phase 4-part41）。

无需 Qt 的静态接口交叉检查：TypingPage.qml 最后的内联
ColumnLayout 整体迁入 TypingMainLayout 后，布局本体、输入供给
与信号接线必须与原内联一一对应；组件不得直引桥接 / 页面
（接口契约：展示输入由调用方以属性供给，动作由信号接线执行，
见 ADR-072 至 111 惯例）。

注意：这只是接口契约测试，不能替代冒烟/真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
TYPING_DIR = REPO_ROOT / "src/qml/typing"
PAGE = REPO_ROOT / "src/qml/pages/TypingPage.qml"
COMPONENT = TYPING_DIR / "TypingMainLayout.qml"
QMLDIR = TYPING_DIR / "qmldir"

# 组件输入属性 -> 页面实例里必须出现的供给绑定（子串断言）
EXPECTED_INPUTS = {
    "fontSize: typingFontConfig.sharedFontSize",
    "fontFamily: typingFontConfig.fontFamily",
    "lineHeight: typingFontConfig.lineHeight",
    "wenlaiLoading: appBridge ? appBridge.wenlaiLoading : false",
    "aiTextLoading: appBridge ? appBridge.aiTextLoading : false",
    "typingProgress: appBridge ? appBridge.typingProgress : 0.0",
    'progressVisible: appBridge && appBridge.charNum !== "0/0"',
    "typingPaused: appBridge ? appBridge.typingPaused : false",
    "zitiVisible: appBridge && appBridge.zitiEnabled && typingZitiHint.currentHint.length > 0",
    'zitiSchemeText: appBridge ? appBridge.zitiCurrentScheme : ""',
    "zitiHintText: typingZitiHint.currentHint",
    "lowerPaneEnabled: !(appBridge && appBridge.aiTextLoading)",
    "sliceVisible: appBridge && appBridge.sliceMode",
    "slicePrimaryText: typingSliceStatus.primaryText",
    "sliceSecondaryText: typingSliceStatus.secondaryText",
    "sliceCriteriaText: typingSliceStatus.sliceCriteriaText",
    "slicePassCount: appBridge ? appBridge.slicePassCount : 0",
    "sliceMode: appBridge ? appBridge.sliceMode : false",
    "sliceIndex: appBridge ? appBridge.sliceIndex : 0",
    "totalSliceCount: appBridge ? appBridge.totalSliceCount : 0",
    'totalsTitleText: appBridge ? appBridge.windowTitle : "TypeType"',
}

# 组件信号 -> 页面接线里必须出现的动作（子串断言）
EXPECTED_WIRINGS = {
    "onAiTextRequested": "appBridge.requestAiText();",
    "onPrevSliceRequested": "appBridge.loadPrevSlice();",
    "onRandomSliceRequested": "appBridge.loadRandomSlice();",
    "onNextSliceRequested": "appBridge.loadNextSlice();",
}


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code_lines(source: str) -> list[str]:
    return [line for line in source.splitlines() if not line.strip().startswith("//")]


def test_component_and_qmldir_registration_exist():
    assert COMPONENT.is_file(), "missing TypingMainLayout.qml"
    qmldir = _read(QMLDIR)
    assert re.search(
        r"^TypingMainLayout 254\.0 TypingMainLayout\.qml$",
        qmldir,
        re.MULTILINE,
    )


def test_component_declares_inputs_aliases_and_signals():
    source = _read(COMPONENT)
    code = "\n".join(_code_lines(source))
    # 根为 Item、内层 ColumnLayout 撑满父项（独立冒烟零宽陷阱，见 ADR-112）。
    assert "Item {" in code
    assert "ColumnLayout {" in code
    assert "anchors.fill: parent" in code
    # 全部展示输入属性。
    for prop in (
        "property int fontSize: 40",
        "property string fontFamily: typeof systemFixedFontFamily",
        "property real lineHeight: 0",
        "property bool wenlaiLoading: false",
        "property bool aiTextLoading: false",
        "property real typingProgress: 0.0",
        "property bool progressVisible: false",
        "property bool typingPaused: false",
        "property bool zitiVisible: false",
        'property string zitiSchemeText: ""',
        'property string zitiHintText: ""',
        "property bool lowerPaneEnabled: true",
        "property bool sliceVisible: false",
        'property string slicePrimaryText: ""',
        'property string sliceSecondaryText: ""',
        'property string sliceCriteriaText: ""',
        "property int slicePassCount: 0",
        "property bool sliceMode: false",
        "property int sliceIndex: 0",
        "property int totalSliceCount: 0",
        'property string totalsTitleText: "TypeType"',
        'property string totalsStatsText: ""',
    ):
        assert prop in code, f"missing input {prop}"
    # 布局内对象以别名转发，页面其余接线仍以原名直引。
    for alias in (
        "property alias toolLine: toolLineItem",
        "property alias upperPane: upperPaneItem",
        "property alias lowerPane: lowerPaneItem",
        "property alias historyArea: historyAreaItem",
    ):
        assert alias in code, f"missing alias {alias}"
    # 四路分发信号，布局内只发信号、不直调桥接方法。
    for signal in (
        "signal aiTextRequested()",
        "signal prevSliceRequested()",
        "signal randomSliceRequested()",
        "signal nextSliceRequested()",
    ):
        assert signal in code, f"missing signal {signal}"
    assert "root.aiTextRequested();" in code
    assert "root.prevSliceRequested();" in code
    assert "root.randomSliceRequested();" in code
    assert "root.nextSliceRequested();" in code
    # 布局本体逐字保留：顺序与关键尺寸/边距。
    for fragment in (
        "ToolLine {",
        "AiLoadingBar {",
        "TypingProgressBar {",
        "PausedBar {",
        "UpperPane {",
        "ScoreArea {",
        "ZitiHintBar {",
        "LowerPane {",
        "SliceStatusBar {",
        "HistoryArea {",
        "TypingTotalsBar {",
        # ADR-146 子部分 2：上 pane 高度改走可拖动属性，默认值仍为 4 倍行高
        # （见 test_qml_typing_main_layout_drag.py 的默认值断言）。
        "Layout.preferredHeight: root.upperPaneHeight",
        "Layout.preferredHeight: root.lineHeight > 0 ? root.lineHeight * 3 : 80",
        "Layout.minimumHeight: 72",
    ):
        assert fragment in code, f"missing layout fragment {fragment}"
    # 组件自身不新增桥接直引：代码行（去注释）不得含桥接/页面/
    # Window 附加属性；子组件内部既有的上下文直读不在本文件内。
    for forbidden in ("appBridge", "typingPage", "Window.window"):
        assert forbidden not in code, f"component references {forbidden}"


def test_page_instances_and_no_residual_layout():
    page = _read(PAGE)
    # 页面以同名别名承接布局对象，其余接线代码逐字不变。
    for alias in (
        "property alias toolLine: typingMainLayout.toolLine",
        "property alias upperPane: typingMainLayout.upperPane",
        "property alias lowerPane: typingMainLayout.lowerPane",
        "property alias historyArea: typingMainLayout.historyArea",
    ):
        assert alias in page, f"missing page alias {alias}"
    assert "TypingMainLayout {" in page
    assert "id: typingMainLayout" in page
    assert "anchors.fill: parent" in page
    for wiring in EXPECTED_INPUTS:
        assert wiring in page, f"missing page input {wiring}"
    for handler, action in EXPECTED_WIRINGS.items():
        assert f"{handler}:" in page, f"missing wiring {handler}"
        assert action in page, f"missing action for {handler}"
    # 与别名同名的实例属性绑定须显写布局实例，否则 Qt 报自命名绑定环。
    assert "lowerPane: typingMainLayout.lowerPane" in page
    assert "toolLine: typingMainLayout.toolLine" in page
    # 页面不再持有任何布局本体：无 ColumnLayout 块、无布局子项实例。
    assert "ColumnLayout {" not in page
    for instance in (
        "ToolLine {",
        "AiLoadingBar {",
        "TypingProgressBar {",
        "PausedBar {",
        "UpperPane {",
        "ScoreArea {",
        "ZitiHintBar {",
        "LowerPane {",
        "SliceStatusBar {",
        "HistoryArea {",
        "TypingTotalsBar {",
    ):
        assert instance not in page, f"residual layout instance {instance} in page"
