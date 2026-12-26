"""ADR-511：分层门禁字符串常量折叠扩展形态收口。

收口 ADR-509/510 的已知局限：字符串重复（``"ab" * 2``）、``%`` 字典映射
（``"%(m)s" % {...}``）、``.format()`` 关键字实参（``"{name}".format(name=...)``）、
带转换 / 格式规约的占位（``"{0!r}"`` / ``"{:>10}"`` / ``f"{base:>10}"``）不在口径内——
禁层边被降级为须登记的站点（下标键 / 绑定键经新形态时边与站点双双静默，探针 P5/P22
旧门禁 0 条）。本轮在 ``scripts/check_layering.py`` 扩展共享折叠器 ``_fold_const_str``：
``*`` 重复（一边折叠为字符串、一边是整数字面量时，含反射形）、``%`` 字典映射（键与值都
可折叠时）、``.format()`` 关键字实参（位置 / 关键字实参同款）与转换 / 格式规约
（``!s`` / ``!r`` / ``!a`` 与规约同款按 Python 语义求值，嵌套规约递归折叠）；单次
折叠结果超过 4096 字符即不可折叠（防 ``"a" * 100000`` 与 ``{:>100000}`` 式超大分配）。
``_resolve_const_key`` 与 ``_DynamicImportAliasCollector._bind_assignment`` 的常量登记
分支同款调用，一处折叠覆盖全部常量使用点（首参 / 下标键 / 成员名 / 绑定键）。

本轮的判定口径（三分法不变）：
- 折叠形态：字符串重复（字面量整数次，含一元 ``+`` / ``-`` 与反射形；``bool`` 不当
  整数）、``%`` 字典映射（字典字面量，键与值都可折叠为字符串；``**`` 解包不在口径内）、
  ``.format()`` 关键字实参（关键字值都可折叠；``**`` 解包不在口径内）与转换 / 格式
  规约（模板与实参都可折叠时按 ``str.format`` 真实语义求值，属性 / 下标占位同款）、
  f-string 转换 / 格式规约（``!s`` / ``!r`` / ``!a`` 与规约同款，嵌套规约递归折叠，
  规约非法时不折叠）；折叠值与字面量同款参与首参 / 下标键 / 成员名判定；绑定时按
  折叠时刻的表值登记（快照语义同款：源名后续重绑 / ``del`` 不影响已折叠的值；先用后定
  不传播——全文件单趟近似，见 ADR-504 已知局限）；
- 不在口径内（已知局限，见 ADR-511）：超限重复（结果超 4096 字符）、``%`` 字典缺键 /
  非字符串键 / ``**`` 解包、``.format()`` 关键字实参非常量 / ``**`` 解包 / 非法规约、
  f-string 非法规约、重复次数非整数字面量（``"a" * "b"``、``"a" * True``）、零 / 负
  重复折叠为空串（空串是字面量，不再是站点）；执行面（``check_dynamic_exec.py``）同款
  扩展形态仍不传播，待 ADR-512。

静态契约在改前 HEAD 上必红：探针（hidden_files/probe_adr511_layering_const_fold_extended.py，
旧口径结果见 hidden_files/probe_adr511_layering_const_fold_extended_old.out，新口径结果见
hidden_files/probe_adr511_layering_const_fold_extended_new.out）实测：P1–P13/P15–P17/
P19–P23 旧为站点 1 条（P5/P22 旧为 0 条）、新为边 1 条；P14/P18/P24–P28/P36–P38
旧为站点 1 条、新为 0 条；P29–P35 旧新均为站点 1 条；真实树非字面量站点仍为 2 处，
与白名单键精确相等。
"""

from __future__ import annotations

import importlib
import importlib.util
import subprocess
import sys
import textwrap
from pathlib import Path

import layering_runtime_guard as guard

