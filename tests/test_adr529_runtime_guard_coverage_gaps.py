"""ADR-529：运行时分层门禁（layering_runtime_guard）剩余分支盲区目标测试收口。

收口对象：``scripts/layering_runtime_guard.py``——ADR-493 落地的运行时
门禁（``sys.meta_path`` 首位守卫 finder，``find_spec`` 判定、不接管加载）。
ADR-493 的测试（``tests/test_adr493_layering_runtime_guard.py``）以子进程
隔离验证行为（CLI 与合成树驱动），但子进程跑的分不计入本进程的 coverage：
以 ``coverage --branch`` 实测，``test_adr493`` + ``test_packaging_inventory``
合跑后该脚本分支覆盖率仅 61%（188 句、67 句缺失、9 处分支未走完）。

本轮按 ADR-526/527 同款“目标测试收口”模式补齐：纯函数与守卫 finder 的
盲区分支就地单测（不改生产代码、不改口径）；整树导入就地跑小合成树锁定
行为；main() 的三路返回码以桩值单测分支，真实树 CLI 端到端仍由 ADR-493
的子进程测试锁定；``__main__`` 入口以 runpy 就地跑真实仓根。

覆盖口径（与 ADR-526/527 一致）：
- 缺失行按 coverage 缺失清单逐条收口，复核后以复核报告为准；
- 会话级门禁由 conftest 在收集前安装：本文件内凡改全局开关 / ``_ROOT`` /
  ``sys.meta_path`` / ``sys.modules`` 的测试，一律在 finally / fixture
  收尾里恢复会话门禁（``guard.install()`` 复位 root 与开关），不留脏状态
  给后面的测试；
- ``__main__`` 接线行（403 行）以 ``runpy.run_path`` 就地跑通（干净小树，
  exit 0），不留“子进程已锁行为”的口径外余项。
"""

from __future__ import annotations

import os
import runpy
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import layering_runtime_guard as guard

_REPO_ROOT = Path(__file__).resolve().parents[1]
_SCRIPTS_DIR = _REPO_ROOT / "scripts"

# 合成树（根 "guard529.backend"，与真实树同款两段 root，避免与
# test_adr493 的 "synth" 树及会话门禁的 "src.backend" 互相污染）。
# bad：presentation 静态导入 integration.worker（违规边）；
# good：presentation 静态导入 application.service（合法边）；
# boom：导入即抛非分层异常；zeta：不在 _LAYER_FIRST_ORDER 内的层。
_GUARD529_FILES = {
    "guard529/__init__.py": "",
    "guard529/backend/__init__.py": "",
    "guard529/backend/presentation/__init__.py": "",
    "guard529/backend/presentation/bad.py": (
        "from guard529.backend.integration import worker\n"
    ),
    "guard529/backend/presentation/good.py": (
        "from guard529.backend.application import service\n"
    ),
    "guard529/backend/integration/__init__.py": "",
    "guard529/backend/integration/worker.py": "VALUE = 1\n",
    "guard529/backend/application/__init__.py": "",
    "guard529/backend/application/service.py": "VALUE = 2\n",
    "guard529/backend/application/boom.py": 'raise RuntimeError("boom at import")\n',
    "guard529/backend/zeta/__init__.py": "",
    "guard529/backend/zeta/deep.py": "VALUE = 3\n",
    "guard529/backend/__pycache__/stale.py": "VALUE = 9\n",
}

_EXPECTED_TREE_MODULES = [
    "guard529.backend.application",
    "guard529.backend.application.boom",
    "guard529.backend.application.service",
    "guard529.backend.integration",
    "guard529.backend.integration.worker",
    "guard529.backend.presentation",
    "guard529.backend.presentation.bad",
    "guard529.backend.presentation.good",
    "guard529.backend.zeta",
    "guard529.backend.zeta.deep",
]


def _write_guard529_tree(repo: Path, *, bad: bool = True, boom: bool = True) -> Path:
    for rel, text in _GUARD529_FILES.items():
        if rel.endswith("bad.py") and not bad:
            continue
        if rel.endswith("boom.py") and not boom:
            continue
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return repo


def _restore_session_guard(repo: Path | None = None) -> None:
    """清掉合成树导入痕迹，把会话门禁复位到 src.backend（幂等）。"""
    for name in [
        n for n in list(sys.modules) if n == "guard529" or n.startswith("guard529.")
    ]:
        del sys.modules[name]
    if repo is not None:
        try:
            sys.path.remove(str(repo))
        except ValueError:
            pass
    guard.install()  # _ROOT 回 src.backend、开关重开、finder 已在位不重复挂


