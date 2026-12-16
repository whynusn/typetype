"""ADR-514：分层门禁嵌套属性基收口。

收口 ADR-498/503/505/506/507/508/509/510/511/512/513 的已知局限：嵌套
属性基（``self.obj.im = …`` 后 ``self.obj.im("...")``）与经其他模块属性
取得的导入函数（``mod.holder.im``）不在分层门禁口径内。探针
（hidden_files/probe_adr514_layering_nested_attr_base.py）实测：嵌套属性基
经常量 16 处在改前门禁下全部 0 违规，改后逐一报且仅报 1 条边违规；
重绑清除 7 处与非导入名 / 未绑定 2 处新旧均为 0 条；不在口径内 4 处新旧
一致；真实树新形态 0 处，登记表不用动。运行时门禁不受影响（任何形态的
动态导入在目标首次导入时都走 ``find_spec``，嵌套属性基的运行时拦截已由
ADR-498 的子进程测试锁死，本文件不重复）。

本轮的判定口径（``scripts/check_layering.py``，三分法不变）：
- 绑定键推广为（规范基路径，属性名 / 常量键）：``self.im`` 的键是
  ``(("self",), "im")``，``self.obj.im`` 的键是 ``(("self", "obj"), "im")``，
  ``self.a.b.c.im`` 的键是 ``(("self", "a", "b", "c"), "im")``；下标绑定
  同款（``self.obj["im"]`` 的键是 ``(("self", "obj"), "im")``）。单层形态
  的键只是路径长度为 1 的特例，旧测试一字不用改（除 ADR-498 一则翻转）。
- 基路径解析 ``_resolve_attr_path``：``Name`` → （规范基名，），根名经
  基别名表还原（``h = self`` 后 ``h.obj`` 落在 ``("self", "obj")``）；
  ``Attribute`` → 递归解析其 value 后追加本属性名；value 是下标 / 调用等
  其余形态时返回 None（下标在路径中间 ``d["k"].im`` 不在口径内）。
- 重绑语义向深层延伸：属性目标绑定与 ``del`` 在登记 / 清除该键之后清掉
  基路径在该路径之下（含该路径本身）的全部属性 / 下标绑定
  （``self.obj.im = print`` 之后 ``self.obj.im.sub`` 失效）；根名本身被
  重绑时清掉以该名为根的全部路径（``self = other`` 之后 ``self.obj.im``
  失效）；下标键非常量时只清该基路径的下标绑定。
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
  未绑定的 ``self.obj.im(...)`` / ``d["im"](...)`` /
  ``getattr(self.obj, "im")(...)`` 等）→ 不管。
- 不在口径内（已知局限，见 ADR-514）：别名经属性取得
  （``h = self.obj`` 后 ``h.im(...)``）、三重嵌套目标形
  （``getattr(f(), "g")(...)(...)``）、下标在属性路径中间
  （``d["k"].im``）、``getattr(<基>, <非常量>)(…)``。

静态契约在改前 HEAD 上必红：嵌套属性基解析缺失时，本文件的
行为测试失败（``git stash push scripts/check_layering.py`` 后复核，
见 ADR-514 §验证）。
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


# ── 边规则：嵌套属性基绑定直接调用 ──────────────────────────────────


def test_nested_self_obj_attr_literal_forbidden(tmp_path: Path) -> None:
    """``self.obj.im = importlib.import_module``（``__init__`` 绑定、另一方法调用）+ 字面量禁层 → 报边违规，且不计站点。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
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