_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_layering.py"
_spec = importlib.util.spec_from_file_location("check_layering", _SCRIPT)
assert _spec is not None and _spec.loader is not None
_mod = importlib.util.module_from_spec(_spec)
sys.modules["check_layering"] = _mod  # dataclasses 要经 sys.modules 解析字段类型
_spec.loader.exec_module(_mod)
check_tree = _mod.check_tree
check_dynamic_import_sites = _mod.check_dynamic_import_sites
list_dynamic_import_sites = _mod.list_dynamic_import_sites
DYNAMIC_IMPORT_ALLOWLIST = _mod.DYNAMIC_IMPORT_ALLOWLIST

_REPO_ROOT = Path(__file__).resolve().parents[1]


def _write_tree(root: Path, files: dict[str, str]) -> Path:
    backend = root / "src" / "backend"
    for rel, text in files.items():
        path = backend / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(textwrap.dedent(text), encoding="utf-8")
    return root


def _one_edge(root: Path) -> None:
    """恰好 1 条边违规（presentation -> integration 的动态导入），且不计站点。"""
    violations = check_tree(root)
    assert len(violations) == 1, violations
    assert "presentation -> integration" in str(violations[0]), violations
    assert "动态导入" in str(violations[0]), violations
    assert check_dynamic_import_sites(root) == []


def _one_site(root: Path) -> None:
    """恰好 1 条站点违规（非字面量动态导入站点未登记），且不计边违规。"""
    violations = check_tree(root)
    assert len(violations) == 1, violations
    assert "非字面量动态导入站点未登记" in str(violations[0]), violations


def _clean(root: Path) -> None:
    """零违规（边与站点双双为 0）。"""
    assert check_tree(root) == []
    assert check_dynamic_import_sites(root) == []


def _load_mod(body: str) -> dict[str, str]:
    """presentation 层合成文件：``load`` 函数体为 ``body`` 的 ``import_module`` 调用。"""
    return {
        "presentation/adapters/a.py": f"""
            import importlib
            def load():
                {body}
            """,
    }


# ── 字符串重复：绑定 / 内联 / 反射 / 成员名 / 下标键 ────────────────


def test_first_arg_repetition_bound_flagged(tmp_path: Path) -> None:
    """绑定重复 ``k = "backend.integration.x" * 1`` 后 ``import_module(k)`` 报边违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'k = "backend.integration.x" * 1\n'
            "                return importlib.import_module(k)"
        ),
    )
    _one_edge(root)


def test_first_arg_repetition_inline_flagged(tmp_path: Path) -> None:
    """内联重复拼接 ``"backend.integration." * 1 + "x"`` 报边违规（ADR-509 P22）。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'k = "backend.integration." * 1 + "x"\n'
            "                return importlib.import_module(k)"
        ),
    )
    _one_edge(root)


def test_first_arg_repetition_reflected_flagged(tmp_path: Path) -> None:
    """反射重复 ``k = 1 * "backend.integration.x"`` 报边违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'k = 1 * "backend.integration.x"\n'
            "                return importlib.import_module(k)"
        ),
    )
    _one_edge(root)


def test_getattr_member_repetition_flagged(tmp_path: Path) -> None:
    """成员名经重复 ``getattr(importlib, "import_module" * 1)`` 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                def load():
                    return getattr(importlib, "import_module" * 1)("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_subscript_key_repetition_flagged(tmp_path: Path) -> None:
    """下标键经重复 ``d["im" * 1](...)``（``d["im"]`` 已绑）报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                d = {}
                d["im"] = importlib.import_module
                def load():
                    return d["im" * 1]("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_repetition_nonimport_clean(tmp_path: Path) -> None:
    """重复后非危险名（``k = "o" * 1 + "s"``）零违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'k = "o" * 1 + "s"\n                return importlib.import_module(k)'
        ),
    )
    _clean(root)


def test_repetition_reflected_nonimport_clean(tmp_path: Path) -> None:
    """反射重复后非危险名（``k = 2 * "os"``）零违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod('k = 2 * "os"\n                return importlib.import_module(k)'),
    )
    _clean(root)


def test_repetition_zero_clean(tmp_path: Path) -> None:
    """零重复折叠为空串（``k = "backend.integration.x" * 0``）：空串是字面量，零违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'k = "backend.integration.x" * 0\n'
            "                return importlib.import_module(k)"
        ),
    )
    _clean(root)


