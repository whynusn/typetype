"""架构分层规则检查（ADR-491）。

对 ``src/backend`` 做 AST 静态扫描，断言 ADR-478–490 逐轮收口的分层
不变量；``TYPE_CHECKING`` 导入同样计入（ADR-487/488/489 都是先清
TYPE_CHECKING 直引再落 Port 的，类型期直引一样是耦合）。

用法：
  python3 scripts/check_layering.py [--root DIR]

退出码：0 = 无违规；1 = 有违规（逐条打印 ``文件:行: 源层 -> 目标层``）。
``tests/test_adr491_layering_conformance.py`` 以合成小树单测本规则，
并对真实 ``src/backend`` 树跑一次全量断言。

规则（以实测现状为准，不是凭空立的）：
- 层 = ``src/backend`` 下顶层目录；另有 ``entry``（仓根 ``main.py``）。
- 叶子模块（纯数据/纯异常/纯路径，无 I/O，可被任何层导入，
  ``ott_sdk`` 除外——纯核心连叶子也不得导入）：
  ``config.runtime_config``、``config.app_paths``、
  ``config.text_source_config``、``infrastructure.network_errors``、
  ``version``，以及整个 ``models``、``utils`` 层。
- ``config/container.py`` 是唯一组合根，可导入任何层；反过来，
  ``config.container`` 与 ``config.font_setup`` 只允许被 ``main.py``
  导入。``config`` 层其余文件（runtime_config 等叶子）只可导入
  ``config`` 自身、``models``、``utils``、``ott_sdk``。
- ``ott_sdk`` 是零依赖纯核心：不得导入任何 backend 层。
- 各层允许的目标层（不含自身与叶子）：
    domain:         models / ports / utils
    application:    domain / ports / ott_sdk
    ports:          ott_sdk
    presentation:   application / domain / ports / workers / ott_sdk
    workers:        application / domain
    integration:    ports / security / infrastructure / ott_sdk
    infrastructure: （无）
    security:       （无）
  其中 ``models`` / ``utils`` / 叶子模块对所有层开放，故不在上表重复列出。
  ``ott_sdk`` 是零依赖纯核心：application / ports / presentation /
  integration / config 以“纯函数 + 调用方注入 I/O”的方式使用它
  （如 ``registry_index_to_dict`` 配注入的 ``fetch_json``），
  domain / workers / infrastructure / security 今天不用它，门禁也不放行。
- 动态导入同样计入（ADR-492）：``importlib.import_module("...")`` /
  ``__import__("...")`` 首参为字符串字面量时，按字面量指向的模块走
  与静态导入同一条判定；相对字面量（``"..integration.x"``）按调用方
  所在包解析。变量名参数不拦截——沙箱 runner 的受限
  ``__import__(name, ...)``（``integration/ott_script_runner.py``）
  只接受变量名、只放行白名单模块，那是用户脚本的执行入口，不是
  backend 层间直引；``importlib.metadata.version(...)`` 等非导入
  调用也不在规则内。
- 非字面量动态导入站点白名单（ADR-494）：首参不是字符串字面量的
  动态导入调用（``import_module(name)`` / ``__import__(name)`` /
  任意 ``*.​__import__(name)``），目标模块静态不可见——此类调用点
  必须逐个登记在 ``DYNAMIC_IMPORT_ALLOWLIST``（键：仓库根相对路径
  + 包围函数限定名），未登记即违规。今天全仓只有沙箱 runner 的两处
  受限 ``__import__``（都只放行 ``ALLOWED_MODULES`` 白名单的标准库 /
  第三方模块，不可能指向 backend 层）。字面量调用点不计入本站点
  检查（目标可见，走边规则判定）。
- 别名动态导入（ADR-495）：``from importlib import import_module as
  im`` / ``import importlib as il`` / ``import builtins as b`` /
  ``from builtins import __import__ as bi`` 等别名写法，按别名还原后
  与原名同一规则判定（字面量走边规则、非字面量走站点白名单）；未解
  析的属性形（``foo.import_module(...)``，``foo`` 不是 importlib /
  builtins 及其别名）目标不可判定，字面量也不豁免，一律按站点收口
  （必须登记，未登记即违规）。三者合起来是动态导入的三分法：可判定
  字面量 → 边规则；其余一切动态导入形态 → 站点白名单；与两者无关
  的调用 → 不管。运行时门禁不受别名影响（见 ADR-493：任何形态的动
  态导入在目标首次导入时都走 ``find_spec``），本轮只改静态门禁。
- 赋值别名与 getattr 形态（ADR-496）：``im = importlib.import_module``
  / ``im = builtins.__import__`` / 链式 ``im2 = im`` /
  ``im = il.import_module`` / ``im = getattr(importlib,
  "import_module")`` 等赋值绑定，与导入别名同一规则判定——收集按
  源码顺序进行，后绑覆盖先绑，重绑为非导入值时清除绑定（``im =
  lambda s: None`` 之后 ``im("...")`` 不再是动态导入）；
  ``getattr(importlib, "import_module")("...")`` 直接调用形态同样
  计入（可判定字面量走边规则、其余走站点白名单）；``getattr(foo,
  "import_module")``（``foo`` 未解析）与 ``getattr(importlib, name)``
  （成员名非常量）一律按站点收口；``getattr(importlib, "metadata")``
  等成员名是字面量但不是导入函数的，不管。三分法口径不变，只是
  “可判定”的范围扩到赋值绑定与 getattr 形态。运行时门禁同样不受
  影响（三种新形态在目标首次导入时都走 ``find_spec``，ADR-496 以
  子进程测试锁死）。
- 运行时门禁同样计入（ADR-493）：``scripts/layering_runtime_guard.py``
  以 ``sys.meta_path`` 首位的守卫 finder 在测试会话里拦截运行时导入
  （``import`` 语句 / ``__import__`` / ``importlib.import_module``
  三形态在目标首次导入时都会走 ``find_spec``）；判定函数是本模块的
  ``_edge_violation_names``（纯模块名口径，静态扫描与运行时门禁共用
  同一份规则，不各写一份）。运行时检查只在目标模块首次导入时触发
  （已缓存的 ``import`` 语句不走 ``find_spec``），故运行时门禁是静态
  门禁的纵深补充——主攻非字面量动态导入，不替代静态扫描。裸包导入
  （``from ..config import X``，名字由包 ``__init__`` 重导出）是静态
  与运行时唯一分歧：静态判违规、运行时因父包导入不判定而跳过——
  生产代码无此写法，静态门禁是该形态的后盾（ADR-494 以分歧契约测试
  锁死该行为）。
- 门禁同时是 CI 的 ``layering`` job（``.github/workflows/ci.yml``，
  ADR-492）：无依赖、只跑本脚本，push / PR 到 main、develop、
  dev/overhaul 时先于重型测试跑。
"""

