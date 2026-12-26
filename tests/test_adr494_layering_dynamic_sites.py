"""ADR-494：非字面量动态导入站点白名单 + 裸包导入分歧契约。

收口 ADR-493 的两处已知局限：

- 非字面量动态导入静态不可见：``import_module(f"backend.{name}")`` /
  变量拼接的模块名，AST 门禁拿不到目标模块；运行时门禁又只在目标
  首次导入时触发——已缓存目标的懒执行动态导入，两边都看不见。本轮
  把口子从“目标”移到“站点”：``src/backend`` + ``main.py`` 里所有
  非字面量动态导入调用点必须逐个登记在
  ``check_layering.DYNAMIC_IMPORT_ALLOWLIST``（键：仓库根相对路径 +
  包围函数限定名），未登记即违规。今天全仓只有沙箱 runner 的两处
  受限 ``__import__``（都只放行 ``ALLOWED_MODULES`` 白名单模块，
  不可能指向 backend 层）。
- 裸包导入分歧：``from ..config import X``（名字由包 ``__init__``
  重导出）静态门禁判违规、运行时因父包导入不判定而跳过——生产代码
  无此写法，静态门禁是该形态的后盾。本文件以分歧契约测试锁死该行为：
  同一条边，静态必红、运行时规则本身亦判违规、唯父包跳过使其放行。

静态契约在改前 HEAD 上必红：本站点检查函数与白名单缺失时，本文件
的站点测试以 ``AttributeError`` 失败（``git stash push
scripts/check_layering.py`` 后复核，见 ADR-494 §验证）。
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


# ── 站点检查（合成小树）───────────────────────────────────────────


def test_site_checker_flags_nonliteral_import_module(tmp_path: Path) -> None:
    """变量名 import_module 是未登记站点：报违规并点名限定名。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                def load(name):
                    return importlib.import_module(name)
                """,
        },
    )
    violations = check_dynamic_import_sites(root)
    assert len(violations) == 1
    assert "非字面量动态导入站点未登记" in str(violations[0])
    assert "load" in str(violations[0])
    assert "presentation/adapters/a.py" in str(violations[0])


def test_site_checker_flags_nonliteral_dunder_import(tmp_path: Path) -> None:
    """变量名 __import__ 同样是未登记站点。"""
    root = _write_tree(
        tmp_path,
        {
            "workers/w.py": """
                def load(name):
                    return __import__(name)
                """,
        },
    )
    violations = check_dynamic_import_sites(root)
    assert len(violations) == 1
    assert "非字面量动态导入站点未登记" in str(violations[0])
    assert "load" in str(violations[0])


def test_site_checker_flags_attribute_dunder_import(tmp_path: Path) -> None:
    """属性形 builtins.__import__(name) 同样是未登记站点（口径宽一档）。"""
    root = _write_tree(
        tmp_path,
        {
            "workers/w.py": """
                import builtins
                def load(name):
                    return builtins.__import__(name)
                """,
        },
    )
    violations = check_dynamic_import_sites(root)
    assert len(violations) == 1
    assert "非字面量动态导入站点未登记" in str(violations[0])


def test_site_checker_allows_allowlisted_runner_sites(tmp_path: Path) -> None:
    """与白名单同键（同文件 + 同限定名）的两处沙箱站点放行。"""
    root = _write_tree(
        tmp_path,
        {
            "integration/ott_script_runner.py": """
                def _make_safe_import():
                    def _safe_import(name, globals=None, locals=None, fromlist=(), level=0):
                        return __import__(name, globals, locals, fromlist, level)
                    return _safe_import

                def _import_allowed_module(mod_name):
                    return __import__(mod_name, fromlist=["x"])
                """,
        },
    )
    assert check_dynamic_import_sites(root) == []


def test_site_checker_flags_same_file_other_function(tmp_path: Path) -> None:
    """白名单键含限定名：同一文件换个函数写动态导入同样报违规。"""
    root = _write_tree(
        tmp_path,
        {
            "integration/ott_script_runner.py": """
                def _import_allowed_module(mod_name):
                    return __import__(mod_name, fromlist=["x"])

                def _other_entry(name):
                    return __import__(name)
                """,
        },
    )
    violations = check_dynamic_import_sites(root)
    assert len(violations) == 1
    assert "_other_entry" in str(violations[0])


def test_literal_dynamic_import_is_not_a_site(tmp_path: Path) -> None:
    """字面量调用点不计入站点检查（目标可见，走边规则判定）。

    合法字面量两边都过；违规字面量只由边规则报一条，不由站点规则重复报。
    """
    legal = _write_tree(
        tmp_path / "legal",
        {
            "presentation/adapters/a.py": """
                import importlib
                def load():
                    return importlib.import_module("httpx")
                """,
        },
    )
    assert check_dynamic_import_sites(legal) == []
    assert check_tree(legal) == []

    illegal = _write_tree(
        tmp_path / "illegal",
        {
            "presentation/adapters/a.py": """
                import importlib
                def load():
                    return importlib.import_module("backend.integration.b")
                """,
            "integration/b.py": "B = 1\n",
        },
    )
    assert check_dynamic_import_sites(illegal) == []
    violations = check_tree(illegal)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert "动态导入" in str(violations[0])


def test_metadata_version_is_not_a_site(tmp_path: Path) -> None:
    """importlib.metadata.version(...) 不是动态导入调用，不计入站点。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/update_adapter.py": """
                from importlib.metadata import version as _pkg_version
                def _version():
                    return _pkg_version("typetype")
                """,
        },
    )
    assert check_dynamic_import_sites(root) == []


# ── 真实树：站点集合与白名单精确相等 ─────────────────────────────


def test_real_tree_nonliteral_sites_equal_allowlist() -> None:
    """真实树的非字面量站点集合与白名单键精确相等（双向：不多不少）。"""
    sites = list_dynamic_import_sites(_REPO_ROOT)
    nonliteral = {(rel, qual) for rel, qual, _, literal in sites if not literal}
    assert nonliteral == set(DYNAMIC_IMPORT_ALLOWLIST.keys())
    assert len(DYNAMIC_IMPORT_ALLOWLIST) == 2


def test_real_tree_has_no_unregistered_sites() -> None:
    """真实树无未登记的非字面量动态导入站点。"""
    assert check_dynamic_import_sites(_REPO_ROOT) == []


# ── 裸包导入分歧契约（ADR-493 已知局限，静态为后盾）──────────────


def test_bare_package_divergence_static_flags(tmp_path: Path) -> None:
    """静态门禁判裸包导入违规：from ..config import X 是 presentation -> config 边。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/bare.py": "from ..config import VALUE\nX = VALUE\n",
            "config/__init__.py": "from .runtime_config import VALUE\n",
            "config/runtime_config.py": "VALUE = 1\n",
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> config" in str(violations[0])
    assert "presentation/bare.py" in str(violations[0])


