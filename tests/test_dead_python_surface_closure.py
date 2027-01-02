"""ADR-646：Python 死面收口——私有死函数/假参数/写-only 属性删除、盘点锁死。

ADR-640–645 锁死了桥接/适配器/模型/worker/监听/QML 六面；
Python 私有面此前没有盘点。本轮全仓盘点发现：
6 个只有测试在调、生产无调用方的私有函数（bridge 三个分片 helper、
char_stats 的 _cjk_run_segments/_is_cjk、registry_adapter 的兼容
shim _set_refreshing_authority）、ScriptSandbox 一个从不生效的
allowed_modules 假参数（连带一份与 runner 重复的 ALLOWED_MODULES
常量）、2 个写-only 私有属性（_domain、_pending_restore_key），
以及 2 个无人引用的 SDK 取值集常量（TRUST_VERDICTS /
SIGNATURE_STATUSES，改为 __post_init__ 真校验而非删除）。
删除/接线后以本文件锁死四条盘点。
"""

import ast
import collections
import re
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
# 生产面 = src/tools/scripts + 根目录入口 main.py。ADR-646 初版漏了
# main.py，把已在 bootstrap 装配的 WaylandClipboardReader 误判为未装配
# （ADR-647 修正）：入口文件是装配根，只扫包内目录必然误判入口独占
# 引用的类/工厂为死面。
PROD_FILES = [
    p for d in ("src", "tools", "scripts") for p in (PROJECT_ROOT / d).rglob("*.py")
] + [PROJECT_ROOT / "main.py"]
TEXTS = {p: p.read_text(encoding="utf-8", errors="ignore") for p in PROD_FILES}
TOKENS: collections.Counter[str] = collections.Counter()
for text in TEXTS.values():
    TOKENS.update(re.findall(r"[A-Za-z_]\w*", text))

# 生产无引用、明确保留的类（登记理由，防例外名单掩盖真死面）：
# NoopCharStatsRepository 文件头已标注 test-only 占位实现。
# WaylandClipboardReader 已在 main.py bootstrap 装配（ADR-647 核实，
# 装配链由 test_wayland_clipboard_reader_is_wired_in_bootstrap 锁死），
# 不在例外名单。
UNWIRED_CLASSES = {"NoopCharStatsRepository"}

# 写-only 私有属性的保留例外（赋值即目的，读不在生产代码里）：
# _active_worker 保活 worker 防 GC（local_article/trainer 两适配器）；
# _sandbox_gate 把 gate 挂在 client 实例上供测试/内省核对。
# getattr(obj, "_x", ...) 字符串形读取（ADR-722 防毒化驻留的
# 读法，如 _segment_no/_session_slice_size）由盘点直接计为读，
# 不进例外名单。
WRITE_ONLY_ATTRS = {
    "_active_worker",
    "_sandbox_gate",
}


def _module_trees() -> list[tuple[Path, ast.Module]]:
    return [(p, ast.parse(TEXTS[p])) for p in PROD_FILES]


def test_every_private_function_has_a_production_caller() -> None:
    declared = []
    for path, tree in _module_trees():
        for node in ast.walk(tree):
            if (
                isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                and node.name.startswith("_")
                and not node.name.startswith("__")
            ):
                declared.append((path, node.name))
    assert len(declared) > 300, "私有函数盘点为空，盘点口径已失效"
    orphans = [
        f"{path.relative_to(PROJECT_ROOT)}:{name}"
        for path, name in declared
        if TOKENS[name] <= 1  # 只剩 def 本身，生产无调用方
    ]
    assert orphans == [], f"生产无调用方的私有函数：{orphans}"


def test_every_module_constant_has_a_production_reader() -> None:
    declared = []
    for path, tree in _module_trees():
        for node in tree.body:
            targets: list[ast.expr] = []
            if isinstance(node, ast.Assign):
                targets = list(node.targets)
            elif isinstance(node, ast.AnnAssign):
                targets = [node.target]
            for target in targets:
                if isinstance(target, ast.Name) and re.fullmatch(
                    r"[A-Z][A-Z0-9_]{2,}", target.id
                ):
                    declared.append((path, target.id))
    assert len(declared) > 100, "模块常量盘点为空，盘点口径已失效"
    orphans = [
        f"{path.relative_to(PROJECT_ROOT)}:{name}"
        for path, name in declared
        if TOKENS[name] <= 1
    ]
    assert orphans == [], f"生产无读取方的模块常量：{orphans}"


