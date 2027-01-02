"""ADR-499：生产代码动态执行面（eval/exec/compile）静态门禁。

收口分层门禁链（ADR-491–498）留下的执行面缺口：分层门禁只管导入面
（``import_module`` / ``__import__``），``eval`` / ``exec`` /
``compile`` 三形态不在任何门禁口径内——生产代码里顺手写一个
``eval(...)``，静态门禁与运行时门禁都看不见。探针（ADR-499 §背景）
实测：三形态裸调用与别名形态在既有门禁下全部 0 违规。

本轮的判定口径（``scripts/check_dynamic_exec.py``，只管执行面、不管
导入面；``__import__`` 仍归 ``scripts/check_layering.py``）：
- 裸名调用 ``eval(...)`` / ``exec(...)`` / ``compile(...)``（任何
  mode——``compile`` 无 mode 参数时默认就是 ``"exec"``）→ 违规；
- ``builtins.eval/exec/compile(...)`` 与 ``import builtins as b``
  后的 ``b.eval(...)``、``__builtins__.eval(...)`` → 违规；
- 别名还原：``ev = eval`` / ``from builtins import eval as ev`` /
  ``ev = builtins.exec`` / ``ev = getattr(builtins, \"exec\")`` 后
  ``ev(...)`` 与原名同一规则判定；``getattr`` 本身被别名时
  （``from builtins import getattr as g`` / ``g = getattr`` /
  ``g = builtins.getattr``）同样还原；
- 即时调用形 ``getattr(builtins, \"eval\")(...)`` /
  ``builtins.getattr(builtins, \"exec\")(...)``（成员名须是字符串
  字面量）→ 违规；成员名非常量不管；
- 下标形 ``__builtins__[\"eval\"](...)``（键须是字符串字面量）→ 违规；
  键非常量不管；
- 只判定“执行调用”，不判定“取得引用”：``x = eval``（不调用）、
  ``ev = builtins.exec``（只绑定）不管，调用时才报；
- 与三形态无关的调用不管：``dialog.exec()``（Qt 对话框方法）、
  ``re.compile(...)`` / ``obj.compile(...)``、
  ``getattr(obj, \"eval\")``、``getattr(builtins, \"open\")``；
- 绑定收集按源码顺序进行，后绑覆盖先绑，重绑为非执行值时清除绑定
  （``ev = print`` 之后 ``ev(...)`` 不再是动态执行；``def eval(): ...``
  定义同名函数后同文件内的 ``eval(...)`` 调用的是本地函数，不报）；
  ``for`` / ``with`` / 海象目标与 ADR-497 同款（字面量可还原时绑定，
  否则清空）。
- 登记制：三形态调用点必须逐个登记在 ``DYNAMIC_EXEC_ALLOWLIST``
  （键：仓库根相对路径 + 包围函数限定名 + 调用种类），未登记即违规；
  今天全仓只有沙箱 runner 的两处调用（``run_script`` 内 ``compile``
  + ``exec``，用户脚本执行入口，先经 script_safety AST 检查、再进
  独立子进程受限 globals 执行）。
- 不在口径内（已知局限，见 ADR-499）：属性 / 下标目标绑定
  （``self.ev = eval``）、``getattr(<基>, <非常量>)(...)``、getattr
  经属性取得、经其他模块属性取得的执行函数、Lambda 参数遮蔽、
  ``tests/`` / ``tools/`` 与 QML 侧。

静态契约在改前 HEAD 上必红：新门禁脚本缺失时，本文件的行为测试
无法导入脚本（``git stash push -u scripts/check_dynamic_exec.py``
后复核，见 ADR-499 §验证）。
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


def _kinds(violations: list) -> list[str]:
    return [str(v) for v in violations]


# ── 裸名调用 ──────────────────────────────────────────────────────────


def test_bare_eval_flagged(tmp_path: Path) -> None:
    """裸 ``eval(...)`` → 报 1 条动态执行违规。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f():
                return eval("1 + 1")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "动态执行调用 eval" in str(violations[0])


def test_bare_exec_flagged(tmp_path: Path) -> None:
    """裸 ``exec(...)`` → 报 1 条动态执行违规。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f():
                exec("x = 1")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "动态执行调用 exec" in str(violations[0])


def test_bare_compile_with_mode_flagged(tmp_path: Path) -> None:
    """裸 ``compile(..., mode="exec")`` → 报 1 条动态执行违规。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f():
                return compile("x = 1", "<s>", "exec")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "动态执行调用 compile" in str(violations[0])


