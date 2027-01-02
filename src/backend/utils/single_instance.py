"""单实例守卫单点（ADR-755）。

多进程同库并发不在支持范围（ADR-132 字统计导出、ADR-656
双开写同一临时文件），但此前没有任何守卫：同一配置目录
双开两个实例都正常拉起，各自持有键盘监听、后台更新检查
与会话暂存，退出 flush 互相覆盖。本模块在 Qt 导入与
播种之前以配置目录下的 ``instance.lock`` 排他文件锁判定：

- 拿到锁：正常启动，锁持有到进程退出（OS 随句柄关闭
  释放，崩溃不留死锁；锁文件本身不删，删文件有
  「旧持有者未退、新文件已被他人锁」竞态）。
- 锁被他人持有：返回 None，调用方说明后退出，不播种、
  不拉第二个 GUI。
- 锁不可用（目录不可建、文件不可开、平台无锁原语等
  IO 失败）：降级放行——守卫本身绝不成为新的启动失败
  源（同 ADR-749 写失败降级口径）。
- ``TYPETYPE_ALLOW_MULTIPLE_INSTANCES=1`` 显式放行多开
  （开发/对照调试）；换 XDG/APPDATA 配置目录本来就是
  独立实例，不受影响。

不导入 Qt；仅 main 入口接线，bootstrap()
程序化调用（ui_probe/测试）不受影响。
"""

from __future__ import annotations

import os
import stat
from pathlib import Path
from typing import IO

from .file_lock import try_lock_file_exclusive

__all__ = ["ALLOW_MULTIPLE_ENV", "InstanceLock", "acquire_instance_lock"]

ALLOW_MULTIPLE_ENV = "TYPETYPE_ALLOW_MULTIPLE_INSTANCES"

_TRUTHY = frozenset({"1", "true", "yes", "on"})


class InstanceLock:
    """已取得（或降级放行）的单实例锁句柄。

    ``held`` 为真表示真的持有了排他锁；降级放行时为假，
    close() 无操作。句柄须由调用方持有到进程退出。
    """

    def __init__(self, handle: IO[str] | None) -> None:
        self._handle = handle

    @property
    def held(self) -> bool:
        return self._handle is not None

    def close(self) -> None:
        handle, self._handle = self._handle, None
        if handle is not None:
            try:
                handle.close()
            except Exception:  # noqa: BLE001 - 关闭失败不阻断退出
                pass

    def __enter__(self) -> InstanceLock:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


def acquire_instance_lock(
    lock_path: Path | None,
    env: dict[str, str] | None = None,
) -> InstanceLock | None:
    """尝试取得单实例锁。

    返回 InstanceLock 表示可以启动（held 区分真持锁与
    降级放行）；返回 None 表示已有实例在运行。lock_path
    为 None（配置目录不可解析）时降级放行，后续播种按
    既有口径报错，不在此提前改变失败面。
    """
    environ = os.environ if env is None else env
    if environ.get(ALLOW_MULTIPLE_ENV, "").strip().lower() in _TRUTHY:
        return InstanceLock(None)
    if lock_path is None:
        return InstanceLock(None)
    try:
        lock_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600)
    except OSError:
        return InstanceLock(None)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            # 锁路径被 FIFO/设备等特殊文件占位（ADR-747 口径）：
            # 不在其上加锁，降级放行而不是挂死或误判已运行。
            os.close(fd)
            return InstanceLock(None)
        handle = os.fdopen(fd, "r+", encoding="utf-8")
    except OSError:
        try:
            os.close(fd)
        except OSError:
            pass
        return InstanceLock(None)
    outcome = try_lock_file_exclusive(handle)
    if outcome is False:
        handle.close()
        return None
    if outcome is None:
        handle.close()
        return InstanceLock(None)
    try:
        # 写入持有者 pid 供排障（best-effort，写失败不影响持锁）
        handle.seek(0)
        handle.truncate()
        handle.write(f"{os.getpid()}\n")
        handle.flush()
    except OSError:
        pass
    return InstanceLock(handle)
