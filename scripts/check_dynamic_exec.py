"""生产代码动态执行面静态门禁（ADR-499，口径扩展 ADR-500、ADR-501）。

对 ``src/backend`` + 仓根 ``main.py`` 做 AST 静态扫描，断言生产代码里
不存在未登记的动态代码执行调用——``eval`` / ``exec`` / ``compile``
三形态（裸名、``builtins`` 属性形、别名还原、``getattr(builtins,
\"eval\" | \"exec\" | \"compile\")`` 即时调用形、``__builtins__``
下标 / 属性形、属性 / 下标绑定还原、``getattr`` 经属性取得、
双重嵌套 ``getattr`` 即时调用形、字符串常量传播后的非常量键）。
只判定“执行调用”，不判定“取得引用”：``x = eval``
（不调用）、``ev = builtins.exec``（只绑定）不管，调用时才报。

用法：
  python3 scripts/check_dynamic_exec.py [--root DIR]

退出码：0 = 无违规；1 = 有违规（逐条打印 ``文件:行: 动态执行调用``）。
``tests/test_adr499_dynamic_exec_gate.py``、
``tests/test_adr500_dynamic_exec_attr_subscript.py`` 与
``tests/test_adr501_dynamic_exec_remaining.py`` 以合成小树单测
本规则，并对真实 ``src/backend`` 树跑一次全量断言。

判定口径（与分层门禁 ADR-491/498 的三分法同源，但只管执行面、不管
导入面；``__import__`` / ``import_module`` 仍归
``scripts/check_layering.py``，本门禁不重复判定）：
- 裸名调用：``eval(...)`` / ``exec(...)`` / ``compile(...)``（任何
  mode——``compile`` 无 mode 参数时默认就是 ``"exec"``，故不分 mode，
  裸 ``compile`` 调用一律计入）。
- 属性形：``builtins.eval(...)`` / ``builtins.exec(...)`` /
  ``builtins.compile(...)``，以及 ``import builtins as b`` 后的
  ``b.eval(...)``；``__builtins__.eval(...)`` 同款。
- 别名还原：``ev = eval`` / ``from builtins import eval as ev`` /
  ``ev = builtins.exec`` / ``ev = getattr(builtins, \"exec\")`` 后
  ``ev(...)`` 与原名同一规则判定；``getattr`` 本身被别名时
  （``from builtins import getattr as g`` / ``g = getattr`` /
  ``g = builtins.getattr``）同样还原。
- 即时调用形：``getattr(builtins, \"eval\")(...)`` /
  ``builtins.getattr(builtins, \"exec\")(...)``——成员名须是字符串
  字面量且属于三形态；成员名非常量（``getattr(builtins, name)``）
  静态不可见，不报（已知局限，见下）。
- 下标形：``__builtins__[\"eval\"](...)``（键须是字符串字面量且属于
  三形态；键非常量不报）。
- 属性 / 下标绑定还原（ADR-500，ADR-498 同款）：``self.ev = eval``
  后 ``self.ev(...)``、``d[\"ev\"] = eval`` 后 ``d[\"ev\"](...)`` 与
  名字别名同一规则判定；链式 ``ev2 = self.ev`` / ``ev2 = d[\"ev\"]``
  经名字绑定还原；``getattr(self, \"ev\")(...)``（成员名是属性绑定名）
  与 ``self.g(builtins, \"eval\")(...)``（``self.g = getattr``，getattr
  经属性取得）同样还原；未绑定的下标字面量形 ``d[\"eval\"](...)``
  按站点收口（报违规，须登记）。未绑定的属性形 ``obj.eval(...)``
  不管——属性名是方法名（``dialog.exec()`` 同款），只有绑定过的
  属性名才按执行面判定，与分层门禁 ADR-498 的未解析属性形处理不同。
- 参数遮蔽（ADR-500）：Lambda / 函数定义的参数名在各自作用域内
  遮蔽同名 builtin（``lambda eval: eval(...)`` / ``def f(eval):
  return eval(...)`` 调的是参数，不报）；遮蔽只作用于裸名调用，
  属性 / 下标绑定仍按全文件收集判定（ADR-495 同款近似口径——方法内
  ``self.ev(...)`` 的基名 ``self`` 本身就是参数，参数遮蔽若作用于
  属性基会使该形态整体失效，故不作用）。
- 推导式目标遮蔽（ADR-501）：推导式（列表 / 集合 / 字典 / 生成器）
  的目标名在推导式作用域内遮蔽同名 builtin（``[eval(x) for eval in
  funcs]`` 里的 ``eval`` 是循环变量，不报）；遮蔽同样只作用于裸名
  调用。推导式的可迭代对象部分在外层作用域求值（``[x for x in
  eval("...")]`` 里的 ``eval`` 仍是 builtin，照报）；后一个生成器
  的可迭代对象与条件可见前一个生成器的目标名（``[f(b) for a in xs
  for b in a]`` 同款顺序）。推导式目标不进绑定收集——目标名只在
  推导式内有效，不清文件级的 ``exec_names``（推导式之后同文件的
  ``eval(...)`` 仍是 builtin调用，照报）。
- 双重嵌套 getattr 即时调用形（ADR-501）：``getattr(self, "g")
  (builtins, "eval") (...)``（``self.g = getattr``）与
  ``getattr(builtins, "getattr")(builtins, "exec") (...)``——外层
  调用的 func 本身是一次返回 getattr 的 getattr 调用，两层还原后
  与单层即时调用形同一规则判定（种类仍是 "getattr-builtins:<种类>"）；
  只取到 getattr 本身的调用（``getattr(self, "g")(builtins,
  "getattr")``）不是执行调用，不管。链式 ``ev = getattr(self, "g")
  (builtins, "eval")`` 后 ``ev(...)`` 经右值还原同样报。
- 字符串常量传播（ADR-501）：简单赋值 ``k = "eval"`` 把名字记为
  字符串常量，下标键 / getattr 成员名是该名字时按其常量值判定
  （``d[k] (...)`` / ``getattr(builtins, k) (...)`` / ``d[k] = eval``
  后 ``d["ev"] (...)``）；重绑为非常量或别的字符串时清除（``k =
  "open"`` / ``k = other`` 之后 ``d[k] (...)`` 不报）。常量表与
  绑定表同款全文件单趟、后绑覆盖先绑（ADR-495 同款近似口径——
  函数内局部常量在文件别处同名使用时同样按常量解析）。
- 绑定收集按源码顺序进行：后绑覆盖先绑，重绑为非执行值时清除绑定
  （``ev = print`` 之后 ``ev(...)`` 不再是动态执行；``def eval(): ...``
  定义同名函数后同文件内的 ``eval(...)`` 调用的是本地函数，不报）。
  ``for`` / ``with`` / 海象目标：可迭代对象 / 上下文表达式是元组 /
  列表字面量时逐项对齐绑定，否则清空目标内名字（ADR-497 同款；
  ``for`` 目标按 ADR-498 同款 ``_bind_for_target``：元组目标取首个
  元素逐项绑定）。基名本身被重绑时清掉该基的全部属性 / 下标绑定；
  属性 / 下标被重绑为非执行值时只清该键；下标键非常量时清掉该基的
  全部下标绑定（ADR-498 同款）。
- 与三形态无关的调用不管：``dialog.exec()``（Qt 对话框方法）、
  ``re.compile(...)`` / ``obj.compile(...)``（属性基名不是 builtins）、
  ``getattr(obj, \"eval\")``（基名不是 builtins）、
  ``getattr(builtins, \"open\")``（成员名不是三形态）。

登记制（与 ADR-494 的站点白名单同款）：三形态调用点必须逐个登记在
``DYNAMIC_EXEC_ALLOWLIST``（键：仓库根相对路径 + 包围函数限定名 +
调用种类），未登记即违规。今天全仓只有沙箱 runner 的两处调用
（``integration/ott_script_runner.py`` 的 ``run_script`` 内
``compile`` + ``exec``）：那是用户脚本的执行入口，脚本源码先经
``ott_sdk/script_safety.py`` 的 AST 检查（``ott_script_client.py``
调用 ``validate_script_source``），再进独立子进程、受限 globals
执行——不是生产代码的任意动态执行。调用种类按形态编码：裸名 / 别名
还原后是 "eval" | "exec" | "compile"；builtins 属性形是
"builtins.eval" 等；属性绑定形是 "attr:eval" 等；下标绑定 / 未绑定
下标字面量形是 "subscript:eval" 等；getattr 即时调用形是
"getattr-builtins:eval"（经 builtins 解析）或 "getattr-attr:eval"
（经属性绑定解析）；``__builtins__`` 下标形是
"__builtins__['eval']" 等（repr 形式）。

不在口径内（已知局限，见 ADR-501）：
- ``getattr(<基>, <非常量>)``（成员名不可见——既不是字符串字面量
  也不是已记录的字符串常量）、经其他模块属性取得的执行函数
  （``mod.holder.ev``）、嵌套属性基（``self.obj.ev``）、跨基名
  （``self.ev`` 的绑定不用在 ``h.ev`` 上，名字口径的既定近似）、
  ``getattr`` 外层调用的目标不是名字（``getattr(f(), "g")(builtins,
  "eval") (...)`` 的三重嵌套目标形）。
- ``tests/`` 与 ``tools/`` 不在门禁内（ADR-491 同款口径）；QML 侧
  的 ``eval`` 不在门禁内，仍靠 ``ui_probe`` 静态规则。
"""