from __future__ import annotations

import argparse
import ast
import sys
from dataclasses import dataclass
from pathlib import Path

# 层 -> 允许导入的目标层（不含自身；models/utils/叶子模块对所有层开放）。
ALLOWED: dict[str, frozenset[str]] = {
    "domain": frozenset({"ports"}),
    "application": frozenset({"domain", "ports", "ott_sdk"}),
    "ports": frozenset({"ott_sdk"}),
    "presentation": frozenset({"application", "domain", "ports", "workers", "ott_sdk"}),
    "workers": frozenset({"application", "domain"}),
    "integration": frozenset({"ports", "security", "infrastructure", "ott_sdk"}),
    "infrastructure": frozenset(),
    "security": frozenset(),
    "ott_sdk": frozenset(),
    # config 层分两种身份：container.py 是组合根（见下）；其余文件是叶子。
    "config": frozenset({"ott_sdk"}),
}

# 任何层都可导入的层（纯数据 / 纯工具，无 I/O 方向）。
OPEN_LAYERS = frozenset({"models", "utils"})

# 任何层都可导入的叶子模块（相对 src/backend 的虚模块路径）。
LEAF_MODULES = frozenset(
    {
        "config.runtime_config",
        "config.app_paths",
        "config.text_source_config",
        "infrastructure.network_errors",
        "version",
    }
)

# 只允许被仓根 main.py 导入的模块（组合根与启动期装配）。
ENTRY_ONLY_MODULES = frozenset(
    {
        "config.container",
        "config.font_setup",
    }
)

