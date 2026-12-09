"""ADR-567：ott_script_runner.py 资源限制与 Landlock 段剩余单点盲区目标测试收口（Part 1）。

范围：_set_resource_limits / Landlock syscall 助手
（_landlock_create / _landlock_add_rule / _landlock_restrict_self /
_landlock_set_no_new_privs）/ landlock_available / _apply_landlock；
生产代码与 QML 一字未动。

Part 1 至此收口：ott_script_runner.py 剩余 193 缺失行中落在本文件范围
的约 84 行（ADR-566 轮全量报告 coverage_adr566_src.txt）。

夹具：resource 模块用 SimpleNamespace 假模块注入 sys.modules（真实
setrlimit 会改写本进程的 RLIMIT_NPROC 等限制，绝不在测试进程内调用）；
Landlock 的 ctypes 直调经 runner._landlock_syscall 注入假 syscall、
ctypes.CDLL 注入假 libc 隔离（绝不在测试进程内安装 Landlock/seccomp）；
_apply_landlock 的 os.open/os.close 用记录型假函数隔离（不碰真实 fd）。
"""

from __future__ import annotations

import ctypes
import sys
import types
from unittest.mock import MagicMock

import pytest

from src.backend.integration import ott_script_runner as runner


@pytest.fixture(autouse=True)
def _assume_linux(monkeypatch):
    """本文件测 Linux 专属 Landlock 路径：钉平台为 linux（ADR-648）。

    macOS/Windows CI 上 _apply_landlock 见非 Linux 直接返回，桩装了也
    不走；钉平台后三平台都真走被测分支，覆盖不丢。非 Linux 分支由
    test_d1 显式改钉 win32 覆盖（后钉覆盖先钉）。
    """
    monkeypatch.setattr(sys, "platform", "linux")


# ── 假 resource 模块 ────────────────────────────────────────────────


def _make_fake_resource(fail_on: set | None = None, fail_exc: type = ValueError):
    """记录 setrlimit 调用的假 resource 模块。

    fail_on: 在哪些 RLIMIT 常量上抛错；fail_exc: 抛出的异常类型。
    """
    calls: list = []
    fail_on = fail_on or set()
    fake = types.SimpleNamespace()
    fake.RLIMIT_AS = "RLIMIT_AS"
    fake.RLIMIT_CPU = "RLIMIT_CPU"
    fake.RLIMIT_NPROC = "RLIMIT_NPROC"
    fake.RLIMIT_FSIZE = "RLIMIT_FSIZE"

    def setrlimit(which, limits):
        calls.append((which, limits))
        if which in fail_on:
            raise fail_exc(f"fake {which} failure")

    fake.setrlimit = setrlimit
    fake.calls = calls
    return fake


# ── A. _set_resource_limits ─────────────────────────────────────────


def test_a1_all_four_limits_exact_values(monkeypatch) -> None:
    """四组限制一次调全、数值与生产约定一致。"""
    fake = _make_fake_resource()
    monkeypatch.setitem(sys.modules, "resource", fake)
    runner._set_resource_limits()
    assert fake.calls == [
        ("RLIMIT_AS", (256 * 1024 * 1024, 512 * 1024 * 1024)),
        ("RLIMIT_CPU", (30, 35)),
        ("RLIMIT_NPROC", (0, 0)),
        ("RLIMIT_FSIZE", (10 * 1024 * 1024, 10 * 1024 * 1024)),
    ]


def test_a2_import_error_silently_returns(monkeypatch) -> None:
    """无 resource 模块（Windows）时静默返回，不抛错。"""
    monkeypatch.setitem(sys.modules, "resource", None)
    runner._set_resource_limits()


@pytest.mark.parametrize(
    "fail_on, fail_exc",
    [
        ({"RLIMIT_AS"}, ValueError),
        ({"RLIMIT_CPU"}, OSError),
        ({"RLIMIT_NPROC"}, ValueError),
        ({"RLIMIT_FSIZE"}, OSError),
    ],
)
def test_a3_each_limit_failure_is_swallowed(
    monkeypatch, fail_on: set, fail_exc: type
) -> None:
    """任一组 setrlimit 抛 ValueError/OSError 都被吞掉，后续限制照常设置。"""
    fake = _make_fake_resource(fail_on=fail_on, fail_exc=fail_exc)
    monkeypatch.setitem(sys.modules, "resource", fake)
    runner._set_resource_limits()
    # 四组都尝试过（含失败的那组），顺序不变
    assert [which for which, _ in fake.calls] == [
        "RLIMIT_AS",
        "RLIMIT_CPU",
        "RLIMIT_NPROC",
        "RLIMIT_FSIZE",
    ]


