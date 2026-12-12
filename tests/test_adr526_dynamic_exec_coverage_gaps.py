"""ADR-526：生产代码动态执行面门禁剩余分支盲区目标测试收口。

收口 ``scripts/check_dynamic_exec.py`` 在 ADR-499→ADR-518 链闭合后仍剩
的分支覆盖盲区：以 ``coverage --branch`` 实测，9 个门禁测试文件合跑
359 则后脚本分支覆盖率 91%（缺 52 行，37 处分支未走完），本轮逐项收口
到 99%（仅剩 ``__main__`` 接线 1 行在 pytest 进程内统计缺失，子进程
冒烟已锁行为，属预期，见 ADR-525 同款处理）。

探针（``hidden_files/probe_adr526_dynamic_exec_gaps.py``）实测：41 组
触发形态逐一核对，预期违规数全部一次写对（含 2 组初版预期写错后以实测
为准修正：``from os import getattr`` 不遮蔽裸名 getattr——``_clear_name``
的 ``name != "getattr"`` 守卫有意保留裸名，仍报 1 条；``del`` 不接受星号
目标，星号清除改走 ``for *ev, _ in …`` 的 ``_bind_for_target`` 清除分支）。

本轮的判定口径不变（只补测试 + 一处死分支删除，见下），新增测试全部
是“行为锁定”：0 违规组锁定“不可见即不报、重绑即清除”，1 违规组锁定
“收口后仍报且仅报 1 条”。

死分支删除（``_call_kind`` 属性分支，旧 1297–1299 行）：第二重
``if _is_builtins_name(func.value, …)`` 检查恒不可达——``_is_builtins_name``
与 ``_resolve_module`` 对名字节点的判定条件完全相同（都在
``builtins_names`` 表内），凡能通过第二重检查的名字节点必已在第一重
``_resolve_module(…) == "builtins"`` 分支返回，两函数皆纯函数、无副
作用、返回值相同（``f"builtins.{func.attr}"``）。删除后 ``builtins.eval``
等仍在第一重分支返回（本文件 ``test_builtins_eval_direct_call`` 锁定），
全量门禁套件 + 全量测试复核（见 ADR-526 §验证）。

各组缺失行与触发形态（行号以改前文件计）：
- 折叠器：430（``_fold_const_int`` 一元操作数不可折叠）、449
  （``_format_width_too_large`` 中段数字超限）、496（``%`` 模板不可见）、
  501（``%`` 元组实参有不可见）、522（``%`` 单实参不可见）、525–526
  （``%`` 求值报 TypeError）、534（``.format()`` 模板不可见）、562
  （``.format()`` 关键字实参不可见）、574（f-string 段不可见）、580
  （f-string 规约不可见）。
- 解析器：373（``_resolve_getattr_module`` 一参 getattr）、382（目标
  调用形）、613（``_resolve_value`` 属性路径中间下标）、621
  （``builtins.getattr`` 属性绑定）、632（``_resolve_value`` 下标基非
  名字 / 属性 / 下标 / 调用）、696（``_is_getattr_expr`` 属性路径中
  间下标）、750（getattr 经模块别名取模块后再调）、753（getattr 基非
  builtins 时第二操作数求值）、765（getattr 成员非危险名）。
- 绑定清除：896（builtins 别名重绑清除）、900（getattr 别名重绑清除）、
  937（``_clear_name("getattr")`` 跳过裸名丢弃）、959（属性绑定基是下
  标属性链）、983（下标绑定基是下标属性链）。
- 清除目标：1020（``del`` 属性基下标形）、1022（``del`` 属性基路径不
  可见）、1026（``del`` 下标基调用形）、1029（``del`` 下标基路径不可
  见）、1032（``del`` 清下标绑定）、1038–1039（``for`` 星号目标清除，
  ``del`` 不接受星号目标，见探针）。
- 导入 / 异步 / 推导式：1063–1064（``from builtins import getattr``）、
  1069（``from`` 非 builtins 遮蔽危险名 / getattr 名）、1115（``async
  for``）、1124（``async with``）、1186–1188（推导式星号目标遮蔽）、
  1226（``async def`` 参数遮蔽）。
- 调用判定 / 文件 / 入口：1296（``builtins.eval`` 直接调用，第一重
  分支；第二重分支见上死分支删除）、1314（下标调用基路径不可见）、
  1382–1383（语法错误 / 不可读文件返回空）、1402（``__pycache__`` 跳
  过）、1408–1421（``main()`` 入口）、1012（``_bind_target`` 非常规目
  标静默忽略——真实源码产不出此类目标，白盒直调锁定）。
- 第二轮补测（首轮覆盖率复核后新现 6 处）：389（``_resolve_getattr_module``
  目标路径不可见）、581/587（f-string 非法转换码 / 非法段——语法器产不
  出，白盒直调锁定）、760（``_resolve_getattr_call`` 目标非名字类）、
  1045（``_clear_target`` 非常规目标，白盒直调锁定）、1070（``from
  builtins import`` 非危险非 getattr 名，循环继续）、1195（推导式下标
  目标不遮蔽）。

已知局限（本轮不改口径，只记）：
- ``__main__`` 接线（1425 行）在 pytest 进程内统计缺失，属预期；
  子进程冒烟（``--help`` 退出 0、干净树退出 0、脏树退出 1）已锁行为。
- 1012 分支的 False 弧（``_bind_target`` 目标不是五种形态之一）真实
  源码产不出——赋值 / for / with / 海象 / 解包目标只能是名字 / 属性 /
  下标 / 元组 / 列表 / 星号——本文件以白盒直调锁定“非常规目标静默忽略”。
"""

