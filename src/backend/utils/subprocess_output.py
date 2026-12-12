"""子进程输出有界读取单点（ADR-669）。

此前各子进程面用 ``subprocess.run(capture_output=True)`` 或
``Popen.communicate()`` 全量读入 stdout/stderr 后才查上限：
L3 脚本的 ``STDOUT_MAX_BYTES`` 检查在 ``communicate()`` 返回
之后，stderr 更是无上限。探针实测子进程 0.69s 写出 256 MiB，
父进程 RSS 涨到 524 MiB；脚本执行超时 30s，恶意或失控脚本
可在超时前把数 GiB 灌进主进程内存（``RLIMIT_FSIZE`` 不管
管道）。上限检查在全量物化之后等于没有上限。

本模块是全部子进程输出面的收口：边读边计字节，stdout 超限
立即 kill 子进程（结果本就会被拒绝，不必等它写完）；stderr
超限只保留尾部（异常摘要取最后一行）并继续排空丢弃，不因
stderr 刷屏改变成功语义。总时长 deadline 到期同样 kill 并
收尸，stdin 由独立线程写入防管道写阻塞。读线程用
``read1`` 逐原始块读，跨平台（Windows 管道不支持 select）。
"""

from __future__ import annotations

import math
import os
import subprocess
import threading
import time
from dataclasses import dataclass
from typing import Any

_CHUNK_BYTES = 64 * 1024
# ADR-723：参数封顶（合法调用方：timeout ≤30s、limit ≤32MiB、
# input ≤1MiB 量级），毒化界限不变无界。
_MAX_TIMEOUT_S = 86_400.0
_MAX_LIMIT_BYTES = 64 * 1024 * 1024
_MAX_INPUT_BYTES = 64 * 1024 * 1024
_MAX_ARGS = 10_000
_MAX_ARG_CHARS = 1_000_000
_MAX_PASS_FDS = 1024


@dataclass(frozen=True)
class BoundedResult:
    """有界子进程运行结果；stdout/stderr 为保留下来的字节。"""

    returncode: int
    stdout: bytes
    stderr: bytes
    stdout_overflow: bool = False
    stderr_overflow: bool = False
    timed_out: bool = False


class _PipeSink:
    """单路管道的有界收集：head 保留（stdout）或 tail 保留（stderr）。"""

    def __init__(self, limit: int, *, keep_tail: bool) -> None:
        self.limit = max(0, limit)
        self.keep_tail = keep_tail
        self.buf = bytearray()
        self.overflow = False
        self.error: OSError | None = None

    def feed(self, chunk: bytes) -> bool:
        """收一块；返回 True 表示 head 模式已超限、应 kill 子进程。"""
        if self.keep_tail:
            if len(chunk) >= self.limit:
                if len(chunk) > self.limit or self.buf:
                    self.overflow = True
                self.buf = (
                    bytearray(chunk[-self.limit :]) if self.limit else bytearray()
                )
            else:
                self.buf += chunk
                excess = len(self.buf) - self.limit
                if excess > 0:
                    self.overflow = True
                    del self.buf[:excess]
            return False
        room = self.limit - len(self.buf)
        if len(chunk) > room:
            self.overflow = True
            if room > 0:
                self.buf += chunk[:room]
            return True
        self.buf += chunk
        return False


def _drain(stream, sink: _PipeSink, proc: subprocess.Popen) -> None:
    try:
        while True:
            chunk = stream.read1(_CHUNK_BYTES)
            if not chunk:
                return
            if sink.feed(chunk):
                try:
                    proc.kill()
                except OSError:
                    pass
                # kill 后继续排空到 EOF，防子进程写管道阻塞无法退出。
    except (OSError, ValueError) as exc:  # ValueError: 流已被关闭
        sink.error = exc if isinstance(exc, OSError) else OSError(str(exc))


def _write_stdin(stream, payload: bytes) -> None:
    try:
        stream.write(payload)
        stream.flush()
    except (OSError, ValueError):
        pass  # 子进程已退出/关 stdin：与 communicate 的 BrokenPipe 口径一致
    finally:
        try:
            stream.close()
        except (OSError, ValueError):
            pass


def _validate_args(args: Any) -> list:
    """args 校验（ADR-723）：spawn 前拒绝，str 不逐字当命令。"""
    if isinstance(args, (str, bytes)) or not isinstance(args, (list, tuple)):
        raise TypeError("run_bounded args must be a list/tuple of str/bytes/PathLike")
    if not args or len(args) > _MAX_ARGS:
        raise ValueError("run_bounded args must be non-empty and bounded")
    clean: list = []
    for arg in args:
        if isinstance(arg, os.PathLike):
            arg = os.fspath(arg)
        if not isinstance(arg, (str, bytes)):
            raise TypeError("run_bounded args items must be str/bytes/PathLike")
        if len(arg) > _MAX_ARG_CHARS:
            raise ValueError("run_bounded arg too long")
        if isinstance(arg, str) and "\x00" in arg:
            raise ValueError("run_bounded arg contains NUL")
        if isinstance(arg, bytes) and b"\x00" in arg:
            raise ValueError("run_bounded arg contains NUL")
        clean.append(arg)
    return clean


