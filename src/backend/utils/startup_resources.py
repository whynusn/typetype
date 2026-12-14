"""启动资源预检单点（ADR-757）。

继承状态（ADR-756）之外，父进程/环境还给启动留了两处
无人判定、且都实证会咬人的资源面：

- 打开文件数软上限（RLIMIT_NOFILE）过低：加固过的服务
  管理器/容器常把软上限压到 64 甚至更低，硬上限却高得多。
  实测软上限 32 时应用虽能拉起，播种却静默少 2 个文件；
  软上限 16 时播种 111 个文件后 GLib 因建不出管道
  abort（退出 133），报错与真实原因无关。修复：在硬上限
  内把软上限抬到 4096（无特权、标准做法），硬上限本身
  就低时抬到硬上限并由调用方警告，不假装够用。
- 配置/数据目录不可写（只读文件系统、磁盘满、权限）：
  既有口径是全线降级继续运行（ADR-749 配置内存默认、
  ADR-682 历史暂存内存、字统计降级内存库），但降级
  本身无人告知——实测只读 HOME 与 512 KiB 满盘下应用
  照常拉起、控制台零输出，播种只落 37/114 个文件，
  用户只会觉得「配置/文本/记录莫名消失」。修复：启动
  时对配置与数据目录做一次真实写探针（建目录 + 写
  64 KiB 并 fsync + 删除，延迟分配的满盘也暴露），
  不可写时把目录、原因与后果明说到 stderr 后继续
  降级运行，不改变 ADR-749 的不退出政策。

仅 main 入口接线（fd 抬升在一切判定之前，写探针在
CLI/显示/单实例判定之后、Qt 导入与播种之前——
--help 不建目录、不警告）；bootstrap() 程序化调用
不改宿主进程的资源上限。任何预检失败都降级放行，
守卫本身绝不成为新的启动失败源（同 ADR-749/755 口径）。
"""

from __future__ import annotations

import os
import sys
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

__all__ = [
    "TARGET_OPEN_FILE_LIMIT",
    "WritableProbeFailure",
    "probe_writable_dirs",
    "raise_open_file_soft_limit",
]

# 稳态实测约 18 个 fd，播种/抓取/子进程并发时更高；
# 4096 是常见桌面软上限量级，抬到此处足够且不贪。
TARGET_OPEN_FILE_LIMIT = 4096

# 写探针字节数：1 字节在延迟分配/预留块的满盘上可能
# 假成功，64 KiB + fsync 让 ENOSPC 在探针期暴露。
_PROBE_BYTES = 64 * 1024


def raise_open_file_soft_limit(
    getrlimit_fn: Callable[[int], tuple[int, int]] | None = None,
    setrlimit_fn: Callable[[int, tuple[int, int]], None] | None = None,
    platform_name: str | None = None,
) -> tuple[int, int] | None:
    """在硬上限内抬升打开文件数软上限，返回 (旧值, 新值)。

    软上限已达目标、平台无 resource（Windows）、或调用
    失败时返回 None 降级。硬上限为无穷时抬到目标值；
    硬上限低于目标时只抬到硬上限（返回值让调用方判断
    是否仍过低并警告）。
    """
    platform = sys.platform if platform_name is None else platform_name
    if platform.startswith("win"):
        return None
    if getrlimit_fn is None or setrlimit_fn is None:
        try:
            import resource
        except ImportError:
            return None
        getrlimit_fn = resource.getrlimit if getrlimit_fn is None else getrlimit_fn
        setrlimit_fn = resource.setrlimit if setrlimit_fn is None else setrlimit_fn
        rlimit_nofile = resource.RLIMIT_NOFILE
        infinity = resource.RLIM_INFINITY
    else:
        rlimit_nofile = 7  # 注入假函数时仅作标识传递
        infinity = -1
    try:
        soft, hard = getrlimit_fn(rlimit_nofile)
    except (OSError, ValueError, AttributeError):
        return None
    if soft == infinity or soft >= TARGET_OPEN_FILE_LIMIT:
        return None
    ceiling = TARGET_OPEN_FILE_LIMIT if hard == infinity else hard
    new_soft = min(ceiling, TARGET_OPEN_FILE_LIMIT)
    if new_soft <= soft:
        return (soft, soft)
    try:
        setrlimit_fn(rlimit_nofile, (new_soft, hard))
    except (OSError, ValueError, AttributeError):
        return (soft, soft)
    return (soft, new_soft)


@dataclass(frozen=True)
class WritableProbeFailure:
    """一处不可写的启动目录：标签、路径与系统给出的原因。"""

    label: str
    path: Path
    reason: str


def _probe_one_dir(path: Path) -> str | None:
    """对单个目录做真实写探针，可写返回 None，否则返回原因。"""
    try:
        path.mkdir(parents=True, exist_ok=True, mode=0o700)
    except OSError as exc:
        return exc.strerror or str(exc)
    if not path.is_dir():
        return "路径不是目录"
    probe = path / f".typetype-write-probe-{os.getpid()}"
    try:
        # O_EXCL 防跟随预置符号链接写到别处；同名残留时
        # 换后缀重试一次，仍冲突按不可写报（不删他人文件）。
        for candidate in (probe, probe.with_suffix(".1")):
            try:
                fd = os.open(candidate, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                break
            except FileExistsError:
                continue
        else:
            return "写探针文件已存在"
        try:
            os.write(fd, b"\0" * _PROBE_BYTES)
            os.fsync(fd)
        finally:
            os.close(fd)
            candidate.unlink(missing_ok=True)
    except OSError as exc:
        return exc.strerror or str(exc)
    return None


def probe_writable_dirs(
    dirs: Iterable[tuple[str, Path]],
) -> tuple[WritableProbeFailure, ...]:
    """逐个探针启动目录，返回不可写清单（同目录只探一次）。

    配置与数据在 Windows/macOS 同根，去重避免同一目录
    警告两遍。探针只建目录与临时文件并立即删除，不动
    任何既有文件。
    """
    failures: list[WritableProbeFailure] = []
    seen: set[str] = set()
    for label, path in dirs:
        key = os.path.normcase(os.path.normpath(str(path)))
        if key in seen:
            continue
        seen.add(key)
        reason = _probe_one_dir(path)
        if reason is not None:
            failures.append(WritableProbeFailure(label, path, reason))
    return tuple(failures)
