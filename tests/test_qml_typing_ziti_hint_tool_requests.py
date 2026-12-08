"""跟打页字帖提示与工具栏请求转发组件化接口测试（Phase 4-part13）。

无需 Qt 的静态接口交叉检查：TypingZitiHint 的字帖刷新与
TypingToolRequests 的六路工具栏请求转发，必须与 TypingPage.qml
的实例与全部调用点一一对应；两组件不得直引 appBridge /
upperPane / typingPage（接口契约：刷新输入与转发动作一律由
调用方供给，见 ADR-072 至 083 惯例）。

注意：这只是接口契约测试，不能替代冒烟/真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
TYPING_DIR = REPO_ROOT / "src/qml/typing"
PAGE = REPO_ROOT / "src/qml/pages/TypingPage.qml"
ZITI = TYPING_DIR / "TypingZitiHint.qml"
TOOL = TYPING_DIR / "TypingToolRequests.qml"
QMLDIR = TYPING_DIR / "qmldir"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code_lines(source: str) -> list[str]:
    return [line for line in source.splitlines() if not line.strip().startswith("//")]


def _function_body(source: str, signature: str) -> str:
    match = re.search(
        rf"function {re.escape(signature)} \{{(.*?)\n    \}}", source, re.DOTALL
    )
    assert match, f"component has no function {signature}"
    return match.group(1)


def test_components_and_qmldir_registration_exist():
    assert ZITI.is_file(), "missing TypingZitiHint.qml"
    assert TOOL.is_file(), "missing TypingToolRequests.qml"
    qmldir = _read(QMLDIR)
    assert re.search(
        r"^TypingZitiHint 254\.0 TypingZitiHint\.qml$", qmldir, re.MULTILINE
    )
    assert re.search(
        r"^TypingToolRequests 254\.0 TypingToolRequests\.qml$", qmldir, re.MULTILINE
    )


def test_ziti_hint_keeps_refresh_guard_and_char_extraction():
    source = _read(ZITI)
    assert 'property string currentHint: ""' in source
    assert "property var hintForChar" not in source
    assert "function refresh(zitiEnabled, cursorPos, upperText, hintForChar)" in source
    body = _function_body(
        source, "refresh(zitiEnabled, cursorPos, upperText, hintForChar)"
    )
    # 未启用或回调未设置时提示为空串（原 !appBridge || !zitiEnabled 守卫）
    assert "if (!zitiEnabled" in body
    assert 'typeof hintForChar !== "function"' in body
    assert 'root.currentHint = "";' in body
    # 光标越界时字符为空串，与原三目判定等价
    assert "cursorPos >= 0 && cursorPos < upperText.length" in body
    assert "upperText.charAt(cursorPos)" in body
    assert 'root.currentHint = ch ? hintForChar(ch) : "";' in body
    # 字帖组件不碰业务对象（查帖回调由调用方以函数值传入）
    code = "\n".join(_code_lines(source))
    for forbidden in ("appBridge", "typingPage", "upperPane", "getZitiHint"):
        assert forbidden not in code, f"component references {forbidden}"


def test_tool_requests_forwards_all_six_tool_line_signals():
    source = _read(TOOL)
    assert "property Item toolLine: null" in source
    assert "property bool active: false" in source
    for signal in (
        "shuffleRequested",
        "clipboardLoadRequested",
        "wenlaiRequested",
        "retypeRequested",
        "sliceConfigRequested",
        "sendTextRequested",
    ):
        assert f"signal {signal}" in source
    # 内部 Connections 以 toolLine 为 target、active 为开关（原守卫）
    assert "target: root.toolLine" in source
    assert "enabled: root.active" in source
    for handler, signal in (
        ("onRequestShuffle", "shuffleRequested"),
        ("onRequestLoadTextFromClipboard", "clipboardLoadRequested"),
        ("onRequestLoadWenlai", "wenlaiRequested"),
        ("onRequestRetype", "retypeRequested"),
        ("onRequestOpenSliceConfig", "sliceConfigRequested"),
        ("onRequestSendText", "sendTextRequested"),
    ):
        assert f"function {handler}()" in source
        assert f"root.{signal}();" in source
    # requestAiText 从未进过原 Connections，不在本组件代码内
    # （文件头注释提及它是为了说明排除原因，只查代码行）
    code = "\n".join(_code_lines(source))
    assert "requestAiText" not in code
    for forbidden in ("appBridge", "typingPage", "upperPane", "lowerPane"):
        assert forbidden not in code, f"component references {forbidden}"


def test_page_instances_call_sites_and_no_residual_logic():
    page = _read(PAGE)
    assert "TypingZitiHint {" in page
    assert "id: typingZitiHint" in page
    assert "TypingToolRequests {" in page
    assert "id: typingToolRequests" in page
    # Phase 4-part41 起 toolLine 来自主布局别名：与别名同名的实例属性
    # 绑定须显写布局实例，否则 Qt 报自命名绑定环（见 ADR-112）。
    assert "toolLine: typingMainLayout.toolLine" in page
    assert "active: typingPage.active" in page
    # 字帖刷新调用点：载文成功 1、光标/字帖同步接线 1（Phase 4-part15
    # 起光标变化与字帖状态变化两路合并为 TypingCursorSync 的一路信号，
    # 页面只写一次刷新接线），均从 appBridge 取值后传入（appBridge
    # 为空时传 false / -1）
    assert page.count("typingZitiHint.refresh(") == 2
    assert "appBridge ? appBridge.zitiEnabled : false" in page
    assert "appBridge ? appBridge.getCursorPos() : -1" in page
    # 查帖回调随每次 refresh 调用以函数参数传入（不存为 var 属性，
    # 避免 qmllint use-proper-function 警告），空 Bridge 时回空串
    assert (
        page.count(
            'function(ch) { return appBridge ? appBridge.getZitiHint(ch) : ""; }'
        )
        == 2
    )
    assert "hintForChar: function(ch)" not in page
    # 字帖提示条绑定改走组件提示文本
    # Phase 4-part41 起字帖条迁入主布局：页面以 zitiHintText 供给布局，
    # 布局内再以 hintText 转给 ZitiHintBar（见主布局测试）。
    assert "zitiHintText: typingZitiHint.currentHint" in page
    assert "typingZitiHint.currentHint.length > 0" in page
    # 工具栏六路动作接线一一对应（原 Connections 体逐字搬运）
    for handler in (
        "onShuffleRequested: appBridge.requestShuffle()",
        "onClipboardLoadRequested:",
        "appBridge.loadTextFromClipboard();",
        "onWenlaiRequested: typingSegmentNavigator.requestRandom(",
        "onRetypeRequested: typingPaneTextHandler.handleRetypeRequest(upperPane.text)",
        "onSliceConfigRequested: typingHubNavigator.openSliceConfig()",
        "onSendTextRequested:",
        "typingShareFormatter.buildSendText(",
        "appBridge.copyToClipboard(output)",
    ):
        assert handler in page, f"page lost tool request wiring {handler}"
    # 页面不再持有旧属性/旧函数，也不再有以 toolLine 为 target 的 Connections
    assert "property string currentZitiHint" not in page
    assert "function refreshZitiHint(" not in page
    assert "typingPage.refreshZitiHint()" not in page
    assert "typingPage.currentZitiHint" not in page
    assert "target: toolLine" not in page
    assert "function onRequestSendText()" not in page
    # 页面不再定义具名自有函数（根 Keys 分发是匿名处理器，不计）
    for match in re.finditer(r"^    function (\w+)\(", page, re.MULTILINE):
        raise AssertionError(f"page still defines own function {match.group(1)}")
