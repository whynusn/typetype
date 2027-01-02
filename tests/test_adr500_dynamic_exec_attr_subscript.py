"""ADR-500：生产代码动态执行面门禁口径扩展——属性 / 下标目标与
getattr 经属性取得盲区收口 + 参数遮蔽误报修正。

收口 ADR-499 的已知局限：属性 / 下标目标绑定（``self.ev = eval`` 后
``self.ev(...)``）、``getattr`` 经属性取得（``self.g(builtins,
"eval")``）、``getattr(self, "ev")``（成员名是属性绑定名）与 Lambda /
函数参数遮蔽（``lambda eval: eval(...)`` 误报）。扩展形态与分层门禁
ADR-498 的属性 / 下标口径同款。

本轮的判定口径（``scripts/check_dynamic_exec.py``，只管执行面）：
- 属性绑定：``self.ev = eval`` / ``self.ev = builtins.exec`` /
  ``self.ev = getattr(builtins, "compile")`` 后 ``self.ev(...)`` 与
  名字别名同一规则判定（种类 "attr:eval" 等）；链式 ``ev2 = self.ev``
  后 ``ev2(...)`` 同样报；属性重绑为非执行值只清该键，基名本身被
  重绑清掉该基的全部属性 / 下标绑定；
- 下标绑定：``d["ev"] = eval`` 后 ``d["ev"](...)`` 同款判定（种类
  "subscript:eval" 等）；未绑定的下标字面量形 ``d["eval"](...)`` 按
  站点收口（报违规，须登记）；下标键非常量时清掉该基的全部下标绑定；
- ``getattr(self, "ev")(...)``（成员名是属性绑定名）→
  "getattr-attr:eval"；``self.g = getattr`` 后
  ``self.g(builtins, "eval")(...)`` → "getattr-builtins:eval"；
  ``d["g"] = getattr`` 后 ``d["g"](builtins, "exec")(...)`` 同款；
- ``ev = __builtins__["exec"]`` 后 ``ev(...)`` 同样报（下标右值还原，
  收口 ADR-499 的漏网）；``g2 = getattr(builtins, "getattr")`` 后
  ``g2(builtins, "exec")(...)`` 同样报；
- 参数遮蔽：Lambda / 函数定义的参数名在各自作用域内遮蔽同名 builtin
  （``lambda eval: eval(...)`` / ``def f(eval): return eval(...)``
  调的是参数，不报）；遮蔽只作用于裸名调用，属性 / 下标绑定仍按
  全文件收集判定（方法内 ``self.ev(...)`` 不受 ``self`` 参数影响）；
- 不在口径内（已知局限，见 ADR-500）：跨基名不还原（``self.ev`` 的
  绑定不用在 ``h.ev`` 上，名字口径的既定近似）、
  ``getattr(<基>, <非常量>)``、双重嵌套 getattr 即时调用形、推导式 /
  ``for`` / ``with`` 目标内的同名局部变量遮蔽；未绑定的属性形
  ``obj.eval(...)`` 不管（属性名是方法名，``dialog.exec()`` 同款）。
  嵌套属性基（``self.obj.ev``）已由 ADR-513 收口，builtins 模块经
  属性取得（``self.b = builtins`` 后 ``self.b.eval(...)``）已由
  ADR-515 收口，不再列入本轮局限。

静态契约在改前 HEAD 上必红：新形态的判定测试在旧脚本上 0 违规
（探针 /tmp/adr500_probe，已删），新脚本逐一报且仅报 1 条；
参数遮蔽的两则误报在旧脚本上报违规、新脚本上放行（见 ADR-500
§验证）。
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


# ── 属性绑定 ──────────────────────────────────────────────────────────


def test_attr_binding_eval_flagged(tmp_path: Path) -> None:
    """``self.ev = eval`` 后 ``self.ev(...)`` → 报 1 条 attr:eval。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            class H:
                def __init__(self):
                    self.ev = eval
                def run(self):
                    self.ev("1 + 1")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "动态执行调用 attr:eval" in str(violations[0])


def test_attr_binding_builtins_exec_flagged(tmp_path: Path) -> None:
    """``self.ex = builtins.exec`` 后 ``self.ex(...)`` → 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins
            class H:
                def __init__(self):
                    self.ex = builtins.exec
                def run(self):
                    self.ex("x = 1")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "动态执行调用 attr:exec" in str(violations[0])


def test_attr_binding_getattr_compile_flagged(tmp_path: Path) -> None:
    """``self.cp = getattr(builtins, "compile")`` 后调用 → 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins
            class H:
                def __init__(self):
                    self.cp = getattr(builtins, "compile")
                def run(self):
                    return self.cp("x = 1", "<s>", "exec")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "动态执行调用 attr:compile" in str(violations[0])