from __future__ import annotations

import argparse
import ast
import sys
from dataclasses import dataclass, field
from pathlib import Path

DANGEROUS: frozenset[str] = frozenset({"eval", "exec", "compile"})

# 登记制白名单：键 =（仓库根相对路径，包围函数限定名，调用种类）。
# 调用种类：裸名 / 别名还原后是 "eval" | "exec" | "compile"；
# builtins 属性形是 "builtins.eval" 等；属性绑定形是 "attr:eval" 等；
# 下标绑定 / 未绑定下标字面量形是 "subscript:eval" 等；getattr 即时
# 调用形是 "getattr-builtins:eval"（经 builtins 解析）或
# "getattr-attr:eval"（经属性绑定解析）；__builtins__ 下标形是
# "__builtins__['eval']" 等（repr 形式）。
DYNAMIC_EXEC_ALLOWLIST: dict[tuple[str, str, str], str] = {
    (
        "src/backend/integration/ott_script_runner.py",
        "run_script",
        "compile",
    ): "OTT 脚本执行入口：编译用户脚本源码（先经 script_safety AST 检查，见 ADR-034）",
    (
        "src/backend/integration/ott_script_runner.py",
        "run_script",
        "exec",
    ): "OTT 脚本执行入口：执行已编译脚本（受限 globals + 独立子进程，见 ADR-034）",
}

