"""ADR-496：赋值别名与 getattr 形态动态导入——分层门禁的口径扩展。

收口 ADR-495 的已知局限：赋值别名（``im = importlib.import_module``）
与 ``getattr(importlib, "import_module")(...)`` 不在调用形态口径内。
探针（ADR-496 §背景）实测：十种赋值别名 / getattr 形态在改前门禁下
全部 0 违规——与 ADR-495 的别名盲区同款；运行时门禁则不受影响
（任何形态的动态导入在目标首次导入时都走 ``find_spec``，本文件以
子进程测试锁死该结论，运行时门禁一字未动）。

本轮的判定口径（``scripts/check_layering.py``，三分法不变）：
- 可判定字面量（原名、导入别名、赋值别名或 getattr 形态还原后是
  ``import_module`` / ``__import__``，且首参是字符串字面量）→ 边规则；
- 其余一切动态导入形态（非字面量、赋值别名非字面量、未解析的属性形
  ``foo.import_module(...)``、未解析的 getattr 形
  ``getattr(foo, "import_module")(...)`` /
  ``getattr(importlib, name)(...)``——字面量也不豁免）→ 站点白名单；
- 与两者无关的调用（``importlib.metadata.version(...)``、
  ``getattr(importlib, "metadata")`` 等）→ 不管。
- 绑定收集按源码顺序进行：后绑覆盖先绑，重绑为非导入值时清除绑定
  （``im = lambda s: None`` 之后 ``im("...")`` 不再是动态导入）。

静态契约在改前 HEAD 上必红：赋值别名 / getattr 解析缺失时，本文件
的行为测试失败（``git stash push scripts/check_layering.py`` 后复核，
见 ADR-496 §验证）。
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


# ── 边规则：赋值别名字面量 ──────────────────────────────────────────


def test_assign_importlib_literal_forbidden(tmp_path: Path) -> None:
    """``im = importlib.import_module`` + 字面量禁层 → 报边违规，且不计站点。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                im = importlib.import_module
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


def test_assign_builtins_dunder_literal_forbidden(tmp_path: Path) -> None:
    """``bi = builtins.__import__`` + 字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import builtins
                bi = builtins.__import__
                def load():
                    return bi("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


def test_assign_chained_literal_forbidden(tmp_path: Path) -> None:
    """链式赋值 ``im2 = im``（``im`` 是导入别名）+ 字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                from importlib import import_module as im
                im2 = im
                def load():
                    return im2("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


def test_assign_via_module_alias_literal_forbidden(tmp_path: Path) -> None:
    """``im = il.import_module``（``il`` 是模块别名）+ 字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib as il
                im = il.import_module
                def load():
                    return im("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


def test_assign_via_getattr_literal_forbidden(tmp_path: Path) -> None:
    """``im = getattr(importlib, "import_module")`` + 字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                im = getattr(importlib, "import_module")
                def load():
                    return im("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


def test_getattr_call_literal_forbidden(tmp_path: Path) -> None:
    """``getattr(importlib, "import_module")("...")`` 直接调用形字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                def load():
                    return getattr(importlib, "import_module")("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


def test_getattr_call_module_alias_literal_forbidden(tmp_path: Path) -> None:
    """``getattr(il, "import_module")("...")``（``il`` 是模块别名）字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib as il
                def load():
                    return getattr(il, "import_module")("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


def test_assign_alias_literal_allowed_layer_is_clean(tmp_path: Path) -> None:
    """赋值别名字面量指向允许层（ports）→ 边规则与站点检查均放行。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                im = importlib.import_module
                def load():
                    return im("backend.ports.x")
                """,
        },
    )
    assert check_tree(root) == []


def test_assign_alias_literal_third_party_is_clean(tmp_path: Path) -> None:
    """赋值别名字面量指向第三方模块 → 不管（非 backend 目标）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                im = importlib.import_module
                def load():
                    return im("json")
                """,
        },
    )
    assert check_tree(root) == []


def test_assign_alias_relative_literal_forbidden(tmp_path: Path) -> None:
    """赋值别名相对字面量 ``...integration.x`` 按调用方所在包解析后判违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                im = importlib.import_module
                def load():
                    return im("...integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])


def test_assign_rebind_clears_binding(tmp_path: Path) -> None:
    """重绑为非导入值后 ``im("...")`` 不再是动态导入：边规则与站点检查均放行。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                im = importlib.import_module
                im = lambda s: None
                def load():
                    return im("backend.integration.x")
                """,
        },
    )
    assert check_tree(root) == []
    assert check_dynamic_import_sites(root) == []


def test_getattr_nonimport_member_ignored(tmp_path: Path) -> None:
    """``getattr(importlib, "metadata")``（成员名是字面量但不是导入函数）不管。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                md = getattr(importlib, "metadata")
                def load():
                    return getattr(importlib, "metadata").version("x")
                """,
        },
    )
    assert check_tree(root) == []
    assert check_dynamic_import_sites(root) == []


# ── 站点检查：赋值别名非字面量 + 未解析 getattr 形 ──────────────────


def test_assign_alias_nonliteral_is_site(tmp_path: Path) -> None:
    """赋值别名非字面量 ``im(name)`` 是未登记站点：恰好 1 条站点违规，无边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                im = importlib.import_module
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


