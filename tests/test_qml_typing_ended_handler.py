"""跟打结束处理子系统组件化接口测试（Phase 4-part6）。

无需 Qt 的静态接口交叉检查：TypingEndedHandler 组件声明的信号与
handleEnded 分支，必须与 TypingPage.qml 的实例接线一一对应；
组件不得直引 appBridge / upperPane / lowerPane / typingNotifier
（接口契约：判定输入由调用方传入，动作由信号接线执行，见
ADR-072/073/074/075/076 惯例）。

注意：这只是接口契约测试，不能替代冒烟/真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
TYPING_DIR = REPO_ROOT / "src/qml/typing"
PAGE = REPO_ROOT / "src/qml/pages/TypingPage.qml"
COMPONENT = TYPING_DIR / "TypingEndedHandler.qml"
SIGNAL_CONNECTIONS = TYPING_DIR / "TypingSignalConnections.qml"
QMLDIR = TYPING_DIR / "qmldir"

# 组件信号 -> 页面接线里必须出现的动作（子串断言）
EXPECTED_SIGNALS = {
    "sliceFail": "appBridge.handleSliceRetype();",
    "slicePass": "appBridge.handleSliceRetypeNoDecrease();",
    "sliceAdvanceNext": "appBridge.loadNextSlice();",
    "sliceAdvanceReload": "typingPaneTextHandler.handleRetypeRequest(upperPane.text)",
    "wenlaiAutoNext": "appBridge.loadNextWenlaiSegmentWithScore()",
    "normalFinish": "if (appBridge.copyScoreMessage())",  # ADR-639 门控成功通知
}


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code_lines(source: str) -> list[str]:
    return [line for line in source.splitlines() if not line.strip().startswith("//")]


def test_component_and_qmldir_registration_exist():
    assert COMPONENT.is_file(), "missing TypingEndedHandler.qml"
    qmldir = _read(QMLDIR)
    assert re.search(
        r"^TypingEndedHandler 254\.0 TypingEndedHandler\.qml$", qmldir, re.MULTILINE
    )


def test_component_declares_signals_and_all_decision_branches():
    source = _read(COMPONENT)
    for signal in EXPECTED_SIGNALS:
        assert f"signal {signal}" in source, f"missing signal {signal}"
    assert (
        "function handleEnded(sliceMode, isWenlaiActive, wenlaiSegmentMode, "
        "sliceResult, onFailAction)" in source
    )
    # 分片结算三路 + advance 内 onFailAction 判定、晴发文自动、正常收尾
    assert 'if (sliceResult === "fail")' in source
    assert 'else if (sliceResult === "pass")' in source
    assert 'else if (onFailAction !== "none")' in source
    assert 'else if (isWenlaiActive && wenlaiSegmentMode === "auto")' in source
    for signal in EXPECTED_SIGNALS:
        assert f"root.{signal}();" in source, f"missing emit {signal}"
    # 判定组件不碰业务对象：只发信号，动作由调用方执行
    code = "\n".join(_code_lines(source))
    assert "appBridge" not in code
    assert "upperPane" not in code
    assert "lowerPane" not in code
    assert "typingNotifier" not in code


def test_page_wires_all_signals_and_keeps_collection_only():
    page = _read(PAGE)
    assert "TypingEndedHandler {" in page
    assert "id: typingEndedHandler" in page
    for signal, action in EXPECTED_SIGNALS.items():
        assert f"on{signal[0].upper()}{signal[1:]}:" in page, (
            f"missing handler {signal}"
        )
        assert action in page, f"missing action for {signal}"
    # 正常收尾的成功通知仍在页面接线内完成
    assert 'typingNotifier.notifySuccess(qsTr("成绩已复制到剪贴板"), 1600)' in page
    # 页面 onTypingEnded 接线只剩分片结果收集与判定委托，不再含分支
    # 判定：桥接处理函数在 TypingSignalConnections 内（Phase 4-part40）。
    signal_component = _read(SIGNAL_CONNECTIONS)
    assert "function onTypingEnded()" in signal_component
    assert "root.typingEnded();" in signal_component
    assert "function onTypingEnded()" not in page
    assert "onTypingEnded:" in page
    assert "appBridge.collectSliceResult();" in page
    assert "appBridge.checkSliceResult();" in page
    assert "typingEndedHandler.handleEnded(" in page
    assert 'sliceResult === "fail"' not in page
    assert 'sliceResult === "pass"' not in page
    assert 'onFailAction !== "none"' not in page
    assert 'wenlaiSegmentMode === "auto"' not in page


def test_page_clear_helper_deduplicates_slice_clear_blocks():
    page = _read(PAGE)
    # Phase 4-part11 起清 pane 辅助迁入 TypingPaneTextHandler：
    # 页面不再定义 _clearTypingPanes，三路分片结算动作改为调组件函数。
    assert "function _clearTypingPanes()" not in page
    assert page.count("typingPaneTextHandler.clearTypingPanes();") == 3
    # pane 原语（光标归 0、suppress 守卫）只剩 pane 文本组件接线一处
    assert "upperPane.setCursorAndScroll(0, false);" in page
    assert "lowerPane.suppressTextChanged = true;" in page
