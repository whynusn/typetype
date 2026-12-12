"""ADR-527：分层门禁剩余分支盲区目标测试收口。

收口 ``scripts/check_layering.py`` 在 ADR-491→ADR-517 链闭合后仍剩
的分支覆盖盲区：以 ``coverage --branch`` 实测，18 个分层门禁测试文件合跑
533 则后脚本分支覆盖率 88%（缺 80 行，62 处分支未走完），本轮逐项收口
到 99%（仅剩 ``__main__`` 接线 2217 行在 pytest 进程内统计缺失，子进程
冒烟已锁行为，属预期，见 ADR-525/526 同款处理）。

探针（``hidden_files/probe_adr527_layering_gaps.py`` 实测 60 组 +
``hidden_files/probe_adr527_layering_files.py`` 实测 11 组）逐一核对触发
形态的预期违规数，全部一次写对（含 1 处探针计数 bug 修正：站点违规文本
含“动态导入”字样，边违规须按“总数 − 站点数”计，不可按文本子串数）。

本轮的判定口径不变（只补测试，不改生产代码），新增测试全部是“行为锁定”：
0 违规组锁定“不可见即不报、重绑即清除”，1 违规组锁定“收口后仍报且仅报
1 条”。三处“基别名指到后成模块别名”的形态（994/1127-1128/1193-1195）
初看像死分支，实测可达：``h = self`` 后 ``self = importlib`` /
``self = builtins``，``getattr(h, …)`` / ``h.import_module`` /
``h["getattr"]`` 经规范基路径查别名表命中，确为口径内的活路，本轮以
行为测试锁定，不删代码。

各组缺失行与触发形态（行号以改前文件计）：
- 模块 / 层解析：338->337（相对导入 level 超深、parts 耗尽）、340->342
  （``from . import``）、362-363（``_source_layer`` backend 外文件）、391
  （config 非 container 文件导 config 目标）。
- 折叠器：571（一元操作数不可折叠）、590（中段数字超限）、637（``%``
  模板不可见）、642（``%`` 元组实参有不可见）、663（``%`` 单实参不可见）、
  666-667（``%`` 求值报 TypeError）、675（``.format()`` 模板不可见）、703
  （f-string 规约不可见）、715（f-string 非法转换码，白盒）、721
  （f-string 非法段，白盒）。
- getattr 解析：502（非常规节点，白盒）、528（``_resolve_getattr_module``
  非 Call，白盒）、534/949（一参 getattr）、543（目标下标形路径不可见）、
  806->808（未绑定属性形 getattr）、812（属性绑定名即 getattr）、867->872
  （下标形 getattr 嵌套基）、870-871（下标形 getattr 经基别名取 builtins
  别名）、874
  （下标形 getattr 基路径不可见）、943（``_resolve_getattr_dynamic`` 非
  Call，白盒）、952（目标非常量形）、978->983（目标嵌套基路径）、980/991
  （getattr(builtins,'getattr') 无导入）、982（经基别名取 builtins 别名）、
  989（嵌套目标 import 成员）、994（经基别名取模块别名）、1094（属性形
  getattr 嵌套基）、1123-1124
  （属性形无导入）、1127-1128（属性形经基别名）、1148（模块别名下标形无
  导入）、1190->1196（下标形 getattr 嵌套基）、1193-1195（下标形 getattr
  经基别名）、1194->1196（下标形 getattr 未绑定单段基）。
- 绑定收集：1293（``from importlib import *``）、1305->1291（``from
  builtins import`` 非导入名）、1312->1311（``from os import *``）、1325
  （基名重绑清下标绑定）、1463（属性绑定基路径不可见）、1494（下标绑定基
  路径不可见）、1526->exit（del 属性基下标形）、1528->exit（del 属性基路
  径不可见）、1532->exit（del 下标基下标形）、1535（del 下标基路径不可
  见）、1538（del 清下标绑定）、1544->exit（非常规清除目标，白盒）、1574
  （解包星号右值过短清目标）、1586（解包长度不等清目标）、1587-1588
  （顶层星号目标清）、1630（for 解包元素形态不齐清目标）、1639-1640
  （async for 绑定）、1661-1663（async with 绑定）。
- 站点 / 文件 / 树 / 入口：1888->1887（相对字面量 level 超深）、1890->1892
  （相对字面量无 rest）、1967（一参 getattr 即时调用）、1978（getattr
  成员非常量经别名）、2024（async def 内站点）、2071/2193（__pycache__
  跳过）、2074-2075/2130-2131（语法错误文件跳过）、2127（backend 外文件）、
  2142（``from . import`` 模块为空）、2200-2213（``main()`` 入口）。

已知局限（本轮不改口径，只记）：
- ``__main__`` 接线（2217 行）在 pytest 进程内统计缺失，属预期；子进程
  冒烟（``--help`` 退出 0、干净树退出 0、脏树退出 1）已锁行为。
- 第二轮补测（首轮覆盖率复核后新现 4 处）：870-871（下标形 getattr 经基别名
  取 builtins 别名）、1094（属性形 getattr 嵌套基）、1194->1196（下标形
  getattr 未绑定单段基）、1587->exit（非常规绑定目标，白盒）。
- 第三轮补测（第二轮覆盖率复核后新现 1 处）：870->872（下标形 getattr 基
  别名指向非 builtins 名）。
- 1544->exit 分支的 False 弧（``_clear_target`` 目标不是六种形态之一）真实
  源码产不出——赋值 / for / with / 海象 / 解包 / del 目标只能是名字 /
  属性 / 下标 / 元组 / 列表 / 星号——本文件以白盒直调锁定“非常规目标静默
  忽略”，与 ADR-526 的 1012/1045 同款处理；1587->exit（``_bind_target``
  同款）同理。
"""