# 非字面量动态导入站点白名单（ADR-494）。
# 键：（仓库根相对路径，包围函数限定名——含嵌套函数与类，点号连接）；
# 值：登记理由。首参不是字符串字面量的动态导入调用（import_module /
# __import__ / 任意 *.​__import__），目标模块静态不可见，此类调用点
# 必须逐个登记，未登记即违规。改名/移位会使键失效而报违规（有意为之：
# 宁可误报，不可让受限入口悄悄换地方）。
DYNAMIC_IMPORT_ALLOWLIST: dict[tuple[str, str], str] = {
    (
        "src/backend/integration/ott_script_runner.py",
        "_make_safe_import._safe_import",
    ): "沙箱受限 __import__：仅放行 ALLOWED_MODULES 白名单模块，用户脚本执行入口",
    (
        "src/backend/integration/ott_script_runner.py",
        "_import_allowed_module",
    ): "白名单模块预热：同上，只导入 ALLOWED_MODULES 成员",
}

BACKEND_ROOT = Path("src") / "backend"


@dataclass(frozen=True)
class Violation:
    """一条分层违规。"""

    file: str
    line: int
    message: str

    def __str__(self) -> str:
        return f"{self.file}:{self.line}: {self.message}"


def _resolve_module(
    file: Path, backend_root: Path, module: str | None, level: int
) -> str:
    """把 ImportFrom 的 module/level 解析为相对 src/backend 的虚模块路径。"""
    if level == 0:
        return module or ""
    rel = file.relative_to(backend_root)
    parts = list(rel.parts[:-1])
    for _ in range(level - 1):
        if parts:
            parts.pop()
    if module:
        parts.append(module)
    return ".".join(parts)


def _target_layer(module: str) -> str | None:
    """虚模块路径 -> 目标层（非 backend 模块返回 None）。"""
    if module.startswith("src.backend."):
        rest = module[len("src.backend.") :]
        return rest.split(".")[0] if rest else None
    first = module.split(".")[0] if module else ""
    if first in ALLOWED or first in OPEN_LAYERS or first == "version":
        return first
    return None


def _source_layer(file: Path, backend_root: Path, repo_root: Path) -> str | None:
    """文件 -> 源层；仓根 main.py 为 entry；其余非 backend 文件返回 None。"""
    if file == repo_root / "main.py":
        return "entry"
    try:
        rel = file.relative_to(backend_root)
    except ValueError:
        return None
    return rel.parts[0]


def _edge_violation_names(
    src_layer: str,
    src_short: str,
    target: str,
    short: str,
    verb: str,
) -> str | None:
    """一条“源层 -> 目标层”边是否违规（纯模块名口径）；None = 合法边。

    静态扫描（``_edge_violation``）与运行时门禁
    （``scripts/layering_runtime_guard.py`` 的 ``check_import``）共用
    同一份判定，规则只在此处写一份。``src_short`` / ``short`` 均为
    相对 src/backend 的虚模块路径（如 ``config.container`` /
    ``integration.update_checker``）。
    """
    if short in LEAF_MODULES:
        return None  # 叶子模块：任何层可导入
    if short in ENTRY_ONLY_MODULES and src_layer != "entry":
        return f"{src_layer} -> {short}（组合根/启动装配只允许 main.py 导入）"
    if src_layer == "entry":
        return None  # 入口可导入任何层
    if src_layer == "config":
        # container.py 是组合根；其余 config 文件按 config 行规则。
        if src_short != "config.container" and target == "config":
            return None
        if src_short == "config.container":
            return None
    if target == src_layer:
        return None
    if src_layer == "ott_sdk":
        # 纯核心零依赖：连 models/utils 叶子也不得导入。
        return f"ott_sdk -> {target}（纯核心不得{verb} backend 层：{short}）"
    if target in OPEN_LAYERS:
        return None
    if target in ALLOWED.get(src_layer, frozenset()):
        return None
    return f"{src_layer} -> {target}（{verb} {short}）"


def _edge_violation(
    src_layer: str,
    file: Path,
    target: str,
    short: str,
    lineno: int,
    verb: str,
) -> Violation | None:
    """一条“源层 -> 目标层”边是否违规；None = 合法边。

    ``verb`` 说明边的来源（“导入”/“动态导入”），拼进违规信息。
    叶子与组合根/入口的豁免与静态导入同一口径。
    """
    message = _edge_violation_names(
        src_layer, f"{src_layer}.{file.stem}", target, short, verb
    )
    if message is None:
        return None
    return Violation(str(file), lineno, message)