from __future__ import annotations

import ast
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
main = _mod.main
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


# ── 折叠器剩余盲区 ────────────────────────────────────────────────


def test_fold_repeat_negative_non_int_count_invisible(tmp_path: Path) -> None:
    """``"ab" * -"x"``：重复次数一元操作数不是整数，折叠失败，键不可见，0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            k = "ab" * -"x"
            d[k]("1")
            """
        },
    )
    _no_violations(root)


def test_fold_percent_width_too_large_mid_text(tmp_path: Path) -> None:
    """``"%100000s" % "eval"``：模板中段数字超限，折叠失败，键不可见，0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            k = "%100000s" % "eval"
            d[k]("1")
            """
        },
    )
    _no_violations(root)


def test_fold_percent_template_invisible(tmp_path: Path) -> None:
    """``unknown % "eval"``：``%`` 模板不可见，折叠失败，键不可见，0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            k = unknown % "eval"
            d[k]("1")
            """
        },
    )
    _no_violations(root)


def test_fold_percent_tuple_arg_invisible(tmp_path: Path) -> None:
    """``"%s-%s" % ("eval", unknown)``：元组实参有不可见，折叠失败，0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            k = "%s-%s" % ("eval", unknown)
            d[k]("1")
            """
        },
    )
    _no_violations(root)


def test_fold_percent_single_arg_invisible(tmp_path: Path) -> None:
    """``"%s" % unknown``：单实参不可见，折叠失败，键不可见，0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            k = "%s" % unknown
            d[k]("1")
            """
        },
    )
    _no_violations(root)


def test_fold_percent_eval_type_error(tmp_path: Path) -> None:
    """``"%d" % "eval"``：求值报 TypeError，折叠失败，键不可见，0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            k = "%d" % "eval"
            d[k]("1")
            """
        },
    )
    _no_violations(root)


def test_fold_format_template_invisible(tmp_path: Path) -> None:
    """``unknown.format("eval")``：模板不可见，折叠失败，键不可见，0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            k = unknown.format("eval")
            d[k]("1")
            """
        },
    )
    _no_violations(root)


def test_fold_format_kwarg_invisible(tmp_path: Path) -> None:
    """``"{a}".format(a=unknown)``：关键字实参不可见，折叠失败，0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            k = "{a}".format(a=unknown)
            d[k]("1")
            """
        },
    )
    _no_violations(root)


