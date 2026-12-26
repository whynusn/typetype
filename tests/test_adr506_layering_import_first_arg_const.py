"""ADR-506：分层门禁动态导入首参经常量传播收口。

收口 ADR-505 的已知局限：动态导入首参（目标模块名）不走常量传播——
``import_module(mod)``（``mod = "backend.integration.x"``）仍按非字面量
站点收口，禁层边被降级为须登记的站点，合法层调用也白白占一个登记位。
本轮把 ADR-504 的字符串常量传播搬到首参（``scripts/check_layering.py``）。

本轮的判定口径（三分法不变）：
- ``_dynamic_import_literal``：首参经 ``_resolve_const_key`` 解析——
  字符串字面量直接取值，常量表内的名字取其记录值，其余返回 None；
- ``_DynamicImportSiteVisitor``：首参可解析为常量值时记为“可判定字面量”，
  不计入站点；
- 首参经常量后的调用与字面量同款：禁层目标走边规则（``import_module`` /
  ``__import__`` / 别名 / getattr / 下标 / 双重嵌套形）、合法层与第三方
  目标 0 条（不再占登记位）、相对形（``"...integration.x"``）按调用方
  所在包解析、多余位置参数不影响判定、模块级常量与先用后定同样解析
  （全文件单趟近似，见 ADR-504 已知局限）；
- 不在口径内（已知局限，见 ADR-506）：首参名字不在常量表内（参数、
  调用结果、重绑为非常量）仍按非字面量站点收口；关键字形
  （``import_module(name=mod)``）不解析首参；``__builtins__`` 下标 /
  属性形。常量名字链（``j = k``）已由 ADR-507 收口。

静态契约在改前 HEAD 上必红：探针（hidden_files/probe_adr506_first_arg_const.py，
旧口径结果见 hidden_files/probe_adr506_first_arg_const_old.out，新口径结果见
hidden_files/probe_adr506_first_arg_const_new.out）实测：P1/P4–P9/P14–P17
旧为站点 1 条、新为边 1 条；P2/P3/P11 旧为站点 1 条、新为 0 条；
P10/P12/P13 旧新均为站点 1 条；真实树非字面量站点仍为 2 处，与白名单键
精确相等。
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


def _one_edge(root: Path) -> None:
    """恰好 1 条边违规（presentation -> integration 的动态导入），且不计站点。"""
    violations = check_tree(root)
    assert len(violations) == 1, violations
    assert "presentation -> integration" in str(violations[0]), violations
    assert "动态导入" in str(violations[0]), violations
    assert check_dynamic_import_sites(root) == []


def _one_site(root: Path) -> None:
    """恰好 1 条站点违规（非字面量动态导入站点未登记），且不计边违规。"""
    violations = check_tree(root)
    assert len(violations) == 1, violations
    assert "非字面量动态导入站点未登记" in str(violations[0]), violations


def _clean(root: Path) -> None:
    """零违规（边与站点双双为 0）。"""
    assert check_tree(root) == []
    assert check_dynamic_import_sites(root) == []


def _load_mod(body: str) -> dict[str, str]:
    """presentation 层合成文件：``load`` 函数体为 ``body`` 的 ``import_module`` 调用。"""
    return {
        "presentation/adapters/a.py": f"""
            import importlib
            def load():
                {body}
            """,
    }


# ── 首参经常量：禁层边违规 ─────────────────────────────────────────


def test_first_arg_const_import_module_flagged(tmp_path: Path) -> None:
    """``mod = "backend.integration.x"`` 后 ``import_module(mod)`` 报边违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'mod = "backend.integration.x"\n'
            "                return importlib.import_module(mod)"
        ),
    )
    _one_edge(root)


def test_first_arg_const_dunder_import_flagged(tmp_path: Path) -> None:
    """``mod = "backend.integration.x"`` 后 ``__import__(mod)`` 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                def load():
                    mod = "backend.integration.x"
                    return __import__(mod)
                """,
        },
    )
    _one_edge(root)