def _resolve_getattr_dynamic(
    node: ast.AST, aliases: dict[str, tuple[str, ...]]
) -> str | None:
    """``getattr(<模块>, "<成员>")`` 表达式 -> 动态导入种类；非该形态返回 None。

    只认裸 ``getattr``（``getattr`` 本身被别名时不在口径内，见 ADR-496
    已知局限）。模块须是 ``importlib`` / ``builtins`` 原名或其一元组
    别名（``il``），成员须是 ``"import_module"`` / ``"__import__"``
    字符串字面量。返回成员名本身（``"import_module"`` /
    ``"__import__"``）。
    """
    if not isinstance(node, ast.Call):
        return None
    if not isinstance(node.func, ast.Name) or node.func.id != "getattr":
        return None
    if len(node.args) < 2:
        return None
    target, member = node.args[0], node.args[1]
    if not isinstance(target, ast.Name):
        return None
    if target.id not in ("importlib", "builtins"):
        resolved = aliases.get(target.id)
        if resolved is None or len(resolved) != 1:
            return None
    if not isinstance(member, ast.Constant) or member.value not in (
        "import_module",
        "__import__",
    ):
        return None
    return member.value


def _resolve_dynamic_expr(
    node: ast.AST, aliases: dict[str, tuple[str, ...]]
) -> tuple[str, ...] | None:
    """表达式 -> 其指代的动态导入绑定；不指代动态导入返回 None。

    覆盖：裸 ``import_module`` / ``__import__``（二元组）；已收集的
    别名（原样返回一元组模块别名或二元组成员别名，如链式赋值
    ``im2 = im``）；``importlib.import_module`` / ``il.import_module``
    等属性形（二元组）；``getattr(importlib, "import_module")``
    调用形（二元组，ADR-496）。返回元组与
    ``_collect_dynamic_import_aliases`` 的绑定格式一致。
    """
    if isinstance(node, ast.Name):
        if node.id == "import_module":
            return ("importlib", "import_module")
        if node.id == "__import__":
            return ("builtins", "__import__")
        return aliases.get(node.id)
    if isinstance(node, ast.Attribute):
        if node.attr not in ("import_module", "__import__"):
            return None
        if not isinstance(node.value, ast.Name):
            return None
        if node.value.id in ("importlib", "builtins"):
            module = "importlib" if node.attr == "import_module" else "builtins"
            return (module, node.attr)
        resolved = aliases.get(node.value.id)
        if resolved is not None and len(resolved) == 1:
            module = "importlib" if node.attr == "import_module" else "builtins"
            return (module, node.attr)
        return None
    if isinstance(node, ast.Call):
        kind = _resolve_getattr_dynamic(node, aliases)
        if kind is None:
            return None
        module = "importlib" if kind == "import_module" else "builtins"
        return (module, kind)
    return None


class _DynamicImportAliasCollector(ast.NodeVisitor):
    """按源码顺序收集文件内 importlib / builtins 的绑定（ADR-495/496）。

    导入绑定与赋值绑定走同一趟顺序遍历：导入在前、赋值在后是常见
    形状，后绑覆盖先绑；赋值右值不是动态导入时清除同名绑定（重绑
    为非导入值后不再按动态导入判定，如 ``im = lambda s: None``）。
    赋值只认单名目标（``x = ...`` / ``x: T = ...`` / 多目标
    ``a = b = ...`` 逐个登记）；解包、属性、下标目标不在口径内。
    """

    def __init__(self) -> None:
        self.aliases: dict[str, tuple[str, ...]] = {}

    def visit_Import(self, node: ast.Import) -> None:
        for name in node.names:
            if name.name in ("importlib", "builtins"):
                self.aliases[name.asname or name.name] = (name.name,)
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        if node.module in ("importlib", "builtins"):
            for name in node.names:
                if name.name == "*":
                    continue
                if node.module == "importlib" and name.name == "import_module":
                    self.aliases[name.asname or name.name] = (
                        "importlib",
                        "import_module",
                    )
                elif node.module == "builtins" and name.name == "__import__":
                    self.aliases[name.asname or name.name] = (
                        "builtins",
                        "__import__",
                    )
        self.generic_visit(node)

    def _bind_assignment(self, name: str, value: ast.AST) -> None:
        binding = _resolve_dynamic_expr(value, self.aliases)
        if binding is not None:
            self.aliases[name] = binding
        else:
            self.aliases.pop(name, None)

    def visit_Assign(self, node: ast.Assign) -> None:
        for target in node.targets:
            if isinstance(target, ast.Name):
                self._bind_assignment(target.id, node.value)
        self.generic_visit(node)

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        if isinstance(node.target, ast.Name) and node.value is not None:
            self._bind_assignment(node.target.id, node.value)
        self.generic_visit(node)


