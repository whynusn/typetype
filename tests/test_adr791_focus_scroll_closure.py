"""ADR-791：滚动容器键盘收口（预览可滚 + 焦点跟随）。

ADR-790 后全仓 ListView 键盘可达，但 Flickable/ScrollView
还有两类残差，探针实证：TextInfoCard 展开预览纯文本溢出
区不在 Tab 链、方向键/PageDown/End 无人接（contentY 纹丝
不动），长预览只有滚轮/拖滚动条一条鼠标路径；ScrollView/
Flickable 不把 Tab 获焦的后代滚回视口（焦点落在视口外
数百像素、contentY 不动），键盘设备列表（240px 上限）、
源详情弹窗（刷新频率下拉框）、跟打主布局左栏（小窗口
超高）三处焦点可以看不见。

几何判定归 helpers/FocusScroll.js 单点（QJSEngine 实跑），
四处接线静态锁死；口径与 ADR-467 指标条一致：已在视口
内不动，出界最小滚动，两端钳制，毒化值不强转。
"""

import json
from pathlib import Path

import pytest
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QJSEngine

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def engine():
    app = QGuiApplication.instance() or QGuiApplication([])
    eng = QJSEngine()
    source = (ROOT / "src/qml/helpers/FocusScroll.js").read_text(encoding="utf-8")
    source = source.replace(".pragma library", "", 1)
    result = eng.evaluate(source)
    assert not result.isError(), result.toString()
    yield eng
    del app


def _call(engine, expr):
    result = engine.evaluate(f"JSON.stringify({expr})")
    assert not result.isError(), result.toString()
    return json.loads(result.toString())


def test_clamp_and_max(engine):
    assert _call(engine, "maxContentY(1000, 200)") == 800
    assert _call(engine, "maxContentY(150, 200)") == 0
    assert _call(engine, "clampContentY(900, 1000, 200)") == 800
    assert _call(engine, "clampContentY(-5, 1000, 200)") == 0
    assert _call(engine, "clampContentY(300, 1000, 200)") == 300


def test_ensure_visible_minimal_scroll(engine):
    # 已完整在视口内不动
    assert _call(engine, "ensureVisibleY(250, 36, 200, 240, 758)") == 200
    # 上方出界贴上沿
    assert _call(engine, "ensureVisibleY(100, 36, 200, 240, 758)") == 100
    # 下方出界贴下沿（最小滚动）
    assert _call(engine, "ensureVisibleY(722, 36, 0, 240, 758)") == 518
    # 两端钳制
    assert _call(engine, "ensureVisibleY(990, 36, 0, 200, 1000)") == 800
    assert _call(engine, "ensureVisibleY(0, 36, 500, 200, 1000)") == 0


def test_ensure_visible_tall_item(engine):
    # 项比视口高：部分可见不动，完全出界贴上沿
    assert _call(engine, "ensureVisibleY(100, 500, 200, 240, 1000)") == 200
    assert _call(engine, "ensureVisibleY(600, 500, 0, 240, 2000)") == 600
    assert _call(engine, "ensureVisibleY(0, 500, 600, 240, 2000)") == 0


def test_key_scroll(engine):
    assert _call(engine, "keyScrollY('down', 0, 234, 4000)") == 48
    assert _call(engine, "keyScrollY('up', 30, 234, 4000)") == 0
    assert _call(engine, "keyScrollY('pageDown', 48, 234, 4000)") == pytest.approx(
        258.6
    )
    assert _call(engine, "keyScrollY('pageUp', 258.6, 234, 4000)") == pytest.approx(48)
    assert _call(engine, "keyScrollY('home', 500, 234, 4000)") == 0
    assert _call(engine, "keyScrollY('end', 0, 234, 4000)") == 3766
    # 未知键返回钳制后的当前值（调用方不吞键）
    assert _call(engine, "keyScrollY('tab', 500, 234, 4000)") == 500
    assert _call(engine, "keyScrollY('', 99999, 234, 4000)") == 3766


