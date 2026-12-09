"""ADR-503：分层门禁跨基名别名还原。

收口 ADR-502 留下的后续收口点：分层门禁（``scripts/check_layering.py``）
的跨基名仍不在口径内（ADR-498 同款名字口径的既定近似）——本轮把
ADR-502 的基别名还原搬到分层门禁。探针（/tmp/adr503_probe，已删）实测：
10 种跨基名形态在改前门禁下全部 0 违规（边与站点双双静默），改后逐一
报且仅报 1 条边违规；模块别名下标形（``b = builtins`` 后
``b["__import__"]``）旧为 1 条站点违规、新为 1 条边违规（种类精化）；
重绑语义与不管类新旧一致。

本轮的判定口径（``scripts/check_layering.py``，三分法不变）：
- 基别名：简单赋值 ``h = self`` 把 ``h`` 记为 ``self`` 的基别名，
  属性 / 下标绑定与调用一律按规范基名判定（``h.im(...)`` /
  ``h.im = …`` / ``d2 = d`` 后 ``d2["im"] (...)`` / ``d2["im"] = …`` /
  ``getattr(h, "im") (...)`` / ``h.g(importlib, "import_module") (...)``
  与本体同一规则判定）；别名链传递还原（``h2 = h`` + ``h = self``
  后 ``h2.im(...)`` 同报；登记顺序不影响判定，正向引用同样还原）；
- ``b = builtins`` 后 ``b["__import__"] (...)`` 按模块属性形判定
  （边规则，旧为站点违规）；链式 ``im2 = h.im`` 后 ``im2(...)``
  同报（ADR-498 同款名字链式回归）；
- 重绑语义：基名本身被重绑时清掉该基的全部绑定；重绑前已有含义
  （别名 / 名下属性 / 下标绑定）时清掉指向该名的别名（``h = other`` /
  ``self = other`` 之后 ``h.im(...)`` 不报；``h = other`` 后规范基下
  的绑定仍在，``self.im(...)`` 照报）；名下无含义时指向它的别名是
  先登记的正向引用、保留；
- 别名只认单名右值（``h = self.obj`` 的嵌套属性基不在口径内）；
  解包 / for / with / 海象目标同样记别名；``del`` 同样清别名；
- 不在口径内（已知局限，见 ADR-503）：嵌套属性基、经其他模块
  属性取得、``getattr`` 成员名不可见、``getattr`` 外层调用的目标
  不是名字；别名经属性 / 下标取得；``__builtins__`` 下标 / 属性形
  （分层门禁从未认 ``__builtins__`` 为 builtins 模块名）；字符串
  常量传播后的非常量下标键 / getattr 成员名（分层门禁无常量表，
  ADR-501 的执行面口径未搬运）。

静态契约在改前 HEAD 上必红：新形态的判定测试在旧脚本上 0 违规
（探针 /tmp/adr503_probe，已删），新脚本逐一报且仅报 1 条边违规。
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


# ── 别名属性调用 ────────────────────────────────────────────────────


def test_alias_attr_call_flagged(tmp_path: Path) -> None:
    """``h = self`` 后 ``h.im("...")`` 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.im = importlib.import_module
                    def load(self):
                        h = self
                        return h.im("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_alias_attr_call_bind_before_alias_flagged(tmp_path: Path) -> None:
    """绑定先于别名：``self.im = …`` 后 ``h = self``，``h.im("...")`` 同报。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.im = importlib.import_module
                        h = self
                    def load(self):
                        return h.im("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_alias_attr_bind_flagged(tmp_path: Path) -> None:
    """经别名绑定：``h.im = …`` 后 ``self.im("...")`` 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        h = self
                        h.im = importlib.import_module
                    def load(self):
                        return self.im("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_alias_attr_chain_flagged(tmp_path: Path) -> None:
    """别名链传递：``h2 = h`` + ``h = self`` 后 ``h2.im("...")`` 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.im = importlib.import_module
                    def load(self):
                        h = self
                        h2 = h
                        return h2.im("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_alias_attr_chain_forward_ref_flagged(tmp_path: Path) -> None:
    """正向引用：``h2 = h`` 先于 ``h = self``，经 ``h2`` 绑定后 ``self.im("...")`` 同报。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        h2 = h
                        h = self
                        h2.im = importlib.import_module
                    def load(self):
                        return self.im("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_alias_attr_call_in_function_flagged(tmp_path: Path) -> None:
    """方法内别名调用：包围函数限定名照常记录，报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def load(self):
                        h = self
                        self.im = importlib.import_module
                        return h.im("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


# ── 别名下标调用 ────────────────────────────────────────────────────


def test_alias_sub_call_flagged(tmp_path: Path) -> None:
    """``d2 = d`` 后 ``d2["im"] (...)`` 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                d = {}
                d["im"] = importlib.import_module
                d2 = d
                def load():
                    return d2["im"]("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_alias_sub_bind_flagged(tmp_path: Path) -> None:
    """经别名绑定：``d2["im"] = …`` 后 ``d["im"] (...)`` 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                d = {}
                d2 = d
                d2["im"] = importlib.import_module
                def load():
                    return d["im"]("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_alias_sub_chain_flagged(tmp_path: Path) -> None:
    """下标别名链传递：``d3 = d2`` + ``d2 = d`` 后 ``d3["im"] (...)`` 同报。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                d = {}
                d2 = d
                d3 = d2
                d["im"] = importlib.import_module
                def load():
                    return d3["im"]("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_alias_module_subscript_refined_to_edge(tmp_path: Path) -> None:
    """模块别名下标形：``b = builtins`` 后 ``b["__import__"] (...)`` 报边违规（旧为站点违规）。

    旧门禁走未解析下标形站点收口、新门禁按模块属性形判定，仍是 1 条，
    但违规性质由“站点未登记”精化为“边违规”。
    """
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import builtins
                b = builtins
                def load():
                    return b["__import__"]("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


# ── 别名 getattr ────────────────────────────────────────────────────


def test_alias_getattr_flagged(tmp_path: Path) -> None:
    """``getattr(h, "im") (...)``（``h = self``）报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.im = importlib.import_module
                    def load(self):
                        h = self
                        return getattr(h, "im")("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_alias_getattr_fn_flagged(tmp_path: Path) -> None:
    """getattr 经别名取得：``h.g(importlib, "import_module") (...)`` 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.g = getattr
                    def load(self):
                        h = self
                        return h.g(importlib, "import_module")("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_alias_getattr_chain_flagged(tmp_path: Path) -> None:
    """getattr 经别名链取得：``h2 = h`` + ``h = self`` 后 ``h2.g(...) (...)`` 同报。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.g = getattr
                    def load(self):
                        h = self
                        h2 = h
                        return h2.g(importlib, "import_module")("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_alias_getattr_via_module_alias_flagged(tmp_path: Path) -> None:
    """getattr 经基别名模块：``b = builtins`` 后 ``b.getattr(importlib, "import_module") (...)`` 同报。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                import builtins
                b = builtins
                def load():
                    return b.getattr(importlib, "import_module")("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_subscript_getattr_flagged(tmp_path: Path) -> None:
    """getattr 经下标绑定取得：``d["g"] = getattr`` 后 ``d["g"](importlib, "import_module") (...)`` 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                d = {}
                d["g"] = getattr
                def load():
                    return d["g"](importlib, "import_module")("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_subscript_getattr_via_alias_flagged(tmp_path: Path) -> None:
    """getattr 经下标绑定 + 基别名：``d2 = d`` 后 ``d2["g"](importlib, "import_module") (...)`` 同报。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                d = {}
                d["g"] = getattr
                d2 = d
                def load():
                    return d2["g"](importlib, "import_module")("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_subscript_getattr_via_attr_member_flagged(tmp_path: Path) -> None:
    """``d["g"](self, "im") (...)``（``self.im`` 绑定为动态导入）报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.im = importlib.import_module
                d = {}
                d["g"] = getattr
                def load():
                    return d["g"](self, "im")("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_subscript_getattr_nonconstant_member_is_site(tmp_path: Path) -> None:
    """``d["g"](importlib, name) (...)``（成员名非常量）→ 站点违规 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                d = {}
                d["g"] = getattr
                def load(name):
                    return d["g"](importlib, name)("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1, violations
    assert "非字面量动态导入站点未登记" in str(violations[0])


# ── 重绑语义 ────────────────────────────────────────────────────────


def test_alias_rebound_clean(tmp_path: Path) -> None:
    """别名被重绑：``h = other`` 之后 ``h.im(...)`` 0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.im = importlib.import_module
                    def load(self):
                        h = self
                        h = other
                        return h.im("backend.integration.x")
                """,
        },
    )
    assert check_tree(root) == []
    assert check_dynamic_import_sites(root) == []


def test_alias_base_rebound_clean(tmp_path: Path) -> None:
    """规范基被重绑：``self = other`` 之后 ``h.im(...)`` 0 条（旧基绑定已清）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def load(self):
                        h = self
                        self.im = importlib.import_module
                        self = other
                        return h.im("backend.integration.x")
                """,
        },
    )
    assert check_tree(root) == []
    assert check_dynamic_import_sites(root) == []


def test_alias_base_rebound_then_rebind_clean(tmp_path: Path) -> None:
    """规范基重绑后再绑新属性：旧别名 ``h`` 不错认新对象，``h.im(...)`` 0 条。

    ``self`` 是方法参数（已绑定），``self = other`` 按“已有含义”清掉
    指向它的别名；之后 ``self.im = …`` 落在规范基 ``other`` 名下，
    旧别名 ``h`` 查 ``self`` 名下无绑定。
    """
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def load(self):
                        h = self
                        self = other
                        self.im = importlib.import_module
                        return h.im("backend.integration.x")
                """,
        },
    )
    assert check_tree(root) == []
    assert check_dynamic_import_sites(root) == []


def test_alias_rebind_keeps_canonical_binding(tmp_path: Path) -> None:
    """别名重绑不影响规范基绑定：``h.im = …`` 后 ``h = other``，``self.im(...)`` 照报。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        h = self
                        h.im = importlib.import_module
                        h = other
                    def load(self):
                        return self.im("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_alias_other_base_clean(tmp_path: Path) -> None:
    """别名指别的基：``h = other``，``h.im(...)`` 0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.im = importlib.import_module
                    def load(self):
                        h = other
                        return h.im("backend.integration.x")
                """,
        },
    )
    assert check_tree(root) == []
    assert check_dynamic_import_sites(root) == []


def test_alias_chain_rebind_drops_inbound(tmp_path: Path) -> None:
    """指向被重绑名的别名失效：``h = other`` 后 ``x.im(...)`` 0 条。

    若 ``x -> h`` 不失效，``x`` 会经 ``h -> other`` 错认成 ``other``
    对象（``other.im = …`` 已绑），报 1 条——本测试锁死该误报不存在。
    """
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Holder: pass
                other = Holder()
                other.im = importlib.import_module
                h = self
                x = h
                h = other
                def load():
                    return x.im("backend.integration.x")
                """,
        },
    )
    assert check_tree(root) == []
    assert check_dynamic_import_sites(root) == []


def test_alias_rebind_to_import_fn_clears(tmp_path: Path) -> None:
    """别名被重绑为导入函数：``h = importlib.import_module`` 后 ``h`` 是导入名、不是基别名，``h.im(...)`` 0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.im = importlib.import_module
                    def load(self):
                        h = self
                        h = importlib.import_module
                        return h.im("backend.integration.x")
                """,
        },
    )
    assert check_tree(root) == []
    assert check_dynamic_import_sites(root) == []


def test_alias_cycle_clean(tmp_path: Path) -> None:
    """别名成环：``a = b`` + ``b = a`` 不死循环，``a.im(...)`` 0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                a = b
                b = a
                def load():
                    return a.im("backend.integration.x")
                """,
        },
    )
    assert check_tree(root) == []
    assert check_dynamic_import_sites(root) == []


# ── 不在口径内 / 不管 ───────────────────────────────────────────────


def test_alias_unbound_attr_clean(tmp_path: Path) -> None:
    """未绑定的属性形不管：``h = self``，``h.other(...)`` 0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                class Loader:
                    def load(self):
                        h = self
                        return h.other("backend.integration.x")
                """,
        },
    )
    assert check_tree(root) == []
    assert check_dynamic_import_sites(root) == []


def test_alias_unbound_attr_after_bind_clean(tmp_path: Path) -> None:
    """绑定了别的属性名：``h.other(...)`` 仍 0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.im = importlib.import_module
                    def load(self):
                        h = self
                        return h.other("backend.integration.x")
                """,
        },
    )
    assert check_tree(root) == []
    assert check_dynamic_import_sites(root) == []


def test_alias_nested_attr_value_clean(tmp_path: Path) -> None:
    """别名右值是嵌套属性：``h = self.obj`` 不记别名，``h.im(...)`` 0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.im = importlib.import_module
                    def load(self):
                        h = self.obj
                        return h.im("backend.integration.x")
                """,
        },
    )
    assert check_tree(root) == []
    assert check_dynamic_import_sites(root) == []


def test_alias_unbound_getattr_clean(tmp_path: Path) -> None:
    """``getattr(h, "other") (...)``（成员名未绑定）0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                class Loader:
                    def load(self):
                        h = self
                        return getattr(h, "other")("backend.integration.x")
                """,
        },
    )
    assert check_tree(root) == []
    assert check_dynamic_import_sites(root) == []


def test_alias_plain_name_chain_unaffected(tmp_path: Path) -> None:
    """名字链式回归：``im2 = h.im`` 后 ``im2(...)`` 仍报边违规（ADR-498 同款）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        h = self
                        h.im = importlib.import_module
                    def load(self):
                        im2 = h.im
                        return im2("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_alias_bind_non_import_clears_canonical(tmp_path: Path) -> None:
    """经别名重绑为非导入值：``h.im = len`` 清掉规范基的键，``self.im(...)`` 0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.im = importlib.import_module
                        h = self
                        h.im = len
                    def load(self):
                        return self.im("backend.integration.x")
                """,
        },
    )
    assert check_tree(root) == []
    assert check_dynamic_import_sites(root) == []


# ── 别名经其他绑定形态 ──────────────────────────────────────────────


def test_alias_unpack_bind_flagged(tmp_path: Path) -> None:
    """解包目标记别名：``h, _ = self, None`` 后 ``h.im = …``，``self.im(...)`` 同报。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        h, _ = self, None
                        h.im = importlib.import_module
                    def load(self):
                        return self.im("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_alias_for_bind_flagged(tmp_path: Path) -> None:
    """for 目标记别名：``for h in [self]:`` 后 ``h.im = …``，``self.im(...)`` 同报。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def load(self):
                        for h in [self]:
                            h.im = importlib.import_module
                        return self.im("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_alias_walrus_bind_flagged(tmp_path: Path) -> None:
    """海象目标记别名：``(h := self)`` 后 ``h.im = …``，``self.im(...)`` 同报。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        (h := self)
                        h.im = importlib.import_module
                    def load(self):
                        return self.im("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_alias_delete_attr_clears_canonical(tmp_path: Path) -> None:
    """经别名删除：``del h.im`` 清掉规范基的键，``self.im(...)`` 0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        h = self
                        self.im = importlib.import_module
                        del h.im
                    def load(self):
                        return self.im("backend.integration.x")
                """,
        },
    )
    assert check_tree(root) == []
    assert check_dynamic_import_sites(root) == []


def test_alias_delete_name_clears(tmp_path: Path) -> None:
    """``del h`` 清掉别名，之后 ``h.im(...)`` 0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        h = self
                        self.im = importlib.import_module
                        del h
                    def load(self):
                        return h.im("backend.integration.x")
                """,
        },
    )
    assert check_tree(root) == []
    assert check_dynamic_import_sites(root) == []


# ── 站点白名单：跨基名别名非字面量 ──────────────────────────────────


def test_alias_attr_nonliteral_is_site(tmp_path: Path) -> None:
    """``h.im(name)``（``h = self``，变量名参数）→ 站点违规 1 条（未登记），不计边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.im = importlib.import_module
                    def load(self, name):
                        h = self
                        return h.im(name)
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1, violations
    assert "非字面量动态导入站点未登记" in str(violations[0])


def test_alias_sub_nonliteral_is_site(tmp_path: Path) -> None:
    """``d2["im"](name)``（``d2 = d``，变量名参数）→ 站点违规 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                d = {}
                d["im"] = importlib.import_module
                d2 = d
                def load(name):
                    return d2["im"](name)
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1, violations
    assert "非字面量动态导入站点未登记" in str(violations[0])


def test_alias_getattr_nonliteral_is_site(tmp_path: Path) -> None:
    """``getattr(h, "im")(name)``（``h = self``，变量名参数）→ 站点违规 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.im = importlib.import_module
                    def load(self, name):
                        h = self
                        return getattr(h, "im")(name)
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1, violations
    assert "非字面量动态导入站点未登记" in str(violations[0])


# ── 真实树 ──────────────────────────────────────────────────────────


def test_real_tree_has_no_violations() -> None:
    """真实树：跨基名别名还原后仍零违规（全仓无此类动态导入调用点）。"""
    assert check_tree(_REPO_ROOT) == []


def test_real_tree_nonliteral_sites_equal_allowlist() -> None:
    """真实树非字面量站点集合与白名单键精确相等（ADR-494 同款断言，口径扩展后仍成立）。"""
    sites = list_dynamic_import_sites(_REPO_ROOT)
    nonliteral = {
        (rel, qualname) for rel, qualname, _lineno, literal in sites if not literal
    }
    assert nonliteral == set(DYNAMIC_IMPORT_ALLOWLIST)


# ── 运行时门禁：跨基名别名形态不影响 find_spec 拦截 ────────────────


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
    """子进程：装运行时门禁后导入含跨基名别名动态导入的 synth 模块，返回进程结果。"""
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


def test_runtime_guard_blocks_alias_attr(tmp_path: Path) -> None:
    """子进程：跨基名别名 ``h.im("synth.integration.secret")``（``h = self``）照常被运行时门禁拦截（exit 3）。"""
    proc = _run_binding_guard_driver(
        tmp_path,
        "import importlib\n"
        "class Loader:\n"
        "    def __init__(self):\n"
        "        self.im = importlib.import_module\n"
        "    def load(self):\n"
        "        h = self\n"
        '        return h.im("synth.integration.secret")\n'
        "Loader().load()\n",
    )
    assert proc.returncode == 3, proc.stdout + proc.stderr
    assert "BLOCKED" in proc.stdout
    assert "presentation -> integration" in proc.stdout


def test_runtime_guard_allows_alias_attr_allowed_layer(tmp_path: Path) -> None:
    """子进程：跨基名别名指向允许层（同层 presentation）不被拦截（exit 0）。"""
    proc = _run_binding_guard_driver(
        tmp_path,
        "import importlib\n"
        "class Loader:\n"
        "    def __init__(self):\n"
        "        self.im = importlib.import_module\n"
        "    def load(self):\n"
        "        h = self\n"
        '        return h.im("synth.presentation.b")\n'
        "Loader().load()\n",
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "IMPORT OK" in proc.stdout


# ── 脚本入口 ──────────────────────────────────────────────────────


def test_checker_cli_exit_codes_with_alias_dirty_tree(tmp_path: Path) -> None:
    """脚本入口：真实树 exit 0；含跨基名别名字面量禁层的合成树 exit 1 且点名动态导入。"""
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
                        self.im = importlib.import_module
                    def load(self):
                        h = self
                        return h.im("backend.integration.x")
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
