"""ADR-505：分层门禁双重嵌套 getattr 即时调用形收口。

收口 ADR-504 的已知局限：双重嵌套 getattr 即时调用形（``getattr(self,
"g")(importlib, "import_module") (...)``）不在口径内——``_is_getattr_func``
无 Call 分支，字面量与常量形同款 0 条。本轮把执行面 ADR-501 的 Call 形
递归搬到分层门禁（``scripts/check_layering.py``）。

本轮的判定口径（三分法不变）：
- ``_is_getattr_func`` 新增 Call 分支：func 本身是一次返回 getattr 的
  getattr 调用（``getattr(self, "g")`` / ``getattr(builtins, "getattr")``）
  时同样认——每层剥掉一层 Call，AST 严格变小，递归必终止；
- ``_resolve_getattr_dynamic`` 新增成员名 ``"getattr"`` 分支：基是 builtins
  原名或其一元组模块别名时返回 ``"getattr"``（``getattr(builtins,
  "getattr")`` 的返回值就是 getattr 本身）；基不是 builtins（如
  ``getattr(importlib, "getattr")``，运行时即 AttributeError）不认；
- 双重嵌套即时调用形与单层同规则判定：``getattr(self, "g")(importlib,
  "import_module")("...")`` / ``getattr(builtins, "getattr")(importlib,
  "import_module")("...")`` / getattr 别名 ``g`` / 属性形 ``self.g`` /
  下标形 ``d["g"]`` / 常量形（内层成员名 / 外层模块别名 / 外层成员名经常量）
  / 三重嵌套（递归自带）均走边规则；合法层 0 条；成员名不是导入函数时不管；
  成员名 / 目标不可解析时按未解析 getattr 形收口为站点；只取到 getattr
  本身的调用（``getattr(self, "g")(builtins, "getattr")``）不是动态导入，
  不管；赋值链（``im = getattr(self, "g")(importlib, "import_module")`` 后
  ``im(...)`` / ``g2 = getattr(builtins, "getattr")`` 后 ``g2(...)(...)``）
  经 ``_resolve_dynamic_expr`` 的 Call 分支还原，同样走边规则；
- 不在口径内（已知局限，见 ADR-505）：``getattr(f(), "g")(...)(...)`` 的
  三重嵌套目标形（外层调用的目标不是名字）；``self.g`` 未绑定为 getattr
  时的嵌套形（属性绑定表查无此键，不认）；``getattr(il, "getattr")``
  （``il`` 是 importlib 别名，基不是 builtins）；动态导入首参（目标模块名）
  已由 ADR-506 收口（本文件一则对照测试已同步改为断言边违规）；嵌套属性基、
  ``__builtins__`` 下标 / 属性形。

静态契约在改前 HEAD 上必红：探针（hidden_files/probe_adr505_nested.py，
旧口径结果见 hidden_files/probe_adr505_nested_old.out，新口径结果见
hidden_files/probe_adr505_nested.out）实测：N1–N9/N15/N16/N21 旧 0 条、
新为边 1 条；N12/N13/N18 旧 0 条、新为站点 1 条；N10/N11/N14/N17/N19/
N20 旧新均为 0 条。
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


def _loader_self_g(body: str) -> dict[str, str]:
    """``self.g = getattr`` 的 Loader 类 + ``load`` 方法体为 ``body`` 的合成文件。"""
    return {
        "presentation/adapters/a.py": f"""
            import importlib
            class Loader:
                def __init__(self):
                    self.g = getattr
                def load(self):
                    {body}
            """,
    }


# ── 双重嵌套即时调用形：字面量 ─────────────────────────────────────


def test_nested_getattr_attr_binding_literal_flagged(tmp_path: Path) -> None:
    """``getattr(self, "g")(importlib, "import_module")(...)`` 报边违规。"""
    root = _write_tree(
        tmp_path,
        _loader_self_g(
            'return getattr(self, "g")(importlib, "import_module")'
            '("backend.integration.x")'
        ),
    )
    _one_edge(root)


def test_nested_getattr_builtins_literal_flagged(tmp_path: Path) -> None:
    """``getattr(builtins, "getattr")(importlib, "import_module")(...)`` 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import builtins
                import importlib
                def load():
                    return getattr(builtins, "getattr")(importlib, "import_module")("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_nested_getattr_dunder_import_flagged(tmp_path: Path) -> None:
    """``getattr(builtins, "getattr")(builtins, "__import__")(...)`` 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import builtins
                def load():
                    return getattr(builtins, "getattr")(builtins, "__import__")("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_nested_getattr_alias_flagged(tmp_path: Path) -> None:
    """getattr 别名 ``g``：``g(builtins, "getattr")(...)(...)`` 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import builtins
                import importlib
                from builtins import getattr as g
                def load():
                    return g(builtins, "getattr")(importlib, "import_module")("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_nested_getattr_attr_form_flagged(tmp_path: Path) -> None:
    """属性形 ``self.g(builtins, "getattr")(...)(...)``（``self.g = getattr``）报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import builtins
                import importlib
                class Loader:
                    def __init__(self):
                        self.g = getattr
                    def load(self):
                        return self.g(builtins, "getattr")(importlib, "import_module")("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_nested_getattr_subscript_form_flagged(tmp_path: Path) -> None:
    """下标形 ``d["g"](builtins, "getattr")(...)(...)``（``d["g"] = getattr``）报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import builtins
                import importlib
                d = {}
                d["g"] = getattr
                def load():
                    return d["g"](builtins, "getattr")(importlib, "import_module")("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_nested_getattr_subscript_const_key_flagged(tmp_path: Path) -> None:
    """下标形 + 键经常量：``d[k](builtins, "getattr")(...)(...)``（``k = "g"``）报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import builtins
                import importlib
                d = {}
                d["g"] = getattr
                def load():
                    k = "g"
                    return d[k](builtins, "getattr")(importlib, "import_module")("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_nested_getattr_builtins_alias_flagged(tmp_path: Path) -> None:
    """builtins 别名 ``b``：``getattr(b, "getattr")(...)(...)``（``b = builtins``）报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import builtins
                import importlib
                def load():
                    b = builtins
                    return getattr(b, "getattr")(importlib, "import_module")("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_triple_nested_getattr_flagged(tmp_path: Path) -> None:
    """三重嵌套 ``getattr(builtins, "getattr")(builtins, "getattr")(...)(...)``
    报边违规（Call 形递归每层剥掉一层 Call，自带）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import builtins
                import importlib
                def load():
                    return getattr(builtins, "getattr")(builtins, "getattr")(importlib, "import_module")("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


# ── 双重嵌套即时调用形：常量形 ─────────────────────────────────────


def test_nested_getattr_inner_member_const_flagged(tmp_path: Path) -> None:
    """内层成员名经常量：``getattr(self, k)(...)``（``k = "g"``）报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.g = getattr
                    def load(self):
                        k = "g"
                        return getattr(self, k)(importlib, "import_module")("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_nested_getattr_outer_args_const_flagged(tmp_path: Path) -> None:
    """外层参数经常量：``getattr(self, "g")(il, m)(...)``（``il = importlib``，
    ``m = "import_module"``）报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.g = getattr
                    def load(self):
                        il = importlib
                        m = "import_module"
                        return getattr(self, "g")(il, m)("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


# ── 双重嵌套即时调用形：赋值链 ─────────────────────────────────────


def test_nested_getattr_assignment_chain_flagged(tmp_path: Path) -> None:
    """赋值链 ``im = getattr(self, "g")(importlib, "import_module")`` 后 ``im(...)`` 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.g = getattr
                    def load(self):
                        im = getattr(self, "g")(importlib, "import_module")
                        return im("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_nested_getattr_builtins_assignment_chain_flagged(tmp_path: Path) -> None:
    """赋值链 ``g2 = getattr(builtins, "getattr")`` 后 ``g2(...)(...)`` 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import builtins
                import importlib
                def load():
                    g2 = getattr(builtins, "getattr")
                    return g2(importlib, "import_module")("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


# ── 未解析的嵌套形：站点收口 ───────────────────────────────────────


def test_nested_getattr_unresolved_member_is_site(tmp_path: Path) -> None:
    """外层成员名非常量：``getattr(self, "g")(importlib, name)(...)`` → 站点违规 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.g = getattr
                    def load(self, name):
                        return getattr(self, "g")(importlib, name)("backend.integration.x")
                """,
        },
    )
    _one_site(root)


def test_nested_getattr_unresolved_target_is_site(tmp_path: Path) -> None:
    """外层目标不可见：``getattr(self, "g")(foo, "import_module")(...)`` → 站点违规 1 条。"""
    root = _write_tree(
        tmp_path,
        _loader_self_g(
            'return getattr(self, "g")(foo, "import_module")("backend.integration.x")'
        ),
    )
    _one_site(root)


def test_nested_getattr_const_first_arg_flagged(tmp_path: Path) -> None:
    """首参是常量字符串：``getattr(self, "g")(...)(mod)``（``mod = "backend.integration.x"``）
    按解析值走边规则（ADR-506 收口 ADR-505 的已知局限）。"""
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


# ── 不在口径内 / 不管 ───────────────────────────────────────────────


def test_nested_getattr_legal_layer_clean(tmp_path: Path) -> None:
    """合法层：``getattr(self, "g")(...)(...)`` 目标 ``backend.ports.x`` 0 条。"""
    root = _write_tree(
        tmp_path,
        _loader_self_g(
            'return getattr(self, "g")(importlib, "import_module")("backend.ports.x")'
        ),
    )
    _clean(root)


def test_nested_getattr_non_import_member_clean(tmp_path: Path) -> None:
    """外层成员名非导入：``getattr(self, "g")(importlib, "metadata")(...)`` 0 条。"""
    root = _write_tree(
        tmp_path,
        _loader_self_g('return getattr(self, "g")(importlib, "metadata")("x")'),
    )
    _clean(root)


def test_nested_getattr_only_gets_getattr_clean(tmp_path: Path) -> None:
    """只取到 getattr 本身：``getattr(self, "g")(builtins, "getattr")`` 不再调用，0 条。"""
    root = _write_tree(
        tmp_path,
        _loader_self_g('return getattr(self, "g")(builtins, "getattr")'),
    )
    _clean(root)


def test_nested_getattr_triple_target_clean(tmp_path: Path) -> None:
    """三重嵌套目标形：``getattr(f(), "g")(...)(...)``（外层调用的目标不是名字）0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def load(self):
                        return getattr(f(), "g")(importlib, "import_module")("backend.integration.x")
                """,
        },
    )
    _clean(root)


def test_nested_getattr_unbound_attr_clean(tmp_path: Path) -> None:
    """``self.g`` 未绑定为 getattr 时 ``getattr(self, "g")(...)(...)`` 0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def load(self):
                        return getattr(self, "g")(importlib, "import_module")("backend.integration.x")
                """,
        },
    )
    _clean(root)


def test_nested_getattr_importlib_base_clean(tmp_path: Path) -> None:
    """``getattr(il, "getattr")``（``il`` 是 importlib 别名，基不是 builtins）0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                def load():
                    il = importlib
                    return getattr(il, "getattr")(importlib, "import_module")("backend.integration.x")
                """,
        },
    )
    _clean(root)


# ── 真实树 ──────────────────────────────────────────────────────────


def test_real_tree_has_no_violations() -> None:
    """真实树：双重嵌套 getattr 即时调用形收口后仍零违规（全仓无此类动态导入调用点）。"""
    assert check_tree(_REPO_ROOT) == []


def test_real_tree_nonliteral_sites_equal_allowlist() -> None:
    """真实树非字面量站点集合与白名单键精确相等（ADR-494 同款断言，口径扩展后仍成立）。"""
    sites = list_dynamic_import_sites(_REPO_ROOT)
    nonliteral = {
        (rel, qualname) for rel, qualname, _lineno, literal in sites if not literal
    }
    assert nonliteral == set(DYNAMIC_IMPORT_ALLOWLIST)


# ── 运行时门禁：双重嵌套形态不影响 find_spec 拦截 ──────────────────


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
    """子进程：装运行时门禁后导入含双重嵌套动态导入的 synth 模块，返回进程结果。"""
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


def test_runtime_guard_blocks_nested_getattr(tmp_path: Path) -> None:
    """子进程：``getattr(self, "g")(importlib, "import_module")("synth.integration.secret")``
    照常被运行时门禁拦截（exit 3）。"""
    proc = _run_binding_guard_driver(
        tmp_path,
        "import importlib\n"
        "class Loader:\n"
        "    def __init__(self):\n"
        "        self.g = getattr\n"
        "    def load(self):\n"
        '        return getattr(self, "g")(importlib, "import_module")("synth.integration.secret")\n'
        "Loader().load()\n",
    )
    assert proc.returncode == 3, proc.stdout + proc.stderr
    assert "BLOCKED" in proc.stdout
    assert "presentation -> integration" in proc.stdout


def test_runtime_guard_allows_nested_getattr_allowed_layer(tmp_path: Path) -> None:
    """子进程：双重嵌套指向允许层（同层 presentation）不被拦截（exit 0）。"""
    proc = _run_binding_guard_driver(
        tmp_path,
        "import importlib\n"
        "class Loader:\n"
        "    def __init__(self):\n"
        "        self.g = getattr\n"
        "    def load(self):\n"
        '        return getattr(self, "g")(importlib, "import_module")("synth.presentation.b")\n'
        "Loader().load()\n",
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "IMPORT OK" in proc.stdout


# ── 脚本入口 ──────────────────────────────────────────────────────


def test_checker_cli_exit_codes_with_nested_dirty_tree(tmp_path: Path) -> None:
    """脚本入口：真实树 exit 0；含双重嵌套禁层动态导入的合成树 exit 1 且点名动态导入。"""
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
        _loader_self_g(
            'return getattr(self, "g")(importlib, "import_module")'
            '("backend.integration.x")'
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