def _validate_timeout(timeout: Any) -> float:
    """timeout 校验：只认有限非 bool 数值，封顶，负数钳 0。"""
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
        raise TypeError("run_bounded timeout must be a finite number")
    value = float(timeout)
    if not math.isfinite(value):
        raise ValueError("run_bounded timeout must be finite")
    return min(max(value, 0.0), _MAX_TIMEOUT_S)


def _validate_limit(limit: Any, name: str) -> int:
    """输出上限校验：只认非负整数值，封顶（NaN 不再全 overflow）。"""
    if isinstance(limit, bool):
        raise TypeError(f"run_bounded {name} must be a non-negative integer")
    if isinstance(limit, float):
        if not math.isfinite(limit) or not limit.is_integer():
            raise ValueError(f"run_bounded {name} must be a non-negative integer")
        limit = int(limit)
    if not isinstance(limit, int) or limit < 0:
        raise ValueError(f"run_bounded {name} must be a non-negative integer")
    return min(limit, _MAX_LIMIT_BYTES)


def _validate_input(input_bytes: Any) -> bytes:
    """stdin 校验：str 不静默丢弃，spawn 前拒绝。"""
    if input_bytes is None:
        return b""
    if isinstance(input_bytes, (bytes, bytearray, memoryview)):
        payload = bytes(input_bytes)
    else:
        raise TypeError("run_bounded input_bytes must be bytes-like or None")
    if len(payload) > _MAX_INPUT_BYTES:
        raise ValueError("run_bounded input_bytes too large")
    return payload


def _validate_pass_fds(pass_fds: Any) -> tuple[int, ...]:
    """pass_fds 校验：只认 int 序列，str 不逐字当 fd。"""
    if isinstance(pass_fds, (str, bytes)) or not isinstance(pass_fds, (list, tuple)):
        raise TypeError("run_bounded pass_fds must be a tuple/list of int")
    if len(pass_fds) > _MAX_PASS_FDS:
        raise ValueError("run_bounded pass_fds too many")
    for fd in pass_fds:
        if isinstance(fd, bool) or not isinstance(fd, int) or fd < 0:
            raise TypeError("run_bounded pass_fds items must be non-negative int")
    return tuple(pass_fds)


def run_bounded(
    args: list[str],
    *,
    timeout: float,
    stdout_limit: int,
    stderr_limit: int,
    input_bytes: bytes | None = None,
    pass_fds: tuple[int, ...] = (),
) -> BoundedResult:
    """运行子进程并有界收集输出；启动失败抛 OSError（同 subprocess.run）。

    stdout 超 ``stdout_limit`` 字节即 kill 并置 ``stdout_overflow``；
    stderr 超 ``stderr_limit`` 只留尾部并置 ``stderr_overflow``，
    继续排空不 kill。总时长超 ``timeout`` kill 并置 ``timed_out``。
    管道读错误以 OSError 抛出（同 communicate 通信失败口径）。
    ADR-723：全部参数在 spawn 前校验——毒化 timeout/limit/
    input/args/pass_fds 抛 TypeError/ValueError 且子进程
    根本不启动（旧口径 spawn 后才在读线程/等待处裸崩，
    args=str 逐字当命令、input str 静默丢弃）。
    """
    clean_args = _validate_args(args)
    clean_timeout = _validate_timeout(timeout)
    clean_stdout_limit = _validate_limit(stdout_limit, "stdout_limit")
    clean_stderr_limit = _validate_limit(stderr_limit, "stderr_limit")
    clean_input = _validate_input(input_bytes)
    clean_pass_fds = _validate_pass_fds(pass_fds)
    kwargs: dict = {
        "stdin": subprocess.PIPE,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
    }
    if clean_pass_fds:
        kwargs["pass_fds"] = clean_pass_fds
    proc = subprocess.Popen(clean_args, **kwargs)
    assert (
        proc.stdin is not None and proc.stdout is not None and proc.stderr is not None
    )
    out_sink = _PipeSink(clean_stdout_limit, keep_tail=False)
    err_sink = _PipeSink(clean_stderr_limit, keep_tail=True)
    threads = [
        threading.Thread(
            target=_drain, args=(proc.stdout, out_sink, proc), daemon=True
        ),
        threading.Thread(
            target=_drain, args=(proc.stderr, err_sink, proc), daemon=True
        ),
        threading.Thread(
            target=_write_stdin, args=(proc.stdin, clean_input), daemon=True
        ),
    ]
    for thread in threads:
        thread.start()
    timed_out = False
    deadline = time.monotonic() + clean_timeout
    try:
        proc.wait(timeout=max(0.0, deadline - time.monotonic()))
    except subprocess.TimeoutExpired:
        timed_out = True
        try:
            proc.kill()
        except OSError:
            pass
        proc.wait()
    for thread in threads:
        thread.join(timeout=5.0)
    for stream in (proc.stdout, proc.stderr):
        try:
            stream.close()
        except (OSError, ValueError):
            pass
    if out_sink.error is not None:
        raise out_sink.error
    if err_sink.error is not None:
        raise err_sink.error
    return BoundedResult(
        returncode=proc.returncode if proc.returncode is not None else -1,
        stdout=bytes(out_sink.buf),
        stderr=bytes(err_sink.buf),
        stdout_overflow=out_sink.overflow,
        stderr_overflow=err_sink.overflow,
        timed_out=timed_out,
    )