def test_nested_self_obj_dunder_import_literal_forbidden(tmp_path: Path) -> None:
    """``self.obj.imp = __import__`` + 字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                class Loader:
                    def __init__(self):
                        self.obj.imp = __import__
                    def load(self):
                        return self.obj.imp("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert "动态导入" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


def test_nested_mod_holder_attr_literal_forbidden(tmp_path: Path) -> None:
    """经其他模块属性取得：``mod.holder.im = importlib.import_module`` + 字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self, mod):
                        mod.holder.im = importlib.import_module
                    def load(self, mod):
                        return mod.holder.im("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert "动态导入" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


def test_nested_three_level_attr_literal_forbidden(tmp_path: Path) -> None:
    """三级嵌套：``self.a.b.c.im = importlib.import_module`` + 字面量禁层 → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.a.b.c.im = importlib.import_module
                    def load(self):
                        return self.a.b.c.im("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert "动态导入" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


def test_nested_root_alias_binding_literal_forbidden(tmp_path: Path) -> None:
    """根别名绑定：``h = self`` 后 ``h.obj.im = importlib.import_module`` + ``h.obj.im(...)`` → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        h = self
                        h.obj.im = importlib.import_module
                    def load(self):
                        h = self
                        return h.obj.im("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert "动态导入" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


def test_nested_deep_binding_literal_forbidden(tmp_path: Path) -> None:
    """深层绑定：``self.obj.im.sub = importlib.import_module`` + ``self.obj.im.sub(...)`` → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.obj.im.sub = importlib.import_module
                    def load(self):
                        return self.obj.im.sub("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert "动态导入" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


# ── 边规则：链式 / getattr 经嵌套基 ──────────────────────────────────


def test_nested_chain_name_literal_forbidden(tmp_path: Path) -> None:
    """链式名字：``im2 = self.obj.im`` 后 ``im2(...)`` → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.obj.im = importlib.import_module
                    def load(self):
                        im2 = self.obj.im
                        return im2("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert "动态导入" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


def test_nested_getattr_member_literal_forbidden(tmp_path: Path) -> None:
    """``getattr(self.obj, "im")("backend.integration.x")``（成员名是嵌套属性绑定名）→ 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.obj.im = importlib.import_module
                    def load(self):
                        return getattr(self.obj, "im")("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert "动态导入" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


def test_nested_getattr_bound_attr_literal_forbidden(tmp_path: Path) -> None:
    """``self.obj.g = getattr`` 后 ``self.obj.g(importlib, "import_module")(...)`` → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.obj.g = getattr
                    def load(self):
                        return self.obj.g(importlib, "import_module")("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert "动态导入" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


def test_nested_double_getattr_literal_forbidden(tmp_path: Path) -> None:
    """双重嵌套：``getattr(self.obj, "g")(importlib, "import_module")(...)`` → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.obj.g = getattr
                    def load(self):
                        return getattr(self.obj, "g")(importlib, "import_module")("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert "动态导入" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


def test_nested_getattr_member_const_name_literal_forbidden(tmp_path: Path) -> None:
    """成员名经常量：``k = "im"`` 后 ``getattr(self.obj, k)(...)`` → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.obj.im = importlib.import_module
                    def load(self):
                        k = "im"
                        return getattr(self.obj, k)("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert "动态导入" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


def test_nested_first_arg_const_literal_forbidden(tmp_path: Path) -> None:
    """首参经常量：``mod = "backend.integration.x"`` 后 ``self.obj.im(mod)`` → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.obj.im = importlib.import_module
                    def load(self):
                        mod = "backend.integration.x"
                        return self.obj.im(mod)
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert "动态导入" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


# ── 边规则：嵌套基下标绑定 ──────────────────────────────────────────


def test_nested_subscript_literal_forbidden(tmp_path: Path) -> None:
    """``self.obj["im"] = importlib.import_module`` 后 ``self.obj["im"](...)`` → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.obj["im"] = importlib.import_module
                    def load(self):
                        return self.obj["im"]("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert "动态导入" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


def test_nested_subscript_getattr_literal_forbidden(tmp_path: Path) -> None:
    """``self.obj["g"] = getattr`` 后 ``self.obj["g"](importlib, "import_module")(...)`` → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.obj["g"] = getattr
                    def load(self):
                        return self.obj["g"](importlib, "import_module")("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert "动态导入" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


def test_nested_subscript_const_key_literal_forbidden(tmp_path: Path) -> None:
    """下标键经常量：``k = "im"`` 后 ``self.obj[k] = importlib.import_module`` 与 ``self.obj[k](...)`` → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        k = "im"
                        self.obj[k] = importlib.import_module
                    def load(self):
                        k = "im"
                        return self.obj[k]("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert "动态导入" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


# ── 边规则：根别名经嵌套基 ──────────────────────────────────────────


def test_nested_root_alias_call_literal_forbidden(tmp_path: Path) -> None:
    """根别名调用：``self.obj.im`` 已绑，``h = self`` 后 ``h.obj.im(...)`` → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.obj.im = importlib.import_module
                    def load(self):
                        h = self
                        return h.obj.im("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert "动态导入" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


def test_nested_root_alias_subscript_binding_literal_forbidden(tmp_path: Path) -> None:
    """根别名下标绑定：``h = self`` 后 ``h.obj["im"] = importlib.import_module`` 与 ``h.obj["im"](...)`` → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        h = self
                        h.obj["im"] = importlib.import_module
                    def load(self):
                        h = self
                        return h.obj["im"]("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert "动态导入" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


def test_nested_root_alias_subscript_call_literal_forbidden(tmp_path: Path) -> None:
    """根别名下标调用：``self.obj["im"]`` 已绑，``h = self`` 后 ``h.obj["im"](...)`` → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.obj["im"] = importlib.import_module
                    def load(self):
                        h = self
                        return h.obj["im"]("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert "动态导入" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


def test_nested_alias_chain_root_literal_forbidden(tmp_path: Path) -> None:
    """别名链经嵌套基：``h2 = h`` 先于 ``h = self``，``self.obj.im`` 已绑，``h2.obj.im(...)`` → 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.obj.im = importlib.import_module
                    def load(self):
                        h2 = h
                        h = self
                        return h2.obj.im("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "presentation -> integration" in str(violations[0])
    assert "动态导入" in str(violations[0])
    assert check_dynamic_import_sites(root) == []


# ── 重绑清除语义 ────────────────────────────────────────────────────


def test_nested_rebind_to_non_import_clears(tmp_path: Path) -> None:
    """``self.obj.im`` 重绑为 ``print`` 后调用 → 干净。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.obj.im = importlib.import_module
                        self.obj.im = print
                    def load(self):
                        return self.obj.im("backend.integration.x")
                """,
        },
    )
    assert check_tree(root) == []
    assert check_dynamic_import_sites(root) == []


def test_nested_middle_rebind_clears(tmp_path: Path) -> None:
    """中间 ``self.obj`` 重绑后，旧嵌套绑定 ``self.obj.im`` 失效 → 干净。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.obj.im = importlib.import_module
                        self.obj = other
                    def load(self):
                        return self.obj.im("backend.integration.x")
                """,
        },
    )
    assert check_tree(root) == []
    assert check_dynamic_import_sites(root) == []


def test_nested_root_rebind_clears(tmp_path: Path) -> None:
    """根名 ``self`` 重绑后，以 ``self`` 为根的全部嵌套路径失效 → 干净。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.obj.im = importlib.import_module
                        self = other
                    def load(self):
                        return self.obj.im("backend.integration.x")
                """,
        },
    )
    assert check_tree(root) == []
    assert check_dynamic_import_sites(root) == []


def test_nested_deep_binding_dies_on_middle_rebind(tmp_path: Path) -> None:
    """深层绑定 ``self.obj.im.sub`` 随中间 ``self.obj.im`` 重绑失效 → 干净。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.obj.im.sub = importlib.import_module
                        self.obj.im = print
                    def load(self):
                        return self.obj.im.sub("backend.integration.x")
                """,
        },
    )
    assert check_tree(root) == []
    assert check_dynamic_import_sites(root) == []


def test_nested_del_attr_clears(tmp_path: Path) -> None:
    """``del self.obj.im`` 后调用 → 干净。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.obj.im = importlib.import_module
                        del self.obj.im
                    def load(self):
                        return self.obj.im("backend.integration.x")
                """,
        },
    )
    assert check_tree(root) == []
    assert check_dynamic_import_sites(root) == []


