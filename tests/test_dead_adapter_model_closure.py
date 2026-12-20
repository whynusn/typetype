"""ADR-643：适配器内部信号与开源文库模型死面收口。

ADR-640/641/642 锁死了桥接信号/槽/属性三面；ADR-642 已知局限留下
「适配器内部信号无独立盘点」。本轮盘点全部适配器信号：每个都必须
在本文件有发射点（直写 emit 或把 .emit 作回调传出）、且在 src 内有
承接 connect（同名信号按声明适配器数计 connect 数，防一处承接
冒充两处）。盘点同时扫到模型面真死项：OpenLibraryListModel 四个
无 QML 读取方的属性（totalEntryCount/matchedEntryCount/groupCount/
searchActive）连同独占 notify（countsChanged/searchActiveChanged）
与无调用方槽 isExpanded 删除（ADR-899 已复活：键盘判定读模型
真值，QML 调用方在位，盘点测试锁死有调用方）；模型属性/槽盘点一并锁死。
"""

import ast
import collections
import re
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ADAPTERS = PROJECT_ROOT / "src/backend/presentation/adapters"
MODEL = PROJECT_ROOT / "src/backend/presentation/models/open_library_model.py"

DEAD_MODEL_NAMES = [
    "totalEntryCount",
    "matchedEntryCount",
    "groupCount",
    "searchActive",
    "countsChanged",
    "searchActiveChanged",
]


def _adapter_signals() -> dict[Path, list[str]]:
    result: dict[Path, list[str]] = {}
    for path in sorted(ADAPTERS.glob("*.py")):
        names = re.findall(
            r"^\s{4}(\w+)\s*=\s*Signal\(", path.read_text(encoding="utf-8"), re.M
        )
        if names:
            result[path] = names
    return result


def test_every_adapter_signal_emits_and_is_connected() -> None:
    signals = _adapter_signals()
    assert signals, "适配器信号盘点为空，盘点口径已失效"
    declared = collections.Counter(name for names in signals.values() for name in names)
    src_py = "\n".join(
        p.read_text(encoding="utf-8", errors="ignore")
        for p in (PROJECT_ROOT / "src").rglob("*.py")
    )
    orphans = []
    for path, names in signals.items():
        text = path.read_text(encoding="utf-8")
        for name in names:
            # 发射点：self.<name>.emit 直写，或 .<name>.emit 作回调传出
            # （char_stats 成功信号经 _dispatch、ziti 失败信号经 worker
            # failed.connect 都是后者）；仅定义行不算。
            emits = len(re.findall(rf"\.{name}\.emit\b", text))
            connects = len(re.findall(rf"\.{name}\.connect\(", src_py))
            if emits == 0 or connects < declared[name]:
                orphans.append(
                    f"{path.name}:{name} emits={emits} "
                    f"connects={connects}/{declared[name]}"
                )
    assert orphans == [], f"无发射点或无承接的适配器信号：{orphans}"


def _model_surface() -> tuple[list[str], list[str]]:
    tree = ast.parse(MODEL.read_text(encoding="utf-8"))
    props: list[str] = []
    slots: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == "OpenLibraryListModel":
            for item in node.body:
                if isinstance(item, ast.Assign) and isinstance(item.value, ast.Call):
                    func = item.value.func
                    if isinstance(func, ast.Name) and func.id == "Property":
                        props.append(item.targets[0].id)  # type: ignore[attr-defined]
                if isinstance(item, ast.FunctionDef) and any(
                    ast.unparse(d).startswith("Slot") for d in item.decorator_list
                ):
                    slots.append(item.name)
    return props, slots


def test_every_model_property_and_slot_has_qml_caller() -> None:
    props, slots = _model_surface()
    assert props and slots, "模型属性/槽盘点为空，盘点口径已失效"
    ui = "\n".join(
        p.read_text(encoding="utf-8", errors="ignore")
        for pattern in ("*.qml", "*.js")
        for p in (PROJECT_ROOT / "src").rglob(pattern)
    )
    orphans = [name for name in props + slots if not re.search(rf"\b{name}\b", ui)]
    assert orphans == [], f"无 QML 读取方/调用方的模型属性或槽：{orphans}"


def test_dead_model_surface_removed() -> None:
    props, slots = _model_surface()
    for name in DEAD_MODEL_NAMES:
        assert name not in props, name
        assert name not in slots, name
    text = MODEL.read_text(encoding="utf-8")
    for name in DEAD_MODEL_NAMES:
        assert name not in text, name
    # 下游状态与 Python 侧入口保留：搜索/展开判定不因死面删除而消失。
    assert "def is_expanded" in text
    assert "self._search" in text
