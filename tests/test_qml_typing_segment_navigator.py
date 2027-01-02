"""分片导航触发子系统组件化接口测试（Phase 4-part7）。

无需 Qt 的静态接口交叉检查：TypingSegmentNavigator 组件声明的信号与
requestRandom / requestPrev / requestNext 分支，必须与 TypingPage.qml
的实例接线一一对应；组件不得直引 appBridge / toolLine / typingPage
（接口契约：判定输入由调用方传入，动作由信号接线执行，见
ADR-072 至 077 惯例）。

注意：这只是接口契约测试，不能替代冒烟/真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
TYPING_DIR = REPO_ROOT / "src/qml/typing"
PAGE = REPO_ROOT / "src/qml/pages/TypingPage.qml"
COMPONENT = TYPING_DIR / "TypingSegmentNavigator.qml"
QMLDIR = TYPING_DIR / "qmldir"

# 组件信号 -> 页面接线里必须出现的动作（子串断言）
EXPECTED_SIGNALS = {
    "randomRequested": "appBridge.loadRandomWenlaiText();",
    "prevWenlaiRequested": "appBridge.loadPrevWenlaiSegment();",
    "prevSliceRequested": "appBridge.loadPrevSlice();",
    "nextWenlaiRequested": "appBridge.loadNextWenlaiSegment();",
    "nextSliceRequested": "appBridge.loadNextSlice();",
}


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code_lines(source: str) -> list[str]:
    return [line for line in source.splitlines() if not line.strip().startswith("//")]


def test_component_and_qmldir_registration_exist():
    assert COMPONENT.is_file(), "missing TypingSegmentNavigator.qml"
    qmldir = _read(QMLDIR)
    assert re.search(
        r"^TypingSegmentNavigator 254\.0 TypingSegmentNavigator\.qml$",
        qmldir,
        re.MULTILINE,
    )


def test_component_declares_signals_and_all_decision_branches():
    source = _read(COMPONENT)
    for signal in EXPECTED_SIGNALS:
        assert f"signal {signal}" in source, f"missing signal {signal}"
    assert "function requestRandom(wenlaiLoading)" in source
    assert "function requestPrev(wenlaiLoading, isWenlaiActive, sliceMode)" in source
    assert "function requestNext(wenlaiLoading, isWenlaiActive, sliceMode)" in source
    # 三路判定：加载中静默返回、晴发文段与分片段二选一
    assert source.count("if (wenlaiLoading)") == 3
    assert source.count("if (isWenlaiActive && !sliceMode)") == 2
    for signal in EXPECTED_SIGNALS:
        assert f"root.{signal}();" in source, f"missing emit {signal}"
    # 判定组件不碰业务对象：只发信号，动作由调用方执行
    code = "\n".join(_code_lines(source))
    assert "appBridge" not in code
    assert "toolLine" not in code
    assert "typingPage" not in code


def test_page_wires_all_signals_and_drops_trigger_functions():
    page = _read(PAGE)
    assert "TypingSegmentNavigator {" in page
    assert "id: typingSegmentNavigator" in page
    block = re.search(r"TypingSegmentNavigator \{(.*?)\n    \}", page, re.S)
    assert block, "page has no TypingSegmentNavigator instance"
    body = block.group(1)
    for signal, action in EXPECTED_SIGNALS.items():
        assert f"on{signal[0].upper()}{signal[1:]}:" in body, (
            f"missing handler {signal}"
        )
        assert action in body, f"missing action for {signal}"
    # 信号接线守卫 appBridge 为空（原 trigger 函数 appBridge 为空时无动作）
    assert body.count("if (appBridge)") == 5
    # 页面不再残留 trigger 函数定义，三个调用点一律调组件函数
    for name in (
        "function triggerRandomWenlaiText()",
        "function triggerPrevSegment()",
        "function triggerNextSegment()",
    ):
        assert name not in page, f"leftover {name}"
    assert "typingSegmentNavigator.requestRandom(" in page
    assert "typingSegmentNavigator.requestPrev(" in page
    assert "typingSegmentNavigator.requestNext(" in page
    # 快捷键与工具栏调用点仍供给完整判定输入
    assert page.count("typingSegmentNavigator.requestRandom(") == 2
    assert "appBridge.isWenlaiActive" in page
    assert "appBridge.sliceMode" in page