def test_nested_subscript_middle_rebind_clears(tmp_path: Path) -> None:
    """下标绑定 ``self.obj["im"]`` 随中间 ``self.obj`` 重绑失效 → 干净。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.obj["im"] = importlib.import_module
                        self.obj = other
                    def load(self):
                        return self.obj["im"]("backend.integration.x")
                """,
        },
    )
    assert check_tree(root) == []
    assert check_dynamic_import_sites(root) == []


def test_nested_subscript_nonconst_key_clears_path(tmp_path: Path) -> None:
    """下标键非常量：``self.obj[k] = print``（``k`` 是参数）清掉该路径的下标绑定，之后 ``self.obj["im"](...)`` → 干净。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self, k):
                        self.obj["im"] = importlib.import_module
                        self.obj[k] = print
                    def load(self):
                        return self.obj["im"]("backend.integration.x")
                """,
        },
    )
    assert check_tree(root) == []
    assert check_dynamic_import_sites(root) == []


def test_nested_root_alias_rebind_clears(tmp_path: Path) -> None:
    """基别名重绑：``h = self`` 后 ``h = other``，``h.obj.im(...)`` 不再指旧对象 → 干净。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.obj.im = importlib.import_module
                    def load(self):
                        h = self
                        h = other
                        return h.obj.im("backend.integration.x")
                """,
        },
    )
    assert check_tree(root) == []
    assert check_dynamic_import_sites(root) == []


# ── 放行 ────────────────────────────────────────────────────────────


def test_nested_non_import_attr_is_clean(tmp_path: Path) -> None:
    """``self.obj.x = print``（非导入名）后调用 → 干净。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                class Loader:
                    def __init__(self):
                        self.obj.x = print
                    def load(self):
                        return self.obj.x("backend.integration.x")
                """,
        },
    )
    assert check_tree(root) == []
    assert check_dynamic_import_sites(root) == []


def test_nested_unbound_attr_call_is_clean(tmp_path: Path) -> None:
    """未绑定的 ``obj.im(...)``（属性名不是导入函数名）→ 干净。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                class Loader:
                    def load(self, obj):
                        return obj.im("backend.integration.x")
                """,
        },
    )
    assert check_tree(root) == []
    assert check_dynamic_import_sites(root) == []