def test_poisoned_inputs_do_not_produce_nan(engine):
    for expr in (
        "clampContentY(NaN, 1000, 200)",
        "clampContentY('300', 1000, 200)",
        "clampContentY(300, Infinity, 200)",
        "ensureVisibleY(NaN, 36, 200, 240, 758)",
        "ensureVisibleY(100, '36', 200, 240, 758)",
        "keyScrollY('down', NaN, 234, 4000)",
        "maxContentY(null, 200)",
    ):
        value = _call(engine, expr)
        assert isinstance(value, (int, float)), expr
        assert value == value, expr  # 非 NaN


def test_is_descendant_of(engine):
    result = engine.evaluate(
        """
        (function() {
            var root = { parent: null };
            var mid = { parent: root };
            var leaf = { parent: mid };
            var other = { parent: null };
            var cyclic = {};
            cyclic.parent = cyclic;
            return JSON.stringify([
                isDescendantOf(leaf, root),
                isDescendantOf(root, root),
                isDescendantOf(root, leaf),
                isDescendantOf(leaf, other),
                isDescendantOf(null, root),
                isDescendantOf(leaf, null),
                isDescendantOf(cyclic, root)
            ]);
        })()
        """
    )
    assert not result.isError(), result.toString()
    assert json.loads(result.toString()) == [
        True,
        True,
        False,
        False,
        False,
        False,
        False,
    ]


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def test_textinfo_preview_keyboard_scroll_wiring():
    src = _read("src/qml/typing/TextInfoCard.qml")
    assert 'import "../helpers/FocusScroll.js" as FocusScroll' in src
    assert 'objectName: "textInfoPreviewFlickable"' in src
    # 只在真溢出时进 Tab 链，不添空站
    assert "activeFocusOnTab: contentHeight > height" in src
    for key in (
        "Qt.Key_Up",
        "Qt.Key_Down",
        "Qt.Key_PageUp",
        "Qt.Key_PageDown",
        "Qt.Key_Home",
        "Qt.Key_End",
    ):
        assert key in src
    assert "FocusScroll.keyScrollY(" in src
    # 焦点环只在预览区获焦时描
    assert "visible: previewFlickable.activeFocus" in src


def test_focus_follow_wiring_three_containers():
    devices = _read("src/qml/settings/KeyboardDevicesSection.qml")
    assert 'import "../helpers/FocusScroll.js" as FocusScroll' in devices
    assert 'objectName: "keyboardDeviceScrollView"' in devices
    assert "deviceScrollView.ensureItemVisible(devDlgDelegate)" in devices
    assert "FocusScroll.ensureVisibleY(" in devices

    dialog = _read("src/qml/components/SourceInfoDialog.qml")
    assert 'import "../helpers/FocusScroll.js" as FocusScroll' in dialog
    assert "bodyScrollView.ensureItemVisible(refreshModeCombo)" in dialog
    assert "FocusScroll.ensureVisibleY(" in dialog

    layout = _read("src/qml/typing/TypingMainLayout.qml")
    assert 'import "../helpers/FocusScroll.js" as FocusScroll' in layout
    assert 'objectName: "typingLeftFlickable"' in layout
    assert "FocusScroll.isDescendantOf(item, leftColumn)" in layout
    assert "FocusScroll.ensureVisibleY(" in layout
    # 纯布局组件不碰 Window 附加属性：栏内区块获焦逐个上报
    assert "Window.window" not in layout
    for item in (
        "upperPaneItem",
        "upperPaneResizeHandle",
        "lowerPaneItem",
        "sliceStatusBarItem",
        "historyAreaItem",
    ):
        assert f"leftFlickable.ensureItemVisible({item})" in layout
    bar = _read("src/qml/typing/SliceStatusBar.qml")
    assert "signal focusEntered" in bar
    assert bar.count("root.focusEntered()") == 3


def test_scrollview_scroll_goes_through_inner_flickable():
    """ScrollView 本身无 contentY（AGENTS.md 陷阱）：两处都走
    contentItem 内部 Flickable，不对 ScrollView 写 contentY。"""
    for rel in (
        "src/qml/settings/KeyboardDevicesSection.qml",
        "src/qml/components/SourceInfoDialog.qml",
    ):
        src = _read(rel)
        assert "var flick = " in src and ".contentItem" in src
        assert "flick.contentY = FocusScroll.ensureVisibleY(" in src