def test_repetition_negative_clean(tmp_path: Path) -> None:
    """负重复折叠为空串（``k = "backend.integration.x" * -1``）：零违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'k = "backend.integration.x" * -1\n'
            "                return importlib.import_module(k)"
        ),
    )
    _clean(root)


def test_repetition_huge_not_folded_is_site(tmp_path: Path) -> None:
    """超限重复（``"a" * 100000``）不在口径内：仍为站点 1 条。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'k = "a" * 100000\n                return importlib.import_module(k)'
        ),
    )
    _one_site(root)


def test_repetition_nonint_count_not_folded_is_site(tmp_path: Path) -> None:
    """重复次数非整数字面量（``"a" * "b"``）不在口径内：仍为站点 1 条。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'k = "backend.integration.x" * "b"\n'
            "                return importlib.import_module(k)"
        ),
    )
    _one_site(root)


def test_repetition_bool_count_not_folded_is_site(tmp_path: Path) -> None:
    """重复次数是 ``bool``（``"..." * True``）不在口径内：仍为站点 1 条。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'k = "backend.integration.x" * True\n'
            "                return importlib.import_module(k)"
        ),
    )
    _one_site(root)


# ── % 字典映射：绑定 / 内联 / 名字实参 / 成员名 ────────────────────


def test_first_arg_percent_dict_bound_flagged(tmp_path: Path) -> None:
    """``%`` 字典映射绑定 ``k = "%(m)s" % {"m": "backend.integration.x"}`` 报边违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'k = "%(m)s" % {"m": "backend.integration.x"}\n'
            "                return importlib.import_module(k)"
        ),
    )
    _one_edge(root)


def test_first_arg_percent_dict_inline_flagged(tmp_path: Path) -> None:
    """``%`` 字典映射内联首参报边违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'return importlib.import_module("%(m)s" % {"m": "backend.integration.x"})'
        ),
    )
    _one_edge(root)


def test_first_arg_percent_dict_name_value_flagged(tmp_path: Path) -> None:
    """``%`` 字典映射名字实参（``{"m": m}``，``m`` 是常量）报边违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'm = "backend.integration.x"\n'
            '                k = "%(m)s" % {"m": m}\n'
            "                return importlib.import_module(k)"
        ),
    )
    _one_edge(root)


def test_getattr_member_percent_dict_flagged(tmp_path: Path) -> None:
    """成员名经 ``%`` 字典映射报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                def load():
                    return getattr(importlib, "%(n)s" % {"n": "import_module"})("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_percent_dict_nonimport_clean(tmp_path: Path) -> None:
    """``%`` 字典映射后非危险名（``{"m": "os"}``）零违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'k = "%(m)s" % {"m": "os"}\n'
            "                return importlib.import_module(k)"
        ),
    )
    _clean(root)


def test_percent_dict_missing_key_not_folded_is_site(tmp_path: Path) -> None:
    """``%`` 字典缺键（``"%(m)s" % {"n": ...}``）不在口径内：仍为站点 1 条。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'k = "%(m)s" % {"n": "backend.integration.x"}\n'
            "                return importlib.import_module(k)"
        ),
    )
    _one_site(root)


def test_percent_dict_nonstring_key_not_folded_is_site(tmp_path: Path) -> None:
    """``%`` 字典非字符串键（``{1: ...}``）不在口径内：仍为站点 1 条。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'k = "%(m)s" % {1: "backend.integration.x"}\n'
            "                return importlib.import_module(k)"
        ),
    )
    _one_site(root)


def test_percent_dict_unpacking_not_folded_is_site(tmp_path: Path) -> None:
    """``%`` 字典 ``**`` 解包不在口径内：仍为站点 1 条。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'd = {"m": "backend.integration.x"}\n'
            '                k = "%(m)s" % {**d}\n'
            "                return importlib.import_module(k)"
        ),
    )
    _one_site(root)


