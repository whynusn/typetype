"""运行时分层门禁（ADR-493）。

ADR-492 的静态门禁只认字符串字面量：``import_module(f"backend.{name}")``、
变量拼接的模块名无法静态解析。本模块在运行时拦截：以
``sys.meta_path`` 首位挂一个只做判定、不接管加载的守卫 finder——
任何导入形态（``import`` 语句 / ``__import__`` /
``importlib.import_module``）在目标模块首次导入时都会走
``find_spec``，守卫在那里沿调用栈找到真正的调用方模块，按与静态
门禁同一条边规则（``scripts/check_layering.py`` 的
``_edge_violation_names``）判定，违规即抛
``LayeringViolationError`` 中止本次导入。

为什么不用 ``sys.addaudithook("import", …)``（初版方案，已推翻）：
CPython 3.12.3 实测——``import`` 语句与 ``__import__`` 触发
``"import"`` 审计事件，但 ``importlib.import_module(...)`` 不触发
（审计事件由 ``__import__`` 的 C 入口 raise，``import_module`` 直接
走 Python 层 ``_gcd_import``，绕过了它）。而 ``import_module`` 正
是 ADR-492 局限里最常见的动态导入形态；audit hook 只能覆盖静态门
禁已经覆盖的形态，补不上缺口。``find_spec`` 是三形态共同的必经点，
故以它为准；audit hook 方案的探针记录见 ADR-493。

用法：
  python3 scripts/layering_runtime_guard.py [--root DIR]
      在全新进程里装门禁、导入整棵 src/backend 树；exit 0 = 无违规，
      1 = 有运行时分层违规，2 = 有模块因非分层原因导入失败。
  测试会话：tests/conftest.py 在收集前装一次（root="src.backend"），
      之后整个全量都在门禁下跑；函数体内懒执行的动态导入在测试里
      首次执行即被拦截。

覆盖口径（实测结论，见 ADR-493）：
- ``find_spec`` 只在目标模块首次导入时触发：目标已被缓存时，
  ``import`` 语句不产生调用，该条边本次不重复判定。故 CLI 全树
  检查的断言是“首次导入边无违规”，不是“全部静态边无违规”——后者
  仍由静态门禁（字面量形态）覆盖；懒执行的动态边由测试会话门禁
  在各测试的首次执行时覆盖。
- 父包导入不判定：``from ..config.runtime_config import X`` 会先触发
  对 ``src.backend.config``（层包本身）的 ``find_spec``，但那只是
  导入机制的中间步骤——包执行的只是本层 ``__init__``，其跨层依赖在
  ``__init__`` 自身导入时以包名作调用方另行判定；调用方真正的边在子
  模块上。静态门禁只看语句点名的模块（叶子），与此同口径。唯一分歧
  是裸包导入（``from ..config import RuntimeConfig``，名字由包
  ``__init__`` 重导出）：静态门禁判违规，运行时跳过——生产代码无此
  写法（已 grep 核实），静态门禁仍是该形态的后盾。
- 找不到调用方帧（importlib 内部触发的导入）时不拦截：宁可漏报，
  不可误拦。
- 守卫 finder 只判定、恒返回 None（不接管加载）：正常导入继续走
  后面的标准 finder，行为一字不变；判定本身不导入任何模块，不会
  递归触发自身。
- CLI 全树检查按文件系统枚举模块（``rglob *.py``），不用
  ``pkgutil.walk_packages``——后者为递归会先导入各层包，包
  ``__init__`` 链上的违规会被它静默吞掉并剪掉整棵子树，检查结果
  不可信（2026-12-02 实测：CLI 曾因此“通过”，而全量收集已报 11 处
  父包边违规）。

注意：
- 生产启动（main.py）不装本门禁：门禁是开发期防线，生产代码里零动态
  导入（沙箱 runner 的受限 ``__import__(name, …)`` 只放行白名单标准库
  模块，不触 backend 层）；运行时守卫的全局性风险不值得为零收益承担。
"""

from __future__ import annotations

import argparse
import importlib
import importlib.util
import sys
from contextlib import contextmanager
from importlib.machinery import PathFinder
from pathlib import Path
from typing import Iterator

# backend 顶层包名（运行时模块名恒为 ``src.backend.…``：src/ 是命名空间包，
# 不存在顶层 ``backend`` 包）。合成树测试可传别的 root（如 "synth"）。
DEFAULT_ROOT = "src.backend"

# 违规边按“调用方层 -> 目标层”分层，先写调用方层再写目标层，层名与
# check_layering.ALLOWED 的键一致；本模块不另立规则表。
_LAYER_FIRST_ORDER = (
    "presentation",
    "workers",
    "application",
    "integration",
    "ports",
    "config",
    "domain",
    "infrastructure",
    "security",
    "ott_sdk",
    "models",
    "utils",
)