@pytest.fixture()
def guard529_repo_factory(tmp_path: Path):
    """每测一个干净合成树；收尾统一恢复会话门禁。"""
    repos: list[Path] = []

    def _make(*, bad: bool = True, boom: bool = True) -> Path:
        repo = tmp_path / f"repo_{len(repos)}"
        _write_guard529_tree(repo, bad=bad, boom=boom)
        repos.append(repo)
        return repo

    yield _make
    for repo in repos:
        _restore_session_guard(repo)


# ── _load_rules / 层判定盲区 ────────────────────────────────────────


def test_load_rules_direct_import_branch(monkeypatch: pytest.MonkeyPatch) -> None:
    """scripts/ 在 sys.path 上时 _load_rules 走直接导入分支（103 行）。

    会话加载走文件位置回退分支（conftest 按文件位置加载），直接导入分支
    在既有测试里从未执行：这里把 scripts/ 临时前置再调一次。
    """
    monkeypatch.syspath_prepend(str(_SCRIPTS_DIR))
    try:
        rules = guard._load_rules()
    finally:
        monkeypatch.delitem(sys.modules, "check_layering", raising=False)
    assert rules.__name__ == "check_layering"
    assert hasattr(rules, "_edge_violation_names")


def test_target_layer_unknown_returns_none() -> None:
    """目标首段不是已知层 / 开放层 / version 时不判定（143->145 分支）。"""
    assert (
        guard.check_import("src.backend.presentation.a", "src.backend.nolayer.x")
        is None
    )
    assert guard.check_import("src.backend.presentation.a", "src.backend") is None


# ── _find_importer 盲区 ─────────────────────────────────────────────


def _boom_getframe(depth: int):  # noqa: ANN001, ANN202
    raise ValueError("no frame at this depth")


def test_find_importer_getframe_value_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """sys._getframe 栈不够深时返回 None，不抛（180-181 行）。"""
    monkeypatch.setattr(sys, "_getframe", _boom_getframe)
    assert guard._find_importer() is None


