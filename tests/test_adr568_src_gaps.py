"""ADR-568：ott_script_runner.py seccomp 段剩余单点盲区目标测试收口（Part 2）。

范围：seccomp_available / _seccomp_arch_key / _expected_arch /
_apply_seccomp；生产代码与 QML 一字未动。

Part 2 至此收口：ott_script_runner.py 剩余 143 缺失句中落在 seccomp 段
的约 60 行（ADR-567 轮全量报告 coverage_adr567_src.txt：406-407、
416-418、427-436、440、480-542）。

夹具：探测子进程经 subprocess.Popen 注入假管道进程隔离（ADR-669，绝不
在测试进程内启动真实探测子进程）；platform.machine 经 monkeypatch
控制架构；_apply_seccomp 的 ctypes.CDLL 注入假 libc、ctypes.get_errno
注入既定 errno、_build_seccomp_filter 包一层记录包装（绝不在测试进程
内安装 seccomp 过滤器）；syscall 号 / AUDIT_ARCH 常量 / KILL 返回值
断言一律用字面值，不跟模块常量走（ADR-567 B5 教训：自引用恒成立）。
"""

from __future__ import annotations

import ctypes
import errno
import os
import select
import socket
import subprocess
import sys
from unittest.mock import MagicMock

import pytest

from src.backend.integration import ott_script_runner as runner


_REAL_PLATFORM = sys.platform


@pytest.fixture(autouse=True)
def _assume_linux(monkeypatch):
    """本文件测 Linux 专属 seccomp 路径：钉平台为 linux（ADR-648）。

    非 Linux 分支由 test_a3/test_d1 显式改钉 win32 覆盖。
    真 Windows 上再补读路径替身：select 只认 socket 而 os.read
    不认 socket fd，探针的有界读循环两头都落空判不可用
    （ADR-894 CI 实测，ADR-893 的 socketpair 只补了 select 半边）。
    """
    monkeypatch.setattr(sys, "platform", "linux")
    if _REAL_PLATFORM == "win32":
        real_read = os.read

        def fake_read(fd, n):
            sock = _FakeProbePopen.by_fd.get(fd)
            if sock is None:
                return real_read(fd, n)
            return sock.recv(n)

        monkeypatch.setattr(select, "select", lambda r, w, x, t=None: (r, [], []))
        monkeypatch.setattr(os, "read", fake_read)


@pytest.fixture(autouse=True)
def _reset_seccomp_cache():
    """每则测试前后把探测缓存复位，避免缓存跨测试串味。"""
    runner._seccomp_available_cache = None
    yield
    runner._seccomp_available_cache = None


class _FakeProbePopen:
    """seccomp 探针 Popen 替身：stdout 是预填数据的真实管道。"""

    by_fd: dict = {}

    def __init__(self, returncode: int, stdout: bytes | None) -> None:
        self._returncode = returncode
        # socketpair 而非 os.pipe：Windows select 只认 socket，
        # 管道 fd 会让探针判不可用（ADR-893）；os.read 半边由
        # _assume_linux 的 fake_read 经 by_fd 转 recv（ADR-894）
        r, w = socket.socketpair()
        if stdout:
            w.sendall(stdout)
        w.close()
        self.stdout = r.makefile("rb")
        _FakeProbePopen.by_fd[r.fileno()] = r

    def wait(self) -> int:
        return self._returncode

    def kill(self) -> None:
        pass


def _fake_probe(returncode: int = 0, stdout: str | None = "SECKPROBE:OK\n"):
    return MagicMock(
        return_value=_FakeProbePopen(
            returncode, stdout.encode("utf-8") if stdout else None
        )
    )


# ── A. seccomp_available ────────────────────────────────────────────


def test_a1_cached_true_returns_without_probe(monkeypatch) -> None:
    """缓存命中 True 时直接返回，不启动探测子进程。"""
    runner._seccomp_available_cache = True
    run = MagicMock()
    monkeypatch.setattr("subprocess.Popen", run)
    assert runner.seccomp_available() is True
    run.assert_not_called()


