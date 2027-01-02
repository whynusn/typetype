"""ADR-614：mock bridge 生成链目标测试收口。

范围：tools/ui_probe/bridge_introspect.py + tools/ui_probe/mock_bridge.py
+ tools/ui_probe/__init__.py（全量 --source=tools,scripts 实测三者合计
105 句、1013 句缺失中的 97 句；其余缺失在 loader/scenario/smoke 等
子进程执行模块，不在本轮口径内）。

生产代码一字未动：只加测试锁定解析 → 渲染 → 写盘的生成链。
"""

from __future__ import annotations

import ast
import importlib
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = REPO_ROOT / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import ui_probe  # noqa: E402
from ui_probe.bridge_introspect import (  # noqa: E402
    BridgeApi,
    _annotation_name,
    _decorator_name,
    _property_qml_type,
    parse_bridge_api,
    parse_bridge_file,
)
from ui_probe.mock_bridge import render_mock_bridge, write_mock_bridge  # noqa: E402


# ------------------------------------------------------------------
# _decorator_name：四种节点形态
# ------------------------------------------------------------------


def _decorator_node(source: str) -> ast.expr:
    """取 `def f` 上第一个装饰器节点（`@X` 形态由 source 给出）。"""
    tree = ast.parse(source)
    func = tree.body[0]
    assert isinstance(func, ast.FunctionDef)
    return func.decorator_list[0]


def test_decorator_name_call_recurses_to_func_name():
    node = _decorator_node("@Property(str)\ndef f(self): pass\n")
    assert _decorator_name(node) == "Property"


def test_decorator_name_bare_name():
    node = _decorator_node("@Slot\ndef f(self): pass\n")
    assert _decorator_name(node) == "Slot"


def test_decorator_name_attribute_takes_attr():
    node = _decorator_node("@QtCore.Slot\ndef f(self): pass\n")
    assert _decorator_name(node) == "Slot"


def test_decorator_name_other_node_returns_empty():
    # 装饰器位是任意表达式时（如 @42）不认名字，返回 ""。
    node = ast.parse("@42\ndef f(self): pass\n").body[0].decorator_list[0]
    assert isinstance(node, ast.Constant)
    assert _decorator_name(node) == ""


# ------------------------------------------------------------------
# _annotation_name：六种注解形态
# ------------------------------------------------------------------


def _returns_node(source: str) -> ast.expr | None:
    tree = ast.parse(source)
    func = tree.body[0]
    assert isinstance(func, ast.FunctionDef)
    return func.returns


def test_annotation_name_none_returns_empty():
    assert _annotation_name(None) == ""


def test_annotation_name_plain_name():
    assert _annotation_name(_returns_node("def f(self) -> str: pass\n")) == "str"


def test_annotation_name_string_constant():
    # `from __future__ import annotations` 下注解是字符串常量。
    assert (
        _annotation_name(_returns_node('def f(self) -> "QVariantList": pass\n'))
        == "QVariantList"
    )


def test_annotation_name_subscript_takes_base():
    assert _annotation_name(_returns_node("def f(self) -> list[str]: pass\n")) == "list"
    assert (
        _annotation_name(_returns_node("def f(self) -> dict[str, int]: pass\n"))
        == "dict"
    )


def test_annotation_name_attribute_takes_attr():
    node = _returns_node("def f(self) -> QtCore.QObject: pass\n")
    assert _annotation_name(node) == "QObject"


def test_annotation_name_other_node_returns_empty():
    # `int | str` 是 BinOp，不认名字，返回 ""。
    node = _returns_node("def f(self) -> int | str: pass\n")
    assert isinstance(node, ast.BinOp)
    assert _annotation_name(node) == ""


# ------------------------------------------------------------------
# _property_qml_type：三种装饰器形态
# ------------------------------------------------------------------


def test_property_qml_type_name_arg_mapped():
    node = _decorator_node("@Property(str)\ndef f(self): pass\n")
    assert _property_qml_type(node) == "string"


def test_property_qml_type_string_arg_mapped():
    node = _decorator_node('@Property("QVariantList")\ndef f(self): pass\n')
    assert _property_qml_type(node) == "list"


def test_property_qml_type_unknown_arg_falls_back_to_var():
    node = _decorator_node('@Property("NoSuchType")\ndef f(self): pass\n')
    assert _property_qml_type(node) == "var"


def test_property_qml_type_call_without_args_returns_var():
    node = _decorator_node("@Property()\ndef f(self): pass\n")
    assert _property_qml_type(node) == "var"


def test_property_qml_type_bare_name_returns_var():
    node = _decorator_node("@Property\ndef f(self): pass\n")
    assert _property_qml_type(node) == "var"


# ------------------------------------------------------------------
# parse_bridge_api：合成桥源码，分组锁定
# ------------------------------------------------------------------