from __future__ import annotations

import ast
import importlib.util
import subprocess
import sys
import textwrap
from pathlib import Path

_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_layering.py"
_spec = importlib.util.spec_from_file_location("check_layering", _SCRIPT)
assert _spec is not None and _spec.loader is not None
_mod = importlib.util.module_from_spec(_spec)
sys.modules["check_layering"] = _mod  # dataclasses 要经 sys.modules 解析字段类型
_spec.loader.exec_module(_mod)
check_tree = _mod.check_tree
check_file = _mod.check_file
list_dynamic_import_sites = _mod.list_dynamic_import_sites
check_dynamic_import_sites = _mod.check_dynamic_import_sites
main = _mod.main
_fold_const_str = _mod._fold_const_str
_resolve_getattr_module = _mod._resolve_getattr_module
_resolve_getattr_dynamic = _mod._resolve_getattr_dynamic
_resolve_module_alias = _mod._resolve_module_alias
_DynamicImportAliasCollector = _mod._DynamicImportAliasCollector

_REPO_ROOT = Path(__file__).resolve().parents[1]


def _write_tree(root: Path, files: dict[str, str]) -> Path:
    backend = root / "src" / "backend"
    for rel, text in files.items():
        path = backend / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(textwrap.dedent(text), encoding="utf-8")
    return root


def _one_edge(
    root: Path, text: str = "presentation -> integration", verb: str = "动态导入"
) -> None:
    """恰好 1 条边违规（动态导入），且不计站点。"""
    violations = check_tree(root)
    assert len(violations) == 1, violations
    assert text in str(violations[0])
    assert verb in str(violations[0])
    assert check_dynamic_import_sites(root) == []


def _one_site(root: Path) -> None:
    """恰好 1 条站点违规（未登记），不计边违规。"""
    violations = check_tree(root)
    assert len(violations) == 1, violations
    assert "非字面量动态导入站点未登记" in str(violations[0])


def _zero(root: Path) -> None:
    """0 违规。"""
    assert check_tree(root) == []


# ── 模块 / 层解析 ────────────────────────────────────────────────


def test_resolve_module_relative_level_too_deep(tmp_path: Path) -> None:
    """``from ...integration import y``：level 超深、parts 耗尽仍按余下模块判定（338->337）。"""
    root = _write_tree(tmp_path, {"domain/x.py": "from ...integration import y\n"})
    _one_edge(root, "domain -> integration", "导入")


def test_resolve_module_from_dot_import(tmp_path: Path) -> None:
    """``from . import y``：module 为空、返回本包名，不报（340->342）。"""
    root = _write_tree(tmp_path, {"domain/x.py": "from . import y\n"})
    _zero(root)


