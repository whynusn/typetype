"""ADR-502：生产代码动态执行面门禁跨基名别名还原。

收口 ADR-501 的已知局限：跨基名不还原（``self.ev = eval`` 的绑定
只用于基名 ``self`` 的调用，``h.ev(...)`` 不在口径内——名字口径的
既定近似，ADR-498 同款）。

本轮的判定口径（``scripts/check_dynamic_exec.py``，只管执行面）：
- 基别名：简单赋值 ``h = self`` 把 ``h`` 记为 ``self`` 的基别名，
  属性 / 下标绑定与调用一律按规范基名判定（``h.ev(...)`` /
  ``h.ev = eval`` / ``d2 = d`` 后 ``d2["ev"] (...)`` /
  ``getattr(h, "ev") (...)`` / ``h.g(builtins, "eval") (...)``
  与本体同一规则判定）；别名链传递还原（``h2 = h`` + ``h = self``
  后 ``h2.ev(...)`` 同报；登记顺序不影响判定，正向引用同样还原）；
- ``b = __builtins__`` 后 ``b["eval"]`` 按 ``__builtins__`` 下标形
  还原（种类由站点规则的 ``subscript:eval`` 变为
  ``__builtins__['eval']``；链式 ``ev = b["eval"]`` 后 ``ev(...)``
  同报）；
- 重绑语义：基名本身被重绑时清掉该基的全部绑定；重绑前已有含义
  （别名 / 执行绑定 / 名下属性 / 下标绑定）时清掉指向该名的别名
  （``h = other`` / ``self = other`` 之后 ``h.ev(...)`` 不报；
  ``h = other`` 后规范基下的绑定仍在，``self.ev(...)`` 照报）；
  名下无含义时指向它的别名是先登记的正向引用、保留；
- 别名只认单名右值（``h = self.obj`` 的嵌套属性基不在口径内）；
  解包 / for / with / 海象目标同样记别名；``del`` 同样清别名；
- 不在口径内（已知局限，见 ADR-502）：嵌套属性基、经其他模块
  属性取得、``getattr`` 成员名不可见、``getattr`` 外层调用的目标
  不是名字；别名经属性 / 下标取得；分层门禁的跨基名仍不在口径内
  （后续收口点）。

静态契约在改前 HEAD 上必红：新形态的判定测试在旧脚本上 0 违规
（探针 /tmp/adr502_probe，已删），新脚本逐一报且仅报 1 条。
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


def _one(root: Path, kind: str) -> None:
    """恰好 1 条违规且种类为 kind。"""
    violations = _violations(root)
    assert len(violations) == 1, violations
    assert kind in str(violations[0]), violations


# ── 别名属性调用 ────────────────────────────────────────────────────


def test_alias_attr_call_flagged(tmp_path: Path) -> None:
    """``h = self`` 后 ``h.ev(...)`` 报 attr:eval。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            h = self
            self.ev = eval
            h.ev("1")
            """
        },
    )
    _one(root, "attr:eval")


def test_alias_attr_call_bind_before_alias_flagged(tmp_path: Path) -> None:
    """绑定先于别名：``self.ev = eval`` 后 ``h = self``，``h.ev(...)`` 同报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            self.ev = eval
            h = self
            h.ev("1")
            """
        },
    )
    _one(root, "attr:eval")


def test_alias_attr_bind_flagged(tmp_path: Path) -> None:
    """经别名绑定：``h.ev = eval`` 后 ``self.ev(...)`` 报 attr:eval。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            h = self
            h.ev = eval
            self.ev("1")
            """
        },
    )
    _one(root, "attr:eval")


def test_alias_attr_chain_flagged(tmp_path: Path) -> None:
    """别名链传递：``h2 = h`` + ``h = self`` 后 ``h2.ev(...)`` 报 attr:eval。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            h = self
            h2 = h
            self.ev = eval
            h2.ev("1")
            """
        },
    )
    _one(root, "attr:eval")


def test_alias_attr_chain_forward_ref_flagged(tmp_path: Path) -> None:
    """正向引用：``h2 = h`` 先于 ``h = self``，经 ``h2`` 绑定后 ``self.ev(...)`` 同报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            h2 = h
            h = self
            h2.ev = eval
            self.ev("1")
            """
        },
    )
    _one(root, "attr:eval")


def test_alias_attr_call_in_function_flagged(tmp_path: Path) -> None:
    """方法内别名调用：包围函数限定名照常记录，种类 attr:eval。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(self):
                h = self
                self.ev = eval
                h.ev("1")
            """
        },
    )
    _one(root, "attr:eval")


# ── 别名下标调用 ────────────────────────────────────────────────────


def test_alias_sub_call_flagged(tmp_path: Path) -> None:
    """``d2 = d`` 后 ``d2["ev"] (...)`` 报 subscript:eval。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            d2 = d
            d["ev"] = eval
            d2["ev"]("1")
            """
        },
    )
    _one(root, "subscript:eval")


def test_alias_sub_bind_flagged(tmp_path: Path) -> None:
    """经别名绑定：``d2["ev"] = eval`` 后 ``d["ev"] (...)`` 报 subscript:eval。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            d2 = d
            d2["ev"] = eval
            d["ev"]("1")
            """
        },
    )
    _one(root, "subscript:eval")


def test_alias_sub_chain_flagged(tmp_path: Path) -> None:
    """下标别名链传递：``d3 = d2`` + ``d2 = d`` 后 ``d3["ev"] (...)`` 同报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            d2 = d
            d3 = d2
            d["ev"] = eval
            d3["ev"]("1")
            """
        },
    )
    _one(root, "subscript:eval")


def test_alias_sub_const_key_flagged(tmp_path: Path) -> None:
    """别名 + 常量键：``d2[k] (...)``（``k = "ev"``）报 subscript:eval。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            d2 = d
            d["ev"] = eval
            k = "ev"
            d2[k]("1")
            """
        },
    )
    _one(root, "subscript:eval")


def test_alias_sub_bind_const_key_flagged(tmp_path: Path) -> None:
    """经别名 + 常量键绑定：``d2[k] = eval`` 后 ``d["ev"] (...)`` 同报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            d2 = d
            k = "ev"
            d2[k] = eval
            d["ev"]("1")
            """
        },
    )
    _one(root, "subscript:eval")


# ── 别名 getattr ────────────────────────────────────────────────────


def test_alias_getattr_flagged(tmp_path: Path) -> None:
    """``getattr(h, "ev") (...)``（``h = self``）报 getattr-attr:eval。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            h = self
            self.ev = eval
            getattr(h, "ev")("1")
            """
        },
    )
    _one(root, "getattr-attr:eval")


def test_alias_getattr_fn_flagged(tmp_path: Path) -> None:
    """getattr 经别名取得：``h.g(builtins, "eval") (...)`` 报 getattr-builtins:eval。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            h = self
            self.g = getattr
            h.g(builtins, "eval")("1")
            """
        },
    )
    _one(root, "getattr-builtins:eval")


def test_alias_getattr_const_key_flagged(tmp_path: Path) -> None:
    """别名 + 常量成员名：``getattr(h, k) (...)``（``k = "ev"``）报 getattr-attr:eval。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            h = self
            self.ev = eval
            k = "ev"
            getattr(h, k)("1")
            """
        },
    )
    _one(root, "getattr-attr:eval")


def test_alias_builtins_sub_chain_flagged(tmp_path: Path) -> None:
    """``b = __builtins__`` 后链式 ``ev = b["eval"]``，``ev(...)`` 报 eval。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            b = __builtins__
            ev = b["eval"]
            ev("1")
            """
        },
    )
    _one(root, "eval")


def test_alias_builtins_sub_direct_kind(tmp_path: Path) -> None:
    """``b = __builtins__`` 后 ``b["eval"] (...)`` 直接报，种类是 __builtins__['eval']。

    旧门禁走未绑定下标字面量站点规则、种类是 subscript:eval；别名还原后
    按 ``__builtins__`` 下标形判定，种类更精确，仍是 1 条。
    """
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            b = __builtins__
            b["eval"]("1")
            """
        },
    )
    _one(root, "__builtins__['eval']")