BACKEND_ROOT = Path("src") / "backend"


@dataclass(frozen=True)
class Violation:
    """一条动态执行面违规。"""

    file: str
    line: int
    message: str

    def __str__(self) -> str:
        return f"{self.file}:{self.line}: {self.message}"


@dataclass
class _Bindings:
    """绑定收集结果（全文件单趟源码顺序，后绑覆盖先绑）。

    exec_names：名字 -> 其解析到的危险种类（"eval" / "exec" /
    "compile"）；三 builtin 原名默认在表内，同名重绑为非执行值时清除。
    builtins_names：解析到 builtins 模块的名字（默认 "builtins" 与
    "__builtins__"，含 import 别名）。
    getattr_names：解析到 builtin getattr 的名字（默认 "getattr"，含
    别名）。
    attr_bindings：（基名，属性名）-> 解析到的值（危险种类 /
    "builtins" / "getattr"，ADR-500，ADR-498 同款）。
    sub_bindings：（基名，常量键）-> 解析到的值（同上，ADR-500）。
    const_strings：名字 -> 简单赋值绑定的字符串常量值（ADR-501：
    ``k = "eval"`` 后 ``d[k]`` / ``getattr(builtins, k)`` 按 "eval"
    判定；重绑为非常量或别的字符串时清除）。
    """

    exec_names: dict[str, str] = field(
        default_factory=lambda: {name: name for name in DANGEROUS}
    )
    builtins_names: set[str] = field(
        default_factory=lambda: {"builtins", "__builtins__"}
    )
    getattr_names: set[str] = field(default_factory=lambda: {"getattr"})
    attr_bindings: dict[tuple[str, str], str] = field(default_factory=dict)
    sub_bindings: dict[tuple[str, str], str] = field(default_factory=dict)
    const_strings: dict[str, str] = field(default_factory=dict)


def _resolve_const_key(node: ast.AST, bindings: _Bindings) -> str | None:
    """下标键 / getattr 成员名表达式解析为字符串常量值。

    字符串字面量直接取值；名字在 ``const_strings`` 表内时取其记录值
    （ADR-501）；其余返回 None（成员名 / 键不可见）。
    """
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Name):
        return bindings.const_strings.get(node.id)
    return None


def _is_builtins_name(node: ast.AST, bindings: _Bindings) -> bool:
    return isinstance(node, ast.Name) and node.id in bindings.builtins_names


