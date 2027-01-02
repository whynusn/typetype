"""ADR-495：别名动态导入口径扩展——分层门禁的别名还原与三分法。

收口 ADR-492/494 的已知局限：别名动态导入
（``from importlib import import_module as im; im(name)``）不在调用
形态口径内。探针（ADR-495 §背景）实测：四种别名字面量形态与一种
别名非字面量形态在改前门禁下全部 0 违规——别名写法是静态门禁的
盲区，运行时门禁则不受别名影响（任何形态的动态导入在目标首次
导入时都走 ``find_spec``，本文件以子进程测试锁死该结论，运行时
门禁一字未动）。

本轮的判定三分法（``scripts/check_layering.py``）：
- 可判定字面量（原名或别名还原后是 ``import_module`` / ``__import__``，
  且首参是字符串字面量）→ 边规则判定（与静态导入同一条规则）；
- 其余一切动态导入形态（非字面量、别名非字面量、未解析的属性形
  ``foo.import_module(...)``——字面量也不豁免，边规则判不了目标）
  → 站点白名单（必须登记，未登记即违规）；
- 与两者无关的调用（``importlib.metadata.version(...)`` 等）→ 不管。

静态契约在改前 HEAD 上必红：别名解析函数缺失时，本文件的别名
测试以 ``AttributeError`` 失败（``git stash push
scripts/check_layering.py`` 后复核，见 ADR-495 §验证）。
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


# ── 边规则：别名字面量 ──────────────────────────────────────────────


def test_alias_from_import_module_literal_forbidden(tmp_path: Path) -> None:
    """``from importlib import import_module as im`` + 字面量禁层 → 报边违规，且不计站点。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                from importlib import import_module as im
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