def test_bare_package_divergence_rule_would_flag_but_package_skipped() -> None:
    """分歧的精确形态：规则本身判该边违规，唯父包导入不判定使其运行时放行。

    ``check_import``（纯规则口径）对裸包目标判违规；``_is_package``
    认出目标是包——守卫 finder 在 find_spec 层跳过包目标，从不把这条
    边送去判定。两者合起来才是 ADR-493 所说的分歧，不是规则不一致。
    """
    message = guard.check_import(
        "synth.presentation.bare", "synth.config", root="synth"
    )
    assert message is not None
    assert "presentation -> config" in message
    # 真实树同款：config 是包（跳过）、runtime_config 是模块（照常判定）。
    finder = guard._FINDER
    assert finder is not None
    backend_path = importlib.import_module("src.backend").__path__
    assert finder._is_package("src.backend.config", backend_path) is True
    config_path = importlib.import_module("src.backend.config").__path__
    assert finder._is_package("src.backend.config.runtime_config", config_path) is False


_BARE_DRIVER = textwrap.dedent(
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
        importlib.import_module("synth.presentation.bare")
    except guard.LayeringViolationError as exc:
        print(f"BLOCKED: {{exc}}")
        raise SystemExit(3)
    print("IMPORT OK")
    """
)


def test_bare_package_import_skipped_by_runtime_guard(tmp_path: Path) -> None:
    """子进程：装门禁后 ``from ..config import VALUE`` 照常导入（父包跳过）。

    缺 ``_is_package`` 跳过时本测必红（presentation -> config 边被拦，
    returncode 3）——与 ADR-493 的 leaf_var 测试同一机制、另一形态。
    """
    tree = tmp_path / "tree"
    for rel, text in {
        "synth/__init__.py": "",
        "synth/presentation/__init__.py": "",
        "synth/config/__init__.py": "from .runtime_config import VALUE\n",
        "synth/config/runtime_config.py": "VALUE = 1\n",
        "synth/presentation/bare.py": "from ..config import VALUE\nX = VALUE\n",
    }.items():
        path = tree / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    driver = tmp_path / "driver.py"
    assert guard.__file__ is not None
    driver.write_text(
        _BARE_DRIVER.format(tree=tree, guard_path=Path(guard.__file__).resolve()),
        encoding="utf-8",
    )
    proc = subprocess.run(
        [sys.executable, str(driver)],
        capture_output=True,
        text=True,
        timeout=60,
        encoding="utf-8",
        errors="replace",
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "IMPORT OK" in proc.stdout


# ── 脚本入口 ─────────────────────────────────────────────────────


def test_checker_cli_exit_codes_with_unregistered_site(tmp_path: Path) -> None:
    """脚本入口：真实树 exit 0；含未登记站点的合成树 exit 1 且点名站点。"""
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
            "workers/w.py": """
                def load(name):
                    return __import__(name)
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
    assert "非字面量动态导入站点未登记" in bad.stdout
