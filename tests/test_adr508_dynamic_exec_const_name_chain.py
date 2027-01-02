"""ADR-508：生产代码动态执行面门禁字符串常量名字链传播收口。

收口 ADR-507 的已知局限：执行面（``check_dynamic_exec.py``）的
``const_strings`` 登记分支未改，名字链（``j = k``，``k = "eval"``）
不传播——下标键 / getattr 成员名是链式名字时按不可见收口，执行调用
被静默漏过（下标键经链时旧门禁 0 条）。本轮在
``_DynamicExecAliasCollector._bind_name`` 补名字链抄录
（``scripts/check_dynamic_exec.py``，ADR-507 同款快照语义）。

本轮的判定口径（三分法不变，只管执行面）：
- 名字链抄录：右值是已记录的字符串常量名时按快照语义抄录当前值
  （``j = k``；多级链逐级抄录；源名后续重绑 / ``del`` 不影响已抄录的
  值；先用后定不传播——全文件单趟近似，见 ADR-501 已知局限）；其余
  右值（非字符串常量 / 不可解析）仍清除该名字的常量记录；自赋值
  ``k = k`` 保留常量记录；
- 抄录后的名字与字面量同款：下标键 / getattr 成员名按记录值判定
  （``d[j] (...)`` / ``getattr(builtins, m) (...)`` /
  ``d[j] = eval`` / ``__builtins__[j] (...)`` / 双重嵌套 getattr
  外层成员名经链）；解包 / ``for`` / ``with`` / 海象 / 带注解赋值
  目标走同一条 ``_bind_target`` / ``_clear_target`` funnel，同样记 /
  清链式常量；
- 不在口径内（已知局限，见 ADR-508）：链自非常量（参数、调用结果、
  重绑为非常量）仍按不可见收口；名字链只认单名右值（属性 / 下标右值
  不传播；字符串拼接 / 格式化不在口径内）；嵌套属性基、经其他模块
  属性取得的执行函数。

静态契约在改前 HEAD 上必红：探针（hidden_files/probe_adr508_exec_name_chain.py，
旧口径结果见 hidden_files/probe_adr508_exec_name_chain_old.out，新口径结果见
hidden_files/probe_adr508_exec_name_chain_new.out）实测：P1–P9/P13–P19
旧为 0 条、新为 1 条；P10/P11/P12/P20/P21 旧新均为 0 条；真实树
0 违规，登记表不用动。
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


# ── 下标调用经链 ────────────────────────────────────────────────────


def test_subscript_call_const_chain_flagged(tmp_path: Path) -> None:
    """``k = "eval"; j = k`` 后 ``d[j](...)`` 报 1 条（subscript:eval）。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "eval"
                j = k
                return d[j]("1 + 1")
            """
        },
    )
    _one_violation(root, "subscript:eval")


def test_subscript_call_const_chain_three_levels_flagged(tmp_path: Path) -> None:
    """三级链 ``a -> b -> c`` 后 ``d[c](...)`` 报 1 条（subscript:eval）。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                a = "eval"
                b = a
                c = b
                return d[c]("1 + 1")
            """
        },
    )
    _one_violation(root, "subscript:eval")


def test_subscript_call_const_chain_exec_flagged(tmp_path: Path) -> None:
    """``k = "exec"; j = k`` 后 ``d[j](...)`` 报 1 条（subscript:exec）。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "exec"
                j = k
                return d[j]("x = 1")
            """
        },
    )
    _one_violation(root, "subscript:exec")


# ── 成员名 / 下标绑定目标 / __builtins__ / 双重嵌套经链 ─────────────


def test_getattr_member_const_chain_flagged(tmp_path: Path) -> None:
    """``k = "eval"; m = k`` 后 ``getattr(builtins, m)(...)`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f():
                k = "eval"
                m = k
                return getattr(builtins, m)("1 + 1")
            """
        },
    )
    _one_violation(root, "getattr-builtins:eval")


def test_getattr_member_const_chain_compile_flagged(tmp_path: Path) -> None:
    """``k = "compile"; m = k`` 后 ``getattr(builtins, m)(...)`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f():
                k = "compile"
                m = k
                return getattr(builtins, m)("x = 1", "<s>", "exec")
            """
        },
    )
    _one_violation(root, "getattr-builtins:compile")


def test_subscript_bind_target_const_chain_flagged(tmp_path: Path) -> None:
    """``k = "ev"; j = k; d[j] = eval`` 后 ``d[j](...)`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "ev"
                j = k
                d[j] = eval
                return d[j]("1 + 1")
            """
        },
    )
    _one_violation(root, "subscript:eval")


def test_builtins_subscript_const_chain_flagged(tmp_path: Path) -> None:
    """``k = "exec"; j = k`` 后 ``__builtins__[j](...)`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f():
                k = "exec"
                j = k
                return __builtins__[j]("x = 1")
            """
        },
    )
    _one_violation(root, "__builtins__['exec']")


def test_double_nested_getattr_member_const_chain_flagged(tmp_path: Path) -> None:
    """双重嵌套外层成员名经链：``getattr(self, "g")(builtins, m)`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            class H:
                def __init__(self):
                    self.g = getattr

                def run(self):
                    k = "eval"
                    m = k
                    return getattr(self, "g")(builtins, m)("1 + 1")
            """
        },
    )
    _one_violation(root, "getattr-builtins:eval")


def test_getattr_attr_binding_member_const_chain_flagged(tmp_path: Path) -> None:
    """属性绑定成员名经链：``self.ev = eval`` 后 ``getattr(self, j)`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            class H:
                def __init__(self):
                    self.ev = eval

                def run(self):
                    k = "ev"
                    j = k
                    return getattr(self, j)("1 + 1")
            """
        },
    )
    _one_violation(root, "getattr-attr:eval")


def test_subscript_getattr_func_const_chain_flagged(tmp_path: Path) -> None:
    """下标 getattr 函数经链：``d["g"] = getattr`` 后 ``d[j](builtins, "eval")`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            d = {}
            d["g"] = getattr

            def f():
                k = "g"
                j = k
                return d[j](builtins, "eval")("1 + 1")
            """
        },
    )
    _one_violation(root, "getattr-builtins:eval")


# ── 快照语义 ────────────────────────────────────────────────────────


def test_const_chain_snapshot_after_source_rebind(tmp_path: Path) -> None:
    """源重绑后快照保留：``k = "eval"; j = k; k = "open"`` 后 ``d[j]`` 仍报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "eval"
                j = k
                k = "open"
                return d[j]("1 + 1")
            """
        },
    )
    _one_violation(root, "subscript:eval")


def test_const_chain_snapshot_after_source_del(tmp_path: Path) -> None:
    """``del`` 源后快照保留：``k = "eval"; j = k; del k`` 后 ``d[j]`` 仍报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "eval"
                j = k
                del k
                return d[j]("1 + 1")
            """
        },
    )
    _one_violation(root, "subscript:eval")


def test_const_chain_self_assign_keeps_record(tmp_path: Path) -> None:
    """自赋值保留常量记录：``k = "eval"; k = k`` 后 ``d[k]`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "eval"
                k = k
                return d[k]("1 + 1")
            """
        },
    )
    _one_violation(root, "subscript:eval")


# ── 不在口径内 ──────────────────────────────────────────────────────


def test_const_chain_use_before_def_clean(tmp_path: Path) -> None:
    """先用后定不传播：``j = k`` 在 ``k`` 赋值之前，``d[j]`` 0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                j = k
                k = "eval"
                return d[j]("1 + 1")
            """
        },
    )
    assert _violations(root) == []


def test_const_chain_from_nonconst_clean(tmp_path: Path) -> None:
    """链自非常量不传播：``k = get_name()`` 后 ``j = k``，``d[j]`` 0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = get_name()
                j = k
                return d[j]("1 + 1")
            """
        },
    )
    assert _violations(root) == []


def test_const_chain_rebound_to_third_party_clean(tmp_path: Path) -> None:
    """链名重绑为第三方：``j = k`` 后 ``j = "open"``，``d[j]`` 0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "eval"
                j = k
                j = "open"
                return d[j]("1 + 1")
            """
        },
    )
    assert _violations(root) == []


# ── 绑定形态 funnel ─────────────────────────────────────────────────


def test_const_chain_unpack_flagged(tmp_path: Path) -> None:
    """解包链：``j, _ = k, None`` 后 ``d[j]`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "eval"
                j, _ = k, None
                return d[j]("1 + 1")
            """
        },
    )
    _one_violation(root, "subscript:eval")


def test_const_chain_for_binding_flagged(tmp_path: Path) -> None:
    """``for`` 绑定链：``for j in [k]`` 后 ``d[j]`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "eval"
                for j in [k]:
                    return d[j]("1 + 1")
            """
        },
    )
    _one_violation(root, "subscript:eval")


def test_const_chain_walrus_flagged(tmp_path: Path) -> None:
    """海象链：``(j := k)`` 后 ``d[j]`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "eval"
                if (j := k):
                    return d[j]("1 + 1")
            """
        },
    )
    _one_violation(root, "subscript:eval")


def test_const_chain_annassign_flagged(tmp_path: Path) -> None:
    """带注解赋值链：``j: str = k`` 后 ``d[j]`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "eval"
                j: str = k
                return d[j]("1 + 1")
            """
        },
    )
    _one_violation(root, "subscript:eval")


def test_const_chain_with_binding_flagged(tmp_path: Path) -> None:
    """``with`` 绑定链：``with k as j`` 后 ``d[j]`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "eval"
                with k as j:
                    return d[j]("1 + 1")
            """
        },
    )
    _one_violation(root, "subscript:eval")


# ── 经链到非危险名 ──────────────────────────────────────────────────


def test_subscript_call_const_chain_non_exec_clean(tmp_path: Path) -> None:
    """经链到非危险名：``k = "open"; j = k`` 后 ``d[j]`` 0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "open"
                j = k
                return d[j]("x")
            """
        },
    )
    assert _violations(root) == []


def test_getattr_member_const_chain_non_exec_clean(tmp_path: Path) -> None:
    """成员名经链到非危险名：``k = "open"; m = k`` 后 ``getattr(builtins, m)`` 0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f():
                k = "open"
                m = k
                return getattr(builtins, m)("x")
            """
        },
    )
    assert _violations(root) == []


# ── 真实树 / 登记表 ─────────────────────────────────────────────────


def test_real_tree_has_no_violations() -> None:
    """真实树：名字链常量传播后仍零违规（全仓无此类执行调用点）。"""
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


def test_checker_cli_const_chain_form(tmp_path: Path) -> None:
    """CLI：含 ``k = "eval"; j = k; d[j](...)`` 的树 exit 1 且打印 subscript:eval；干净树 exit 0。"""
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
            def f(d):
                k = "eval"
                j = k
                return d[j]("1 + 1")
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
    assert "（ADR-518）" in bad.stdout