def _collect_dynamic_import_aliases(tree: ast.AST) -> dict[str, tuple[str, ...]]:
    """收集文件内 importlib / builtins 的别名绑定（ADR-495/496）。

    返回：本地名 -> 规范形态。模块别名记一元组（``("importlib",)``），
    成员别名记二元组（``("importlib", "import_module")``）。无 ``as``
    的导入也登记（名字即模块/成员本身）。除导入别名外，赋值绑定也
    登记（``im = importlib.import_module`` / 链式 ``im2 = im`` /
    ``im = getattr(importlib, "import_module")``，ADR-496）；收集按
    源码顺序进行，同名后绑覆盖先绑、重绑非导入值清除绑定。局部同名
    变量遮蔽别名时仍按别名判定——与门禁其余名字口径一致（裸
    ``import_module`` 同样不区分局部定义），见 ADR-495 已知局限。
    只收 ``importlib`` 与 ``builtins``：其余模块的同名方法不在
    动态导入口径内（``foo.import_module`` 见下）。
    """
    collector = _DynamicImportAliasCollector()
    collector.visit(tree)
    return collector.aliases


def _resolve_dynamic_call(
    node: ast.Call, aliases: dict[str, tuple[str, ...]]
) -> str | None:
    """调用节点 -> 动态导入种类（``"import_module"`` / ``"__import__"``），非动态导入返回 None。

    覆盖裸调用、``importlib`` / ``builtins`` 原名调用、别名还原后
    的调用（``im(...)`` / ``il.import_module(...)`` / ``b.__import__(...)`` /
    ``bi(...)``，ADR-495），以及赋值别名调用（``im(...)``，其中
    ``im = importlib.import_module``，ADR-496）与
    ``getattr(importlib, "import_module")(...)`` 直接调用形
    （ADR-496）。未解析的属性形（``foo.import_module(...)``，``foo``
    不是 importlib / builtins 及其别名）返回 None——目标不可判定，
    由站点检查按“未解析形态”收口，不由边规则判定。
    """
    binding = _resolve_dynamic_expr(node.func, aliases)
    if binding is not None and len(binding) == 2:
        return binding[1]
    return None


def _dynamic_import_literal(
    node: ast.Call, aliases: dict[str, tuple[str, ...]]
) -> str | None:
    """动态导入调用的首个字符串字面量参数；非动态导入 / 非字面量返回 None。

    覆盖 ``importlib.import_module("...")``、裸 ``import_module("...")``、
    内置 ``__import__("...")``，以及别名还原后的同款调用（ADR-495）、
    赋值别名调用（``im = importlib.import_module`` 后 ``im("...")``，
    ADR-496）与 ``getattr(importlib, "import_module")("...")``
    （ADR-496）。
    变量名参数不拦截：沙箱 runner 的受限 ``__import__(name, ...)`` 只
    接受变量名、只放行白名单模块——那是用户脚本的执行入口，不是
    backend 层间直引；变量名形态由站点白名单收口（ADR-494）。
    """
    if _resolve_dynamic_call(node, aliases) is None:
        return None
    if not node.args:
        return None
    first = node.args[0]
    if not isinstance(first, ast.Constant) or not isinstance(first.value, str):
        return None
    return first.value


def _resolve_dynamic_literal(file: Path, backend_root: Path, literal: str) -> str:
    """动态导入字面量 -> 相对 src/backend 的虚模块路径。

    绝对字面量（``backend.…`` / ``src.backend.…``）去前缀；相对字面量
    （``"..integration.x"``）按调用方所在包解析，与 ImportFrom 同口径。
    """
    if not literal.startswith("."):
        return literal.removeprefix("src.backend.").removeprefix("backend.")
    level = len(literal) - len(literal.lstrip("."))
    rest = literal.lstrip(".")
    rel = file.relative_to(backend_root)
    parts = list(rel.parts[:-1])
    for _ in range(level - 1):
        if parts:
            parts.pop()
    if rest:
        parts.extend(rest.split("."))
    return ".".join(parts)


