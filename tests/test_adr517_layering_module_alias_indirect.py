"""ADR-517：分层门禁模块别名经 getattr / 下标间接取得收口。

收口 ADR-516 的已知局限：模块别名经 ``getattr`` 取得
（``getattr(self, "b").import_module(...)``）、下标形的基本身是下标形
（``d["b"]["import_module"] (...)`` 与名字形 ``im = d["b"]["import_module"]``）、
下标形 getattr（``self.b["getattr"](...)``）不在分层门禁口径内。
探针（hidden_files/probe_adr517_layering_module_alias_indirect.py）实测：
模块别名经 getattr 取得 9 处（直接调用 / 嵌套属性基 / 根别名 / ``__import__`` /
成员名经常量 / getattr 经模块别名 / 双重嵌套经模块别名 / 名字链 ×2）在改前门禁下
均为 0 条边违规（8 处带 1 条站点、双重嵌套经模块别名 1 处彻底静默），改后逐一报
且仅报 1 条边违规、站点 0 条；下标基下标形 5 处（直接调用 / 名字形 / ``__import__`` /
下标键经常量 / Call 基下标成员形）改前均为 0 条边违规（4 处带 1 条站点、名字形 1 处
彻底静默），改后逐一报 1 条边违规；下标形 getattr 5 处（属性形 / 下标形 / 名字形 /
单段下标形 / 别名下标形）改前全部 0 条违规（彻底静默），改后逐一报 1 条边违规；
合法层 / 第三方 2 处旧 1 条站点、新 0 条；成员名非导入 1 处旧新均为 0 条；
重绑清除 3 处与未绑定 / 非模块绑定 2 处旧新均为边 0 条、站点 1 条（与未绑定同款）；
非字面量首参 2 处旧新均为 1 条站点；不在口径内 6 处新旧一致；先用后定 1 处旧 0 条边 +
1 条站点、新 1 条边违规（与既有属性 / 名字绑定同款：绑定收集先行、检查用终表，
文件内任何位置的绑定对全文件调用可见；只有常量名字链传播才是单趟快照语义，
先用后定不传播，ADR-507）；回归锁定 2 处（``getattr(self, "b")`` 返回导入函数本身
旧新均为 1 条边违规；import 别名 + getattr 取得旧 0 条边 + 1 条站点、新 1 条边违规）；
真实树新形态 0 处，登记表不用动。运行时门禁不受影响（任何形态的动态导入在目标首次
导入时都走 ``find_spec``，ADR-498 已以子进程测试锁死嵌套属性基的运行时拦截，
本文件不重复）。

本轮的判定口径（``scripts/check_layering.py``，三分法不变）：
- 绑定侧一字不动：``self.b = importlib`` / ``d["b"] = importlib`` 自 ADR-498 起
  即登记为属性 / 下标绑定表里的一元组模块别名；本轮只补读取侧。
- 新增 ``_resolve_getattr_module``：``getattr(<目标>, <成员>)`` 在属性绑定表命中
  一元组模块别名时返回模块名（``getattr(self, "b")``，``self.b = importlib``；
  嵌套属性基与根别名经规范基路径查表同款；成员名可经字符串常量表解析）。
  ``getattr(d, "b")`` 不参与——getattr 读的是属性、不是 dict 项。
- ``_resolve_module_alias`` 增加 Call 分支：``getattr`` 调用返回模块时经
  ``_resolve_dynamic_expr`` 的 Call 分支还原为一元组（``g = getattr(self, "b")``
  后 ``g`` 即模块别名）；``_resolve_dynamic_expr`` 的 Call 分支在
  ``_resolve_getattr_dynamic`` 返回 None 时回落到 ``_resolve_getattr_module``。
- ``_resolve_getattr_dynamic`` 的目标放宽为名字 / 属性链 / 下标形 / 调用形：
  目标本身是一次返回模块的 getattr 调用时（``getattr(getattr(self, "b"),
  "import_module")``），经 ``_resolve_module_alias`` 的 Call 分支还原为模块
  再按成员名返回种类。
- ``_resolve_dynamic_expr`` 的下标分支：键先解析、路径可空；下标成员形的基放宽
  为属性 / 下标 / 调用形（``d["b"]["import_module"]`` /
  ``getattr(self, "b")["import_module"]``，基经 ``_resolve_module_alias``
  还原）；下标形 getattr（``self.b["getattr"]`` / ``d["b"]["getattr"]`` /
  ``builtins["getattr"]`` / ``b["getattr"]``）里基解析为 builtins 模块时返回
  ``("builtins", "getattr")``，单段基是 builtins 原名或其一元组别名时同款。
- ``_is_getattr_func`` 的下标分支：键是 ``"getattr"`` 时基解析为 builtins 模块
  即认（绑定表命中优先）。
- 模块由成员名定（``import_module`` → importlib、``__import__`` → builtins），
  与单段模块属性形分支同口径，不按基模块校验。
- 可判定字面量（原名、导入别名、赋值别名、解包 / ``for`` / ``with`` / 海象绑定、
  getattr 别名形态、属性 / 下标绑定形态、跨基名别名还原形态、字符串常量传播形态、
  双重嵌套 getattr 即时调用形、首参经常量传播形态、模块别名经属性 / 下标持有形态
  或模块别名经 getattr / 下标间接取得形态，且首参是字符串字面量）→ 边规则；
- 其余一切动态导入形态（非字面量、绑定别名非字面量、未解析的属性形
  ``foo.import_module(...)``、未解析的下标形
  ``d["import_module"](...)``、未解析的 getattr 形
  ``getattr(foo, "import_module")(...)`` /
  ``getattr(importlib, name)(...)``——字面量也不豁免）→ 站点白名单；
- 与两者无关的调用（``importlib.metadata.version(...)``、
  ``getattr(importlib, "metadata")``、``g(obj, "attr")``、
  未绑定的 ``self.b.import_module(...)`` 除外——属性名是导入函数名时按未解析
  属性形报站点）→ 不管。
- 不在口径内（已知局限，见 ADR-517）：下标在属性路径中间
  （``d["k"].b.import_module``）、三重嵌套目标形
  （``getattr(f(), "g")(...)(...)``）、成员名非常量
  （``getattr(self, k).import_module(...)``，``k`` 不在常量表内）、
  ``getattr(d, "b")``（getattr 读属性、不是 dict 项）、未绑定的下标基下标形
  （``d["b"]["import_module"]``，``d["b"]`` 未绑定）、别名经属性取得
  （``h = self.obj`` 后 ``h.b.import_module(...)``）。

静态契约在改前 HEAD 上必红：模块别名间接取得缺失时，本文件的
行为测试失败（``git stash push scripts/check_layering.py`` 后复核，
见 ADR-517 §验证）。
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


# ── 边规则：模块别名经 getattr 取得直接调用 ─────────────────────


def test_getattr_module_alias_attr_literal_forbidden(tmp_path: Path) -> None:
    """``self.b = importlib`` 后 ``getattr(self, "b").import_module(...)`` + 字面量禁层 → 报边违规，且不计站点。"""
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


def test_getattr_module_alias_nested_attr_literal_forbidden(tmp_path: Path) -> None:
    """``self.obj.b = importlib`` 后 ``getattr(self.obj, "b").import_module(...)`` 嵌套属性基 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.obj.b = importlib
                    def load(self):
                        return getattr(self.obj, "b").import_module("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_getattr_module_alias_root_alias_literal_forbidden(tmp_path: Path) -> None:
    """``h = self`` 后 ``getattr(h, "b").import_module(...)`` 根别名 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.b = importlib
                    def load(self):
                        h = self
                        return getattr(h, "b").import_module("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_getattr_module_alias_dunder_import_literal_forbidden(tmp_path: Path) -> None:
    """``self.b = builtins`` 后 ``getattr(self, "b").__import__(...)`` → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import builtins
                class Loader:
                    def __init__(self):
                        self.b = builtins
                    def load(self):
                        return getattr(self, "b").__import__("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_getattr_module_alias_member_const_literal_forbidden(tmp_path: Path) -> None:
    """``k = "b"`` 后 ``getattr(self, k).import_module(...)`` 成员名经常量 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.b = importlib
                    def load(self):
                        k = "b"
                        return getattr(self, k).import_module("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_getattr_via_getattr_module_alias_literal_forbidden(tmp_path: Path) -> None:
    """``getattr(getattr(self, "b"), "import_module")(...)``（getattr 经 getattr 取得的模块别名）→ 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.b = importlib
                    def load(self):
                        return getattr(getattr(self, "b"), "import_module")("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_double_nested_getattr_via_getattr_module_alias_flagged(tmp_path: Path) -> None:
    """双重嵌套经模块别名：``getattr(getattr(self, "b"), "getattr")(importlib, "import_module")(...)`` → 报边违规。"""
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
                        return getattr(getattr(self, "b"), "getattr")(importlib, "import_module")("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_chain_name_via_getattr_module_alias_flagged(tmp_path: Path) -> None:
    """``g = getattr(self, "b")`` 后 ``g.import_module(...)`` 名字链 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.b = importlib
                    def load(self):
                        g = getattr(self, "b")
                        return g.import_module("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_chain_name_via_getattr_module_alias_dunder_flagged(tmp_path: Path) -> None:
    """``ev = getattr(self, "b")``（``self.b`` 是 builtins 别名）后 ``ev.__import__(...)`` → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import builtins
                class Loader:
                    def __init__(self):
                        self.b = builtins
                    def load(self):
                        ev = getattr(self, "b")
                        return ev.__import__("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


# ── 边规则：下标调用形的基本身是下标形 ───────────────────────────


def test_subscript_base_subscript_call_literal_forbidden(tmp_path: Path) -> None:
    """``d["b"] = importlib`` 后 ``d["b"]["import_module"](...)`` → 报边违规。"""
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


def test_subscript_base_subscript_name_flagged(tmp_path: Path) -> None:
    """``im = d["b"]["import_module"]`` 后 ``im(...)`` 名字形 → 报边违规。"""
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


def test_subscript_base_subscript_dunder_literal_forbidden(tmp_path: Path) -> None:
    """``d["b"] = builtins`` 后 ``d["b"]["__import__"](...)`` → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import builtins
                class Loader:
                    def __init__(self, d):
                        d["b"] = builtins
                    def load(self, d):
                        return d["b"]["__import__"]("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_subscript_base_subscript_const_key_flagged(tmp_path: Path) -> None:
    """``k = "import_module"`` 后 ``d["b"][k](...)`` 下标键经常量 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self, d):
                        d["b"] = importlib
                    def load(self, d):
                        k = "import_module"
                        return d["b"][k]("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_getattr_module_alias_subscript_member_call_flagged(tmp_path: Path) -> None:
    """``getattr(self, "b")["import_module"](...)``（Call 基下标成员形）→ 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.b = importlib
                    def load(self):
                        return getattr(self, "b")["import_module"]("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


# ── 边规则：下标形 getattr 经模块别名 ────────────────────────────


def test_subscript_getattr_via_module_alias_attr_flagged(tmp_path: Path) -> None:
    """``self.b = builtins`` 后 ``self.b["getattr"](importlib, "import_module")(...)`` → 报边违规。"""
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


def test_subscript_getattr_via_module_alias_subscript_flagged(tmp_path: Path) -> None:
    """``d["b"] = builtins`` 后 ``d["b"]["getattr"](importlib, "import_module")(...)`` → 报边违规。"""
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
                        return d["b"]["getattr"](importlib, "import_module")("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_chain_name_via_subscript_getattr_flagged(tmp_path: Path) -> None:
    """``g = self.b["getattr"]`` 后 ``g(importlib, "import_module")(...)`` 名字形 → 报边违规。"""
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
                        g = self.b["getattr"]
                        return g(importlib, "import_module")("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_subscript_getattr_builtins_single_segment_flagged(tmp_path: Path) -> None:
    """``builtins["getattr"](importlib, "import_module")(...)`` 单段下标形（不 import 也认）→ 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def load(self):
                        return builtins["getattr"](importlib, "import_module")("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_subscript_getattr_builtins_alias_flagged(tmp_path: Path) -> None:
    """``import builtins as b`` 后 ``b["getattr"](importlib, "import_module")(...)`` 别名下标形 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                import builtins as b
                class Loader:
                    def load(self):
                        return b["getattr"](importlib, "import_module")("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


# ── 放行 ────────────────────────────────────────────────────────────


def test_getattr_module_alias_allowed_layer_is_clean(tmp_path: Path) -> None:
    """合法层：``getattr(self, "b").import_module("backend.ports.x")`` → 0 条违规（旧门禁报 1 条站点，本轮不再占登记位）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.b = importlib
                    def load(self):
                        return getattr(self, "b").import_module("backend.ports.x")
                """,
        },
    )
    assert check_tree(root) == []
    assert check_dynamic_import_sites(root) == []


def test_subscript_base_subscript_third_party_is_clean(tmp_path: Path) -> None:
    """第三方目标：``d["b"]["import_module"]("os")`` → 0 条违规（旧门禁报 1 条站点，本轮不再占登记位）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self, d):
                        d["b"] = importlib
                    def load(self, d):
                        return d["b"]["import_module"]("os")
                """,
        },
    )
    assert check_tree(root) == []
    assert check_dynamic_import_sites(root) == []


def test_subscript_getattr_non_dangerous_clean(tmp_path: Path) -> None:
    """成员名非导入：``self.b["getattr"](importlib, "metadata")(...)`` → 0 条违规。"""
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
                        return self.b["getattr"](importlib, "metadata")("backend.integration.x")
                """,
        },
    )
    assert check_tree(root) == []
    assert check_dynamic_import_sites(root) == []


# ── 重绑清除语义 ────────────────────────────────────────────────────


def test_getattr_module_alias_rebind_to_os_clears(tmp_path: Path) -> None:
    """``self.b = importlib`` 后重绑为 ``os``：模块别名绑定清除，``getattr(self, "b")`` 不再还原——边违规 0 条、站点违规 1 条（与未绑定同款）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                import os
                class Loader:
                    def __init__(self):
                        self.b = importlib
                    def load(self):
                        self.b = os
                        return getattr(self, "b").import_module("backend.integration.x")
                """,
        },
    )
    _one_site(root)


def test_getattr_module_alias_delete_clears(tmp_path: Path) -> None:
    """``del self.b`` 后 ``getattr(self, "b").import_module(...)``：绑定清除——边违规 0 条、站点违规 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.b = importlib
                    def load(self):
                        del self.b
                        return getattr(self, "b").import_module("backend.integration.x")
                """,
        },
    )
    _one_site(root)