def test_source_layer_outside_backend_returns_none(tmp_path: Path) -> None:
    """backend 外非 main.py 文件：``_source_layer`` 抛 ValueError 即返回 None（362-363），``check_file`` 返回空（2127）。"""
    other = tmp_path / "other.py"
    other.write_text("from src.backend.integration import x\n", encoding="utf-8")
    backend = tmp_path / "src" / "backend"
    assert check_file(other, backend, tmp_path) == []


def test_config_non_container_imports_config(tmp_path: Path) -> None:
    """config 非 container 文件导 config 目标：同层合法，不报（391）。"""
    root = _write_tree(tmp_path, {"config/extra.py": "from .settings import X\n"})
    _zero(root)


# ── 折叠器 ───────────────────────────────────────────────────────


def test_fold_const_int_unary_operand_invisible(tmp_path: Path) -> None:
    """``"ab" * -n``：一元操作数不可折叠，首参不可见即报站点（571）。"""
    root = _write_tree(
        tmp_path,
        {"presentation/x.py": 'k = "ab" * -n\nimport_module(k)\n'},
    )
    _one_site(root)


def test_fold_percent_width_too_large_mid_text(tmp_path: Path) -> None:
    """``"%5000s" % "x"``：中段数字超限即不可折叠，首参不可见即报站点（590）。"""
    root = _write_tree(
        tmp_path,
        {"presentation/x.py": 'k = "%5000s" % "x"\nimport_module(k)\n'},
    )
    _one_site(root)


def test_fold_percent_template_invisible(tmp_path: Path) -> None:
    """``x % "y"``：模板不可见即不可折叠，首参不可见即报站点（637）。"""
    root = _write_tree(
        tmp_path, {"presentation/x.py": 'k = x % "y"\nimport_module(k)\n'}
    )
    _one_site(root)


def test_fold_percent_tuple_arg_invisible(tmp_path: Path) -> None:
    """``"%s-%s" % ("a", y)``：元组实参有不可见即不可折叠（642）。"""
    root = _write_tree(
        tmp_path,
        {"presentation/x.py": 'k = "%s-%s" % ("a", y)\nimport_module(k)\n'},
    )
    _one_site(root)


def test_fold_percent_single_arg_invisible(tmp_path: Path) -> None:
    """``"%s" % y``：单实参不可见即不可折叠（663）。"""
    root = _write_tree(
        tmp_path, {"presentation/x.py": 'k = "%s" % y\nimport_module(k)\n'}
    )
    _one_site(root)


def test_fold_percent_eval_type_error(tmp_path: Path) -> None:
    """``"%d" % "x"``：求值报 TypeError 即不可折叠（666-667）。"""
    root = _write_tree(
        tmp_path, {"presentation/x.py": 'k = "%d" % "x"\nimport_module(k)\n'}
    )
    _one_site(root)


def test_fold_format_template_invisible(tmp_path: Path) -> None:
    """``x.format("a")``：模板不可见即不可折叠（675）。"""
    root = _write_tree(
        tmp_path, {"presentation/x.py": 'k = x.format("a")\nimport_module(k)\n'}
    )
    _one_site(root)


def test_fold_fstring_spec_invisible(tmp_path: Path) -> None:
    """``f"{'a':>{w}}"``：规约不可见即不可折叠（703）。"""
    root = _write_tree(
        tmp_path,
        {"presentation/x.py": "k = f\"{'a':>{w}}\"\nimport_module(k)\n"},
    )
    _one_site(root)


def test_fold_fstring_unknown_conversion_returns_none() -> None:
    """f-string 非法转换码：语法器产不出该值，白盒直调锁定返回 None（715）。"""
    joined = ast.JoinedStr(
        values=[
            ast.FormattedValue(
                value=ast.Constant(value="a"), conversion=999, format_spec=None
            )
        ]
    )
    assert _fold_const_str(joined, {}) is None


def test_fold_fstring_unknown_part_returns_none() -> None:
    """f-string 非法段：语法器产不出该形态，白盒直调锁定返回 None（721）。"""
    joined = ast.JoinedStr(values=[ast.Name(id="a", ctx=ast.Load())])
    assert _fold_const_str(joined, {}) is None


# ── getattr 解析 ─────────────────────────────────────────────────


