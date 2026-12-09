"""ADR-504：分层门禁字符串常量传播。

收口 ADR-503 的已知局限：分层门禁无常量表，字符串常量传播后的非常量
下标键 / getattr 成员名（``d[k] (...)`` / ``getattr(builtins, k) (...)``，
``k = "import_module"``）不在口径内——本轮把 ADR-501 的执行面常量传播
口径搬到分层门禁（``scripts/check_layering.py``）。

本轮的判定口径（三分法不变）：
- 常量表：简单赋值字符串字面量（``k = "import_module"``）把 ``k`` 记入
  ``const_strings``，下标键 / getattr 成员名是该名字时按记录值判定；
  解包 / ``for`` / ``with`` / 海象 / 带注解赋值目标走同一条
  ``_bind_assignment`` / ``_clear_target`` funnel，同样记 / 清常量；
- getattr 成员名经常量：``getattr(importlib, k) (...)``（``k =
  "import_module"``）与字面量同款走边规则；``k = "metadata"`` 时不管
  （旧门禁按“目标 importlib + 成员名不可见”报站点，本轮放行）；成员名
  是属性绑定名时按绑定表判定（``getattr(self, k)``，``k = "im"``）；
  getattr 本身经下标绑定取得时键同样经常量解析（``d[k]``，``k = "g"``）；
- 下标键经常量：``d[k] (...)``（``d["im"]`` 已绑）与 ``d["im"] (...)``
  同款；``d[k] = …``（``k = "im"``）按 ``d["im"]`` 登记；模块别名下标形
  ``b[k]`` / ``il[k]``（``k = "__import__"`` / ``"import_module"``）按
  模块属性形判定；未绑定的 ``d[k]``（``k = "import_module"``）按未解析
  下标形收口为站点；
- 重绑语义：重绑为别的字符串 / 非字符串 / ``del`` 时清除该名字的常量
  记录（``k`` 重绑为 ``"metadata"`` 后 ``getattr(importlib, k) (...)``
  不报，``k`` 重绑为 ``5`` 后仍按成员名不可见报站点）；
- 常量认直接字面量赋值与名字链（ADR-507：``j = k`` 时按快照语义抄录源名的
  当前值，多级链逐级抄录）；动态导入首参
  （目标模块名）自 ADR-506 起同样走常量传播（``import_module(mod)``，
  ``mod = "backend.integration.x"``，按解析值走边规则）；
- 不在口径内（已知局限，见 ADR-504）：双重嵌套 getattr 即时调用形
  （``getattr(self, "g")(importlib, "import_module") (...)``，字面量与
  常量形同款 0 条——``_is_getattr_func`` 无 Call 分支，执行面 ADR-501
  已收口，分层门禁待后续轮次）——已由 ADR-505 收口，本文件两则对照测试
  已同步改为断言边违规；嵌套属性基、经其他模块属性取得、
  ``__builtins__`` 下标 / 属性形、函数参数同名遮蔽常量名
  （与门禁其余名字口径一致的全文件单趟近似）。常量名字链已由 ADR-507
  收口，本文件一则对照测试已同步改为断言边违规。

静态契约在改前 HEAD 上必红：探针（hidden_files/probe_adr504_const.py，
结果见 hidden_files/probe_adr504_const.out）实测：getattr 成员名经常量
11 处旧为站点 1 条、新为边 1 条（A1/A2/A4/A9–A12/A17），``k = "metadata"``
2 处旧为站点 1 条、新为 0 条（A3/A7），``getattr(foo, k)`` 旧 0 条、新为
站点 1 条（A5），属性绑定成员名 / getattr 经下标绑定取得 2 处旧 0 条、
新为边 1 条（A13/A14），合法层 1 处旧为站点 1 条、新为 0 条（A16），
下标键经常量 4 处旧 0 条、新为边 1 条（B1–B4），未绑定下标常量键旧 0 条、
新为站点 1 条（B5）；重绑 / 不可解析 / 不在口径内 8 处新旧一致（A6/A8/
A15/A18/A19/B6/B7/B8）。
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


# ── getattr 成员名经常量 ────────────────────────────────────────────


def test_getattr_member_const_import_module_flagged(tmp_path: Path) -> None:
    """``k = "import_module"`` 后 ``getattr(importlib, k)("...")`` 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                def load():
                    k = "import_module"
                    return getattr(importlib, k)("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_getattr_member_const_dunder_import_flagged(tmp_path: Path) -> None:
    """``k = "__import__"`` 后 ``getattr(builtins, k)("...")`` 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import builtins
                def load():
                    k = "__import__"
                    return getattr(builtins, k)("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_getattr_member_const_non_import_clean(tmp_path: Path) -> None:
    """``k = "metadata"`` 后 ``getattr(importlib, k)("x")`` 不管（旧门禁报站点）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                def load():
                    k = "metadata"
                    return getattr(importlib, k)("x")
                """,
        },
    )
    _clean(root)


def test_getattr_alias_member_const_flagged(tmp_path: Path) -> None:
    """getattr 别名 ``g`` + 成员名常量：``g(importlib, k)("...")`` 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                from builtins import getattr as g
                def load():
                    k = "import_module"
                    return g(importlib, k)("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_getattr_unresolved_target_const_member_is_site(tmp_path: Path) -> None:
    """``getattr(foo, k)``（``k = "import_module"``，目标不可见）→ 站点违规 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                def load():
                    k = "import_module"
                    return getattr(foo, k)("backend.integration.x")
                """,
        },
    )
    _one_site(root)


