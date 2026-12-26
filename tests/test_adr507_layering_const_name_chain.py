"""ADR-507：分层门禁字符串常量名字链传播收口。

收口 ADR-504/506 的已知局限：常量只认直接字面量赋值，名字链
（``j = k``，``k = "backend.integration.x"``）不传播——首参 / 下标键 /
getattr 成员名是链式名字时按不可见收口，禁层边被降级为须登记的站点
（下标键经链时边与站点双双静默，P6/P7 旧门禁 0 条）。本轮在
``_DynamicImportAliasCollector._bind_assignment`` 补名字链抄录
（``scripts/check_layering.py``）。

本轮的判定口径（三分法不变）：
- 名字链抄录：右值是已记录的字符串常量名时按快照语义抄录当前值
  （``j = k``；多级链逐级抄录；源名后续重绑 / ``del`` 不影响已抄录的
  值；先用后定不传播——全文件单趟近似，见 ADR-504 已知局限）；其余
  右值（非字符串常量 / 不可解析）仍清除该名字的常量记录；
- 抄录后的名字与字面量同款：首参 / 下标键 / getattr 成员名按记录值
  判定（禁层目标走边规则、合法层与第三方目标 0 条、不再占登记位、
  相对形按调用方所在包解析）；解包 / ``for`` / ``with`` / 海象 /
  带注解赋值目标走同一条 ``_bind_assignment`` / ``_clear_target``
  funnel，同样记 / 清链式常量；
- 不在口径内（已知局限，见 ADR-507）：链自非常量（参数、调用结果、
  重绑为非常量）仍按非字面量站点收口；执行面（``check_dynamic_exec.py``）
  同款名字链仍不传播；``__builtins__`` 下标 / 属性形；嵌套属性基、
  经其他模块属性取得的导入函数。

静态契约在改前 HEAD 上必红：探针（hidden_files/probe_adr507_name_chain.py，
旧口径结果见 hidden_files/probe_adr507_name_chain_old.out，新口径结果见
hidden_files/probe_adr507_name_chain_new.out）实测：P1/P2/P5–P9/P13–P20
旧为站点 1 条（P6/P7 旧为 0 条）、新为边 1 条；P3/P4/P21 旧为站点 1 条、
新为 0 条；P10/P11 旧新均为站点 1 条；P12 旧新均为 0 条；真实树非字面量
站点仍为 2 处，与白名单键精确相等。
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


# ── 首参经常量链：禁层边违规 ─────────────────────────────────────────


def test_first_arg_const_chain_flagged(tmp_path: Path) -> None:
    """``k = "backend.integration.x"`` / ``j = k`` 后 ``import_module(j)`` 报边违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'k = "backend.integration.x"\n'
            "                j = k\n"
            "                return importlib.import_module(j)"
        ),
    )
    _one_edge(root)


def test_first_arg_const_chain_three_levels_flagged(tmp_path: Path) -> None:
    """三级链 ``a -> b -> c`` 后 ``import_module(c)`` 报边违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'a = "backend.integration.x"\n'
            "                b = a\n"
            "                c = b\n"
            "                return importlib.import_module(c)"
        ),
    )
    _one_edge(root)


def test_first_arg_const_chain_allowed_layer_clean(tmp_path: Path) -> None:
    """链到合法层（``k = "backend.ports.x"`` / ``j = k``）零违规，不再占登记位。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'k = "backend.ports.x"\n'
            "                j = k\n"
            "                return importlib.import_module(j)"
        ),
    )
    _clean(root)