def test_a2_cached_false_returns_without_probe(monkeypatch) -> None:
    """缓存命中 False 时直接返回，不启动探测子进程。"""
    runner._seccomp_available_cache = False
    run = MagicMock()
    monkeypatch.setattr("subprocess.Popen", run)
    assert runner.seccomp_available() is False
    run.assert_not_called()


def test_a3_non_linux_returns_false_and_caches(monkeypatch) -> None:
    """非 Linux 平台直接判为不可用并缓存，不启动探测子进程。"""
    monkeypatch.setattr(sys, "platform", "win32")
    run = MagicMock()
    monkeypatch.setattr("subprocess.Popen", run)
    assert runner.seccomp_available() is False
    assert runner._seccomp_available_cache is False
    run.assert_not_called()


@pytest.mark.parametrize(
    "exc",
    [
        OSError("fake spawn failure"),
        ValueError("fake spawn failure"),
    ],
)
def test_a4_probe_spawn_failure_returns_false(monkeypatch, exc: BaseException) -> None:
    """探测子进程启动失败（OSError/ValueError）一律判为不可用。"""
    monkeypatch.setattr("subprocess.Popen", MagicMock(side_effect=exc))
    assert runner.seccomp_available() is False
    assert runner._seccomp_available_cache is False


def test_a5_probe_invokes_subprocess_with_exact_args(monkeypatch) -> None:
    """探测调用参数精确：worker 命令单点构造，2 秒超时、捕获输出。"""
    run = _fake_probe()
    monkeypatch.setattr("subprocess.Popen", run)
    assert runner.seccomp_available() is True
    run.assert_called_once()
    args, kwargs = run.call_args
    assert args[0] == runner._seccomp_probe_command()
    assert args[0][0] == sys.executable
    assert kwargs == {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.DEVNULL,
    }


def test_a6_probe_success_returns_true(monkeypatch) -> None:
    """探测子进程退出 0 且输出含 SECKPROBE:OK 时判为可用。"""
    monkeypatch.setattr("subprocess.Popen", _fake_probe())
    assert runner.seccomp_available() is True
    assert runner._seccomp_available_cache is True


@pytest.mark.parametrize(
    "returncode, stdout",
    [
        (1, "SECKPROBE:OK\n"),  # 退出码非 0：即使有哨兵也不算可用
        (0, "SECKPROBE:FAIL\n"),  # 哨兵缺失：退出 0 也不算可用
        (0, None),  # stdout 为空：哨兵缺失
    ],
)
def test_a7_probe_negative_verdict_returns_false(
    monkeypatch, returncode: int, stdout: str | None
) -> None:
    """退出码与哨兵缺一不可，否则判为不可用。"""
    monkeypatch.setattr("subprocess.Popen", _fake_probe(returncode, stdout))
    assert runner.seccomp_available() is False
    assert runner._seccomp_available_cache is False


def test_a8_probe_result_is_cached(monkeypatch) -> None:
    """探测结果写入缓存：第二次调用不再启动子进程。"""
    run = _fake_probe()
    monkeypatch.setattr("subprocess.Popen", run)
    assert runner.seccomp_available() is True
    assert runner.seccomp_available() is True
    run.assert_called_once()


# ── B. _seccomp_arch_key ────────────────────────────────────────────


@pytest.mark.parametrize("machine", ["x86_64", "amd64"])
def test_b1_x86_family_maps_to_x86_64(monkeypatch, machine: str) -> None:
    """x86_64/amd64 均映射到 x86_64 deny 表。"""
    monkeypatch.setattr("platform.machine", lambda: machine)
    assert runner._seccomp_arch_key() == "x86_64"


@pytest.mark.parametrize("machine", ["i386", "i486", "i586", "i686"])
def test_b2_i386_family_maps_to_i386(monkeypatch, machine: str) -> None:
    """i386 家族四种 machine 值均映射到 i386 deny 表。"""
    monkeypatch.setattr("platform.machine", lambda: machine)
    assert runner._seccomp_arch_key() == "i386"


