"""ADR-516：分层门禁模块别名经属性 / 下标持有收口。

收口 ADR-515 的已知局限（分层门禁同款形态）：模块别名经属性 / 下标持有
（``self.b = importlib`` 后 ``self.b.import_module("...")``）不在分层门禁口径内。
探针（hidden_files/probe_adr516_layering_module_alias_attr.py）实测：
模块别名经常量 18 处（直接调用 / 下标成员形 / 链式名字 / getattr 经模块别名 /
双重嵌套 / 解包绑定）在改前门禁下或为 0 条边违规 + 1 条站点违规（直接调用形）、
或 0 条违规（链式名字 / getattr 经模块别名形，彻底静默），改后逐一报且仅报
1 条边违规、站点 0 条；属性→名字链 1 处旧新均为 1 条边违规（绑定侧早已覆盖）；
合法层 / 第三方目标 2 处旧 1 条站点、新 0 条；非字面量首参 1 处旧新均为 1 条站点；
重绑清除 6 处与未绑定 / 非模块绑定 2 处旧新均为边 0 条、站点 1 条（与未绑定同款）；
不在口径内 6 处新旧一致；真实树新形态 0 处，登记表不用动。运行时门禁不受影响
（任何形态的动态导入在目标首次导入时都走 ``find_spec``，ADR-498 已以子进程
测试锁死嵌套属性基的运行时拦截，本文件不重复）。

本轮的判定口径（``scripts/check_layering.py``，三分法不变）：
- 模块别名表就是属性 / 下标绑定表里值是一元组的条目：``self.b = importlib``
  的键是 ``(("self",), "b")``，值是 ``("importlib",)``；``d["b"] = importlib``
  的键是 ``(("d",), "b")``；``self.obj.b = importlib`` 的键是
  ``(("self", "obj"), "b")``。绑定侧自 ADR-498 起即按此登记（解包 / ``for`` /
  ``with`` / 海象目标经同一条 ``_bind_target`` funnel，同款登记），本轮只补读取侧。
- 新增 ``_resolve_module_alias``：名字 → ``aliases`` 表内一元组；属性 / 下标 →
  其（规范基路径，属性名 / 常量键）在 ``attr_bindings`` / ``sub_bindings`` 里的
  值是一元组模块别名；其余返回 None。
- 读取侧同款经它判定：``_resolve_dynamic_expr``（属性分支：``self.b.import_module`` /
  ``d["b"].import_module`` / ``self.obj.b.import_module`` / ``self.b.__import__``
  与 ``self.b.getattr`` / ``d["b"].getattr``；下标分支：基是属性形时
  ``self.b["import_module"]`` 同款）、``_is_getattr_func``（属性形 getattr：
  ``self.b.getattr`` / ``d["b"].getattr`` 里基解析为 builtins 模块时认）、
  ``_resolve_getattr_dynamic``（目标放宽为名字 / 属性链 / 下标形：
  ``getattr(self.b, "import_module")`` / ``getattr(d["b"], "import_module")`` /
  ``getattr(self.b, "getattr")`` 同款）。
- 模块由成员名定（``import_module`` → importlib、``__import__`` → builtins），
  与单段模块属性形分支同口径，不按基模块校验。
- 可判定字面量（原名、导入别名、赋值别名、解包 / ``for`` / ``with`` / 海象绑定、
  getattr 别名形态、属性 / 下标绑定形态、跨基名别名还原形态、字符串常量传播形态、
  双重嵌套 getattr 即时调用形、首参经常量传播形态或模块别名经属性 / 下标持有形态，
  且首参是字符串字面量）→ 边规则；
- 其余一切动态导入形态（非字面量、绑定别名非字面量、未解析的属性形
  ``foo.import_module(...)``、未解析的下标形
  ``d["import_module"](...)``、未解析的 getattr 形
  ``getattr(foo, "import_module")(...)`` /
  ``getattr(importlib, name)(...)``——字面量也不豁免）→ 站点白名单；
- 与两者无关的调用（``importlib.metadata.version(...)``、
  ``getattr(importlib, "metadata")``、``g(obj, "attr")``、
  未绑定的 ``self.b.import_module(...)`` 除外——属性名是导入函数名时按未解析
  属性形报站点）→ 不管。
- 不在口径内（已知局限，见 ADR-516）：下标在属性路径中间
  （``d["k"].b.import_module``）、三重嵌套目标形
  （``getattr(f(), "g")(...)(...)``）。模块别名经 ``getattr`` 取得
  （``getattr(self, "b").import_module(...)``）、下标形的基本身是下标形
  （``d["b"]["import_module"] (...)`` 与名字形 ``im = d["b"]["import_module"]``）、
  下标形 getattr（``self.b["getattr"](...)``）已由 ADR-517 收口，不再列入本轮局限。

静态契约在改前 HEAD 上必红：模块别名还原缺失时，本文件的
行为测试失败（``git stash push scripts/check_layering.py`` 后复核，
见 ADR-516 §验证）。
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
import textwrap
from pathlib import Path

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
    """恰好 1 条边违规（动态导入），且不计站点。"""
    violations = check_tree(root)
    assert len(violations) == 1, violations
    assert "presentation -> integration" in str(violations[0])
    assert "动态导入" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


def _one_site(root: Path) -> None:
    """恰好 1 条站点违规（未登记），不计边违规。"""
    violations = check_tree(root)
    assert len(violations) == 1, violations
    assert "非字面量动态导入站点未登记" in str(violations[0])


# ── 边规则：模块别名经属性 / 下标持有直接调用 ─────────────────────


def test_module_alias_attr_literal_forbidden(tmp_path: Path) -> None:
    """``self.b = importlib`` 后 ``self.b.import_module(...)`` + 字面量禁层 → 报边违规，且不计站点。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.b = importlib
                    def load(self):
                        return self.b.import_module("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_module_alias_subscript_literal_forbidden(tmp_path: Path) -> None:
    """``d["b"] = importlib`` 后 ``d["b"].import_module(...)`` + 字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self, d):
                        d["b"] = importlib
                    def load(self, d):
                        return d["b"].import_module("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_module_alias_nested_attr_literal_forbidden(tmp_path: Path) -> None:
    """``self.obj.b = importlib`` 后 ``self.obj.b.import_module(...)`` + 字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.obj.b = importlib
                    def load(self):
                        return self.obj.b.import_module("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_module_alias_root_alias_binding_literal_forbidden(tmp_path: Path) -> None:
    """根别名处绑定：``h = self`` 后 ``h.b = importlib``，再 ``h.b.import_module(...)`` + 字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        h = self
                        h.b = importlib
                    def load(self):
                        h = self
                        return h.b.import_module("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_module_alias_dunder_import_literal_forbidden(tmp_path: Path) -> None:
    """``self.b = builtins`` 后 ``self.b.__import__(...)`` + 字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import builtins
                class Loader:
                    def __init__(self):
                        self.b = builtins
                    def load(self):
                        return self.b.__import__("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_module_alias_import_alias_literal_forbidden(tmp_path: Path) -> None:
    """``import importlib as il`` 后 ``self.b = il``，再 ``self.b.import_module(...)`` + 字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib as il
                class Loader:
                    def __init__(self):
                        self.b = il
                    def load(self):
                        return self.b.import_module("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_module_alias_name_chain_binding_literal_forbidden(tmp_path: Path) -> None:
    """别名链：``b = importlib`` 后 ``self.b = b``，再 ``self.b.import_module(...)`` + 字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        b = importlib
                        self.b = b
                    def load(self):
                        return self.b.import_module("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_module_alias_other_module_attr_literal_forbidden(tmp_path: Path) -> None:
    """经其他模块属性取得：``mod.holder.b = importlib`` 后 ``mod.holder.b.import_module(...)`` + 字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self, mod):
                        mod.holder.b = importlib
                    def load(self, mod):
                        return mod.holder.b.import_module("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


# ── 边规则：下标成员形 / 链式名字 ───────────────────────────────────


def test_module_alias_subscript_member_call_literal_forbidden(tmp_path: Path) -> None:
    """下标成员调用形：``self.b["import_module"]("...")`` + 字面量禁层 → 报边违规（旧为站点违规）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.b = importlib
                    def load(self):
                        return self.b["import_module"]("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_module_alias_nested_subscript_member_call_literal_forbidden(
    tmp_path: Path,
) -> None:
    """嵌套下标成员调用形：``self.obj.b["import_module"]("...")`` + 字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.obj.b = importlib
                    def load(self):
                        return self.obj.b["import_module"]("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_chain_name_via_module_alias_attr_flagged(tmp_path: Path) -> None:
    """链式名字：``im = self.b.import_module`` 后 ``im(...)`` + 字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.b = importlib
                    def load(self):
                        im = self.b.import_module
                        return im("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_chain_name_via_module_alias_subscript_flagged(tmp_path: Path) -> None:
    """链式名字（下标基）：``im = d["b"].import_module`` 后 ``im(...)`` + 字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self, d):
                        d["b"] = importlib
                    def load(self, d):
                        im = d["b"].import_module
                        return im("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_chain_name_via_module_alias_subscript_member_flagged(tmp_path: Path) -> None:
    """链式名字（下标成员形）：``im = self.b["import_module"]`` 后 ``im(...)`` + 字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.b = importlib
                    def load(self):
                        im = self.b["import_module"]
                        return im("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


# ── 边规则：getattr 经模块别名 ──────────────────────────────────────


def test_getattr_via_module_alias_attr_flagged(tmp_path: Path) -> None:
    """``getattr(self.b, "import_module")(...)`` + 字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.b = importlib
                    def load(self):
                        return getattr(self.b, "import_module")("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_getattr_via_module_alias_subscript_flagged(tmp_path: Path) -> None:
    """``getattr(d["b"], "import_module")(...)`` + 字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self, d):
                        d["b"] = importlib
                    def load(self, d):
                        return getattr(d["b"], "import_module")("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_getattr_via_module_alias_nested_attr_flagged(tmp_path: Path) -> None:
    """``getattr(self.obj.b, "import_module")(...)``（嵌套属性基）+ 字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.obj.b = importlib
                    def load(self):
                        return getattr(self.obj.b, "import_module")("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_module_alias_getattr_attr_flagged(tmp_path: Path) -> None:
    """``self.b.getattr(importlib, "import_module")(...)``（``self.b`` 是 builtins 别名）+ 字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                import builtins
                class Loader:
                    def __init__(self):
                        self.b = builtins
                    def load(self):
                        return self.b.getattr(importlib, "import_module")("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_module_alias_getattr_subscript_flagged(tmp_path: Path) -> None:
    """``d["b"].getattr(importlib, "import_module")(...)``（``d["b"]`` 是 builtins 别名）+ 字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                import builtins
                class Loader:
                    def __init__(self, d):
                        d["b"] = builtins
                    def load(self, d):
                        return d["b"].getattr(importlib, "import_module")("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_double_nested_getattr_via_module_alias_flagged(tmp_path: Path) -> None:
    """双重嵌套：``getattr(self.b, "getattr")(importlib, "import_module")(...)``（``self.b`` 是 builtins 别名）+ 字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                import builtins
                class Loader:
                    def __init__(self):
                        self.b = builtins
                    def load(self):
                        return getattr(self.b, "getattr")(importlib, "import_module")("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


# ── 边规则：属性→名字链（绑定侧早已覆盖，回归锁定）─────────────────


def test_attr_to_name_chain_via_module_alias_flagged(tmp_path: Path) -> None:
    """``h = self.b`` 后 ``h.import_module(...)`` + 字面量禁层 → 报边违规（旧门禁已报，本轮只作回归锁定）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.b = importlib
                    def load(self):
                        h = self.b
                        return h.import_module("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


# ── 边规则：其余绑定形态 ────────────────────────────────────────────


def test_module_alias_unpack_flagged(tmp_path: Path) -> None:
    """解包绑定：``self.b, _ = importlib, None`` 后 ``self.b.import_module(...)`` + 字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.b, _ = importlib, None
                    def load(self):
                        return self.b.import_module("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_module_alias_for_flagged(tmp_path: Path) -> None:
    """``for self.b in [importlib]:`` 后 ``self.b.import_module(...)`` + 字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def load(self):
                        for self.b in [importlib]:
                            return self.b.import_module("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_module_alias_with_flagged(tmp_path: Path) -> None:
    """``with importlib as self.b:`` 后 ``self.b.import_module(...)`` + 字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def load(self):
                        with importlib as self.b:
                            return self.b.import_module("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_module_alias_walrus_flagged(tmp_path: Path) -> None:
    """海象 + 别名链：``(b := importlib)`` 后 ``self.b = b``，再 ``self.b.import_module(...)`` + 字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        (b := importlib)
                        self.b = b
                    def load(self):
                        return self.b.import_module("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


# ── 边规则：常量传播经模块别名 ──────────────────────────────────────


def test_module_alias_first_arg_const_flagged(tmp_path: Path) -> None:
    """首参经常量：``mod = "backend.integration.x"`` 后 ``self.b.import_module(mod)`` → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.b = importlib
                    def load(self):
                        mod = "backend.integration.x"
                        return self.b.import_module(mod)
                """,
        },
    )
    _one_edge(root)


def test_getattr_member_const_via_module_alias_flagged(tmp_path: Path) -> None:
    """成员名经常量：``k = "import_module"`` 后 ``getattr(self.b, k)(...)`` + 字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.b = importlib
                    def load(self):
                        k = "import_module"
                        return getattr(self.b, k)("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_module_alias_subscript_member_const_key_flagged(tmp_path: Path) -> None:
    """下标键经常量：``k = "import_module"`` 后 ``self.b[k](...)`` + 字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.b = importlib
                    def load(self):
                        k = "import_module"
                        return self.b[k]("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


# ── 重绑清除语义 ────────────────────────────────────────────────────


def test_module_alias_rebind_to_os_clears(tmp_path: Path) -> None:
    """``self.b = importlib`` 后重绑为 ``os``：模块别名绑定清除，调用退回未解析属性形——边违规 0 条、站点违规 1 条（与未绑定同款）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                import os
                class Loader:
                    def __init__(self):
                        self.b = importlib
                        self.b = os
                    def load(self):
                        return self.b.import_module("backend.integration.x")
                """,
        },
    )
    _one_site(root)


def test_module_alias_middle_rebind_clears(tmp_path: Path) -> None:
    """中间 ``self.obj`` 重绑后，旧嵌套绑定 ``self.obj.b`` 失效——边违规 0 条、站点违规 1 条（与未绑定同款）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.obj.b = importlib
                        self.obj = other
                    def load(self):
                        return self.obj.b.import_module("backend.integration.x")
                """,
        },
    )
    _one_site(root)


def test_module_alias_root_rebind_clears(tmp_path: Path) -> None:
    """根名 ``self`` 重绑后，以 ``self`` 为根的全部模块别名绑定失效——边违规 0 条、站点违规 1 条（与未绑定同款）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.b = importlib
                        self = other
                    def load(self):
                        return self.b.import_module("backend.integration.x")
                """,
        },
    )
    _one_site(root)


def test_module_alias_nested_attr_rebind_clears_only_key(tmp_path: Path) -> None:
    """``self.obj.b`` 重绑为 ``os`` 只清该键——边违规 0 条、站点违规 1 条（与未绑定同款）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                import os
                class Loader:
                    def __init__(self):
                        self.obj.b = importlib
                        self.obj.b = os
                    def load(self):
                        return self.obj.b.import_module("backend.integration.x")
                """,
        },
    )
    _one_site(root)


def test_module_alias_delete_clears(tmp_path: Path) -> None:
    """``del self.b`` 后调用——边违规 0 条、站点违规 1 条（与未绑定同款）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.b = importlib
                        del self.b
                    def load(self):
                        return self.b.import_module("backend.integration.x")
                """,
        },
    )
    _one_site(root)


def test_module_alias_subscript_nonconst_key_clears(tmp_path: Path) -> None:
    """下标键非常量：``d[k] = print``（``k`` 是参数）清掉该基路径的下标模块别名绑定，之后 ``d["b"].import_module(...)``——边违规 0 条、站点违规 1 条（与未绑定同款）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self, d, k):
                        d["b"] = importlib
                        d[k] = print
                    def load(self, d):
                        return d["b"].import_module("backend.integration.x")
                """,
        },
    )
    _one_site(root)


# ── 放行 ────────────────────────────────────────────────────────────


def test_module_alias_allowed_layer_is_clean(tmp_path: Path) -> None:
    """合法层：``self.b.import_module("backend.ports.x")``（presentation 可导入 ports）→ 0 条违规（旧门禁报 1 条站点，本轮不再占登记位）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.b = importlib
                    def load(self):
                        return self.b.import_module("backend.ports.x")
                """,
        },
    )
    assert check_tree(root) == []
    assert check_dynamic_import_sites(root) == []


def test_module_alias_third_party_is_clean(tmp_path: Path) -> None:
    """第三方目标：``self.b.import_module("os")`` → 0 条违规（旧门禁报 1 条站点，本轮不再占登记位）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.b = importlib
                    def load(self):
                        return self.b.import_module("os")
                """,
        },
    )
    assert check_tree(root) == []
    assert check_dynamic_import_sites(root) == []


def test_getattr_via_module_alias_non_dangerous_clean(tmp_path: Path) -> None:
    """成员名非导入：``getattr(self.b, "metadata")(...)`` → 0 条违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.b = importlib
                    def load(self):
                        return getattr(self.b, "metadata")("backend.integration.x")
                """,
        },
    )
    assert check_tree(root) == []
    assert check_dynamic_import_sites(root) == []


def test_module_alias_unbound_is_site(tmp_path: Path) -> None:
    """未绑定：``self.b.import_module(...)``（``self.b`` 从未绑定）→ 站点违规 1 条，字面量也不豁免。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                class Loader:
                    def load(self):
                        return self.b.import_module("backend.integration.x")
                """,
        },
    )
    _one_site(root)


def test_module_alias_non_module_binding_is_site(tmp_path: Path) -> None:
    """非模块绑定：``self.b = os`` 后 ``self.b.import_module(...)`` → 站点违规 1 条（与未绑定同款）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import os
                class Loader:
                    def __init__(self):
                        self.b = os
                    def load(self):
                        return self.b.import_module("backend.integration.x")
                """,
        },
    )
    _one_site(root)


# ── 站点 ────────────────────────────────────────────────────────────


def test_module_alias_nonliteral_is_site(tmp_path: Path) -> None:
    """``self.b.import_module(name)``（变量名参数）→ 站点违规 1 条（未登记），不计边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.b = importlib
                    def load(self, name):
                        return self.b.import_module(name)
                """,
        },
    )
    _one_site(root)


# ── 不在口径内 ──────────────────────────────────────────────────────


def test_subscript_mid_path_out_of_scope(tmp_path: Path) -> None:
    """下标在属性路径中间（``d["k"].b.import_module(...)``）不在口径内：仍按未解析属性形报站点 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self, d):
                        d["k"].b = importlib
                    def load(self, d):
                        return d["k"].b.import_module("backend.integration.x")
                """,
        },
    )
    _one_site(root)


def test_triple_nested_target_out_of_scope(tmp_path: Path) -> None:
    """三重嵌套目标形（``getattr(f(), "g")(...)(...)``，外层调用的目标不是名字）不在口径内：静态门禁放行。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                def f():
                    return getattr(f(), "g")(importlib, "import_module")("backend.integration.x")
                """,
        },
    )
    assert check_tree(root) == []
    assert check_dynamic_import_sites(root) == []


def test_getattr_self_member_out_of_scope(tmp_path: Path) -> None:
    """模块别名经 ``getattr`` 取得（``getattr(self, "b").import_module(...)``）已入 ADR-517 口径：报 1 条边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.b = importlib
                    def load(self):
                        return getattr(self, "b").import_module("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_subscript_base_subscript_call_out_of_scope(tmp_path: Path) -> None:
    """下标形的基本身是下标形（``d["b"]["import_module"] (...)``）已入 ADR-517 口径：报 1 条边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self, d):
                        d["b"] = importlib
                    def load(self, d):
                        return d["b"]["import_module"]("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_subscript_base_subscript_name_out_of_scope(tmp_path: Path) -> None:
    """下标形名字形（``im = d["b"]["import_module"]`` 后 ``im(...)``）已入 ADR-517 口径：报 1 条边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self, d):
                        d["b"] = importlib
                    def load(self, d):
                        im = d["b"]["import_module"]
                        return im("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_subscript_getattr_out_of_scope(tmp_path: Path) -> None:
    """下标形 getattr（``self.b["getattr"](importlib, "import_module")(...)``）已入 ADR-517 口径：报 1 条边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                import builtins
                class Loader:
                    def __init__(self):
                        self.b = builtins
                    def load(self):
                        return self.b["getattr"](importlib, "import_module")("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


# ── 真实树 ──────────────────────────────────────────────────────────


def test_real_tree_has_no_violations() -> None:
    """真实树：模块别名经属性 / 下标持有口径扩展后仍零违规（全仓无此类动态导入调用点）。"""
    assert check_tree(_REPO_ROOT) == []


def test_real_tree_nonliteral_sites_equal_allowlist() -> None:
    """真实树非字面量站点集合与白名单键精确相等（ADR-494 同款断言，口径扩展后仍成立）。"""
    sites = list_dynamic_import_sites(_REPO_ROOT)
    nonliteral = {
        (rel, qualname) for rel, qualname, _lineno, literal in sites if not literal
    }
    assert nonliteral == set(DYNAMIC_IMPORT_ALLOWLIST)


# ── 脚本入口 ──────────────────────────────────────────────────────


def test_checker_cli_exit_codes_with_module_alias_dirty_tree(tmp_path: Path) -> None:
    """脚本入口：真实树 exit 0（“分层规则通过（ADR-491/517）”）；含模块别名字面量禁层的合成树 exit 1 且点名动态导入。"""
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
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.b = importlib
                    def load(self):
                        return self.b.import_module("backend.integration.x")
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