def test_getattr_member_const_rebound_to_non_import_clean(tmp_path: Path) -> None:
    """``k`` 重绑为 ``"metadata"`` 后 ``getattr(importlib, k)("x")`` 不报。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                def load():
                    k = "import_module"
                    k = "metadata"
                    return getattr(importlib, k)("x")
                """,
        },
    )
    _clean(root)


def test_getattr_member_const_rebound_to_non_string_is_site(tmp_path: Path) -> None:
    """``k`` 重绑为非字符串后 ``getattr(importlib, k)("...")`` 仍按成员名不可见报站点。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                def load():
                    k = "import_module"
                    k = 5
                    return getattr(importlib, k)("backend.integration.x")
                """,
        },
    )
    _one_site(root)


def test_getattr_member_const_unpack_flagged(tmp_path: Path) -> None:
    """解包目标记常量：``k, _ = "import_module", 0`` 后 ``getattr(importlib, k)`` 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                def load():
                    k, _ = "import_module", 0
                    return getattr(importlib, k)("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_getattr_member_const_walrus_flagged(tmp_path: Path) -> None:
    """海象目标记常量：``(k := "import_module")`` 后 ``getattr(importlib, k)`` 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                def load():
                    (k := "import_module")
                    return getattr(importlib, k)("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_getattr_member_const_for_flagged(tmp_path: Path) -> None:
    """for 目标记常量：``for k in ["import_module"]:`` 后 ``getattr(importlib, k)`` 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                def load():
                    for k in ["import_module"]:
                        return getattr(importlib, k)("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_getattr_member_const_with_flagged(tmp_path: Path) -> None:
    """with 目标记常量：``with "import_module" as k:`` 后 ``getattr(importlib, k)`` 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                def load():
                    with "import_module" as k:
                        return getattr(importlib, k)("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_getattr_attr_binding_const_member_flagged(tmp_path: Path) -> None:
    """``getattr(self, k)``（``k = "im"``，``self.im`` 已绑）报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.im = importlib.import_module
                    def load(self):
                        k = "im"
                        return getattr(self, k)("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_getattr_via_subscript_const_key_flagged(tmp_path: Path) -> None:
    """getattr 经下标绑定 + 键经常量：``d[k](...)``（``k = "g"``，``d["g"] = getattr``）报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                d = {}
                d["g"] = getattr
                def load():
                    k = "g"
                    return d[k](importlib, "import_module")("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_getattr_member_const_legal_layer_clean(tmp_path: Path) -> None:
    """常量成员名指向合法层：``getattr(importlib, k)("backend.ports.x")`` 0 条（旧门禁报站点）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                def load():
                    k = "import_module"
                    return getattr(importlib, k)("backend.ports.x")
                """,
        },
    )
    _clean(root)


def test_getattr_member_const_annassign_flagged(tmp_path: Path) -> None:
    """带注解赋值记常量：``k: str = "import_module"`` 后 ``getattr(importlib, k)`` 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                def load():
                    k: str = "import_module"
                    return getattr(importlib, k)("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_getattr_member_const_deleted_is_site(tmp_path: Path) -> None:
    """``del k`` 清除常量：之后 ``getattr(importlib, k)("...")`` 仍按成员名不可见报站点。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                def load():
                    k = "import_module"
                    del k
                    return getattr(importlib, k)("backend.integration.x")
                """,
        },
    )
    _one_site(root)


def test_getattr_member_const_chain_propagated_flagged(tmp_path: Path) -> None:
    """常量名字链传播：``j = k``（``k = "import_module"``）后 ``getattr(importlib, j)`` 报边违规（ADR-504 时不在口径内，ADR-507 已收口）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                def load():
                    k = "import_module"
                    j = k
                    return getattr(importlib, j)("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


# ── 下标键经常量 ────────────────────────────────────────────────────


def test_subscript_call_const_key_flagged(tmp_path: Path) -> None:
    """``d[k](...)``（``k = "im"``，``d["im"]`` 已绑）报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                d = {}
                d["im"] = importlib.import_module
                def load():
                    k = "im"
                    return d[k]("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_subscript_bind_const_key_flagged(tmp_path: Path) -> None:
    """``d[k] = importlib.import_module``（``k = "im"``）按 ``d["im"]`` 登记，之后 ``d["im"](...)`` 报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                d = {}
                def load():
                    k = "im"
                    d[k] = importlib.import_module
                    return d["im"]("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_subscript_module_alias_const_key_flagged(tmp_path: Path) -> None:
    """模块别名下标形 + 键经常量：``b[k](...)``（``b = builtins``，``k = "__import__"``）报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import builtins
                def load():
                    b = builtins
                    k = "__import__"
                    return b[k]("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_subscript_module_alias_importlib_const_key_flagged(tmp_path: Path) -> None:
    """模块别名下标形 + 键经常量：``il[k](...)``（``il = importlib``，``k = "import_module"``）报边违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                def load():
                    il = importlib
                    k = "import_module"
                    return il[k]("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_subscript_unbound_const_key_is_site(tmp_path: Path) -> None:
    """未绑定的下标形 + 键经常量：``d[k](...)``（``k = "import_module"``）→ 站点违规 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                def load():
                    k = "import_module"
                    return d[k]("backend.integration.x")
                """,
        },
    )
    _one_site(root)


def test_subscript_const_key_unresolvable_clean(tmp_path: Path) -> None:
    """下标键不可解析：``d[k](...)``（``k`` 是参数）0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                def load(k):
                    return d[k]("backend.integration.x")
                """,
        },
    )
    _clean(root)


