"""跨进程文件锁 + JSON store 三方合并单点（ADR-679）。

ADR-650/678 先在 runtime_config 内长出旁路锁与三方合并；ADR-679
把同一口径推广到其余 JSON store（历史/总字数/进度/偏好/源状态
等）时下沉到本叶子模块，任何层可导入：

- ``lock_file_exclusive``：跨平台排他文件锁，失败静默降级无锁。
- ``sidecar_lock``：锁加在同目录 ``<name>.lock`` 旁路文件上，
  目标文件全程不被打开，锁持有到临界区结束（读-合并-replace
  全程）；目标是符号链接时锁与读写走真实目标（链接与真实路径
  两条入口同一把锁，隔离改名也不误伤链接本身）。
- ``merge_changed``：三方合并——只把本实例相对 baseline 改过
  的值写盘，他方期间修改与未知字段保留。baseline 为本实例
  加载/上次保存的快照。
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import IO

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows 平台分支，见 ADR-558
    fcntl = None  # Windows 无 fcntl，改走 msvcrt（ADR-650）

try:
    import msvcrt
except ImportError:  # pragma: no cover - 非 Windows 平台分支，见 ADR-650
    msvcrt = None  # POSIX 无 msvcrt，改走 fcntl

from .atomic_write import resolve_write_target

__all__ = ["lock_file_exclusive", "merge_changed", "sidecar_lock"]


def lock_file_exclusive(f: IO[str]) -> None:
    """跨平台排他文件锁，失败静默降级为无锁（ADR-650）。

    POSIX 走 fcntl.flock（咨询锁，按 open file description 互斥，
    同进程两线程亦串行；lockf 的 POSIX 记录锁同进程不互斥且
    关任一 fd 即释放，ADR-678 改）；Windows 走 msvcrt.locking——此前
    Windows 上 fcntl 缺失即完全无锁，并发写 config.json 的
    「读-合并-写」临界区裸奔。msvcrt 锁的是当前文件指针起的字节
    区间，先 seek(0) 保证各进程锁同一区间（第 0 字节，空文件亦可
    锁）；LK_LOCK 重试约 10 秒仍拿不到抛 OSError，与 fcntl 失败
    同级降级。锁随句柄关闭释放，两平台一致，调用方无需显式解锁。
    """
    try:
        if fcntl is not None:
            fcntl.flock(f.fileno(), fcntl.LOCK_EX)
        elif msvcrt is not None:
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_LOCK, 1)
    except (OSError, AttributeError):
        pass  # 锁不可用时降级，不阻断读写


@contextmanager
def sidecar_lock(target: Path) -> Iterator[Path]:
    """旁路锁文件持锁至临界区结束（ADR-678），yield 真实目标。

    旧口径把锁加在目标文件本身的句柄上，commit 前为绕 Windows
    「不能替换被打开的文件」先 close——锁随句柄关闭释放，注释
    声称的「replace 在持锁范围内」并不成立，读-合并-replace
    之间仍有 lost-update 窗口。锁改加在同目录 ``<name>.lock``
    旁路文件上：目标文件全程不被打开，锁可一直持有到 replace
    落盘。目标是符号链接时锁与读写都走真实目标。
    """
    resolved = resolve_write_target(target)
    resolved.parent.mkdir(parents=True, exist_ok=True)
    lock_path = resolved.with_name(resolved.name + ".lock")
    with lock_path.open("a+", encoding="utf-8") as f:
        lock_file_exclusive(f)
        yield resolved


_MISSING = object()


def merge_changed(existing: object, baseline: object, new: object) -> object:
    """三方合并（ADR-678）：只把本实例相对 baseline 改过的值写盘。

    new 与 baseline 相同（本实例没动过）→ 沿用磁盘现值 existing，
    另一进程在此期间的修改不被启动时快照覆盖。三方都是 dict 时
    逐键递归（段内不同字段可并存）；列表与标量整值判定。键的
    增删同口径：本实例删掉的键（baseline 有、new 无）从结果
    移除；磁盘独有键（未知字段 / 他方新增）保留。磁盘缺键由
    本实例值补齐，与旧整份写入的补全口径一致。
    """
    if (
        isinstance(existing, dict)
        and isinstance(baseline, dict)
        and isinstance(new, dict)
    ):
        result: dict = {}
        for key in existing.keys() | baseline.keys() | new.keys():
            merged = merge_changed(
                existing.get(key, _MISSING),
                baseline.get(key, _MISSING),
                new.get(key, _MISSING),
            )
            if merged is not _MISSING:
                result[key] = merged
        return result
    if existing is _MISSING:
        return new
    if new == baseline:
        return existing
    return new