def _load_rules():
    """加载 scripts/check_layering.py 的规则（直接导入或按文件位置加载）。

    以脚本运行时 scripts/ 在 sys.path 上，直接导入；被测试按文件位置
    加载时 sys.path 上没有 scripts/，改按同目录文件位置加载。
    """
    try:
        import check_layering as rules  # type: ignore[import-not-found]

        return rules
    except ImportError:
        spec = importlib.util.spec_from_file_location(
            "_layering_rules", Path(__file__).with_name("check_layering.py")
        )
        assert spec is not None and spec.loader is not None
        rules = importlib.util.module_from_spec(spec)
        sys.modules["_layering_rules"] = rules
        spec.loader.exec_module(rules)
        return rules


_RULES = _load_rules()
_EDGE_VIOLATION_NAMES = _RULES._edge_violation_names
_ALLOWED = _RULES.ALLOWED
_OPEN_LAYERS = _RULES.OPEN_LAYERS


class LayeringViolationError(ImportError):
    """运行时分层违规：一次跨层导入被门禁拦截（本次导入已中止）。"""


_ROOT = DEFAULT_ROOT
_ENABLED = False
_FINDER: "_GuardFinder | None" = None


def _source_layer_of(module: str, root: str) -> str | None:
    """调用方模块名 -> 源层；非 backend 模块 / 包本身返回 None。"""
    if module == "__main__":
        return "entry"
    if module.startswith(root + "."):
        return module[len(root) + 1 :].split(".")[0]
    return None


def _target_layer_of(module: str, root: str) -> str | None:
    """目标模块名 -> 目标层；非 backend 层返回 None。"""
    if module.startswith(root + "."):
        first = module[len(root) + 1 :].split(".")[0]
        if first in _ALLOWED or first in _OPEN_LAYERS or first == "version":
            return first
    return None


def check_import(importer: str, target: str, root: str | None = None) -> str | None:
    """一条运行时导入边是否违规；None = 合法边。

    纯函数（不触导入机制、不导入任何模块），供测试直接单测判定本身。
    ``importer`` / ``target`` 均为绝对模块名；``root`` 缺省取当前安装的
    root（默认 ``src.backend``），合成树测试可显式传别的 root。
    """
    root = root if root is not None else _ROOT
    src_layer = _source_layer_of(importer, root)
    if src_layer is None:
        return None
    target_layer = _target_layer_of(target, root)
    if target_layer is None:
        return None
    src_short = (
        importer[len(root) + 1 :] if importer.startswith(root + ".") else importer
    )
    short = target[len(root) + 1 :] if target.startswith(root + ".") else target
    return _EDGE_VIOLATION_NAMES(
        src_layer, src_short, target_layer, short, "运行时导入"
    )


def _find_importer() -> str | None:
    """沿调用栈找真正的调用方模块名；找不到返回 None（不拦截）。

    ``find_spec`` 由 importlib 内部调用，须跳过三类帧：本门禁自身的帧
    （按文件定位，与模块名无关）、``importlib*`` 帧、``builtins`` 帧；
    剩下的第一帧即为执行 import 语句 / 调用 import 函数的模块。
    """
    try:
        frame = sys._getframe(1)
    except ValueError:
        return None
    guard_file = Path(__file__).resolve()
    while frame is not None:
        try:
            if Path(frame.f_code.co_filename).resolve() == guard_file:
                frame = frame.f_back
                continue
        except Exception:
            pass
        name = frame.f_globals.get("__name__")
        if (
            isinstance(name, str)
            and name
            and not name.startswith("importlib")
            and name != "builtins"
        ):
            return name
        frame = frame.f_back
    return None


class _GuardFinder:
    """只判定、不接管的守卫 finder：挂在 sys.meta_path 首位。

    ``find_spec`` 恒返回 None（正常导入继续走后面的标准 finder）；
    违规边直接抛 ``LayeringViolationError`` 中止本次导入。判定本身
    不导入任何模块，不会递归触发自身。
    """

    def find_spec(self, fullname, path=None, target=None):  # noqa: ANN001, ANN201
        try:
            self._check(fullname, path)
        except LayeringViolationError:
            raise
        except Exception:
            # 门禁自身故障时 fail-open：不拦本次导入（静态门禁仍是后盾），
            # 绝不因守卫代码的 bug 掀翻无关导入。
            return None
        return None

    @staticmethod
    def _is_package(fullname: str, path) -> bool:  # noqa: ANN001
        """目标是不是包（有 __init__ 或命名空间包）。

        父包导入是导入机制的中间步骤，不构成调用方的跨层边（见模块
        docstring 的覆盖口径），故跳过。查不到（模块不存在）时返回
        False，让正常导入流程报 ModuleNotFoundError，不由门禁越俎代庖。
        PathFinder 直接查文件系统，不走 sys.meta_path，不会递归触发自身。
        """
        if path is None:
            return False
        try:
            spec = PathFinder.find_spec(fullname, path)
        except Exception:
            return False
        return spec is not None and spec.submodule_search_locations is not None

    def _check(self, fullname: str, path=None) -> None:  # noqa: ANN001
        if not _ENABLED:
            return
        if not isinstance(fullname, str) or not fullname.startswith(_ROOT + "."):
            return
        if self._is_package(fullname, path):
            return
        importer = _find_importer()
        if importer is None:
            return
        message = check_import(importer, fullname)
        if message is not None:
            raise LayeringViolationError(
                f"运行时分层违规：{message}（调用方 {importer}）"
            )