def test_bare_compile_without_mode_flagged(tmp_path: Path) -> None:
    """裸 ``compile(...)`` 不传 mode（默认就是 "exec"）→ 同样报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f():
                return compile("x = 1", "<s>")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "动态执行调用 compile" in str(violations[0])


# ── builtins 属性形 ───────────────────────────────────────────────────


def test_builtins_eval_flagged(tmp_path: Path) -> None:
    """``builtins.eval(...)`` → 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins
            def f():
                return builtins.eval("1 + 1")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "builtins.eval" in str(violations[0])


def test_builtins_exec_flagged(tmp_path: Path) -> None:
    """``builtins.exec(...)`` → 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins
            def f():
                builtins.exec("x = 1")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "builtins.exec" in str(violations[0])


def test_builtins_compile_flagged(tmp_path: Path) -> None:
    """``builtins.compile(...)`` → 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins
            def f():
                return builtins.compile("x = 1", "<s>", "eval")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "builtins.compile" in str(violations[0])


# ── import 别名 ───────────────────────────────────────────────────────


def test_builtins_module_alias_flagged(tmp_path: Path) -> None:
    """``import builtins as b`` 后 ``b.eval(...)`` → 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins as b
            def f():
                return b.eval("1 + 1")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "builtins.eval" in str(violations[0])


def test_from_builtins_import_as_flagged(tmp_path: Path) -> None:
    """``from builtins import eval as ev`` 后 ``ev(...)`` → 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            from builtins import eval as ev
            def f():
                return ev("1 + 1")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "动态执行调用 eval" in str(violations[0])


def test_from_builtins_import_plain_flagged(tmp_path: Path) -> None:
    """``from builtins import exec`` 后 ``exec(...)`` → 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            from builtins import exec
            def f():
                exec("x = 1")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "动态执行调用 exec" in str(violations[0])


# ── 赋值别名 ──────────────────────────────────────────────────────────


def test_assignment_alias_eval_flagged(tmp_path: Path) -> None:
    """``ev = eval`` 后 ``ev(...)`` → 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            ev = eval
            def f():
                return ev("1 + 1")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "动态执行调用 eval" in str(violations[0])


def test_assignment_alias_builtins_attr_flagged(tmp_path: Path) -> None:
    """``ev = builtins.exec`` 后 ``ev(...)`` → 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins
            ev = builtins.exec
            def f():
                ev("x = 1")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "动态执行调用 exec" in str(violations[0])


def test_assignment_alias_getattr_flagged(tmp_path: Path) -> None:
    """``ev = getattr(builtins, "exec")`` 后 ``ev(...)`` → 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins
            ev = getattr(builtins, "exec")
            def f():
                ev("x = 1")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "动态执行调用 exec" in str(violations[0])


# ── getattr 即时调用形 ────────────────────────────────────────────────


def test_getattr_builtins_eval_immediate_flagged(tmp_path: Path) -> None:
    """``getattr(builtins, "eval")(...)`` 即时调用 → 报 1 条，且只报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins
            def f():
                return getattr(builtins, "eval")("1 + 1")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "getattr-builtins:eval" in str(violations[0])


def test_builtins_getattr_immediate_flagged(tmp_path: Path) -> None:
    """``builtins.getattr(builtins, "exec")(...)`` → 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins
            def f():
                builtins.getattr(builtins, "exec")("x = 1")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "getattr-builtins:exec" in str(violations[0])


def test_getattr_alias_immediate_flagged(tmp_path: Path) -> None:
    """``g = getattr`` 后 ``g(builtins, "compile")(...)`` → 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins
            g = getattr
            def f():
                return g(builtins, "compile")("x = 1", "<s>", "exec")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "getattr-builtins:compile" in str(violations[0])


def test_getattr_non_dangerous_member_is_clean(tmp_path: Path) -> None:
    """``getattr(builtins, "open")(...)``（成员名不是三形态）→ 不管。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins
            def f():
                return getattr(builtins, "open")("x")
            """
        },
    )
    assert _violations(root) == []


def test_getattr_nonconstant_member_out_of_scope(tmp_path: Path) -> None:
    """``getattr(builtins, name)(...)``（成员名非常量）→ 不在口径内。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins
            def f(name):
                return getattr(builtins, name)("x")
            """
        },
    )
    assert _violations(root) == []


def test_getattr_other_base_is_clean(tmp_path: Path) -> None:
    """``getattr(obj, "eval")(...)``（基名不是 builtins）→ 不管。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(obj):
                return getattr(obj, "eval")("x")
            """
        },
    )
    assert _violations(root) == []


# ── __builtins__ 形 ───────────────────────────────────────────────────


def test_dunder_builtins_subscript_flagged(tmp_path: Path) -> None:
    """``__builtins__["eval"](...)`` → 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f():
                return __builtins__["eval"]("1 + 1")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "__builtins__['eval']" in str(violations[0])


