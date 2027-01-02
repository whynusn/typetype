"""语义选择器：在活动对象树里定位节点（ADR-015 决策 6）。

场景 DSL 只允许用**语义**指认节点——role / text / objectName / path /
属性过滤，**不得 import 任何 typetype 或 RinUI 类型**。这样场景文件与
具体 UI 库解耦，换一套组件库场景仍能读、能评审、能 diff。

``role`` 是从节点自身形态**推断**的伪 a11y 角色（本项目 objectName
绝大多数为空，只能靠形态 + 文本）：

- ``text-input``  可编辑文本（有 text 且 readOnly=false）
- ``static-text`` 只读文本（有 text 且 readOnly=true，或纯展示 Text）
- ``button``      类型名以 Button 结尾（RinUI/QtQuick.Controls 通吃）
- ``checkbox``    有 checked（Switch / CheckBox / RadioButton）
- ``list``        有 count / rows（ListView / TableView / Repeater 宿主）
- ``generic``     其余

多命中用 ``index`` 取第 n 个（默认 0）；``path`` 是精确索引路径
（``0/2/1``），形状变化时比文本更稳。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from PySide6.QtCore import QObject
from PySide6.QtQml import QJSValue
from PySide6.QtQuick import QQuickItem

from .snapshot import normalize_type

# 承担"文本标识"职责的属性（与快照一致，两处口径必须同步）
_TEXT_PROPS = ("text", "title", "label", "description", "placeholderText")

#: infer_role 能产出的全部角色（from_dict 校验用，ADR-728）
_ROLES = {"text-input", "static-text", "button", "checkbox", "list", "generic"}
_PATH_RE = re.compile(r"\d+(/\d+)*")


@dataclass
class Selector:
    """声明式选择器（YAML 直接反序列化）。"""

    role: str | None = None
    text: str | None = None  # 包含匹配
    text_equals: str | None = None  # 全等匹配
    objectName: str | None = None
    type: str | None = None  # 归一化类型名，包含匹配（兜底手段）
    path: str | None = None  # 精确索引路径，如 "0/2/1"
    props: dict = field(default_factory=dict)  # 属性等值过滤（readOnly/visible…）
    context: str | None = None  # 取 QML 上下文对象（如 appBridge），非可视化节点
    index: int = 0  # 多命中取第 n 个

    @classmethod
    def from_dict(cls, data: dict | None) -> Selector:
        """从场景 YAML 构造选择器，形状不对直接报错（ADR-728）。

        旧口径只拦未知字段、不限类型：``index: -1`` 静默取最后一个
        命中、``text: ""`` 包含匹配恒真、``context`` 与其他字段
        并存时其他字段被静默忽略——都是定位假成功。``None`` /
        空 dict 仍返回空选择器（内部快照根节点用），但场景步骤
        层要求 ``find`` 非空，见 scenario.validate_step。
        """
        if data is None:
            data = {}
        if not isinstance(data, dict):
            raise ValueError(f"选择器应为对象，实际 {type(data).__name__}：{data!r}")
        known = {
            "role",
            "text",
            "text_equals",
            "objectName",
            "type",
            "path",
            "props",
            "context",
            "index",
        }
        unknown = set(data) - known
        if unknown:
            raise ValueError(
                f"选择器含未知字段 {sorted(unknown)}（可用：{sorted(known)}）"
            )
        for name in ("role", "text", "objectName", "type", "path", "context"):
            if name in data and not (isinstance(data[name], str) and data[name]):
                raise ValueError(f"选择器 {name} 应为非空字符串，实际 {data[name]!r}")
        if "text_equals" in data and not isinstance(data["text_equals"], str):
            raise ValueError(
                f"选择器 text_equals 应为字符串，实际 {data['text_equals']!r}"
            )
        if "role" in data and data["role"] not in _ROLES:
            raise ValueError(
                f"选择器 role 未知 {data['role']!r}（可用：{sorted(_ROLES)}）"
            )
        if "path" in data and not _PATH_RE.fullmatch(data["path"]):
            raise ValueError(
                f"选择器 path 应为索引路径如 '0/2/1'，实际 {data['path']!r}"
            )
        if "props" in data:
            props = data["props"]
            if not isinstance(props, dict) or not props:
                raise ValueError(f"选择器 props 应为非空对象，实际 {props!r}")
            bad = [k for k in props if not (isinstance(k, str) and k)]
            if bad:
                raise ValueError(f"选择器 props 键应为非空字符串，实际 {bad!r}")
        if "index" in data:
            index = data["index"]
            if not isinstance(index, int) or isinstance(index, bool) or index < 0:
                raise ValueError(f"选择器 index 应为非负整数，实际 {index!r}")
        if "context" in data and len(data) > 1:
            # context 定位直接取上下文对象，其余字段不会参与匹配；
            # 并存等于写了不生效的过滤条件，必须显式报错。
            raise ValueError(
                f"选择器 context 不能与其它字段并存（会被忽略）：{sorted(data)}"
            )
        return cls(**data)

    def describe(self) -> str:
        parts = []
        for key in (
            "context",
            "role",
            "type",
            "objectName",
            "text",
            "text_equals",
            "path",
        ):
            value = getattr(self, key)
            if value is not None:
                parts.append(f"{key}={value!r}")
        for key, value in self.props.items():
            parts.append(f"{key}={value!r}")
        if self.index:
            parts.append(f"index={self.index}")
        return " ".join(parts) if parts else "*"


def has_prop(obj: QObject, name: str) -> bool:
    return obj.metaObject().indexOfProperty(name) >= 0


def read_prop(obj: QObject, name: str):
    """安全读属性：不存在/读失败返回 None。"""
    try:
        if not has_prop(obj, name):
            return None
        value = obj.property(name)
        # var 属性里装 JS 对象/数组时读到的是 QJSValue：断言比较前先展开，
        # 否则 prop_equals 永远对不上 dict/list 期望值（HCI H1 场景断言
        # 对话框 _subStates 状态表时实测）。原语属性本就返回 Python 值，
        # 不受影响。
        if isinstance(value, QJSValue):
            return value.toVariant()
        return value
    except Exception:
        return None


def node_text(obj: QObject) -> str:
    """取节点的文本标识（属性优先级与快照一致）。"""
    for name in _TEXT_PROPS:
        value = read_prop(obj, name)
        if isinstance(value, str):
            return value
    return ""


def infer_role(obj: QObject) -> str:
    """由节点形态推断伪 a11y 角色。"""
    if has_prop(obj, "checked"):
        return "checkbox"
    cls = normalize_type(obj.metaObject().className())
    if cls.endswith("Button") or cls.endswith("Delegate"):
        return "button"
    if has_prop(obj, "text"):
        if has_prop(obj, "readOnly"):
            return "static-text" if obj.property("readOnly") else "text-input"
        if has_prop(obj, "edit") or has_prop(obj, "cursorPosition"):
            return "text-input" if not obj.property("readOnly") else "static-text"
        return "static-text"
    if has_prop(obj, "count") or has_prop(obj, "rows"):
        return "list"
    return "generic"


def iter_tree(root: QObject):
    """深度优先遍历活动对象树，产出 (obj, path)。"""
    stack: list[tuple[QObject, str]] = [(root, "0")]
    while stack:
        obj, path = stack.pop()
        yield obj, path
        children = obj.childItems() if isinstance(obj, QQuickItem) else obj.children()
        kids = list(children or [])
        for i in range(len(kids) - 1, -1, -1):
            stack.append((kids[i], f"{path}/{i}"))


def _matches(obj: QObject, path: str, selector: Selector) -> bool:
    if selector.type is not None:
        if selector.type not in normalize_type(obj.metaObject().className()):
            return False
    if selector.role is not None and infer_role(obj) != selector.role:
        return False
    if (
        selector.objectName is not None
        and read_prop(obj, "objectName") != selector.objectName
    ):
        return False
    if selector.text is not None and selector.text not in node_text(obj):
        return False
    if selector.text_equals is not None and node_text(obj) != selector.text_equals:
        return False
    if selector.path is not None and path != selector.path:
        return False
    for name, value in selector.props.items():
        if read_prop(obj, name) != value:
            return False
    return True


def resolve_all(root: QObject, selector: Selector) -> list[tuple[QObject, str]]:
    """返回全部命中节点及其路径。"""
    if not selector.context and root is None:
        return []
    return [(o, p) for o, p in iter_tree(root) if _matches(o, p, selector)]


def resolve_one(root: QObject, selector: Selector) -> tuple[QObject, str]:
    """取第 index 个命中；无命中抛 LookupError（带可读的选择器描述）。"""
    hits = resolve_all(root, selector)
    if not hits:
        raise LookupError(f"未找到节点：{selector.describe()}")
    if selector.index < 0:
        # 直接构造 Selector(index=-1) 绕过 from_dict 时也不许
        # 静默取最后一个命中（ADR-728）。
        raise LookupError(f"选择器 index 不能为负：{selector.index}")
    if selector.index >= len(hits):
        raise LookupError(
            f"选择器命中 {len(hits)} 个，取不到 index={selector.index}：{selector.describe()}"
        )
    return hits[selector.index]


def describe_node(obj: QObject, path: str) -> dict:
    """节点摘要（报告里的人/agent 可读标识，避免打整棵树）。"""
    node = {
        "type": normalize_type(obj.metaObject().className()),
        "objectName": read_prop(obj, "objectName") or "",
        "path": path,
        "role": infer_role(obj),
    }
    text = node_text(obj)
    if text:
        node["text"] = text
    if isinstance(obj, QQuickItem):
        node["visible"] = bool(obj.isVisible())
        node["enabled"] = bool(obj.isEnabled())
    return node
