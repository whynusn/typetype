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

import subprocess
import threading
import time
from dataclasses import dataclass

_CHUNK_BYTES = 64 * 1024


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
    """
    kwargs: dict = {
        "stdin": subprocess.PIPE,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
    }
    if pass_fds:
        kwargs["pass_fds"] = pass_fds
    proc = subprocess.Popen(args, **kwargs)
    assert (
        proc.stdin is not None and proc.stdout is not None and proc.stderr is not None
    )
    out_sink = _PipeSink(stdout_limit, keep_tail=False)
    err_sink = _PipeSink(stderr_limit, keep_tail=True)
    threads = [
        threading.Thread(
            target=_drain, args=(proc.stdout, out_sink, proc), daemon=True
        ),
        threading.Thread(
            target=_drain, args=(proc.stderr, err_sink, proc), daemon=True
        ),
        threading.Thread(
            target=_write_stdin, args=(proc.stdin, input_bytes or b""), daemon=True
        ),
    ]
    for thread in threads:
        thread.start()
    timed_out = False
    deadline = time.monotonic() + max(0.0, timeout)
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