def test_first_arg_const_chain_third_party_clean(tmp_path: Path) -> None:
    """链到第三方（``k = "os"`` / ``j = k``）零违规，不再占登记位。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'k = "os"\n'
            "                j = k\n"
            "                return importlib.import_module(j)"
        ),
    )
    _clean(root)


# ── 成员名 / 下标键 / 双重嵌套经常量链 ───────────────────────────────


def test_getattr_member_const_chain_flagged(tmp_path: Path) -> None:
    """``k = "import_module"`` / ``m = k`` 后 ``getattr(importlib, m)(...)`` 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                def load():
                    k = "import_module"
                    m = k
                    return getattr(importlib, m)("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_subscript_call_const_chain_key_flagged(tmp_path: Path) -> None:
    """``k = "im"`` / ``j = k`` 后 ``d[j](...)``（``d["im"]`` 已绑）报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                d = {}
                d["im"] = importlib.import_module
                def load():
                    k = "im"
                    j = k
                    return d[j]("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_subscript_bind_const_chain_key_flagged(tmp_path: Path) -> None:
    """``k = "im"`` / ``j = k`` 后 ``d[j] = importlib.import_module`` 按 ``d["im"]`` 登记。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                d = {}
                def load():
                    k = "im"
                    j = k
                    d[j] = importlib.import_module
                    return d["im"]("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_nested_getattr_first_arg_const_chain_flagged(tmp_path: Path) -> None:
    """双重嵌套形首参经链：``mod = k``（``k = "backend.integration.x"``）报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.g = getattr
                    def load(self):
                        k = "backend.integration.x"
                        mod = k
                        return getattr(self, "g")(importlib, "import_module")(mod)
                """,
        },
    )
    _one_edge(root)


# ── 快照语义：源名重绑 / del 不影响已抄录的值 ────────────────────────


def test_const_chain_snapshot_source_rebound_flagged(tmp_path: Path) -> None:
    """快照语义：``j = k`` 后 ``k`` 重绑为合法层，``import_module(j)`` 仍报禁层边。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'k = "backend.integration.x"\n'
            "                j = k\n"
            '                k = "backend.ports.x"\n'
            "                return importlib.import_module(j)"
        ),
    )
    _one_edge(root)


def test_const_chain_snapshot_source_deleted_flagged(tmp_path: Path) -> None:
    """快照语义：``j = k`` 后 ``del k``，``import_module(j)`` 仍报禁层边。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'k = "backend.integration.x"\n'
            "                j = k\n"
            "                del k\n"
            "                return importlib.import_module(j)"
        ),
    )
    _one_edge(root)


def test_const_chain_self_assignment_flagged(tmp_path: Path) -> None:
    """自赋值 ``k = k`` 不清除常量记录，``import_module(k)`` 报边违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'k = "backend.integration.x"\n'
            "                k = k\n"
            "                return importlib.import_module(k)"
        ),
    )
    _one_edge(root)


# ── 不在口径内：链自非常量 / 先用后定 ───────────────────────────────


def test_const_chain_forward_ref_is_site(tmp_path: Path) -> None:
    """先用后定：``j = k`` 在 ``k`` 赋值之前，``import_module(j)`` 仍报站点。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            "j = k\n"
            '                k = "backend.integration.x"\n'
            "                return importlib.import_module(j)"
        ),
    )
    _one_site(root)


def test_const_chain_from_nonconst_is_site(tmp_path: Path) -> None:
    """链自非常量：``k = get_name()`` / ``j = k``，``import_module(j)`` 报站点。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            "k = get_name()\n"
            "                j = k\n"
            "                return importlib.import_module(j)"
        ),
    )
    _one_site(root)


def test_const_chain_name_rebound_third_party_clean(tmp_path: Path) -> None:
    """链名重绑为第三方：``j = k`` 后 ``j = "os"``，``import_module(j)`` 零违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'k = "backend.integration.x"\n'
            "                j = k\n"
            '                j = "os"\n'
            "                return importlib.import_module(j)"
        ),
    )
    _clean(root)


# ── 绑定形态 funnel：解包 / for / 海象 / 带注解赋值 ──────────────────


def test_const_chain_unpack_flagged(tmp_path: Path) -> None:
    """解包链：``j, _ = k, None`` 后 ``import_module(j)`` 报边违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'k = "backend.integration.x"\n'
            "                j, _ = k, None\n"
            "                return importlib.import_module(j)"
        ),
    )
    _one_edge(root)


def test_const_chain_for_binding_flagged(tmp_path: Path) -> None:
    """for 绑定链：``for j in [k]`` 后 ``import_module(j)`` 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                def load():
                    k = "backend.integration.x"
                    for j in [k]:
                        return importlib.import_module(j)
                """,
        },
    )
    _one_edge(root)


def test_const_chain_walrus_flagged(tmp_path: Path) -> None:
    """海象链：``(j := k)`` 后 ``import_module(j)`` 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                def load():
                    k = "backend.integration.x"
                    if (j := k):
                        return importlib.import_module(j)
                """,
        },
    )
    _one_edge(root)


def test_const_chain_annassign_flagged(tmp_path: Path) -> None:
    """带注解赋值链：``j: str = k`` 后 ``import_module(j)`` 报边违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'k = "backend.integration.x"\n'
            "                j: str = k\n"
            "                return importlib.import_module(j)"
        ),
    )
    _one_edge(root)