def test_fold_fstring_segment_invisible(tmp_path: Path) -> None:
    """``f"{unknown}"``：段不可见，折叠失败，键不可见，0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            k = f"{unknown}"
            d[k]("1")
            """
        },
    )
    _no_violations(root)


def test_fold_fstring_spec_invisible(tmp_path: Path) -> None:
    """``f"{x:{unknown}}"``：规约不可见，折叠失败，键不可见，0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            x = "eval"
            k = f"{x:{unknown}}"
            d[k]("1")
            """
        },
    )
    _no_violations(root)


def test_fold_fstring_unknown_conversion_returns_none() -> None:
    """f-string 转换码只可能是 -1/115/114/97，非法值白盒直调锁定返回 None。"""
    node = ast.JoinedStr(
        values=[ast.FormattedValue(value=ast.Constant(value="eval"), conversion=999)]
    )
    assert _mod._fold_const_str(node, {}) is None


def test_fold_fstring_unknown_part_returns_none() -> None:
    """f-string 段只可能是字面量 / FormattedValue，余者白盒直调锁定返回 None。"""
    node = ast.JoinedStr(values=[ast.Name(id="x", ctx=ast.Load())])
    assert _mod._fold_const_str(node, {}) is None


def test_fold_failures_return_none_white_box() -> None:
    """折叠失败直调返回 None（白盒）：上述 0 违规组的行为断言之外，再锁折叠
    器本身的返回值，使变异探针可区分“折叠失败”与“折叠出垃圾值”。"""
    cases: list[tuple[str, dict[str, str] | None]] = [
        ('"ab" * -"x"', None),  # 430
        ('"%100000s" % "eval"', None),  # 449
        ('unknown % "eval"', None),  # 496
        ('"%s-%s" % ("eval", unknown)', None),  # 501
        ('"%s" % unknown', None),  # 522
        ('"%d" % "eval"', None),  # 525
        ('unknown.format("eval")', None),  # 534
        ('"{a}".format(a=unknown)', None),  # 562
        ('f"{unknown}"', None),  # 574
        ('f"{x:{unknown}}"', {"x": "eval"}),  # 580
    ]
    for src, consts in cases:
        node = ast.parse(src).body[0].value
        assert _mod._fold_const_str(node, consts) is None, src
    # 正对照：可折叠的表达式仍折叠出值。
    node = ast.parse('"%s" % "eval"').body[0].value
    assert _mod._fold_const_str(node, {}) == "eval"


# ── 解析器路径盲区 ────────────────────────────────────────────────


def test_resolve_getattr_module_one_arg(tmp_path: Path) -> None:
    """``g = getattr(self)``：一参 getattr 不返回模块，``g.eval`` 0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            g = getattr(self)
            g.eval("1")
            """
        },
    )
    _no_violations(root)


def test_resolve_getattr_module_call_target(tmp_path: Path) -> None:
    """``g = getattr(f(), "b")``：目标调用形不返回模块，``g.eval`` 0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            g = getattr(f(), "b")
            g.eval("1")
            """
        },
    )
    _no_violations(root)


def test_resolve_getattr_module_path_invisible(tmp_path: Path) -> None:
    """``g = getattr(d["k"].x, "b")``：目标属性路径中间下标，路径不可见，0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            g = getattr(d["k"].x, "b")
            g.eval("1")
            """
        },
    )
    _no_violations(root)


def test_resolve_getattr_call_target_not_name_like(tmp_path: Path) -> None:
    """``getattr("x" + "y", "eval")(...)``：目标是拼接式，0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            getattr("x" + "y", "eval")("1")
            """
        },
    )
    _no_violations(root)


def test_resolve_value_attr_path_mid_subscript(tmp_path: Path) -> None:
    """``ev = d["k"].x.ev``：属性路径中间下标，路径不可见，``ev(...)`` 0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            ev = d["k"].x.ev
            ev("1")
            """
        },
    )
    _no_violations(root)