def test_attr_chain_alias_flagged(tmp_path: Path) -> None:
    """链式 ``ev2 = self.ev`` 后 ``ev2(...)`` → 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            class H:
                def __init__(self):
                    self.ev = eval
            ev2 = self.ev
            def f():
                return ev2("1 + 1")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "动态执行调用 eval" in str(violations[0])


def test_attr_rebind_clears_only_that_key(tmp_path: Path) -> None:
    """``self.ev = eval`` 后 ``self.ev = print``，再调 → 不管。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            class H:
                def __init__(self):
                    self.ev = eval
                    self.ev = print
                def run(self):
                    self.ev("1 + 1")
            """
        },
    )
    assert _violations(root) == []


def test_attr_base_rebind_clears_all_keys(tmp_path: Path) -> None:
    """基名本身被重绑（``holder = ...``）→ 该基的属性绑定全部失效。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            holder = object()
            holder.ev = eval
            holder = object()
            def f():
                holder.ev("1 + 1")
            """
        },
    )
    assert _violations(root) == []


def test_attr_other_key_untouched(tmp_path: Path) -> None:
    """同基的另一属性重绑不影响 ``self.ev`` 的绑定；只报 ev 一条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            class H:
                def __init__(self):
                    self.ev = eval
                    self.other = print
                def run(self):
                    self.ev("1 + 1")
                    self.other("x")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "动态执行调用 attr:eval" in str(violations[0])


def test_attr_builtins_via_attr_out_of_scope(tmp_path: Path) -> None:
    """``self.b = builtins`` 后 ``self.b.eval(...)`` 已入 ADR-515 口径：报 1 条 builtins.eval。"""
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
    violations = _violations(root)
    assert len(violations) == 1
    assert "动态执行调用 builtins.eval" in str(violations[0])


def test_unbound_attr_call_is_clean(tmp_path: Path) -> None:
    """未绑定的 ``obj.eval(...)``（属性名是方法名）→ 不管。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(obj):
                return obj.eval("1 + 1")
            """
        },
    )
    assert _violations(root) == []


def test_nested_attr_base_out_of_scope(tmp_path: Path) -> None:
    """嵌套属性基 ``self.obj.ev = eval`` 后 ``self.obj.ev(...)`` 已入 ADR-513 口径：报 1 条 attr:eval。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            class H:
                def __init__(self):
                    self.obj.ev = eval
                def run(self):
                    self.obj.ev("1 + 1")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "动态执行调用 attr:eval" in str(violations[0])


def test_cross_base_name_not_resolved(tmp_path: Path) -> None:
    """``self.ev`` 的绑定不用在另一基名 ``h.ev`` 上（名字口径的既定近似）。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            class H:
                def __init__(self):
                    self.ev = eval
            def f(h):
                h.ev("1 + 1")
            """
        },
    )
    assert _violations(root) == []


def test_for_target_attr_binding_flagged(tmp_path: Path) -> None:
    """``for self.ev in [eval]:`` 绑定后 ``self.ev(...)`` → 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f():
                for self.ev in [eval]:
                    self.ev("1 + 1")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "动态执行调用 attr:eval" in str(violations[0])


def test_with_target_attr_binding_flagged(tmp_path: Path) -> None:
    """``with eval as self.ev:`` 绑定后 ``self.ev(...)`` → 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f():
                with eval as self.ev:
                    self.ev("1 + 1")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "动态执行调用 attr:eval" in str(violations[0])


def test_tuple_for_target_binds_first_element(tmp_path: Path) -> None:
    """元组 for 目标按首个元素逐项绑定：``a`` 报 1 条，``b`` 不管。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f():
                for (a, b) in [(eval, print)]:
                    a("1 + 1")
                    b("x")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "动态执行调用 eval" in str(violations[0])


# ── getattr 经属性取得 ────────────────────────────────────────────────


def test_getattr_via_attr_flagged(tmp_path: Path) -> None:
    """``self.g = getattr`` 后 ``self.g(builtins, "eval")(...)`` → 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins
            class H:
                def __init__(self):
                    self.g = getattr
                def run(self):
                    self.g(builtins, "eval")("1 + 1")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "getattr-builtins:eval" in str(violations[0])


def test_getattr_via_attr_chain_flagged(tmp_path: Path) -> None:
    """链式 ``g2 = self.g``（self.g 是 getattr）后即时调用 → 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins
            class H:
                def __init__(self):
                    self.g = getattr
            g2 = self.g
            def f():
                return g2(builtins, "exec")("x = 1")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "getattr-builtins:exec" in str(violations[0])