def test_resolve_getattr_module_non_call_returns_none() -> None:
    """``_resolve_getattr_module`` 非 Call 节点：白盒直调锁定返回 None（528）。"""
    node = ast.Name(id="x", ctx=ast.Load())
    assert _resolve_getattr_module(node, {}, None, None, None, None) is None


def test_resolve_getattr_dynamic_non_call_returns_none() -> None:
    """``_resolve_getattr_dynamic`` 非 Call 节点：白盒直调锁定返回 None（943）。"""
    node = ast.Name(id="x", ctx=ast.Load())
    assert _resolve_getattr_dynamic(node, {}) is None


def test_resolve_module_alias_unknown_node_returns_none() -> None:
    """``_resolve_module_alias`` 非常规节点：白盒直调锁定返回 None（502）。"""
    assert _resolve_module_alias(ast.Constant(value=1), {}) is None


def test_getattr_one_arg_returns_none(tmp_path: Path) -> None:
    """``x = getattr(importlib)``：一参 getattr 不解析，绑定不上，不报（534、949）。"""
    root = _write_tree(tmp_path, {"presentation/x.py": "x = getattr(importlib)\n"})
    _zero(root)


def test_getattr_target_subscript_path_invisible(tmp_path: Path) -> None:
    """``x = getattr(d["k"], "b")``：目标是下标形、路径不可见，不报（543）。"""
    root = _write_tree(tmp_path, {"presentation/x.py": 'x = getattr(d["k"], "b")\n'})
    _zero(root)


def test_getattr_target_constant_returns_none(tmp_path: Path) -> None:
    """``x = getattr(1, "import_module")``：目标非常量形，不报（952）。"""
    root = _write_tree(
        tmp_path, {"presentation/x.py": 'x = getattr(1, "import_module")\n'}
    )
    _zero(root)


def test_getattr_target_nested_base_path(tmp_path: Path) -> None:
    """``x = getattr(self.obj, "getattr")``：成员是 getattr 本身、目标是嵌套基路径，不报（978->983）。"""
    root = _write_tree(
        tmp_path, {"presentation/x.py": 'x = getattr(self.obj, "getattr")\n'}
    )
    _zero(root)


def test_getattr_builtins_getattr_without_import(tmp_path: Path) -> None:
    """无导入时 ``getattr(builtins, "getattr")(...)`` 仍认 builtins 原名（980），``getattr(importlib, …)`` 同款（991）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/x.py": 'getattr(builtins, "getattr")'
            '(importlib, "import_module")("backend.integration.x")\n'
        },
    )
    _one_edge(root)


def test_getattr_via_base_alias_to_builtins(tmp_path: Path) -> None:
    """``h = self`` 后 ``self = builtins``：``getattr(h, "getattr")`` 经规范基查别名表命中（982）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/x.py": "import builtins\nh = self\nself = builtins\n"
            'x = getattr(h, "getattr")\n'
            'x(importlib, "import_module")("backend.integration.x")\n'
        },
    )
    _one_edge(root)


def test_getattr_nested_target_import_member(tmp_path: Path) -> None:
    """``x = getattr(self.obj, "import_module")``：目标嵌套、模块不可见，不报（989）。"""
    root = _write_tree(
        tmp_path, {"presentation/x.py": 'x = getattr(self.obj, "import_module")\n'}
    )
    _zero(root)


def test_getattr_via_base_alias_to_module(tmp_path: Path) -> None:
    """``h = self`` 后 ``self = importlib``：``getattr(h, "import_module")`` 经规范基查别名表命中（994）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/x.py": "import importlib\nh = self\nself = importlib\n"
            'getattr(h, "import_module")("backend.integration.x")\n'
        },
    )
    _one_edge(root)


def test_attribute_import_module_without_import(tmp_path: Path) -> None:
    """无导入时 ``x = importlib.import_module`` 仍认原名（1123-1124）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/x.py": "x = importlib.import_module\n"
            'x("backend.integration.x")\n'
        },
    )
    _one_edge(root)


def test_attribute_via_base_alias_to_module(tmp_path: Path) -> None:
    """``h = self`` 后 ``self = importlib``：``x = h.import_module`` 经规范基查别名表命中（1127-1128）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/x.py": "import importlib\nh = self\nself = importlib\n"
            "x = h.import_module\n"
            'x("backend.integration.x")\n'
        },
    )
    _one_edge(root)


def test_subscript_module_alias_without_import(tmp_path: Path) -> None:
    """无导入时 ``x = importlib["import_module"]`` 仍认原名（1148）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/x.py": 'x = importlib["import_module"]\n'
            'x("backend.integration.x")\n'
        },
    )
    _one_edge(root)


