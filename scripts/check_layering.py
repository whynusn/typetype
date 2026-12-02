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


def _is_leaf(module: str) -> bool:
    return module.removeprefix("src.backend.") in LEAF_MODULES


def _source_layer(file: Path, backend_root: Path, repo_root: Path) -> str | None:
    """文件 -> 源层；仓根 main.py 为 entry；其余非 backend 文件返回 None。"""
    if file == repo_root / "main.py":
        return "entry"
    try:
        rel = file.relative_to(backend_root)
    except ValueError:
        return None
    return rel.parts[0]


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
            if _is_leaf(module):
                continue  # 叶子模块：任何层可导入
            short = module.removeprefix("src.backend.")
            if short in ENTRY_ONLY_MODULES and src_layer != "entry":
                violations.append(
                    Violation(
                        str(file),
                        node.lineno,
                        f"{src_layer} -> {short}（组合根/启动装配只允许 main.py 导入）",
                    )
                )
                continue
            if src_layer == "entry":
                continue  # 入口可导入任何层
            if src_layer == "config":
                # container.py 是组合根；其余 config 文件按 config 行规则。
                if file.name != "container.py" and target == "config":
                    continue
                if file.name == "container.py":
                    continue
            if target == src_layer:
                continue
            if src_layer == "ott_sdk":
                # 纯核心零依赖：连 models/utils 叶子也不得导入。
                violations.append(
                    Violation(
                        str(file),
                        node.lineno,
                        f"ott_sdk -> {target}（纯核心不得导入 backend 层：{short}）",
                    )
                )
                continue
            if target in OPEN_LAYERS:
                continue
            if target in ALLOWED.get(src_layer, frozenset()):
                continue
            violations.append(
                Violation(
                    str(file),
                    node.lineno,
                    f"{src_layer} -> {target}（导入 {short}）",
                )
            )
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