def test_subscript_const_key_rebound_clean(tmp_path: Path) -> None:
    """``k`` 重绑为 ``"other"`` 后 ``d[k](...)`` 0 条（``d["im"]`` 的绑定不在 ``"other"`` 键下）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                d = {}
                d["im"] = importlib.import_module
                def load():
                    k = "im"
                    k = "other"
                    return d[k]("backend.integration.x")
                """,
        },
    )
    _clean(root)


def test_subscript_bind_const_key_rebound_non_string_clean(tmp_path: Path) -> None:
    """``k`` 重绑为非字符串后 ``d[k] = …`` 丢弃该基的下标绑定，``d["im"](...)`` 0 条。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                d = {}
                def load():
                    k = "im"
                    k = 5
                    d[k] = importlib.import_module
                    return d["im"]("backend.integration.x")
                """,
        },
    )
    _clean(root)


# ── 不在口径内 / 不管 ───────────────────────────────────────────────


def test_double_nested_getattr_const_flagged(tmp_path: Path) -> None:
    """双重嵌套 getattr 即时调用形已收口（ADR-505）：``getattr(self, k)(importlib, "import_module")(...)``
    （``k = "g"``，``self.g = getattr``）报边违规——ADR-504 时不在口径内（0 条），本轮改为边 1 条。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.g = getattr
                    def load(self):
                        k = "g"
                        return getattr(self, k)(importlib, "import_module")("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_double_nested_getattr_literal_flagged(tmp_path: Path) -> None:
    """对照：字面量双重嵌套 getattr 即时调用形 ``getattr(self, "g")(...)(...)`` 同样报边违规
    （ADR-505 收口 ADR-504 的已知局限；常量形与字面量形口径一致）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.g = getattr
                    def load(self):
                        return getattr(self, "g")(importlib, "import_module")("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_getattr_assignment_chain_flagged(tmp_path: Path) -> None:
    """回归：赋值链 ``g2 = getattr(self, "g")`` 后 ``g2(importlib, "import_module")(...)`` 报边违规
    （ADR-498 同款——即时调用形不在口径内，但经赋值的链式形态在口径内）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                class Loader:
                    def __init__(self):
                        self.g = getattr
                    def load(self):
                        g2 = getattr(self, "g")
                        return g2(importlib, "import_module")("backend.integration.x")
                """,
        },
    )
    _one_edge(root)


