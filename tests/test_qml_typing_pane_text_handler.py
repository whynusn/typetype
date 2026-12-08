"""跟打页 pane 文本生命周期子系统组件化接口测试（Phase 4-part11）。

无需 Qt 的静态接口交叉检查：TypingPaneTextHandler 组件声明的信号与
四路编排函数，必须与 TypingPage.qml 的实例接线与全部调用点一一
对应；组件不得直引 appBridge / upperPane / lowerPane / typingPage /
textDocument（接口契约：编排输入由调用方传入，pane 原语由信号接线
执行，见 ADR-072 至 081 惯例）。

注意：这只是接口契约测试，不能替代冒烟/真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
TYPING_DIR = REPO_ROOT / "src/qml/typing"
PAGE = REPO_ROOT / "src/qml/pages/TypingPage.qml"
COMPONENT = TYPING_DIR / "TypingPaneTextHandler.qml"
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


def test_component_and_qmldir_registration_exist():
    assert COMPONENT.is_file(), "missing TypingPaneTextHandler.qml"
    qmldir = _read(QMLDIR)
    assert re.search(
        r"^TypingPaneTextHandler 254\.0 TypingPaneTextHandler\.qml$",
        qmldir,
        re.MULTILINE,
    )


def test_component_declares_signals_functions_and_choreography():
    source = _read(COMPONENT)
    for signal in (
        "signal clearLoadErrorRequested",
        "signal clearLowerPaneRequested",
        "signal setUpperTextRequested(string text)",
        "signal loadedTextRequested(string text)",
        "signal scrollUpperToTopRequested",
        "signal syncLastTextRequested",
    ):
        assert signal in source, f"missing {signal}"
    for signature in (
        "setUpperTextSafe(plainText)",
        "clearTypingPanes()",
        "handleRetypeRequest(upperText)",
        "applyLoadedText(plainText)",
    ):
        assert f"function {signature}" in source, f"missing {signature}"
    # 载文落地六步顺序：清错误 → 清下 pane → 安全设上文 →
    # 载文回调 → 置顶滚动 → 延迟同步 lastText
    loaded = _function_body(source, "applyLoadedText(plainText)")
    emits = [
        "root.clearLoadErrorRequested();",
        "root.clearLowerPaneRequested();",
        "root.setUpperTextRequested(plainText);",
        "root.loadedTextRequested(plainText);",
        "root.scrollUpperToTopRequested();",
        "root.syncLastTextRequested();",
    ]
    indices = [loaded.index(emit) for emit in emits]
    assert indices == sorted(indices), "applyLoadedText emit order changed"
    # 清 pane 两步：清下 pane 在前、安全设上文为空在后
    cleared = _function_body(source, "clearTypingPanes()")
    assert cleared.index("root.clearLowerPaneRequested();") < cleared.index(
        'root.setUpperTextRequested("");'
    )
    # 重打三步：清下 pane → 载文回调（当前上文由调用方供给）→ 延迟同步
    retype = _function_body(source, "handleRetypeRequest(upperText)")
    assert retype.index("root.clearLowerPaneRequested();") < retype.index(
        "root.loadedTextRequested(upperText);"
    )
    assert retype.index("root.loadedTextRequested(upperText);") < retype.index(
        "root.syncLastTextRequested();"
    )
    # 安全设上文只有一路信号，不含置顶滚动
    safe = _function_body(source, "setUpperTextSafe(plainText)")
    assert "root.setUpperTextRequested(plainText);" in safe
    assert "scrollUpperToTopRequested" not in safe
    # 编排组件不碰业务对象：只发信号，pane 原语由调用方执行
    code = "\n".join(_code_lines(source))
    for forbidden in (
        "appBridge",
        "upperPane",
        "lowerPane",
        "typingPage",
        "textDocument",
    ):
        assert forbidden not in code, f"component references {forbidden}"


def test_page_wires_all_six_signals_with_pane_primitives():
    page = _read(PAGE)
    assert "TypingPaneTextHandler {" in page
    assert "id: typingPaneTextHandler" in page
    block = re.search(r"TypingPaneTextHandler \{(.*?)\n    \}", page, re.DOTALL)
    assert block, "page has no TypingPaneTextHandler instance"
    body = block.group(1)
    # 清载文错误：错误信息与失败 kind 成对清掉（ADR-451 I10：kind 供
    # 错误行「重试」分发；此前只有单行赋值）。
    assert "onClearLoadErrorRequested:" in body
    assert 'typingPage.loadErrorMessage = ""' in body
    assert 'typingPage.loadErrorKind = ""' in body
    # 清下 pane：suppress 守卫下的 text 清空（防 onTextChanged 计入统计）
    assert "onClearLowerPaneRequested:" in body
    assert "lowerPane.suppressTextChanged = true;" in body
    assert 'lowerPane.text = "";' in body
    assert "lowerPane.suppressTextChanged = false;" in body
    # 安全设上文：光标归 0 后赋值（防越界警告）
    assert "onSetUpperTextRequested:" in body
    assert "upperPane.setCursorAndScroll(0, false);" in body
    assert "upperPane.text = text;" in body
    # 载文回调：文本对象取自页面上 pane，内容即信号参数
    assert "onLoadedTextRequested:" in body
    assert "appBridge.handleLoadedText(upperPane.textDocument, text);" in body
    # 置顶滚动只在载文落地后执行
    assert "onScrollUpperToTopRequested: upperPane.setCursorAndScroll(0, true)" in body
    # 延迟同步 lastText：捕获异步 onTextChanged 后再同步
    assert "onSyncLastTextRequested:" in body
    assert "Qt.callLater(function() { lowerPane.lastText = lowerPane.text; })" in body


def test_page_call_sites_and_no_residual_pane_functions():
    page = _read(PAGE)
    # 四路编排的全部调用点（载文成功 1、AI 局部 1、分片结算清 pane 3、
    # 重打 4：结束推进重打 / 工具栏 / 快捷键 / 激活恢复）
    assert page.count("typingPaneTextHandler.applyLoadedText(text)") == 1
    assert page.count("typingPaneTextHandler.setUpperTextSafe(text)") == 1
    assert page.count("typingPaneTextHandler.clearTypingPanes();") == 3
    assert page.count("typingPaneTextHandler.handleRetypeRequest(upperPane.text)") == 4
    # 页面不再定义四个 pane 文本函数
    for signature in (
        "function applyLoadedText(",
        "function handleRetypeRequest(",
        "function _setUpperTextSafe(",
        "function _clearTypingPanes(",
    ):
        assert signature not in page, f"page still defines {signature}"
    # pane 原语只剩组件接线一处，不再散落于页面函数区
    assert page.count("lowerPane.suppressTextChanged = true;") == 1
    assert page.count("upperPane.setCursorAndScroll(0, false);") == 1
    assert page.count("upperPane.setCursorAndScroll(0, true);") == 1