# ── B. Landlock syscall 助手 ────────────────────────────────────────


def _install_fake_syscall(monkeypatch, returns: list[int]):
    """把 runner._landlock_syscall 换成返回既定值的假 syscall 工厂。"""
    calls: list = []
    queue = list(returns)

    def fake_syscall(*args):
        calls.append(args)
        return queue.pop(0) if queue else 0

    monkeypatch.setattr(runner, "_landlock_syscall", lambda *a: fake_syscall)
    return calls


def test_b1_landlock_create_success_returns_fd(monkeypatch) -> None:
    """_landlock_create 成功返回 fd；syscall 号/属性字节/长度/标志正确。"""
    calls = _install_fake_syscall(monkeypatch, [42])
    fd = runner._landlock_create(runner._LANDLOCK_FS_READ_FILE)
    assert fd == 42
    assert len(calls) == 1
    args = calls[0]
    assert args[0] == 444  # _LANDLOCK_SYS_CREATE 字面值，不跟模块常量走
    assert bytes(args[1]._obj) == runner._LANDLOCK_FS_READ_FILE.to_bytes(8, "little")
    assert args[2] == 8
    assert args[3] == 0


def test_b2_landlock_create_negative_fd_raises(monkeypatch) -> None:
    """_landlock_create 得负 fd 时抛 OSError（landlock_create_ruleset）。"""
    _install_fake_syscall(monkeypatch, [-1])
    with pytest.raises(OSError, match="landlock_create_ruleset"):
        runner._landlock_create(runner._LANDLOCK_FS_READ_FILE)


def test_b3_landlock_add_rule_success(monkeypatch) -> None:
    """_landlock_add_rule 返回 0 时静默成功；规则结构字段正确。"""
    calls = _install_fake_syscall(monkeypatch, [0])
    runner._landlock_add_rule(7, runner._LANDLOCK_FS_READ_FILE, 99)
    assert len(calls) == 1
    args = calls[0]
    assert args[0] == 445  # _LANDLOCK_SYS_ADD_RULE 字面值
    assert args[1] == 7
    assert args[2] == 1  # _LANDLOCK_RULE_PATH_BENEATH 字面值
    rule = args[3]._obj
    assert rule.allowed_access == runner._LANDLOCK_FS_READ_FILE
    assert rule.parent_fd == 99
    assert args[4] == 0


def test_b4_landlock_add_rule_failure_raises(monkeypatch) -> None:
    """_landlock_add_rule 返回非 0 时抛 OSError（landlock_add_rule）。"""
    _install_fake_syscall(monkeypatch, [1])
    with pytest.raises(OSError, match="landlock_add_rule"):
        runner._landlock_add_rule(7, runner._LANDLOCK_FS_READ_FILE, 99)


def test_b5_landlock_restrict_self_success(monkeypatch) -> None:
    """_landlock_restrict_self 返回 0 时静默成功；syscall 号与参数正确。"""
    calls = _install_fake_syscall(monkeypatch, [0])
    runner._landlock_restrict_self(7)
    assert len(calls) == 1
    assert calls[0][0] == 446  # _LANDLOCK_SYS_RESTRICT 字面值
    assert calls[0][1] == 7
    assert calls[0][2] == 0


def test_b6_landlock_restrict_self_failure_raises(monkeypatch) -> None:
    """_landlock_restrict_self 返回非 0 时抛 OSError。"""
    _install_fake_syscall(monkeypatch, [-1])
    with pytest.raises(OSError, match="landlock_restrict_self"):
        runner._landlock_restrict_self(7)


def test_b7_no_new_privs_prctl_success(monkeypatch) -> None:
    """prctl(38, 1, 0, 0, 0) 返回 0 时静默成功。"""
    libc = MagicMock()
    libc.prctl.return_value = 0
    monkeypatch.setattr(ctypes, "CDLL", lambda *a, **k: libc)
    runner._landlock_set_no_new_privs()
    libc.prctl.assert_called_once_with(38, 1, 0, 0, 0)