def test_dynamic_import_first_arg_const_propagated(tmp_path: Path) -> None:
    """动态导入首参（目标模块名）走常量传播：``im(mod)``（``mod = "backend.integration.x"``）
    按解析值走边规则（ADR-506 收口 ADR-504 的已知局限）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/a.py": """
                import importlib
                def load():
                    mod = "backend.integration.x"
                    return importlib.import_module(mod)
                """,
        },
    )
    _one_edge(root)


# ── 真实树 ──────────────────────────────────────────────────────────


def test_real_tree_has_no_violations() -> None:
    """真实树：字符串常量传播后仍零违规（全仓无此类动态导入调用点）。"""
    assert check_tree(_REPO_ROOT) == []


def test_real_tree_nonliteral_sites_equal_allowlist() -> None:
    """真实树非字面量站点集合与白名单键精确相等（ADR-494 同款断言，口径扩展后仍成立）。"""
    sites = list_dynamic_import_sites(_REPO_ROOT)
    nonliteral = {
        (rel, qualname) for rel, qualname, _lineno, literal in sites if not literal
    }
    assert nonliteral == set(DYNAMIC_IMPORT_ALLOWLIST)


# ── 运行时门禁：字符串常量传播形态不影响 find_spec 拦截 ────────────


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
    """子进程：装运行时门禁后导入含字符串常量传播动态导入的 synth 模块，返回进程结果。"""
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


def test_runtime_guard_blocks_const_getattr(tmp_path: Path) -> None:
    """子进程：``k = "import_module"`` 后 ``getattr(importlib, k)("synth.integration.secret")``
    照常被运行时门禁拦截（exit 3）。"""
    proc = _run_binding_guard_driver(
        tmp_path,
        "import importlib\n"
        "class Loader:\n"
        "    def load(self):\n"
        '        k = "import_module"\n'
        '        return getattr(importlib, k)("synth.integration.secret")\n'
        "Loader().load()\n",
    )
    assert proc.returncode == 3, proc.stdout + proc.stderr
    assert "BLOCKED" in proc.stdout
    assert "presentation -> integration" in proc.stdout


def test_runtime_guard_allows_const_getattr_allowed_layer(tmp_path: Path) -> None:
    """子进程：字符串常量传播指向允许层（同层 presentation）不被拦截（exit 0）。"""
    proc = _run_binding_guard_driver(
        tmp_path,
        "import importlib\n"
        "class Loader:\n"
        "    def load(self):\n"
        '        k = "import_module"\n'
        '        return getattr(importlib, k)("synth.presentation.b")\n'
        "Loader().load()\n",
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "IMPORT OK" in proc.stdout


# ── 脚本入口 ──────────────────────────────────────────────────────


def test_checker_cli_exit_codes_with_const_dirty_tree(tmp_path: Path) -> None:
    """脚本入口：真实树 exit 0；含字符串常量传播禁层动态导入的合成树 exit 1 且点名动态导入。"""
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
        {
            "presentation/adapters/a.py": """
                import importlib
                def load():
                    k = "import_module"
                    return getattr(importlib, k)("backend.integration.x")
                """,
        },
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
