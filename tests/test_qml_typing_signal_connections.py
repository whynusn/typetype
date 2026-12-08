"""跟打页信号接线收尾组件化接口测试（Phase 4-part40）。

无需 Qt 的静态接口交叉检查：TypingSignalConnections 承接的页面最后
两处内联接线，必须与 TypingPage.qml 的实例接线一一对应；组件不得
直引 appBridge / typingPage / 各处理器 / pane（接口契约：接线源由
调用方以属性供给，动作由信号接线执行，见 ADR-072 至 110 惯例）。

注意：这只是接口契约测试，不能替代冒烟/真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
TYPING_DIR = REPO_ROOT / "src/qml/typing"
PAGE = REPO_ROOT / "src/qml/pages/TypingPage.qml"
COMPONENT = TYPING_DIR / "TypingSignalConnections.qml"
QMLDIR = TYPING_DIR / "qmldir"

# 桥接信号处理器 -> 组件内必须出现的转发信号发射
EXPECTED_EMITS = {
    "onTextLoaded": "root.textLoaded(text, textId, sourceLabel);",
    "onTextLoadFailed": "root.textLoadFailed(message);",
    "onWenlaiLoadFailed": "root.wenlaiLoadFailed(message);",
    "onAiTextPartial": "root.aiTextPartial(text);",
    "onAiTextFailed": "root.aiTextFailed(message);",
    "onLocalArticleSegmentLoadFailed": "root.localSegmentLoadFailed(message);",
    "onHistoryRecordUpdated": "root.historyRecordUpdated(newRecord);",
    "onTypingEnded": "root.typingEnded();",
}

# 组件信号 -> 页面接线里必须出现的动作（子串断言）
EXPECTED_WIRINGS = {
    "onTextLoaded": "typingLoadResultHandler.handleLoaded(text, textId, sourceLabel)",
    "onTextLoadFailed": 'typingLoadResultHandler.handleLoadFailed("text", message)',
    "onWenlaiLoadFailed": 'typingLoadResultHandler.handleLoadFailed("wenlai", message)',
    "onAiTextPartial": "typingLoadResultHandler.handleAiPartial(text, appBridge ? appBridge.aiTextLoading : false)",
    "onAiTextFailed": 'typingLoadResultHandler.handleLoadFailed("ai", message)',
    "onLocalSegmentLoadFailed": 'typingLoadResultHandler.handleLoadFailed("local", message)',
    "onHistoryRecordUpdated": "typingHistoryHandler.handleRecord(newRecord)",
}

# ADR-466：页面接线已改写为 function(形参) 形式（Qt 6 废弃隐式参数注入）；
# 断言按新形式逐字匹配，形参与转发调用一一对应。
EXPECTED_WIRING_PARAMS = {
    "onTextLoaded": "text, textId, sourceLabel",
    "onTextLoadFailed": "message",
    "onWenlaiLoadFailed": "message",
    "onAiTextPartial": "text",
    "onAiTextFailed": "message",
    "onLocalSegmentLoadFailed": "message",
    "onHistoryRecordUpdated": "newRecord",
}


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code_lines(source: str) -> list[str]:
    return [line for line in source.splitlines() if not line.strip().startswith("//")]


def test_component_and_qmldir_registration_exist():
    assert COMPONENT.is_file(), "missing TypingSignalConnections.qml"
    qmldir = _read(QMLDIR)
    assert re.search(
        r"^TypingSignalConnections 254\.0 TypingSignalConnections\.qml$",
        qmldir,
        re.MULTILINE,
    )


def test_component_keeps_two_guards_and_all_forward_handlers():
    source = _read(COMPONENT)
    assert "property var bridge: null" in source
    assert "property bool active: false" in source
    for signal in (
        "textLoaded(string text, int textId, string sourceLabel)",
        "textLoadFailed(string message)",
        "wenlaiLoadFailed(string message)",
        "aiTextPartial(string text)",
        "aiTextFailed(string message)",
        "localSegmentLoadFailed(string message)",
        "historyRecordUpdated(var newRecord)",
        "typingEnded",
    ):
        assert f"signal {signal}" in source
    # 恰好两处接线，不可合并：载文结果无开关、结束/历史守卫 active。
    code = "\n".join(_code_lines(source))
    assert code.count("Connections {") == 2
    load_block, guarded_block = code.split("Connections {")[1:]
    assert "target: root.bridge" in load_block
    assert "enabled:" not in load_block
    assert "target: root.bridge" in guarded_block
    assert "enabled: root.active" in guarded_block
    for handler, emit in EXPECTED_EMITS.items():
        assert f"function {handler}" in code, f"missing handler {handler}"
        assert emit in code, f"missing emit for {handler}"
    # 载文六路在无开关块、结束/历史两路在守卫块，两路互不串块。
    assert "function onHistoryRecordUpdated" not in load_block
    assert "function onTypingEnded" not in load_block
    assert "function onTextLoaded" not in guarded_block
    assert "function onLocalArticleSegmentLoadFailed" not in guarded_block
    # 接线组件不碰业务对象与处理器：只发信号，动作由接线方执行；
    # Connections 内不得引用 Window.window（AGENTS.md 陷阱）。
    for forbidden in (
        "appBridge",
        "typingPage",
        "upperPane",
        "lowerPane",
        "typingLoadResultHandler",
        "typingHistoryHandler",
        "typingEndedHandler",
        "handleLoaded",
        "handleRecord",
        "handleEnded",
        "Window.window",
    ):
        assert forbidden not in code, f"component references {forbidden}"


def test_page_instances_and_no_residual_connections():
    page = _read(PAGE)
    assert "TypingSignalConnections {" in page
    assert "id: typingSignalConnections" in page
    assert "bridge: appBridge" in page
    assert "active: typingPage.active" in page
    for handler, wiring in EXPECTED_WIRINGS.items():
        assert (
            f"{handler}: function({EXPECTED_WIRING_PARAMS[handler]}) {{ {wiring} }}"
            in page
        ), f"missing wiring {handler}"
    # 结束接线只剩分片结果收集与判定委托，不再含分支判定。
    assert "onTypingEnded:" in page
    assert "appBridge.collectSliceResult();" in page
    assert "appBridge.checkSliceResult();" in page
    assert "typingEndedHandler.handleEnded(" in page
    # 页面不再持有任何接线本体：无 Connections 块、无桥接处理器函数
    # （行首锚定，避免 TypingSignalConnections 实例名被子串误判）。
    assert len(re.findall(r"(?m)^\s*Connections \{", page)) == 0
    for handler in EXPECTED_EMITS:
        assert f"function {handler}" not in page, f"residual {handler} in page"