def test_every_class_is_wired_or_registered_unwired() -> None:
    declared = []
    for path, tree in _module_trees():
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                declared.append((path, node.name))
    assert len(declared) > 100, "类盘点为空，盘点口径已失效"
    orphans = [
        f"{path.relative_to(PROJECT_ROOT)}:{name}"
        for path, name in declared
        if TOKENS[name] <= 1 and name not in UNWIRED_CLASSES
    ]
    assert orphans == [], f"生产未装配且未登记的类：{orphans}"
    # 例外名单里的类必须仍存在且仍未装配，防名单过期掩盖新死面。
    names = {name for _, name in declared}
    for name in UNWIRED_CLASSES:
        assert name in names, f"{name} 已删除，应移出例外名单"
        assert TOKENS[name] <= 1, f"{name} 已装配，应移出例外名单"


def test_no_write_only_private_attributes() -> None:
    assigned: collections.Counter[str] = collections.Counter()
    locations: dict[str, str] = {}
    for path, tree in _module_trees():
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Attribute)
                and isinstance(node.ctx, ast.Store)
                and node.attr.startswith("_")
                and not node.attr.startswith("__")
            ):
                assigned[node.attr] += 1
                locations.setdefault(
                    node.attr, f"{path.relative_to(PROJECT_ROOT)}:{node.lineno}"
                )
    assert len(assigned) > 100, "私有属性盘点为空，盘点口径已失效"
    attr_tokens: collections.Counter[str] = collections.Counter()
    for text in TEXTS.values():
        attr_tokens.update(re.findall(r"\.(_[A-Za-z]\w*)", text))
        # getattr(obj, "_x", ...) 字符串形同样是读（ADR-722 起
        # presentation 层防驻留毒化的标准读法）。
        attr_tokens.update(
            re.findall(r"""getattr\([^,()]+,\s*["'](_[A-Za-z]\w*)["']""", text)
        )
    orphans = [
        f"{locations[name]}:{name}"
        for name, count in sorted(assigned.items())
        if attr_tokens[name] - count <= 0 and name not in WRITE_ONLY_ATTRS
    ]
    assert orphans == [], f"写-only 私有属性：{orphans}"
    for name in WRITE_ONLY_ATTRS:
        assert name in assigned, f"{name} 已删除，应移出例外名单"


def test_wayland_clipboard_reader_is_wired_in_bootstrap() -> None:
    # ADR-647：词频盘点只能证明名字出现过；装配链须逐环锁死——
    # main.py 以 Qt 剪贴板构造 reader 并传给 create_use_cases，
    # container 再把它作为 clipboard_reader 注入 LoadTextUseCase。
    # 任一环改回裸 Qt 剪贴板，Wayland 下 wl-paste 路径即静默失效。
    main_text = (PROJECT_ROOT / "main.py").read_text(encoding="utf-8")
    assert "clipboard_reader = WaylandClipboardReader(clipboard)" in main_text
    assert "create_use_cases(gateways, repos, providers, clipboard_reader)" in main_text
    container = (PROJECT_ROOT / "src/backend/config/container.py").read_text(
        encoding="utf-8"
    )
    assert "clipboard_reader=clipboard," in container


def test_dead_python_surface_stays_removed() -> None:
    checks = [
        ("src/backend/presentation/bridge.py", "_load_random_slice"),
        ("src/backend/presentation/bridge.py", "_compute_resume_slice"),
        ("src/backend/presentation/bridge.py", "_reload_current_slice"),
        ("src/backend/presentation/bridge.py", "_pending_restore_key"),
        ("src/backend/domain/services/char_stats_service.py", "_cjk_run_segments"),
        ("src/backend/domain/services/char_stats_service.py", "_is_cjk"),
        (
            "src/backend/presentation/adapters/registry_adapter.py",
            "_set_refreshing_authority",
        ),
        ("src/backend/integration/ott_script_client.py", "allowed_modules"),
        ("src/backend/application/usecases/text_session_usecase.py", "_domain"),
    ]
    for rel, name in checks:
        text = (PROJECT_ROOT / rel).read_text(encoding="utf-8")
        assert name not in text, f"{rel} 死面 {name} 复活"


def test_sdk_value_sets_are_enforced() -> None:
    from src.backend.ott_sdk.registry import RegistryError, RegistryIndex
    from src.backend.ott_sdk.trust import TrustDecision

    with pytest.raises(ValueError, match="unknown trust verdict"):
        TrustDecision("bogus", "pending", "", True)
    with pytest.raises(ValueError, match="unknown trust state"):
        TrustDecision("pending", "bogus", "", True)
    with pytest.raises(RegistryError, match="signature_status"):
        RegistryIndex(
            registry_id="r",
            name="n",
            updated_at="2026-12-09",
            hubs=(),
            trust_required=False,
            signature_status="bogus",
        )
