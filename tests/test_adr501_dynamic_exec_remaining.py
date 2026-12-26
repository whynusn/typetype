"""ADR-501：生产代码动态执行面门禁剩余盲区收口——推导式目标遮蔽 +
双重嵌套 getattr 即时调用形 + 字符串常量传播后的非常量键。

收口 ADR-500 的已知局限：推导式目标内的同名局部变量遮蔽（只处理
Lambda / 函数定义的参数遮蔽）、双重嵌套 getattr 即时调用形
（``getattr(self, "g")(builtins, "eval") (...)``）、非常量下标键
（``d[k] (...)`` / ``getattr(builtins, k)``，``k`` 是字符串常量名）。
``for`` / ``with`` / 海象目标遮蔽已由绑定收集覆盖（回归锁死）。

本轮的判定口径（``scripts/check_dynamic_exec.py``，只管执行面）：
- 推导式遮蔽：列表 / 集合 / 字典 / 生成器推导式的目标名在推导式
  作用域内遮蔽同名 builtin（``[eval(x) for eval in funcs]`` 里的
  ``eval`` 是循环变量，不报）；遮蔽只作用于裸名调用；可迭代对象
  部分在外层作用域求值（``[x for x in eval("...")]`` 照报）；后一
  个生成器的可迭代对象与条件可见前一个生成器的目标名；推导式目标
  不进绑定收集（推导式之后同文件的 ``eval(...)`` 仍是 builtin，
  照报）；
- 双重嵌套 getattr：``getattr(self, "g")(builtins, "eval") (...)``
  （``self.g = getattr``）与
  ``getattr(builtins, "getattr")(builtins, "exec") (...)`` 两层还原
  后与单层即时调用形同一规则判定（种类仍是
  "getattr-builtins:<种类>"）；只取到 getattr 本身的调用
  （``getattr(self, "g")(builtins, "getattr")``）不是执行调用，
  不管；链式 ``ev = getattr(self, "g")(builtins, "eval")`` 后
  ``ev(...)`` 经右值还原同样报；
- 字符串常量传播：简单赋值 ``k = "eval"`` 把名字记为字符串常量，
  下标键 / getattr 成员名是该名字时按其常量值判定（``d[k] (...)`` /
  ``getattr(builtins, k) (...)`` / ``d[k] = eval`` 后 ``d["ev"]
  (...)``）；重绑为非常量或别的字符串时清除；常量表与绑定表同款
  全文件单趟、后绑覆盖先绑；
- 不在口径内（已知局限，见 ADR-501）：跨基名、嵌套属性基、经其他
  模块属性取得、``getattr`` 成员名不可见（既非字面量也非已记录的
  字符串常量）、``getattr`` 外层调用的目标不是名字；未绑定的属性形
  ``obj.eval(...)`` 不管（属性名是方法名，``dialog.exec()`` 同款）。

静态契约在改前 HEAD 上必红：新形态的判定测试在旧脚本上 0 违规
（探针 /tmp/adr501_probe，已删），新脚本逐一报且仅报 1 条；
推导式目标遮蔽的误报在旧脚本上报违规、新脚本上放行（见 ADR-501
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


# ── 推导式目标遮蔽 ──────────────────────────────────────────────────


def test_comp_list_target_shadowed(tmp_path: Path) -> None:
    """列表推导式目标名遮蔽 builtin：``[eval(x) for eval in funcs]`` 0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(funcs):
                return [eval(x) for eval in funcs]
            """
        },
    )
    assert _violations(root) == []


def test_comp_list_target_shadowed_with_condition(tmp_path: Path) -> None:
    """条件里的目标名调用同样遮蔽：``if eval(x)`` 0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(funcs):
                return [eval(x) for eval in funcs if eval(x)]
            """
        },
    )
    assert _violations(root) == []


def test_comp_set_target_shadowed(tmp_path: Path) -> None:
    """集合推导式目标名遮蔽：0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(funcs):
                return {eval(x) for eval in funcs}
            """
        },
    )
    assert _violations(root) == []


def test_comp_dict_target_shadowed(tmp_path: Path) -> None:
    """字典推导式目标名遮蔽：键与值里的调用 0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(funcs):
                return {eval: eval(v) for eval, v in funcs}
            """
        },
    )
    assert _violations(root) == []


def test_comp_dict_key_shadowed(tmp_path: Path) -> None:
    """字典推导式键里的目标名调用遮蔽：0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(funcs):
                return {eval(x): 1 for eval in funcs}
            """
        },
    )
    assert _violations(root) == []


def test_comp_genexp_target_shadowed(tmp_path: Path) -> None:
    """生成器表达式目标名遮蔽：0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(funcs):
                return list(eval(x) for eval in funcs)
            """
        },
    )
    assert _violations(root) == []


def test_comp_tuple_target_shadowed(tmp_path: Path) -> None:
    """元组目标名遮蔽：``for eval, _ in pairs`` 0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(pairs):
                return [eval(x) for eval, x in pairs]
            """
        },
    )
    assert _violations(root) == []


def test_comp_lambda_body_shadowed_by_target(tmp_path: Path) -> None:
    """推导式内的 Lambda 体同样见目标遮蔽：0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(funcs):
                return [lambda: eval(x) for eval in funcs]
            """
        },
    )
    assert _violations(root) == []


def test_comp_elt_bare_eval_reports(tmp_path: Path) -> None:
    """元素里的裸名 eval 不是目标：照报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(funcs):
                return [eval(x) for x in funcs]
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "动态执行调用 eval" in str(violations[0])