_SYNTHETIC_BRIDGE = """\
from PySide6.QtCore import Property, QObject, Signal, Slot


class Bridge(QObject):
    @Property(str, notify=changed)
    def title(self) -> str: ...

    @Property("QVariantList")
    def items(self): ...

    @Property(bool)
    def enabled(self) -> bool: ...

    @Property(QObject, constant=True)
    def owner(self): ...

    @Property()
    def bare(self): ...

    @Property
    def bare_name(self): ...

    @Slot()
    def reset(self) -> None: ...

    @Slot(str)
    def load(self, name: str) -> bool: ...

    @Slot
    def ping(self) -> int: ...

    @QtCore.Slot
    def attr_slot(self) -> str: ...

    async def _async_slot(self) -> None: ...

    @Slot()
    async def async_slot(self) -> None: ...

    @other("x")
    def ignored_decorator(self) -> None: ...

    def plain(self) -> None: ...

    changed = Signal()
    loaded = Signal(str, int)
    multi_a = multi_b = Signal(bool)
    tup_a, tup_b = Signal()
    not_signal = helper()
    plain_value = 1

    class Inner(QObject):
        @Property(int)
        def inner_count(self) -> int: ...


@Slot()
def top_level_slot() -> None: ...


top_level_signal = Signal()
"""


def test_parse_bridge_api_properties():
    api = parse_bridge_api(_SYNTHETIC_BRIDGE)
    assert api.properties == {
        "title": "string",
        "items": "list",
        "enabled": "bool",
        "owner": "var",
        "bare": "var",
        "bare_name": "var",
        "inner_count": "int",
    }


def test_parse_bridge_api_slots():
    api = parse_bridge_api(_SYNTHETIC_BRIDGE)
    assert api.slots == {
        "reset": "None",
        "load": "bool",
        "ping": "int",
        "attr_slot": "str",
        "async_slot": "None",
    }


def test_parse_bridge_api_async_without_slot_decorator_ignored():
    api = parse_bridge_api(_SYNTHETIC_BRIDGE)
    assert "_async_slot" not in api.slots
    assert "ignored_decorator" not in api.slots
    assert "plain" not in api.slots


def test_parse_bridge_api_signals():
    api = parse_bridge_api(_SYNTHETIC_BRIDGE)
    assert api.signals == {
        "changed": 0,
        "loaded": 2,
        "multi_a": 1,
        "multi_b": 1,
    }


def test_parse_bridge_api_non_name_targets_ignored():
    api = parse_bridge_api(_SYNTHETIC_BRIDGE)
    assert "tup_a" not in api.signals
    assert "tup_b" not in api.signals
    assert "not_signal" not in api.signals
    assert "plain_value" not in api.signals


def test_parse_bridge_api_top_level_members_ignored():
    api = parse_bridge_api(_SYNTHETIC_BRIDGE)
    assert "top_level_slot" not in api.slots
    assert "top_level_signal" not in api.signals


def test_parse_bridge_file_matches_source(tmp_path):
    path = tmp_path / "bridge.py"
    path.write_text(_SYNTHETIC_BRIDGE, encoding="utf-8")
    assert parse_bridge_file(path) == parse_bridge_api(_SYNTHETIC_BRIDGE)


def test_parse_real_bridge_counts():
    api = parse_bridge_file(REPO_ROOT / "src/backend/presentation/bridge.py")
    assert len(api.properties) == 70  # ADR-642 删 8 个死属性
    assert (
        len(api.slots)
        == 191  # ADR-864 加 clipboardRepoUrls（ADR-860 加 loadDroppedSnapshotFiles/importCharStatsSnapshotsFrom）
    )  # ADR-641 删 14 个死槽；ADR-689 加 shuffleText；ADR-806 加 setDarkMode；ADR-841 加 loadDroppedTextFile；ADR-843 加 loadDroppedFontFile、ADR-844 改批量槽 loadDroppedFontFiles（单槽并入）；ADR-845 加 loadDroppedSnapshotFile；ADR-846 加 loadDroppedText；ADR-852 加 clipboardImportFiles；ADR-853 加 classifyRepoUrl/clipboardRepoUrl/requestOpenAddRepo；ADR-856 加 notifyImportPreviewCancelled；ADR-858 加 classifyImportUrls
    assert (
        len(api.signals) == 160  # ADR-860 加 charStatsSyncBatchImported
    )  # ADR-640 删 6、ADR-642 删 6 个死信号；ADR-845 加 charStatsSyncDropPreviewStarted；ADR-852 加 clipboardImportRequested；ADR-853 加 openAddRepoRequested；ADR-854 加 openTextFileRequested（ADR-856 改名 openTextFilesRequested 并加 importPreviewCancelled；ADR-859 加 openImportGroupsRequested）
    assert set(api.properties.values()) <= {
        "bool",
        "int",
        "list",
        "real",
        "string",
        "var",
    }
    assert set(api.slots.values()) <= {"", "None", "bool", "dict", "int", "list", "str"}


# ------------------------------------------------------------------
# render_mock_bridge：类型默认、slot 返回、信号去重
# ------------------------------------------------------------------

