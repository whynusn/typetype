"""ADR-509：分层门禁字符串常量拼接 / 格式化传播收口。

收口 ADR-507/508 的已知局限：字符串拼接 / 格式化产生的键不在口径内——
``k = "backend." + "integration.x"`` / ``k = "%s" % "backend.integration.x"`` /
``k = "{}.{}".format("backend.integration", "x")`` / ``k = f"{base}.x"`` 后
``import_module(k)`` 按不可见收口，禁层边被降级为须登记的站点（下标键经拼
接时边与站点双双静默，P16 旧门禁 0 条）。本轮在 ``scripts/check_layering.py``
加共享折叠器 ``_fold_const_str``：``_resolve_const_key`` 与
``_DynamicImportAliasCollector._bind_assignment`` 的常量登记分支同款调用，
一处折叠覆盖全部常量使用点（首参 / 下标键 / 成员名 / 绑定键）。

本轮的判定口径（三分法不变）：
- 折叠形态：``+`` 拼接（两边都折叠为字符串时）、``%`` 格式化（模板与全部
  实参都可折叠时，元组实参与单实参同款）、无关键字实参的 ``.format()``
  （模板与全部位置实参都可折叠，占位只允许 ``{}`` / ``{N}``，无转换与格式
  规约）、f-string（全部段是字面量或可折叠名字，无转换与格式规约）；折叠
  值与字面量同款参与首参 / 下标键 / 成员名判定；绑定时按折叠时刻的表值
  登记（快照语义同款：源名后续重绑 / ``del`` 不影响已折叠的值；先用后定
  不传播——全文件单趟近似，见 ADR-504 已知局限）；
- 不在口径内（已知局限，见 ADR-509）：非常量实参、拼接非字符串、
  f-string 名字非常量、``%`` 实参数量不匹配（折叠失败即不可见，不抛异常）；
  执行面（``check_dynamic_exec.py``）同款拼接 / 格式化仍不传播，待后续轮次。
  ADR-511 续：字符串重复（``"ab" * 2``）、``%`` 字典映射（``"%(m)s" % {...}``）、
  ``.format()`` 关键字实参（``"{name}".format(name=...)``）、带转换 / 格式规约的
  占位（``"{0!r}"`` / ``"{:>10}"`` / ``f"{base:>10}"``）自 ADR-511 起折叠传播，
  下方四则原“不在口径内”测试已随之翻转为边违规断言；执行面同款扩展形态待 ADR-512。

静态契约在改前 HEAD 上必红：探针（hidden_files/probe_adr509_const_fold.py，
旧口径结果见 hidden_files/probe_adr509_const_fold_old.out，新口径结果见
hidden_files/probe_adr509_const_fold_new.out）实测：P1–P5/P8–P15/P17–P21
旧为站点 1 条（P16 旧为 0 条）、新为边 1 条；P6/P7/P30 旧为站点 1 条、
新为 0 条；P22–P29 旧新均为站点 1 条；真实树非字面量站点仍为 2 处，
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


# ── 拼接：内联首参 / 绑定拼接 / 名+字面量 / 字面量+名 / 三连拼 ────────


def test_first_arg_concat_inline_flagged(tmp_path: Path) -> None:
    """内联拼接 ``import_module("backend." + "integration.x")`` 报边违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod('return importlib.import_module("backend." + "integration.x")'),
    )
    _one_edge(root)


def test_first_arg_concat_bound_flagged(tmp_path: Path) -> None:
    """绑定拼接 ``k = "backend." + "integration.x"`` 后 ``import_module(k)`` 报边违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'k = "backend." + "integration.x"\n'
            "                return importlib.import_module(k)"
        ),
    )
    _one_edge(root)


def test_first_arg_concat_name_plus_literal_flagged(tmp_path: Path) -> None:
    """``k = prefix + ".x"``（``prefix = "backend.integration"``）报边违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'prefix = "backend.integration"\n'
            '                k = prefix + ".x"\n'
            "                return importlib.import_module(k)"
        ),
    )
    _one_edge(root)


def test_first_arg_concat_literal_plus_name_flagged(tmp_path: Path) -> None:
    """``k = "backend." + suffix``（``suffix = "integration.x"``）报边违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'suffix = "integration.x"\n'
            '                k = "backend." + suffix\n'
            "                return importlib.import_module(k)"
        ),
    )
    _one_edge(root)


def test_first_arg_concat_triple_flagged(tmp_path: Path) -> None:
    """三连拼 ``"backend" + ".integration" + ".x"`` 报边违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod('return importlib.import_module("backend" + ".integration" + ".x")'),
    )
    _one_edge(root)