def test_b8_no_new_privs_prctl_failure_raises(monkeypatch) -> None:
    """prctl 返回非 0 时抛 OSError（prctl(PR_SET_NO_NEW_PRIVS)）。"""
    libc = MagicMock()
    libc.prctl.return_value = 1
    monkeypatch.setattr(ctypes, "CDLL", lambda *a, **k: libc)
    with pytest.raises(OSError, match="prctl"):
        runner._landlock_set_no_new_privs()


# ── C. landlock_available ───────────────────────────────────────────


@pytest.mark.parametrize("exc", [OSError, AttributeError, TypeError])
def test_c1_landlock_create_failure_means_unavailable(monkeypatch, exc: type) -> None:
    """探测创建失败（OSError/AttributeError/TypeError）一律判为不可用。"""
    monkeypatch.setattr(runner, "_landlock_create", MagicMock(side_effect=exc("fake")))
    assert runner.landlock_available() is False


def test_c2_landlock_available_success_closes_fd(monkeypatch) -> None:
    """探测成功时关闭 ruleset fd 并返回 True。"""
    monkeypatch.setattr(runner, "_landlock_create", MagicMock(return_value=99))
    closed: list = []
    monkeypatch.setattr("os.close", lambda fd: closed.append(fd))
    assert runner.landlock_available() is True
    assert closed == [99]


# ── D. _apply_landlock ──────────────────────────────────────────────


class _FakeOs:
    """记录型 os.open/os.close 假函数：按路径给 fd，指定路径抛 OSError。"""

    def __init__(self, fail_paths: set | None = None, close_fail_fd: int | None = None):
        self.fail_paths = fail_paths or set()
        self.close_fail_fd = close_fail_fd
        self.opened: list = []
        self.closed: list = []
        self._next_fd = 100

    def open(self, path, flags):
        self.opened.append((path, flags))
        if path in self.fail_paths:
            raise OSError(f"fake open failure: {path}")
        self._next_fd += 1
        return self._next_fd

    def close(self, fd):
        self.closed.append(fd)
        if self.close_fail_fd is not None and fd == self.close_fail_fd:
            raise OSError("fake close failure")


def _install_landlock_stubs(monkeypatch, fake_os: _FakeOs, **overrides) -> dict:
    """装配 _apply_landlock 的全部隔离桩，返回记录用的 mock 字典。"""
    mocks = {
        "create": MagicMock(return_value=7),
        "add_rule": MagicMock(),
        "no_new_privs": MagicMock(),
        "restrict": MagicMock(),
    }
    mocks.update(overrides)
    monkeypatch.setattr(runner, "_landlock_create", mocks["create"])
    monkeypatch.setattr(runner, "_landlock_add_rule", mocks["add_rule"])
    monkeypatch.setattr(runner, "_landlock_set_no_new_privs", mocks["no_new_privs"])
    monkeypatch.setattr(runner, "_landlock_restrict_self", mocks["restrict"])
    monkeypatch.setattr("os.open", fake_os.open)
    monkeypatch.setattr("os.close", fake_os.close)
    return mocks


def test_d1_non_linux_returns_without_create(monkeypatch) -> None:
    """非 Linux 平台直接返回，不建 ruleset。"""
    monkeypatch.setattr(sys, "platform", "win32")
    create = MagicMock()
    monkeypatch.setattr(runner, "_landlock_create", create)
    runner._apply_landlock("/tmp/scripts")
    create.assert_not_called()


@pytest.mark.parametrize("exc", [OSError, AttributeError])
def test_d2_create_failure_silently_returns(monkeypatch, exc: type) -> None:
    """ruleset 创建失败（内核不支持）时静默降级，不抛错、不装规则。"""
    fake_os = _FakeOs()
    mocks = _install_landlock_stubs(
        monkeypatch, fake_os, create=MagicMock(side_effect=exc("fake"))
    )
    runner._apply_landlock("/tmp/scripts")
    mocks["add_rule"].assert_not_called()
    mocks["restrict"].assert_not_called()


