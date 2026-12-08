"""跟打页键盘快捷键子系统组件化接口测试（Phase 4-part3）。

无需 Qt 的静态接口交叉检查：TypingShortcuts 组件声明的信号与
handleKeyPress 分支，必须与 TypingPage.qml 的实例接线一一对应；
组件不得直引 appBridge / toolLine / typingPage 函数（接口契约：
信号由调用方转发，见 ADR-072/073 惯例）。

注意：这只是接口契约测试，不能替代冒烟/真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖，F2/F3 交互由 app_typing_shortcuts 场景覆盖。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
TYPING_DIR = REPO_ROOT / "src/qml/typing"
PAGE = REPO_ROOT / "src/qml/pages/TypingPage.qml"
COMPONENT = TYPING_DIR / "TypingShortcuts.qml"
QMLDIR = TYPING_DIR / "qmldir"

# 组件信号 -> 页面接线里必须出现的转发目标（子串断言）
# Phase 4-part7 起：快捷键信号不再经页面 trigger 函数转发，改调
# TypingSegmentNavigator 组件函数（判定输入由页面供给）。
EXPECTED_SIGNALS = {
    "randomRequested": "typingSegmentNavigator.requestRandom(",
    "prevSegmentRequested": "typingSegmentNavigator.requestPrev(",
    "nextSegmentRequested": "typingSegmentNavigator.requestNext(",
    "sendTextRequested": "toolLine.requestSendText()",
    "aiTextRequested": "appBridge.requestAiText()",
    "pauseToggled": "appBridge.toggleTypingPause()",
    "zoomInRequested": "sharedFontSize",
    "zoomOutRequested": "sharedFontSize",
    "sliceConfigRequested": "typingHubNavigator.openSliceConfig()",
    "retypeRequested": "typingPaneTextHandler.handleRetypeRequest(upperPane.text)",
    "shuffleRequested": "appBridge.requestShuffle()",
    "clipboardLoadRequested": "appBridge.loadTextFromClipboard()",
}

EXPECTED_SEQUENCES = [
    "Ctrl+R",
    "Meta+R",
    "Ctrl+O",
    "Meta+O",
    "Ctrl+D",
    "Ctrl+U",
    "Meta+U",
    "Ctrl+P",
    "Meta+P",
    "Ctrl+E",
    "Meta+E",
]


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code_lines(source: str) -> list[str]:
    return [line for line in source.splitlines() if not line.strip().startswith("//")]


def test_component_and_qmldir_registration_exist():
    assert COMPONENT.is_file(), "missing TypingShortcuts.qml"
    qmldir = _read(QMLDIR)
    assert re.search(r"^TypingShortcuts 254\.0 TypingShortcuts\.qml$", qmldir, re.M)


def test_component_declares_all_signals_and_sequences():
    source = _read(COMPONENT)
    for signal in EXPECTED_SIGNALS:
        assert re.search(rf"^    signal {signal}\b", source, re.M), (
            f"missing signal {signal}"
        )
    for sequence in EXPECTED_SEQUENCES:
        assert f'sequence: "{sequence}"' in source, f"missing shortcut {sequence}"
    assert source.count("Shortcut {") == len(EXPECTED_SEQUENCES)
    # 窗口级快捷键不依赖焦点，但必须随页面活跃状态启停
    assert "context: Qt.WindowShortcut" in source
    assert "enabled: root.active" in source
    assert "property bool active" in source


def test_component_key_dispatch_keeps_all_branches():
    source = _read(COMPONENT)
    assert "function handleKeyPress(event)" in source
    for key in (
        "Qt.Key_Return",
        "Qt.Key_Enter",
        "Qt.Key_Plus",
        "Qt.Key_Equal",
        "Qt.Key_Minus",
        "Qt.Key_F2",
        "Qt.Key_F3",
        "Qt.Key_F4",
        "Qt.Key_L",
        "Qt.Key_V",
    ):
        assert key in source, f"handleKeyPress lost branch for {key}"
    # Ctrl+R/O/U/D/P/E 仍由 Shortcut 接管，分发函数里不得出现同名死分支
    # 词边界：Qt.Key_Return / Qt.Key_Plus 含子串 Key_R / Key_P，裸 `in` 会误判
    for key in ("Qt.Key_R", "Qt.Key_O", "Qt.Key_U", "Qt.Key_D", "Qt.Key_P"):
        assert not re.search(rf"event\.key === {key}\b", source), (
            f"dead branch for {key}"
        )
    assert not re.search(r"event\.key === Qt\.Key_E\b", source)


def test_page_instances_and_wires_all_signals():
    page = _read(PAGE)
    block = re.search(r"TypingShortcuts \{(.*?)\n    \}", page, re.S)
    assert block, "page has no TypingShortcuts instance"
    body = block.group(1)
    assert "active: typingPage.active" in body
    for signal, target in EXPECTED_SIGNALS.items():
        handler = f"on{signal[0].upper()}{signal[1:]}"
        assert handler in body, f"page missing handler {handler}"
        assert target in body, f"page handler {handler} missing forward to {target}"
    # 缩放钳制与原内联行为一致（上限 72 / 下限 8，步进 2）
    assert "Math.min(72, typingFontConfig.sharedFontSize + 2)" in body
    assert "Math.max(8, typingFontConfig.sharedFontSize - 2)" in body


def test_page_keeps_single_key_dispatcher():
    page = _read(PAGE)
    assert "typingShortcuts.handleKeyPress(event)" in page
    assert page.count("Keys.onPressed") == 1


def test_component_does_not_touch_bridge_or_page_ids():
    code = "\n".join(_code_lines(_read(COMPONENT)))
    for forbidden in ("appBridge", "toolLine", "typingPage", "typingFontConfig"):
        assert forbidden not in code, f"TypingShortcuts must not reference {forbidden}"


def test_page_has_no_leftover_shortcut_blocks():
    page = _read(PAGE)
    assert "Shortcut {" not in page
    assert "handleKeyPressEvent" not in page
    assert 'sequence: "Ctrl+R"' not in page