def test_first_arg_concat_allowed_layer_clean(tmp_path: Path) -> None:
    """拼接后合法层（``k = "backend." + "ports.x"``）零违规，不再占登记位。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'k = "backend." + "ports.x"\n'
            "                return importlib.import_module(k)"
        ),
    )
    _clean(root)


def test_first_arg_concat_third_party_clean(tmp_path: Path) -> None:
    """拼接后第三方（``k = "o" + "s"``）零违规，不再占登记位。"""
    root = _write_tree(
        tmp_path,
        _load_mod('k = "o" + "s"\n                return importlib.import_module(k)'),
    )
    _clean(root)


# ── % 格式化 ────────────────────────────────────────────────────────


def test_first_arg_percent_bound_flagged(tmp_path: Path) -> None:
    """``k = "%s.%s" % ("backend.integration", "x")`` 后 ``import_module(k)`` 报边违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'k = "%s.%s" % ("backend.integration", "x")\n'
            "                return importlib.import_module(k)"
        ),
    )
    _one_edge(root)


def test_first_arg_percent_inline_flagged(tmp_path: Path) -> None:
    """内联 ``import_module("%s" % "backend.integration.x")`` 报边违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod('return importlib.import_module("%s" % "backend.integration.x")'),
    )
    _one_edge(root)


def test_first_arg_percent_name_arg_flagged(tmp_path: Path) -> None:
    """``k = "%s" % base``（``base = "backend.integration.x"``）报边违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'base = "backend.integration.x"\n'
            '                k = "%s" % base\n'
            "                return importlib.import_module(k)"
        ),
    )
    _one_edge(root)


# ── .format() ───────────────────────────────────────────────────────


def test_first_arg_format_braces_flagged(tmp_path: Path) -> None:
    """``k = "{}.{}".format("backend.integration", "x")`` 报边违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'k = "{}.{}".format("backend.integration", "x")\n'
            "                return importlib.import_module(k)"
        ),
    )
    _one_edge(root)


def test_first_arg_format_indexed_flagged(tmp_path: Path) -> None:
    """``k = "{0}.{1}".format("backend.integration", "x")`` 报边违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'k = "{0}.{1}".format("backend.integration", "x")\n'
            "                return importlib.import_module(k)"
        ),
    )
    _one_edge(root)


# ── f-string ────────────────────────────────────────────────────────


def test_first_arg_fstring_literal_flagged(tmp_path: Path) -> None:
    """``k = f"{'backend.integration'}.x"`` 报边违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            "k = f\"{'backend.integration'}.x\"\n"
            "                return importlib.import_module(k)"
        ),
    )
    _one_edge(root)


def test_first_arg_fstring_name_flagged(tmp_path: Path) -> None:
    """``k = f"{base}.x"``（``base = "backend.integration"``）报边违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'base = "backend.integration"\n'
            '                k = f"{base}.x"\n'
            "                return importlib.import_module(k)"
        ),
    )
    _one_edge(root)


# ── 成员名 / 下标键 / 快照语义 / __import__ / 双重嵌套 / 名字链 ─────


def test_getattr_member_concat_flagged(tmp_path: Path) -> None:
    """``getattr(importlib, "import" + "_module")(...)`` 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                def load():
                    return getattr(importlib, "import" + "_module")("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_subscript_key_concat_flagged(tmp_path: Path) -> None:
    """``d["i" + "m"] (...)``（``d["im"]`` 已绑）报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                d = {}
                d["im"] = importlib.import_module
                def load():
                    return d["i" + "m"]("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_concat_snapshot_after_rebind_flagged(tmp_path: Path) -> None:
    """``j = k + ".x"`` 后 ``k`` 重绑为第三方，``import_module(j)`` 仍报边违规（快照语义）。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'k = "backend.integration"\n'
            '                j = k + ".x"\n'
            '                k = "os"\n'
            "                return importlib.import_module(j)"
        ),
    )
    _one_edge(root)


def test_dunder_import_concat_flagged(tmp_path: Path) -> None:
    """``__import__("backend." + "integration.x")`` 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                def load():
                    return __import__("backend." + "integration.x")
                """,
        },
    )
    _one_edge(root)


def test_nested_getattr_first_arg_concat_flagged(tmp_path: Path) -> None:
    """双重嵌套首参经拼接报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.g = getattr
                    def load(self):
                        return getattr(self, "g")(importlib, "import_module")("backend." + "integration.x")
                """,
        },
    )
    _one_edge(root)


def test_name_chain_through_concat_flagged(tmp_path: Path) -> None:
    """``k = "backend." + "integration.x"`` / ``j = k`` 后 ``import_module(j)`` 报边违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'k = "backend." + "integration.x"\n'
            "                j = k\n"
            "                return importlib.import_module(j)"
        ),
    )
    _one_edge(root)


def test_getattr_member_percent_flagged(tmp_path: Path) -> None:
    """``getattr(importlib, "%s" % "import_module")(...)`` 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                def load():
                    return getattr(importlib, "%s" % "import_module")("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


# ── 不在口径内：折叠失败仍按非字面量站点收口 ────────────────────────


def test_concat_repetition_folded_flagged(tmp_path: Path) -> None:
    """字符串重复（``"..." * 1``）自 ADR-511 起折叠：报边违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'k = "backend.integration." * 1 + "x"\n'
            "                return importlib.import_module(k)"
        ),
    )
    _one_edge(root)