def test_bind_builtins_getattr_attribute(tmp_path: Path) -> None:
    """``g = builtins.getattr`` 后 ``g(builtins, "eval")(...)`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            g = builtins.getattr
            g(builtins, "eval")("1")
            """
        },
    )
    _one_violation(root, "getattr-builtins:eval")


def test_resolve_value_subscript_list_base(tmp_path: Path) -> None:
    """``ev = [eval]["eval"]``：下标基是列表字面量，解析失败，0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            ev = [eval]["eval"]
            ev("1")
            """
        },
    )
    _no_violations(root)


def test_is_getattr_expr_attr_path_mid_subscript(tmp_path: Path) -> None:
    """``d["k"].x.getattr(builtins, "eval")(...)``：路径不可见，0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            d["k"].x.getattr(builtins, "eval")("1")
            """
        },
    )
    _no_violations(root)


def test_resolve_getattr_call_module_hit_returns_none(tmp_path: Path) -> None:
    """``getattr(self, "b")(builtins, "eval")(...)``：内层取到的是模块不是
    getattr，嵌套还原止步，0 条（``self.b = builtins``）。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    self.b = builtins

                def run(self):
                    getattr(self, "b")(builtins, "eval")("1")
            """
        },
    )
    _no_violations(root)


def test_resolve_getattr_call_target_not_builtins(tmp_path: Path) -> None:
    """``getattr(obj, "eval")(...)``：基不是 builtins，0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            getattr(obj, "eval")("1")
            """
        },
    )
    _no_violations(root)


def test_resolve_getattr_call_member_not_dangerous(tmp_path: Path) -> None:
    """``x = getattr(builtins, "metadata")``：成员非危险名，``x(...)`` 0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            x = getattr(builtins, "metadata")
            x("1")
            """
        },
    )
    _no_violations(root)


# ── 绑定清除盲区 ──────────────────────────────────────────────────


def test_bind_name_builtins_alias_rebound(tmp_path: Path) -> None:
    """``b = builtins`` 后 ``b = print``：别名清除，``b.eval`` 0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            b = builtins
            b = print
            b.eval("1")
            """
        },
    )
    _no_violations(root)


def test_bind_name_getattr_alias_rebound(tmp_path: Path) -> None:
    """``g = getattr`` 后 ``g = print``：别名清除，``g(builtins, "eval")`` 0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            g = getattr
            g = print
            g(builtins, "eval")("1")
            """
        },
    )
    _no_violations(root)


def test_clear_name_keeps_bare_getattr(tmp_path: Path) -> None:
    """``import os as getattr``：裸名 getattr 有意保留，仍报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import os as getattr

            getattr(builtins, "eval")("1")
            """
        },
    )
    _one_violation(root, "getattr-builtins:eval")


def test_bind_attribute_target_base_mid_subscript(tmp_path: Path) -> None:
    """``d["k"].x.ev = eval``：属性绑定基路径不可见，不登记，0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            d["k"].x.ev = eval
            d["k"].x.ev("1")
            """
        },
    )
    _no_violations(root)


def test_bind_subscript_target_base_mid_subscript(tmp_path: Path) -> None:
    """``d["k"].x["ev"] = eval``：下标绑定基路径不可见，不登记，0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            d["k"].x["ev"] = eval
            d["k"].x["ev"]("1")
            """
        },
    )
    _no_violations(root)


# ── 清除目标盲区 ──────────────────────────────────────────────────


def test_clear_target_attr_base_subscript(tmp_path: Path) -> None:
    """``del d["k"].x``：属性清除基下标形，不动 ``self.ev`` 绑定，仍报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            self.ev = eval
            del d["k"].x
            self.ev("1")
            """
        },
    )
    _one_violation(root, "attr:eval")


def test_clear_target_attr_path_invisible(tmp_path: Path) -> None:
    """``del d["k"].x.y``：属性清除基路径不可见，不动绑定，仍报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            self.ev = eval
            del d["k"].x.y
            self.ev("1")
            """
        },
    )
    _one_violation(root, "attr:eval")


