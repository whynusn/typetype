"""ADR-513：生产代码动态执行面门禁嵌套属性基收口。

收口 ADR-498/500/501/502/503/505/506/507/508/510/511/512 的已知局限：
执行面（``check_dynamic_exec.py``）的属性 / 下标绑定基只认单名——
``self.obj.ev = eval`` 后 ``self.obj.ev(...)``、``mod.holder.ev = eval``
后 ``mod.holder.ev(...)``（经其他模块属性取得）、
``self.obj["ev"] = eval`` 后 ``self.obj["ev"](...)`` 等嵌套属性基
形态全部静默漏过（执行面无站点概念，不可见即不报，执行调用不走
``find_spec``、没有运行时兜底）。

本轮把绑定键从（基名，属性名 / 常量键）推广为（规范基路径，属性名 /
常量键）：基路径是根名经基别名表还原后的点分链（``self.obj`` →
``("self", "obj")``，单层仍是 ``("self",)``）；绑定收集（属性 / 下标
目标、解包 / ``for`` / ``with`` / 海象目标经同一条 ``_bind_target``
funnel）与全部调用判定点（``_resolve_value``、``_is_getattr_expr``、
``_resolve_getattr_call``、``_call_kind`` 的属性 / 下标分支）同款按
路径查表。重绑语义与单层一致并向深层延伸：属性 / 下标重绑为非执行
值只清该键；路径上的对象被重绑时其路径之下的深层绑定全部失效
（``self.obj`` 重绑清掉 ``self.obj.ev``；``self.obj.ev`` 重绑清掉
``self.obj.ev.sub``）；根名本身被重绑清掉以该名为根的全部绑定；
下标键非常量清掉该基路径的下标绑定。

本轮的判定口径（三分法不变，只管执行面）：
- 嵌套属性基绑定：``self.obj.ev = eval`` / ``self.obj.ex =
  builtins.exec`` / ``self.obj.cp = getattr(builtins, "compile")``
  后 ``self.obj.ev(...)`` 等与单层同规则判定（种类 "attr:eval" 等）；
  三级嵌套 ``a.b.c.ev`` 同款；经其他模块属性取得 ``mod.holder.ev``
  同款（同是点分链基路径）；链式 ``ev2 = self.obj.ev`` 后
  ``ev2(...)`` 经名字绑定还原；``getattr(self.obj, "ev")(...)`` →
  "getattr-attr:eval"；``self.obj.g = getattr`` 后
  ``self.obj.g(builtins, "eval")(...)`` → "getattr-builtins:eval"；
  双重嵌套 ``getattr(self.obj, "g")(builtins, "eval")(...)`` 同款；
- 嵌套基下标绑定：``self.obj["ev"] = eval`` 后
  ``self.obj["ev"](...)`` → "subscript:eval"；``self.obj["g"] =
  getattr`` 后 ``self.obj["g"](builtins, "eval")(...)`` 同款；
  下标键 / getattr 成员名经常量（``k = "ev"``）同款；
- 根别名：``h = self`` 后 ``h.obj.ev = eval`` / ``h.obj.ev(...)``
  按规范基路径 ``("self", "obj")`` 判定（根名经基别名还原）；
- 不在口径内（已知局限，见 ADR-513）：别名经属性 / 下标取得
  （``h = self.obj`` 后 ``h.ev(...)``，ADR-502 同款只认单名右值）；
  ``getattr(f(), "g")(...)(...)`` 的三重嵌套目标形（外层调用的
  目标不是名字 / 属性链）；下标在属性路径中间（``d["k"].ev``）；
  ``getattr(<基>, <非常量>)``（成员名不可见）。分层门禁
  （``check_layering.py``）的嵌套属性基仍不在口径内，待后续轮次
  按本轮同款收口（分层门禁有运行时门禁兜底）。

静态契约在改前 HEAD 上必红：探针（hidden_files/probe_adr513_exec_nested_attr_base.py，
旧口径结果见 hidden_files/probe_adr513_exec_nested_attr_base_old.out，新口径结果见
hidden_files/probe_adr513_exec_nested_attr_base_new.out）实测：P1–P10/P17–P20/P22
旧为 0 条、新为 1 条；P11–P16/P21 旧新均为 0 条；P23–P25 不在口径内旧新均为 0 条；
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


# ── 嵌套属性基绑定 + 直接调用 ───────────────────────────────────────


def test_nested_attr_binding_eval_flagged(tmp_path: Path) -> None:
    """``self.obj.ev = eval`` 后 ``self.obj.ev(...)`` 报 1 条 attr:eval。"""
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
    _one_violation(root, "attr:eval")


def test_nested_attr_binding_builtins_exec_flagged(tmp_path: Path) -> None:
    """``self.obj.ex = builtins.exec`` 后调用报 1 条 attr:exec。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    self.obj.ex = builtins.exec

                def run(self):
                    self.obj.ex("x = 1")
            """
        },
    )
    _one_violation(root, "attr:exec")


def test_nested_attr_binding_getattr_compile_flagged(tmp_path: Path) -> None:
    """``self.obj.cp = getattr(builtins, "compile")`` 后调用报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            class H:
                def __init__(self):
                    self.obj.cp = getattr(builtins, "compile")

                def run(self):
                    self.obj.cp("1 + 1", "<s>", "eval")
            """
        },
    )
    _one_violation(root, "attr:compile")


def test_nested_attr_binding_via_module_attribute_flagged(tmp_path: Path) -> None:
    """``mod.holder.ev = eval``（经其他模块属性取得）后调用报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            class H:
                def __init__(self, mod):
                    mod.holder.ev = eval

                def run(self, mod):
                    mod.holder.ev("1 + 1")
            """
        },
    )
    _one_violation(root, "attr:eval")


def test_nested_attr_binding_three_levels_flagged(tmp_path: Path) -> None:
    """三级嵌套 ``self.a.b.c.ev = eval`` 后调用报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            class H:
                def __init__(self):
                    self.a.b.c.ev = eval

                def run(self):
                    self.a.b.c.ev("1 + 1")
            """
        },
    )
    _one_violation(root, "attr:eval")


def test_nested_attr_binding_deep_sub_binding_flagged(tmp_path: Path) -> None:
    """深层绑定 ``self.obj.ev.sub = eval`` 后调用报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            class H:
                def __init__(self):
                    self.obj.ev.sub = eval

                def run(self):
                    self.obj.ev.sub("1 + 1")
            """
        },
    )
    _one_violation(root, "attr:eval")


# ── 链式 / getattr 经嵌套基 ─────────────────────────────────────────


def test_nested_attr_chain_name_flagged(tmp_path: Path) -> None:
    """链式 ``ev2 = self.obj.ev`` 后 ``ev2(...)`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            class H:
                def __init__(self):
                    self.obj.ev = eval

                def run(self):
                    ev2 = self.obj.ev
                    ev2("1 + 1")
            """
        },
    )
    _one_violation(root, "eval")


def test_nested_attr_chain_subscript_flagged(tmp_path: Path) -> None:
    """链式 ``ev2 = self.obj["ev"]`` 后 ``ev2(...)`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            class H:
                def __init__(self):
                    self.obj["ev"] = eval

                def run(self):
                    ev2 = self.obj["ev"]
                    ev2("1 + 1")
            """
        },
    )
    _one_violation(root, "eval")


def test_getattr_via_nested_attr_base_flagged(tmp_path: Path) -> None:
    """``getattr(self.obj, "ev")(...)`` 报 1 条 getattr-attr:eval。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            class H:
                def __init__(self):
                    self.obj.ev = eval

                def run(self):
                    getattr(self.obj, "ev")("1 + 1")
            """
        },
    )
    _one_violation(root, "getattr-attr:eval")


def test_getattr_name_via_nested_attr_base_flagged(tmp_path: Path) -> None:
    """``self.obj.g = getattr`` 后 ``self.obj.g(builtins, "eval")`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            class H:
                def __init__(self):
                    self.obj.g = getattr

                def run(self):
                    self.obj.g(builtins, "eval")("1 + 1")
            """
        },
    )
    _one_violation(root, "getattr-builtins:eval")


def test_double_nested_getattr_via_nested_attr_base_flagged(tmp_path: Path) -> None:
    """双重嵌套 ``getattr(self.obj, "g")(builtins, "eval")`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            class H:
                def __init__(self):
                    self.obj.g = getattr

                def run(self):
                    getattr(self.obj, "g")(builtins, "eval")("1 + 1")
            """
        },
    )
    _one_violation(root, "getattr-builtins:eval")


def test_getattr_member_via_const_nested_base_flagged(tmp_path: Path) -> None:
    """成员名经常量 ``k = "ev"; getattr(self.obj, k)`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            class H:
                def __init__(self):
                    self.obj.ev = eval

                def run(self):
                    k = "ev"
                    getattr(self.obj, k)("1 + 1")
            """
        },
    )
    _one_violation(root, "getattr-attr:eval")


# ── 嵌套基下标绑定 ──────────────────────────────────────────────────


def test_nested_subscript_binding_flagged(tmp_path: Path) -> None:
    """``self.obj["ev"] = eval`` 后调用报 1 条 subscript:eval。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            class H:
                def __init__(self):
                    self.obj["ev"] = eval

                def run(self):
                    self.obj["ev"]("1 + 1")
            """
        },
    )
    _one_violation(root, "subscript:eval")


def test_nested_subscript_getattr_flagged(tmp_path: Path) -> None:
    """``self.obj["g"] = getattr`` 后调用报 1 条 getattr-builtins:eval。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            class H:
                def __init__(self):
                    self.obj["g"] = getattr

                def run(self):
                    self.obj["g"](builtins, "eval")("1 + 1")
            """
        },
    )
    _one_violation(root, "getattr-builtins:eval")


def test_nested_subscript_binding_key_via_const_flagged(tmp_path: Path) -> None:
    """下标绑定键经常量 ``k = "ev"`` 后 ``self.obj[k](...)`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            class H:
                def __init__(self):
                    k = "ev"
                    self.obj[k] = eval

                def run(self):
                    k = "ev"
                    self.obj[k]("1 + 1")
            """
        },
    )
    _one_violation(root, "subscript:eval")


# ── 根别名经嵌套基 ──────────────────────────────────────────────────


def test_nested_attr_binding_via_root_alias_flagged(tmp_path: Path) -> None:
    """``h = self`` 后 ``h.obj.ev = eval; h.obj.ev(...)`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            class H:
                def __init__(self):
                    h = self
                    h.obj.ev = eval

                def run(self):
                    h = self
                    h.obj.ev("1 + 1")
            """
        },
    )
    _one_violation(root, "attr:eval")


def test_nested_attr_call_via_root_alias_flagged(tmp_path: Path) -> None:
    """``self.obj.ev = eval`` 后经 ``h = self`` 的 ``h.obj.ev(...)`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            class H:
                def __init__(self):
                    self.obj.ev = eval

                def run(self):
                    h = self
                    h.obj.ev("1 + 1")
            """
        },
    )
    _one_violation(root, "attr:eval")


def test_nested_attr_binding_via_alias_chain_flagged(tmp_path: Path) -> None:
    """别名链 ``h2 = h; h = self`` 后 ``h2.obj.ev`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            class H:
                def __init__(self):
                    h2 = h
                    h = self
                    h2.obj.ev = eval

                def run(self):
                    h2 = h
                    h = self
                    h2.obj.ev("1 + 1")
            """
        },
    )
    _one_violation(root, "attr:eval")


def test_nested_attr_binding_via_root_alias_exec_flagged(tmp_path: Path) -> None:
    """根别名经嵌套基绑定 ``exec`` 报 1 条 attr:exec。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            class H:
                def __init__(self):
                    h = self
                    h.obj.ex = exec

                def run(self):
                    self.obj.ex("x = 1")
            """
        },
    )
    _one_violation(root, "attr:exec")


# ── 重绑清除语义 ────────────────────────────────────────────────────


def test_nested_attr_rebind_to_print_clean(tmp_path: Path) -> None:
    """``self.obj.ev`` 重绑为 ``print`` 后调用不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            class H:
                def __init__(self):
                    self.obj.ev = eval
                    self.obj.ev = print

                def run(self):
                    self.obj.ev("1 + 1")
            """
        },
    )
    _no_violations(root)


def test_nested_attr_rebind_to_builtins_open_clean(tmp_path: Path) -> None:
    """``self.obj.ev`` 重绑为 ``builtins.open`` 后调用不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            import builtins

            class H:
                def __init__(self):
                    self.obj.ev = eval
                    self.obj.ev = builtins.open

                def run(self):
                    self.obj.ev("x")
            """
        },
    )
    _no_violations(root)


def test_nested_attr_intermediate_rebind_clears_clean(tmp_path: Path) -> None:
    """``self.obj`` 重绑后旧嵌套绑定失效，调用不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            class H:
                def __init__(self):
                    self.obj.ev = eval
                    self.obj = other

                def run(self):
                    self.obj.ev("1 + 1")
            """
        },
    )
    _no_violations(root)


def test_nested_attr_root_rebind_clears_clean(tmp_path: Path) -> None:
    """根名 ``self`` 重绑后旧嵌套绑定失效，调用不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            class H:
                def __init__(self):
                    self.obj.ev = eval
                    self = other

                def run(self):
                    self.obj.ev("1 + 1")
            """
        },
    )
    _no_violations(root)


def test_nested_attr_deep_binding_dropped_on_rebind_clean(tmp_path: Path) -> None:
    """深层绑定随中间重绑失效：``self.obj.ev.sub`` 绑定后 ``self.obj.ev`` 重绑，调用不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            class H:
                def __init__(self):
                    self.obj.ev.sub = eval
                    self.obj.ev = print

                def run(self):
                    self.obj.ev.sub("1 + 1")
            """
        },
    )
    _no_violations(root)


def test_nested_subscript_intermediate_rebind_clears_clean(tmp_path: Path) -> None:
    """``self.obj`` 重绑后旧嵌套下标绑定失效，调用不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            class H:
                def __init__(self):
                    self.obj["ev"] = eval
                    self.obj = other

                def run(self):
                    self.obj["ev"]("1 + 1")
            """
        },
    )
    _no_violations(root)


def test_nested_attr_delete_clears_clean(tmp_path: Path) -> None:
    """``del self.obj.ev`` 后调用不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            class H:
                def __init__(self):
                    self.obj.ev = eval
                    del self.obj.ev

                def run(self):
                    self.obj.ev("1 + 1")
            """
        },
    )
    _no_violations(root)


def test_nested_attr_non_dangerous_clean(tmp_path: Path) -> None:
    """嵌套属性绑非危险名 ``self.obj.x = print`` 后调用不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            class H:
                def __init__(self):
                    self.obj.x = print

                def run(self):
                    self.obj.x("1 + 1")
            """
        },
    )
    _no_violations(root)


def test_nested_attr_unbound_clean(tmp_path: Path) -> None:
    """未绑定的嵌套属性形 ``obj.ev(...)`` 不管。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            class H:
                def run(self, obj):
                    obj.ev("1 + 1")
            """
        },
    )
    _no_violations(root)


def test_nested_subscript_unresolvable_key_drops_binding_clean(tmp_path: Path) -> None:
    """下标键非常量清掉该基路径的下标绑定，之后 ``self.obj["ev"]`` 调用不报（"ev" 本身不是危险名，不触发站点回退）。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            class H:
                def __init__(self):
                    self.obj["ev"] = eval
                    self.obj[k] = print

                def run(self):
                    self.obj["ev"]("1 + 1")
            """
        },
    )
    _no_violations(root)


def test_nested_subscript_unbound_dangerous_literal_falls_back_to_site(
    tmp_path: Path,
) -> None:
    """未绑定的嵌套下标字面量形 ``self.obj["eval"](...)`` 按站点收口报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            class H:
                def run(self):
                    self.obj["eval"]("1 + 1")
            """
        },
    )
    _one_violation(root, "subscript:eval")


# ── 不在口径内 ──────────────────────────────────────────────────────


def test_alias_via_attribute_out_of_scope(tmp_path: Path) -> None:
    """别名经属性取得 ``h = self.obj`` 不在口径内：``h.ev(...)`` 不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            class H:
                def __init__(self):
                    self.obj.ev = eval

                def run(self):
                    h = self.obj
                    h.ev("1 + 1")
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


def test_subscript_mid_path_out_of_scope(tmp_path: Path) -> None:
    """下标在属性路径中间 ``d["k"].ev`` 不在口径内，不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            class H:
                def __init__(self, d):
                    d["k"].ev = eval

                def run(self, d):
                    d["k"].ev("1 + 1")
            """
        },
    )
    _no_violations(root)


def test_getattr_via_nested_base_non_const_member_out_of_scope(tmp_path: Path) -> None:
    """``getattr(self.obj, name)`` 成员名非常量不在口径内，不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            class H:
                def __init__(self):
                    self.obj.ev = eval

                def run(self, name):
                    getattr(self.obj, name)("1 + 1")
            """
        },
    )
    _no_violations(root)


# ── 真实树 / 登记表 ─────────────────────────────────────────────────


def test_real_tree_has_no_violations() -> None:
    """真实树：嵌套属性基收口后仍零违规（全仓无此类执行调用点）。"""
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


def test_checker_cli_nested_attr_base_form(tmp_path: Path) -> None:
    """CLI：含 ``self.obj.ev = eval; self.obj.ev(...)`` 的树 exit 1 且打印 attr:eval；干净树 exit 0。"""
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
            class H:
                def __init__(self):
                    self.obj.ev = eval

                def run(self):
                    self.obj.ev("1 + 1")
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
    assert "（ADR-518）" in bad.stdout