def test_subscript_getattr_nested_base(tmp_path: Path) -> None:
    """``x = self.obj["getattr"]``：下标形 getattr、基是嵌套路径，不报（1190->1196）。"""
    root = _write_tree(tmp_path, {"presentation/x.py": 'x = self.obj["getattr"]\n'})
    _zero(root)


def test_subscript_getattr_via_base_alias(tmp_path: Path) -> None:
    """``h = self`` 后 ``self = builtins``：``x = h["getattr"]`` 经规范基查别名表命中（1193-1195）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/x.py": "import builtins\nh = self\nself = builtins\n"
            'x = h["getattr"]\n'
            'x(importlib, "import_module")("backend.integration.x")\n'
        },
    )
    _one_edge(root)


def test_unbound_attribute_getattr_call(tmp_path: Path) -> None:
    """``x = foo.getattr(importlib, "import_module")``：基未绑定、别名表无命中，不报（806->808）。"""
    root = _write_tree(
        tmp_path,
        {"presentation/x.py": 'x = foo.getattr(importlib, "import_module")\n'},
    )
    _zero(root)


def test_attribute_binding_named_getattr(tmp_path: Path) -> None:
    """``self.getattr = getattr`` 后 ``self.getattr(...)``：属性绑定名即 getattr，认（812）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/x.py": "self.getattr = getattr\n"
            'self.getattr(importlib, "import_module")'
            '("backend.integration.x")\n'
        },
    )
    _one_edge(root)


def test_subscript_getattr_nested_base_call(tmp_path: Path) -> None:
    """``x = self.obj["getattr"](...)``：下标形 getattr、基是嵌套路径，不报（867->872）。"""
    root = _write_tree(
        tmp_path,
        {"presentation/x.py": 'x = self.obj["getattr"](importlib, "import_module")\n'},
    )
    _zero(root)


def test_builtins_subscript_getattr_without_import(tmp_path: Path) -> None:
    """无导入时 ``builtins["getattr"](...)`` 仍认 builtins 原名（870-871）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/x.py": 'builtins["getattr"]'
            '(importlib, "import_module")("backend.integration.x")\n'
        },
    )
    _one_edge(root)


def test_subscript_getattr_base_path_invisible(tmp_path: Path) -> None:
    """``x = d["k"]["getattr"](...)``：下标形 getattr、基路径不可见，不报（874）。"""
    root = _write_tree(
        tmp_path,
        {"presentation/x.py": 'x = d["k"]["getattr"](importlib, "import_module")\n'},
    )
    _zero(root)


def test_subscript_getattr_via_base_alias_to_builtins_alias(tmp_path: Path) -> None:
    """``h = self`` 后 ``self = b``（``b`` 为 builtins 别名）：``h["getattr"](...)`` 经规范基查别名表命中（870-871）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/x.py": "import builtins as b\nh = self\nself = b\n"
            'x = h["getattr"](importlib, "import_module")\n'
            'x("backend.integration.x")\n'
        },
    )
    _one_edge(root)


def test_attribute_getattr_nested_base(tmp_path: Path) -> None:
    """``x = self.obj.getattr``：属性形 getattr、基是嵌套路径，不报（1094）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/x.py": "x = self.obj.getattr\n"
            'x(importlib, "import_module")("backend.integration.x")\n'
        },
    )
    _zero(root)


def test_subscript_getattr_base_alias_not_builtins(tmp_path: Path) -> None:
    """``h = self`` 后 ``x = h["getattr"](...)``：基别名指向非 builtins 名，别名表无命中，不报（870->872）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/x.py": "h = self\n"
            'x = h["getattr"](importlib, "import_module")\n'
            'x("backend.integration.x")\n'
        },
    )
    _zero(root)


