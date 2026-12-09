"""ADR-497：剩余绑定形态动态导入——分层门禁的口径扩展。

收口 ADR-496 的已知局限：解包赋值（``im, _ = importlib.import_module,
x``）、``for`` 目标（``for im in [importlib.import_module]:``）、
``with … as`` 目标（``with importlib.import_module as im:``）、海象绑定
（``(im := importlib.import_module)``）与 ``getattr`` 本身被别名
（``from builtins import getattr as g`` / ``g = getattr`` /
``g = builtins.getattr`` / ``b.getattr(…)``）不在调用形态口径内。
探针（ADR-497 §背景）实测：13 种剩余形态在改前门禁下全部 0 违规——
与 ADR-495/496 的盲区同款；运行时门禁则不受影响（任何形态的动态
导入在目标首次导入时都走 ``find_spec``，本文件以子进程测试锁死该
结论，运行时门禁一字未动；``with … as`` 形态在运行时无法以导入函数
作上下文管理器执行，故只由静态门禁覆盖）。

本轮的判定口径（``scripts/check_layering.py``，三分法不变）：
- 可判定字面量（原名、导入别名、赋值别名、解包 / ``for`` / ``with`` /
  海象绑定后的别名或 getattr 别名形态还原后是 ``import_module`` /
  ``__import__``，且首参是字符串字面量）→ 边规则；
- 其余一切动态导入形态（非字面量、绑定别名非字面量、未解析的属性形
  ``foo.import_module(...)``、未解析的 getattr 形
  ``getattr(foo, "import_module")(...)`` /
  ``getattr(importlib, name)(...)``——字面量也不豁免）→ 站点白名单；
- 与两者无关的调用（``importlib.metadata.version(...)``、
  ``getattr(importlib, "metadata")``、``g(obj, "attr")`` 等）→ 不管。
- 绑定收集按源码顺序进行：后绑覆盖先绑，重绑为非导入值时清除绑定
  （``im = lambda s: None`` 之后 ``im("...")`` 不再是动态导入；解包
  右值不是等长元组 / 列表字面量、``for`` 可迭代对象不是字面量、
  ``with`` 上下文不可还原时同样清空目标内名字）。
- 星号解包按位置对齐：``im, *rest = importlib.import_module, 1, 2``
  中 ``im`` 取首元素、``*rest, im = 1, 2, importlib.import_module``
  中 ``im`` 取末元素；星号本身绑到中间一段列表，不可还原。

静态契约在改前 HEAD 上必红：剩余绑定形态解析缺失时，本文件的
行为测试失败（``git stash push scripts/check_layering.py`` 后复核，
见 ADR-497 §验证）。
"""

from __future__ import annotations

import importlib
import importlib.util
import subprocess
import sys
import textwrap
from pathlib import Path

import layering_runtime_guard as guard

_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_layering.py"
_spec = importlib.util.spec_from_file_location("check_layering", _SCRIPT)
assert _spec is not None and _spec.loader is not None
_mod = importlib.util.module_from_spec(_spec)
sys.modules["check_layering"] = _mod  # dataclasses 要经 sys.modules 解析字段类型
_spec.loader.exec_module(_mod)
check_tree = _mod.check_tree
check_dynamic_import_sites = _mod.check_dynamic_import_sites
list_dynamic_import_sites = _mod.list_dynamic_import_sites
DYNAMIC_IMPORT_ALLOWLIST = _mod.DYNAMIC_IMPORT_ALLOWLIST

_REPO_ROOT = Path(__file__).resolve().parents[1]


def _write_tree(root: Path, files: dict[str, str]) -> Path:
    backend = root / "src" / "backend"
    for rel, text in files.items():
        path = backend / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(textwrap.dedent(text), encoding="utf-8")
    return root


# ── 边规则：解包赋值字面量 ──────────────────────────────────────────


