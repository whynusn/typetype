"""生产代码动态执行面静态门禁（ADR-499）。

对 ``src/backend`` + 仓根 ``main.py`` 做 AST 静态扫描，断言生产代码里
不存在未登记的动态代码执行调用——``eval`` / ``exec`` / ``compile``
三形态（裸名、``builtins`` 属性形、别名还原、``getattr(builtins,
\"eval\" | \"exec\" | \"compile\")`` 即时调用形、``__builtins__``
下标 / 属性形）。只判定“执行调用”，不判定“取得引用”：``x = eval``
（不调用）、``ev = builtins.exec``（只绑定）不管，调用时才报。

用法：
  python3 scripts/check_dynamic_exec.py [--root DIR]

退出码：0 = 无违规；1 = 有违规（逐条打印 ``文件:行: 动态执行调用``）。
``tests/test_adr499_dynamic_exec_gate.py`` 以合成小树单测本规则，
并对真实 ``src/backend`` 树跑一次全量断言。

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
- 绑定收集按源码顺序进行：后绑覆盖先绑，重绑为非执行值时清除绑定
  （``ev = print`` 之后 ``ev(...)`` 不再是动态执行；``def eval(): ...``
  定义同名函数后同文件内的 ``eval(...)`` 调用的是本地函数，不报）。
  ``for`` / ``with`` / 海象目标：可迭代对象 / 上下文表达式是元组 /
  列表字面量时逐项对齐绑定，否则清空目标内名字（ADR-497 同款）。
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
执行——不是生产代码的任意动态执行。

不在口径内（已知局限，见 ADR-499）：
- 属性 / 下标目标绑定（``self.ev = eval`` 后 ``self.ev(...)``）：
  沿用 ADR-498 之前的名字绑定口径，不建属性 / 下标表。
- ``getattr(<基>, <非常量>)(...)``、``getattr`` 经属性取得
  （``self.g(builtins, \"eval\")``）、经其他模块属性取得的执行函数
  （``mod.holder.ev``）。
- Lambda 参数遮蔽（``lambda eval: eval(...)``）：收集是全文件单趟，
  不区分同名局部变量（ADR-495 同款近似口径）。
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
# builtins 属性形是 "builtins.eval" 等；getattr 即时调用形是
# "getattr-builtins:eval" 等；__builtins__ 下标形是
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
    """

    exec_names: dict[str, str] = field(
        default_factory=lambda: {name: name for name in DANGEROUS}
    )
    builtins_names: set[str] = field(
        default_factory=lambda: {"builtins", "__builtins__"}
    )
    getattr_names: set[str] = field(default_factory=lambda: {"getattr"})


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
        if _is_builtins_name(node.value, bindings):
            if node.attr in DANGEROUS:
                return node.attr
            if node.attr == "getattr":
                return "getattr"
        return None
    if isinstance(node, ast.Call):
        # getattr(builtins, "<危险名>") 的返回值就是该危险可调用对象。
        return _resolve_getattr_call(node, bindings)
    return None


def _resolve_getattr_call(node: ast.Call, bindings: _Bindings) -> str | None:
    """``getattr(<builtins>, \"<危险名>\")`` -> 危险种类；其余 None。"""
    func = node.func
    if isinstance(func, ast.Name):
        if func.id not in bindings.getattr_names:
            return None
    elif isinstance(func, ast.Attribute):
        if not (_is_builtins_name(func.value, bindings) and func.attr == "getattr"):
            return None
    else:
        return None
    if len(node.args) < 2:
        return None
    if not _is_builtins_name(node.args[0], bindings):
        return None
    member = node.args[1]
    if isinstance(member, ast.Constant) and member.value in DANGEROUS:
        return str(member.value)
    return None


class _DynamicExecAliasCollector(ast.NodeVisitor):
    """收集名字 -> 危险种类 / builtins / getattr 的绑定（单名目标）。"""

    def __init__(self) -> None:
        self.bindings = _Bindings()

    # -- 绑定目标 ----------------------------------------------------

    def _bind_name(self, name: str, value: ast.AST | None) -> None:
        resolved = _resolve_value(value, self.bindings) if value is not None else None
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

    def _clear_name(self, name: str) -> None:
        self.bindings.exec_names.pop(name, None)
        if name not in ("builtins", "__builtins__"):
            self.bindings.builtins_names.discard(name)
        if name != "getattr":
            self.bindings.getattr_names.discard(name)

    def _bind_target(self, target: ast.AST, value: ast.AST | None) -> None:
        if isinstance(target, ast.Name):
            self._bind_name(target.id, value)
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
        # 属性 / 下标目标不在口径内（ADR-499 已知局限）：不建表、不清除。

    def _clear_target(self, target: ast.AST) -> None:
        if isinstance(target, ast.Name):
            self._clear_name(target.id)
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

    def visit_For(self, node: ast.For) -> None:
        if isinstance(node.iter, (ast.Tuple, ast.List)):
            if len(node.iter.elts) == 1 and isinstance(node.target, ast.Name):
                self._bind_name(node.target.id, node.iter.elts[0])
            else:
                self._bind_target(node.target, node.iter)
        else:
            self._clear_target(node.target)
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


class _DynamicExecVisitor(ast.NodeVisitor):
    """扫描调用点：三形态执行调用未登记即违规。"""

    def __init__(self, rel: str, bindings: _Bindings) -> None:
        self.rel = rel
        self.bindings = bindings
        self.scope: list[str] = []
        self.violations: list[Violation] = []

    def _visit_scoped(self, node: ast.AST, name: str) -> None:
        self.scope.append(name)
        self.generic_visit(node)
        self.scope.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._visit_scoped(node, node.name)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._visit_scoped(node, node.name)

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self._visit_scoped(node, node.name)

    def _call_kind(self, node: ast.Call) -> str | None:
        """调用点的危险种类；与执行面无关返回 None。"""
        func = node.func
        if isinstance(func, ast.Name):
            return self.bindings.exec_names.get(func.id)
        if isinstance(func, ast.Attribute):
            if _is_builtins_name(func.value, self.bindings):
                if func.attr in DANGEROUS:
                    return f"builtins.{func.attr}"
            return None
        if isinstance(func, ast.Subscript):
            # __builtins__["eval"](...)：下标键须是字符串字面量。
            if (
                isinstance(func.value, ast.Name)
                and func.value.id == "__builtins__"
                and isinstance(func.slice, ast.Constant)
                and func.slice.value in DANGEROUS
            ):
                return f"__builtins__[{func.slice.value!r}]"
            return None
        if isinstance(func, ast.Call):
            # getattr(builtins, "<危险名>")(...) 即时调用形。
            kind = _resolve_getattr_call(func, self.bindings)
            if kind is not None:
                return f"getattr-builtins:{kind}"
            return None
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
                            "（ADR-499）"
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
        description="检查 src/backend 动态执行面规则（ADR-499）。"
    )
    parser.add_argument("--root", default=".", help="仓库根目录（默认当前目录）")
    args = parser.parse_args(argv)
    repo_root = Path(args.root).resolve()
    violations = check_tree(repo_root)
    for violation in violations:
        print(violation)
    if violations:
        print(f"动态执行面违规 {len(violations)} 条（ADR-499）")
        return 1
    print("动态执行面规则通过（ADR-499）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