def test_subscript_module_alias_rebind_to_os_clears(tmp_path: Path) -> None:
    """``d["b"] = importlib`` 后重绑为 ``os``：下标模块别名绑定清除，``d["b"]["import_module"]`` 退回未解析下标形——边违规 0 条、站点违规 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                import os
                class Loader:
                    def __init__(self, d):
                        d["b"] = importlib
                    def load(self, d):
                        d["b"] = os
                        return d["b"]["import_module"]("backend.integration.x")
                """,
        },
    )
    _one_site(root)


def test_getattr_module_alias_middle_rebind_clears(tmp_path: Path) -> None:
    """中间 ``self.obj`` 重绑后，旧嵌套绑定 ``self.obj.b`` 失效，``getattr(self.obj, "b")`` 不再还原——边违规 0 条、站点违规 1 条。"""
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
                        return getattr(self.obj, "b").import_module("backend.integration.x")
                """,
        },
    )
    _one_site(root)


def test_getattr_module_alias_root_rebind_clears(tmp_path: Path) -> None:
    """根名 ``self`` 重绑后，以该名为根的模块别名绑定全部失效——边违规 0 条、站点违规 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.b = importlib
                    def load(self):
                        self = other
                        return getattr(self, "b").import_module("backend.integration.x")
                """,
        },
    )
    _one_site(root)


def test_getattr_module_alias_unbound_is_site(tmp_path: Path) -> None:
    """未绑定：``getattr(self, "c").import_module(...)``（``self.c`` 从未绑定）→ 站点违规 1 条，字面量也不豁免。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.b = importlib
                    def load(self):
                        return getattr(self, "c").import_module("backend.integration.x")
                """,
        },
    )
    _one_site(root)


def test_getattr_module_alias_non_module_binding_is_site(tmp_path: Path) -> None:
    """非模块绑定：``self.b = os`` 后 ``getattr(self, "b").import_module(...)`` → 站点违规 1 条（与未绑定同款）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import os
                class Loader:
                    def __init__(self):
                        self.b = os
                    def load(self):
                        return getattr(self, "b").import_module("backend.integration.x")
                """,
        },
    )
    _one_site(root)


# ── 站点 ────────────────────────────────────────────────────────────


def test_getattr_module_alias_nonliteral_is_site(tmp_path: Path) -> None:
    """``getattr(self, "b").import_module(name)``（变量名参数）→ 站点违规 1 条（未登记），不计边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.b = importlib
                    def load(self, name):
                        return getattr(self, "b").import_module(name)
                """,
        },
    )
    _one_site(root)


def test_subscript_base_subscript_nonliteral_is_site(tmp_path: Path) -> None:
    """``d["b"]["import_module"](name)``（变量名参数）→ 站点违规 1 条（未登记），不计边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self, d):
                        d["b"] = importlib
                    def load(self, d, name):
                        return d["b"]["import_module"](name)
                """,
        },
    )
    _one_site(root)


# ── 常量传播经间接取得的模块别名 ───────────────────────────────────


def test_getattr_module_alias_first_arg_const_flagged(tmp_path: Path) -> None:
    """``mod = "backend.integration.x"`` 后 ``getattr(self, "b").import_module(mod)`` 首参经常量 → 报边违规。"""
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
                        return getattr(self, "b").import_module(mod)
                """,
        },
    )
    _one_edge(root)