def test_clear_target_subscript_base_call(tmp_path: Path) -> None:
    """``del f()["ev"]``：下标清除基调用形，不动绑定，仍报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            self.ev = eval
            del f()["ev"]
            self.ev("1")
            """
        },
    )
    _one_violation(root, "attr:eval")


def test_clear_target_subscript_path_invisible(tmp_path: Path) -> None:
    """``del d["k"].x["ev"]``：下标清除基路径不可见，不动绑定，仍报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            self.ev = eval
            del d["k"].x["ev"]
            self.ev("1")
            """
        },
    )
    _one_violation(root, "attr:eval")


def test_clear_target_subscript_pops_binding(tmp_path: Path) -> None:
    """``d["ev"] = eval`` 后 ``del d["ev"]``：绑定清除，``d["ev"]`` 0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            d["ev"] = eval
            del d["ev"]
            d["ev"]("1")
            """
        },
    )
    _no_violations(root)


def test_clear_target_for_starred(tmp_path: Path) -> None:
    """``for *ev, _ in unknown``：星号目标经清除分支清掉 ``ev``，0 条
    （``del`` 不接受星号目标，见探针）。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            ev = eval
            for *ev, _ in unknown:
                pass
            ev("1")
            """
        },
    )
    _no_violations(root)


# ── 导入 / 异步 / 推导式盲区 ──────────────────────────────────────


def test_import_from_builtins_getattr(tmp_path: Path) -> None:
    """``from builtins import getattr as g`` 后即时调用形报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            from builtins import getattr as g

            g(builtins, "eval")("1")
            """
        },
    )
    _one_violation(root, "getattr-builtins:eval")


def test_import_from_builtins_nondangerous(tmp_path: Path) -> None:
    """``from builtins import open``：既非危险名也非 getattr，两分支皆否，
    循环继续；``open`` 不扰动门禁，``eval`` 仍报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            from builtins import open

            open("f")
            eval("1")
            """
        },
    )
    _one_violation(root, "eval")


def test_import_from_other_shadows_eval(tmp_path: Path) -> None:
    """``from os import eval``：名字重绑为模块成员，``eval(...)`` 0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            from os import eval

            eval("1")
            """
        },
    )
    _no_violations(root)


def test_import_from_other_shadows_getattr_name(tmp_path: Path) -> None:
    """``from os import getattr``：裸名 getattr 有意保留，仍报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            from os import getattr

            getattr(builtins, "eval")("1")
            """
        },
    )
    _one_violation(root, "getattr-builtins:eval")


def test_async_for_visited(tmp_path: Path) -> None:
    """``async for`` 走访不扰动绑定，模块级 ``eval`` 仍报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            async def f():
                async for x in []:
                    pass

            eval("1")
            """
        },
    )
    _one_violation(root, "eval")


def test_async_with_visited(tmp_path: Path) -> None:
    """``async with`` 走访不扰动绑定，模块级 ``eval`` 仍报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            async def f():
                async with ctx as x:
                    pass

            eval("1")
            """
        },
    )
    _one_violation(root, "eval")


def test_comprehension_starred_target_shadows(tmp_path: Path) -> None:
    """``[eval("1") for *eval, _ in …]``：星号推导式目标遮蔽，0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            [eval("1") for *eval, _ in [(1, 2)]]
            """
        },
    )
    _no_violations(root)


def test_comprehension_subscript_target_no_shadow(tmp_path: Path) -> None:
    """``[eval("1") for d["k"] in …]``：下标推导式目标不遮蔽，仍报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            [eval("1") for d["k"] in [(1,)]]
            """
        },
    )
    _one_violation(root, "eval")


def test_async_function_param_shadows(tmp_path: Path) -> None:
    """``async def f(eval)``：参数遮蔽只作用于函数内，模块级仍报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            async def f(eval):
                return eval("1")

            eval("1")
            """
        },
    )
    _one_violation(root, "eval")


# ── 调用判定 / 文件 / 入口 ────────────────────────────────────────