# ── 相对形 / __import__ / 成员名链到非导入 ──────────────────────────


def test_first_arg_const_chain_relative_flagged(tmp_path: Path) -> None:
    """链到相对形：``k = "...integration.x"`` / ``j = k``，按调用方所在包解析报边违规。"""
    root = _write_tree(
        tmp_path,
        _load_mod(
            'k = "...integration.x"\n'
            "                j = k\n"
            "                return importlib.import_module(j)"
        ),
    )
    _one_edge(root)


def test_first_arg_const_chain_dunder_import_flagged(tmp_path: Path) -> None:
    """``k = "backend.integration.x"`` / ``j = k`` 后 ``__import__(j)`` 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                def load():
                    k = "backend.integration.x"
                    j = k
                    return __import__(j)
                """,
        },
    )
    _one_edge(root)


def test_getattr_member_const_chain_nonimport_clean(tmp_path: Path) -> None:
    """成员名链到非导入：``k = "metadata"`` / ``m = k``，``getattr(importlib, m)`` 不管。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                def load():
                    k = "metadata"
                    m = k
                    return getattr(importlib, m)("x")
                """,
        },
    )
    _clean(root)


# ── 真实树 / 登记表 ─────────────────────────────────────────────────


def test_real_tree_has_no_violations() -> None:
    """真实树：名字链常量传播后仍零违规（全仓无此类动态导入调用点）。"""
    assert check_tree(_REPO_ROOT) == []


def test_real_tree_nonliteral_sites_equal_allowlist() -> None:
    """真实树非字面量站点集合与白名单键精确相等（ADR-494 同款断言，口径扩展后仍成立）。"""
    sites = list_dynamic_import_sites(_REPO_ROOT)
    nonliteral = {
        (rel, qualname) for rel, qualname, _lineno, literal in sites if not literal
    }
    assert nonliteral == set(DYNAMIC_IMPORT_ALLOWLIST)


# ── 运行时门禁：名字链形态不影响 find_spec 拦截 ─────────────────────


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
    """子进程：装运行时门禁后导入含名字链动态导入的 synth 模块，返回进程结果。"""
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


def test_runtime_guard_blocks_const_chain(tmp_path: Path) -> None:
    """子进程：``mod = "synth.integration.secret"`` / ``j = mod`` 后 ``import_module(j)``
    照常被运行时门禁拦截（exit 3）。"""
    proc = _run_binding_guard_driver(
        tmp_path,
        "import importlib\n"
        'mod = "synth.integration.secret"\n'
        "j = mod\n"
        "importlib.import_module(j)\n",
    )
    assert proc.returncode == 3, proc.stdout + proc.stderr
    assert "BLOCKED" in proc.stdout
    assert "presentation -> integration" in proc.stdout


def test_runtime_guard_allows_const_chain_allowed_layer(tmp_path: Path) -> None:
    """子进程：名字链指向允许层（同层 presentation）不被拦截（exit 0）。"""
    proc = _run_binding_guard_driver(
        tmp_path,
        "import importlib\n"
        'mod = "synth.presentation.b"\n'
        "j = mod\n"
        "importlib.import_module(j)\n",
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "IMPORT OK" in proc.stdout


# ── 脚本入口 ──────────────────────────────────────────────────────


def test_checker_cli_exit_codes_with_const_chain_dirty_tree(
    tmp_path: Path,
) -> None:
    """脚本入口：真实树 exit 0；含名字链禁层动态导入的合成树 exit 1 且点名动态导入。"""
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
            'k = "backend.integration.x"\n'
            "                j = k\n"
            "                return importlib.import_module(j)"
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