def test_d3_happy_path_installs_all_rules(monkeypatch) -> None:
    """成功路径：4 个目录 + 3 个 /etc 文件都装规则，fd 全部关闭。"""
    fake_os = _FakeOs()
    mocks = _install_landlock_stubs(monkeypatch, fake_os)
    runner._apply_landlock("/tmp/scripts")
    # 4 目录 + 3 /etc 文件 = 7 条规则
    assert mocks["add_rule"].call_count == 7
    read_access = (
        runner._LANDLOCK_FS_READ_FILE
        | runner._LANDLOCK_FS_READ_DIR
        | runner._LANDLOCK_FS_EXECUTE
    )
    write_access = runner._LANDLOCK_FS_WRITE_FILE | runner._LANDLOCK_FS_MAKE_REG
    script_dir_calls = [
        c
        for c in mocks["add_rule"].call_args_list
        if c.args[1] == read_access | write_access
    ]
    assert len(script_dir_calls) == 1  # 仅脚本目录带写权限
    etc_calls = [
        c
        for c in mocks["add_rule"].call_args_list
        if c.args[1] == runner._LANDLOCK_FS_READ_FILE
    ]
    assert len(etc_calls) == 3  # 3 个 /etc 文件只授 READ_FILE
    mocks["no_new_privs"].assert_called_once()
    mocks["restrict"].assert_called_once_with(7)
    # 每个 parent fd 都关闭 + ruleset fd 在 finally 关闭
    assert fake_os.closed.count(7) == 1
    assert len(fake_os.closed) == 1 + len(fake_os.opened)


def test_d4_open_failure_for_a_path_is_skipped(monkeypatch) -> None:
    """某目录打不开时跳过该条，其余规则照常安装。"""
    fake_os = _FakeOs(fail_paths={"/dev"})
    mocks = _install_landlock_stubs(monkeypatch, fake_os)
    runner._apply_landlock("/tmp/scripts")
    assert mocks["add_rule"].call_count == 6  # 少了 /dev 一条
    mocks["restrict"].assert_called_once_with(7)


def test_d5_open_failure_for_an_etc_file_is_skipped(monkeypatch) -> None:
    """某 /etc 文件缺失时跳过该条，其余规则照常安装。"""
    fake_os = _FakeOs(fail_paths={"/etc/hosts"})
    mocks = _install_landlock_stubs(monkeypatch, fake_os)
    runner._apply_landlock("/tmp/scripts")
    assert mocks["add_rule"].call_count == 6  # 少了 hosts 一条
    mocks["restrict"].assert_called_once_with(7)


def test_d6_add_rule_failure_raises_runtime_error(monkeypatch) -> None:
    """安装中途抛 OSError → RuntimeError（宁拒不裸奔），ruleset fd 仍关闭。"""
    fake_os = _FakeOs()
    _install_landlock_stubs(
        monkeypatch,
        fake_os,
        add_rule=MagicMock(side_effect=OSError("fake install failure")),
    )
    with pytest.raises(RuntimeError, match="Landlock 安装失败"):
        runner._apply_landlock("/tmp/scripts")
    assert fake_os.closed.count(7) == 1


def test_d7_no_new_privs_failure_raises_runtime_error(monkeypatch) -> None:
    """no_new_privs 失败 → RuntimeError，ruleset fd 仍关闭。"""
    fake_os = _FakeOs()
    _install_landlock_stubs(
        monkeypatch,
        fake_os,
        no_new_privs=MagicMock(side_effect=OSError("fake prctl failure")),
    )
    with pytest.raises(RuntimeError, match="Landlock 安装失败"):
        runner._apply_landlock("/tmp/scripts")
    assert fake_os.closed.count(7) == 1


def test_d8_restrict_failure_raises_runtime_error(monkeypatch) -> None:
    """restrict_self 失败 → RuntimeError，ruleset fd 仍关闭。"""
    fake_os = _FakeOs()
    _install_landlock_stubs(
        monkeypatch,
        fake_os,
        restrict=MagicMock(side_effect=OSError("fake restrict failure")),
    )
    with pytest.raises(RuntimeError, match="Landlock 安装失败"):
        runner._apply_landlock("/tmp/scripts")
    assert fake_os.closed.count(7) == 1


def test_d9_finally_close_failure_is_swallowed(monkeypatch) -> None:
    """finally 里关闭 ruleset fd 失败时被吞掉，函数正常返回。"""
    fake_os = _FakeOs(close_fail_fd=7)
    _install_landlock_stubs(monkeypatch, fake_os)
    runner._apply_landlock("/tmp/scripts")  # 不抛错
    assert fake_os.closed.count(7) == 1