def test_percent_dict_nonconst_value_not_folded_is_site(tmp_path: Path) -> None:
    """``%`` 字典值非常量不在口径内：仍为站点 1 条。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'k = "%(m)s" % {"m": get_name()}\n'
            "                return importlib.import_module(k)"
        ),
    )
    _one_site(root)


# ── .format() 关键字实参 / 转换 / 格式规约 ─────────────────────────


def test_first_arg_format_kwargs_bound_flagged(tmp_path: Path) -> None:
    """``.format()`` 关键字实参绑定报边违规（ADR-509 P24）。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'k = "{name}".format(name="backend.integration.x")\n'
            "                return importlib.import_module(k)"
        ),
    )
    _one_edge(root)


def test_first_arg_format_kwargs_inline_flagged(tmp_path: Path) -> None:
    """``.format()`` 关键字实参内联首参报边违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'return importlib.import_module("{name}".format(name="backend.integration.x"))'
        ),
    )
    _one_edge(root)


def test_first_arg_format_mixed_args_flagged(tmp_path: Path) -> None:
    """``.format()`` 位置 + 关键字实参混合报边违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'k = "{a}.{b}".format(a="backend.integration", b="x")\n'
            "                return importlib.import_module(k)"
        ),
    )
    _one_edge(root)


def test_first_arg_format_conversion_s_flagged(tmp_path: Path) -> None:
    """``.format()`` 转换 ``!s``（值不变）报边违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'k = "{0!s}".format("backend.integration.x")\n'
            "                return importlib.import_module(k)"
        ),
    )
    _one_edge(root)


def test_first_arg_format_conversion_r_clean(tmp_path: Path) -> None:
    """``.format()`` 转换 ``!r``（值带引号）零违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'k = "{0!r}".format("backend.integration.x")\n'
            "                return importlib.import_module(k)"
        ),
    )
    _clean(root)


def test_first_arg_format_spec_unchanged_flagged(tmp_path: Path) -> None:
    """``.format()`` 格式规约不改值（``"{:>10}"``，值已超宽）报边违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'k = "{:>10}".format("backend.integration.x")\n'
            "                return importlib.import_module(k)"
        ),
    )
    _one_edge(root)


def test_first_arg_format_spec_pads_clean(tmp_path: Path) -> None:
    """``.format()`` 格式规约补空格后非模块名零违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'k = "{:>10}".format("os")\n                return importlib.import_module(k)'
        ),
    )
    _clean(root)


def test_first_arg_format_attr_access_clean(tmp_path: Path) -> None:
    """``.format()`` 属性占位按真实语义求值（``"{0.__class__}"`` → ``"<class 'str'>"``）零违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'k = "{0.__class__}".format("backend.integration.x")\n'
            "                return importlib.import_module(k)"
        ),
    )
    _clean(root)


def test_format_kwargs_nonconst_not_folded_is_site(tmp_path: Path) -> None:
    """``.format()`` 关键字实参非常量不在口径内：仍为站点 1 条。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'k = "{name}".format(name=get_name())\n'
            "                return importlib.import_module(k)"
        ),
    )
    _one_site(root)


def test_format_kwargs_unpacking_not_folded_is_site(tmp_path: Path) -> None:
    """``.format()`` ``**`` 解包不在口径内：仍为站点 1 条。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'k = "{name}".format(**{"name": "backend.integration.x"})\n'
            "                return importlib.import_module(k)"
        ),
    )
    _one_site(root)


def test_format_invalid_spec_not_folded_is_site(tmp_path: Path) -> None:
    """``.format()`` 非法规约（``"{:>x}"``）不在口径内：仍为站点 1 条。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'k = "{:>x}".format("backend.integration.x")\n'
            "                return importlib.import_module(k)"
        ),
    )
    _one_site(root)