def install(root: str = DEFAULT_ROOT) -> None:
    """安装运行时门禁（幂等；重复安装不重复挂 finder）。

    测试会话由 tests/conftest.py 在收集前调一次。
    """
    global _ROOT, _ENABLED, _FINDER
    _ROOT = root
    _ENABLED = True
    if _FINDER is None:
        _FINDER = _GuardFinder()
        sys.meta_path.insert(0, _FINDER)


def uninstall() -> None:
    """卸载运行时门禁（供测试清理；会话级安装不需要调）。"""
    global _ENABLED, _FINDER
    _ENABLED = False
    if _FINDER is not None:
        try:
            sys.meta_path.remove(_FINDER)
        except ValueError:
            pass
        _FINDER = None


def is_installed() -> bool:
    """门禁是否已挂在 sys.meta_path 上。"""
    return _FINDER is not None


def is_enabled() -> bool:
    """门禁开关是否打开（在位但关着时不拦截）。"""
    return _ENABLED


def enable() -> None:
    """打开门禁开关。"""
    global _ENABLED
    _ENABLED = True


def disable() -> None:
    """关闭门禁开关（finder 本体仍在位，只是放行）。"""
    global _ENABLED
    _ENABLED = False


@contextmanager
def disabled() -> Iterator[None]:
    """临时关闭门禁（用完恢复原开关状态）。"""
    was = _ENABLED
    disable()
    try:
        yield
    finally:
        if was:
            enable()


@contextmanager
def enabled() -> Iterator[None]:
    """临时打开门禁（用完恢复原开关状态）。"""
    was = _ENABLED
    enable()
    try:
        yield
    finally:
        if not was:
            disable()


def _iter_tree_modules(repo_root: Path, root: str = DEFAULT_ROOT) -> list[str]:
    """按文件系统枚举整棵 backend 树的模块名（不导入任何模块）。

    不用 ``pkgutil.walk_packages``：它为递归会先导入各层包，包
    ``__init__`` 链上的违规会被它静默吞掉并剪掉整棵子树。
    """
    backend_dir = repo_root.joinpath(*root.split("."))
    names: list[str] = []
    for path in sorted(backend_dir.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        parts = list(path.relative_to(backend_dir).parts)
        if parts[-1] == "__init__.py":
            parts = parts[:-1]
        else:
            parts[-1] = parts[-1][:-3]
        if parts:
            names.append(root + "." + ".".join(parts))
    return names


def check_tree_imports(
    repo_root: Path, root: str = DEFAULT_ROOT
) -> tuple[list[str], list[str]]:
    """装门禁后导入整棵 backend 树；返回（分层违规， 非分层导入失败）。

    调用方层优先的导入顺序（presentation / workers / application 在
    integration / ports 之前）：违规方向的边（高层 -> 低层）在目标被
    缓存前先被首次导入触发，尽可能多地覆盖首次导入边。已缓存目标的
    边不重复判定（见模块 docstring 的覆盖口径）。
    """
    names = _iter_tree_modules(repo_root, root)
    if not names:
        # ADR-730：根写错 / 树缺失时零导入不许报通过。
        return [], [f"未枚举到任何模块，运行时分层未验收：{root}（ADR-730）"]
    if str(repo_root) not in sys.path:
        sys.path.insert(0, str(repo_root))
    install(root)
    names.sort(
        key=lambda n: (
            _LAYER_FIRST_ORDER.index(n.split(".")[2])
            if n.split(".")[2] in _LAYER_FIRST_ORDER
            else len(_LAYER_FIRST_ORDER),
            n,
        )
    )
    violations: list[str] = []
    failures: list[str] = []
    for name in names:
        try:
            importlib.import_module(name)
        except LayeringViolationError as exc:
            violations.append(str(exc))
        except Exception as exc:  # noqa: BLE001 — 汇总后统一上报，不中断整树
            failures.append(f"{name}: {type(exc).__name__}: {exc}")
    return violations, failures


def _ensure_utf8_stdio() -> None:
    """stdout/stderr 切 UTF-8：非 UTF-8 locale（Windows cp1252/C）下中文 print 不崩（ADR-649）。"""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (ValueError, OSError):
            pass


def main(argv: list[str] | None = None) -> int:
    _ensure_utf8_stdio()
    parser = argparse.ArgumentParser(
        description="运行时分层门禁：导入整棵 src/backend 树并拦截跨层边（ADR-493）。"
    )
    parser.add_argument("--root", default=".", help="仓库根目录（默认当前目录）")
    args = parser.parse_args(argv)
    repo_root = Path(args.root).resolve()
    violations, failures = check_tree_imports(repo_root)
    for violation in violations:
        print(violation)
    for failure in failures:
        print(f"导入失败（非分层）: {failure}")
    if violations:
        print(f"运行时分层违规 {len(violations)} 条（ADR-493）")
        return 1
    if failures:
        print(f"模块导入失败 {len(failures)} 个（非分层原因，未计入分层结论）")
        return 2
    print("运行时分层检查通过（ADR-493）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