def _resolve_value(node: ast.AST, bindings: _Bindings) -> str | None:
    """把右值表达式解析为 "eval" / "exec" / "compile" / "builtins" /
    "getattr"，其余返回 None。"""
    if isinstance(node, ast.Name):
        if node.id in bindings.exec_names:
            return bindings.exec_names[node.id]
        if node.id in bindings.builtins_names:
            return "builtins"
        if node.id in bindings.getattr_names:
            return "getattr"
        return None
    if isinstance(node, ast.Attribute):
        if isinstance(node.value, ast.Name):
            hit = bindings.attr_bindings.get((node.value.id, node.attr))
            if hit is not None:
                return hit
        if _is_builtins_name(node.value, bindings):
            if node.attr in DANGEROUS:
                return node.attr
            if node.attr == "getattr":
                return "getattr"
        return None
    if isinstance(node, ast.Subscript):
        if isinstance(node.value, ast.Name):
            key = _resolve_const_key(node.slice, bindings)
            if key is not None:
                hit = bindings.sub_bindings.get((node.value.id, key))
                if hit is not None:
                    return hit
                if node.value.id == "__builtins__" and key in DANGEROUS:
                    return str(key)
        return None
    if isinstance(node, ast.Call):
        # getattr(builtins, "<危险名>") 的返回值就是该危险可调用对象；
        # getattr(self, "<属性绑定名>") 同款（ADR-500）。
        resolved = _resolve_getattr_call(node, bindings)
        if resolved is None:
            return None
        return resolved[0]
    return None


def _is_getattr_expr(func: ast.AST, bindings: _Bindings) -> bool:
    """调用的 func 是否为 ``getattr``（原名 / 别名 / 属性形 / 下标形）。

    覆盖裸 ``getattr``、``from builtins import getattr as g`` /
    ``g = getattr`` / ``g = builtins.getattr`` 后的别名 ``g``、
    ``builtins.getattr`` / ``b.getattr``（``b`` 为 builtins 模块别名）
    属性形，以及属性 / 下标绑定形态（ADR-500）：``self.g = getattr``
    后 ``self.g(…)``、``d["g"] = getattr`` 后 ``d["g"](…)`` 同样认；
    func 本身是一次返回 getattr 的 getattr 调用时（双重嵌套，
    ADR-501：``getattr(self, "g")`` / ``getattr(builtins,
    "getattr")``）同样认——每层剥掉一层 Call，AST 严格变小，
    递归必终止。
    """
    if isinstance(func, ast.Name):
        return func.id in bindings.getattr_names
    if isinstance(func, ast.Attribute):
        if _is_builtins_name(func.value, bindings) and func.attr == "getattr":
            return True
        if isinstance(func.value, ast.Name):
            return bindings.attr_bindings.get((func.value.id, func.attr)) == "getattr"
        return False
    if isinstance(func, ast.Subscript):
        if isinstance(func.value, ast.Name):
            key = _resolve_const_key(func.slice, bindings)
            if key is not None:
                return bindings.sub_bindings.get((func.value.id, key)) == "getattr"
        return False
    if isinstance(func, ast.Call):
        resolved = _resolve_getattr_call(func, bindings)
        return resolved is not None and resolved[0] == "getattr"
    return False


def _resolve_getattr_call(
    node: ast.Call, bindings: _Bindings
) -> tuple[str, str] | None:
    """``getattr(<基>, \"<成员>\")`` -> （危险种类 / "getattr"，解析路径）。

    解析路径 "builtins"：基是 builtins 模块名、成员是危险名字面量
    （或 "getattr" 本身）；"attr"：成员名是属性绑定名（``self.ev``
    绑定为危险函数 / ``self.g`` 绑定为 getattr，ADR-500）。成员名
    是字符串字面量或已记录的字符串常量名时解析（ADR-501：``k =
    "eval"`` 后 ``getattr(builtins, k)`` 按 "eval" 判定）；成员名
    非常量、基不是名字、两者皆不命中时返回 None。
    """
    if not _is_getattr_expr(node.func, bindings):
        return None
    if len(node.args) < 2:
        return None
    target, member = node.args[0], node.args[1]
    if not isinstance(target, ast.Name):
        return None
    member_value = _resolve_const_key(member, bindings)
    if member_value is None:
        return None
    hit = bindings.attr_bindings.get((target.id, member_value))
    if hit is not None:
        if hit in DANGEROUS:
            return (hit, "attr")
        if hit == "getattr":
            return ("getattr", "attr")
        return None
    if not _is_builtins_name(target, bindings):
        return None
    if member_value in DANGEROUS:
        return (str(member_value), "builtins")
    if member_value == "getattr":
        return ("getattr", "builtins")
    return None