def test_getattr_module_alias_first_arg_const_chain_flagged(tmp_path: Path) -> None:
    """``j = mod``（``mod`` 是字符串常量）后 ``getattr(self, "b").import_module(j)`` 首参经名字链 → 报边违规。"""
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
                        j = mod
                        return getattr(self, "b").import_module(j)
                """,
        },
    )
    _one_edge(root)


def test_subscript_base_subscript_const_key_chain_flagged(tmp_path: Path) -> None:
    """``j = k``（``k = "import_module"``）后 ``d["b"][j](...)`` 下标键经名字链 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self, d):
                        d["b"] = importlib
                    def load(self, d):
                        k = "import_module"
                        j = k
                        return d["b"][j]("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


# ── 其余绑定形态 ────────────────────────────────────────────────────


def test_getattr_module_alias_unpack_flagged(tmp_path: Path) -> None:
    """解包绑定：``(self.b, _) = importlib, None`` 后 ``getattr(self, "b").import_module(...)`` → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        (self.b, _) = importlib, None
                    def load(self):
                        return getattr(self, "b").import_module("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_subscript_module_alias_unpack_flagged(tmp_path: Path) -> None:
    """解包绑定：``(d["b"], _) = importlib, None`` 后 ``d["b"]["import_module"](...)`` → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self, d):
                        (d["b"], _) = importlib, None
                    def load(self, d):
                        return d["b"]["import_module"]("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


# ── 下标清除语义 ────────────────────────────────────────────────────


def test_subscript_module_alias_nonconst_key_clears(tmp_path: Path) -> None:
    """``d[k] = os``（``k`` 非常量）清掉该基路径的全部下标绑定，``d["b"]["import_module"]`` 退回未解析下标形——边违规 0 条、站点违规 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                import os
                class Loader:
                    def __init__(self, d):
                        d["b"] = importlib
                    def load(self, d, k):
                        d[k] = os
                        return d["b"]["import_module"]("backend.integration.x")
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


def test_getattr_member_nonconst_out_of_scope(tmp_path: Path) -> None:
    """成员名非常量（``getattr(self, k).import_module(...)``，``k`` 不在常量表内）不在口径内：仍按未解析属性形报站点 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.b = importlib
                    def load(self, k):
                        return getattr(self, k).import_module("backend.integration.x")
                """,
        },
    )
    _one_site(root)


def test_getattr_attr_not_subscript_item_out_of_scope(tmp_path: Path) -> None:
    """``getattr(d, "b")``（``d["b"]`` 是下标绑定）不在口径内：getattr 读属性、不是 dict 项，仍按未解析属性形报站点 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self, d):
                        d["b"] = importlib
                    def load(self, d):
                        return getattr(d, "b").import_module("backend.integration.x")
                """,
        },
    )
    _one_site(root)


def test_subscript_base_subscript_unbound_out_of_scope(tmp_path: Path) -> None:
    """未绑定的下标基下标形（``d["b"]["import_module"](...)``，``d["b"]`` 未绑定）不在口径内：仍按未解析下标形报站点 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def load(self, d):
                        return d["b"]["import_module"]("backend.integration.x")
                """,
        },
    )
    _one_site(root)


def test_alias_via_attr_out_of_scope(tmp_path: Path) -> None:
    """别名经属性取得（``h = self.obj`` 后 ``h.b.import_module(...)``）不在口径内：仍按未解析属性形报站点 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.obj.b = importlib
                    def load(self):
                        h = self.obj
                        return h.b.import_module("backend.integration.x")
                """,
        },
    )
    _one_site(root)


# ── 先用后定（与既有属性 / 名字绑定同款语义）──────────────────────


def test_getattr_module_alias_use_before_def_flagged(tmp_path: Path) -> None:
    """先用后定：``getattr(self, "b").import_module(...)`` 在 ``self.b = importlib`` 之前——绑定收集先行、检查用终表，与既有属性 / 名字绑定同款报 1 条边违规（只有常量名字链传播才是单趟快照语义，ADR-507）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def load(self):
                        x = getattr(self, "b").import_module("backend.integration.x")
                        self.b = importlib
                        return x
                """,
        },
    )
    _one_edge(root)


# ── 回归锁定 ────────────────────────────────────────────────────────


def test_getattr_returns_import_fn_flagged(tmp_path: Path) -> None:
    """``getattr(self, "b")(...)``（``self.b`` 是导入函数本身）旧新均为 1 条边违规（绑定侧早已覆盖）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.b = importlib.import_module
                    def load(self):
                        return getattr(self, "b")("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_getattr_module_alias_import_alias_flagged(tmp_path: Path) -> None:
    """``import importlib as il`` 后 ``self.b = il``，再 ``getattr(self, "b").import_module(...)`` → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib as il
                class Loader:
                    def __init__(self):
                        self.b = il
                    def load(self):
                        return getattr(self, "b").import_module("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


# ── 真实树 ──────────────────────────────────────────────────────────


def test_real_tree_has_no_violations() -> None:
    """真实树：模块别名间接取得口径扩展后仍零违规（全仓无此类动态导入调用点）。"""
    assert check_tree(_REPO_ROOT) == []


def test_real_tree_nonliteral_sites_equal_allowlist() -> None:
    """真实树非字面量站点集合与白名单键精确相等（ADR-494 同款断言，口径扩展后仍成立）。"""
    sites = list_dynamic_import_sites(_REPO_ROOT)
    nonliteral = {
        (rel, qualname) for rel, qualname, _lineno, literal in sites if not literal
    }
    assert nonliteral == set(DYNAMIC_IMPORT_ALLOWLIST)


# ── 脚本入口 ──────────────────────────────────────────────────────


def test_checker_cli_exit_codes_with_indirect_module_alias_dirty_tree(
    tmp_path: Path,
) -> None:
    """脚本入口：真实树 exit 0（“分层规则通过（ADR-491/517）”）；含间接取得模块别名字面量禁层的合成树 exit 1 且点名动态导入。"""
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
                        return getattr(self, "b").import_module("backend.integration.x")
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