def test_comp_condition_bare_eval_reports(tmp_path: Path) -> None:
    """条件里的裸名 eval 不是目标：照报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(funcs):
                return [x for x in funcs if eval(x)]
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "动态执行调用 eval" in str(violations[0])


def test_comp_iter_call_reports(tmp_path: Path) -> None:
    """可迭代对象在外层作用域求值：``[x for x in eval(...)]`` 照报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f():
                return [x for x in eval("range(3)")]
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "动态执行调用 eval" in str(violations[0])


def test_comp_later_iter_sees_earlier_target(tmp_path: Path) -> None:
    """后一生成器的可迭代对象可见前一目标名：``eval(...)`` 遮蔽，0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(funcs):
                return [x for eval in funcs for x in eval("range(3)")]
            """
        },
    )
    assert _violations(root) == []


def test_comp_nested_outer_bare_eval_reports(tmp_path: Path) -> None:
    """嵌套推导式：内层目标遮蔽（0 条），外层裸名 eval 照报，共 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(funcs):
                return [eval(x) for x in [eval(y) for eval in funcs]]
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "动态执行调用 eval" in str(violations[0])


def test_comp_nested_iter_sees_outer_target(tmp_path: Path) -> None:
    """内层推导式的可迭代对象在外层推导式作用域求值：目标遮蔽，0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(funcs):
                return [[y for y in eval("range(3)")] for eval in funcs]
            """
        },
    )
    assert _violations(root) == []


def test_comp_target_does_not_leak(tmp_path: Path) -> None:
    """推导式目标不进绑定收集：推导式之后同文件的 eval 仍是 builtin，报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(funcs):
                xs = [eval(x) for eval in funcs]
                return eval("1 + 1")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "动态执行调用 eval" in str(violations[0])


# ── 双重嵌套 getattr 即时调用形 ─────────────────────────────────────


def test_double_getattr_via_attr_member_flagged(tmp_path: Path) -> None:
    """``getattr(self, "g")(builtins, "eval") (...)`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            class H:
                def __init__(self):
                    self.g = getattr

                def run(self):
                    return getattr(self, "g")(builtins, "eval")("1 + 1")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "动态执行调用 getattr-builtins:eval" in str(violations[0])


def test_double_getattr_via_builtins_flagged(tmp_path: Path) -> None:
    """``getattr(builtins, "getattr")(builtins, "exec") (...)`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f():
                return getattr(builtins, "getattr")(builtins, "exec")("x = 1")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "动态执行调用 getattr-builtins:exec" in str(violations[0])


def test_double_getattr_alias_chain_flagged(tmp_path: Path) -> None:
    """链式 ``ev = getattr(self, "g")(builtins, "eval")`` 后 ``ev(...)`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            class H:
                def __init__(self):
                    self.g = getattr

                def run(self):
                    ev = getattr(self, "g")(builtins, "eval")
                    return ev("1 + 1")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "动态执行调用 eval" in str(violations[0])


def test_double_getattr_only_takes_getattr_is_clean(tmp_path: Path) -> None:
    """只取到 getattr 本身：``getattr(self, "g")(builtins, "getattr")`` 0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            class H:
                def __init__(self):
                    self.g = getattr

                def run(self):
                    return getattr(self, "g")(builtins, "getattr")
            """
        },
    )
    assert _violations(root) == []


def test_double_getattr_non_getattr_inner_is_clean(tmp_path: Path) -> None:
    """内层不是 getattr 取得：``getattr(obj, "x")(builtins, "eval")`` 0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(obj):
                return getattr(obj, "x")(builtins, "eval")("1 + 1")
            """
        },
    )
    assert _violations(root) == []


def test_double_getattr_non_dangerous_member_is_clean(tmp_path: Path) -> None:
    """外层成员不是三形态：``getattr(self, "g")(builtins, "open")`` 0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            class H:
                def __init__(self):
                    self.g = getattr

                def run(self):
                    return getattr(self, "g")(builtins, "open")("x")
            """
        },
    )
    assert _violations(root) == []


# ── 字符串常量传播 ──────────────────────────────────────────────────