def _is_dynamic_import_call(
    node: ast.Call, aliases: dict[str, tuple[str, ...]]
) -> bool:
    """调用形态是否为动态导入。

    覆盖裸 ``__import__`` / 裸 ``import_module`` / 别名还原后的同款调用
    （ADR-495）/ 赋值别名调用（ADR-496）/ ``getattr(importlib,
    "import_module")(...)`` 直接调用形（ADR-496）/ 任意属性形
    ``*.import_module`` / ``*.​__import__``，以及两类 getattr 未解析
    形态：``getattr(<任意>, "import_module" | "__import__")(...)``
    （成员名是导入函数字面量，目标模块不可判定）与
    ``getattr(importlib | builtins | 其别名, <非常量>) (...)``（成员名
    不可见，可能是导入函数）。``getattr(importlib, "metadata")`` 等
    成员名是字面量但不是导入函数的，不管。
    比 ``_dynamic_import_literal`` 的口径宽一档：未解析的属性形
    （``foo.import_module``）边规则判不了目标，站点检查宁可多报——
    多报的调用点要么登记白名单、要么改写，绝不静默漏过。
    ``importlib.metadata.version(...)`` 等非导入调用不在此列。
    """
    if _resolve_dynamic_call(node, aliases) is not None:
        return True
    func = node.func
    if isinstance(func, ast.Attribute) and func.attr in (
        "import_module",
        "__import__",
    ):
        return True
    if (
        isinstance(func, ast.Call)
        and isinstance(func.func, ast.Name)
        and func.func.id == "getattr"
        and len(func.args) >= 2
    ):
        target, member = func.args[0], func.args[1]
        if isinstance(member, ast.Constant) and isinstance(member.value, str):
            return member.value in ("import_module", "__import__")
        if isinstance(target, ast.Name):
            if target.id in ("importlib", "builtins"):
                return True
            resolved = aliases.get(target.id)
            if resolved is not None and len(resolved) == 1:
                return True
    return False


class _DynamicImportSiteVisitor(ast.NodeVisitor):
    """收集单个文件内全部动态导入调用点（带包围作用域限定名）。

    sites 条目：（行号，限定名，首参是否为“可判定字面量”）。限定名由
    包围的函数 / 异步函数 / 类名点号连接；模块顶层调用限定名为空串。
    “可判定字面量” = 调用可解析为动态导入（原名、别名、赋值别名或
    getattr 形态，ADR-495/496）且首参是字符串字面量——只有这种调用
    点走边规则判定，不计入站点；未解析的属性形与未解析的 getattr
    形即使首参是字面量也不豁免（边规则判不了目标，须登记）。
    """

    def __init__(self, aliases: dict[str, tuple[str, ...]]) -> None:
        self._aliases = aliases
        self.stack: list[str] = []
        self.sites: list[tuple[int, str, bool]] = []

    def _visit_scoped(self, node: ast.AST, name: str) -> None:
        self.stack.append(name)
        self.generic_visit(node)
        self.stack.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._visit_scoped(node, node.name)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._visit_scoped(node, node.name)

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self._visit_scoped(node, node.name)

    def visit_Call(self, node: ast.Call) -> None:
        if _is_dynamic_import_call(node, self._aliases):
            first = node.args[0] if node.args else None
            literal = (
                _resolve_dynamic_call(node, self._aliases) is not None
                and isinstance(first, ast.Constant)
                and isinstance(first.value, str)
            )
            self.sites.append((node.lineno, ".".join(self.stack), literal))
        self.generic_visit(node)


def list_dynamic_import_sites(
    repo_root: Path,
) -> list[tuple[str, str, int, bool]]:
    """全部动态导入调用点（仓库根相对路径，限定名，行号，是否字面量）。

    扫描范围与 ``check_tree`` 相同（src/backend + 仓根 main.py）。
    供测试断言真实树的非字面量站点集合与白名单精确相等。
    """
    backend_root = repo_root / BACKEND_ROOT
    files = sorted(backend_root.rglob("*.py"))
    entry = repo_root / "main.py"
    if entry.exists():
        files.append(entry)
    sites: list[tuple[str, str, int, bool]] = []
    for file in files:
        if "__pycache__" in file.parts:
            continue
        try:
            tree = ast.parse(file.read_text(encoding="utf-8"))
        except (OSError, SyntaxError):
            continue
        visitor = _DynamicImportSiteVisitor(_collect_dynamic_import_aliases(tree))
        visitor.visit(tree)
        rel = str(file.relative_to(repo_root))
        for lineno, qualname, literal in visitor.sites:
            sites.append((rel, qualname, lineno, literal))
    return sites