def test_nested_allowed_layer_literal_is_clean(tmp_path: Path) -> None:
    """嵌套绑定 + 合法层字面量：``self.obj.im("backend.ports.x")`` → 0 条（边合法、字面量不计站点）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.obj.im = importlib.import_module
                    def load(self):
                        return self.obj.im("backend.ports.x")
                """,
        },
    )
    assert check_tree(root) == []
    assert check_dynamic_import_sites(root) == []


def test_nested_third_party_literal_is_clean(tmp_path: Path) -> None:
    """嵌套绑定 + 第三方目标字面量：``self.obj.im("requests")`` → 0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.obj.im = importlib.import_module
                    def load(self):
                        return self.obj.im("requests")
                """,
        },
    )
    assert check_tree(root) == []
    assert check_dynamic_import_sites(root) == []


# ── 站点白名单 ──────────────────────────────────────────────────────


def test_nested_nonliteral_is_site(tmp_path: Path) -> None:
    """``self.obj.im(name)``（变量名参数）→ 站点违规 1 条（未登记），不计边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.obj.im = importlib.import_module
                    def load(self, name):
                        return self.obj.im(name)
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "非字面量动态导入站点未登记" in str(violations[0])


def test_nested_getattr_nonliteral_is_site(tmp_path: Path) -> None:
    """``getattr(self.obj, "im")(name)``（变量名参数）→ 站点违规 1 条（未登记），不计边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.obj.im = importlib.import_module
                    def load(self, name):
                        return getattr(self.obj, "im")(name)
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "非字面量动态导入站点未登记" in str(violations[0])


def test_nested_unresolved_subscript_literal_is_site(tmp_path: Path) -> None:
    """未解析的嵌套下标形 ``self.obj["import_module"]("...")``（未绑定）→ 站点违规 1 条，字面量也不豁免。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                class Loader:
                    def load(self):
                        return self.obj["import_module"]("backend.integration.x")
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "非字面量动态导入站点未登记" in str(violations[0])


# ── 不在口径内 ──────────────────────────────────────────────────────


def test_alias_via_attr_out_of_scope(tmp_path: Path) -> None:
    """别名经属性取得（``h = self.obj`` 后 ``h.im(...)``）不在口径内：静态门禁放行（运行时门禁仍拦截）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.obj.im = importlib.import_module
                    def load(self):
                        h = self.obj
                        return h.im("backend.integration.x")
                """,
        },
    )
    assert check_tree(root) == []
    assert check_dynamic_import_sites(root) == []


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


def test_subscript_mid_path_out_of_scope(tmp_path: Path) -> None:
    """下标在属性路径中间（``d["k"].im``）不在口径内：静态门禁放行。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self, d):
                        d["k"].im = importlib.import_module
                    def load(self, d):
                        return d["k"].im("backend.integration.x")
                """,
        },
    )
    assert check_tree(root) == []
    assert check_dynamic_import_sites(root) == []


def test_getattr_nonconst_member_out_of_scope(tmp_path: Path) -> None:
    """``getattr(self.obj, name)(...)``（成员名非常量）不在口径内：静态门禁放行。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.obj.im = importlib.import_module
                    def load(self, name):
                        return getattr(self.obj, name)("backend.integration.x")
                """,
        },
    )
    assert check_tree(root) == []
    assert check_dynamic_import_sites(root) == []


# ── 真实树 ──────────────────────────────────────────────────────────


def test_real_tree_has_no_violations() -> None:
    """真实树：嵌套属性基口径扩展后仍零违规（全仓无此类动态导入调用点）。"""
    assert check_tree(_REPO_ROOT) == []


def test_real_tree_nonliteral_sites_equal_allowlist() -> None:
    """真实树非字面量站点集合与白名单键精确相等（ADR-494 同款断言，口径扩展后仍成立）。"""
    sites = list_dynamic_import_sites(_REPO_ROOT)
    nonliteral = {
        (rel, qualname) for rel, qualname, _lineno, literal in sites if not literal
    }
    assert nonliteral == set(DYNAMIC_IMPORT_ALLOWLIST)


# ── 脚本入口 ──────────────────────────────────────────────────────


def test_checker_cli_exit_codes_with_nested_dirty_tree(tmp_path: Path) -> None:
    """脚本入口：真实树 exit 0（“分层规则通过（ADR-491/517）”）；含嵌套属性基别名字面量禁层的合成树 exit 1 且点名动态导入。"""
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
                        self.obj.im = importlib.import_module
                    def load(self):
                        return self.obj.im("backend.integration.x")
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
