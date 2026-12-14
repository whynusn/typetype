"""继承进程状态预检单点（ADR-756，编码面续 ADR-760）。

进程从父进程继承的不只是环境变量，还有标准流与 umask，
此前都无人判定、且都实证会咬人：

- 标准流缺失：启动时 fd 0/1/2 被关闭（守护进程式拉起、
  脚本 ``1>&-``、Windows GUI 子系统无控制台），CPython
  把 ``sys.stdout`` / ``sys.stderr`` 置为 None，main 的
  ``--help`` 与错误说明直接 AttributeError 裸崩；且缺失
  的 fd 号会被随后打开的锁文件/数据库复用，print 与
  日志可能写进数据文件。修复：缺失的 fd 先以 devnull
  占位、None/已关闭的流换成 devnull 文本流，之后任何
  打开都不会再拿到 0/1/2。
- 标准流破裂管道：``typetype --help`` 的读者提前关闭
  （``| head -c0``、管道下游退出），写缓冲在退出 flush
  时抛 BrokenPipeError，解释器以 120 退出并刷
  「Exception ignored」——退出码不再表达判定结果。
  ``safe_write`` 写后立即 flush、吞掉破裂管道并把该 fd
  重定向 devnull 防退出期二次抛错，退出码由判定决定
  （help 0、未知参数 2、启动错误 1），不由读者决定。
- 标准流编码装不下中文（ADR-760）：父进程带
  ``PYTHONIOENCODING=ascii``/``cp1252``（或 Windows
  控制台代码页）拉起时，stdout 是 strict 的
  ascii/cp1252，main 的中文 ``--help`` 写出即抛
  UnicodeEncodeError 被 ``safe_write`` 吞掉——退出 0
  却零输出，静默假成功；stderr 是 backslashreplace，
  错误说明变成 ``\\u9519\\u8bef`` 转义串看不懂。
  既有 ``font_setup.ensure_utf8_stdio`` 把两流切
  UTF-8，但它在 Qt 导入后才执行，CLI/显示/单实例
  判定全在其之前。修复把同一政策提前到本单点：
  main 最前把 stdout/stderr reconfigure 为
  UTF-8 + errors="replace"（stdin 不动，worker
  协议自有口径），判定输出与后续日志同编码。
- umask 剥夺属主位：父进程 umask 含属主位（如 0o777，
  加固过的服务管理器/脚本）时，ADR-748 的目录
  mode=0o700、文件 mode=0o600 被 umask 再剥一层，
  建出 mode 000 的自有目录/文件——非 root 下播种当场
  EACCES，或下次启动读不回自己的配置。修复只清属主
  掩码位（``umask & 0o077``），组/其他掩码逐字保留：
  0o022/0o027/0o077 不变，0o777 变 0o077（仍全私有）。
  Windows 无 POSIX 权限位语义，不动。

仅 main 入口在一切之前调用（worker 分发、locale 自重启、
CLI/显示/单实例判定之前）；bootstrap() 程序化调用不改
宿主进程的流与 umask。任何修复失败都降级放行，守卫
本身绝不成为新的启动失败源（同 ADR-749/755 口径）。
"""

from __future__ import annotations

import os
import sys
from collections.abc import Callable
from typing import TextIO

__all__ = [
    "ensure_inherited_process_state",
    "ensure_standard_streams",
    "ensure_utf8_output_streams",
    "normalize_umask",
    "safe_write",
]

_STREAMS = ((0, "stdin", "r"), (1, "stdout", "w"), (2, "stderr", "w"))


def _fd_is_open(fd: int) -> bool:
    try:
        os.fstat(fd)
    except OSError:
        return False
    return True


def _occupy_fd(fd: int) -> bool:
    """以 devnull 占位缺失的标准 fd，防后续打开复用 0/1/2。"""
    try:
        devnull_fd = os.open(os.devnull, os.O_RDWR)
    except OSError:
        return False
    try:
        if devnull_fd != fd:
            os.dup2(devnull_fd, fd)
            os.close(devnull_fd)
    except OSError:
        try:
            os.close(devnull_fd)
        except OSError:
            pass
        return False
    return True