def check_dynamic_import_sites(repo_root: Path) -> list[Violation]:
    """非字面量动态导入站点白名单检查（ADR-494/495/496）。

    可判定字面量调用点不计入（目标可见，走边规则判定）；其余动态导入
    调用点——非字面量、别名非字面量、赋值别名非字面量、未解析的属性形
    与未解析的 getattr 形（字面量也不豁免，ADR-495/496）——必须登记在
    ``DYNAMIC_IMPORT_ALLOWLIST``，否则即违规。
    登记键含包围函数限定名——同一文件换个函数写动态导入同样报违规。
    """
    violations: list[Violation] = []
    for rel, qualname, lineno, literal in list_dynamic_import_sites(repo_root):
        if literal:
            continue
        if (rel, qualname) in DYNAMIC_IMPORT_ALLOWLIST:
            continue
        violations.append(
            Violation(
                str(repo_root / rel),
                lineno,
                f"非字面量动态导入站点未登记（{qualname}）：首参不是字符串"
                "字面量，静态门禁无法判定目标模块；确需动态导入请在 "
                "DYNAMIC_IMPORT_ALLOWLIST 登记并说明理由",
            )
        )
    return violations


def check_file(file: Path, backend_root: Path, repo_root: Path) -> list[Violation]:
    """检查单个文件，返回违规列表。"""
    src_layer = _source_layer(file, backend_root, repo_root)
    if src_layer is None:
        return []
    try:
        tree = ast.parse(file.read_text(encoding="utf-8"))
    except (OSError, SyntaxError):
        return []
    aliases = _collect_dynamic_import_aliases(tree)
    violations: list[Violation] = []
    for node in ast.walk(tree):
        imported: list[str] = []
        if isinstance(node, ast.Import):
            imported = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            imported = [_resolve_module(file, backend_root, node.module, node.level)]
        for module in imported:
            if not module:
                continue
            target = _target_layer(module)
            if target is None:
                continue  # 第三方 / 标准库：不管
            short = module.removeprefix("src.backend.")
            violation = _edge_violation(
                src_layer, file, target, short, node.lineno, "导入"
            )
            if violation is not None:
                violations.append(violation)
        if isinstance(node, ast.Call):
            literal = _dynamic_import_literal(node, aliases)
            if literal is None:
                continue
            module = _resolve_dynamic_literal(file, backend_root, literal)
            target = _target_layer(module)
            if target is None:
                continue  # 第三方 / 标准库：不管
            violation = _edge_violation(
                src_layer, file, target, module, node.lineno, "动态导入"
            )
            if violation is not None:
                violations.append(violation)
    return violations


def check_tree(repo_root: Path) -> list[Violation]:
    """扫描整仓 src/backend + 仓根 main.py，返回全部违规。

    含静态导入 / 字面量动态导入（含别名还原与赋值别名、getattr 形态，
    ADR-495/496）的边违规（ADR-491/492）与非字面量动态导入站点白名单
    违规（ADR-494/495/496）。
    """
    backend_root = repo_root / BACKEND_ROOT
    violations: list[Violation] = []
    files = sorted(backend_root.rglob("*.py"))
    entry = repo_root / "main.py"
    if entry.exists():
        files.append(entry)
    for file in files:
        if "__pycache__" in file.parts:
            continue
        violations.extend(check_file(file, backend_root, repo_root))
    violations.extend(check_dynamic_import_sites(repo_root))
    return violations


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="检查 src/backend 分层依赖规则（ADR-491/496）。"
    )
    parser.add_argument("--root", default=".", help="仓库根目录（默认当前目录）")
    args = parser.parse_args(argv)
    repo_root = Path(args.root).resolve()
    violations = check_tree(repo_root)
    for violation in violations:
        print(violation)
    if violations:
        print(f"分层违规 {len(violations)} 条（ADR-491/496）")
        return 1
    print("分层规则通过（ADR-491/496）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