def test_getattr_nonliteral_member_is_site(tmp_path: Path) -> None:
    """``getattr(importlib, name)(...)``（成员名非常量）是未登记站点。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                def load(name):
                    return getattr(importlib, name)("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "非字面量动态导入站点未登记" in str(violations[0])


def test_getattr_unresolved_literal_is_site(tmp_path: Path) -> None:
    """未解析的 getattr 形 ``getattr(foo, "import_module")("...")``：字面量也不豁免，按站点收口。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                def load():
                    return getattr(foo, "import_module")("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "非字面量动态导入站点未登记" in str(violations[0])
    # 边规则未判它（目标不可判定）：违规只能是这一条站点违规。
    assert "动态导入 integration" not in str(violations[0])


# ── 真实树 ──────────────────────────────────────────────────────────


def test_real_tree_has_no_violations() -> None:
    """真实树：赋值别名 / getattr 口径扩展后仍零违规（全仓无此类动态导入调用点）。"""
    assert check_tree(_REPO_ROOT) == []


def test_real_tree_nonliteral_sites_equal_allowlist() -> None:
    """真实树非字面量站点集合与白名单键精确相等（ADR-494 同款断言，口径扩展后仍成立）。"""
    sites = list_dynamic_import_sites(_REPO_ROOT)
    nonliteral = {
        (rel, qualname) for rel, qualname, _lineno, literal in sites if not literal
    }
    assert nonliteral == set(DYNAMIC_IMPORT_ALLOWLIST)


# ── 运行时门禁：赋值别名 / getattr 不影响 find_spec 拦截 ────────────


_ASSIGN_DRIVER = textwrap.dedent(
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


def _run_assign_guard_driver(
    tmp_path: Path, alias_source: str
) -> subprocess.CompletedProcess[str]:
    """子进程：装运行时门禁后导入含赋值别名 / getattr 动态导入的 synth 模块，返回进程结果。"""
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
        _ASSIGN_DRIVER.format(tree=tree, guard_path=Path(guard.__file__).resolve()),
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


def test_runtime_guard_blocks_assignment_alias(tmp_path: Path) -> None:
    """子进程：赋值别名 ``im("synth.integration.secret")`` 照常被运行时门禁拦截（exit 3）。"""
    proc = _run_assign_guard_driver(
        tmp_path,
        "import importlib\n"
        "im = importlib.import_module\n"
        'X = im("synth.integration.secret")\n',
    )
    assert proc.returncode == 3, proc.stdout + proc.stderr
    assert "BLOCKED" in proc.stdout
    assert "presentation -> integration" in proc.stdout


def test_runtime_guard_blocks_getattr_call(tmp_path: Path) -> None:
    """子进程：``getattr(importlib, "import_module")("synth.integration.secret")`` 同样被拦截。"""
    proc = _run_assign_guard_driver(
        tmp_path,
        "import importlib\n"
        'X = getattr(importlib, "import_module")("synth.integration.secret")\n',
    )
    assert proc.returncode == 3, proc.stdout + proc.stderr
    assert "BLOCKED" in proc.stdout
    assert "presentation -> integration" in proc.stdout


def test_runtime_guard_blocks_assignment_via_getattr(tmp_path: Path) -> None:
    """子进程：``im = getattr(importlib, "import_module")`` 再调同样被拦截。"""
    proc = _run_assign_guard_driver(
        tmp_path,
        "import importlib\n"
        'im = getattr(importlib, "import_module")\n'
        'X = im("synth.integration.secret")\n',
    )
    assert proc.returncode == 3, proc.stdout + proc.stderr
    assert "BLOCKED" in proc.stdout
    assert "presentation -> integration" in proc.stdout


def test_runtime_guard_allows_assignment_alias_allowed_layer(tmp_path: Path) -> None:
    """子进程：赋值别名指向允许层（同层 presentation）不被拦截（exit 0）。"""
    proc = _run_assign_guard_driver(
        tmp_path,
        "import importlib\n"
        "im = importlib.import_module\n"
        'X = im("synth.presentation.b")\n',
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "IMPORT OK" in proc.stdout


# ── 脚本入口 ──────────────────────────────────────────────────────


def test_checker_cli_exit_codes_with_assignment_dirty_tree(tmp_path: Path) -> None:
    """脚本入口：真实树 exit 0；含赋值别名字面量禁层的合成树 exit 1 且点名动态导入。"""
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
                im = importlib.import_module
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