# ── 重绑语义 ────────────────────────────────────────────────────────


def test_alias_rebound_clean(tmp_path: Path) -> None:
    """别名被重绑：``h = other`` 之后 ``h.ev(...)`` 0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            h = self
            self.ev = eval
            h = other
            h.ev("1")
            """
        },
    )
    assert _violations(root) == []


def test_alias_base_rebound_clean(tmp_path: Path) -> None:
    """规范基被重绑：``self = other`` 之后 ``h.ev(...)`` 0 条（旧基绑定已清）。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            h = self
            self.ev = eval
            self = other
            h.ev("1")
            """
        },
    )
    assert _violations(root) == []


def test_alias_base_rebound_then_rebind_clean(tmp_path: Path) -> None:
    """规范基重绑后再绑新属性：旧别名 ``h`` 不错认新对象，``h.ev(...)`` 0 条。

    ``self`` 是方法参数（已绑定），``self = other`` 按“已有含义”清掉
    指向它的别名；之后 ``self.ev = eval`` 落在规范基 ``other`` 名下，
    旧别名 ``h`` 查 ``self`` 名下无绑定。
    """
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(self):
                h = self
                self = other
                self.ev = eval
                h.ev("1")
            """
        },
    )
    assert _violations(root) == []


def test_alias_rebind_keeps_canonical_binding(tmp_path: Path) -> None:
    """别名重绑不影响规范基绑定：``h.ev = eval`` 后 ``h = other``，``self.ev(...)`` 照报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            h = self
            h.ev = eval
            h = other
            self.ev("1")
            """
        },
    )
    _one(root, "attr:eval")


def test_alias_other_base_clean(tmp_path: Path) -> None:
    """别名指别的基：``h = other``，``h.ev(...)`` 0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            h = other
            self.ev = eval
            h.ev("1")
            """
        },
    )
    assert _violations(root) == []


def test_alias_chain_rebind_drops_inbound(tmp_path: Path) -> None:
    """指向被重绑名的别名失效：``h = other`` 后 ``x.ev(...)`` 0 条。

    若 ``x -> h`` 不失效，``x`` 会经 ``h -> other`` 错认成 ``other``
    对象（``other.ev = eval`` 已绑），报 1 条——本测试锁死该误报不存在。
    """
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            other.ev = eval
            h = self
            x = h
            h = other
            x.ev("1")
            """
        },
    )
    assert _violations(root) == []


