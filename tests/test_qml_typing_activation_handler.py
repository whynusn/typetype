"""页面激活恢复子系统组件化接口测试（Phase 4-part9）。

无需 Qt 的静态接口交叉检查：TypingActivationHandler 组件声明的信号与
handleActivated / handleReadOnlyRecovery 两步判定，必须与
TypingPage.qml 的实例接线与 onActiveChanged 转发一一对应；组件不得
直引 appBridge / upperPane / lowerPane / typingPage（接口契约：判定输入
由调用方传入，动作由信号接线执行，见 ADR-072 至 079 惯例）。

注意：这只是接口契约测试，不能替代冒烟/真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
TYPING_DIR = REPO_ROOT / "src/qml/typing"
PAGE = REPO_ROOT / "src/qml/pages/TypingPage.qml"
COMPONENT = TYPING_DIR / "TypingActivationHandler.qml"
QMLDIR = TYPING_DIR / "qmldir"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code_lines(source: str) -> list[str]:
    return [line for line in source.splitlines() if not line.strip().startswith("//")]


def test_component_and_qmldir_registration_exist():
    assert COMPONENT.is_file(), "missing TypingActivationHandler.qml"
    qmldir = _read(QMLDIR)
    assert re.search(
        r"^TypingActivationHandler 254\.0 TypingActivationHandler\.qml$",
        qmldir,
        re.MULTILINE,
    )


def test_component_declares_signals_functions_and_both_decision_steps():
    source = _read(COMPONENT)
    assert "property bool firstActivation: true" in source
    assert "signal focusInputRequested" in source
    assert "signal sliceSyncRequested" in source
    assert "signal resetTitleAndIdRequested" in source
    assert "signal loadTextRequested(string key)" in source
    assert "signal retypeRequested" in source
    assert (
        "function handleActivated(active, hasBridge, sliceMode, startupKey)" in source
    )
    assert (
        "function handleReadOnlyRecovery(active, hasBridge, textReadOnly,"
        " loadErrorMessage, upperTextLength, startupKey)" in source
    )
    # 第一步：非激活直接返回；焦点与同步在首次判定之前发出
    assert "if (!active)" in source
    assert "root.focusInputRequested();" in source
    assert "root.sliceSyncRequested();" in source
    # 首次激活：有 Bridge 且非分片模式才翻转标记、复位并按需载文
    assert "if (hasBridge && !sliceMode && root.firstActivation)" in source
    assert "root.firstActivation = false;" in source
    assert "root.resetTitleAndIdRequested();" in source
    assert "root.loadTextRequested(startupKey);" in source
    # 第二步：无 Bridge 或非 readOnly 直接返回；恢复二选一
    assert "if (!hasBridge || !textReadOnly)" in source
    assert "if (loadErrorMessage.length === 0 && upperTextLength > 0)" in source
    assert "root.retypeRequested();" in source
    assert "else if (loadErrorMessage.length === 0 && startupKey)" in source
    # 判定组件不碰业务对象：只发信号，动作由调用方执行
    code = "\n".join(_code_lines(source))
    for forbidden in (
        "appBridge",
        "upperPane",
        "lowerPane",
        "typingPage",
        "typingNotifier",
    ):
        assert forbidden not in code, f"component references {forbidden}"


def test_page_wires_signals_and_forwards_both_steps_in_order():
    page = _read(PAGE)
    assert "TypingActivationHandler {" in page
    assert "id: typingActivationHandler" in page
    block = re.search(r"TypingActivationHandler \{(.*?)\n    \}", page, re.DOTALL)
    assert block, "page has no TypingActivationHandler instance"
    body = block.group(1)
    # 五路信号接线与原内联动作逐一对应
    assert "onFocusInputRequested: Qt.callLater(lowerPane.focusInput)" in body
    assert "onSliceSyncRequested:" in body
    assert "typingSliceStatus.sync(" in body
    assert "appBridge.getSliceStatus()" in body
    assert "appBridge.getSliceCriteria()" in body
    assert "onResetTitleAndIdRequested:" in body
    assert "appBridge.setTextTitle(appBridge.defaultTextTitle);" in body
    assert "appBridge.setTextId(0);" in body
    assert "onLoadTextRequested:" in body
    assert "appBridge.requestLoadText(key);" in body
    assert (
        "onRetypeRequested: typingPaneTextHandler.handleRetypeRequest(upperPane.text)"
        in body
    )
    # onActiveChanged 只做两步转发，不再直写判定分支；顺序不可调换
    active_block = re.search(r"onActiveChanged: \{(.*?)\n    \}", page, re.DOTALL)
    assert active_block, "page has no onActiveChanged"
    active_body = active_block.group(1)
    assert "typingActivationHandler.handleActivated(" in active_body
    assert "typingActivationHandler.handleReadOnlyRecovery(" in active_body
    assert active_body.index("handleActivated(") < active_body.index(
        "handleReadOnlyRecovery("
    )
    # 恢复分支读首次载文后的新鲜状态：第二步传 live 的 textReadOnly
    assert "appBridge ? appBridge.textReadOnly : false" in active_body
    # 页面不再持有首次标记与内联判定（标记已迁入组件）
    assert "property bool firstActivation" not in page
    assert "firstActivation = false" not in page