def test_unpack_tuple_literal_forbidden(tmp_path: Path) -> None:
    """解包 ``im, _ = importlib.import_module, None`` + 字面量禁层 → 报边违规，且不计站点。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                im, _unused = importlib.import_module, None
                def load():
                    return im("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert "动态导入" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


def test_unpack_list_literal_forbidden(tmp_path: Path) -> None:
    """解包 ``[im] = [importlib.import_module]`` + 字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                [im] = [importlib.import_module]
                def load():
                    return im("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


def test_unpack_nested_literal_forbidden(tmp_path: Path) -> None:
    """嵌套解包 ``(im, _x), _y = (importlib.import_module, 1), 2`` + 字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                (im, _x), _y = (importlib.import_module, 1), 2
                def load():
                    return im("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


def test_unpack_starred_head_literal_forbidden(tmp_path: Path) -> None:
    """星号解包 ``im, *rest = importlib.import_module, 1, 2``：``im`` 取首元素 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                im, *rest = importlib.import_module, 1, 2
                def load():
                    return im("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


def test_unpack_starred_tail_literal_forbidden(tmp_path: Path) -> None:
    """星号解包 ``*rest, im = 1, 2, importlib.import_module``：``im`` 从右对齐取末元素 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                *rest, im = 1, 2, importlib.import_module
                def load():
                    return im("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


# ── 边规则：for / with / 海象字面量 ──────────────────────────────────


def test_for_target_literal_forbidden(tmp_path: Path) -> None:
    """``for im in [importlib.import_module]:`` + 字面量禁层 → 报边违规，且不计站点。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                def load():
                    for im in [importlib.import_module]:
                        return im("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert "动态导入" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


def test_for_tuple_target_literal_forbidden(tmp_path: Path) -> None:
    """``for im, _x in [(importlib.import_module, 1)]:`` + 字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                def load():
                    for im, _x in [(importlib.import_module, 1)]:
                        return im("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


def test_with_as_literal_forbidden(tmp_path: Path) -> None:
    """``with importlib.import_module as im:`` + 字面量禁层 → 报边违规，且不计站点。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                def load():
                    with importlib.import_module as im:
                        return im("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert "动态导入" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


def test_walrus_literal_forbidden(tmp_path: Path) -> None:
    """海象 ``(im := importlib.import_module)`` + 字面量禁层 → 报边违规，且不计站点。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                def load():
                    (im := importlib.import_module)
                    return im("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert "动态导入" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


def test_walrus_via_module_alias_literal_forbidden(tmp_path: Path) -> None:
    """海象 ``(im := il.import_module)``（``il`` 是模块别名）+ 字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib as il
                def load():
                    (im := il.import_module)
                    return im("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


# ── 边规则：getattr 别名字面量 ───────────────────────────────────────


def test_getattr_alias_from_literal_forbidden(tmp_path: Path) -> None:
    """``from builtins import getattr as g`` 后 ``g(importlib, "import_module")("...")`` 字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                from builtins import getattr as g
                def load():
                    return g(importlib, "import_module")("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert "动态导入" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


def test_getattr_alias_assign_literal_forbidden(tmp_path: Path) -> None:
    """``g = getattr`` 后 ``g(importlib, "import_module")("...")`` 字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                g = getattr
                def load():
                    return g(importlib, "import_module")("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


def test_getattr_alias_via_builtins_attr_assign_literal_forbidden(
    tmp_path: Path,
) -> None:
    """``g = builtins.getattr`` 后 ``g(importlib, "import_module")("...")`` 字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import builtins
                import importlib
                g = builtins.getattr
                def load():
                    return g(importlib, "import_module")("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


def test_getattr_builtins_attr_call_literal_forbidden(tmp_path: Path) -> None:
    """``builtins.getattr(importlib, "import_module")("...")`` 属性形字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import builtins
                import importlib
                def load():
                    return builtins.getattr(importlib, "import_module")("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


def test_getattr_via_builtins_alias_call_literal_forbidden(tmp_path: Path) -> None:
    """``b.getattr(importlib, "import_module")("...")``（``b`` 是 builtins 模块别名）字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import builtins as b
                import importlib
                def load():
                    return b.getattr(importlib, "import_module")("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


# ── 边规则：放行形态 ────────────────────────────────────────────────


def test_unpack_alias_literal_allowed_layer_is_clean(tmp_path: Path) -> None:
    """解包别名字面量指向允许层（ports）→ 边规则与站点检查均放行。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                im, _unused = importlib.import_module, None
                def load():
                    return im("backend.ports.x")
                """,
        },
    )
    assert check_tree(root) == []


def test_unpack_alias_literal_third_party_is_clean(tmp_path: Path) -> None:
    """解包别名字面量指向第三方模块 → 不管（非 backend 目标）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                im, _unused = importlib.import_module, None
                def load():
                    return im("json")
                """,
        },
    )
    assert check_tree(root) == []


def test_unpack_rebind_clears_binding(tmp_path: Path) -> None:
    """解包重绑为不可判定值后 ``im("...")`` 不再是动态导入：边规则与站点检查均放行。

    两形态：先 ``im = importlib.import_module`` 再 ``im, x = f(), 1``
    （右值不是元组字面量，清空）；以及解包绑定后 ``im = lambda s: None``
    重绑清除（ADR-496 同款）。
    """
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                im = importlib.import_module
                im, x = f(), 1
                def load():
                    return im("backend.integration.x")
                """,
        },
    )
    assert check_tree(root) == []
    assert check_dynamic_import_sites(root) == []
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                im, _unused = importlib.import_module, None
                im = lambda s: None
                def load():
                    return im("backend.integration.x")
                """,
        },
    )
    assert check_tree(root) == []
    assert check_dynamic_import_sites(root) == []


def test_for_nonliteral_iter_clears_binding(tmp_path: Path) -> None:
    """``for im in funcs:``（可迭代对象不可见）清空先前绑定：循环内 ``im("...")`` 不再是动态导入。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                im = importlib.import_module
                def load(funcs):
                    for im in funcs:
                        return im("backend.integration.x")
                """,
        },
    )
    assert check_tree(root) == []
    assert check_dynamic_import_sites(root) == []


def test_getattr_alias_plain_calls_ignored(tmp_path: Path) -> None:
    """getattr 别名的普通调用不管：``g(importlib, "metadata")`` 与 ``g(obj, "attr")`` 均不是动态导入。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                from builtins import getattr as g
                md = g(importlib, "metadata")
                def load(obj):
                    return g(obj, "attr")
                """,
        },
    )
    assert check_tree(root) == []
    assert check_dynamic_import_sites(root) == []


# ── 站点检查：绑定别名非字面量 ───────────────────────────────────────


def test_unpack_alias_nonliteral_is_site(tmp_path: Path) -> None:
    """解包别名非字面量 ``im(name)`` 是未登记站点：恰好 1 条站点违规，无边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                im, _unused = importlib.import_module, None
                def load(name):
                    return im(name)
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "非字面量动态导入站点未登记" in str(violations[0])
    assert "load" in str(violations[0])
    assert check_dynamic_import_sites(root) == violations


def test_for_alias_nonliteral_is_site(tmp_path: Path) -> None:
    """``for`` 别名非字面量 ``im(name)`` 是未登记站点。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                def load(name):
                    for im in [importlib.import_module]:
                        return im(name)
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "非字面量动态导入站点未登记" in str(violations[0])
    assert check_dynamic_import_sites(root) == violations


def test_walrus_alias_nonliteral_is_site(tmp_path: Path) -> None:
    """海象别名非字面量 ``im(name)`` 是未登记站点。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                def load(name):
                    (im := importlib.import_module)
                    return im(name)
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "非字面量动态导入站点未登记" in str(violations[0])
    assert check_dynamic_import_sites(root) == violations


def test_getattr_alias_nonliteral_is_site(tmp_path: Path) -> None:
    """getattr 别名非字面量 ``g(importlib, "import_module")(name)`` 是未登记站点。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                from builtins import getattr as g
                def load(name):
                    return g(importlib, "import_module")(name)
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "非字面量动态导入站点未登记" in str(violations[0])
    assert check_dynamic_import_sites(root) == violations


# ── 真实树 ──────────────────────────────────────────────────────────


def test_real_tree_has_no_violations() -> None:
    """真实树：剩余绑定形态口径扩展后仍零违规（全仓无此类动态导入调用点）。"""
    assert check_tree(_REPO_ROOT) == []


def test_real_tree_nonliteral_sites_equal_allowlist() -> None:
    """真实树非字面量站点集合与白名单键精确相等（ADR-494 同款断言，口径扩展后仍成立）。"""
    sites = list_dynamic_import_sites(_REPO_ROOT)
    nonliteral = {
        (rel, qualname) for rel, qualname, _lineno, literal in sites if not literal
    }
    assert nonliteral == set(DYNAMIC_IMPORT_ALLOWLIST)


# ── 运行时门禁：剩余绑定形态不影响 find_spec 拦截 ──────────────────


_BINDING_DRIVER = textwrap.dedent(
    """
    import importlib
    import importlib.util
    import sys
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.path.insert(0, r"{tree}")
    spec = importlib.util.spec_from_file_location(
        "layering_runtime_guard", r"{guard_path}"
    )
    guard = importlib.util.module_from_spec(spec)
    sys.modules["layering_runtime_guard"] = guard
    spec.loader.exec_module(guard)
    guard.install(root="synth")
    try:
        importlib.import_module("synth.presentation.alias")
    except guard.LayeringViolationError as exc:
        print(f"BLOCKED: {{exc}}")
        raise SystemExit(3)
    print("IMPORT OK")
    """
)


def _run_binding_guard_driver(
    tmp_path: Path, alias_source: str
) -> subprocess.CompletedProcess[str]:
    """子进程：装运行时门禁后导入含剩余绑定形态动态导入的 synth 模块，返回进程结果。"""
    tree = tmp_path / "tree"
    for rel, text in {
        "synth/__init__.py": "",
        "synth/presentation/__init__.py": "",
        "synth/integration/__init__.py": "",
        "synth/integration/secret.py": "SECRET = 1\n",
        "synth/presentation/b.py": "B = 1\n",
        "synth/presentation/alias.py": alias_source,
    }.items():
        path = tree / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    driver = tmp_path / "driver.py"
    assert guard.__file__ is not None
    driver.write_text(
        _BINDING_DRIVER.format(tree=tree, guard_path=Path(guard.__file__).resolve()),
        encoding="utf-8",
    )
    return subprocess.run(
        [sys.executable, str(driver)],
        capture_output=True,
        text=True,
        timeout=60,
        encoding="utf-8",
        errors="replace",
    )


def test_runtime_guard_blocks_unpack_alias(tmp_path: Path) -> None:
    """子进程：解包别名 ``im("synth.integration.secret")`` 照常被运行时门禁拦截（exit 3）。"""
    proc = _run_binding_guard_driver(
        tmp_path,
        "import importlib\n"
        "im, _unused = importlib.import_module, None\n"
        'X = im("synth.integration.secret")\n',
    )
    assert proc.returncode == 3, proc.stdout + proc.stderr
    assert "BLOCKED" in proc.stdout
    assert "presentation -> integration" in proc.stdout


def test_runtime_guard_blocks_for_alias(tmp_path: Path) -> None:
    """子进程：``for`` 别名 ``im("synth.integration.secret")`` 同样被拦截。"""
    proc = _run_binding_guard_driver(
        tmp_path,
        "import importlib\n"
        "for im in [importlib.import_module]:\n"
        '    X = im("synth.integration.secret")\n',
    )
    assert proc.returncode == 3, proc.stdout + proc.stderr
    assert "BLOCKED" in proc.stdout
    assert "presentation -> integration" in proc.stdout


def test_runtime_guard_blocks_walrus_alias(tmp_path: Path) -> None:
    """子进程：海象别名 ``im("synth.integration.secret")`` 同样被拦截。"""
    proc = _run_binding_guard_driver(
        tmp_path,
        "import importlib\n"
        "(im := importlib.import_module)\n"
        'X = im("synth.integration.secret")\n',
    )
    assert proc.returncode == 3, proc.stdout + proc.stderr
    assert "BLOCKED" in proc.stdout
    assert "presentation -> integration" in proc.stdout


def test_runtime_guard_blocks_getattr_alias(tmp_path: Path) -> None:
    """子进程：getattr 别名 ``g(importlib, "import_module")("synth.integration.secret")`` 同样被拦截。"""
    proc = _run_binding_guard_driver(
        tmp_path,
        "import importlib\n"
        "from builtins import getattr as g\n"
        'X = g(importlib, "import_module")("synth.integration.secret")\n',
    )
    assert proc.returncode == 3, proc.stdout + proc.stderr
    assert "BLOCKED" in proc.stdout
    assert "presentation -> integration" in proc.stdout


def test_runtime_guard_allows_unpack_alias_allowed_layer(tmp_path: Path) -> None:
    """子进程：解包别名指向允许层（同层 presentation）不被拦截（exit 0）。"""
    proc = _run_binding_guard_driver(
        tmp_path,
        "import importlib\n"
        "im, _unused = importlib.import_module, None\n"
        'X = im("synth.presentation.b")\n',
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "IMPORT OK" in proc.stdout


# ── 脚本入口 ──────────────────────────────────────────────────────


def test_checker_cli_exit_codes_with_unpack_dirty_tree(tmp_path: Path) -> None:
    """脚本入口：真实树 exit 0；含解包别名字面量禁层的合成树 exit 1 且点名动态导入。"""
    good = subprocess.run(
        [sys.executable, str(_SCRIPT), "--root", str(_REPO_ROOT)],
        capture_output=True,
        text=True,
        timeout=60,
        encoding="utf-8",
        errors="replace",
    )
    assert good.returncode == 0, good.stdout + good.stderr
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                im, _unused = importlib.import_module, None
                def load():
                    return im("backend.integration.x")
                """,
        },
    )
    bad = subprocess.run(
        [sys.executable, str(_SCRIPT), "--root", str(root)],
        capture_output=True,
        text=True,
        timeout=60,
        encoding="utf-8",
        errors="replace",
    )
    assert bad.returncode == 1, bad.stdout + bad.stderr
    assert "presentation -> integration" in bad.stdout
    assert "动态导入" in bad.stdout
