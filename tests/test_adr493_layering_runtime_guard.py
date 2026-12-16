"""ADR-493：运行时分层门禁（meta_path 守卫 finder）。

收口 ADR-492 的已知局限：静态门禁只认字符串字面量，
``import_module(f"backend.{name}")`` / 变量拼接的模块名无法静态解析。
本轮以 ``sys.meta_path`` 首位的守卫 finder 在运行时拦截——任何导入形态
（``import`` 语句 / ``__import__`` / ``importlib.import_module``）在目标
模块首次导入时都会走 ``find_spec``，守卫按与静态门禁同一条边规则
（``check_layering._edge_violation_names``）判定，违规即抛
``LayeringViolationError`` 中止本次导入。

初版方案（``sys.addaudithook("import", …)``）已被实测推翻：
CPython 3.12.3 上 ``import`` 语句与 ``__import__`` 触发 ``"import"``
审计事件，但 ``importlib.import_module(...)`` 不触发（审计事件由
``__import__`` 的 C 入口 raise，``import_module`` 直接走 Python 层
``_gcd_import``，绕过了它）——而 ``import_module`` 正是 ADR-492
局限里最常见的动态导入形态。探针脚本在 /tmp（已删），结论以本文件
``test_runtime_guard_blocks_variable_dynamic_import`` 为凭：
变量名 ``import_module`` 在 audit hook 下放行、在 finder 下拦截。

覆盖口径（与静态门禁互补，不替代）：
- finder 只在目标模块首次导入时触发；已缓存目标的边不重复判定。
- 找不到调用方帧时不拦截（宁可漏报，不可误拦）。
- 父包导入不判定：``from ..config.runtime_config import X`` 会先触发
  对层包本身的 ``find_spec``，那只是导入机制的中间步骤，真正的边在
  子模块上；裸包导入（``from ..config import RuntimeConfig``）是唯一
  分歧，静态门禁仍是该形态的后盾（见 ADR-493）。
- finder 只判定、恒返回 None，不接管加载。
- 生产启动（main.py）不装本门禁：开发期防线，见 ADR-493 §决定。

静态契约在改前 HEAD 上必红：守卫模块 / conftest 接线缺失时，
``test_session_guard_installed``（is_installed 断言）与 CLI 测试
（文件不存在）失败；判定函数回归时，纯函数测试与子进程测试失败；
``_is_package`` 跳过缺失时，``test_runtime_guard_allows_leaf_under_package``
必红（父包边拦截）。
"""

from __future__ import annotations

import importlib
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

import layering_runtime_guard as guard

_REPO_ROOT = Path(__file__).resolve().parents[1]

_SYNTH_FILES = {
    "synth/__init__.py": "",
    "synth/presentation/__init__.py": "",
    "synth/integration/__init__.py": "",
    "synth/application/__init__.py": "",
    "synth/integration/worker.py": "VALUE = 1\n",
    "synth/application/service.py": "VALUE = 2\n",
    "synth/presentation/bad_var.py": (
        'import importlib\nname = "synth.integration.worker"\n'
        "importlib.import_module(name)\n"
    ),
    "synth/presentation/bad_literal.py": (
        'import importlib\nimportlib.import_module("synth.integration.worker")\n'
    ),
    "synth/presentation/bad_dunder.py": (
        'name = "synth.integration.worker"\n__import__(name)\n'
    ),
    "synth/presentation/bad_static.py": "from synth.integration import worker\n",
    "synth/presentation/good_var.py": (
        'import importlib\nname = "synth.application.service"\n'
        "importlib.import_module(name)\n"
    ),
    # 包下叶子：config/__init__ 与真实树同款重导出叶子，leaf_var 走变量名
    # 动态导入——父包边（presentation -> config）必须跳过、叶子边放行。
    "synth/config/__init__.py": "from .runtime_config import VALUE\n",
    "synth/config/runtime_config.py": "VALUE = 1\n",
    "synth/presentation/leaf_var.py": (
        'import importlib\nname = "synth.config.runtime_config"\n'
        "importlib.import_module(name)\n"
    ),
}

