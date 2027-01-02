"""ADR-515：生产代码动态执行面门禁经属性 / 下标持有的模块别名收口。

收口 ADR-513 的已知局限：模块对象本身经属性 / 下标持有
（``self.b = builtins``）、再经它取危险名调用
（``self.b.eval(...)``）——绑定侧自 ADR-500 起即把模块别名记进
属性 / 下标绑定表（值是 "builtins"，与危险种类 / "getattr" 同表），
读取侧 ``_call_kind`` / ``_resolve_value`` / ``_is_getattr_expr`` /
``_resolve_getattr_call`` 只认单名 builtins 基，``self.b.eval(...)``
等形态全部静默漏过（执行面无站点概念，不可见即不报，执行调用不走
``find_spec``、没有运行时兜底）。

本轮只补读取侧：新增 ``_resolve_module``（名字 / 属性 / 下标表达式
是否解析为 builtins 模块），全部调用判定点同款经它判定——
``_resolve_value``（名字 / 属性 / 下标右值还原）、``_is_getattr_expr``
/ ``_resolve_getattr_call``（getattr 即时调用形与经属性取得的
getattr）、``_call_kind`` 的属性分支。绑定侧一字不动：属性 / 下标
目标、解包 / ``for`` / ``with`` / 海象目标经同一条 ``_bind_target``
funnel，右值解析为 builtins 模块（或已记录的模块别名名）时同款登记。
重绑语义与 ADR-513 一致并向深层延伸：属性 / 下标重绑为非 builtins
只清该键；路径上的对象被重绑时其路径之下的深层绑定全部失效
（``self.obj`` 重绑清掉 ``self.obj.b.*``）；根名本身被重绑清掉以该名
为根的全部模块别名绑定；下标键非常量清掉该基路径的下标模块别名绑定。

本轮的判定口径（三分法不变，只管执行面）：
- 模块别名经属性 / 下标持有 + 直接调用：``self.b = builtins`` 后
  ``self.b.eval(...)``、``d["b"] = builtins`` 后 ``d["b"].eval(...)``
  与单名 ``b = builtins`` 后 ``b.eval(...)`` 同规则判定（种类
  "builtins.eval" 等）；``self.b.compile`` / ``self.b.exec`` 同款
  （种类 "builtins.compile" / "builtins.exec"）；``__builtins__``
  （``self.b = __builtins__``）、``import builtins as bi`` 后
  ``self.b = bi``、别名链（``b = builtins`` 后 ``self.b = b``）、
  属性→属性链（``self.c = builtins`` 后 ``self.b = self.c``）同款；
  嵌套属性基 ``self.obj.b`` / 经其他模块属性取得 ``mod.holder.b``
  同款；根别名处绑定并调用（``h = self.obj`` 后 ``h.b = builtins``
  再 ``h.b.eval(...)``）同款；
- 链式名字还原：``ev = self.b.eval`` / ``ev = d["b"].eval`` 后
  ``ev(...)``（种类 "eval"）；下标成员名字形 ``ev = self.b["eval"]``
  / ``ev = d["b"]["eval"]`` 同款；``g = self.b.getattr`` 后
  ``g(builtins, "eval")(...)``（种类 "getattr-builtins:eval"）；
- getattr 经模块别名：``getattr(self.b, "eval")(...)`` /
  ``getattr(d["b"], "eval")(...)`` → "getattr-builtins:eval"；
  ``self.b.getattr(builtins, "eval")(...)`` /
  ``d["b"].getattr(builtins, "eval")(...)``（getattr 经属性 / 下标
  持有的模块别名取得）同款；双重嵌套
  ``getattr(self.b, "getattr")(builtins, "eval")(...)`` 同款；成员名
  经常量（``k = "eval"``）同款；
- 解包 / ``for`` / ``with`` / 海象目标经同一条 ``_bind_target``
  funnel：``self.b, _ = builtins, None`` / ``for self.b in
  [builtins]:`` / ``with builtins as b:`` / ``(b := builtins)`` 后
  调用同规则判定；
- 下标调用形 ``self.b["eval"] (...)`` 仍按站点收口（种类
  "subscript:eval" 不变）；
- 不在口径内（已知局限，见 ADR-515）：下标在属性路径中间
  （``d["k"].b.eval``）；``getattr(f(), "g")(...)(...)`` 的三重嵌套
  目标形；``getattr(<基>, <非常量>)``（成员名
  不可见）。模块别名经 ``getattr`` 取得后调用
  （``getattr(self, "b").eval(...)`` 与 ``ev = getattr(self, "b")``
  后 ``ev.eval(...)``）与下标调用形的基本身是下标形
  （``d["b"]["eval"] (...)``）已由 ADR-518 收口，不再列入本轮局限。
  分层门禁（``check_layering.py``）同款形态已由 ADR-517 收口。

静态契约在改前 HEAD 上必红：探针（hidden_files/probe_adr515_exec_module_alias_attr.py，
旧口径结果见 hidden_files/probe_adr515_exec_module_alias_attr_old.out，新口径结果见
hidden_files/probe_adr515_exec_module_alias_attr_new.out）实测：P1–P18
旧为 0 条、新为 1 条；P19 旧新均为 1 条（绑定侧早已覆盖）；
P20–P23/P25–P28 旧新均为 0 条；P24 旧新均为 1 条
（种类 subscript:eval 不变）；P29–P32 不在口径内旧新均为 0 条；
真实树 0 违规，登记表不用动。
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


# ── 模块别名经属性 / 下标持有 + 直接调用 ───────────────────────────


def test_module_alias_attr_eval_flagged(tmp_path: Path) -> None:
    """``self.b = builtins`` 后 ``self.b.eval(...)`` 报 1 条 builtins.eval。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    self.b = builtins

                def run(self):
                    self.b.eval("1 + 1")
            """
        },
    )
    _one_violation(root, "builtins.eval")


def test_module_alias_subscript_eval_flagged(tmp_path: Path) -> None:
    """``d["b"] = builtins`` 后 ``d["b"].eval(...)`` 报 1 条 builtins.eval。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self, d):
                    d["b"] = builtins

                def run(self, d):
                    d["b"].eval("1 + 1")
            """
        },
    )
    _one_violation(root, "builtins.eval")


def test_module_alias_nested_attr_eval_flagged(tmp_path: Path) -> None:
    """嵌套属性基 ``self.obj.b = builtins`` 后调用报 1 条 builtins.eval。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    self.obj.b = builtins

                def run(self):
                    self.obj.b.eval("1 + 1")
            """
        },
    )
    _one_violation(root, "builtins.eval")


def test_module_alias_root_alias_flagged(tmp_path: Path) -> None:
    """根别名处绑定并调用：``h = self.obj`` 后 ``h.b = builtins`` 再 ``h.b.eval(...)`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    h = self.obj
                    h.b = builtins

                def run(self):
                    h.b.eval("1 + 1")
            """
        },
    )
    _one_violation(root, "builtins.eval")


def test_module_alias_dunder_builtins_flagged(tmp_path: Path) -> None:
    """``self.b = __builtins__`` 后 ``self.b.eval(...)`` 报 1 条 builtins.eval。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            class H:
                def __init__(self):
                    self.b = __builtins__

                def run(self):
                    self.b.eval("1 + 1")
            """
        },
    )
    _one_violation(root, "builtins.eval")


def test_module_alias_compile_flagged(tmp_path: Path) -> None:
    """``self.b = builtins`` 后 ``self.b.compile(...)`` 报 1 条 builtins.compile。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    self.b = builtins

                def run(self):
                    self.b.compile("1 + 1", "<s>", "eval")
            """
        },
    )
    _one_violation(root, "builtins.compile")


def test_module_alias_exec_flagged(tmp_path: Path) -> None:
    """``self.b = builtins`` 后 ``self.b.exec(...)`` 报 1 条 builtins.exec。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    self.b = builtins

                def run(self):
                    self.b.exec("x = 1")
            """
        },
    )
    _one_violation(root, "builtins.exec")


def test_module_alias_via_module_attribute_flagged(tmp_path: Path) -> None:
    """``mod.holder.b = builtins``（经其他模块属性取得）后调用报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self, mod):
                    mod.holder.b = builtins

                def run(self, mod):
                    mod.holder.b.eval("1 + 1")
            """
        },
    )
    _one_violation(root, "builtins.eval")


def test_module_alias_chain_via_name_flagged(tmp_path: Path) -> None:
    """别名链 ``b = builtins`` 后 ``self.b = b`` 再调用报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    b = builtins
                    self.b = b

                def run(self):
                    self.b.eval("1 + 1")
            """
        },
    )
    _one_violation(root, "builtins.eval")


def test_module_alias_import_alias_flagged(tmp_path: Path) -> None:
    """``import builtins as bi`` 后 ``self.b = bi`` 再调用报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins as bi

            class H:
                def __init__(self):
                    self.b = bi

                def run(self):
                    self.b.eval("1 + 1")
            """
        },
    )
    _one_violation(root, "builtins.eval")


def test_module_alias_attr_to_attr_chain_flagged(tmp_path: Path) -> None:
    """属性→属性链 ``self.c = builtins`` 后 ``self.b = self.c`` 再调用报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    self.c = builtins
                    self.b = self.c

                def run(self):
                    self.b.eval("1 + 1")
            """
        },
    )
    _one_violation(root, "builtins.eval")


def test_module_alias_attr_to_name_chain_flagged(tmp_path: Path) -> None:
    """属性→名字链 ``h = self.b`` 后 ``h.eval(...)`` 报 1 条（绑定侧早已覆盖）。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    self.b = builtins

                def run(self):
                    h = self.b
                    h.eval("1 + 1")
            """
        },
    )
    _one_violation(root, "builtins.eval")


# ── 解包 / for / with / 海象目标经同一条 funnel ─────────────────────


def test_module_alias_unpack_flagged(tmp_path: Path) -> None:
    """解包 ``self.b, _ = builtins, None`` 后调用报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    self.b, _ = builtins, None

                def run(self):
                    self.b.eval("1 + 1")
            """
        },
    )
    _one_violation(root, "builtins.eval")


def test_module_alias_for_flagged(tmp_path: Path) -> None:
    """``for self.b in [builtins]:`` 后调用报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def run(self):
                    for self.b in [builtins]:
                        self.b.eval("1 + 1")
            """
        },
    )
    _one_violation(root, "builtins.eval")


def test_module_alias_with_flagged(tmp_path: Path) -> None:
    """``with builtins as b:`` 后调用报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            def f():
                with builtins as b:
                    b.eval("1 + 1")
            """
        },
    )
    _one_violation(root, "builtins.eval")


def test_module_alias_walrus_flagged(tmp_path: Path) -> None:
    """海象 ``(b := builtins)`` 后调用报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            def f():
                (b := builtins)
                b.eval("1 + 1")
            """
        },
    )
    _one_violation(root, "builtins.eval")


# ── 链式名字还原（经属性 / 下标持有的模块取危险名）─────────────────


def test_chain_name_via_module_alias_attr_flagged(tmp_path: Path) -> None:
    """链式 ``ev = self.b.eval`` 后 ``ev(...)`` 报 1 条 eval。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    self.b = builtins

                def run(self):
                    ev = self.b.eval
                    ev("1 + 1")
            """
        },
    )
    _one_violation(root, "eval")


def test_chain_name_via_module_alias_subscript_flagged(tmp_path: Path) -> None:
    """链式 ``ev = d["b"].eval`` 后 ``ev(...)`` 报 1 条 eval。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self, d):
                    d["b"] = builtins

                def run(self, d):
                    ev = d["b"].eval
                    ev("1 + 1")
            """
        },
    )
    _one_violation(root, "eval")


def test_chain_name_via_module_alias_subscript_member_flagged(tmp_path: Path) -> None:
    """下标成员名字形 ``ev = self.b["eval"]`` 后 ``ev(...)`` 报 1 条 eval。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    self.b = builtins

                def run(self):
                    ev = self.b["eval"]
                    ev("1 + 1")
            """
        },
    )
    _one_violation(root, "eval")


def test_chain_name_via_module_alias_subscript_base_flagged(tmp_path: Path) -> None:
    """下标成员名字形 ``ev = d["b"]["eval"]`` 后 ``ev(...)`` 报 1 条 eval。"""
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


def test_getattr_name_via_module_alias_flagged(tmp_path: Path) -> None:
    """``g = self.b.getattr`` 后 ``g(builtins, "eval")(...)`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    self.b = builtins

                def run(self):
                    g = self.b.getattr
                    g(builtins, "eval")("1 + 1")
            """
        },
    )
    _one_violation(root, "getattr-builtins:eval")


# ── getattr 经模块别名 ──────────────────────────────────────────────


def test_getattr_via_module_alias_attr_flagged(tmp_path: Path) -> None:
    """``getattr(self.b, "eval")(...)`` 报 1 条 getattr-builtins:eval。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    self.b = builtins

                def run(self):
                    getattr(self.b, "eval")("1 + 1")
            """
        },
    )
    _one_violation(root, "getattr-builtins:eval")


def test_getattr_via_module_alias_subscript_flagged(tmp_path: Path) -> None:
    """``getattr(d["b"], "eval")(...)`` 报 1 条 getattr-builtins:eval。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self, d):
                    d["b"] = builtins

                def run(self, d):
                    getattr(d["b"], "eval")("1 + 1")
            """
        },
    )
    _one_violation(root, "getattr-builtins:eval")


def test_getattr_name_via_module_alias_attr_flagged(tmp_path: Path) -> None:
    """``self.b.getattr(builtins, "eval")(...)`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    self.b = builtins

                def run(self):
                    self.b.getattr(builtins, "eval")("1 + 1")
            """
        },
    )
    _one_violation(root, "getattr-builtins:eval")


def test_getattr_name_via_module_alias_subscript_flagged(tmp_path: Path) -> None:
    """``d["b"].getattr(builtins, "eval")(...)`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self, d):
                    d["b"] = builtins

                def run(self, d):
                    d["b"].getattr(builtins, "eval")("1 + 1")
            """
        },
    )
    _one_violation(root, "getattr-builtins:eval")


def test_double_nested_getattr_via_module_alias_flagged(tmp_path: Path) -> None:
    """双重嵌套 ``getattr(self.b, "getattr")(builtins, "eval")`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    self.b = builtins

                def run(self):
                    getattr(self.b, "getattr")(builtins, "eval")("1 + 1")
            """
        },
    )
    _one_violation(root, "getattr-builtins:eval")


def test_getattr_member_via_const_module_alias_flagged(tmp_path: Path) -> None:
    """成员名经常量 ``k = "eval"; getattr(self.b, k)`` 报 1 条。"""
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
                    getattr(self.b, k)("1 + 1")
            """
        },
    )
    _one_violation(root, "getattr-builtins:eval")


# ── 重绑清除语义 / 放行 ─────────────────────────────────────────────


def test_module_alias_rebind_to_os_clean(tmp_path: Path) -> None:
    """``self.b = builtins`` 后 ``self.b = os`` 再调用不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins
            import os

            class H:
                def __init__(self):
                    self.b = builtins
                    self.b = os

                def run(self):
                    self.b.eval("1 + 1")
            """
        },
    )
    _no_violations(root)


def test_module_alias_rebind_to_print_clean(tmp_path: Path) -> None:
    """``self.b = builtins`` 后 ``self.b = print`` 再调用不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    self.b = builtins
                    self.b = print

                def run(self):
                    self.b.eval("1 + 1")
            """
        },
    )
    _no_violations(root)


def test_module_alias_intermediate_rebind_clears_clean(tmp_path: Path) -> None:
    """``self.obj`` 重绑后旧嵌套模块别名绑定失效，调用不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    self.obj.b = builtins
                    self.obj = other

                def run(self):
                    self.obj.b.eval("1 + 1")
            """
        },
    )
    _no_violations(root)


def test_module_alias_attr_rebind_clears_only_key_clean(tmp_path: Path) -> None:
    """``self.obj.b`` 重绑为非 builtins 只清该键：同基 ``self.obj.c`` 的调用仍报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins
            import os

            class H:
                def __init__(self):
                    self.obj.b = builtins
                    self.obj.c = builtins
                    self.obj.b = os

                def run(self):
                    self.obj.b.eval("1 + 1")
                    self.obj.c.eval("1 + 1")
            """
        },
    )
    _one_violation(root, "builtins.eval")


def test_module_alias_root_rebind_clears_clean(tmp_path: Path) -> None:
    """根名 ``self`` 重绑后旧模块别名绑定失效，调用不报。"""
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
                    self.b.eval("1 + 1")
            """
        },
    )
    _no_violations(root)


def test_module_alias_subscript_key_nonconst_clears_clean(tmp_path: Path) -> None:
    """下标键非常量清掉该基路径的下标模块别名绑定，之后调用不报。"""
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
                    d["b"].eval("1 + 1")
            """
        },
    )
    _no_violations(root)


def test_module_alias_delete_clears_clean(tmp_path: Path) -> None:
    """``del self.b`` 后调用不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    self.b = builtins
                    del self.b

                def run(self):
                    self.b.eval("1 + 1")
            """
        },
    )
    _no_violations(root)


def test_module_alias_root_alias_rebind_in_run_clean(tmp_path: Path) -> None:
    """根名重绑语义：``h = self.obj`` 在 ``run`` 里重建是根名重绑，清掉 h 根的模块别名绑定，调用不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    h = self.obj
                    h.b = builtins

                def run(self):
                    h = self.obj
                    h.b.eval("1 + 1")
            """
        },
    )
    _no_violations(root)


def test_module_alias_non_dangerous_member_clean(tmp_path: Path) -> None:
    """``self.b = builtins`` 后 ``self.b.open(...)``（成员名不是三形态）不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    self.b = builtins

                def run(self):
                    self.b.open("x")
            """
        },
    )
    _no_violations(root)


def test_module_alias_unbound_clean(tmp_path: Path) -> None:
    """未绑定的 ``self.b.eval(...)``（``self.b`` 从未绑定为 builtins）不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            class H:
                def run(self):
                    self.b.eval("1 + 1")
            """
        },
    )
    _no_violations(root)


def test_getattr_via_module_alias_non_dangerous_clean(tmp_path: Path) -> None:
    """``getattr(self.b, "open")(...)``（成员名不是三形态）不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    self.b = builtins

                def run(self):
                    getattr(self.b, "open")("x")
            """
        },
    )
    _no_violations(root)


def test_getattr_via_module_alias_non_const_member_clean(tmp_path: Path) -> None:
    """``getattr(self.b, name)`` 成员名非常量不在口径内，不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    self.b = builtins

                def run(self, name):
                    getattr(self.b, name)("1 + 1")
            """
        },
    )
    _no_violations(root)


def test_module_alias_subscript_call_site_kind_unchanged(tmp_path: Path) -> None:
    """下标调用形 ``self.b["eval"] (...)`` 仍按站点收口，种类 subscript:eval 不变。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    self.b = builtins

                def run(self):
                    self.b["eval"]("1 + 1")
            """
        },
    )
    _one_violation(root, "subscript:eval")


# ── 不在口径内 ──────────────────────────────────────────────────────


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


def test_getattr_self_member_out_of_scope(tmp_path: Path) -> None:
    """``self.b`` 经 ``getattr(self, "b")`` 取得后调用已由 ADR-518 收口：报 1 条 builtins.eval。"""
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


def test_getattr_self_member_name_out_of_scope(tmp_path: Path) -> None:
    """``ev = getattr(self, "b")`` 后 ``ev.eval(...)`` 已由 ADR-518 收口：报 1 条 builtins.eval。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    self.b = builtins

                def run(self):
                    ev = getattr(self, "b")
                    ev.eval("1 + 1")
            """
        },
    )
    _one_violation(root, "builtins.eval")


def test_subscript_base_subscript_call_out_of_scope(tmp_path: Path) -> None:
    """下标调用形的基本身是下标形 ``d["b"]["eval"] (...)`` 已由 ADR-518 收口：报 1 条 subscript:eval。"""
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


# ── 真实树 / 登记表 ─────────────────────────────────────────────────


def test_real_tree_has_no_violations() -> None:
    """真实树：模块别名收口后仍零违规（全仓无此类执行调用点）。"""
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


def test_checker_cli_module_alias_attr_form(tmp_path: Path) -> None:
    """CLI：含 ``self.b = builtins; self.b.eval(...)`` 的树 exit 1 且打印 builtins.eval；干净树 exit 0。"""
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
                    self.b.eval("1 + 1")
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
