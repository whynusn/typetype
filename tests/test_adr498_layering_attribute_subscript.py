"""ADR-498：属性/下标目标动态导入——分层门禁的口径扩展。

收口 ADR-497 的已知局限：属性 / 下标目标（``self.im = …`` 后
``self.im("...")``）不在调用形态口径内。探针（ADR-498 §背景）实测：
8 种属性 / 下标形态在改前门禁下全部 0 违规——与 ADR-495/496/497 的
盲区同款；运行时门禁则不受影响（任何形态的动态导入在目标首次导入时
都走 ``find_spec``，本文件以子进程测试锁死该结论，运行时门禁一字未动）。

本轮的判定口径（``scripts/check_layering.py``，三分法不变）：
- 可判定字面量（原名、导入别名、赋值别名、解包 / ``for`` / ``with`` /
  海象绑定、getattr 别名形态或属性 / 下标绑定形态还原后是
  ``import_module`` / ``__import__``，且首参是字符串字面量）→ 边规则；
- 其余一切动态导入形态（非字面量、绑定别名非字面量、未解析的属性形
  ``foo.import_module(...)``、未解析的下标形
  ``d["import_module"](...)``、未解析的 getattr 形
  ``getattr(foo, "import_module")(...)`` /
  ``getattr(importlib, name)(...)``——字面量也不豁免）→ 站点白名单；
- 与两者无关的调用（``importlib.metadata.version(...)``、
  ``getattr(importlib, "metadata")``、``g(obj, "attr")``、
  未绑定的 ``self.im(...)`` / ``d["im"](...)`` /
  ``getattr(self, "im")(...)`` 等）→ 不管。
- 绑定收集按源码顺序进行：后绑覆盖先绑，重绑为非导入值时清除绑定
  （``self.im = lambda s: None`` 之后 ``self.im("...")`` 不再是动态
  导入；基名本身被重绑时清掉该基的全部属性 / 下标绑定；下标键非常量
  时清掉该基的全部下标绑定；属性 / 下标被重绑时只清该键）。
- 属性绑定按（基名，属性名）建表，下标绑定按（基名，常量键）建表；
  链式 ``im2 = self.im`` 经名字绑定还原；``getattr(self, "im")``
  （成员名是属性绑定名）与 ``self.g(importlib, "import_module")``
  （``self.g`` 绑定为 getattr 本身）同样还原。
- 不在口径内（已知局限，见 ADR-498）：下标调用键非常量（``d[k](…)``）、
  ``getattr(<基>, <非常量>)(…)``、经其他模块属性取得的导入函数
  （``mod.holder.im``，ADR-514 已收口）；嵌套属性基
  （``self.obj.im = …``）已由 ADR-514 收口，不再列入本轮局限。

静态契约在改前 HEAD 上必红：属性 / 下标形态解析缺失时，本文件的
行为测试失败（``git stash push scripts/check_layering.py`` 后复核，
见 ADR-498 §验证）。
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


# ── 边规则：属性目标字面量 ──────────────────────────────────────────


def test_class_self_attr_literal_forbidden(tmp_path: Path) -> None:
    """类属性 ``self.im = importlib.import_module``（``__init__`` 绑定、另一方法调用）+ 字面量禁层 → 报边违规，且不计站点。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.im = importlib.import_module
                    def load(self):
                        return self.im("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert "动态导入" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


def test_module_attr_literal_forbidden(tmp_path: Path) -> None:
    """模块级 ``holder.im = importlib.import_module`` + 字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Holder: pass
                holder = Holder()
                holder.im = importlib.import_module
                def load():
                    return holder.im("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert "动态导入" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


def test_func_local_attr_literal_forbidden(tmp_path: Path) -> None:
    """函数内 ``holder.im = importlib.import_module`` + 字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Holder: pass
                def load():
                    holder = Holder()
                    holder.im = importlib.import_module
                    return holder.im("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert "动态导入" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


def test_self_dunder_import_literal_forbidden(tmp_path: Path) -> None:
    """``self.imp = __import__`` + 字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                class Loader:
                    def __init__(self):
                        self.imp = __import__
                    def load(self):
                        return self.imp("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert "动态导入" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


def test_attr_importlib_member_alias_literal_forbidden(tmp_path: Path) -> None:
    """``holder.im = il.import_module``（``il`` 是 importlib 模块别名）+ 字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib as il
                class Holder: pass
                holder = Holder()
                holder.im = il.import_module
                def load():
                    return holder.im("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert "动态导入" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


def test_attr_chain_literal_forbidden(tmp_path: Path) -> None:
    """链式 ``im2 = self.im`` 后 ``im2("...")`` 字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.im = importlib.import_module
                    def load(self):
                        im2 = self.im
                        return im2("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert "动态导入" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


def test_for_attr_target_literal_forbidden(tmp_path: Path) -> None:
    """``for self.im in [importlib.import_module]:`` + 字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def load(self):
                        for self.im in [importlib.import_module]:
                            return self.im("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert "动态导入" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


def test_with_attr_target_literal_forbidden(tmp_path: Path) -> None:
    """``with importlib.import_module as self.im:`` + 字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def load(self):
                        with importlib.import_module as self.im:
                            return self.im("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert "动态导入" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


# ── 边规则：下标目标字面量 ──────────────────────────────────────────


def test_subscript_literal_forbidden(tmp_path: Path) -> None:
    """``d["im"] = importlib.import_module`` + 字面量禁层 → 报边违规，且不计站点。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                d = {}
                d["im"] = importlib.import_module
                def load():
                    return d["im"]("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert "动态导入" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


def test_subscript_getattr_member_literal_forbidden(tmp_path: Path) -> None:
    """``d["im"] = getattr(importlib, "import_module")`` + 字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                d = {}
                d["im"] = getattr(importlib, "import_module")
                def load():
                    return d["im"]("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert "动态导入" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


# ── 边规则：getattr 经属性绑定 ──────────────────────────────────────


def test_getattr_via_attr_literal_forbidden(tmp_path: Path) -> None:
    """``getattr(self, "im")("...")``（``self.im`` 绑定为动态导入）字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.im = importlib.import_module
                    def load(self):
                        return getattr(self, "im")("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert "动态导入" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


def test_getattr_bound_attr_literal_forbidden(tmp_path: Path) -> None:
    """``self.g = getattr`` 后 ``self.g(importlib, "import_module")("...")`` 字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.g = getattr
                    def load(self):
                        return self.g(importlib, "import_module")("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert "动态导入" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


# ── 边规则：放行形态 ────────────────────────────────────────────────


def test_attr_alias_literal_allowed_layer_is_clean(tmp_path: Path) -> None:
    """属性别名字面量指向允许层（ports）→ 边规则与站点检查均放行。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.im = importlib.import_module
                    def load(self):
                        return self.im("backend.ports.x")
                """,
        },
    )
    assert check_tree(root) == []


def test_attr_alias_literal_third_party_is_clean(tmp_path: Path) -> None:
    """属性别名字面量指向第三方模块 → 不管（非 backend 目标）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.im = importlib.import_module
                    def load(self):
                        return self.im("json")
                """,
        },
    )
    assert check_tree(root) == []


def test_attr_rebind_clears_binding(tmp_path: Path) -> None:
    """``self.im`` 重绑为非导入值后 ``self.im("...")`` 不再是动态导入：边规则与站点检查均放行。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.im = importlib.import_module
                        self.im = lambda s: None
                    def load(self):
                        return self.im("backend.integration.x")
                """,
        },
    )
    assert check_tree(root) == []
    assert check_dynamic_import_sites(root) == []


def test_subscript_rebind_clears_binding(tmp_path: Path) -> None:
    """``d["im"]`` 重绑为非导入值后 ``d["im"]("...")`` 不再是动态导入。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                d = {}
                d["im"] = importlib.import_module
                d["im"] = len
                def load():
                    return d["im"]("backend.integration.x")
                """,
        },
    )
    assert check_tree(root) == []
    assert check_dynamic_import_sites(root) == []


def test_base_rebind_clears_attr_bindings(tmp_path: Path) -> None:
    """基名本身被重绑（``holder = Holder()``）后 ``holder.im("...")`` 不再是动态导入。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Holder: pass
                holder = Holder()
                holder.im = importlib.import_module
                holder = Holder()
                def load():
                    return holder.im("backend.integration.x")
                """,
        },
    )
    assert check_tree(root) == []
    assert check_dynamic_import_sites(root) == []


def test_nonconstant_subscript_key_clears_bindings(tmp_path: Path) -> None:
    """下标键非常量的赋值（``d[k] = len``）清掉该基的下标绑定：之后 ``d["im"]("...")`` 不再是动态导入。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                d = {}
                d["im"] = importlib.import_module
                def load(k):
                    d[k] = len
                    return d["im"]("backend.integration.x")
                """,
        },
    )
    assert check_tree(root) == []
    assert check_dynamic_import_sites(root) == []


def test_unbound_attr_call_is_clean(tmp_path: Path) -> None:
    """未绑定的 ``self.im(...)`` 不是动态导入：边规则与站点检查均放行。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                class Loader:
                    def load(self):
                        return self.im("backend.integration.x")
                """,
        },
    )
    assert check_tree(root) == []
    assert check_dynamic_import_sites(root) == []


def test_unbound_getattr_via_attr_is_clean(tmp_path: Path) -> None:
    """未绑定的 ``getattr(self, "im")(...)`` 不是动态导入（成员名不是导入函数名）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                class Loader:
                    def load(self):
                        return getattr(self, "im")("backend.integration.x")
                """,
        },
    )
    assert check_tree(root) == []
    assert check_dynamic_import_sites(root) == []


def test_nested_attr_base_out_of_scope(tmp_path: Path) -> None:
    """嵌套属性基 ``self.obj.im = …`` 后 ``self.obj.im(...)`` 已入 ADR-514 口径：报 1 条边违规（字面量禁层），且不计站点。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Holder: pass
                class Loader:
                    def __init__(self):
                        self.obj = Holder()
                        self.obj.im = importlib.import_module
                    def load(self):
                        return self.obj.im("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert "动态导入" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


def test_nonconstant_subscript_call_out_of_scope(tmp_path: Path) -> None:
    """下标调用键非常量（``d[k](…)``）不在口径内：已知局限，静态门禁放行。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                d = {}
                d["im"] = importlib.import_module
                def load(k):
                    return d[k]("backend.integration.x")
                """,
        },
    )
    assert check_tree(root) == []
    assert check_dynamic_import_sites(root) == []


# ── 站点白名单 ──────────────────────────────────────────────────────


def test_attr_nonliteral_is_site(tmp_path: Path) -> None:
    """``self.im(name)``（变量名参数）→ 站点违规 1 条（未登记），不计边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.im = importlib.import_module
                    def load(self, name):
                        return self.im(name)
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "非字面量动态导入站点未登记" in str(violations[0])


def test_subscript_nonliteral_is_site(tmp_path: Path) -> None:
    """``d["im"](name)``（变量名参数）→ 站点违规 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                d = {}
                d["im"] = importlib.import_module
                def load(name):
                    return d["im"](name)
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "非字面量动态导入站点未登记" in str(violations[0])


def test_getattr_via_attr_nonliteral_is_site(tmp_path: Path) -> None:
    """``getattr(self, "im")(name)``（变量名参数）→ 站点违规 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.im = importlib.import_module
                    def load(self, name):
                        return getattr(self, "im")(name)
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "非字面量动态导入站点未登记" in str(violations[0])


def test_getattr_bound_attr_nonconstant_member_is_site(tmp_path: Path) -> None:
    """``self.g(importlib, name)(...)``（``self.g`` 是 getattr、成员名非常量）→ 站点违规 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.g = getattr
                    def load(self, name):
                        return self.g(importlib, name)("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "非字面量动态导入站点未登记" in str(violations[0])


def test_unresolved_subscript_literal_is_site(tmp_path: Path) -> None:
    """未解析的下标形 ``d["import_module"]("...")``（``d["import_module"]`` 未绑定）→ 站点违规 1 条，字面量也不豁免。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                d = {}
                def load():
                    return d["import_module"]("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "非字面量动态导入站点未登记" in str(violations[0])


# ── 真实树 ──────────────────────────────────────────────────────────


def test_real_tree_has_no_violations() -> None:
    """真实树：属性/下标形态口径扩展后仍零违规（全仓无此类动态导入调用点）。"""
    assert check_tree(_REPO_ROOT) == []


def test_real_tree_nonliteral_sites_equal_allowlist() -> None:
    """真实树非字面量站点集合与白名单键精确相等（ADR-494 同款断言，口径扩展后仍成立）。"""
    sites = list_dynamic_import_sites(_REPO_ROOT)
    nonliteral = {
        (rel, qualname) for rel, qualname, _lineno, literal in sites if not literal
    }
    assert nonliteral == set(DYNAMIC_IMPORT_ALLOWLIST)


# ── 运行时门禁：属性/下标形态不影响 find_spec 拦截 ──────────────────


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
    """子进程：装运行时门禁后导入含属性/下标形态动态导入的 synth 模块，返回进程结果。"""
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


def test_runtime_guard_blocks_self_attr_alias(tmp_path: Path) -> None:
    """子进程：类属性别名 ``self.im("synth.integration.secret")`` 照常被运行时门禁拦截（exit 3）。"""
    proc = _run_binding_guard_driver(
        tmp_path,
        "import importlib\n"
        "class Loader:\n"
        "    def __init__(self):\n"
        "        self.im = importlib.import_module\n"
        "    def load(self):\n"
        '        return self.im("synth.integration.secret")\n'
        "Loader().load()\n",
    )
    assert proc.returncode == 3, proc.stdout + proc.stderr
    assert "BLOCKED" in proc.stdout
    assert "presentation -> integration" in proc.stdout


def test_runtime_guard_blocks_subscript_alias(tmp_path: Path) -> None:
    """子进程：下标别名 ``d["im"]("synth.integration.secret")`` 同样被拦截。"""
    proc = _run_binding_guard_driver(
        tmp_path,
        "import importlib\n"
        "d = {}\n"
        'd["im"] = importlib.import_module\n'
        'X = d["im"]("synth.integration.secret")\n',
    )
    assert proc.returncode == 3, proc.stdout + proc.stderr
    assert "BLOCKED" in proc.stdout
    assert "presentation -> integration" in proc.stdout


def test_runtime_guard_blocks_getattr_via_attr(tmp_path: Path) -> None:
    """子进程：``getattr(self, "im")("synth.integration.secret")`` 同样被拦截。"""
    proc = _run_binding_guard_driver(
        tmp_path,
        "import importlib\n"
        "class Loader:\n"
        "    def __init__(self):\n"
        "        self.im = importlib.import_module\n"
        "    def load(self):\n"
        '        return getattr(self, "im")("synth.integration.secret")\n'
        "Loader().load()\n",
    )
    assert proc.returncode == 3, proc.stdout + proc.stderr
    assert "BLOCKED" in proc.stdout
    assert "presentation -> integration" in proc.stdout


def test_runtime_guard_blocks_getattr_bound_attr(tmp_path: Path) -> None:
    """子进程：``self.g(importlib, "import_module")("synth.integration.secret")`` 同样被拦截。"""
    proc = _run_binding_guard_driver(
        tmp_path,
        "import importlib\n"
        "class Loader:\n"
        "    def __init__(self):\n"
        "        self.g = getattr\n"
        "    def load(self):\n"
        '        return self.g(importlib, "import_module")("synth.integration.secret")\n'
        "Loader().load()\n",
    )
    assert proc.returncode == 3, proc.stdout + proc.stderr
    assert "BLOCKED" in proc.stdout
    assert "presentation -> integration" in proc.stdout


def test_runtime_guard_blocks_nested_attr_base(tmp_path: Path) -> None:
    """子进程：嵌套属性基 ``self.obj.im("synth.integration.secret")``（静态自 ADR-514 起同样报边违规）同样被运行时门禁拦截——运行时是静态的纵深补充。"""
    proc = _run_binding_guard_driver(
        tmp_path,
        "import importlib\n"
        "class Holder: pass\n"
        "class Loader:\n"
        "    def __init__(self):\n"
        "        self.obj = Holder()\n"
        "        self.obj.im = importlib.import_module\n"
        "    def load(self):\n"
        '        return self.obj.im("synth.integration.secret")\n'
        "Loader().load()\n",
    )
    assert proc.returncode == 3, proc.stdout + proc.stderr
    assert "BLOCKED" in proc.stdout
    assert "presentation -> integration" in proc.stdout


def test_runtime_guard_allows_self_attr_alias_allowed_layer(tmp_path: Path) -> None:
    """子进程：类属性别名指向允许层（同层 presentation）不被拦截（exit 0）。"""
    proc = _run_binding_guard_driver(
        tmp_path,
        "import importlib\n"
        "class Loader:\n"
        "    def __init__(self):\n"
        "        self.im = importlib.import_module\n"
        "    def load(self):\n"
        '        return self.im("synth.presentation.b")\n'
        "Loader().load()\n",
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "IMPORT OK" in proc.stdout


# ── 脚本入口 ──────────────────────────────────────────────────────


def test_checker_cli_exit_codes_with_attr_dirty_tree(tmp_path: Path) -> None:
    """脚本入口：真实树 exit 0；含类属性别名字面量禁层的合成树 exit 1 且点名动态导入。"""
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
                class Loader:
                    def __init__(self):
                        self.im = importlib.import_module
                    def load(self):
                        return self.im("backend.integration.x")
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