# ── f-string 转换 / 格式规约 / 嵌套规约 ───────────────────────────


def test_fstring_format_spec_flagged(tmp_path: Path) -> None:
    """带格式规约的 f-string（``f"{base:>10}"``，值已超宽）报边违规（ADR-509 P25）。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'base = "backend.integration.x"\n'
            '                k = f"{base:>10}"\n'
            "                return importlib.import_module(k)"
        ),
    )
    _one_edge(root)


def test_fstring_conversion_s_flagged(tmp_path: Path) -> None:
    """f-string 转换 ``!s``（值不变）报边违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'base = "backend.integration.x"\n'
            '                k = f"{base!s}"\n'
            "                return importlib.import_module(k)"
        ),
    )
    _one_edge(root)


def test_fstring_conversion_a_clean(tmp_path: Path) -> None:
    """f-string 转换 ``!a``（``ascii()`` 与 ``repr()`` 同款带引号）零违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'base = "backend.integration.x"\n'
            '                k = f"{base!a}"\n'
            "                return importlib.import_module(k)"
        ),
    )
    _clean(root)


def test_fstring_conversion_r_clean(tmp_path: Path) -> None:
    """f-string 转换 ``!r``（值带引号）零违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'base = "backend.integration.x"\n'
            '                k = f"{base!r}"\n'
            "                return importlib.import_module(k)"
        ),
    )
    _clean(root)


def test_fstring_nested_spec_flagged(tmp_path: Path) -> None:
    """f-string 嵌套规约（``f"{base:{w}}"``，``w = "s"``）报边违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'base = "backend.integration.x"\n'
            '                w = "s"\n'
            '                k = f"{base:{w}}"\n'
            "                return importlib.import_module(k)"
        ),
    )
    _one_edge(root)


def test_fstring_spec_pads_clean(tmp_path: Path) -> None:
    """f-string 格式规约补空格后非模块名（``base = "os"``）零违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'base = "os"\n'
            '                k = f"{base:>10}"\n'
            "                return importlib.import_module(k)"
        ),
    )
    _clean(root)


def test_fstring_invalid_spec_not_folded_is_site(tmp_path: Path) -> None:
    """f-string 非法规约（``f"{base:>x}"``）不在口径内：仍为站点 1 条。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'base = "backend.integration.x"\n'
            '                k = f"{base:>x}"\n'
            "                return importlib.import_module(k)"
        ),
    )
    _one_site(root)


# ── 快照 / __import__ / 绑定键 / 名字链经新形态 ──────────────────


def test_repetition_snapshot_after_rebind_flagged(tmp_path: Path) -> None:
    """快照语义：``j = k * 1 + ".x"`` 后 ``k`` 重绑为第三方，``j`` 仍报边违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'k = "backend.integration"\n'
            '                j = k * 1 + ".x"\n'
            '                k = "os"\n'
            "                return importlib.import_module(j)"
        ),
    )
    _one_edge(root)


def test_dunder_import_format_kwargs_flagged(tmp_path: Path) -> None:
    """``__import__`` 首参经 ``.format()`` 关键字实参报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                def load():
                    return __import__("{name}".format(name="backend.integration.x"))
                """,
        },
    )
    _one_edge(root)


def test_subscript_binding_key_format_kwargs_flagged(tmp_path: Path) -> None:
    """下标绑定键经 ``.format()`` 关键字实参报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                d = {}
                d["{k}".format(k="im")] = importlib.import_module
                def load():
                    return d["im"]("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_name_chain_through_repetition_flagged(tmp_path: Path) -> None:
    """名字链经重复（``j = k``，``k = "backend.integration.x" * 1``）报边违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'k = "backend.integration.x" * 1\n'
            "                j = k\n"
            "                return importlib.import_module(j)"
        ),
    )
    _one_edge(root)


# ── 真实树 / 登记表 ─────────────────────────────────────────────────


