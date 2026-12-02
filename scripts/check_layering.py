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
- 运行时门禁同样计入（ADR-493）：``scripts/layering_runtime_guard.py``
  以 ``sys.meta_path`` 首位的守卫 finder 在测试会话里拦截运行时导入
  （``import`` 语句 / ``__import__`` / ``importlib.import_module``
  三形态在目标首次导入时都会走 ``find_spec``）；判定函数是本模块的
  ``_edge_violation_names``（纯模块名口径，静态扫描与运行时门禁共用
  同一份规则，不各写一份）。运行时检查只在目标模块首次导入时触发
  （已缓存的 ``import`` 语句不走 ``find_spec``），故运行时门禁是静态
  门禁的纵深补充——主攻非字面量动态导入，不替代静态扫描。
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


def _dynamic_import_literal(node: ast.Call) -> str | None:
    """动态导入调用的首个字符串字面量参数；非动态导入 / 非字面量返回 None。

    覆盖 ``importlib.import_module("...")``、裸 ``import_module("...")``、
    内置 ``__import__("...")``。变量名参数不拦截：沙箱 runner 的受限
    ``__import__(name, ...)`` 只接受变量名、只放行白名单模块。
    """
    func = node.func
    is_import_module = (
        isinstance(func, ast.Attribute)
        and func.attr == "import_module"
        and isinstance(func.value, ast.Name)
        and func.value.id == "importlib"
    ) or (isinstance(func, ast.Name) and func.id == "import_module")
    is_dunder_import = isinstance(func, ast.Name) and func.id == "__import__"
    if not (is_import_module or is_dunder_import):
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


def check_file(file: Path, backend_root: Path, repo_root: Path) -> list[Violation]:
    """检查单个文件，返回违规列表。"""
    src_layer = _source_layer(file, backend_root, repo_root)
    if src_layer is None:
        return []
    try:
        tree = ast.parse(file.read_text(encoding="utf-8"))
    except (OSError, SyntaxError):
        return []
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
            literal = _dynamic_import_literal(node)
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
    """扫描整仓 src/backend + 仓根 main.py，返回全部违规。"""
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
    return violations


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="检查 src/backend 分层依赖规则（ADR-491）。"
    )
    parser.add_argument("--root", default=".", help="仓库根目录（默认当前目录）")
    args = parser.parse_args(argv)
    repo_root = Path(args.root).resolve()
    violations = check_tree(repo_root)
    for violation in violations:
        print(violation)
    if violations:
        print(f"分层违规 {len(violations)} 条（ADR-491）")
        return 1
    print("分层规则通过（ADR-491）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