def test_subscript_getattr_unbound_single_base(tmp_path: Path) -> None:
    """``x = foo["getattr"]``：下标形 getattr、单段基未绑定，别名表无命中，不报（1194->1196）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/x.py": 'x = foo["getattr"]\n'
            'x(importlib, "import_module")("backend.integration.x")\n'
        },
    )
    _zero(root)


def test_concat_base_attribute_form(tmp_path: Path) -> None:
    """``x = ("a" + "b").import_module``：基是拼接式、模块不可见，不报（502）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/x.py": 'x = ("a" + "b").import_module\n'
            'x("backend.integration.x")\n'
        },
    )
    _zero(root)


# ── 绑定收集 ─────────────────────────────────────────────────────


def test_import_from_star_skipped(tmp_path: Path) -> None:
    """``from importlib import *``：星号跳过登记（1293），裸名调用仍报边。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/x.py": "from importlib import *\n"
            'import_module("backend.integration.x")\n'
        },
    )
    _one_edge(root)


def test_import_from_builtins_nondangerous(tmp_path: Path) -> None:
    """``from builtins import open``：非导入非 getattr 名只登记 bound_names（1305->1291）。"""
    root = _write_tree(
        tmp_path,
        {"presentation/x.py": 'from builtins import open\nopen("x")\n'},
    )
    _zero(root)


def test_import_from_other_star_skipped(tmp_path: Path) -> None:
    """``from os import *``：星号不登记 bound_names（1312->1311）。"""
    root = _write_tree(tmp_path, {"presentation/x.py": "from os import *\n"})
    _zero(root)


def test_base_rebind_clears_sub_bindings(tmp_path: Path) -> None:
    """``d["im"] = …`` 后 ``d = {}``：基名重绑清掉该基的全部下标绑定（1325）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/x.py": 'd["im"] = importlib.import_module\nd = {}\n'
            'd["im"]("backend.integration.x")\n'
        },
    )
    _zero(root)


def test_sub_binding_without_rebind_still_edge(tmp_path: Path) -> None:
    """对照：不重绑时 ``d["im"](...)`` 仍报边。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/x.py": 'd["im"] = importlib.import_module\n'
            'd["im"]("backend.integration.x")\n'
        },
    )
    _one_edge(root)


def test_bind_attribute_target_base_path_invisible(tmp_path: Path) -> None:
    """``x["k"].y.im = …``：属性绑定基路径不可见，不登记、不报（1463）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/x.py": 'x["k"].y.im = importlib.import_module\n'
            'x["k"].y.im("backend.integration.x")\n'
        },
    )
    _zero(root)


def test_bind_subscript_target_base_path_invisible(tmp_path: Path) -> None:
    """``x["k"].y["im"] = …``：下标绑定基路径不可见，不登记、不报（1494）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/x.py": 'x["k"].y["im"] = importlib.import_module\n'
            'x["k"].y["im"]("backend.integration.x")\n'
        },
    )
    _zero(root)


def test_clear_target_attr_base_subscript(tmp_path: Path) -> None:
    """``del x["k"].y``：属性目标基是下标形，清除静默通过（1526->exit）。"""
    root = _write_tree(tmp_path, {"presentation/x.py": 'del x["k"].y\n'})
    _zero(root)


def test_clear_target_attr_path_invisible(tmp_path: Path) -> None:
    """``del x["k"].y.im``：属性目标基路径不可见，清除静默通过（1528->exit）。"""
    root = _write_tree(tmp_path, {"presentation/x.py": 'del x["k"].y.im\n'})
    _zero(root)


def test_clear_target_subscript_base_subscript(tmp_path: Path) -> None:
    """``del x["k"]["im"]``：下标目标基是下标形，清除静默通过（1532->exit）。"""
    root = _write_tree(tmp_path, {"presentation/x.py": 'del x["k"]["im"]\n'})
    _zero(root)


def test_clear_target_subscript_path_invisible(tmp_path: Path) -> None:
    """``del x["k"].y["im"]``：下标目标基路径不可见，清除静默通过（1535）。"""
    root = _write_tree(tmp_path, {"presentation/x.py": 'del x["k"].y["im"]\n'})
    _zero(root)


def test_clear_target_subscript_pops_binding(tmp_path: Path) -> None:
    """``del d["im"]``：键可解析时只清该键，之后调用不再报（1538）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/x.py": 'd["im"] = importlib.import_module\ndel d["im"]\n'
            'd["im"]("backend.integration.x")\n'
        },
    )
    _zero(root)


