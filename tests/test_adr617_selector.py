"""ADR-617：tools/ui_probe selector.py 目标测试收口。

范围：selector.py（117 句）；全量 --source=tools,scripts 实测 58%
（40 缺失 + 17 未走完弧，ADR-616 时点快照；本轮先重测新鲜基线确认：
tests/ui_probe 全是子进程执行，本进程覆盖为 0，缺口以全量快照为准）。

生产代码一字未动：只加测试锁定语义选择器（from_dict / describe /
属性安全读 / 文本标识 / 角色推断 / 树遍历 / 过滤匹配 / 单命中 /
节点摘要）的全部进程内可测分支。
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from PySide6.QtCore import QObject, Property, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlComponent, QQmlEngine, QJSValue
from PySide6.QtQuick import QQuickItem

REPO_ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = REPO_ROOT / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from ui_probe.selector import (  # noqa: E402
    Selector,
    describe_node,
    has_prop,
    infer_role,
    iter_tree,
    node_text,
    read_prop,
    resolve_all,
    resolve_one,
)


def _ensure_app() -> QGuiApplication:
    # ADR-459/461 同款：QQmlEngine 需要 QGuiApplication；已有实例时沿用。
    app = QGuiApplication.instance()
    if app is None:
        app = QGuiApplication(["test"])
    return app


class _Tree:
    """合成 QML 树：engine/component 与实例同生命周期（见 loader.py）。

    component 局部析构会连带删除创建的对象（ADR-616 同款教训），所以
    component 与实例都挂在 _Tree 上，测试结束前不释放。
    """

    def __init__(self, qml: str) -> None:
        _ensure_app()
        self.engine = QQmlEngine()
        self.component = QQmlComponent(self.engine)
        self.component.setData(qml.encode(), QUrl("qrc:/adr617.qml"))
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


class _FakeButton(QObject):
    """类型名以 Button 结尾、无 checked/text 属性：infer_role -> button。"""


class _FakeDelegate(QObject):
    """类型名以 Delegate 结尾：infer_role -> button。"""


class _FakeChecked(QObject):
    """带 checked 属性：infer_role -> checkbox（优先于类型名判定）。"""

    def __init__(self) -> None:
        super().__init__()
        self._checked = True

    def _get_checked(self) -> bool:
        return self._checked

    def _set_checked(self, value: bool) -> None:
        self._checked = value

    checked = Property(bool, _get_checked, _set_checked)


class _RaisingMeta:
    """metaObject() 抛错的替身：read_prop 的 except 分支走这条路。"""

    def metaObject(self):  # noqa: ANN001, ANN202
        raise RuntimeError("boom")


# ------------------------------------------------------------------
# Selector.from_dict / describe
# ------------------------------------------------------------------


def test_from_dict_none_returns_defaults() -> None:
    sel = Selector.from_dict(None)
    assert sel.role is None and sel.text is None and sel.index == 0
    assert sel.props == {} and sel.context is None


def test_from_dict_full_round_trip() -> None:
    sel = Selector.from_dict(
        {
            "role": "button",
            "text": "确定",
            "text_equals": "确定",
            "objectName": "okBtn",
            "type": "Button",
            "path": "0/1",
            "props": {"visible": True},
            "index": 2,
        }
    )
    assert sel.role == "button"
    assert sel.text == "确定"
    assert sel.text_equals == "确定"
    assert sel.objectName == "okBtn"
    assert sel.type == "Button"
    assert sel.path == "0/1"
    assert sel.props == {"visible": True}
    # ADR-728：context 与其它字段并存会被忽略，from_dict 直接报错
    assert sel.context is None
    assert sel.index == 2


def test_from_dict_unknown_field_raises() -> None:
    with pytest.raises(ValueError, match="未知字段"):
        Selector.from_dict({"role": "button", "bogus": 1})
    with pytest.raises(ValueError, match="bogus"):
        Selector.from_dict({"bogus": 1})


def test_describe_empty_is_star() -> None:
    assert Selector().describe() == "*"


def test_describe_all_fields_props_and_index() -> None:
    sel = Selector(
        context="appBridge",
        role="button",
        type="Button",
        objectName="okBtn",
        text="确定",
        text_equals="确定",
        path="0/1",
        props={"visible": True},
        index=2,
    )
    desc = sel.describe()
    for fragment in (
        "context='appBridge'",
        "role='button'",
        "type='Button'",
        "objectName='okBtn'",
        "text='确定'",
        "text_equals='确定'",
        "path='0/1'",
        "visible=True",
        "index=2",
    ):
        assert fragment in desc, desc


def test_describe_index_zero_omitted() -> None:
    assert "index=" not in Selector(role="button", index=0).describe()
    assert Selector(role="button").describe() == "role='button'"


# ------------------------------------------------------------------
# has_prop / read_prop
# ------------------------------------------------------------------


def test_has_prop_true_and_false() -> None:
    obj = _qml_obj("import QtQuick 2.15\nQtObject { property string text: 'x' }\n")
    assert has_prop(obj, "text") is True
    assert has_prop(obj, "noSuchProp") is False


def test_read_prop_plain_value() -> None:
    obj = _qml_obj("import QtQuick 2.15\nQtObject { property string text: 'hi' }\n")
    assert read_prop(obj, "text") == "hi"


def test_read_prop_missing_returns_none() -> None:
    obj = _qml_obj("import QtQuick 2.15\nQtObject { property string text: 'hi' }\n")
    assert read_prop(obj, "noSuchProp") is None


def test_read_prop_qjsvalue_dict_expanded() -> None:
    obj = _qml_obj(
        "import QtQuick 2.15\nQtObject { property var v: ({a: 1, b: [2, 3]}) }\n"
    )
    assert isinstance(obj.property("v"), QJSValue)
    assert read_prop(obj, "v") == {"a": 1, "b": [2, 3]}


def test_read_prop_qjsvalue_list_expanded() -> None:
    obj = _qml_obj("import QtQuick 2.15\nQtObject { property var v: [1, 'x'] }\n")
    assert isinstance(obj.property("v"), QJSValue)
    assert read_prop(obj, "v") == [1, "x"]


def test_read_prop_exception_returns_none() -> None:
    assert read_prop(_RaisingMeta(), "text") is None  # type: ignore[arg-type]


# ------------------------------------------------------------------
# node_text
# ------------------------------------------------------------------


def test_node_text_prefers_text_over_title() -> None:
    obj = _qml_obj(
        "import QtQuick 2.15\n"
        "QtObject { property string text: 'T1'; property string title: 'T2' }\n"
    )
    assert node_text(obj) == "T1"


def test_node_text_falls_back_through_props_in_order() -> None:
    title_only = _qml_obj(
        "import QtQuick 2.15\nQtObject { property string title: 'T' }\n"
    )
    assert node_text(title_only) == "T"
    label_only = _qml_obj(
        "import QtQuick 2.15\nQtObject { property string label: 'L' }\n"
    )
    assert node_text(label_only) == "L"
    desc_only = _qml_obj(
        "import QtQuick 2.15\nQtObject { property string description: 'D' }\n"
    )
    assert node_text(desc_only) == "D"
    placeholder_only = _qml_obj(
        "import QtQuick 2.15\nQtObject { property string placeholderText: 'P' }\n"
    )
    assert node_text(placeholder_only) == "P"


def test_node_text_no_text_prop_returns_empty() -> None:
    obj = _qml_obj("import QtQuick 2.15\nQtObject { property int count: 3 }\n")
    assert node_text(obj) == ""


def test_node_text_non_string_prop_skipped() -> None:
    # text 属性是非字符串时跳过、继续往后找（title 命中）。
    obj = _qml_obj(
        "import QtQuick 2.15\n"
        "QtObject { property var text: 42; property string title: 'T' }\n"
    )
    assert node_text(obj) == "T"


# ------------------------------------------------------------------
# infer_role
# ------------------------------------------------------------------


def test_infer_role_checkbox_wins_over_type_name() -> None:
    # checked 优先：即使类型名以 Button 结尾也先判 checkbox。
    assert infer_role(_FakeChecked()) == "checkbox"


def test_infer_role_real_button_has_checked_so_checkbox() -> None:
    # 生产行为锁定：QtQuick.Controls Button 自带 checked 属性，
    # infer_role 的 checked 分支先命中，故真实 Button 判为 checkbox，
    # 而非 button（button 分支只对无 checked 的 Button 形态生效）。
    tree = _Tree(
        "import QtQuick 2.15\nimport QtQuick.Controls 2.15\nButton { text: 'OK' }\n"
    )
    assert has_prop(tree.root, "checked") is True
    assert infer_role(tree.root) == "checkbox"


def test_infer_role_button_and_delegate_by_type_name() -> None:
    assert infer_role(_FakeButton()) == "button"
    assert infer_role(_FakeDelegate()) == "button"


def test_infer_role_text_input_readonly_false() -> None:
    obj = _qml_obj(
        "import QtQuick 2.15\n"
        "QtObject { property string text: 'x'; property bool readOnly: false }\n"
    )
    assert infer_role(obj) == "text-input"


def test_infer_role_static_text_readonly_true() -> None:
    obj = _qml_obj(
        "import QtQuick 2.15\n"
        "QtObject { property string text: 'x'; property bool readOnly: true }\n"
    )
    assert infer_role(obj) == "static-text"


def test_infer_role_text_input_via_cursor_position() -> None:
    obj = _qml_obj(
        "import QtQuick 2.15\n"
        "QtObject { property string text: 'x'; property int cursorPosition: 2 }\n"
    )
    assert infer_role(obj) == "text-input"


def test_infer_role_text_input_via_edit_prop() -> None:
    obj = _qml_obj(
        "import QtQuick 2.15\n"
        "QtObject { property string text: 'x'; property bool edit: true }\n"
    )
    assert infer_role(obj) == "text-input"


def test_infer_role_static_text_via_dynamic_readonly() -> None:
    # 动态属性不在 metaObject 里（has_prop 为 False），但 property() 能读到：
    # 走 cursorPosition 分支时 readOnly 动态值为 True -> static-text。
    # 这是第 132 行 else 弧唯一可达的形态。
    obj = _qml_obj(
        "import QtQuick 2.15\n"
        "QtObject { property string text: 'x'; property int cursorPosition: 2 }\n"
    )
    assert has_prop(obj, "readOnly") is False
    obj.setProperty("readOnly", True)
    assert obj.property("readOnly") is True
    assert infer_role(obj) == "static-text"
    obj.setProperty("readOnly", False)
    assert infer_role(obj) == "text-input"


def test_infer_role_static_text_plain_text_only() -> None:
    obj = _qml_obj("import QtQuick 2.15\nQtObject { property string text: 'x' }\n")
    assert infer_role(obj) == "static-text"


def test_infer_role_list_by_count_and_by_rows() -> None:
    count_obj = _qml_obj("import QtQuick 2.15\nQtObject { property int count: 4 }\n")
    assert infer_role(count_obj) == "list"
    rows_obj = _qml_obj("import QtQuick 2.15\nQtObject { property int rows: 2 }\n")
    assert infer_role(rows_obj) == "list"


def test_infer_role_generic_plain_object() -> None:
    assert infer_role(QObject()) == "generic"


# ------------------------------------------------------------------
# iter_tree
# ------------------------------------------------------------------


def test_iter_tree_qquickitem_dfs_order_and_paths() -> None:
    tree = _Tree(
        "import QtQuick 2.15\n"
        "Item {\n"
        "  Item { objectName: 'a' }\n"
        "  Item { objectName: 'b'\n"
        "    Item { objectName: 'c' }\n"
        "  }\n"
        "}\n"
    )
    got = [(obj.objectName(), path) for obj, path in iter_tree(tree.root)]
    assert got == [("", "0"), ("a", "0/0"), ("b", "0/1"), ("c", "0/1/0")]


def test_iter_tree_qobject_children_branch() -> None:
    # QtObject 在 QML 里没有 default property，子节点声明会报
    # "Cannot assign to non-existent default property"；QObject 分支
    # 用纯 Python 对象树覆盖即可（只断言 children() 遍历与路径）。
    _ensure_app()
    root = QObject()
    k1 = QObject(root)
    k1.setObjectName("k1")
    k2 = QObject(root)
    k2.setObjectName("k2")
    # QtObject 根不是 QQuickItem：走 obj.children() 分支。
    assert not isinstance(root, QQuickItem)
    got = [(obj.objectName(), path) for obj, path in iter_tree(root)]
    assert got == [("", "0"), ("k1", "0/0"), ("k2", "0/1")]


def test_iter_tree_leaf_yields_only_itself() -> None:
    obj = _qml_obj("import QtQuick 2.15\nQtObject {}\n")
    assert list(iter_tree(obj)) == [(obj, "0")]


# ------------------------------------------------------------------
# _matches / resolve_all / resolve_one
# ------------------------------------------------------------------


def _mixed_tree() -> _Tree:
    # 注意：QtObject 没有 default property，QML 里不能直接嵌套 QtObject
    # 子节点；混合树改用 Item（Item 的 default property 是 data，
    # 且 iter_tree 对 QQuickItem 走 childItems()，可视子项全在其中）。
    return _Tree(
        "import QtQuick 2.15\n"
        "Item {\n"
        "  objectName: 'root'\n"
        "  property string text: 'root text'\n"
        "  Item { objectName: 'childA'; property string text: 'hello' }\n"
        "  Item { objectName: 'childB'; property string text: 'hello world' }\n"
        "  Item { objectName: 'childC'; property string text: 'other' }\n"
        "}\n"
    )


def test_resolve_all_empty_selector_matches_all() -> None:
    tree = _mixed_tree()
    hits = resolve_all(tree.root, Selector())
    assert [p for _, p in hits] == ["0", "0/0", "0/1", "0/2"]


def test_resolve_all_type_filter_contains_and_mismatch() -> None:
    tree = _mixed_tree()
    # Item 根归一化类型名：QQuickItem_QML_n -> QQuickItem。
    hits = resolve_all(tree.root, Selector(type="QQuickItem"))
    assert len(hits) == 4
    assert resolve_all(tree.root, Selector(type="Button")) == []


def test_resolve_all_role_filter_match_and_mismatch() -> None:
    tree = _mixed_tree()
    hits = resolve_all(tree.root, Selector(role="static-text"))
    # root + 三个子节点都有 text 且无 readOnly：全部 static-text。
    assert len(hits) == 4
    assert resolve_all(tree.root, Selector(role="button")) == []


def test_resolve_all_object_name_filter() -> None:
    tree = _mixed_tree()
    hits = resolve_all(tree.root, Selector(objectName="childB"))
    assert [p for _, p in hits] == ["0/1"]
    assert resolve_all(tree.root, Selector(objectName="nope")) == []


def test_resolve_all_text_contains_filter() -> None:
    tree = _mixed_tree()
    hits = resolve_all(tree.root, Selector(text="hello"))
    assert [p for _, p in hits] == ["0/0", "0/1"]
    assert resolve_all(tree.root, Selector(text="zzz")) == []


def test_resolve_all_text_equals_filter() -> None:
    tree = _mixed_tree()
    hits = resolve_all(tree.root, Selector(text_equals="hello"))
    assert [p for _, p in hits] == ["0/0"]
    assert resolve_all(tree.root, Selector(text_equals="hell")) == []


def test_resolve_all_path_filter() -> None:
    tree = _mixed_tree()
    hits = resolve_all(tree.root, Selector(path="0/2"))
    assert [obj.objectName() for obj, _ in hits] == ["childC"]
    assert resolve_all(tree.root, Selector(path="0/9")) == []


def test_resolve_all_props_filter() -> None:
    tree = _mixed_tree()
    hits = resolve_all(tree.root, Selector(props={"text": "other"}))
    assert [p for _, p in hits] == ["0/2"]
    assert resolve_all(tree.root, Selector(props={"text": "zzz"})) == []
    # 不存在的属性读作 None：与 None 等值即命中。
    assert len(resolve_all(tree.root, Selector(props={"noSuch": None}))) == 4


def test_resolve_all_root_none_without_context_returns_empty() -> None:
    assert resolve_all(None, Selector()) == []  # type: ignore[arg-type]


def test_resolve_one_picks_index() -> None:
    tree = _mixed_tree()
    obj, path = resolve_one(tree.root, Selector(text="hello", index=1))
    assert path == "0/1"
    assert obj.objectName() == "childB"


def test_resolve_one_no_hit_raises_lookup_error() -> None:
    tree = _mixed_tree()
    with pytest.raises(LookupError, match="未找到节点"):
        resolve_one(tree.root, Selector(text="zzz"))


def test_resolve_one_index_out_of_range_raises() -> None:
    tree = _mixed_tree()
    # 边界值 index == len(hits)：`>=` 判 raise，`>` 变异会漏过并抛 IndexError。
    with pytest.raises(LookupError, match="取不到 index=2"):
        resolve_one(tree.root, Selector(text="hello", index=2))


# ------------------------------------------------------------------
# describe_node
# ------------------------------------------------------------------


def test_describe_node_qquickitem_with_text() -> None:
    tree = _Tree(
        "import QtQuick 2.15\n"
        "Item { objectName: 'row'; property string text: 'hi'; width: 10; height: 5 }\n"
    )
    node = describe_node(tree.root, "0/3")
    assert node["type"] == "QQuickItem"
    assert node["objectName"] == "row"
    assert node["path"] == "0/3"
    assert node["role"] == "static-text"
    assert node["text"] == "hi"
    assert node["visible"] is True
    assert node["enabled"] is True


def test_describe_node_hidden_item_reports_visible_false() -> None:
    tree = _Tree("import QtQuick 2.15\nItem { visible: false }\n")
    node = describe_node(tree.root, "0")
    assert node["visible"] is False
    assert "text" not in node


def test_describe_node_plain_qobject_has_no_visible_keys() -> None:
    obj = _qml_obj("import QtQuick 2.15\nQtObject { property string text: 'x' }\n")
    node = describe_node(obj, "0/0")
    assert node["role"] == "static-text"
    assert node["text"] == "x"
    assert "visible" not in node
    assert "enabled" not in node