def test_builtins_eval_direct_call(tmp_path: Path) -> None:
    """``builtins.eval(...)`` 经第一重 builtins 分支报 1 条（死分支删除后
    的存活路径锁定）。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            builtins.eval("1")
            """
        },
    )
    _one_violation(root, "builtins.eval")


def test_call_kind_subscript_base_path_invisible(tmp_path: Path) -> None:
    """``d["k"].x["ev"]("1")``：下标调用基路径不可见，0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            d["k"].x["ev"]("1")
            """
        },
    )
    _no_violations(root)


def test_check_file_syntax_error_and_unreadable(tmp_path: Path) -> None:
    """ADR-730：语法错误/读不了记违规，不静默跳过。"""
    root = _write_tree(tmp_path, {"ok.py": 'eval("1")\n'})
    backend = root / "src" / "backend"
    (backend / "broken.py").write_text("def f(:\n", encoding="utf-8")
    (backend / "dir.py").mkdir()
    assert len(check_file(backend / "broken.py", root)) == 1
    assert len(check_file(backend / "dir.py", root)) == 1
    assert len(check_tree(root)) == 3  # ok.py + broken + dir.py


def test_check_tree_skips_pycache(tmp_path: Path) -> None:
    """``__pycache__`` 不扫描；只剩它即零扫描，ADR-730 记未验收。"""
    root = _write_tree(tmp_path, {})
    cached = root / "src" / "backend" / "__pycache__"
    cached.mkdir(parents=True, exist_ok=True)
    (cached / "cached.py").write_text('eval("1")\n', encoding="utf-8")
    violations = check_tree(root)
    assert len(violations) == 1
    assert "未扫描到" in violations[0].message


def test_clear_target_unknown_form_ignored() -> None:
    """非常规清除目标（常量节点）走 ``_clear_target`` 时静默忽略，绑定表不变
    ——真实源码产不出此类目标，白盒直调锁定。"""
    collector = _mod._DynamicExecAliasCollector()
    before = _mod._Bindings()
    collector._clear_target(ast.parse("1").body[0].value)
    assert collector.bindings == before


def test_bind_target_unknown_form_ignored() -> None:
    """非常规赋值目标（常量节点）走 ``_bind_target`` 时静默忽略，绑定表不变
    ——真实源码产不出此类目标，白盒直调锁定。"""
    collector = _mod._DynamicExecAliasCollector()
    before = _mod._Bindings()
    collector._bind_target(ast.parse("1").body[0].value, None)
    assert collector.bindings == before


def test_main_clean_tree_returns_0(tmp_path: Path, capsys) -> None:
    """``main(["--root", <干净树>])`` 返回 0 且打印通过文案。"""
    root = _write_tree(tmp_path, {"domain/a.py": "x = 1\n"})
    assert main(["--root", str(root)]) == 0
    assert "动态执行面规则通过（ADR-518）" in capsys.readouterr().out


def test_main_dirty_tree_returns_1(tmp_path: Path, capsys) -> None:
    """``main(["--root", <脏树>])`` 返回 1 且打印违规与汇总。"""
    root = _write_tree(tmp_path, {"domain/a.py": 'eval("1")\n'})
    assert main(["--root", str(root)]) == 1
    out = capsys.readouterr().out
    assert "动态执行调用 eval" in out
    assert "动态执行面违规 1 条（ADR-518）" in out


def test_subprocess_help_exits_0() -> None:
    """子进程 ``--help`` 退出 0（``__main__`` 接线行为锁定）。"""
    proc = subprocess.run(
        [sys.executable, str(_SCRIPT), "--help"],
        capture_output=True,
        text=True,
        check=False,
        encoding="utf-8",
        errors="replace",
    )
    assert proc.returncode == 0
    assert "动态执行面" in proc.stdout


# ── 真实树回归 ────────────────────────────────────────────────────


def test_real_tree_still_zero_violations() -> None:
    """真实树：收口后仍零违规（全仓无此类执行调用点）。"""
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