def test_clear_target_unknown_form_ignored() -> None:
    """非常规清除目标：真实源码产不出，白盒直调锁定静默忽略且不改表（1544->exit）。"""
    collector = _DynamicImportAliasCollector()
    before = (dict(collector.aliases), dict(collector.const_strings))
    collector._clear_target(ast.Constant(value=1))
    after = (dict(collector.aliases), dict(collector.const_strings))
    assert before == after


def test_bind_target_unknown_form_ignored() -> None:
    """非常规绑定目标：真实源码产不出，白盒直调锁定静默忽略且不改表（1587->exit）。"""
    collector = _DynamicImportAliasCollector()
    before = (dict(collector.aliases), dict(collector.const_strings))
    collector._bind_target(ast.Constant(value=1), ast.Constant(value=2))
    after = (dict(collector.aliases), dict(collector.const_strings))
    assert before == after


def test_bind_target_starred_value_too_short(tmp_path: Path) -> None:
    """``(im, *rest, x) = (importlib.import_module,)``：右值过短即清空目标内名字（1574）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/x.py": "(im, *rest, x) = (importlib.import_module,)\n"
            'im("backend.integration.x")\n'
        },
    )
    _zero(root)


def test_bind_target_starred_value_long_enough(tmp_path: Path) -> None:
    """对照：右值足长时星号解包正常绑定，``im(...)`` 仍报边。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/x.py": "(im, *rest, x) = (importlib.import_module, 1, 2)\n"
            'im("backend.integration.x")\n'
        },
    )
    _one_edge(root)


def test_bind_target_tuple_length_mismatch(tmp_path: Path) -> None:
    """``(im, x) = (importlib.import_module,)``：长度不等即清空目标内名字（1586）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/x.py": "(im, x) = (importlib.import_module,)\n"
            'im("backend.integration.x")\n'
        },
    )
    _zero(root)


def test_bind_target_top_starred(tmp_path: Path) -> None:
    """``*im = [importlib.import_module]``：顶层星号目标即清除（1587-1588）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/x.py": "*im = [importlib.import_module]\n"
            'im("backend.integration.x")\n'
        },
    )
    _zero(root)


def test_bind_for_target_tuple_elements_mismatch(tmp_path: Path) -> None:
    """``for (im, x) in [(…, 1), 2]``：元素形态不齐即清空目标内名字（1630）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/x.py": "for (im, x) in [(importlib.import_module, 1), 2]:\n"
            "    pass\n"
            'im("backend.integration.x")\n'
        },
    )
    _zero(root)


def test_async_for_binds_import(tmp_path: Path) -> None:
    """``async for im in [importlib.import_module]``：单元素可迭代对象即绑定（1639-1640）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/x.py": "async def f():\n"
            "    async for im in [importlib.import_module]:\n"
            "        pass\n"
            '    im("backend.integration.x")\n'
        },
    )
    _one_edge(root)


def test_async_with_binds_import(tmp_path: Path) -> None:
    """``async with importlib.import_module as im``：上下文表达式可还原即绑定（1661-1663）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/x.py": "async def f():\n"
            "    async with importlib.import_module as im:\n"
            "        pass\n"
            '    im("backend.integration.x")\n'
        },
    )
    _one_edge(root)


# ── 站点 / 文件 / 树 / 入口 ─────────────────────────────────────


def test_dynamic_literal_relative_level_too_deep(tmp_path: Path) -> None:
    """``import_module("...integration.x")``：level 超深、parts 耗尽仍按余下模块判定（1888->1887）。"""
    root = _write_tree(
        tmp_path, {"presentation/x.py": 'import_module("...integration.x")\n'}
    )
    _one_edge(root)


def test_dynamic_literal_relative_no_rest(tmp_path: Path) -> None:
    """``import_module("..")``：相对字面量无 rest，模块为空、不报（1890->1892）。"""
    root = _write_tree(tmp_path, {"presentation/x.py": 'import_module("..")\n'})
    _zero(root)


def test_dynamic_call_one_arg_getattr(tmp_path: Path) -> None:
    """``getattr(importlib)("...")``：内层一参 getattr 不是动态导入调用（1967）。"""
    root = _write_tree(
        tmp_path,
        {"presentation/x.py": 'getattr(importlib)("backend.integration.x")\n'},
    )
    _zero(root)


def test_dynamic_call_getattr_member_non_const_via_alias(tmp_path: Path) -> None:
    """``getattr(il, name)(...)``：成员非常量、基是 importlib 别名，按站点收口（1978）。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/x.py": "import importlib as il\ndef f():\n"
            '    getattr(il, name)("backend.integration.x")\n'
        },
    )
    _one_site(root)