_API = BridgeApi(
    properties={
        "flag": "bool",
        "count": "int",
        "ratio": "real",
        "title": "string",
        "data": "var",
        "items": "list",
        "custom": "CustomType",
    },
    slots={
        "get_text": "str",
        "is_ready": "bool",
        "get_count": "int",
        "get_ratio": "float",
        "get_items": "list",
        "get_map": "dict",
        "do_thing": "None",
        "no_annotation": "",
        "custom_return": "CustomType",
    },
    signals={
        "flagChanged": 0,  # 属性隐式 Changed 信号：须跳过
        "objectNameChanged": 0,  # QtObject 内建：须跳过
        "destroyed": 0,  # QtObject 内建：须跳过
        "loaded": 2,
        "failed": 0,
        "progressed": 1,
    },
)


def test_render_property_defaults_cover_all_types():
    rendered = render_mock_bridge(_API)
    assert "    property bool flag: false" in rendered
    assert "    property int count: 0" in rendered
    assert "    property real ratio: 0.0" in rendered
    assert '    property string title: ""' in rendered
    assert "    property var data: null" in rendered
    assert "    property var items: []" in rendered
    assert "    property CustomType custom: null" in rendered


def test_render_slot_returns_cover_all_kinds():
    rendered = render_mock_bridge(_API)
    assert '    function get_text() { return "" }' in rendered
    assert "    function is_ready() { return false }" in rendered
    assert "    function get_count() { return 0 }" in rendered
    assert "    function get_ratio() { return 0.0 }" in rendered
    assert "    function get_items() { return [] }" in rendered
    assert "    function get_map() { return ({}) }" in rendered
    assert "    function do_thing() {}" in rendered
    assert "    function no_annotation() {}" in rendered
    assert "    function custom_return() {}" in rendered


def test_render_signals_skip_implicit_and_builtin():
    rendered = render_mock_bridge(_API)
    assert "signal flagChanged" not in rendered
    assert "signal objectNameChanged" not in rendered
    assert "signal destroyed" not in rendered
    assert "    signal loaded(var p0, var p1)" in rendered
    assert "    signal failed()" in rendered
    assert "    signal progressed(var p0)" in rendered


def test_render_sorted_and_wrapped():
    rendered = render_mock_bridge(_API)
    assert rendered.startswith("// AUTO-GENERATED by tools/ui_probe/mock_bridge.py")
    assert rendered.splitlines()[2] == "import QtQuick 2.15"
    assert rendered.endswith("}\n")
    lines = rendered.splitlines()
    prop_lines = [ln for ln in lines if ln.strip().startswith("property ")]
    assert [ln.split()[2].rstrip(":") for ln in prop_lines] == sorted(_API.properties)
    slot_lines = [ln for ln in lines if ln.strip().startswith("function ")]
    assert [ln.split()[1].split("(")[0] for ln in slot_lines] == sorted(_API.slots)


def test_render_real_bridge_has_no_duplicate_signals():
    api = parse_bridge_file(REPO_ROOT / "src/backend/presentation/bridge.py")
    rendered = render_mock_bridge(api)
    implicit = {f"{name}Changed" for name in api.properties}
    implicit |= {"objectNameChanged", "destroyed"}
    declared = [
        ln.strip().split("(")[0].removeprefix("signal ")
        for ln in rendered.splitlines()
        if ln.strip().startswith("signal ")
    ]
    assert not (set(declared) & implicit)
    assert len(declared) == len(set(declared))
    assert rendered.count("property ") == len(api.properties)


def test_write_mock_bridge_creates_nested_dir_and_content(tmp_path):
    out_dir = tmp_path / "deep" / "nested"
    path = write_mock_bridge(_API, out_dir)
    assert path == out_dir / "mock_bridge.qml"
    assert path.read_text(encoding="utf-8") == render_mock_bridge(_API)


# ------------------------------------------------------------------
# ui_probe/__init__：流重配的两条未走完分支
# ------------------------------------------------------------------


class _NoReconfigure:
    """没有 reconfigure 方法的流：hasattr 分支走 False。"""


class _RaisingReconfigure:
    """reconfigure 抛 ValueError 的流：except 分支走 pass。"""

    def reconfigure(self, **kwargs):
        raise ValueError("boom")


def test_package_init_stream_without_reconfigure(monkeypatch):
    monkeypatch.setattr(sys, "stdout", _NoReconfigure())
    monkeypatch.setattr(sys, "stderr", _NoReconfigure())
    try:
        importlib.reload(ui_probe)
    finally:
        importlib.reload(ui_probe)
    assert ui_probe.__version__ == "0.1.0"


def test_package_init_reconfigure_raises_value_error(monkeypatch):
    monkeypatch.setattr(sys, "stdout", _RaisingReconfigure())
    monkeypatch.setattr(sys, "stderr", _RaisingReconfigure())
    try:
        importlib.reload(ui_probe)
    finally:
        importlib.reload(ui_probe)
    assert ui_probe.__version__ == "0.1.0"
