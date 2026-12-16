"""ADR-510：生产代码动态执行面门禁字符串常量拼接 / 格式化折叠传播收口。

收口 ADR-509 的已知局限：执行面（``check_dynamic_exec.py``）的
``const_strings`` 登记分支与 ``_resolve_const_key`` 未改，拼接 /
格式化产生的键（``k = "ev" + "al"``）不传播——下标键 / getattr
成员名是拼接 / 格式化名字时按不可见收口，执行调用被静默漏过。本轮把
ADR-509 的共享折叠器 ``_fold_const_str`` 搬到执行面：``_bind_name``
的常量登记分支改调折叠器，``_resolve_const_key`` 委托给折叠器
（ADR-509 同款快照语义）。

本轮的判定口径（三分法不变，只管执行面）：
- 折叠四形态：``+`` 拼接（两边都可折叠）、``%`` 格式化（模板与全部
  实参都可折叠）、无关键字实参的 ``.format()``（占位只允许 ``{}`` /
  ``{N}``，无转换与格式规约）、f-string（全部段是字面量或可折叠名
  字、无转换与格式规约）；内联在下标键 / getattr 成员名处的同款表
  达式同样按折叠值判定；
- 折叠后的名字与字面量同款：下标键 / getattr 成员名 / 下标绑定键
  按记录值判定（``d[k] (...)`` / ``getattr(builtins, k) (...)`` /
  ``d[k] = eval`` / ``__builtins__[k] (...)`` / 双重嵌套外层成员名
  经拼接）；名字链经拼接同样传播（``j = k``，``k = "ev" + "al"``）；
  快照语义：源名后续重绑 / ``del`` 不影响已折叠的值，先用后定不
  传播；自赋值 ``k = k`` 保留常量记录；
- 不在口径内（已知局限，见 ADR-510；其中字符串重复、``%`` 字典映射、
  ``.format()`` 关键字实参、带转换 / 格式规约的占位已由 ADR-512 收口，
  对应四则测试已翻转——前三则改为报 1 条断言，f-string 格式规约一则
  改为“折叠为补空格后的非危险名”断言）：非常量实参、
  拼接非字符串、``%`` 实参数量不匹配——折叠失败即不可见，按不可见
  收口（执行面无站点概念，不可见即不报，靠 code review 补位）；
  名字链只认单名右值（属性 / 下标右值不传播）；嵌套属性基、经其他
  模块属性取得的执行函数。

静态契约在改前 HEAD 上必红：探针（hidden_files/probe_adr510_exec_const_fold.py，
旧口径结果见 hidden_files/probe_adr510_exec_const_fold_old.out，新口径结果见
hidden_files/probe_adr510_exec_const_fold_new.out）实测：P1–P5/P8–P21
旧为 0 条、新为 1 条；P6/P7/P22–P30 旧新均为 0 条；真实树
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


def _no_violations(root: Path) -> None:
    violations = _violations(root)
    assert violations == [], violations


# ── 拼接 ────────────────────────────────────────────────────────────


def test_concat_inline_getattr_member_flagged(tmp_path: Path) -> None:
    """内联拼接成员名：``getattr(builtins, "ev" + "al")(...)`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f():
                return getattr(builtins, "ev" + "al")("1 + 1")
            """
        },
    )
    _one_violation(root, "getattr-builtins:eval")


def test_concat_bound_subscript_call_flagged(tmp_path: Path) -> None:
    """``k = "ev" + "al"`` 后 ``d[k](...)`` 报 1 条（subscript:eval）。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "ev" + "al"
                return d[k]("1 + 1")
            """
        },
    )
    _one_violation(root, "subscript:eval")


def test_concat_name_plus_literal_flagged(tmp_path: Path) -> None:
    """名+字面量：``k = prefix + "al"``（``prefix = "ev"``）后 ``d[k]`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                prefix = "ev"
                k = prefix + "al"
                return d[k]("1 + 1")
            """
        },
    )
    _one_violation(root, "subscript:eval")


def test_concat_literal_plus_name_flagged(tmp_path: Path) -> None:
    """字面量+名：``k = "ev" + suffix``（``suffix = "al"``）后 ``d[k]`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                suffix = "al"
                k = "ev" + suffix
                return d[k]("1 + 1")
            """
        },
    )
    _one_violation(root, "subscript:eval")


def test_concat_triple_inline_flagged(tmp_path: Path) -> None:
    """三连拼内联成员名：``"ev" + "a" + "l"`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f():
                return getattr(builtins, "ev" + "a" + "l")("1 + 1")
            """
        },
    )
    _one_violation(root, "getattr-builtins:eval")


def test_concat_exec_bound_flagged(tmp_path: Path) -> None:
    """``k = "ex" + "ec"`` 后 ``d[k](...)`` 报 1 条（subscript:exec）。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "ex" + "ec"
                return d[k]("x = 1")
            """
        },
    )
    _one_violation(root, "subscript:exec")


def test_concat_compile_member_flagged(tmp_path: Path) -> None:
    """``getattr(builtins, "comp" + "ile")(...)`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f():
                return getattr(builtins, "comp" + "ile")("x = 1", "<s>", "exec")
            """
        },
    )
    _one_violation(root, "getattr-builtins:compile")


# ── % 格式化 ────────────────────────────────────────────────────────


def test_mod_bound_flagged(tmp_path: Path) -> None:
    """``k = "%s%s" % ("ev", "al")`` 后 ``d[k](...)`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "%s%s" % ("ev", "al")
                return d[k]("1 + 1")
            """
        },
    )
    _one_violation(root, "subscript:eval")


def test_mod_inline_flagged(tmp_path: Path) -> None:
    """内联 ``getattr(builtins, "%s" % "eval")(...)`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f():
                return getattr(builtins, "%s" % "eval")("1 + 1")
            """
        },
    )
    _one_violation(root, "getattr-builtins:eval")


def test_mod_name_arg_flagged(tmp_path: Path) -> None:
    """名字实参：``k = "%s" % base``（``base = "eval"``）后 ``d[k]`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                base = "eval"
                k = "%s" % base
                return d[k]("1 + 1")
            """
        },
    )
    _one_violation(root, "subscript:eval")


# ── .format() ───────────────────────────────────────────────────────


def test_format_braces_flagged(tmp_path: Path) -> None:
    """``k = "{}{}".format("ev", "al")`` 后 ``d[k](...)`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "{}{}".format("ev", "al")
                return d[k]("1 + 1")
            """
        },
    )
    _one_violation(root, "subscript:eval")


def test_format_numbered_flagged(tmp_path: Path) -> None:
    """``k = "{0}{1}".format("ev", "al")`` 后 ``getattr(builtins, k)`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f():
                k = "{0}{1}".format("ev", "al")
                return getattr(builtins, k)("1 + 1")
            """
        },
    )
    _one_violation(root, "getattr-builtins:eval")


# ── f-string ────────────────────────────────────────────────────────


def test_fstring_literal_flagged(tmp_path: Path) -> None:
    """f-string 字面量段：``k = f"{'ev'}al"`` 后 ``d[k](...)`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = f"{'ev'}al"
                return d[k]("1 + 1")
            """
        },
    )
    _one_violation(root, "subscript:eval")


def test_fstring_name_flagged(tmp_path: Path) -> None:
    """f-string 名字段：``k = f"{base}al"``（``base = "ev"``）后 ``d[k]`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                base = "ev"
                k = f"{base}al"
                return d[k]("1 + 1")
            """
        },
    )
    _one_violation(root, "subscript:eval")


# ── 下标键 / 绑定目标键 / 快照 / 双重嵌套 / 名字链 / __builtins__ ──


def test_concat_subscript_bind_target_flagged(tmp_path: Path) -> None:
    """下标绑定目标键经拼接：``k = "e" + "v"; d[k] = eval`` 后 ``d["ev"]`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "e" + "v"
                d[k] = eval
                return d["ev"]("1 + 1")
            """
        },
    )
    _one_violation(root, "subscript:eval")


def test_concat_subscript_key_bound_flagged(tmp_path: Path) -> None:
    """下标键经拼接：``d["ev"]`` 已绑时 ``d["e" + "v"](...)`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            d = {}
            d["ev"] = eval

            def f():
                return d["e" + "v"]("1 + 1")
            """
        },
    )
    _one_violation(root, "subscript:eval")


def test_fold_snapshot_after_source_rebind(tmp_path: Path) -> None:
    """快照语义：``j = k + "al"`` 后 ``k`` 重绑为 ``"open"``，``d[j]`` 仍报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "ev"
                j = k + "al"
                k = "open"
                return d[j]("1 + 1")
            """
        },
    )
    _one_violation(root, "subscript:eval")


def test_double_nested_member_concat_flagged(tmp_path: Path) -> None:
    """双重嵌套成员名经拼接：``getattr(self, "g")(builtins, "ev" + "al")`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            class H:
                def __init__(self):
                    self.g = getattr

                def run(self):
                    return getattr(self, "g")(builtins, "ev" + "al")("1 + 1")
            """
        },
    )
    _one_violation(root, "getattr-builtins:eval")


def test_name_chain_through_fold_flagged(tmp_path: Path) -> None:
    """名字链经拼接：``k = "ev" + "al"; j = k`` 后 ``d[j](...)`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "ev" + "al"
                j = k
                return d[j]("1 + 1")
            """
        },
    )
    _one_violation(root, "subscript:eval")


def test_member_via_mod_flagged(tmp_path: Path) -> None:
    """成员名经 ``%``：``getattr(builtins, "%s" % "exec")(...)`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f():
                return getattr(builtins, "%s" % "exec")("x = 1")
            """
        },
    )
    _one_violation(root, "getattr-builtins:exec")


def test_builtins_subscript_concat_flagged(tmp_path: Path) -> None:
    """``__builtins__["ev" + "al"](...)`` 报 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f():
                return __builtins__["ev" + "al"]("1 + 1")
            """
        },
    )
    _one_violation(root, "__builtins__['eval']")


# ── 不在口径内 ──────────────────────────────────────────────────────


def test_fold_repeat_flagged(tmp_path: Path) -> None:
    """字符串重复已入 ADR-512 口径：``k = "ev" * 1 + "al"`` 后 ``d[k]`` 报 1 条。"""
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


def test_fold_mod_dict_flagged(tmp_path: Path) -> None:
    """``%`` 字典映射已入 ADR-512 口径：``k = "%(m)s" % {"m": "eval"}`` 后 ``d[k]`` 报 1 条。"""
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


def test_fold_format_kwargs_flagged(tmp_path: Path) -> None:
    """``.format()`` 关键字实参已入 ADR-512 口径：``k = "{name}".format(name="eval")`` 报 1 条。"""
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


def test_fold_fstring_spec_folds_to_padded_name_clean(tmp_path: Path) -> None:
    """带格式规约的 f-string 已入 ADR-512 口径：``k = f"{base:>10}"``（``base = "eval"``）
    折叠为 ``"      eval"``——是可见的非危险名，不报（旧口径下因不可见而不报）。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                base = "eval"
                k = f"{base:>10}"
                return d[k]("1 + 1")
            """
        },
    )
    _no_violations(root)


def test_fold_format_nonconst_arg_out_of_scope_clean(tmp_path: Path) -> None:
    """``.format()`` 非常量实参不在口径内：``"{}{}".format("ev", get_suffix())`` 不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "{}{}".format("ev", get_suffix())
                return d[k]("1 + 1")
            """
        },
    )
    _no_violations(root)


def test_fold_nonstring_concat_out_of_scope_clean(tmp_path: Path) -> None:
    """拼接非字符串不在口径内：``k = "eval" + 1`` 后 ``d[k]`` 不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "eval" + 1
                return d[k]("1 + 1")
            """
        },
    )
    _no_violations(root)


def test_fold_fstring_nonconst_name_out_of_scope_clean(tmp_path: Path) -> None:
    """f-string 名字非常量不在口径内：``k = f"{name}al"`` 后 ``d[k]`` 不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = f"{name}al"
                return d[k]("1 + 1")
            """
        },
    )
    _no_violations(root)


def test_fold_mod_arity_mismatch_out_of_scope_clean(tmp_path: Path) -> None:
    """``%`` 实参数量不匹配不在口径内：``k = "%s %s" % ("eval",)`` 后 ``d[k]`` 不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "%s %s" % ("eval",)
                return d[k]("1 + 1")
            """
        },
    )
    _no_violations(root)


# ── 拼接后非危险名 ──────────────────────────────────────────────────


def test_concat_member_non_exec_clean(tmp_path: Path) -> None:
    """拼接后成员名非危险：``getattr(builtins, "op" + "en")("x")`` 不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f():
                return getattr(builtins, "op" + "en")("x")
            """
        },
    )
    _no_violations(root)


def test_concat_subscript_non_exec_clean(tmp_path: Path) -> None:
    """拼接后下标键非危险：``k = "op" + "en"; d[k]("x")`` 不报。"""
    root = _write_tree(
        tmp_path,
        {
            "domain/a.py": """\
            def f(d):
                k = "op" + "en"
                return d[k]("x")
            """
        },
    )
    _no_violations(root)


# ── 真实树 / 登记表 ─────────────────────────────────────────────────


def test_real_tree_has_no_violations() -> None:
    """真实树：拼接 / 格式化常量传播后仍零违规（全仓无此类执行调用点）。"""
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


def test_checker_cli_const_fold_form(tmp_path: Path) -> None:
    """CLI：含 ``k = "ev" + "al"; d[k](...)`` 的树 exit 1 且打印 subscript:eval；干净树 exit 0。"""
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
                k = "ev" + "al"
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
