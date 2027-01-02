"""ADR-618：tools/ui_probe interact.py 目标测试收口。

范围：interact.py（163 句）；全量 --source=tools,scripts 实测 46%
（80 缺失 + 8 未走完弧，ADR-617 时点快照；本轮先重测新鲜基线确认：
tests/ui_probe 全是子进程执行，本进程覆盖为 0，缺口以全量快照为准；
ADR-477/478 已在进程内覆盖 scroll_into_view 与 pump，本轮不重复）。

生产代码一字未动：只加测试锁定离屏交互原语（键名/修饰键解析、
invoke_callable 三路径、Driver.find/locate/click/type_text/
press_key/call/set_prop、滚动守卫分支）的全部进程内可测分支。

两点实现说明（探针实测，非推测）：
- Driver 构造要 QApplication，但本进程只能有一个 QGuiApplication
  （ADR-478 同款：QGuiApplication 建好后，再建 QApplication 报
  RuntimeError）。Driver 只用 app.processEvents（QGuiApplication 同
  款有）与 QApplication.sendEvent（静态方法），故测试沿用
  QGuiApplication，见 _ensure_app。
- invoke_callable 的 metaObject 分支（interact.py 105-112 行：
  候选方法按参数个数挑一个 + Q_ARG/Q_RETURN_ARG 调 invokeMethod）
  在 PySide6 下对真实方法名不可达：QMetaMethod.name() 返回
  QByteArray，method_name 里 str(QByteArray(b'greet')) 得 "b'greet'"，
  与真实方法名永不相等，candidates 恒为空；真实方法（QML JS 函数、
  Python Slot、信号）全部走 py_attr 路径——QML JS 函数在 PySide6 里
  以 MetaFunction 属性暴露，getattr 直接拿到。本轮用怪名 "b'greet'"
  锁定该分支的可观测行为（invokeMethod 被调起、QML 引擎以
  RuntimeError 拒掉不存在的方法名），并另立 ADR-618 已知局限：
  修正 method_name 的 QByteArray 归一化是行为变更，另立 ADR 评估，
  本轮只锁定、不改。
- ADR-625 已收口该已知局限：method_name 按字节解码 QByteArray，
  怪名 "b'greet'" 自此不再匹配任何方法（改报 AttributeError），
  下方四则怪名测试随之改断言；metaObject 路径的真实名可达性由
  tests/test_adr625_closeout.py 的假 metaObject 组锁定。
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

import pytest
from PySide6.QtCore import QObject, Property, Qt, QUrl, Signal, Slot
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlComponent, QQmlEngine
from PySide6.QtQuick import QQuickItem, QQuickView

REPO_ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = REPO_ROOT / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from ui_probe.interact import (  # noqa: E402
    Driver,
    invoke_callable,
    resolve_key,
    resolve_modifiers,
)
from ui_probe.selector import Selector  # noqa: E402


def _ensure_app() -> QGuiApplication:
    # ADR-478 同款：QQmlEngine/QQuickView 需要 QGuiApplication；已有实例时沿用。
    # 不能改建 QApplication：QGuiApplication 单例已存在时再建 QApplication
    # 报 RuntimeError（探针实测）；Driver 只用 app.processEvents，鸭子类型够用。
    app = QGuiApplication.instance()
    if app is None:
        app = QGuiApplication(["test", "-platform", "offscreen"])
    return app


def _pump(app: QGuiApplication, rounds: int = 10) -> None:
    for _ in range(rounds):
        app.processEvents()
        time.sleep(0.005)


class _Tree:
    """合成 QML 树：engine/component 与实例同生命周期（ADR-617 同款）。"""

    def __init__(self, qml: str) -> None:
        _ensure_app()
        self.engine = QQmlEngine()
        self.component = QQmlComponent(self.engine)
        self.component.setData(qml.encode(), QUrl("qrc:/adr618.qml"))
        assert not self.component.errors(), [
            str(e.description()) for e in self.component.errors()
        ]
        self.root = self.component.create()
        assert self.root is not None
        QQmlEngine.setObjectOwnership(self.root, QQmlEngine.CppOwnership)


def _qml_obj(qml: str) -> QObject:
    # _Tree 必须活着：component 局部析构会连带删除它创建的对象
    # （ADR-616 同款教训）；登记到模块级列表，测试进程结束前不释放。
    tree = _Tree(qml)
    _LIVE_TREES.append(tree)
    return tree.root


_LIVE_TREES: list[_Tree] = []


class _Bridge(QObject):
    """Python 侧被调对象：Slot / 信号 / 只读属性三形态。"""

    pinged = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.seen: list[str] = []

    @Slot(str, result=str)
    def echo(self, text: str) -> str:
        return "echo:" + text

    @Slot(result=int)
    def bump(self) -> int:
        return 42

    def _get_ro(self) -> int:
        return 7

    ro = Property(int, _get_ro)  # 只读属性：setProperty 返回 False


_QML_FUNCS = """
import QtQuick 2.15
Item {
    objectName: "funcs"
    function greet(name) { return "hi " + name }
    function add(a, b) { return a + b }
    property string label: "x"
    property var cb: null
}
"""

_QML_WIDGETS = """
import QtQuick 2.15
Item {
    width: 400; height: 300
    property int clickCount: 0
    property int lastKey: 0
    property int lastMods: 0
    TextInput { id: ti; objectName: "ti"; width: 200; height: 30; focus: true }
    MouseArea {
        id: ma; objectName: "ma"; x: 0; y: 100; width: 200; height: 50
        onClicked: parent.clickCount += 1
    }
    Keys.onPressed: (event) => { lastKey = event.key; lastMods = event.modifiers; }
}
"""

_QML_FAR = """
import QtQuick 2.15
Item {
    width: 400; height: 300
    Item { objectName: "far"; x: 5000; y: 0; width: 50; height: 50 }
}
"""

_QML_TWO_INPUTS = """
import QtQuick 2.15
Item {
    width: 400; height: 300
    TextInput { objectName: "ti1"; width: 200; height: 30 }
    TextInput { objectName: "ti2"; y: 50; width: 200; height: 30; focus: true }
}
"""

_QML_PLAIN_ROOT = """
import QtQuick 2.15
QtObject {
    objectName: "plainRoot"
}
"""

_QML_FLICK_ZERO_HEIGHT = """
import QtQuick 2.15
Flickable {
    objectName: "flZeroH"; width: 200; height: 0
    contentWidth: 500; contentHeight: 500
    Item { objectName: "inner"; width: 50; height: 50 }
}
"""

_QML_FLICK_FITS = """
import QtQuick 2.15
Flickable {
    objectName: "flFits"; width: 200; height: 200
    contentWidth: 100; contentHeight: 100
    Item { objectName: "inner2"; width: 50; height: 50 }
}
"""

_QML_FLICK_EXACT_FIT_TARGET_OUT = """
import QtQuick 2.15
Flickable {
    objectName: "flExact"; width: 200; height: 200
    contentWidth: 200; contentHeight: 200
    Item { objectName: "inner3"; x: 0; y: 250; width: 50; height: 50 }
}
"""


_QML_FLICK_SCROLL_UP = """
import QtQuick 2.15
Flickable {
    objectName: "flUp"; width: 200; height: 200
    contentWidth: 200; contentHeight: 500
    Item { objectName: "top"; x: 0; y: 10; width: 50; height: 50 }
}
"""


def _find_child(root: QObject, name: str) -> QObject:
    obj = root.findChild(QObject, name)
    assert obj is not None, f"找不到 {name}"
    return obj


def _driver_with_view(tmp_path: Path, qml: str, name: str) -> tuple[QQuickView, Driver]:
    """真窗口 Driver：QQuickView + setSource（ADR-478 同款），调用方负责 close。"""
    app = _ensure_app()
    qml_path = tmp_path / name
    qml_path.write_text(qml, encoding="utf-8")
    view = QQuickView()
    view.setSource(QUrl.fromLocalFile(str(qml_path)))
    assert not view.errors(), [str(e.description()) for e in view.errors()]
    view.resize(400, 300)
    view.show()
    _pump(app)
    root = view.rootObject()
    assert root is not None
    return view, Driver(app, root, window=view)


# ------------------------------------------------------------------
# resolve_key / resolve_modifiers
# ------------------------------------------------------------------


def test_resolve_key_int_passthrough() -> None:
    assert resolve_key(int(Qt.Key.Key_Return)) == Qt.Key.Key_Return


def test_resolve_key_plain_name() -> None:
    assert resolve_key("Return") == Qt.Key.Key_Return
    assert resolve_key("Backspace") == Qt.Key.Key_Backspace
    assert resolve_key("F2") == Qt.Key.Key_F2


def test_resolve_key_prefixed_name() -> None:
    assert resolve_key("Key_Return") == Qt.Key.Key_Return
    assert resolve_key("Key_F2") == Qt.Key.Key_F2


def test_resolve_key_unknown_raises() -> None:
    with pytest.raises(ValueError, match="未知键名"):
        resolve_key("NoSuchKey")


def test_resolve_modifiers_none_and_empty() -> None:
    assert resolve_modifiers(None) == Qt.KeyboardModifier.NoModifier
    assert resolve_modifiers([]) == Qt.KeyboardModifier.NoModifier


def test_resolve_modifiers_suffix_form() -> None:
    # "Control" 本身不是 KeyboardModifier 成员名，靠 +"Modifier" 命中。
    assert resolve_modifiers(["Control"]) == Qt.KeyboardModifier.ControlModifier


def test_resolve_modifiers_direct_form_and_combination() -> None:
    assert resolve_modifiers(["ControlModifier"]) == Qt.KeyboardModifier.ControlModifier
    assert resolve_modifiers(["Shift", "Alt"]) == (
        Qt.KeyboardModifier.ShiftModifier | Qt.KeyboardModifier.AltModifier
    )


def test_resolve_modifiers_unknown_raises() -> None:
    with pytest.raises(ValueError, match="未知修饰键"):
        resolve_modifiers(["NoSuchMod"])


# ------------------------------------------------------------------
# invoke_callable：Python Slot / 信号 / QML JS 函数 / 查无此法 / 怪名分支
# ------------------------------------------------------------------


def test_invoke_callable_python_slot() -> None:
    bridge = _Bridge()
    assert invoke_callable(bridge, "echo", ["hi"]) == "echo:hi"
    assert invoke_callable(bridge, "bump", []) == 42


def test_invoke_callable_signal_emit_path() -> None:
    bridge = _Bridge()
    bridge.pinged.connect(bridge.seen.append)
    # 信号不是可调用对象：走 .emit 分支（callable(signal) 恒真但真调会抛）。
    assert invoke_callable(bridge, "pinged", ["yo"]) is True
    assert bridge.seen == ["yo"]


def test_invoke_callable_qml_js_function() -> None:
    root = _qml_obj(_QML_FUNCS)
    assert invoke_callable(root, "greet", ["bob"]) == "hi bob"
    assert invoke_callable(root, "add", [2, 3]) == 5


def test_invoke_callable_unknown_method_raises() -> None:
    bridge = _Bridge()
    with pytest.raises(AttributeError, match="上没有方法"):
        invoke_callable(bridge, "nope", [])


def test_invoke_callable_non_callable_attribute_falls_through() -> None:
    # 只读属性 ro 的值 7：getattr 返非 None 的非可调用值，92 行 False 弧
    # 落到 metaObject 扫描分支，候选为空 → AttributeError。
    # 注意：QML 属性不在 PySide6 的 Python 属性暴露之列（探针实测：
    # getattr(QML 项, "label") 报 AttributeError），故用 Python 侧
    # Property 取值走这条弧；QML 属性形态走 88 行 False 弧（cb 则）。
    bridge = _Bridge()
    assert bridge.property("ro") == 7
    with pytest.raises(AttributeError, match="上没有方法 ro"):
        invoke_callable(bridge, "ro", [])


def test_invoke_callable_none_valued_property_scans_meta_then_raises() -> None:
    # property var cb: null —— getattr 返 None，落到 metaObject 扫描分支，
    # 候选为空 → AttributeError（105 行之前的分支可达性锁定）。
    root = _qml_obj(_QML_FUNCS)
    assert root.property("cb") is None
    with pytest.raises(AttributeError, match="上没有方法 cb"):
        invoke_callable(root, "cb", [])


def test_invoke_callable_quirk_name_reaches_invoke_branch() -> None:
    # ADR-625：method_name 修后按字节解码 QByteArray，怪名 "b'greet'"
    # 不再匹配任何方法，改报 AttributeError（旧行为是 invokeMethod
    # 被调起、QML 引擎以 RuntimeError 拒掉）。本则锁定修后行为。
    root = _qml_obj(_QML_FUNCS)
    with pytest.raises(AttributeError, match="上没有方法 b'greet'"):
        invoke_callable(root, "b'greet'", ["bob"])


def test_invoke_callable_quirk_name_arity_fallback() -> None:
    # ADR-625：怪名 + 0 参数同样不再匹配，改报 AttributeError。
    root = _qml_obj(_QML_FUNCS)
    with pytest.raises(AttributeError, match="上没有方法 b'greet'"):
        invoke_callable(root, "b'greet'", [])


def test_invoke_callable_quirk_name_multi_candidate_selection() -> None:
    # ADR-625：怪名 "b'mapFromItem'" 不再匹配任何重载，改报 AttributeError。
    root = _qml_obj(_QML_FUNCS)
    with pytest.raises(AttributeError, match="上没有方法 b'mapFromItem'"):
        invoke_callable(root, "b'mapFromItem'", [0, 0])


def test_invoke_callable_quirk_name_multi_candidate_fallback() -> None:
    # ADR-625：同一怪名 + 参数个数 3 同样不再匹配，改报 AttributeError。
    root = _qml_obj(_QML_FUNCS)
    with pytest.raises(AttributeError, match="上没有方法 b'mapFromItem'"):
        invoke_callable(root, "b'mapFromItem'", [0, 0, 0])


# ------------------------------------------------------------------
# Driver.find / locate
# ------------------------------------------------------------------


def test_driver_find_context_hit_and_miss() -> None:
    app = _ensure_app()
    root = _qml_obj(_QML_WIDGETS)
    driver = Driver(
        app,
        root,
        window=None,
        context_getter=lambda name: root if name == "ctx" else None,
    )
    assert driver.find(Selector.from_dict({"context": "ctx"})) is root
    with pytest.raises(LookupError, match="上下文对象不存在"):
        driver.find(Selector.from_dict({"context": "missing"}))


def test_driver_locate_context_path_is_context() -> None:
    app = _ensure_app()
    root = _qml_obj(_QML_WIDGETS)
    driver = Driver(
        app,
        root,
        window=None,
        context_getter=lambda name: root if name == "ctx" else None,
    )
    obj, info = driver.locate(Selector.from_dict({"context": "ctx"}))
    assert obj is root
    assert info.get("path") == "context"


def test_driver_locate_non_context_path() -> None:
    app = _ensure_app()
    root = _qml_obj(_QML_WIDGETS)
    driver = Driver(app, root, window=None)
    obj, info = driver.locate(Selector.from_dict({"objectName": "ti"}))
    assert obj is _find_child(root, "ti")
    assert info.get("path") == "0/0"
    # 本机 Qt 的 TextInput 类名是 QQuickPre64TextInput（实现类名，非文档名）。
    assert info.get("type", "").endswith("TextInput")


# ------------------------------------------------------------------
# Driver.click
# ------------------------------------------------------------------


def test_driver_click_window_lands_on_mouse_area(tmp_path: Path) -> None:
    view, driver = _driver_with_view(tmp_path, _QML_WIDGETS, "click.qml")
    try:
        info = driver.click(Selector.from_dict({"objectName": "ma"}))
        assert info.get("objectName") == "ma"
        assert driver.root.property("clickCount") == 1
    finally:
        view.close()


def test_driver_click_window_none_sends_to_item() -> None:
    app = _ensure_app()
    root = _qml_obj(_QML_WIDGETS)
    driver = Driver(app, root, window=None)
    info = driver.click(Selector.from_dict({"objectName": "ma"}))
    assert info.get("objectName") == "ma"
    assert root.property("clickCount") == 1


def test_driver_click_non_item_skips_event_injection() -> None:
    # QtObject 根不是 QQuickItem：241 行 False 弧直通 pump，不发鼠标事件。
    app = _ensure_app()
    root = _qml_obj(_QML_PLAIN_ROOT)
    driver = Driver(app, root, window=None)
    info = driver.click(Selector.from_dict({"objectName": "plainRoot"}))
    assert info.get("type") == "QObject"


def test_driver_click_out_of_viewport_raises(tmp_path: Path) -> None:
    view, driver = _driver_with_view(tmp_path, _QML_FAR, "far.qml")
    try:
        with pytest.raises(LookupError, match="目标不在视口内"):
            driver.click(Selector.from_dict({"objectName": "far"}))
    finally:
        view.close()


# ------------------------------------------------------------------
# Driver.type_text：ime / key / set / 未知模式 / 无窗口 / 非可视项
# ------------------------------------------------------------------


def test_driver_type_text_ime_via_window(tmp_path: Path) -> None:
    view, driver = _driver_with_view(tmp_path, _QML_WIDGETS, "ime.qml")
    try:
        info = driver.type_text(
            Selector.from_dict({"objectName": "ti"}), "你好", mode="ime"
        )
        assert info.get("objectName") == "ti"
        assert _find_child(driver.root, "ti").property("text") == "你好"
    finally:
        view.close()


def test_driver_type_text_ime_focuses_target_first(tmp_path: Path) -> None:
    # 焦点在 ti2 上时往 ti1 打字：必须先 forceActiveFocus 到 ti1，
    # 否则输入法提交会落到 ti2（M22 变异的抓获点；单输入框测不到，
    # 因为无焦点项时窗口也会把事件递给目标）。
    view, driver = _driver_with_view(tmp_path, _QML_TWO_INPUTS, "two.qml")
    try:
        assert _find_child(driver.root, "ti2").property("activeFocus") is True
        driver.type_text(Selector.from_dict({"objectName": "ti1"}), "hello", mode="ime")
        assert _find_child(driver.root, "ti1").property("text") == "hello"
        assert _find_child(driver.root, "ti2").property("text") == ""
    finally:
        view.close()


def test_driver_type_text_key_via_window(tmp_path: Path) -> None:
    view, driver = _driver_with_view(tmp_path, _QML_WIDGETS, "key.qml")
    try:
        driver.type_text(Selector.from_dict({"objectName": "ti"}), "ab", mode="key")
        assert _find_child(driver.root, "ti").property("text") == "ab"
    finally:
        view.close()


def test_driver_type_text_set_via_window(tmp_path: Path) -> None:
    view, driver = _driver_with_view(tmp_path, _QML_WIDGETS, "set.qml")
    try:
        driver.type_text(Selector.from_dict({"objectName": "ti"}), "set!", mode="set")
        assert _find_child(driver.root, "ti").property("text") == "set!"
    finally:
        view.close()


def test_driver_type_text_unknown_mode_raises() -> None:
    app = _ensure_app()
    root = _qml_obj(_QML_WIDGETS)
    driver = Driver(app, root, window=None)
    with pytest.raises(ValueError, match="未知 type 模式"):
        driver.type_text(Selector.from_dict({"objectName": "ti"}), "x", mode="bogus")


def test_driver_type_text_window_none_targets_item() -> None:
    app = _ensure_app()
    root = _qml_obj(_QML_WIDGETS)
    driver = Driver(app, root, window=None)
    driver.type_text(Selector.from_dict({"objectName": "ti"}), "direct", mode="ime")
    assert _find_child(root, "ti").property("text") == "direct"
    driver.type_text(Selector.from_dict({"objectName": "ti"}), "K", mode="key")
    assert _find_child(root, "ti").property("text") == "directK"


def test_driver_type_text_non_item_skips_focus() -> None:
    # QtObject 根不是 QQuickItem：280 行 False 弧，不调 forceActiveFocus，
    # 输入法事件发给对象本身，无事发生但不报错。
    app = _ensure_app()
    root = _qml_obj(_QML_PLAIN_ROOT)
    driver = Driver(app, root, window=None)
    info = driver.type_text(
        Selector.from_dict({"objectName": "plainRoot"}), "x", mode="ime"
    )
    assert info.get("type") == "QObject"
    info = driver.type_text(
        Selector.from_dict({"objectName": "plainRoot"}), "x", mode="key"
    )
    assert info.get("type") == "QObject"


# ------------------------------------------------------------------
# Driver.press_key / call / set_prop
# ------------------------------------------------------------------


def test_driver_press_key_records_key_and_modifiers(tmp_path: Path) -> None:
    view, driver = _driver_with_view(tmp_path, _QML_WIDGETS, "key2.qml")
    try:
        result = driver.press_key("Return")
        assert result == {"key": "Return", "modifiers": []}
        assert driver.root.property("lastKey") == int(Qt.Key.Key_Return)
        result = driver.press_key("F2", ["Control"])
        assert result == {"key": "F2", "modifiers": ["Control"]}
        assert driver.root.property("lastKey") == int(Qt.Key.Key_F2)
        assert driver.root.property("lastMods") == (
            Qt.KeyboardModifier.ControlModifier.value
        )
    finally:
        view.close()


def test_driver_press_key_window_none_targets_root() -> None:
    app = _ensure_app()
    root = _qml_obj(_QML_WIDGETS)
    driver = Driver(app, root, window=None)
    result = driver.press_key("Return")
    assert result == {"key": "Return", "modifiers": []}
    assert root.property("lastKey") == int(Qt.Key.Key_Return)


def test_driver_press_key_unknown_key_raises() -> None:
    app = _ensure_app()
    root = _qml_obj(_QML_WIDGETS)
    driver = Driver(app, root, window=None)
    with pytest.raises(ValueError, match="未知键名"):
        driver.press_key("NoSuchKey")


def test_driver_call_python_slot() -> None:
    # Python QObject 作 Driver 根：selector 直接命中根本身。
    # 注意：Python QObject 若 parent 到 QQuickItem 之下，selector.iter_tree
    # 走 childItems() 便找不到了（ADR-617 同款：非可视子项不在 childItems 里），
    # 所以桥对象必须自成一棵树的根。
    app = _ensure_app()
    bridge = _Bridge()
    bridge.setObjectName("bridge")
    driver = Driver(app, bridge, window=None)
    assert (
        driver.call(Selector.from_dict({"objectName": "bridge"}), "echo", ["hi"])
        == "echo:hi"
    )
    assert driver.call(Selector.from_dict({"objectName": "bridge"}), "bump", []) == 42


def test_driver_call_qml_js_function() -> None:
    app = _ensure_app()
    root = _qml_obj(_QML_FUNCS)
    driver = Driver(app, root, window=None)
    assert (
        driver.call(Selector.from_dict({"objectName": "funcs"}), "greet", ["bob"])
        == "hi bob"
    )


def test_driver_set_prop_success() -> None:
    app = _ensure_app()
    root = _qml_obj(_QML_WIDGETS)
    driver = Driver(app, root, window=None)
    driver.set_prop(Selector.from_dict({"objectName": "ti"}), "text", "via-set-prop")
    assert _find_child(root, "ti").property("text") == "via-set-prop"


def test_driver_set_prop_readonly_raises() -> None:
    # 只读属性 setProperty 返回 False → AttributeError（失败分支）。
    app = _ensure_app()
    bridge = _Bridge()
    bridge.setObjectName("bridge")
    driver = Driver(app, bridge, window=None)
    with pytest.raises(AttributeError, match="属性 ro 写入失败"):
        driver.set_prop(Selector.from_dict({"objectName": "bridge"}), "ro", 9)
    assert bridge.property("ro") == 7


# ------------------------------------------------------------------
# _scroll_flickable_into_view 守卫分支（scroll_into_view 本体已由 ADR-478 覆盖）
# ------------------------------------------------------------------


def test_scroll_guard_non_item_flickable() -> None:
    app = _ensure_app()
    root = _qml_obj(_QML_WIDGETS)
    driver = Driver(app, root, window=None)
    assert driver._scroll_flickable_into_view(QObject(), root, 8.0) is False


def test_scroll_guard_item_without_content_item() -> None:
    app = _ensure_app()
    root = _qml_obj(_QML_WIDGETS)
    driver = Driver(app, root, window=None)
    # 普通 Item 没有 contentItem 属性 → content_item 不是 QQuickItem。
    assert driver._scroll_flickable_into_view(QQuickItem(), root, 8.0) is False


def test_scroll_guard_zero_view_size() -> None:
    # Flickable 高为 0：y 轴 view<=0 跳过；x 轴目标已在视口内 → 不滚。
    app = _ensure_app()
    root = _qml_obj(_QML_FLICK_ZERO_HEIGHT)
    inner = _find_child(root, "inner")
    driver = Driver(app, root, window=None)
    assert driver._scroll_flickable_into_view(root, inner, 8.0) is False
    assert float(root.property("contentY")) == 0.0


def test_scroll_guard_content_fits_viewport() -> None:
    # 内容比视口小：两轴 content<=view，全跳过 → 不滚。
    app = _ensure_app()
    root = _qml_obj(_QML_FLICK_FITS)
    inner = _find_child(root, "inner2")
    driver = Driver(app, root, window=None)
    assert driver._scroll_flickable_into_view(root, inner, 8.0) is False


def test_scroll_guard_exact_fit_target_outside() -> None:
    # 内容恰等于视口（content==view）：220 行 continue 跳过该轴 → 不滚。
    # 目标在内容区之外（y=250）：若判定误写成 <，会算出 target 并置 contentY。
    app = _ensure_app()
    root = _qml_obj(_QML_FLICK_EXACT_FIT_TARGET_OUT)
    inner = _find_child(root, "inner3")
    driver = Driver(app, root, window=None)
    assert driver._scroll_flickable_into_view(root, inner, 8.0) is False
    assert float(root.property("contentY")) == 0.0
    assert driver.scroll_into_view(inner) is False


def test_scroll_target_above_viewport_scrolls_up() -> None:
    # 目标在视口上方（start < pos）：228 行 target = start - margin，
    # contentY 从 100 回滚到 2（10 - 8）。ADR-478 只覆盖了向下/向右滚。
    app = _ensure_app()
    root = _qml_obj(_QML_FLICK_SCROLL_UP)
    top = _find_child(root, "top")
    assert root.setProperty("contentY", 100)
    driver = Driver(app, root, window=None)
    assert driver._scroll_flickable_into_view(root, top, 8.0) is True
    assert float(root.property("contentY")) == pytest.approx(2.0)