def test_alias_rebind_to_exec_clears(tmp_path: Path) -> None:
    """别名被重绑为执行函数：``h = eval`` 后 ``h`` 是执行名、不是基别名，``h.ev(...)`` 0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            h = self
            self.ev = eval
            h = eval
            h.ev("1")
            """
        },
    )
    assert _violations(root) == []


def test_alias_cycle_clean(tmp_path: Path) -> None:
    """别名成环：``a = b`` + ``b = a`` 不死循环，``a.ev(...)`` 0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            a = b
            b = a
            a.ev("1")
            """
        },
    )
    assert _violations(root) == []


# ── 不在口径内 / 不管 ───────────────────────────────────────────────


def test_alias_unbound_attr_clean(tmp_path: Path) -> None:
    """未绑定的属性形不管：``h = self``，``h.other(...)`` 0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            h = self
            h.other("1")
            """
        },
    )
    assert _violations(root) == []


def test_alias_unbound_attr_after_bind_clean(tmp_path: Path) -> None:
    """绑定了别的属性名：``h.other(...)`` 仍 0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            h = self
            self.ev = eval
            h.other("1")
            """
        },
    )
    assert _violations(root) == []


def test_alias_nested_attr_value_clean(tmp_path: Path) -> None:
    """别名右值是嵌套属性：``h = self.obj`` 不记别名，``h.ev(...)`` 0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            h = self.obj
            self.ev = eval
            h.ev("1")
            """
        },
    )
    assert _violations(root) == []


def test_alias_unbound_getattr_clean(tmp_path: Path) -> None:
    """``getattr(h, "other") (...)``（成员名未绑定）0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            h = self
            getattr(h, "other")("1")
            """
        },
    )
    assert _violations(root) == []


def test_alias_plain_name_chain_unaffected(tmp_path: Path) -> None:
    """名字链式回归：``ev2 = h.ev`` 后 ``ev2(...)`` 仍报 eval（ADR-500 同款）。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            h = self
            h.ev = eval
            ev2 = h.ev
            ev2("1")
            """
        },
    )
    _one(root, "eval")


def test_alias_bind_non_exec_clears_canonical(tmp_path: Path) -> None:
    """经别名重绑为非执行值：``h.ev = print`` 清掉规范基的键，``self.ev(...)`` 0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            self.ev = eval
            h = self
            h.ev = print
            self.ev("1")
            """
        },
    )
    assert _violations(root) == []


# ── 别名经其他绑定形态 ──────────────────────────────────────────────


def test_alias_unpack_bind_flagged(tmp_path: Path) -> None:
    """解包目标记别名：``h, _ = self, None`` 后 ``h.ev = eval``，``self.ev(...)`` 同报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            h, _ = self, None
            h.ev = eval
            self.ev("1")
            """
        },
    )
    _one(root, "attr:eval")


def test_alias_for_bind_flagged(tmp_path: Path) -> None:
    """for 目标记别名：``for h in [self]:`` 后 ``h.ev = eval``，``self.ev(...)`` 同报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            for h in [self]:
                h.ev = eval
            self.ev("1")
            """
        },
    )
    _one(root, "attr:eval")


def test_alias_walrus_bind_flagged(tmp_path: Path) -> None:
    """海象目标记别名：``(h := self)`` 后 ``h.ev = eval``，``self.ev(...)`` 同报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            (h := self)
            h.ev = eval
            self.ev("1")
            """
        },
    )
    _one(root, "attr:eval")


def test_alias_delete_attr_clears_canonical(tmp_path: Path) -> None:
    """经别名删除：``del h.ev`` 清掉规范基的键，``self.ev(...)`` 0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            h = self
            self.ev = eval
            del h.ev
            self.ev("1")
            """
        },
    )
    assert _violations(root) == []


def test_alias_delete_name_clears(tmp_path: Path) -> None:
    """``del h`` 清掉别名，之后 ``h.ev(...)`` 0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            h = self
            self.ev = eval
            del h
            h.ev("1")
            """
        },
    )
    assert _violations(root) == []


# ── 真实树 / 登记表 ─────────────────────────────────────────────────


def test_real_tree_has_no_violations() -> None:
    """真实树：除登记的两处 runner 调用外，零违规（别名还原不引入误报）。"""
    assert check_tree(_REPO_ROOT) == []


def test_real_tree_allowlist_keys_are_exact() -> None:
    """登记表恰好是 runner 的两处调用（run_script 内 compile + exec），一字不动。"""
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


def test_checker_cli_alias_form(tmp_path: Path) -> None:
    """CLI：含 ``h = self; self.ev = eval; h.ev(...)`` 的树 exit 1 且打印 attr:eval；干净树 exit 0。"""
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
            def f(self):
                h = self
                self.ev = eval
                h.ev("1")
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