def test_real_tree_nonliteral_sites_equal_allowlist() -> None:
    """真实树非字面量站点集合与白名单键精确相等（ADR-494 同款断言，口径扩展后仍成立）。"""
    sites = list_dynamic_import_sites(_REPO_ROOT)
    nonliteral = {
        (rel, qualname) for rel, qualname, _lineno, literal in sites if not literal
    }
    assert nonliteral == set(DYNAMIC_IMPORT_ALLOWLIST)


# ── 运行时门禁：扩展形态不影响 find_spec 拦截 ─────────────────────


_BINDING_DRIVER = textwrap.dedent(
    """
    import importlib
    import importlib.util
    import sys
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.path.insert(0, r"{tree}")
    spec = importlib.util.spec_from_file_location(
        "layering_runtime_guard", r"{guard_path}"
    )
    guard = importlib.util.module_from_spec(spec)
    sys.modules["layering_runtime_guard"] = guard
    spec.loader.exec_module(guard)
    guard.install(root="synth")
    try:
        importlib.import_module("synth.presentation.alias")
    except guard.LayeringViolationError as exc:
        print(f"BLOCKED: {{exc}}")
        raise SystemExit(3)
    print("IMPORT OK")
    """
)


def _run_binding_guard_driver(
    tmp_path: Path, alias_source: str
) -> subprocess.CompletedProcess[str]:
    """子进程：装运行时门禁后导入含扩展形态动态导入的 synth 模块，返回进程结果。"""
    tree = tmp_path / "tree"
    for rel, text in {
        "synth/__init__.py": "",
        "synth/presentation/__init__.py": "",
        "synth/integration/__init__.py": "",
        "synth/integration/secret.py": "SECRET = 1\n",
        "synth/presentation/b.py": "B = 1\n",
        "synth/presentation/alias.py": alias_source,
    }.items():
        path = tree / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    driver = tmp_path / "driver.py"
    assert guard.__file__ is not None
    driver.write_text(
        _BINDING_DRIVER.format(tree=tree, guard_path=Path(guard.__file__).resolve()),
        encoding="utf-8",
    )
    return subprocess.run(
        [sys.executable, str(driver)],
        capture_output=True,
        text=True,
        timeout=60,
        encoding="utf-8",
        errors="replace",
    )


def test_runtime_guard_blocks_const_fold_extended(tmp_path: Path) -> None:
    """子进程：``mod = "synth.integration.secret" * 1`` 后 ``import_module(mod)``
    照常被运行时门禁拦截（exit 3）。"""
    proc = _run_binding_guard_driver(
        tmp_path,
        "import importlib\n"
        'mod = "synth.integration.secret" * 1\n'
        "importlib.import_module(mod)\n",
    )
    assert proc.returncode == 3, proc.stdout + proc.stderr
    assert "BLOCKED" in proc.stdout
    assert "presentation -> integration" in proc.stdout


# ── 脚本入口 ──────────────────────────────────────────────────────


def test_checker_cli_exit_codes_with_const_fold_extended_dirty_tree(
    tmp_path: Path,
) -> None:
    """脚本入口：真实树 exit 0；含重复禁层动态导入的合成树 exit 1 且点名动态导入。"""
    good = subprocess.run(
        [sys.executable, str(_SCRIPT), "--root", str(_REPO_ROOT)],
        capture_output=True,
        text=True,
        timeout=60,
        encoding="utf-8",
        errors="replace",
    )
    assert good.returncode == 0, good.stdout + good.stderr
    assert "分层规则通过（ADR-491/517）" in good.stdout
    root = _write_tree(
        tmp_path,
        _load_mod(
            'k = "backend.integration.x" * 1\n'
            "                return importlib.import_module(k)"
        ),
    )
    bad = subprocess.run(
        [sys.executable, str(_SCRIPT), "--root", str(root)],
        capture_output=True,
        text=True,
        timeout=60,
        encoding="utf-8",
        errors="replace",
    )
    assert bad.returncode == 1, bad.stdout + bad.stderr
    assert "presentation -> integration" in bad.stdout
    assert "动态导入" in bad.stdout