def test_percent_dict_mapping_folded_flagged(tmp_path: Path) -> None:
    """``%`` 字典映射（``"%(m)s" % {...}``）自 ADR-511 起折叠：报边违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'k = "%(m)s" % {"m": "backend.integration.x"}\n'
            "                return importlib.import_module(k)"
        ),
    )
    _one_edge(root)


def test_format_kwargs_folded_flagged(tmp_path: Path) -> None:
    """``.format()`` 关键字实参自 ADR-511 起折叠：报边违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'k = "{name}".format(name="backend.integration.x")\n'
            "                return importlib.import_module(k)"
        ),
    )
    _one_edge(root)


def test_fstring_format_spec_folded_flagged(tmp_path: Path) -> None:
    """带格式规约的 f-string（``f"{base:>10}"``）自 ADR-511 起折叠：报边违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'base = "backend.integration.x"\n'
            '                k = f"{base:>10}"\n'
            "                return importlib.import_module(k)"
        ),
    )
    _one_edge(root)


def test_format_nonconst_arg_not_folded_is_site(tmp_path: Path) -> None:
    """``.format()`` 非常量实参不在口径内：仍为站点 1 条。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'k = "{}.{}".format("backend.integration", get_suffix())\n'
            "                return importlib.import_module(k)"
        ),
    )
    _one_site(root)


def test_concat_nonstring_not_folded_is_site(tmp_path: Path) -> None:
    """拼接非字符串（``"..." + 1``）不在口径内：仍为站点 1 条。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'k = "backend.integration.x" + 1\n'
            "                return importlib.import_module(k)"
        ),
    )
    _one_site(root)


def test_fstring_nonconst_name_not_folded_is_site(tmp_path: Path) -> None:
    """f-string 名字非常量不在口径内：仍为站点 1 条。"""
    root = _write_tree(
        tmp_path,
        _load_mod('k = f"{name}.x"\n                return importlib.import_module(k)'),
    )
    _one_site(root)


def test_percent_arg_mismatch_not_folded_is_site(tmp_path: Path) -> None:
    """``%`` 实参数量不匹配时折叠失败不崩溃：仍为站点 1 条。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'k = "%s %s" % ("backend.integration.x",)\n'
            "                return importlib.import_module(k)"
        ),
    )
    _one_site(root)


def test_getattr_member_concat_nonimport_clean(tmp_path: Path) -> None:
    """拼接后成员名非导入（``getattr(importlib, "meta" + "data")``）零违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                def load():
                    return getattr(importlib, "meta" + "data")("x")
                """,
        },
    )
    _clean(root)


# ── 真实树 / 登记表 ─────────────────────────────────────────────────


def test_real_tree_nonliteral_sites_equal_allowlist() -> None:
    """真实树非字面量站点集合与白名单键精确相等（ADR-494 同款断言，口径扩展后仍成立）。"""
    sites = list_dynamic_import_sites(_REPO_ROOT)
    nonliteral = {
        (rel, qualname) for rel, qualname, _lineno, literal in sites if not literal
    }
    assert nonliteral == set(DYNAMIC_IMPORT_ALLOWLIST)


# ── 运行时门禁：拼接形态不影响 find_spec 拦截 ─────────────────────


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
    """子进程：装运行时门禁后导入含拼接动态导入的 synth 模块，返回进程结果。"""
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


def test_runtime_guard_blocks_const_fold(tmp_path: Path) -> None:
    """子进程：``mod = "synth." + "integration.secret"`` 后 ``import_module(mod)``
    照常被运行时门禁拦截（exit 3）。"""
    proc = _run_binding_guard_driver(
        tmp_path,
        "import importlib\n"
        'mod = "synth." + "integration.secret"\n'
        "importlib.import_module(mod)\n",
    )
    assert proc.returncode == 3, proc.stdout + proc.stderr
    assert "BLOCKED" in proc.stdout
    assert "presentation -> integration" in proc.stdout


def test_runtime_guard_allows_const_fold_allowed_layer(tmp_path: Path) -> None:
    """子进程：拼接指向允许层（同层 presentation）不被拦截（exit 0）。"""
    proc = _run_binding_guard_driver(
        tmp_path,
        "import importlib\n"
        'mod = "synth." + "presentation.b"\n'
        "importlib.import_module(mod)\n",
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "IMPORT OK" in proc.stdout


# ── 脚本入口 ──────────────────────────────────────────────────────


def test_checker_cli_exit_codes_with_const_fold_dirty_tree(
    tmp_path: Path,
) -> None:
    """脚本入口：真实树 exit 0；含拼接禁层动态导入的合成树 exit 1 且点名动态导入。"""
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
            'k = "backend." + "integration.x"\n'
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