_DRIVER = textwrap.dedent(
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
    {disable}
    try:
        importlib.import_module("{target}")
    except guard.LayeringViolationError as exc:
        print(f"BLOCKED: {{exc}}")
        raise SystemExit(3)
    print("IMPORT OK")
    """
)


def _write_synth_tree(root: Path) -> Path:
    for rel, text in _SYNTH_FILES.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _run_driver(
    tmp_path: Path, target: str, disable: bool = False
) -> subprocess.CompletedProcess:
    tree = _write_synth_tree(tmp_path / "tree")
    driver = tmp_path / "driver.py"
    assert guard.__file__ is not None
    driver.write_text(
        _DRIVER.format(
            tree=tree,
            guard_path=Path(guard.__file__).resolve(),
            target=target,
            disable="guard.disable()" if disable else "",
        ),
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


# ── 判定本身（纯函数，不触导入机制）────────────────────────────


def test_check_import_blocks_cross_layer_edge() -> None:
    """presentation -> integration 是违规边（动态导入亦然）。"""
    message = guard.check_import(
        "synth.presentation.bad", "synth.integration.worker", root="synth"
    )
    assert message is not None
    assert "presentation -> integration" in message
    assert "运行时导入" in message


def test_check_import_allows_legit_edges() -> None:
    """允许表内的边放行（presentation->application，integration->ports）。"""
    assert (
        guard.check_import(
            "synth.presentation.a", "synth.application.service", root="synth"
        )
        is None
    )
    assert (
        guard.check_import("synth.integration.a", "synth.ports.repo", root="synth")
        is None
    )
    assert (
        guard.check_import("synth.workers.a", "synth.domain.entity", root="synth")
        is None
    )


def test_check_import_leaf_and_open_layers() -> None:
    """叶子模块与 models/utils 对所有层开放。"""
    for target in (
        "synth.models.dto.update_info",
        "synth.utils.logger",
        "synth.config.runtime_config",
        "synth.version",
    ):
        assert guard.check_import("synth.presentation.a", target, root="synth") is None


def test_check_import_ott_sdk_zero_dependency() -> None:
    """ott_sdk 是零依赖纯核心：连 models/utils 叶子也不得导入。"""
    message = guard.check_import(
        "synth.ott_sdk.core", "synth.models.dto.x", root="synth"
    )
    assert message is not None
    assert message.startswith("ott_sdk -> models")


def test_check_import_entry_and_container() -> None:
    """入口（__main__）与组合根（config.container）可导入任何层。"""
    assert (
        guard.check_import("__main__", "synth.integration.worker", root="synth") is None
    )
    assert (
        guard.check_import(
            "synth.config.container", "synth.integration.worker", root="synth"
        )
        is None
    )
    # 非 container 的 config 文件导入 config 自身放行，但导入组合根违规。
    assert (
        guard.check_import(
            "synth.config.runtime_config", "synth.config.app_paths", root="synth"
        )
        is None
    )
    message = guard.check_import(
        "synth.presentation.a", "synth.config.container", root="synth"
    )
    assert message is not None
    assert "组合根/启动装配只允许 main.py 导入" in message


def test_check_import_non_backend_ignored() -> None:
    """调用方 / 目标不在 backend 树内时不判定（测试、标准库均放行）。"""
    assert (
        guard.check_import("tests.test_x", "synth.integration.worker", root="synth")
        is None
    )
    assert guard.check_import("synth.presentation.a", "os.path", root="synth") is None
    assert guard.check_import("synth.presentation.a", "synth", root="synth") is None


# ── 守卫 finder（子进程隔离：每测一个全新解释器）─────────────────


def test_runtime_guard_blocks_variable_dynamic_import(tmp_path: Path) -> None:
    """变量名 import_module（audit hook 漏掉的形态）被 finder 拦截。"""
    proc = _run_driver(tmp_path, "synth.presentation.bad_var")
    assert proc.returncode == 3, proc.stdout + proc.stderr
    assert "运行时分层违规" in proc.stdout
    assert "presentation -> integration" in proc.stdout
    assert "synth.presentation.bad_var" in proc.stdout


def test_runtime_guard_blocks_literal_dynamic_import(tmp_path: Path) -> None:
    """字面量 import_module 同样被拦截（与静态门禁同一口径）。"""
    proc = _run_driver(tmp_path, "synth.presentation.bad_literal")
    assert proc.returncode == 3, proc.stdout + proc.stderr
    assert "presentation -> integration" in proc.stdout


def test_runtime_guard_blocks_dunder_import_variable(tmp_path: Path) -> None:
    """变量名 __import__ 同样被拦截。"""
    proc = _run_driver(tmp_path, "synth.presentation.bad_dunder")
    assert proc.returncode == 3, proc.stdout + proc.stderr
    assert "presentation -> integration" in proc.stdout


def test_runtime_guard_blocks_static_import(tmp_path: Path) -> None:
    """静态导入同样走 find_spec，违规边一样被拦截。"""
    proc = _run_driver(tmp_path, "synth.presentation.bad_static")
    assert proc.returncode == 3, proc.stdout + proc.stderr
    assert "presentation -> integration" in proc.stdout


def test_runtime_guard_allows_legit_dynamic_import(tmp_path: Path) -> None:
    """合法边的变量名动态导入放行。"""
    proc = _run_driver(tmp_path, "synth.presentation.good_var")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "IMPORT OK" in proc.stdout


def test_runtime_guard_allows_leaf_under_package(tmp_path: Path) -> None:
    """包下叶子模块的动态导入放行：父包边不判定，叶子边按规则放行。

    无 _is_package 跳过时，本测必红：父包 synth.config 的 find_spec
    会以 presentation -> config 拦截（2026-12-02 全量收集 11 处
    同款父包边违规的回归锁）。
    """
    proc = _run_driver(tmp_path, "synth.presentation.leaf_var")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "IMPORT OK" in proc.stdout


def test_runtime_guard_disabled_allows_violation(tmp_path: Path) -> None:
    """关掉开关后违规导入放行——证明拦截来自门禁本身。"""
    proc = _run_driver(tmp_path, "synth.presentation.bad_var", disable=True)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "IMPORT OK" in proc.stdout


# ── 会话级接线与 CLI ───────────────────────────────────────────


def test_session_guard_installed() -> None:
    """conftest 已在收集前装好门禁；测试模块的导入不受拦。"""
    assert guard.is_installed()
    assert guard.is_enabled()
    assert any(isinstance(f, guard._GuardFinder) for f in sys.meta_path)
    module = importlib.import_module("src.backend.integration.update_checker")
    assert module is not None
    assert (
        guard.check_import(__name__, "src.backend.integration.update_checker") is None
    )


def test_finder_never_takes_over_loading() -> None:
    """守卫 finder 只判定、恒返回 None：不接管任何模块的加载。"""
    finder = guard._FINDER
    assert finder is not None
    assert finder.find_spec("src.backend.models.dto.update_info", None) is None
    assert finder.find_spec("src.backend.integration.update_checker", None) is None
    assert finder.find_spec("os", None) is None


def test_is_package_distinguishes_package_from_module() -> None:
    """_is_package 只认包：层包跳过、子模块照常判定、不存在的不拦。"""
    finder = guard._FINDER
    assert finder is not None
    backend_path = importlib.import_module("src.backend").__path__
    assert finder._is_package("src.backend.config", backend_path) is True
    config_path = importlib.import_module("src.backend.config").__path__
    assert finder._is_package("src.backend.config.runtime_config", config_path) is False
    assert finder._is_package("src.backend.config.nope", config_path) is False


def test_disabled_context_manager_restores_state() -> None:
    """disabled() 用完恢复原开关状态。"""
    assert guard.is_enabled()
    with guard.disabled():
        assert not guard.is_enabled()
    assert guard.is_enabled()


def test_install_uninstall_roundtrip() -> None:
    """finder 可卸载、重装（audit hook 做不到）；用完恢复会话门禁。"""
    assert guard.is_installed()
    try:
        guard.uninstall()
        assert not guard.is_installed()
        assert not any(isinstance(f, guard._GuardFinder) for f in sys.meta_path)
    finally:
        guard.install()
    assert guard.is_installed()
    assert guard.is_enabled()


def test_static_gate_still_passes() -> None:
    """静态门禁脚本在真实树上仍 exit 0（重构 _edge_violation 未改行为）。"""
    proc = subprocess.run(
        [sys.executable, str(_REPO_ROOT / "scripts" / "check_layering.py")],
        capture_output=True,
        text=True,
        timeout=60,
        cwd=_REPO_ROOT,
        encoding="utf-8",
        errors="replace",
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "分层规则通过" in proc.stdout


def test_cli_real_tree_passes() -> None:
    """CLI 在全新进程里装门禁、导入整棵 src/backend 树，无违规。"""
    env = dict(os.environ)
    env["QT_QPA_PLATFORM"] = "offscreen"
    proc = subprocess.run(
        [sys.executable, str(_REPO_ROOT / "scripts" / "layering_runtime_guard.py")],
        capture_output=True,
        text=True,
        timeout=300,
        cwd=_REPO_ROOT,
        env=env,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode == 2 and "libEGL" in proc.stdout + proc.stderr:
        pytest.skip(
            "Qt 共享库缺失（本机 libEGL 漂移）：需 LD_LIBRARY_PATH 指向 qtlibs 兜底再跑"
        )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "运行时分层检查通过" in proc.stdout