def test_alias_module_importlib_literal_forbidden(tmp_path: Path) -> None:
    """``import importlib as il`` + ``il.import_module`` 字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib as il
                def load():
                    return il.import_module("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


def test_alias_builtins_dunder_literal_forbidden(tmp_path: Path) -> None:
    """``import builtins as b`` + ``b.__import__`` 字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import builtins as b
                def load():
                    return b.__import__("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


def test_alias_from_builtins_dunder_literal_forbidden(tmp_path: Path) -> None:
    """``from builtins import __import__ as bi`` + 字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                from builtins import __import__ as bi
                def load():
                    return bi("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


def test_alias_literal_allowed_layer_is_clean(tmp_path: Path) -> None:
    """别名字面量指向允许层（ports）→ 边规则与站点检查均放行。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                from importlib import import_module as im
                def load():
                    return im("backend.ports.x")
                """,
        },
    )
    assert check_tree(root) == []


def test_alias_literal_third_party_is_clean(tmp_path: Path) -> None:
    """别名字面量指向第三方模块 → 不管（非 backend 目标）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                from importlib import import_module as im
                def load():
                    return im("json")
                """,
        },
    )
    assert check_tree(root) == []


def test_alias_relative_literal_forbidden(tmp_path: Path) -> None:
    """别名相对字面量 ``..integration.x`` 按调用方所在包解析后判违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/a.py": """
                from importlib import import_module as im
                def load():
                    return im("..integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])


def test_unaliased_from_import_still_resolved(tmp_path: Path) -> None:
    """无 ``as`` 的 ``from importlib import import_module`` 仍按裸调用判定（重构回归）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                from importlib import import_module
                def load():
                    return import_module("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])


def test_metadata_version_still_ignored(tmp_path: Path) -> None:
    """``importlib.metadata.version``（含别名形态）仍不在动态导入口径内。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib.metadata as md
                def load():
                    return md.version("x")
                """,
        },
    )
    assert check_tree(root) == []
    assert check_dynamic_import_sites(root) == []


# ── 站点检查：别名非字面量 + 未解析属性形 ──────────────────────────


def test_alias_nonliteral_is_site(tmp_path: Path) -> None:
    """别名非字面量 ``im(name)`` 是未登记站点：恰好 1 条站点违规，无边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                from importlib import import_module as im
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


def test_alias_attribute_nonliteral_is_site(tmp_path: Path) -> None:
    """别名模块非字面量 ``il.import_module(name)`` 同样是未登记站点。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib as il
                def load(name):
                    return il.import_module(name)
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "非字面量动态导入站点未登记" in str(violations[0])


def test_unresolved_attribute_literal_is_site(tmp_path: Path) -> None:
    """未解析的属性形 ``loader.import_module("...")``：字面量也不豁免，按站点收口。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                def load(loader):
                    return loader.import_module("backend.integration.x")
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
    """真实树：别名口径扩展后仍零违规（全仓无别名动态导入调用点）。"""
    assert check_tree(_REPO_ROOT) == []


def test_real_tree_nonliteral_sites_equal_allowlist() -> None:
    """真实树非字面量站点集合与白名单键精确相等（ADR-494 同款断言，口径扩展后仍成立）。"""
    sites = list_dynamic_import_sites(_REPO_ROOT)
    nonliteral = {
        (rel, qualname) for rel, qualname, _lineno, literal in sites if not literal
    }
    assert nonliteral == set(DYNAMIC_IMPORT_ALLOWLIST)


# ── 运行时门禁：别名不影响 find_spec 拦截 ─────────────────────────


_ALIAS_DRIVER = textwrap.dedent(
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


def _run_alias_guard_driver(
    tmp_path: Path, alias_source: str
) -> subprocess.CompletedProcess[str]:
    """子进程：装运行时门禁后导入含别名动态导入的 synth 模块，返回进程结果。"""
    tree = tmp_path / "tree"
    for rel, text in {
        "synth/__init__.py": "",
        "synth/presentation/__init__.py": "",
        "synth/integration/__init__.py": "",
        "synth/integration/secret.py": "SECRET = 1\n",
        "synth/presentation/alias.py": alias_source,
    }.items():
        path = tree / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    driver = tmp_path / "driver.py"
    assert guard.__file__ is not None
    driver.write_text(
        _ALIAS_DRIVER.format(tree=tree, guard_path=Path(guard.__file__).resolve()),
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


def test_runtime_guard_blocks_aliased_import_module(tmp_path: Path) -> None:
    """子进程：别名 ``im("synth.integration.secret")`` 照常被运行时门禁拦截（exit 3）。"""
    proc = _run_alias_guard_driver(
        tmp_path,
        "from importlib import import_module as im\n"
        'X = im("synth.integration.secret")\n',
    )
    assert proc.returncode == 3, proc.stdout + proc.stderr
    assert "BLOCKED" in proc.stdout
    assert "presentation -> integration" in proc.stdout


def test_runtime_guard_blocks_aliased_dunder_import(tmp_path: Path) -> None:
    """子进程：别名 ``b.__import__("synth.integration.secret")`` 同样被拦截。"""
    proc = _run_alias_guard_driver(
        tmp_path,
        'import builtins as b\nX = b.__import__("synth.integration.secret")\n',
    )
    assert proc.returncode == 3, proc.stdout + proc.stderr
    assert "BLOCKED" in proc.stdout
    assert "presentation -> integration" in proc.stdout


# ── 脚本入口 ──────────────────────────────────────────────────────


def test_checker_cli_exit_codes_with_alias_dirty_tree(tmp_path: Path) -> None:
    """脚本入口：真实树 exit 0；含别名字面量禁层的合成树 exit 1 且点名动态导入。"""
    script = _REPO_ROOT / "scripts" / "check_layering.py"
    ok = subprocess.run(
        [sys.executable, str(script), "--root", str(_REPO_ROOT)],
        capture_output=True,
        text=True,
        check=False,
        encoding="utf-8",
        errors="replace",
    )
    assert ok.returncode == 0, ok.stdout
    assert "分层规则通过" in ok.stdout
    dirty = _write_tree(
        tmp_path / "dirty",
        {
            "presentation/adapters/a.py": """
                from importlib import import_module as im
                def load():
                    return im("backend.integration.x")
                """,
        },
    )
    bad = subprocess.run(
        [sys.executable, str(script), "--root", str(dirty)],
        capture_output=True,
        text=True,
        check=False,
        encoding="utf-8",
        errors="replace",
    )
    assert bad.returncode == 1
    assert "presentation -> integration" in bad.stdout
    assert "动态导入" in bad.stdout
