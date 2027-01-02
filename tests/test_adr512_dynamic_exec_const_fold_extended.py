"""ADR-512：生产代码动态执行面门禁字符串常量折叠扩展形态收口。

收口 ADR-510/511 的已知局限：执行面（``check_dynamic_exec.py``）的
``_fold_const_str`` 只认四形态——字符串重复（``"ev" * 1``）、``%`` 字典映射
（``"%(m)s" % {...}``）、``.format()`` 关键字实参（``"{name}".format(name=...)``）、
带转换 / 格式规约的占位（``"{0!r}"`` / ``"{:>10}"`` / ``f"{base:>10}"``）不在口径内——
折叠失败即不可见，执行调用被静默漏过（执行面无站点概念，不可见即不报）。
本轮把 ADR-511 的扩展折叠器搬到执行面：``*`` 重复（一边折叠为字符串、一边是
整数字面量时，含反射形）、``%`` 字典映射（键与值都可折叠时）、``.format()``
关键字实参（位置 / 关键字实参同款）与转换 / 格式规约（``!s`` / ``!r`` /
``!a`` 与规约同款按 Python 语义求值，嵌套规约递归折叠）；单次折叠结果超过
4096 字符即不可折叠（防 ``"a" * 100000`` 与 ``{:>100000}`` 式超大分配）。
``_bind_name`` 的常量登记分支与 ``_resolve_const_key`` 同款调用，一处折叠
覆盖全部常量使用点（下标键 / 成员名 / 绑定键 / 双重嵌套成员名）。

本轮的判定口径（三分法不变，只管执行面）：
- 折叠形态：字符串重复（字面量整数次，含一元 ``+`` / ``-`` 与反射形；``bool`` 不当
  整数）、``%`` 字典映射（字典字面量，键与值都可折叠为字符串；``**`` 解包不在口径内）、
  ``.format()`` 关键字实参（关键字值都可折叠；``**`` 解包不在口径内）与转换 / 格式
  规约（模板与实参都可折叠时按 ``str.format`` 真实语义求值，属性 / 下标占位同款）、
  f-string 转换 / 格式规约（``!s`` / ``!r`` / ``!a`` 与规约同款，嵌套规约递归折叠，
  规约非法时不折叠）；折叠值与字面量同款参与下标键 / 成员名 / 绑定键判定；绑定时按
  折叠时刻的表值登记（快照语义同款：源名后续重绑 / ``del`` 不影响已折叠的值；先用后定
  不传播——全文件单趟近似，见 ADR-501 已知局限）；
- 不在口径内（已知局限，见 ADR-512）：超限重复（结果超 4096 字符）、``%`` 字典缺键 /
  非字符串键 / ``**`` 解包、``.format()`` 关键字实参非常量 / ``**`` 解包 / 非法规约、
  f-string 非法规约、重复次数非整数字面量（``"a" * "b"``、``"a" * True``）、零 / 负
  重复折叠为空串（空串是字面量，不再是执行调用）；执行面无站点概念，折叠失败即不可见、
  不报，靠 code review 补位。

静态契约在改前 HEAD 上必红：探针（hidden_files/probe_adr512_exec_const_fold_extended.py，
旧口径结果见 hidden_files/probe_adr512_exec_const_fold_extended_old.out，新口径结果见
hidden_files/probe_adr512_exec_const_fold_extended_new.out）实测：P1–P13/P15/P18/P19/
P22/P24–P27 旧为 0 条、新为 1 条；P14/P16/P17/P20/P21/P23/P28–P43 旧新均为 0 条；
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


# ── 字符串重复：绑定 / 内联 / 反射 / 成员名 / 下标键 ────────────────


def test_repetition_bound_flagged(tmp_path: Path) -> None:
    """绑定重复 ``k = "eval" * 1`` 后 ``d[k](...)`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "eval" * 1
                return d[k]("1 + 1")
            """
        },
    )
    _one_violation(root, "subscript:eval")


def test_repetition_inline_flagged(tmp_path: Path) -> None:
    """内联重复拼接 ``k = "ev" * 1 + "al"`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "ev" * 1 + "al"
                return d[k]("1 + 1")
            """
        },
    )
    _one_violation(root, "subscript:eval")


def test_repetition_reflected_flagged(tmp_path: Path) -> None:
    """反射重复 ``k = 1 * "eval"`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = 1 * "eval"
                return d[k]("1 + 1")
            """
        },
    )
    _one_violation(root, "subscript:eval")


def test_getattr_member_repetition_flagged(tmp_path: Path) -> None:
    """成员名经重复 ``getattr(builtins, "eval" * 1)`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f():
                return getattr(builtins, "eval" * 1)("1 + 1")
            """
        },
    )
    _one_violation(root, "getattr-builtins:eval")


def test_subscript_key_repetition_flagged(tmp_path: Path) -> None:
    """下标键经重复 ``d["ev" * 1](...)``（``d["ev"]`` 已绑）报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            d = {}
            d["ev"] = eval

            def f():
                return d["ev" * 1]("1 + 1")
            """
        },
    )
    _one_violation(root, "subscript:eval")


def test_repetition_non_exec_clean(tmp_path: Path) -> None:
    """重复后非危险名（``k = "op" * 1 + "en"``）不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "op" * 1 + "en"
                return d[k]("x")
            """
        },
    )
    _no_violations(root)


def test_repetition_reflected_non_exec_clean(tmp_path: Path) -> None:
    """反射重复后非危险名（``k = 2 * "open"``）不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = 2 * "open"
                return d[k]("x")
            """
        },
    )
    _no_violations(root)


def test_repetition_zero_clean(tmp_path: Path) -> None:
    """零重复折叠为空串（``k = "eval" * 0``）：空串不是危险名，不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "eval" * 0
                return d[k]("1 + 1")
            """
        },
    )
    _no_violations(root)


def test_repetition_negative_clean(tmp_path: Path) -> None:
    """负重复折叠为空串（``k = "eval" * -1``）：不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "eval" * -1
                return d[k]("1 + 1")
            """
        },
    )
    _no_violations(root)


def test_repetition_huge_not_folded_clean(tmp_path: Path) -> None:
    """超限重复（``"a" * 100000``）不在口径内：不可见，不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "a" * 100000
                return d[k]("1 + 1")
            """
        },
    )
    _no_violations(root)


def test_repetition_nonint_count_not_folded_clean(tmp_path: Path) -> None:
    """重复次数非整数字面量（``"eval" * "b"``）不在口径内：不可见，不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "eval" * "b"
                return d[k]("1 + 1")
            """
        },
    )
    _no_violations(root)


def test_repetition_bool_count_not_folded_clean(tmp_path: Path) -> None:
    """重复次数是 ``bool``（``"eval" * True``）不在口径内：不可见，不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "eval" * True
                return d[k]("1 + 1")
            """
        },
    )
    _no_violations(root)


# ── % 字典映射：绑定 / 内联 / 名字实参 / 成员名 ────────────────────


def test_percent_dict_bound_flagged(tmp_path: Path) -> None:
    """``%`` 字典映射绑定 ``k = "%(m)s" % {"m": "eval"}`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "%(m)s" % {"m": "eval"}
                return d[k]("1 + 1")
            """
        },
    )
    _one_violation(root, "subscript:eval")


def test_percent_dict_inline_flagged(tmp_path: Path) -> None:
    """``%`` 字典映射内联成员名报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f():
                return getattr(builtins, "%(m)s" % {"m": "eval"})("1 + 1")
            """
        },
    )
    _one_violation(root, "getattr-builtins:eval")


def test_percent_dict_name_value_flagged(tmp_path: Path) -> None:
    """``%`` 字典映射名字实参（``{"m": m}``，``m`` 是常量）报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                m = "eval"
                k = "%(m)s" % {"m": m}
                return d[k]("1 + 1")
            """
        },
    )
    _one_violation(root, "subscript:eval")


def test_getattr_member_percent_dict_flagged(tmp_path: Path) -> None:
    """成员名经 ``%`` 字典映射（exec）报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f():
                return getattr(builtins, "%(n)s" % {"n": "exec"})("x = 1")
            """
        },
    )
    _one_violation(root, "getattr-builtins:exec")


def test_percent_dict_non_exec_clean(tmp_path: Path) -> None:
    """``%`` 字典映射后非危险名（``{"m": "open"}``）不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "%(m)s" % {"m": "open"}
                return d[k]("x")
            """
        },
    )
    _no_violations(root)


def test_percent_dict_missing_key_not_folded_clean(tmp_path: Path) -> None:
    """``%`` 字典缺键（``"%(m)s" % {"n": ...}``）不在口径内：不可见，不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "%(m)s" % {"n": "eval"}
                return d[k]("1 + 1")
            """
        },
    )
    _no_violations(root)


def test_percent_dict_nonstring_key_not_folded_clean(tmp_path: Path) -> None:
    """``%`` 字典非字符串键（``{1: ...}``）不在口径内：不可见，不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "%(m)s" % {1: "eval"}
                return d[k]("1 + 1")
            """
        },
    )
    _no_violations(root)


def test_percent_dict_unpacking_not_folded_clean(tmp_path: Path) -> None:
    """``%`` 字典 ``**`` 解包不在口径内：不可见，不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                m = {"m": "eval"}
                k = "%(m)s" % {**m}
                return d[k]("1 + 1")
            """
        },
    )
    _no_violations(root)


def test_percent_dict_nonconst_value_not_folded_clean(tmp_path: Path) -> None:
    """``%`` 字典值非常量不在口径内：不可见，不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "%(m)s" % {"m": get_name()}
                return d[k]("1 + 1")
            """
        },
    )
    _no_violations(root)


# ── .format() 关键字实参 / 转换 / 格式规约 ─────────────────────────


def test_format_kwargs_bound_flagged(tmp_path: Path) -> None:
    """``.format()`` 关键字实参绑定报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "{name}".format(name="eval")
                return d[k]("1 + 1")
            """
        },
    )
    _one_violation(root, "subscript:eval")


def test_format_kwargs_inline_flagged(tmp_path: Path) -> None:
    """``.format()`` 关键字实参内联成员名报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f():
                return getattr(builtins, "{name}".format(name="exec"))("x = 1")
            """
        },
    )
    _one_violation(root, "getattr-builtins:exec")


def test_format_mixed_args_flagged(tmp_path: Path) -> None:
    """``.format()`` 位置 + 关键字实参混合报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "{a}{b}".format(a="ev", b="al")
                return d[k]("1 + 1")
            """
        },
    )
    _one_violation(root, "subscript:eval")


def test_format_conversion_s_flagged(tmp_path: Path) -> None:
    """``.format()`` 转换 ``!s``（值不变）报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "{0!s}".format("eval")
                return d[k]("1 + 1")
            """
        },
    )
    _one_violation(root, "subscript:eval")


def test_format_conversion_r_clean(tmp_path: Path) -> None:
    """``.format()`` 转换 ``!r``（值带引号）不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "{0!r}".format("eval")
                return d[k]("1 + 1")
            """
        },
    )
    _no_violations(root)


def test_format_spec_unchanged_flagged(tmp_path: Path) -> None:
    """``.format()`` 格式规约不改值（``"{:>2}"``，值已超宽）报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "{:>2}".format("eval")
                return d[k]("1 + 1")
            """
        },
    )
    _one_violation(root, "subscript:eval")


def test_format_spec_pads_clean(tmp_path: Path) -> None:
    """``.format()`` 格式规约补空格后非危险名（``"{:>10}".format("eval")``）不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "{:>10}".format("eval")
                return d[k]("1 + 1")
            """
        },
    )
    _no_violations(root)


def test_format_attr_access_clean(tmp_path: Path) -> None:
    """``.format()`` 属性占位按真实语义求值（``"{0.__class__}"`` → ``"<class 'str'>"``）不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "{0.__class__}".format("eval")
                return d[k]("1 + 1")
            """
        },
    )
    _no_violations(root)


def test_format_kwargs_nonconst_not_folded_clean(tmp_path: Path) -> None:
    """``.format()`` 关键字实参非常量不在口径内：不可见，不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "{name}".format(name=get_name())
                return d[k]("1 + 1")
            """
        },
    )
    _no_violations(root)


def test_format_kwargs_unpacking_not_folded_clean(tmp_path: Path) -> None:
    """``.format()`` ``**`` 解包不在口径内：不可见，不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "{name}".format(**{"name": "eval"})
                return d[k]("1 + 1")
            """
        },
    )
    _no_violations(root)


def test_format_invalid_spec_not_folded_clean(tmp_path: Path) -> None:
    """``.format()`` 非法规约（``"{:>x}"``）不在口径内：不可见，不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "{:>x}".format("eval")
                return d[k]("1 + 1")
            """
        },
    )
    _no_violations(root)


# ── f-string 转换 / 格式规约 / 嵌套规约 ───────────────────────────


def test_fstring_format_spec_flagged(tmp_path: Path) -> None:
    """带格式规约的 f-string（``f"{base:>2}"``，值已超宽）报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                base = "eval"
                k = f"{base:>2}"
                return d[k]("1 + 1")
            """
        },
    )
    _one_violation(root, "subscript:eval")


def test_fstring_conversion_s_flagged(tmp_path: Path) -> None:
    """f-string 转换 ``!s``（值不变）报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                base = "eval"
                k = f"{base!s}"
                return d[k]("1 + 1")
            """
        },
    )
    _one_violation(root, "subscript:eval")


def test_fstring_conversion_a_clean(tmp_path: Path) -> None:
    """f-string 转换 ``!a``（``ascii()`` 与 ``repr()`` 同款带引号）不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                base = "eval"
                k = f"{base!a}"
                return d[k]("1 + 1")
            """
        },
    )
    _no_violations(root)


def test_fstring_conversion_r_clean(tmp_path: Path) -> None:
    """f-string 转换 ``!r``（值带引号）不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                base = "eval"
                k = f"{base!r}"
                return d[k]("1 + 1")
            """
        },
    )
    _no_violations(root)


def test_fstring_nested_spec_flagged(tmp_path: Path) -> None:
    """f-string 嵌套规约（``f"{base:{w}}"``，``w = "s"``）报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                base = "eval"
                w = "s"
                k = f"{base:{w}}"
                return d[k]("1 + 1")
            """
        },
    )
    _one_violation(root, "subscript:eval")


def test_fstring_spec_pads_clean(tmp_path: Path) -> None:
    """f-string 格式规约补空格后非危险名（``base = "ev"``）不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                base = "ev"
                k = f"{base:>10}"
                return d[k]("1 + 1")
            """
        },
    )
    _no_violations(root)


def test_fstring_invalid_spec_not_folded_clean(tmp_path: Path) -> None:
    """f-string 非法规约（``f"{base:>x}"``）不在口径内：不可见，不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                base = "eval"
                k = f"{base:>x}"
                return d[k]("1 + 1")
            """
        },
    )
    _no_violations(root)


# ── 快照 / 绑定键 / 名字链 / 双重嵌套经新形态 ─────────────────────


def test_repetition_snapshot_after_rebind_flagged(tmp_path: Path) -> None:
    """快照语义：``j = k * 1 + "al"`` 后 ``k`` 重绑为 ``"open"``，``d[j]`` 仍报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "ev"
                j = k * 1 + "al"
                k = "open"
                return d[j]("1 + 1")
            """
        },
    )
    _one_violation(root, "subscript:eval")


def test_subscript_binding_key_format_kwargs_flagged(tmp_path: Path) -> None:
    """下标绑定键经 ``.format()`` 关键字实参报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            d = {}
            d["{k}".format(k="ev")] = eval

            def f():
                return d["ev"]("1 + 1")
            """
        },
    )
    _one_violation(root, "subscript:eval")


def test_name_chain_through_repetition_flagged(tmp_path: Path) -> None:
    """名字链经重复（``j = k``，``k = "eval" * 1``）报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "eval" * 1
                j = k
                return d[j]("1 + 1")
            """
        },
    )
    _one_violation(root, "subscript:eval")


def test_double_nested_member_repetition_flagged(tmp_path: Path) -> None:
    """双重嵌套成员名经重复：``getattr(self, "g")(builtins, "eval" * 1)`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            class H:
                def __init__(self):
                    self.g = getattr

                def run(self):
                    return getattr(self, "g")(builtins, "eval" * 1)("1 + 1")
            """
        },
    )
    _one_violation(root, "getattr-builtins:eval")


# ── 真实树 / 登记表 ─────────────────────────────────────────────────


def test_real_tree_has_no_violations() -> None:
    """真实树：扩展形态常量传播后仍零违规（全仓无此类执行调用点）。"""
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


def test_checker_cli_const_fold_extended_form(tmp_path: Path) -> None:
    """CLI：含 ``k = "eval" * 1; d[k](...)`` 的树 exit 1 且打印 subscript:eval；干净树 exit 0。"""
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
                k = "eval" * 1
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
    assert "（ADR-518）" in bad.stdout