def test_const_key_subscript_call_flagged(tmp_path: Path) -> None:
    """``k = "eval"`` 后 ``d[k](...)`` 报 1 条（subscript:eval）。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "eval"
                return d[k]("1 + 1")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "动态执行调用 subscript:eval" in str(violations[0])


def test_const_key_getattr_member_flagged(tmp_path: Path) -> None:
    """``k = "eval"`` 后 ``getattr(builtins, k)(...)`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f():
                k = "eval"
                return getattr(builtins, k)("1 + 1")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "动态执行调用 getattr-builtins:eval" in str(violations[0])


def test_const_key_subscript_bind_flagged(tmp_path: Path) -> None:
    """``k = "ev"; d[k] = eval`` 后 ``d["ev"](...)`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "ev"
                d[k] = eval
                return d["ev"]("1 + 1")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "动态执行调用 subscript:eval" in str(violations[0])


def test_const_key_builtins_subscript_flagged(tmp_path: Path) -> None:
    """``k = "exec"`` 后 ``__builtins__[k](...)`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f():
                k = "exec"
                return __builtins__[k]("x = 1")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "动态执行调用 __builtins__['exec']" in str(violations[0])


def test_const_key_rebind_to_other_string_clears(tmp_path: Path) -> None:
    """重绑为别的字符串：``k = "open"`` 后 ``d[k](...)`` 0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "eval"
                k = "open"
                return d[k]("1 + 1")
            """
        },
    )
    assert _violations(root) == []


def test_const_key_rebind_to_nonconst_clears(tmp_path: Path) -> None:
    """重绑为非常量：``k = other`` 后 ``d[k](...)`` 0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d, other):
                k = "eval"
                k = other
                return d[k]("1 + 1")
            """
        },
    )
    assert _violations(root) == []


def test_const_key_tuple_unpack_flagged(tmp_path: Path) -> None:
    """解包绑定字符串常量：``k, _ = "eval", 1`` 后 ``d[k](...)`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k, _ = "eval", 1
                return d[k]("1 + 1")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "动态执行调用 subscript:eval" in str(violations[0])


def test_const_key_annassign_flagged(tmp_path: Path) -> None:
    """注解赋值绑定字符串常量：``k: str = "eval"`` 后 ``d[k](...)`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k: str = "eval"
                return d[k]("1 + 1")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "动态执行调用 subscript:eval" in str(violations[0])


def test_const_key_for_target_flagged(tmp_path: Path) -> None:
    """for 目标绑定字符串常量：``for k in ["eval"]`` 后 ``d[k](...)`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                for k in ["eval"]:
                    return d[k]("1 + 1")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "动态执行调用 subscript:eval" in str(violations[0])


def test_const_member_and_subscript_bind_combo_flagged(tmp_path: Path) -> None:
    """常量成员 + 下标绑定组合：``d["g"] = getattr(builtins, k)`` 后 ``d["g"](...)`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "exec"
                d["g"] = getattr(builtins, k)
                return d["g"]("x = 1")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "动态执行调用 subscript:exec" in str(violations[0])


def test_const_key_getattr_expr_subscript_form_flagged(tmp_path: Path) -> None:
    """常量键的 getattr 表达式下标形：``k = "g"; d[k](builtins, "eval")`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                d["g"] = getattr
                k = "g"
                return d[k](builtins, "eval")("1 + 1")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "动态执行调用 getattr-builtins:eval" in str(violations[0])


def test_nonconst_member_still_clean(tmp_path: Path) -> None:
    """成员名非常量且未记录：``getattr(builtins, name)(...)`` 0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(name):
                return getattr(builtins, name)("1 + 1")
            """
        },
    )
    assert _violations(root) == []


# ── for / with / 海象目标遮蔽（绑定收集已覆盖，回归锁死）────────────


def test_for_target_shadow_regression(tmp_path: Path) -> None:
    """``for eval in [print]`` 后 ``eval(...)`` 调的是循环变量，0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f():
                for eval in [print]:
                    pass
                return eval("1 + 1")
            """
        },
    )
    assert _violations(root) == []


def test_walrus_target_shadow_regression(tmp_path: Path) -> None:
    """``(eval := print)`` 后 ``eval(...)`` 0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f():
                (eval := print)
                return eval("1 + 1")
            """
        },
    )
    assert _violations(root) == []


def test_with_target_shadow_regression(tmp_path: Path) -> None:
    """``with open(...) as eval`` 后 ``eval(...)`` 0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f():
                with open("x") as eval:
                    pass
                return eval("1 + 1")
            """
        },
    )
    assert _violations(root) == []


def test_walrus_inside_comprehension_shadow_regression(tmp_path: Path) -> None:
    """推导式内海象绑定在外层作用域：之后 ``eval(...)`` 0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f():
                xs = [(eval := print) for x in [1]]
                return eval("1 + 1")
            """
        },
    )
    assert _violations(root) == []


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


def test_checker_cli_const_key_form(tmp_path: Path) -> None:
    """CLI：含 ``k = "eval"; d[k](...)`` 的树 exit 1 且打印 subscript:eval；干净树 exit 0。"""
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
            def f(d):
                k = "eval"
                return d[k]("1 + 1")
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
    assert "动态执行调用 subscript:eval" in bad.stdout
    assert "动态执行面违规 1 条" in bad.stdout