def test_find_importer_unresolvable_filename_skipped(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """帧文件名 resolve() 抛错时跳过该帧、不中断查找（188-189 行）。

    自然触发（co_filename 含空字节的真实帧）已探针验证有效，但 coverage
    的 tracer 会先对该帧文件名调 realpath 而同样抛 ValueError，导致测试
    在 coverage 下失败；故此处以 Path 子类桩化 resolve() 失败——只影响
    guard 模块内本次调用的判定，守卫文件本身仍走真实 resolve。
    """
    guard_file = str(Path(guard.__file__).resolve())

    # 子类化 Path（平台别名）而非 PosixPath：后者在 Windows 实例化
    # 直接 NotImplementedError，CI Windows 收集后运行即红（ADR-739）。
    class _ResolveBoomPath(Path):
        def resolve(self, *args, **kwargs):  # noqa: ANN001, ANN202
            if os.fspath(self) in (guard_file, guard.__file__):
                return super().resolve(*args, **kwargs)
            raise OSError("boom")

    monkeypatch.setattr(guard, "Path", _ResolveBoomPath)
    assert guard._find_importer() == __name__


def test_find_importer_all_frames_skipped_returns_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """栈上只剩 importlib / builtins 帧时返回 None（199 行）。

    真实栈底总有测试模块帧，须用伪造帧链覆盖“找遍全栈无调用方”的出口：
    帧对象只用到 f_code.co_filename / f_back / f_globals 三个属性。
    """
    tail = SimpleNamespace(
        f_code=SimpleNamespace(co_filename="/tmp/adr529.py"),
        f_back=None,
        f_globals={"__name__": "builtins"},
    )
    head = SimpleNamespace(
        f_code=SimpleNamespace(co_filename="/tmp/adr529.py"),
        f_back=tail,
        f_globals={"__name__": "importlib._bootstrap"},
    )
    monkeypatch.setattr(sys, "_getframe", lambda depth: head)
    assert guard._find_importer() is None


# ── _GuardFinder.find_spec / _check / _is_package 盲区 ─────────────


def test_find_spec_reraises_layering_violation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """find_spec 原样重抛 LayeringViolationError（213-214 行）。"""
    finder = guard._GuardFinder()

    def _boom(fullname, path=None):  # noqa: ANN001, ANN202
        raise guard.LayeringViolationError("boom")

    monkeypatch.setattr(finder, "_check", _boom)
    with pytest.raises(guard.LayeringViolationError):
        finder.find_spec("src.backend.integration.worker", None)


def test_find_spec_fail_open_on_guard_fault(monkeypatch: pytest.MonkeyPatch) -> None:
    """门禁自身故障时 find_spec fail-open 返回 None，不拦导入（215-218 行）。"""
    finder = guard._GuardFinder()

    def _boom(fullname, path=None):  # noqa: ANN001, ANN202
        raise RuntimeError("guard fault")

    monkeypatch.setattr(finder, "_check", _boom)
    assert finder.find_spec("src.backend.integration.worker", None) is None


def test_is_package_returns_false_on_finder_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PathFinder 抛错时 _is_package 返回 False（234-235 行）。"""

    class _BoomFinder:
        @staticmethod
        def find_spec(*args, **kwargs):  # noqa: ANN001, ANN202
            raise RuntimeError("boom")

    monkeypatch.setattr(guard, "PathFinder", _BoomFinder)
    assert (
        guard._GuardFinder._is_package("src.backend.config.x", ["some/path"]) is False
    )


def test_check_returns_when_disabled(monkeypatch: pytest.MonkeyPatch) -> None:
    """开关关着时 _check 直接返回，不判定（240 行）。"""
    monkeypatch.setattr(guard, "_ENABLED", False)
    assert guard._GuardFinder()._check("src.backend.integration.worker", None) is None


def test_check_returns_when_no_importer(monkeypatch: pytest.MonkeyPatch) -> None:
    """找不到调用方帧时 _check 直接返回，不拦截（247 行）。"""
    monkeypatch.setattr(guard, "_find_importer", lambda: None)
    assert guard._GuardFinder()._check("src.backend.integration.worker", None) is None


def test_check_raises_on_violation(monkeypatch: pytest.MonkeyPatch) -> None:
    """违规边经 _check 直接抛 LayeringViolationError（250 行）。"""
    monkeypatch.setattr(guard, "_find_importer", lambda: "src.backend.presentation.bad")
    with pytest.raises(guard.LayeringViolationError) as excinfo:
        guard._GuardFinder()._check("src.backend.integration.worker", None)
    assert "presentation -> integration" in str(excinfo.value)
    assert "src.backend.presentation.bad" in str(excinfo.value)


# ── install / uninstall 盲区 ────────────────────────────────────────


def test_install_when_already_installed_is_noop() -> None:
    """已安装时 install() 不重复挂 finder（263->exit 分支）。"""
    assert guard.is_installed()
    before = sum(1 for f in sys.meta_path if f is guard._FINDER)
    guard.install()
    after = sum(1 for f in sys.meta_path if f is guard._FINDER)
    assert before == after == 1
    assert guard._ROOT == "src.backend"


def test_uninstall_when_already_uninstalled() -> None:
    """_FINDER 已是 None 时 uninstall() 是无操作、不抛（272->exit 分支）。"""
    assert guard.is_installed()
    try:
        guard.uninstall()
        assert not guard.is_installed()
        guard.uninstall()
        assert not guard.is_installed()
    finally:
        guard.install()
    assert guard.is_installed()
    assert guard.is_enabled()


def test_uninstall_tolerates_missing_from_meta_path() -> None:
    """finder 已不在 sys.meta_path 上时 uninstall() 吞掉 ValueError（275-276 行）。"""
    assert guard.is_installed()
    finder = guard._FINDER
    assert finder is not None
    try:
        sys.meta_path.remove(finder)
        guard.uninstall()
        assert not guard.is_installed()
    finally:
        guard.install()
    assert guard.is_installed()
    assert guard.is_enabled()


# ── disabled() / enabled() 上下文管理器盲区 ────────────────────────


def test_disabled_when_already_disabled_stays_disabled() -> None:
    """disabled() 在已关闭时进入：退出后仍关闭，不擅自重开（310->exit 分支）。"""
    try:
        guard.disable()
        assert not guard.is_enabled()
        with guard.disabled():
            assert not guard.is_enabled()
        assert not guard.is_enabled()
    finally:
        guard.enable()
    assert guard.is_enabled()


def test_enabled_restores_disabled_state() -> None:
    """enabled() 在已关闭时进入：退出后恢复关闭（317-323 行，was=False）。"""
    try:
        guard.disable()
        assert not guard.is_enabled()
        with guard.enabled():
            assert guard.is_enabled()
        assert not guard.is_enabled()
    finally:
        guard.enable()
    assert guard.is_enabled()


def test_enabled_keeps_enabled_state() -> None:
    """enabled() 在已打开时进入：退出后保持打开（322-323 行，was=True）。"""
    assert guard.is_enabled()
    with guard.enabled():
        assert guard.is_enabled()
    assert guard.is_enabled()


# ── _iter_tree_modules / check_tree_imports / main ──────────────────


def test_iter_tree_modules_enumeration(guard529_repo_factory) -> None:
    """按文件系统枚举整棵树：__init__ 折包、__pycache__ 跳过（332-344 行）。"""
    repo = guard529_repo_factory(bad=True, boom=True)
    names = guard._iter_tree_modules(repo, "guard529.backend")
    assert names == _EXPECTED_TREE_MODULES


def test_check_tree_imports_reports_violation_and_failure(
    guard529_repo_factory,
) -> None:
    """整树导入：违规边与非分层导入失败各记 1 条，不中断整树（357-377 行）。

    排序键的 else 分支（zeta 不在 _LAYER_FIRST_ORDER 内）由 zeta.deep 覆盖；
    presentation.bad 先于 integration.worker 导入，故违规边在目标被缓存前
    触发；合法边 good -> service 与 worker 本体照常导入成功。
    """
    repo = guard529_repo_factory(bad=True, boom=True)
    violations, failures = guard.check_tree_imports(repo, "guard529.backend")
    assert len(violations) == 1
    assert "presentation -> integration" in violations[0]
    assert "guard529.backend.presentation.bad" in violations[0]
    assert len(failures) == 1
    assert failures[0].startswith(
        "guard529.backend.application.boom: RuntimeError: boom at import"
    )
    assert "guard529.backend.integration.worker" in sys.modules
    assert "guard529.backend.application.service" in sys.modules


def test_main_clean_tree_returns_zero(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    """干净树：main() 打印通过、返回 0（381-399 行干净路径）。

    main() 的分支逻辑只依赖 check_tree_imports 的返回值（违规 / 失败 /
    干净三路），故以桩值单测；整树检测本身由
    test_check_tree_imports_reports_violation_and_failure 覆盖，
    真实树 CLI 端到端由 test_adr493 的 test_cli_real_tree_passes（子进程）锁定。
    """
    monkeypatch.setattr(
        guard, "check_tree_imports", lambda repo_root, root="src.backend": ([], [])
    )
    assert guard.main(["--root", "."]) == 0
    assert "运行时分层检查通过" in capsys.readouterr().out


def test_main_violation_returns_one(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    """含违规边的树：main() 打印违规、返回 1（392-394 行）。"""
    monkeypatch.setattr(
        guard,
        "check_tree_imports",
        lambda repo_root, root="src.backend": (
            ["运行时分层违规：presentation -> integration（调用方 x）"],
            [],
        ),
    )
    assert guard.main(["--root", "."]) == 1
    out = capsys.readouterr().out
    assert "presentation -> integration" in out
    assert "运行时分层违规 1 条" in out


def test_main_import_failure_returns_two(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    """含非分层导入失败的树：main() 打印失败、返回 2（395-397 行）。"""
    monkeypatch.setattr(
        guard,
        "check_tree_imports",
        lambda repo_root, root="src.backend": (
            [],
            ["guard529.backend.application.boom: RuntimeError: boom at import"],
        ),
    )
    assert guard.main(["--root", "."]) == 2
    out = capsys.readouterr().out
    assert "导入失败（非分层）" in out
    assert "模块导入失败 1 个" in out


def test_script_main_entry_exits_zero(monkeypatch: pytest.MonkeyPatch) -> None:
    """脚本作 __main__ 执行：末尾 sys.exit(main()) 走通、exit 0（403 行）。

    runpy 造的是另一份模块副本（其 install 会另挂一个 finder），故执行前后
    快照 sys.meta_path / sys.path，收尾原样恢复，不留脏状态给会话门禁。
    以真实仓根跑：main() 的 root 缺省即 src.backend，整树检测就地走完全
    程（已缓存模块基本是 no-op）；真实树 CLI 行为另由 ADR-493 的子进程
    测试锁定。
    """
    script = Path(guard.__file__).resolve()
    meta_before = list(sys.meta_path)
    path_before = list(sys.path)
    try:
        monkeypatch.setattr(sys, "argv", [str(script), "--root", str(_REPO_ROOT)])
        with pytest.raises(SystemExit) as excinfo:
            runpy.run_path(str(script), run_name="__main__")
        assert excinfo.value.code == 0
    finally:
        sys.meta_path[:] = meta_before
        sys.path[:] = path_before
        _restore_session_guard()
