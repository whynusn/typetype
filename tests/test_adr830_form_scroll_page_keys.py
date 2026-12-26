"""ADR-830：表单滚动面翻页/首末键收口。

盘点实证（真实 app 离屏探针，设置页 contentH 4046、
视口高 623，聚焦字提示开关）：FluentPage 五页共用
Flickable 与各表单滚动区此前只有 Tab 获焦跟随滚动
（ADR-791/813），PageUp/PageDown/Home/End 全部无人接，
contentY 纹丝不动——长表单键盘用户只能逐个 Tab 走遍
每个控件。ADR-828/829 收了历史表与六个 ListView，
本轮收剩余表单滚动面。

决策：FocusScroll 补 handleScrollKey 接线单点（落点
复用 keyScrollY：翻页步长视口 90%、两端钳制、Alt/Meta
不吞、已在两端仍吞键不漏给外层）；FluentPage
contentFlickable 内联同口径（vendored 库不反向依赖
应用 helpers，ADR-813 先例）；订阅配置/源详情弹窗
正文、键盘设备列表、打字页左栏各一行接入。控件先
接受的键不冒泡（探针实证 ComboBox/TextField 的
Home/End、ListView/历史表翻页键自有处理），无人接的
PageUp/PageDown 落到滚动面只滚页面、控件状态不变。
打字输入区四键显式吞掉（空文本时 TextArea 不接受、
冒泡会让打字视图跳走，探针实证 contentY 10→388）。
文字不删。
"""

import json
from pathlib import Path

import pytest
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QJSEngine

ROOT = Path(__file__).resolve().parents[1]

SURFACES = {
    "src/qml/components/RepoConfigDialog.qml": (
        "FocusScroll.handleScrollKey(bodyScrollView.contentItem, event)"
    ),
    "src/qml/components/SourceInfoDialog.qml": (
        "FocusScroll.handleScrollKey(bodyScrollView.contentItem, event)"
    ),
    "src/qml/settings/KeyboardDevicesSection.qml": "deviceScrollView.contentItem, event",
    "src/qml/typing/TypingMainLayout.qml": (
        "FocusScroll.handleScrollKey(leftFlickable, event)"
    ),
}


@pytest.fixture(scope="module")
def engine():
    app = QGuiApplication.instance() or QGuiApplication([])
    eng = QJSEngine()
    source = (ROOT / "src/qml/helpers/FocusScroll.js").read_text(encoding="utf-8")
    source = source.replace(".pragma library", "", 1)
    result = eng.evaluate(source)
    assert not result.isError(), result.toString()
    result = eng.evaluate(
        "var Qt = {Key_PageUp: 1, Key_PageDown: 2, Key_Home: 3, Key_End: 4,"
        " Key_Up: 5, AltModifier: 8, MetaModifier: 16, ControlModifier: 32};"
    )
    assert not result.isError(), result.toString()
    yield eng
    del app


def _call(engine, expr):
    result = engine.evaluate(f"JSON.stringify({expr})")
    assert not result.isError(), result.toString()
    return json.loads(result.toString())


def test_handle_scroll_key(engine):
    setup = (
        "var flick = {contentY: 0, height: 623, contentHeight: 4046};"
        "function press(key, modifiers) {"
        "  var ev = {key: key, modifiers: modifiers || 0, accepted: false};"
        "  var handled = handleScrollKey(flick, ev);"
        "  return [handled, ev.accepted, flick.contentY]; }"
    )
    result = engine.evaluate(setup)
    assert not result.isError(), result.toString()
    # 翻页步长 = 视口 90% = 560.7；End 到上限 4046-623=3423
    assert _call(engine, "press(Qt.Key_PageDown)") == [True, True, 560.7]
    assert _call(engine, "press(Qt.Key_End)") == [True, True, 3423]
    # 已在底端再 PageDown：不动但仍吞键（不漏给外层页面）
    assert _call(engine, "press(Qt.Key_PageDown)") == [True, True, 3423]
    assert _call(engine, "press(Qt.Key_PageUp)") == [True, True, 2862.3]
    # Ctrl+Home 与普通 Home 同义（表单无横滚）
    assert _call(engine, "press(Qt.Key_Home, Qt.ControlModifier)") == [
        True,
        True,
        0,
    ]
    # Alt/Meta 组合不吞；上下键不碰（控件自有语义）
    assert _call(engine, "press(Qt.Key_PageDown, Qt.AltModifier)") == [
        False,
        False,
        0,
    ]
    assert _call(engine, "press(Qt.Key_Up)") == [False, False, 0]
    # flick 不可得（ScrollView contentItem 未就绪）不吞不崩
    assert (
        _call(engine, "handleScrollKey(null, {key: Qt.Key_End, modifiers: 0})") is False
    )


def test_surfaces_wired():
    for rel, needle in SURFACES.items():
        code = (ROOT / rel).read_text(encoding="utf-8")
        assert 'import "../helpers/FocusScroll.js" as FocusScroll' in code, rel
        assert needle in code, rel
    # FluentPage 内联同口径（vendored 不 import 应用 helpers）
    page = (ROOT / "RinUI/windows/FluentPage.qml").read_text(encoding="utf-8")
    assert "Keys.onPressed" in page
    assert "viewport * 0.9" in page
    assert "FocusScroll" not in page.split("Keys.onPressed")[1].split("}")[0]
    # 打字输入区四键显式吞掉，不冒泡滚走打字视图
    lower = (ROOT / "src/qml/typing/LowerPane.qml").read_text(encoding="utf-8")
    for key in ("Key_PageUp", "Key_PageDown", "Key_Home", "Key_End"):
        assert f"Qt.{key}" in lower, key