@pytest.mark.parametrize("machine", ["aarch64", "arm64"])
def test_b3_arm_family_maps_to_aarch64(monkeypatch, machine: str) -> None:
    """aarch64/arm64 均映射到 aarch64 deny 表。"""
    monkeypatch.setattr("platform.machine", lambda: machine)
    assert runner._seccomp_arch_key() == "aarch64"


@pytest.mark.parametrize("machine", ["riscv64", "ppc64le", ""])
def test_b4_unknown_arch_maps_to_empty(monkeypatch, machine: str) -> None:
    """无匹配 deny 表的架构映射为空串（跳过 seccomp）。"""
    monkeypatch.setattr("platform.machine", lambda: machine)
    assert runner._seccomp_arch_key() == ""


# ── C. _expected_arch ───────────────────────────────────────────────


def test_c1_x86_64_expected_arch(monkeypatch) -> None:
    """x86_64 的期望 AUDIT_ARCH 常量为字面值 0xC000003E。"""
    monkeypatch.setattr("platform.machine", lambda: "x86_64")
    assert runner._expected_arch() == 0xC000003E


@pytest.mark.parametrize(
    "machine, expected",
    [("i386", 0x40000003), ("aarch64", 0xC00000B7)],
)
def test_c2_other_arch_expected_arch(monkeypatch, machine: str, expected: int) -> None:
    """i386/aarch64 的期望 AUDIT_ARCH 常量与字面值一致。"""
    monkeypatch.setattr("platform.machine", lambda: machine)
    assert runner._expected_arch() == expected


def test_c3_unknown_arch_expected_zero(monkeypatch) -> None:
    """未知架构的期望 arch 为 0（无匹配表时 BPF 不会误杀）。"""
    monkeypatch.setattr("platform.machine", lambda: "riscv64")
    assert runner._expected_arch() == 0


# ── D. _apply_seccomp ───────────────────────────────────────────────


def _install_seccomp_stubs(
    monkeypatch, *, available=True, arch_key="x86_64", prctl_returns=None
) -> tuple[MagicMock, list]:
    """装配 _apply_seccomp 的全部隔离桩，返回 (假 libc, 过滤器构造记录)。

    假 libc 的 prctl 按既定序列返回值；_build_seccomp_filter 包一层
    记录包装，记录 (expected_arch, deny, kill_ret) 后调真实构造。
    """
    monkeypatch.setattr(runner, "seccomp_available", lambda: available)
    monkeypatch.setattr(runner, "_seccomp_arch_key", lambda: arch_key)
    libc = MagicMock()
    libc.prctl.side_effect = list(prctl_returns or [])
    monkeypatch.setattr(ctypes, "CDLL", lambda *a, **k: libc)
    builds: list = []
    real_build = runner._build_seccomp_filter

    def recording_build(expected_arch, deny, kill_ret=0x80000000):
        builds.append((expected_arch, deny, kill_ret))
        return real_build(expected_arch, deny, kill_ret)

    monkeypatch.setattr(runner, "_build_seccomp_filter", recording_build)
    return libc, builds


def test_d1_non_linux_returns_without_probe(monkeypatch) -> None:
    """非 Linux 平台直接返回，不探测 seccomp 可用性。"""
    monkeypatch.setattr(sys, "platform", "win32")
    available = MagicMock()
    monkeypatch.setattr(runner, "seccomp_available", available)
    runner._apply_seccomp()
    available.assert_not_called()


def test_d2_unavailable_writes_stderr_and_returns(monkeypatch, capsys) -> None:
    """seccomp 不可用时写 stderr 提示并静默降级，不调 prctl。"""
    libc, builds = _install_seccomp_stubs(monkeypatch, available=False)
    runner._apply_seccomp()
    assert "seccomp 不可用" in capsys.readouterr().err
    libc.prctl.assert_not_called()
    assert builds == []


