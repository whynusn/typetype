"""ADR-518：生产代码动态执行面门禁模块别名经 getattr / 下标间接取得收口。

收口 ADR-515 的已知局限：模块别名本身再经一层 getattr 调用或下标取得
（``getattr(self, "b")`` / ``d["b"]["eval"]`` / ``self.b["getattr"]``）
不在执行面门禁口径内。绑定侧自 ADR-500 起即把 ``self.b = builtins``
登记为属性 / 下标绑定表里的 "builtins" 值；读取侧只认单名 / 属性 /
下标形的模块基，间接取得形态全部静默漏过（执行面无站点概念，不可见
即不报，执行调用不走 ``find_spec``、没有运行时兜底）。
探针（hidden_files/probe_adr518_exec_module_alias_indirect.py）实测：
模块别名经 getattr 取得 9 处（直接调用 / 嵌套属性基 / 根别名 / ``exec`` /
成员名经常量 / getattr 经模块别名 / 双重嵌套经模块别名 / 名字链 ×2）在改前门禁下
均为 0 条违规，改后逐一报且仅报 1 条；下标基下标形 5 处（直接调用 /
``exec`` / 下标键经常量 / Call 基下标成员形）改前均为 0 条违规，改后逐一报
且仅报 1 条（名字形 1 处旧新均为 1 条——ADR-515 的 ``_resolve_value``
下标分支早已覆盖）；下标形 getattr 5 处（属性形 / 下标形 / 名字形 /
单段下标形 / 别名下标形）改前全部 0 条违规（彻底静默），改后逐一报且仅报
1 条；非危险成员 3 处旧新均为 0 条；重绑清除 7 处旧新均为 0 条；
不在口径内 6 处新旧一致；先用后定 1 处旧 0 条、新 1 条（与既有属性 /
名字绑定同款：绑定收集先行、检查用终表，文件内任何位置的绑定对全文件
调用可见；只有常量名字链传播才是单趟快照语义，先用后定不传播，
ADR-507）；回归锁定 2 处（``getattr(self, "b")`` 返回危险函数本身旧新
均为 1 条；import 别名 + getattr 取得旧 0 条、新 1 条）；
真实树新形态 0 处，登记表不用动。运行时门禁不受影响（执行调用不走
``find_spec``，本文件不重复）。

本轮的判定口径（``scripts/check_dynamic_exec.py``，三分法不变，只管执行面）：
- 新增 ``_resolve_getattr_module``：``getattr(<目标>, <成员>)`` 在属性绑定表命中
  模块别名时返回 "builtins"（``getattr(self, "b")``，``self.b = builtins``；
  嵌套属性基与根别名经规范基路径查表同款；成员名可经字符串常量表解析）。
  ``getattr(d, "b")`` 不参与——getattr 读的是属性、不是 dict 项。
- ``_resolve_module`` 增加 Call 分支：``getattr`` 调用返回模块时经
  ``_resolve_getattr_module`` 还原（``getattr(self, "b").eval(...)`` /
  ``getattr(getattr(self, "b"), "eval")(...)`` /
  ``getattr(self, "b")["eval"] (...)`` / ``ev = getattr(self, "b").eval``
  后 ``ev(...)`` / 双重嵌套
  ``getattr(getattr(self, "b"), "getattr")(builtins, "eval") (...)``）；
  ``_resolve_value`` 的 Call 分支在 ``_resolve_getattr_call`` 之前回落到
  ``_resolve_getattr_module``（``g = getattr(self, "b")`` 后 ``g`` 即
  builtins 别名）。
- ``_resolve_getattr_call`` 的目标放宽为名字 / 属性链 / 下标形 / 调用形：
  目标本身是一次返回模块的 getattr 调用时
  （``getattr(getattr(self, "b"), "eval")``），经 ``_resolve_module``
  的 Call 分支还原为模块再按成员名返回种类。
- ``_call_kind`` 的下标分支：下标成员形的基放宽为属性 / 下标 / 调用形
  （``d["b"]["eval"]`` / ``getattr(self, "b")["eval"]``，基经
  ``_resolve_module`` 还原，种类 "subscript:eval" 不变）。
- ``_resolve_value`` 的下标分支：基放宽为调用形
  （``ev = getattr(self, "b")["eval"]``）；下标形 getattr（键是
  "getattr"）里基解析为 builtins 模块时返回 "getattr"
  （``g = self.b["getattr"]`` 后 ``g`` 即 getattr 别名）。
- ``_is_getattr_expr`` 的下标分支：键是 ``"getattr"`` 时基解析为 builtins
  模块即认（``self.b["getattr"]`` / ``d["b"]["getattr"]`` /
  ``builtins["getattr"]`` / ``b["getattr"]``；绑定表命中优先）。
- 模块由成员名定（``eval`` / ``exec`` / ``compile``），与单段模块属性形
  分支同口径，不按基模块校验。
- 不在口径内（已知局限，见 ADR-518）：下标在属性路径中间
  （``d["k"].b.eval``）、三重嵌套目标形
  （``getattr(f(), "g")(...)(...)``）、成员名非常量
  （``getattr(self, k).eval(...)``，``k`` 不在常量表内）、
  ``getattr(d, "b")``（getattr 读属性、不是 dict 项）、未绑定的下标基下标形
  （``d["b"]["eval"] (...)``，``d["b"]`` 未绑定）、别名经属性取得
  （``h = self.obj`` 后 ``h.b.eval(...)``）。

静态契约在改前 HEAD 上必红：模块别名间接取得缺失时，本文件的
行为测试失败（``git stash push scripts/check_dynamic_exec.py`` 后复核，
见 ADR-518 §验证）。
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
import textwrap
from pathlib import Path

_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_dynamic_exec.py"
_spec = importlib.util.spec_from_file_location("check_dynamic_exec", _SCRIPT)
assert _spec is not None and _spec.loader is not None
_mod = importlib.util.module_from_spec(_spec)
sys.modules["check_dynamic_exec"] = _mod  # dataclasses 要经 sys.modules 解析字段类型
_spec.loader.exec_module(_mod)
check_tree = _mod.check_tree
check_file = _mod.check_file
DYNAMIC_EXEC_ALLOWLIST = _mod.DYNAMIC_EXEC_ALLOWLIST

_REPO_ROOT = Path(__file__).resolve().parents[1]


def _write_tree(root: Path, files: dict[str, str]) -> Path:
    backend = root / "src" / "backend"
    for rel, text in files.items():
        path = backend / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(textwrap.dedent(text), encoding="utf-8")
    return root


def _violations(root: Path) -> list:
    return check_tree(root)


def _one_violation(root: Path, kind: str) -> None:
    """恰好 1 条违规，且种类为 ``kind``。"""
    violations = _violations(root)
    assert len(violations) == 1, violations
    assert f"动态执行调用 {kind}" in str(violations[0]), violations


def _no_violations(root: Path) -> None:
    violations = _violations(root)
    assert violations == [], violations


# ── 模块别名经 getattr 取得 + 直接调用 ───────────────────────────


def test_getattr_module_alias_eval_flagged(tmp_path: Path) -> None:
    """``getattr(self, "b").eval(...)`` 报 1 条 builtins.eval。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    self.b = builtins

                def run(self):
                    getattr(self, "b").eval("1 + 1")
            """
        },
    )
    _one_violation(root, "builtins.eval")


def test_getattr_module_alias_nested_attr_eval_flagged(tmp_path: Path) -> None:
    """``getattr(self.obj, "b").eval(...)`` 嵌套属性基报 1 条 builtins.eval。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    self.obj.b = builtins

                def run(self):
                    getattr(self.obj, "b").eval("1 + 1")
            """
        },
    )
    _one_violation(root, "builtins.eval")


def test_getattr_module_alias_root_alias_eval_flagged(tmp_path: Path) -> None:
    """``getattr(h, "b").eval(...)``（``h = self``）报 1 条 builtins.eval。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    self.b = builtins

                def run(self):
                    h = self
                    getattr(h, "b").eval("1 + 1")
            """
        },
    )
    _one_violation(root, "builtins.eval")


def test_getattr_module_alias_exec_flagged(tmp_path: Path) -> None:
    """``getattr(self, "b").exec(...)`` 报 1 条 builtins.exec。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    self.b = builtins

                def run(self):
                    getattr(self, "b").exec("x = 1")
            """
        },
    )
    _one_violation(root, "builtins.exec")


def test_getattr_module_alias_compile_flagged(tmp_path: Path) -> None:
    """``getattr(self, "b").compile(...)`` 报 1 条 builtins.compile。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    self.b = builtins

                def run(self):
                    getattr(self, "b").compile("1 + 1", "<s>", "eval")
            """
        },
    )
    _one_violation(root, "builtins.compile")


def test_getattr_module_alias_member_const_eval_flagged(tmp_path: Path) -> None:
    """``getattr(self, k).eval(...)``（``k = "b"``）报 1 条 builtins.eval。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    self.b = builtins

                def run(self):
                    k = "b"
                    getattr(self, k).eval("1 + 1")
            """
        },
    )
    _one_violation(root, "builtins.eval")


def test_getattr_via_getattr_module_alias_eval_flagged(tmp_path: Path) -> None:
    """``getattr(getattr(self, "b"), "eval")(...)`` 报 1 条 getattr-builtins:eval。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    self.b = builtins

                def run(self):
                    getattr(getattr(self, "b"), "eval")("1 + 1")
            """
        },
    )
    _one_violation(root, "getattr-builtins:eval")


def test_double_nested_getattr_via_getattr_module_alias_flagged(tmp_path: Path) -> None:
    """``getattr(getattr(self, "b"), "getattr")(builtins, "eval")(...)`` 报 1 条 getattr-builtins:eval。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    self.b = builtins

                def run(self):
                    getattr(getattr(self, "b"), "getattr")(builtins, "eval")("1 + 1")
            """
        },
    )
    _one_violation(root, "getattr-builtins:eval")


def test_chain_name_via_getattr_module_alias_flagged(tmp_path: Path) -> None:
    """``g = getattr(self, "b")`` 后 ``g.eval(...)`` 报 1 条 builtins.eval。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    self.b = builtins

                def run(self):
                    g = getattr(self, "b")
                    g.eval("1 + 1")
            """
        },
    )
    _one_violation(root, "builtins.eval")


def test_chain_name_via_getattr_module_alias_member_flagged(tmp_path: Path) -> None:
    """``ev = getattr(self, "b").eval`` 后 ``ev(...)`` 报 1 条 eval。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    self.b = builtins

                def run(self):
                    ev = getattr(self, "b").eval
                    ev("1 + 1")
            """
        },
    )
    _one_violation(root, "eval")


def test_getattr_member_via_getattr_module_alias_flagged(tmp_path: Path) -> None:
    """``getattr(self, "b").getattr(builtins, "eval")(...)`` 报 1 条 getattr-builtins:eval。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    self.b = builtins

                def run(self):
                    getattr(self, "b").getattr(builtins, "eval")("1 + 1")
            """
        },
    )
    _one_violation(root, "getattr-builtins:eval")


# ── 下标基下标形 ──────────────────────────────────────────────────


def test_subscript_base_subscript_call_eval_flagged(tmp_path: Path) -> None:
    """``d["b"]["eval"] (...)`` 报 1 条 subscript:eval。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self, d):
                    d["b"] = builtins

                def run(self, d):
                    d["b"]["eval"]("1 + 1")
            """
        },
    )
    _one_violation(root, "subscript:eval")


def test_subscript_base_subscript_name_flagged(tmp_path: Path) -> None:
    """``ev = d["b"]["eval"]`` 后 ``ev(...)`` 报 1 条 eval（ADR-515 已覆盖，回归锁定）。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self, d):
                    d["b"] = builtins

                def run(self, d):
                    ev = d["b"]["eval"]
                    ev("1 + 1")
            """
        },
    )
    _one_violation(root, "eval")


def test_subscript_base_subscript_exec_flagged(tmp_path: Path) -> None:
    """``d["b"]["exec"] (...)`` 报 1 条 subscript:exec。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self, d):
                    d["b"] = builtins

                def run(self, d):
                    d["b"]["exec"]("x = 1")
            """
        },
    )
    _one_violation(root, "subscript:exec")


def test_subscript_base_subscript_const_key_flagged(tmp_path: Path) -> None:
    """``d["b"][k] (...)``（``k = "eval"``）报 1 条 subscript:eval。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self, d):
                    d["b"] = builtins

                def run(self, d):
                    k = "eval"
                    d["b"][k]("1 + 1")
            """
        },
    )
    _one_violation(root, "subscript:eval")


def test_getattr_module_alias_subscript_member_call_flagged(tmp_path: Path) -> None:
    """``getattr(self, "b")["eval"] (...)`` 报 1 条 subscript:eval。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    self.b = builtins

                def run(self):
                    getattr(self, "b")["eval"]("1 + 1")
            """
        },
    )
    _one_violation(root, "subscript:eval")


# ── 下标形 getattr ────────────────────────────────────────────────


def test_subscript_getattr_via_module_alias_attr_flagged(tmp_path: Path) -> None:
    """``self.b["getattr"](builtins, "eval")(...)`` 报 1 条 getattr-builtins:eval。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    self.b = builtins

                def run(self):
                    self.b["getattr"](builtins, "eval")("1 + 1")
            """
        },
    )
    _one_violation(root, "getattr-builtins:eval")


def test_subscript_getattr_via_module_alias_subscript_flagged(tmp_path: Path) -> None:
    """``d["b"]["getattr"](builtins, "eval")(...)`` 报 1 条 getattr-builtins:eval。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self, d):
                    d["b"] = builtins

                def run(self, d):
                    d["b"]["getattr"](builtins, "eval")("1 + 1")
            """
        },
    )
    _one_violation(root, "getattr-builtins:eval")


def test_chain_name_via_subscript_getattr_flagged(tmp_path: Path) -> None:
    """``g = self.b["getattr"]`` 后 ``g(builtins, "eval")(...)`` 报 1 条 getattr-builtins:eval。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    self.b = builtins

                def run(self):
                    g = self.b["getattr"]
                    g(builtins, "eval")("1 + 1")
            """
        },
    )
    _one_violation(root, "getattr-builtins:eval")


def test_subscript_getattr_builtins_single_segment_flagged(tmp_path: Path) -> None:
    """``builtins["getattr"](builtins, "eval")(...)`` 报 1 条 getattr-builtins:eval。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def run(self):
                    builtins["getattr"](builtins, "eval")("1 + 1")
            """
        },
    )
    _one_violation(root, "getattr-builtins:eval")


def test_subscript_getattr_builtins_alias_flagged(tmp_path: Path) -> None:
    """``b["getattr"](builtins, "eval")(...)``（``import builtins as b``）报 1 条 getattr-builtins:eval。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins as b

            class H:
                def run(self):
                    b["getattr"](builtins, "eval")("1 + 1")
            """
        },
    )
    _one_violation(root, "getattr-builtins:eval")


# ── 放行 ──────────────────────────────────────────────────────────


def test_getattr_module_alias_non_dangerous_clean(tmp_path: Path) -> None:
    """``getattr(self, "b").open(...)`` 成员名非危险，不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    self.b = builtins

                def run(self):
                    getattr(self, "b").open("x")
            """
        },
    )
    _no_violations(root)


def test_subscript_base_subscript_non_dangerous_clean(tmp_path: Path) -> None:
    """``d["b"]["open"] (...)`` 下标键非危险，不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self, d):
                    d["b"] = builtins

                def run(self, d):
                    d["b"]["open"]("x")
            """
        },
    )
    _no_violations(root)


def test_subscript_getattr_non_dangerous_clean(tmp_path: Path) -> None:
    """``self.b["getattr"](builtins, "open")(...)`` 成员名非危险，不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    self.b = builtins

                def run(self):
                    self.b["getattr"](builtins, "open")("x")
            """
        },
    )
    _no_violations(root)


# ── 重绑清除 ──────────────────────────────────────────────────────


def test_getattr_module_alias_rebind_to_os_clean(tmp_path: Path) -> None:
    """``self.b`` 重绑为 ``os`` 后 ``getattr(self, "b").eval(...)`` 不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins
            import os

            class H:
                def __init__(self):
                    self.b = builtins

                def run(self):
                    self.b = os
                    getattr(self, "b").eval("1 + 1")
            """
        },
    )
    _no_violations(root)


def test_getattr_module_alias_delete_clears_clean(tmp_path: Path) -> None:
    """``del self.b`` 后 ``getattr(self, "b").eval(...)`` 不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    self.b = builtins

                def run(self):
                    del self.b
                    getattr(self, "b").eval("1 + 1")
            """
        },
    )
    _no_violations(root)


def test_subscript_module_alias_rebind_to_os_clean(tmp_path: Path) -> None:
    """``d["b"]`` 重绑为 ``os`` 后 ``d["b"]["eval"] (...)`` 不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins
            import os

            class H:
                def __init__(self, d):
                    d["b"] = builtins

                def run(self, d):
                    d["b"] = os
                    d["b"]["eval"]("1 + 1")
            """
        },
    )
    _no_violations(root)


def test_getattr_module_alias_middle_rebind_clears_clean(tmp_path: Path) -> None:
    """``self.obj`` 重绑后 ``getattr(self.obj, "b").eval(...)`` 不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    self.obj.b = builtins

                def run(self):
                    self.obj = other
                    getattr(self.obj, "b").eval("1 + 1")
            """
        },
    )
    _no_violations(root)


def test_getattr_module_alias_root_rebind_clears_clean(tmp_path: Path) -> None:
    """``self`` 根名重绑后 ``getattr(self, "b").eval(...)`` 不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    self.b = builtins
                    self = other

                def run(self):
                    getattr(self, "b").eval("1 + 1")
            """
        },
    )
    _no_violations(root)


def test_getattr_module_alias_unbound_clean(tmp_path: Path) -> None:
    """``getattr(self, "c").eval(...)`` 未绑定，不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    self.b = builtins

                def run(self):
                    getattr(self, "c").eval("1 + 1")
            """
        },
    )
    _no_violations(root)


def test_getattr_module_alias_non_module_binding_clean(tmp_path: Path) -> None:
    """``self.b = os`` 后 ``getattr(self, "b").eval(...)`` 非模块绑定，不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import os

            class H:
                def __init__(self):
                    self.b = os

                def run(self):
                    getattr(self, "b").eval("1 + 1")
            """
        },
    )
    _no_violations(root)


# ── 常量传播 ──────────────────────────────────────────────────────


def test_getattr_module_alias_member_const_chain_flagged(tmp_path: Path) -> None:
    """``getattr(self, j).eval(...)``（``j = k``，``k = "b"``）报 1 条 builtins.eval。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    self.b = builtins

                def run(self):
                    k = "b"
                    j = k
                    getattr(self, j).eval("1 + 1")
            """
        },
    )
    _one_violation(root, "builtins.eval")


def test_subscript_base_subscript_const_key_chain_flagged(tmp_path: Path) -> None:
    """``d["b"][j] (...)``（``j = k``，``k = "eval"``）报 1 条 subscript:eval。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self, d):
                    d["b"] = builtins

                def run(self, d):
                    k = "eval"
                    j = k
                    d["b"][j]("1 + 1")
            """
        },
    )
    _one_violation(root, "subscript:eval")


def test_getattr_via_getattr_module_alias_member_const_chain_flagged(
    tmp_path: Path,
) -> None:
    """``getattr(getattr(self, "b"), k)(...)``（``k = "eval"``）报 1 条 getattr-builtins:eval。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    self.b = builtins

                def run(self):
                    k = "eval"
                    getattr(getattr(self, "b"), k)("1 + 1")
            """
        },
    )
    _one_violation(root, "getattr-builtins:eval")


# ── 其余绑定形态 ──────────────────────────────────────────────────


def test_getattr_module_alias_unpack_flagged(tmp_path: Path) -> None:
    """``self.b, _ = builtins, None`` 后 ``getattr(self, "b").eval(...)`` 报 1 条 builtins.eval。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def run(self):
                    self.b, _ = builtins, None
                    getattr(self, "b").eval("1 + 1")
            """
        },
    )
    _one_violation(root, "builtins.eval")


def test_subscript_module_alias_unpack_flagged(tmp_path: Path) -> None:
    """``d["b"], _ = builtins, None`` 后 ``d["b"]["eval"] (...)`` 报 1 条 subscript:eval。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def run(self, d):
                    d["b"], _ = builtins, None
                    d["b"]["eval"]("1 + 1")
            """
        },
    )
    _one_violation(root, "subscript:eval")


# ── 下标清除 ──────────────────────────────────────────────────────


def test_subscript_module_alias_nonconst_key_clears_clean(tmp_path: Path) -> None:
    """``d[k] = builtins``（``k`` 非常量）清掉该基路径的下标绑定，``d["b"]["eval"] (...)`` 不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self, d):
                    d["b"] = builtins
                    d[k] = print

                def run(self, d):
                    d["b"]["eval"]("1 + 1")
            """
        },
    )
    _no_violations(root)


# ── 不在口径内 ────────────────────────────────────────────────────


def test_subscript_mid_path_out_of_scope(tmp_path: Path) -> None:
    """下标在属性路径中间 ``d["k"].b.eval`` 不在口径内，不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self, d):
                    d["k"].b = builtins

                def run(self, d):
                    d["k"].b.eval("1 + 1")
            """
        },
    )
    _no_violations(root)


def test_triple_nested_target_out_of_scope(tmp_path: Path) -> None:
    """三重嵌套目标形 ``getattr(f(), "g")(...)(...)`` 不在口径内，不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f():
                return getattr(f(), "g")(builtins, "eval")("1 + 1")
            """
        },
    )
    _no_violations(root)


def test_getattr_member_nonconst_out_of_scope(tmp_path: Path) -> None:
    """``getattr(self, k).eval(...)``（``k`` 不在常量表内）不在口径内，不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    self.b = builtins

                def run(self, k):
                    getattr(self, k).eval("1 + 1")
            """
        },
    )
    _no_violations(root)


def test_getattr_attr_not_subscript_item_out_of_scope(tmp_path: Path) -> None:
    """``getattr(d, "b").eval(...)``（getattr 读属性、不是 dict 项）不在口径内，不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self, d):
                    d["b"] = builtins

                def run(self, d):
                    getattr(d, "b").eval("1 + 1")
            """
        },
    )
    _no_violations(root)


def test_subscript_base_subscript_unbound_out_of_scope(tmp_path: Path) -> None:
    """``d["b"]["eval"] (...)``（``d["b"]`` 未绑定）不在口径内，不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def run(self, d):
                    d["b"]["eval"]("1 + 1")
            """
        },
    )
    _no_violations(root)


def test_alias_via_attr_out_of_scope(tmp_path: Path) -> None:
    """``h = self.obj`` 后 ``h.b.eval(...)`` 别名经属性取得，不在口径内，不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    self.obj.b = builtins

                def run(self):
                    h = self.obj
                    h.b.eval("1 + 1")
            """
        },
    )
    _no_violations(root)


# ── 先用后定 ──────────────────────────────────────────────────────


def test_getattr_module_alias_use_before_def_flagged(tmp_path: Path) -> None:
    """先用后定：``getattr(self, "b").eval(...)`` 在 ``self.b = builtins`` 之前，仍报 1 条 builtins.eval。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def run(self):
                    x = getattr(self, "b").eval("1 + 1")
                    self.b = builtins
                    return x
            """
        },
    )
    _one_violation(root, "builtins.eval")


# ── 回归锁定 ──────────────────────────────────────────────────────


def test_getattr_returns_dangerous_fn_flagged(tmp_path: Path) -> None:
    """``getattr(self, "b")(...)``（``self.b`` 是危险函数本身）报 1 条 getattr-attr:eval。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    self.b = eval

                def run(self):
                    getattr(self, "b")("1 + 1")
            """
        },
    )
    _one_violation(root, "getattr-attr:eval")


def test_getattr_module_alias_import_alias_flagged(tmp_path: Path) -> None:
    """``import builtins as bi`` 后 ``self.b = bi`` 再 ``getattr(self, "b").eval(...)`` 报 1 条 builtins.eval。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins as bi

            class H:
                def __init__(self):
                    self.b = bi

                def run(self):
                    getattr(self, "b").eval("1 + 1")
            """
        },
    )
    _one_violation(root, "builtins.eval")


# ── 真实树 / 登记表 ───────────────────────────────────────────────


def test_real_tree_has_no_violations() -> None:
    """真实树：模块别名间接取得收口后仍零违规（全仓无此类执行调用点）。"""
    assert check_tree(_REPO_ROOT) == []


def test_real_tree_allowlist_keys_are_exact() -> None:
    """登记表恰好是 runner 的两处调用（run_script 内 compile + exec）。"""
    assert set(DYNAMIC_EXEC_ALLOWLIST) == {
        (
            "src/backend/integration/ott_script_runner.py",
            "run_script",
            "compile",
        ),
        (
            "src/backend/integration/ott_script_runner.py",
            "run_script",
            "exec",
        ),
    }


# ── 脚本入口 ──────────────────────────────────────────────────────


def test_checker_cli_module_alias_indirect_form(tmp_path: Path) -> None:
    """CLI：含 ``self.b = builtins; getattr(self, "b").eval(...)`` 的树 exit 1 且打印 builtins.eval；干净树 exit 0。"""
    clean = _write_tree(
        tmp_path / "clean",
        {"domain/a.py": "x = 1\n"},
    )
    ok = subprocess.run(
        [sys.executable, str(_SCRIPT), "--root", str(clean)],
        capture_output=True,
        text=True,
        check=False,
        encoding="utf-8",
        errors="replace",
    )
    assert ok.returncode == 0
    assert "动态执行面规则通过（ADR-518）" in ok.stdout

    dirty = _write_tree(
        tmp_path / "dirty",
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    self.b = builtins

                def run(self):
                    getattr(self, "b").eval("1 + 1")
            """
        },
    )
    bad = subprocess.run(
        [sys.executable, str(_SCRIPT), "--root", str(dirty)],
        capture_output=True,
        text=True,
        check=False,
        encoding="utf-8",
        errors="replace",
    )
    assert bad.returncode == 1
    assert "动态执行调用 builtins.eval" in bad.stdout
    assert "（ADR-518）" in bad.stdout