class _DynamicExecAliasCollector(ast.NodeVisitor):
    """收集名字 / 属性 / 下标 -> 危险种类 / builtins / getattr 的绑定。

    名字绑定（单名目标 + 解包 / for / with / 海象）与属性绑定
    （（基名，属性名），ADR-500）/ 下标绑定（（基名，常量键），ADR-500）
    走同一趟源码顺序遍历，后绑覆盖先绑，重绑为非执行值时清除绑定；
    基名本身被重绑时清掉该基的全部属性 / 下标绑定。
    """

    def __init__(self) -> None:
        self.bindings = _Bindings()

    # -- 绑定目标 ----------------------------------------------------

    def _drop_base_bindings(self, name: str) -> None:
        """清掉以 ``name`` 为基的全部属性 / 下标绑定（基名本身被重绑）。"""
        for key in [k for k in self.bindings.attr_bindings if k[0] == name]:
            del self.bindings.attr_bindings[key]
        for key in [k for k in self.bindings.sub_bindings if k[0] == name]:
            del self.bindings.sub_bindings[key]

    def _drop_sub_bindings(self, name: str) -> None:
        """清掉以 ``name`` 为基的全部下标绑定（下标键非常量，键不可见）。"""
        for key in [k for k in self.bindings.sub_bindings if k[0] == name]:
            del self.bindings.sub_bindings[key]

    def _bind_name(self, name: str, value: ast.AST | None) -> None:
        resolved = _resolve_value(value, self.bindings) if value is not None else None
        # 字符串常量传播（ADR-501）：简单赋值字符串字面量时记录，
        # 其余右值（非字符串常量 / 不可解析）清除该名字的常量记录。
        if isinstance(value, ast.Constant) and isinstance(value.value, str):
            self.bindings.const_strings[name] = value.value
        else:
            self.bindings.const_strings.pop(name, None)
        if resolved in DANGEROUS:
            self.bindings.exec_names[name] = resolved
        else:
            self.bindings.exec_names.pop(name, None)
        if resolved == "builtins":
            self.bindings.builtins_names.add(name)
        elif name in self.bindings.builtins_names and name not in (
            "builtins",
            "__builtins__",
        ):
            # builtins 别名被重绑为别的值：该名字不再指 builtins 模块。
            self.bindings.builtins_names.discard(name)
        if resolved == "getattr":
            self.bindings.getattr_names.add(name)
        elif name in self.bindings.getattr_names and name != "getattr":
            self.bindings.getattr_names.discard(name)
        # 基名本身被重绑：旧对象上的属性 / 下标绑定全部失效。
        self._drop_base_bindings(name)

    def _clear_name(self, name: str) -> None:
        self.bindings.exec_names.pop(name, None)
        self.bindings.const_strings.pop(name, None)
        if name not in ("builtins", "__builtins__"):
            self.bindings.builtins_names.discard(name)
        if name != "getattr":
            self.bindings.getattr_names.discard(name)
        self._drop_base_bindings(name)

    def _bind_attribute_target(self, target: ast.Attribute, value: ast.AST) -> None:
        """属性目标 ``<基名>.<属性> = <右值>`` 的绑定（ADR-500，ADR-498 同款）。

        基须是单名（``self`` / ``holder``）；嵌套属性基
        （``self.obj.ev``）不在口径内。右值可还原为危险种类 /
        builtins / getattr 时登记（基名，属性名），否则只清该键。
        """
        if not isinstance(target.value, ast.Name):
            return
        key = (target.value.id, target.attr)
        resolved = _resolve_value(value, self.bindings)
        if resolved is not None:
            self.bindings.attr_bindings[key] = resolved
        else:
            self.bindings.attr_bindings.pop(key, None)

    def _bind_subscript_target(self, target: ast.Subscript, value: ast.AST) -> None:
        """下标目标 ``<基名>[\"<键>\"] = <右值>`` 的绑定（ADR-500，ADR-498 同款）。

        基须是单名、键须是字符串常量（或已记录的字符串常量名，
        ADR-501：``k = "ev"`` 后 ``d[k] = eval`` 按 ``d["ev"]`` 登记）；
        键非常量且不可解析时该基的下标绑定全部失效（键不可见，沿用
        重绑清除口径）。右值可还原为危险种类 / builtins / getattr
        时登记（基名，键），否则只清该键。
        """
        if not isinstance(target.value, ast.Name):
            return
        key = _resolve_const_key(target.slice, self.bindings)
        if key is None:
            self._drop_sub_bindings(target.value.id)
            return
        key = (target.value.id, key)
        resolved = _resolve_value(value, self.bindings)
        if resolved is not None:
            self.bindings.sub_bindings[key] = resolved
        else:
            self.bindings.sub_bindings.pop(key, None)

    def _bind_target(self, target: ast.AST, value: ast.AST | None) -> None:
        if isinstance(target, ast.Name):
            self._bind_name(target.id, value)
        elif isinstance(target, ast.Attribute):
            self._bind_attribute_target(target, value)
        elif isinstance(target, ast.Subscript):
            self._bind_subscript_target(target, value)
        elif isinstance(target, (ast.Tuple, ast.List)):
            # 解包：右值是元组 / 列表字面量时逐项对齐，否则清空。
            if isinstance(value, (ast.Tuple, ast.List)) and len(value.elts) == len(
                target.elts
            ):
                for elt_target, elt_value in zip(target.elts, value.elts):
                    self._bind_target(elt_target, elt_value)
            else:
                for elt_target in target.elts:
                    self._bind_target(elt_target, None)
        elif isinstance(target, ast.Starred):
            self._bind_target(target.value, None)
        # 其余目标形态：不在口径内。

    def _clear_target(self, target: ast.AST) -> None:
        if isinstance(target, ast.Name):
            self._clear_name(target.id)
        elif isinstance(target, ast.Attribute):
            if isinstance(target.value, ast.Name):
                self.bindings.attr_bindings.pop((target.value.id, target.attr), None)
        elif isinstance(target, ast.Subscript):
            if isinstance(target.value, ast.Name):
                key = _resolve_const_key(target.slice, self.bindings)
                if key is not None:
                    self.bindings.sub_bindings.pop((target.value.id, key), None)
                else:
                    self._drop_sub_bindings(target.value.id)
        elif isinstance(target, (ast.Tuple, ast.List)):
            for elt in target.elts:
                self._clear_target(elt)
        elif isinstance(target, ast.Starred):
            self._clear_target(target.value)

    # -- 访客 --------------------------------------------------------

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            bound = alias.asname or alias.name.split(".")[0]
            if alias.name == "builtins":
                self._clear_name(bound)
                self.bindings.builtins_names.add(bound)
            else:
                # import x as eval：名字被重绑为模块，不再是 builtin。
                self._clear_name(bound)
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        if node.module == "builtins":
            for alias in node.names:
                bound = alias.asname or alias.name
                # 先清旧绑定（别名可能复用曾绑危险函数 / builtins 的名字），
                # 再按本次导入建新绑定。
                self._clear_name(bound)
                if alias.name in DANGEROUS:
                    self.bindings.exec_names[bound] = alias.name
                elif alias.name == "getattr":
                    self.bindings.getattr_names.add(bound)
        else:
            for alias in node.names:
                bound = alias.asname or alias.name
                if bound in DANGEROUS or bound in self.bindings.getattr_names:
                    self._clear_name(bound)
        self.generic_visit(node)

    def visit_Assign(self, node: ast.Assign) -> None:
        for target in node.targets:
            self._bind_target(target, node.value)
        self.generic_visit(node)

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        self._bind_target(node.target, node.value)
        self.generic_visit(node)

    def _bind_for_target(self, target: ast.AST, iter_node: ast.AST) -> None:
        """``for <目标> in <可迭代对象>`` 的绑定（ADR-500，ADR-498 同款）。

        可迭代对象是元组 / 列表字面量时按位置绑定：单名 / 属性 /
        下标目标只认单元素可迭代对象（元素即一次迭代值）；元组 /
        列表目标在每个元素都是等长元组 / 列表字面量时按首个元素逐项
        绑定（复用 ``_bind_target`` 的解包规则）；其余形态清空目标
        内全部名字（元素不可见，沿用重绑清除口径）。
        """
        if (
            isinstance(target, (ast.Name, ast.Attribute, ast.Subscript))
            and isinstance(iter_node, (ast.Tuple, ast.List))
            and len(iter_node.elts) == 1
        ):
            self._bind_target(target, iter_node.elts[0])
        elif (
            isinstance(target, (ast.Tuple, ast.List))
            and isinstance(iter_node, (ast.Tuple, ast.List))
            and iter_node.elts
            and all(
                isinstance(elt, (ast.Tuple, ast.List))
                and len(elt.elts) == len(target.elts)
                for elt in iter_node.elts
            )
        ):
            self._bind_target(target, iter_node.elts[0])
        else:
            self._clear_target(target)

    def visit_For(self, node: ast.For) -> None:
        self._bind_for_target(node.target, node.iter)
        self.generic_visit(node)

    def visit_AsyncFor(self, node: ast.AsyncFor) -> None:
        self.visit_For(node)

    def visit_With(self, node: ast.With) -> None:
        for item in node.items:
            if item.optional_vars is not None:
                self._bind_target(item.optional_vars, item.context_expr)
        self.generic_visit(node)

    def visit_AsyncWith(self, node: ast.AsyncWith) -> None:
        self.visit_With(node)

    def visit_NamedExpr(self, node: ast.NamedExpr) -> None:
        self._bind_target(node.target, node.value)
        self.generic_visit(node)

    def visit_FunctionDef(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        # 同名函数定义遮蔽 builtin：之后同文件内的调用不再是 builtin。
        self._clear_name(node.name)
        self.generic_visit(node)

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self._clear_name(node.name)
        self.generic_visit(node)

    def visit_Delete(self, node: ast.Delete) -> None:
        for target in node.targets:
            self._clear_target(target)
        self.generic_visit(node)


def _collect_bindings(tree: ast.AST) -> _Bindings:
    collector = _DynamicExecAliasCollector()
    collector.visit(tree)
    return collector.bindings


def _arg_names(arguments: ast.arguments) -> set[str]:
    """``ast.arguments`` 里的全部参数名（位置 / kwonly / *args / **kwargs）。"""
    names = {
        arg.arg
        for arg in list(arguments.posonlyargs)
        + list(arguments.args)
        + list(arguments.kwonlyargs)
    }
    if arguments.vararg is not None:
        names.add(arguments.vararg.arg)
    if arguments.kwarg is not None:
        names.add(arguments.kwarg.arg)
    return names


def _comprehension_target_names(target: ast.AST) -> set[str]:
    """推导式目标里的全部绑定名（单名 / 元组 / 列表 / 星号目标）。"""
    if isinstance(target, ast.Name):
        return {target.id}
    if isinstance(target, (ast.Tuple, ast.List)):
        names: set[str] = set()
        for elt in target.elts:
            names |= _comprehension_target_names(elt)
        return names
    if isinstance(target, ast.Starred):
        return _comprehension_target_names(target.value)
    return set()


class _DynamicExecVisitor(ast.NodeVisitor):
    """扫描调用点：三形态执行调用未登记即违规。"""

    def __init__(self, rel: str, bindings: _Bindings) -> None:
        self.rel = rel
        self.bindings = bindings
        self.scope: list[str] = []
        self._shadows: list[set[str]] = []
        self.violations: list[Violation] = []

    def _is_shadowed(self, name: str) -> bool:
        """名字是否被某层 Lambda / 函数定义的参数遮蔽（ADR-500）。

        只作用于裸名调用：参数在各自作用域内遮蔽同名 builtin。
        属性 / 下标绑定不走这条——方法内 ``self.ev(...)`` 的基名
        ``self`` 本身就是参数，遮蔽若作用于属性基会使该形态整体
        失效（ADR-495 同款近似口径，见模块 docstring）。
        """
        return any(name in shadow for shadow in self._shadows)

    def _visit_scoped(
        self, node: ast.AST, name: str, shadow_names: set[str] | None = None
    ) -> None:
        self.scope.append(name)
        if shadow_names:
            self._shadows.append(shadow_names)
        self.generic_visit(node)
        if shadow_names:
            self._shadows.pop()
        self.scope.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._visit_scoped(node, node.name, _arg_names(node.args))

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._visit_scoped(node, node.name, _arg_names(node.args))

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self._visit_scoped(node, node.name)

    def visit_Lambda(self, node: ast.Lambda) -> None:
        self._shadows.append(_arg_names(node.args))
        self.generic_visit(node)
        self._shadows.pop()

    def _visit_comprehension(self, node: ast.AST, body_nodes: list[ast.AST]) -> None:
        """推导式访问：目标名在推导式作用域内遮蔽同名 builtin（ADR-501）。

        生成器按源码顺序处理：可迭代对象在外层作用域（+ 已见目标名）
        求值，目标名加入遮蔽后再访条件；元素 / 键 / 值在全部目标名
        遮蔽下访问。只作用于裸名调用（与参数遮蔽同款）；推导式不进
        作用域限定名（``scope`` 不变）。
        """
        pushed = 0
        accumulated: set[str] = set()
        try:
            for gen in node.generators:  # type: ignore[attr-defined]
                self.visit(gen.iter)
                accumulated |= _comprehension_target_names(gen.target)
                self._shadows.append(set(accumulated))
                pushed += 1
                for cond in gen.ifs:
                    self.visit(cond)
            for body in body_nodes:
                self.visit(body)
        finally:
            for _ in range(pushed):
                self._shadows.pop()

    def visit_ListComp(self, node: ast.ListComp) -> None:
        self._visit_comprehension(node, [node.elt])

    def visit_SetComp(self, node: ast.SetComp) -> None:
        self._visit_comprehension(node, [node.elt])

    def visit_DictComp(self, node: ast.DictComp) -> None:
        self._visit_comprehension(node, [node.key, node.value])

    def visit_GeneratorExp(self, node: ast.GeneratorExp) -> None:
        self._visit_comprehension(node, [node.elt])

    def _call_kind(self, node: ast.Call) -> str | None:
        """调用点的危险种类；与执行面无关返回 None。"""
        func = node.func
        if isinstance(func, ast.Name):
            if self._is_shadowed(func.id):
                return None
            return self.bindings.exec_names.get(func.id)
        if isinstance(func, ast.Attribute):
            if isinstance(func.value, ast.Name):
                hit = self.bindings.attr_bindings.get((func.value.id, func.attr))
                if hit is not None:
                    if hit in DANGEROUS:
                        return f"attr:{hit}"
                    return None
            if _is_builtins_name(func.value, self.bindings):
                if func.attr in DANGEROUS:
                    return f"builtins.{func.attr}"
            return None
        if isinstance(func, ast.Subscript):
            # 下标调用形：已绑定的下标名按表还原；__builtins__ 下标形
            # 按原规则；未绑定的下标字面量形（键是危险名）按站点收口。
            # 键是字符串字面量或已记录的字符串常量名时解析（ADR-501）。
            if isinstance(func.value, ast.Name):
                key = _resolve_const_key(func.slice, self.bindings)
                if key is not None:
                    hit = self.bindings.sub_bindings.get((func.value.id, key))
                    if hit is not None:
                        if hit in DANGEROUS:
                            return f"subscript:{hit}"
                        return None
                    if func.value.id == "__builtins__" and key in DANGEROUS:
                        return f"__builtins__[{key!r}]"
                    if key in DANGEROUS:
                        return f"subscript:{key}"
            return None
        if isinstance(func, ast.Call):
            # getattr 即时调用形：经 builtins 解析为
            # "getattr-builtins:<种类>"，经属性绑定解析为
            # "getattr-attr:<种类>"；解析为 getattr 本身的调用
            # （如 getattr(builtins, "getattr")(...)）只是取 getattr，
            # 不是执行调用。
            resolved = _resolve_getattr_call(func, self.bindings)
            if resolved is None:
                return None
            kind, form = resolved
            if kind == "getattr":
                return None
            if form == "attr":
                return f"getattr-attr:{kind}"
            return f"getattr-builtins:{kind}"
        return None

    def visit_Call(self, node: ast.Call) -> None:
        kind = self._call_kind(node)
        if kind is not None:
            qualname = ".".join(self.scope)
            if (self.rel, qualname, kind) not in DYNAMIC_EXEC_ALLOWLIST:
                self.violations.append(
                    Violation(
                        file=self.rel,
                        line=node.lineno,
                        message=(
                            f"动态执行调用 {kind}（{qualname or '<模块级>'}）："
                            "生产代码禁止 eval/exec/compile；如确需执行用户"
                            "脚本，登记 DYNAMIC_EXEC_ALLOWLIST 并说明理由"
                            "（ADR-501）"
                        ),
                    )
                )
        self.generic_visit(node)


def check_file(file: Path, repo_root: Path) -> list[Violation]:
    """检查单个文件，返回违规列表。"""
    rel = file.relative_to(repo_root).as_posix()
    try:
        tree = ast.parse(file.read_text(encoding="utf-8"))
    except (OSError, SyntaxError):
        return []
    bindings = _collect_bindings(tree)
    visitor = _DynamicExecVisitor(rel, bindings)
    visitor.visit(tree)
    return visitor.violations


def check_tree(repo_root: Path) -> list[Violation]:
    """扫描整仓 src/backend + 仓根 main.py，返回全部违规。"""
    backend_root = repo_root / BACKEND_ROOT
    violations: list[Violation] = []
    files: list[Path] = (
        sorted(backend_root.rglob("*.py")) if backend_root.is_dir() else []
    )
    entry = repo_root / "main.py"
    if entry.exists():
        files.append(entry)
    for file in files:
        if "__pycache__" in file.parts:
            continue
        violations.extend(check_file(file, repo_root))
    return violations


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="检查 src/backend 动态执行面规则（ADR-501）。"
    )
    parser.add_argument("--root", default=".", help="仓库根目录（默认当前目录）")
    args = parser.parse_args(argv)
    repo_root = Path(args.root).resolve()
    violations = check_tree(repo_root)
    for violation in violations:
        print(violation)
    if violations:
        print(f"动态执行面违规 {len(violations)} 条（ADR-501）")
        return 1
    print("动态执行面规则通过（ADR-501）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