def test_d3_unknown_arch_returns_without_install(monkeypatch) -> None:
    """未知架构（无 deny 表）时直接返回，不安装空过滤器。"""
    libc, builds = _install_seccomp_stubs(monkeypatch, arch_key="riscv64")
    runner._apply_seccomp()
    libc.prctl.assert_not_called()
    assert builds == []


def test_d4_happy_path_installs_kill_process(monkeypatch) -> None:
    """成功路径：先设 no_new_privs，再以 KILL_PROCESS 安装过滤器。"""
    libc, builds = _install_seccomp_stubs(monkeypatch, prctl_returns=[0, 0])
    runner._apply_seccomp()
    assert [c.args[0] for c in libc.prctl.call_args_list] == [38, 22]
    assert libc.prctl.call_args_list[0].args[1:] == (1, 0, 0, 0)
    assert libc.prctl.call_args_list[1].args[1] == 2  # SECCOMP_MODE_FILTER
    assert len(builds) == 1
    expected_arch, deny, kill_ret = builds[0]
    assert expected_arch == 0xC000003E  # x86_64 AUDIT_ARCH 字面值
    assert deny == runner._DENY_ESCAPES["x86_64"]
    assert kill_ret == 0x80000000  # KILL_PROCESS 字面值


def test_d5_no_new_privs_failure_returns(monkeypatch) -> None:
    """no_new_privs 设置失败时直接返回，不尝试安装过滤器。"""
    libc, builds = _install_seccomp_stubs(monkeypatch, prctl_returns=[1])
    runner._apply_seccomp()
    assert libc.prctl.call_count == 1
    assert builds == []


def test_d6_einval_falls_back_to_kill_thread(monkeypatch) -> None:
    """KILL_PROCESS 安装失败且 errno 为 EINVAL 时回退到 KILL_THREAD。"""
    monkeypatch.setattr(ctypes, "get_errno", lambda: errno.EINVAL)
    libc, builds = _install_seccomp_stubs(monkeypatch, prctl_returns=[0, 1, 0])
    runner._apply_seccomp()
    assert [c.args[0] for c in libc.prctl.call_args_list] == [38, 22, 22]
    assert len(builds) == 2
    assert builds[0][2] == 0x80000000  # 首选 KILL_PROCESS
    assert builds[1][2] == 0x00000000  # 回退 KILL_THREAD 字面值
    assert builds[1][0] == 0xC000003E
    assert builds[1][1] == runner._DENY_ESCAPES["x86_64"]


def test_d7_non_einval_failure_returns_without_fallback(monkeypatch) -> None:
    """KILL_PROCESS 安装失败且 errno 非 EINVAL 时直接返回，不回退。"""
    monkeypatch.setattr(ctypes, "get_errno", lambda: errno.EPERM)
    libc, builds = _install_seccomp_stubs(monkeypatch, prctl_returns=[0, 1])
    runner._apply_seccomp()
    assert libc.prctl.call_count == 2  # 38 + 一次 22
    assert len(builds) == 1


def test_d8_fallback_failure_returns_silently(monkeypatch) -> None:
    """回退安装也失败时静默返回，不抛错（仅保留 rlimits + Landlock）。"""
    monkeypatch.setattr(ctypes, "get_errno", lambda: errno.EINVAL)
    libc, builds = _install_seccomp_stubs(monkeypatch, prctl_returns=[0, 1, 1])
    runner._apply_seccomp()  # 不抛错
    assert len(builds) == 2


def test_d9_success_does_not_consult_errno(monkeypatch) -> None:
    """安装成功时不查 errno（失败分支才需要 errno 判定回退）。"""
    libc, builds = _install_seccomp_stubs(monkeypatch, prctl_returns=[0, 0])
    get_errno = MagicMock(return_value=errno.EINVAL)
    monkeypatch.setattr(ctypes, "get_errno", get_errno)
    runner._apply_seccomp()
    get_errno.assert_not_called()
    assert len(builds) == 1