def ensure_standard_streams() -> tuple[str, ...]:
    """修复缺失的标准流，返回被修复的流名。

    流为 None（fd 启动时已关闭 / 无控制台）或已关闭时，
    先占位对应 fd（若缺失），再换上 devnull 文本流；
    完好的流逐字不动。修复失败的流保持原样降级。
    """
    repaired: list[str] = []
    for fd, name, mode in _STREAMS:
        stream = getattr(sys, name, None)
        if stream is not None and not getattr(stream, "closed", False):
            if _fd_is_open(fd):
                continue
        if not _fd_is_open(fd):
            _occupy_fd(fd)
        try:
            # os.open+fdopen 而非裸 open：读面门禁（ADR-747）
            # 只许 open_regular_file 与自带 flags 的低层调用；
            # devnull 是字符设备，本就不能走普通文件预检。
            devnull_fd = os.open(os.devnull, os.O_RDWR)
            replacement = os.fdopen(
                devnull_fd, mode, encoding="utf-8", errors="replace"
            )
        except OSError:
            continue
        setattr(sys, name, replacement)
        repaired.append(name)
    return tuple(repaired)


def safe_write(stream: TextIO | None, text: str) -> bool:
    """把判定结果写到标准流；读者已走时静默吞掉。

    写后立即 flush，让破裂管道在此处暴露而不是拖到
    解释器退出 flush 变成退出码 120。失败时把该 fd
    重定向 devnull，避免退出期二次抛错。返回是否送达；
    调用方的退出码不依赖送达与否。
    """
    if not text:
        return True
    if stream is None:
        return False
    try:
        stream.write(text)
        stream.flush()
        return True
    except (BrokenPipeError, OSError, ValueError, AttributeError):
        pass
    try:
        fd = stream.fileno()
        devnull_fd = os.open(os.devnull, os.O_WRONLY)
        try:
            os.dup2(devnull_fd, fd)
        finally:
            os.close(devnull_fd)
    except (OSError, ValueError, AttributeError):
        pass
    return False


def normalize_umask(
    umask_fn: Callable[[int], int] | None = None,
    platform_name: str | None = None,
) -> tuple[int, int] | None:
    """清掉 umask 的属主掩码位，返回 (旧值, 新值)。

    组/其他掩码逐字保留（私有口径不放宽）；Windows 与
    调用失败返回 None 降级。读当前值须先设一个值：
    先设 0o077（全私有，中间态安全）拿到旧值，再设
    归一化结果——单线程启动期、任何文件创建之前调用，
    中间态无人观察。
    """
    platform = sys.platform if platform_name is None else platform_name
    if platform.startswith("win"):
        return None
    fn = os.umask if umask_fn is None else umask_fn
    try:
        old = fn(0o077)
        new = old & 0o077
        if new != 0o077:
            fn(new)
    except (OSError, AttributeError):
        return None
    return (old, new)


def ensure_utf8_output_streams(
    streams: tuple[tuple[str, TextIO | None], ...] | None = None,
) -> tuple[str, ...]:
    """把 stdout/stderr 切到 UTF-8（ADR-760），返回切过的流名。

    与 ``font_setup.ensure_utf8_stdio`` 同政策（UTF-8 +
    errors="replace"），但提前到 main 最前：CLI/显示/
    单实例判定输出全是中文，继承的 ascii/cp1252 流
    装不下时 ``--help`` 静默零输出、错误说明变
    backslashreplace 转义串。stdin 不动（worker 协议
    自有口径）；无 reconfigure（StringIO 等）或切换
    失败的流保持原样降级，守卫绝不成为启动失败源。
    """
    targets = (
        (("stdout", sys.stdout), ("stderr", sys.stderr)) if streams is None else streams
    )
    switched: list[str] = []
    for name, stream in targets:
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (ValueError, OSError, AttributeError):
            continue
        switched.append(name)
    return tuple(switched)


def ensure_inherited_process_state() -> None:
    """main 入口最前调用：标准流占位 + 输出编码 + umask。"""
    ensure_standard_streams()
    ensure_utf8_output_streams()
    normalize_umask()