def test_dunder_builtins_subscript_nonconstant_out_of_scope(
    tmp_path: Path,
) -> None:
    """``__builtins__[k](...)``（键非常量）→ 不在口径内。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(k):
                return __builtins__[k]("x")
            """
        },
    )
    assert _violations(root) == []


def test_dunder_builtins_attr_flagged(tmp_path: Path) -> None:
    """``__builtins__.eval(...)`` → 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f():
                return __builtins__.eval("1 + 1")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "builtins.eval" in str(violations[0])


# ── 放行：与执行面无关 ────────────────────────────────────────────────


def test_dialog_exec_method_is_clean(tmp_path: Path) -> None:
    """``dialog.exec()``（Qt 对话框方法）→ 不管。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/a.py": """\
            def f(dialog):
                if dialog.exec():
                    return 1
                return 0
            """
        },
    )
    assert _violations(root) == []


def test_re_compile_is_clean(tmp_path: Path) -> None:
    """``re.compile(...)``（属性基名不是 builtins）→ 不管。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import re
            PATTERN = re.compile("x")
            """
        },
    )
    assert _violations(root) == []


def test_eval_reference_without_call_is_clean(tmp_path: Path) -> None:
    """``x = eval`` 只取得引用、不调用 → 不管。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f():
                x = eval
                return x
            """
        },
    )
    assert _violations(root) == []


def test_eval_in_string_and_comment_is_clean(tmp_path: Path) -> None:
    """字符串与注释里的 ``eval(...)`` → 不管。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            # eval("1 + 1")
            TEXT = "exec(\\"x = 1\\")"
            """
        },
    )
    assert _violations(root) == []


def test_local_def_shadows_builtin_is_clean(tmp_path: Path) -> None:
    """``def exec(): ...`` 定义同名函数后，``exec()`` 调的是本地函数 → 不管。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def exec():
                return 1
            def f():
                return exec()
            """
        },
    )
    assert _violations(root) == []


def test_rebind_clears_binding(tmp_path: Path) -> None:
    """``ev = eval`` 后 ``ev = print``，再调 ``ev(...)`` → 不管。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            ev = eval
            ev = print
            def f():
                ev("x")
            """
        },
    )
    assert _violations(root) == []


def test_for_target_clears_binding(tmp_path: Path) -> None:
    """``for ev in [print]:`` 目标绑定被清空，再调 ``ev(...)`` → 不管。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f():
                for ev in [print]:
                    ev("x")
            """
        },
    )
    assert _violations(root) == []


# ── 登记制白名单 ──────────────────────────────────────────────────────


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


def test_allowlisted_runner_shape_is_clean(tmp_path: Path) -> None:
    """与 runner 同形的登记调用（同文件、同函数、同种类）→ 零违规。"""
    root = _write_tree(
        tmp_path,
        {
            "integration/ott_script_runner.py": """\
            def run_script():
                code = compile("x = 1", "<s>", "exec")
                exec(code, {})
            """
        },
    )
    assert _violations(root) == []


def test_same_calls_in_other_function_flagged(tmp_path: Path) -> None:
    """同样两处调用换个函数名（未登记）→ 各报 1 条，共 2 条。"""
    root = _write_tree(
        tmp_path,
        {
            "integration/ott_script_runner.py": """\
            def run_other():
                code = compile("x = 1", "<s>", "exec")
                exec(code, {})
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 2
    assert "动态执行调用 compile" in str(violations[0])
    assert "动态执行调用 exec" in str(violations[1])


def test_nested_qualname_not_allowlisted(tmp_path: Path) -> None:
    """嵌套 ``outer.run_script`` 的 ``exec``（限定名不等于登记键）→ 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "integration/ott_script_runner.py": """\
            def outer():
                def run_script():
                    exec("x = 1")
            """
        },
    )
    violations = _violations(root)
    assert len(violations) == 1
    assert "动态执行调用 exec" in str(violations[0])


# ── 脚本入口 ──────────────────────────────────────────────────────────


def test_checker_cli_exit_codes(tmp_path: Path) -> None:
    """CLI：干净树 exit 0；含 ``eval`` 的树 exit 1 且打印违规路径。"""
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
        {"domain/a.py": "eval('1 + 1')\n"},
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
    assert "动态执行调用 eval" in bad.stdout
    assert "动态执行面违规 1 条" in bad.stdout