def test_getattr_attr_member_flagged(tmp_path: Path) -> None:
    """``getattr(self, "ev")(...)``（成员名是属性绑定名）→ 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            class H:
                def __init__(self):
                    self.ev = eval
                def run(self):
                    return getattr(self, "ev")("1 + 1")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "getattr-attr:eval" in str(violations[0])


def test_getattr_attr_member_unbound_is_clean(tmp_path: Path) -> None:
    """``getattr(self, "ev")(...)`` 无属性绑定 → 不管。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            class H:
                def run(self):
                    return getattr(self, "ev")("1 + 1")
            """
        },
    )
    assert _violations(root) == []


def test_getattr_builtins_getattr_member_binds(tmp_path: Path) -> None:
    """``g2 = getattr(builtins, "getattr")`` 后即时调用 → 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins
            g2 = getattr(builtins, "getattr")
            def f():
                return g2(builtins, "exec")("x = 1")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "getattr-builtins:exec" in str(violations[0])


def test_getattr_call_itself_is_not_exec(tmp_path: Path) -> None:
    """``getattr(builtins, "getattr")(builtins, "eval")`` 只取函数、不执行 → 不管。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins
            def f():
                return getattr(builtins, "getattr")(builtins, "eval")
            """
        },
    )
    assert _violations(root) == []


# ── 下标绑定 ──────────────────────────────────────────────────────────


def test_subscript_binding_eval_flagged(tmp_path: Path) -> None:
    """``d["ev"] = eval`` 后 ``d["ev"](...)`` → 报 1 条 subscript:eval。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            d = {}
            d["ev"] = eval
            def f():
                d["ev"]("1 + 1")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "动态执行调用 subscript:eval" in str(violations[0])


def test_subscript_binding_builtins_exec_flagged(tmp_path: Path) -> None:
    """``d["ex"] = builtins.exec`` 后 ``d["ex"](...)`` → 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins
            d = {}
            d["ex"] = builtins.exec
            def f():
                d["ex"]("x = 1")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "动态执行调用 subscript:exec" in str(violations[0])


def test_subscript_binding_getattr_compile_flagged(tmp_path: Path) -> None:
    """``d["cp"] = getattr(builtins, "compile")`` 后调用 → 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins
            d = {}
            d["cp"] = getattr(builtins, "compile")
            def f():
                return d["cp"]("x = 1", "<s>", "exec")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "动态执行调用 subscript:compile" in str(violations[0])


def test_subscript_chain_alias_flagged(tmp_path: Path) -> None:
    """链式 ``ev2 = d["ev"]`` 后 ``ev2(...)`` → 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            d = {}
            d["ev"] = eval
            ev2 = d["ev"]
            def f():
                return ev2("1 + 1")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "动态执行调用 eval" in str(violations[0])


def test_subscript_rebind_clears_only_that_key(tmp_path: Path) -> None:
    """``d["ev"] = eval`` 后 ``d["ev"] = print``，再调 → 不管。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            d = {}
            d["ev"] = eval
            d["ev"] = print
            def f():
                d["ev"]("1 + 1")
            """
        },
    )
    assert _violations(root) == []


def test_subscript_other_key_untouched(tmp_path: Path) -> None:
    """同基的另一键重绑不影响 ``d["ev"]`` 的绑定；只报 ev 一条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            d = {}
            d["ev"] = eval
            d["other"] = print
            def f():
                d["ev"]("1 + 1")
                d["other"]("x")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "动态执行调用 subscript:eval" in str(violations[0])


def test_subscript_base_rebind_clears_all_keys(tmp_path: Path) -> None:
    """基名本身被重绑（``d = {}``）→ 该基的下标绑定全部失效。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            d = {}
            d["ev"] = eval
            d = {}
            def f():
                d["ev"]("1 + 1")
            """
        },
    )
    assert _violations(root) == []


def test_subscript_nonconstant_key_clears_base(tmp_path: Path) -> None:
    """下标键非常量的赋值（``d[k] = ...``）→ 该基的下标绑定全部失效。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            d = {}
            d["ev"] = eval
            def f(k):
                d[k] = print
                d["ev"]("1 + 1")
            """
        },
    )
    assert _violations(root) == []


def test_unbound_subscript_literal_flagged(tmp_path: Path) -> None:
    """未绑定的 ``d["eval"](...)``（下标字面量形）→ 按站点收口报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            d = {}
            def f():
                return d["eval"]("1 + 1")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "动态执行调用 subscript:eval" in str(violations[0])