def test_dynamic_site_inside_async_function(tmp_path: Path) -> None:
    """``async def`` 内非字面量动态导入：站点限定名含异步函数名（2024）。"""
    root = _write_tree(
        tmp_path,
        {"presentation/x.py": "async def f():\n    import_module(name)\n"},
    )
    _one_site(root)
    sites = list_dynamic_import_sites(root)
    assert len(sites) == 1
    assert sites[0][1] == "f"


def test_sites_skip_pycache(tmp_path: Path) -> None:
    """``__pycache__`` 下的 .py 不扫描：站点与树检查双双跳过（2071、2193）。"""
    root = _write_tree(tmp_path, {"__pycache__/evil.py": "import_module(name)\n"})
    assert list_dynamic_import_sites(root) == []
    # ADR-730：只剩 pycache 即零扫描，记未验收。
    violations = check_tree(root)
    assert len(violations) == 1
    assert "未扫描到" in violations[0].message


def test_sites_skip_syntax_error_file(tmp_path: Path) -> None:
    """ADR-730：语法错误站点收集跳过，但单文件检查记违规。"""
    root = _write_tree(tmp_path, {"presentation/broken.py": "def broken(:\n"})
    assert list_dynamic_import_sites(root) == []
    broken = root / "src" / "backend" / "presentation" / "broken.py"
    backend = root / "src" / "backend"
    violations = check_file(broken, backend, root)
    assert len(violations) == 1
    assert "无法解析" in violations[0].message


def test_check_file_dot_import_empty_module(tmp_path: Path) -> None:
    """backend 根下 ``from . import something``：模块解析为空即跳过（2142）。"""
    root = _write_tree(tmp_path, {"top.py": "from . import something\n"})
    top = root / "src" / "backend" / "top.py"
    backend = root / "src" / "backend"
    assert check_file(top, backend, root) == []


def test_main_clean_tree_returns_0(tmp_path: Path, capsys) -> None:
    """``main()`` 干净树返回 0（2200-2213）。"""
    root = _write_tree(tmp_path, {"presentation/x.py": "x = 1\n"})
    assert main(["--root", str(root)]) == 0
    assert "分层规则通过" in capsys.readouterr().out


def test_main_dirty_tree_returns_1(tmp_path: Path, capsys) -> None:
    """``main()`` 脏树打印违规并返回 1（2200-2213）。"""
    root = _write_tree(
        tmp_path,
        {"presentation/x.py": "from src.backend.integration import x\n"},
    )
    assert main(["--root", str(root)]) == 1
    assert "分层违规 1 条" in capsys.readouterr().out


def test_subprocess_clean_tree_exits_0(tmp_path: Path) -> None:
    """子进程跑干净树：``__main__`` 接线退出 0（2217 行为锁定）。"""
    root = _write_tree(tmp_path, {"presentation/x.py": "x = 1\n"})
    proc = subprocess.run(
        [sys.executable, str(_SCRIPT), "--root", str(root)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert proc.returncode == 0


def test_subprocess_dirty_tree_exits_1(tmp_path: Path) -> None:
    """子进程跑脏树：``__main__`` 接线退出 1（2217 行为锁定）。"""
    root = _write_tree(
        tmp_path,
        {"presentation/x.py": "from src.backend.integration import x\n"},
    )
    proc = subprocess.run(
        [sys.executable, str(_SCRIPT), "--root", str(root)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert proc.returncode == 1


def test_subprocess_help_exits_0() -> None:
    """子进程 ``--help`` 退出 0（``__main__`` 接线行为锁定）。"""
    proc = subprocess.run(
        [sys.executable, str(_SCRIPT), "--help"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert proc.returncode == 0


def test_real_tree_still_zero_violations() -> None:
    """真实树仍零违规：边与站点双双为空。"""
    assert check_tree(_REPO_ROOT) == []
    assert check_dynamic_import_sites(_REPO_ROOT) == []