def test_first_arg_const_alias_call_flagged(tmp_path: Path) -> None:
    """``im = importlib.import_module`` 后 ``im(mod)``（``mod`` 经常量）报边违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            "im = importlib.import_module\n"
            '                mod = "backend.integration.x"\n'
            "                return im(mod)"
        ),
    )
    _one_edge(root)


def test_first_arg_const_getattr_call_flagged(tmp_path: Path) -> None:
    """``getattr(importlib, "import_module")(mod)``（``mod`` 经常量）报边违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'mod = "backend.integration.x"\n'
            '                return getattr(importlib, "import_module")(mod)'
        ),
    )
    _one_edge(root)


def test_first_arg_const_getattr_member_const_flagged(tmp_path: Path) -> None:
    """``getattr(importlib, k)(mod)``（``k = "import_module"``、``mod`` 经常量）报边违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'k = "import_module"\n'
            '                mod = "backend.integration.x"\n'
            "                return getattr(importlib, k)(mod)"
        ),
    )
    _one_edge(root)


def test_first_arg_const_subscript_call_flagged(tmp_path: Path) -> None:
    """``d["im"](mod)``（``d["im"] = importlib.import_module``、``mod`` 经常量）报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                d = {}
                d["im"] = importlib.import_module
                def load():
                    mod = "backend.integration.x"
                    return d["im"](mod)
                """,
        },
    )
    _one_edge(root)


def test_first_arg_const_nested_getattr_flagged(tmp_path: Path) -> None:
    """双重嵌套 ``getattr(self, "g")(importlib, "import_module")(mod)``（``mod`` 经常量）报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.g = getattr
                    def load(self):
                        mod = "backend.integration.x"
                        return getattr(self, "g")(importlib, "import_module")(mod)
                """,
        },
    )
    _one_edge(root)


def test_first_arg_const_relative_flagged(tmp_path: Path) -> None:
    """``mod = "...integration.x"``（相对形）后 ``import_module(mod)`` 报边违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'mod = "...integration.x"\n'
            "                return importlib.import_module(mod)"
        ),
    )
    _one_edge(root)


def test_first_arg_const_use_before_def_flagged(tmp_path: Path) -> None:
    """先用后定：``import_module(mod)`` 写在 ``mod`` 赋值之前，仍按常量值报边违规（全文件单趟近似）。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            "r = importlib.import_module(mod)\n"
            '                mod = "backend.integration.x"\n'
            "                return r"
        ),
    )
    _one_edge(root)


def test_first_arg_const_extra_args_flagged(tmp_path: Path) -> None:
    """``import_module(mod, package="x")``（多余位置参数）仍按首参常量值报边违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'mod = "backend.integration.x"\n'
            '                return importlib.import_module(mod, package="x")'
        ),
    )
    _one_edge(root)


def test_first_arg_const_module_level_flagged(tmp_path: Path) -> None:
    """模块级常量 ``mod = "backend.integration.x"`` 后 ``import_module(mod)`` 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                mod = "backend.integration.x"
                def load():
                    return importlib.import_module(mod)
                """,
        },
    )
    _one_edge(root)


# ── 首参经常量：合法层 / 第三方 / 重绑为合法层 ─────────────────────


def test_first_arg_const_legal_layer_clean(tmp_path: Path) -> None:
    """``mod = "backend.ports.x"``（合法层）后 ``import_module(mod)`` 零违规，不再占登记位。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'mod = "backend.ports.x"\n'
            "                return importlib.import_module(mod)"
        ),
    )
    _clean(root)


def test_first_arg_const_third_party_clean(tmp_path: Path) -> None:
    """``mod = "os"``（第三方）后 ``import_module(mod)`` 零违规，与字面量 ``"os"`` 同款。"""
    root = _write_tree(
        tmp_path,
        _load_mod('mod = "os"\n                return importlib.import_module(mod)'),
    )
    _clean(root)


def test_first_arg_const_rebound_legal_clean(tmp_path: Path) -> None:
    """``mod`` 先禁层后重绑为合法层：按最后一次赋值判定，零违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'mod = "backend.integration.x"\n'
            '                mod = "backend.ports.x"\n'
            "                return importlib.import_module(mod)"
        ),
    )
    _clean(root)