def test_unbound_subscript_other_key_is_clean(tmp_path: Path) -> None:
    """未绑定的 ``d["open"](...)``（键不是危险名）→ 不管。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            d = {}
            def f():
                return d["open"]("x")
            """
        },
    )
    assert _violations(root) == []


def test_getattr_via_subscript_flagged(tmp_path: Path) -> None:
    """``d["g"] = getattr`` 后 ``d["g"](builtins, "exec")(...)`` → 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins
            d = {}
            d["g"] = getattr
            def f():
                d["g"](builtins, "exec")("x = 1")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "getattr-builtins:exec" in str(violations[0])


def test_dunder_builtins_subscript_value_binds(tmp_path: Path) -> None:
    """``ev = __builtins__["exec"]`` 后 ``ev(...)`` → 报 1 条（下标右值还原）。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f():
                ev = __builtins__["exec"]
                ev("x = 1")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "动态执行调用 exec" in str(violations[0])


def test_for_target_subscript_binding_flagged(tmp_path: Path) -> None:
    """``for d["ev"] in [eval]:`` 绑定后 ``d["ev"](...)`` → 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            d = {}
            def f():
                for d["ev"] in [eval]:
                    d["ev"]("1 + 1")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "动态执行调用 subscript:eval" in str(violations[0])


# ── 参数遮蔽 ──────────────────────────────────────────────────────────


def test_lambda_param_shadows_builtin(tmp_path: Path) -> None:
    """``lambda eval: eval(...)``（参数遮蔽 builtin）→ 不管。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            f = lambda eval: eval("1 + 1")
            """
        },
    )
    assert _violations(root) == []


def test_lambda_param_shadows_alias(tmp_path: Path) -> None:
    """``lambda ev: ev(...)``（参数遮蔽模块级别名）→ 不管。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            ev = eval
            f = lambda ev: ev("x")
            """
        },
    )
    assert _violations(root) == []


def test_lambda_shadow_is_scoped(tmp_path: Path) -> None:
    """遮蔽只在 Lambda 内有效：其后的 ``eval(...)`` 仍报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            f = lambda eval: eval("x")
            def g():
                return eval("1")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "动态执行调用 eval" in str(violations[0])


def test_function_param_shadows_builtin(tmp_path: Path) -> None:
    """``def f(eval): return eval(...)``（参数遮蔽 builtin）→ 不管。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(eval):
                return eval("1 + 1")
            """
        },
    )
    assert _violations(root) == []


def test_function_param_shadows_alias(tmp_path: Path) -> None:
    """``def f(ev): return ev(...)``（参数遮蔽模块级别名）→ 不管。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            ev = eval
            def f(ev):
                return ev("x")
            """
        },
    )
    assert _violations(root) == []


def test_nested_lambda_inherits_shadow(tmp_path: Path) -> None:
    """内层 Lambda 继承外层参数遮蔽 → 不管。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            f = lambda eval: (lambda: eval("x"))()
            """
        },
    )
    assert _violations(root) == []


def test_lambda_shadow_only_bare_names(tmp_path: Path) -> None:
    """遮蔽只作用于裸名：``lambda eval: builtins.eval(...)`` 仍报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins
            f = lambda eval: builtins.eval("1 + 1")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "builtins.eval" in str(violations[0])


def test_attr_binding_not_shadowed_by_self_param(tmp_path: Path) -> None:
    """方法内 ``self.ev(...)`` 不受 ``self`` 参数影响，仍报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            class H:
                def __init__(self):
                    self.ev = eval
                def run(self):
                    self.ev("1 + 1")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "动态执行调用 attr:eval" in str(violations[0])


# ── 登记制白名单 / 真实树 ─────────────────────────────────────────────


def test_real_tree_has_no_violations() -> None:
    """真实树：除登记的两处 runner 调用外，零违规。"""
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


# ── 脚本入口 ──────────────────────────────────────────────────────────


def test_checker_cli_attr_form(tmp_path: Path) -> None:
    """CLI：含 ``self.ev(...)`` 的树 exit 1 且打印 attr:eval；干净树 exit 0。"""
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
    assert "动态执行面规则通过" in ok.stdout

    dirty = _write_tree(
        tmp_path / "dirty",
        {
            "domain/a.py": """\
            class H:
                def __init__(self):
                    self.ev = eval
                def run(self):
                    self.ev("1 + 1")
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
    assert "动态执行调用 attr:eval" in bad.stdout
    assert "动态执行面违规 1 条" in bad.stdout