# ── 不在口径内：站点收口 ───────────────────────────────────────────


def test_first_arg_param_is_site(tmp_path: Path) -> None:
    """首参是参数（非常量）：``import_module(name)`` 仍按非字面量站点收口。"""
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
    _one_site(root)


def test_first_arg_rebound_nonconst_is_site(tmp_path: Path) -> None:
    """``mod`` 先禁层后重绑为调用结果：常量记录被清除，仍按非字面量站点收口。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'mod = "backend.integration.x"\n'
            "                mod = get_name()\n"
            "                return importlib.import_module(mod)"
        ),
    )
    _one_site(root)


def test_first_arg_keyword_form_is_site(tmp_path: Path) -> None:
    """关键字形 ``import_module(name=mod)`` 不解析首参，仍按非字面量站点收口。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'mod = "backend.integration.x"\n'
            "                return importlib.import_module(name=mod)"
        ),
    )
    _one_site(root)


# ── 真实树 ──────────────────────────────────────────────────────────


def test_real_tree_has_no_violations() -> None:
    """真实树：首参常量传播后仍零违规（全仓无此类动态导入调用点）。"""
    assert check_tree(_REPO_ROOT) == []


def test_real_tree_nonliteral_sites_equal_allowlist() -> None:
    """真实树非字面量站点集合与白名单键精确相等（ADR-494 同款断言，口径扩展后仍成立）。"""
    sites = list_dynamic_import_sites(_REPO_ROOT)
    nonliteral = {
        (rel, qualname) for rel, qualname, _lineno, literal in sites if not literal
    }
    assert nonliteral == set(DYNAMIC_IMPORT_ALLOWLIST)


# ── 运行时门禁：首参经常量形态不影响 find_spec 拦截 ──────────────────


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
    """子进程：装运行时门禁后导入含首参经常量动态导入的 synth 模块，返回进程结果。"""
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


def test_runtime_guard_blocks_first_arg_const(tmp_path: Path) -> None:
    """子进程：``mod = "synth.integration.secret"`` 后 ``import_module(mod)``
    照常被运行时门禁拦截（exit 3）。"""
    proc = _run_binding_guard_driver(
        tmp_path,
        "import importlib\n"
        'mod = "synth.integration.secret"\n'
        "importlib.import_module(mod)\n",
    )
    assert proc.returncode == 3, proc.stdout + proc.stderr
    assert "BLOCKED" in proc.stdout
    assert "presentation -> integration" in proc.stdout


def test_runtime_guard_allows_first_arg_const_allowed_layer(tmp_path: Path) -> None:
    """子进程：首参经常量指向允许层（同层 presentation）不被拦截（exit 0）。"""
    proc = _run_binding_guard_driver(
        tmp_path,
        "import importlib\n"
        'mod = "synth.presentation.b"\n'
        "importlib.import_module(mod)\n",
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "IMPORT OK" in proc.stdout


# ── 脚本入口 ──────────────────────────────────────────────────────


def test_checker_cli_exit_codes_with_first_arg_const_dirty_tree(
    tmp_path: Path,
) -> None:
    """脚本入口：真实树 exit 0；含首参经常量禁层动态导入的合成树 exit 1 且点名动态导入。"""
    good = subprocess.run(
        [sys.executable, str(_SCRIPT), "--root", str(_REPO_ROOT)],
        capture_output=True,
        text=True,
        timeout=60,
        encoding="utf-8",
        errors="replace",
    )
    assert good.returncode == 0, good.stdout + good.stderr
    assert "分层规则通过（ADR-491/517）" in good.stdout
    root = _write_tree(
        tmp_path,
        _load_mod(
            'mod = "backend.integration.x"\n'
            "                return importlib.import_module(mod)"
        ),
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
