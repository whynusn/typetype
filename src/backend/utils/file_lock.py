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

import copy
import math
import os
import stat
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

__all__ = [
    "lock_file_exclusive",
    "merge_changed",
    "sidecar_lock",
    "try_lock_file_exclusive",
]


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
    # ADR-723：fileno 毒化（str / bool / 负数 / 抛任意异常）
    # 与锁不可用同级降级，绝不裸崩进读写主流程。
    try:
        fileno = f.fileno()
        if isinstance(fileno, bool) or not isinstance(fileno, int) or fileno < 0:
            return
        if fcntl is not None:
            fcntl.flock(fileno, fcntl.LOCK_EX)
        elif msvcrt is not None:
            f.seek(0)
            msvcrt.locking(fileno, msvcrt.LK_LOCK, 1)
    except Exception:  # noqa: BLE001 - 锁降级口径
        pass  # 锁不可用时降级，不阻断读写


def try_lock_file_exclusive(f: IO[str]) -> bool | None:
    """非阻塞试锁（ADR-755 单实例守卫用）：True 拿到，False
    被他人持有，None 锁不可用（毒化 fileno/无锁原语/非冲突
    错误）。与 lock_file_exclusive 同一平台口径：POSIX
    flock LOCK_EX|LOCK_NB，Windows msvcrt LK_NBLCK 先
    seek(0) 锁第 0 字节，锁冲突抛 EACCES/EDEADLOCK。
    生产面加锁站点只许在本模块（test_no_bare_fcntl_lock_sites）。
    """
    try:
        fileno = f.fileno()
    except Exception:  # noqa: BLE001 - 毒化句柄同锁不可用降级
        return None
    if isinstance(fileno, bool) or not isinstance(fileno, int) or fileno < 0:
        return None
    if fcntl is not None:
        try:
            fcntl.flock(fileno, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
        except OSError:
            return None
        return True
    if msvcrt is not None:  # pragma: no cover - Windows 平台分支
        import errno

        try:
            f.seek(0)
            msvcrt.locking(fileno, msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            if exc.errno in (errno.EACCES, errno.EDEADLOCK):
                return False
            return None
        return True
    return None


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
    # ADR-723：target 形状先校验（str 认，容器 / int fd /
    # 空名拒绝），校验失败不建目录、不建锁文件。
    if isinstance(target, str) and target and len(target) <= 4096:
        target = Path(target)
    if not isinstance(target, Path) or not target.name or "\x00" in str(target):
        raise ValueError(f"锁目标非法: {type(target).__name__}")
    resolved = resolve_write_target(target)
    resolved.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    lock_path = resolved.with_name(resolved.name + ".lock")
    # ADR-747：锁路径被预置特殊文件（FIFO/目录/设备）时不打开
    # 它——按锁不可用降级无锁（与 lock_file_exclusive 同口径），
    # 读写主流程不被锁文件形态挂死或打崩。
    try:
        lock_stat = lock_path.stat()
    except OSError:
        lock_stat = None
    if lock_stat is not None and not stat.S_ISREG(lock_stat.st_mode):
        yield resolved
        return
    # ADR-748：锁文件新建即 0o600，不吃 umask 022 的全员可读
    # （空文件无内容，但与数据文件同目录同口径）。
    lock_fd = os.open(lock_path, os.O_CREAT | os.O_RDWR | os.O_APPEND, 0o600)
    with os.fdopen(lock_fd, "a+", encoding="utf-8", newline="\n") as f:
        lock_file_exclusive(f)
        yield resolved


_MISSING = object()

# ADR-723：merge_changed 收口——结果深拷贝（不再别名
# existing / new，调用方改结果不回写磁盘快照与 baseline）；
# 深嵌套迭代处理不 RecursionError；NaN 与 NaN 判等（未改
# 不误判变更覆盖他方修改）；bool 与 int 不判等（JSON 语义）。
_MAX_MERGE_DEPTH = 512


def _deep_copy(value: object) -> object:
    """迭代深拷贝 dict / list / tuple（环安全），标量原样。

    非 JSON 容器对象走 copy.deepcopy，失败回原值（不裸崩）。
    """
    if value is _MISSING or isinstance(
        value, (str, int, float, bool, type(None), bytes)
    ):
        return value
    if not isinstance(value, (dict, list)):
        try:
            return copy.deepcopy(value)
        except Exception:  # noqa: BLE001
            return value
    memo: dict[int, object] = {}
    root_copy: object = {} if isinstance(value, dict) else []
    memo[id(value)] = root_copy
    stack: list[tuple[object, object]] = [(value, root_copy)]
    while stack:
        source, target = stack.pop()
        items = source.items() if isinstance(source, dict) else enumerate(source)  # type: ignore[union-attr]
        for key, item in items:  # type: ignore[union-attr]
            if isinstance(item, (dict, list)):
                existing_copy = memo.get(id(item))
                if existing_copy is None:
                    existing_copy = {} if isinstance(item, dict) else []
                    memo[id(item)] = existing_copy
                    stack.append((item, existing_copy))
                copied = existing_copy
            elif isinstance(item, (str, int, float, bool, type(None), bytes)):
                copied = item
            else:
                try:
                    copied = copy.deepcopy(item)
                except Exception:  # noqa: BLE001
                    copied = item
            if isinstance(target, dict):
                target[key] = copied
            else:
                target.append(copied)  # type: ignore[union-attr]
    return root_copy


def _deep_equal(left: object, right: object) -> bool:
    """迭代深判等：NaN==NaN、bool≠int、环安全、深嵌套不崩。"""
    stack: list[tuple[object, object]] = [(left, right)]
    seen: set[tuple[int, int]] = set()
    while stack:
        a, b = stack.pop()
        if a is b:
            continue
        if isinstance(a, bool) or isinstance(b, bool):
            if not (isinstance(a, bool) and isinstance(b, bool) and a == b):
                return False
            continue
        if isinstance(a, float) and isinstance(b, float):
            if math.isnan(a) and math.isnan(b):
                continue
            if a != b:
                return False
            continue
        if isinstance(a, dict) and isinstance(b, dict):
            if len(a) != len(b):
                return False
            pair = (id(a), id(b))
            if pair in seen:
                continue
            seen.add(pair)
            for key in a:
                if key not in b:
                    return False
                stack.append((a[key], b[key]))
            continue
        if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
            if type(a) is not type(b) or len(a) != len(b):
                return False
            pair = (id(a), id(b))
            if pair in seen:
                continue
            seen.add(pair)
            stack.extend(zip(a, b, strict=True))
            continue
        try:
            if a != b:
                return False
        except Exception:  # noqa: BLE001 - 毒化 __eq__ 按不等
            return False
    return True


def merge_changed(existing: object, baseline: object, new: object) -> object:
    """三方合并（ADR-678）：只把本实例相对 baseline 改过的值写盘。

    new 与 baseline 相同（本实例没动过）→ 沿用磁盘现值 existing，
    另一进程在此期间的修改不被启动时快照覆盖。三方都是 dict 时
    逐键递归（段内不同字段可并存）；列表与标量整值判定。键的
    增删同口径：本实例删掉的键（baseline 有、new 无）从结果
    移除；磁盘独有键（未知字段 / 他方新增）保留。磁盘缺键由
    本实例值补齐，与旧整份写入的补全口径一致。

    ADR-723：迭代实现（深 2000 不 RecursionError）、结果
    深拷贝不别名任一入参、NaN 未改不误判变更。
    """
    # 显式栈模拟递归：(existing, baseline, new, depth, 收集器)
    # 收集器是 (父 dict, 键) 或 None（根结果）。
    root_holder: list[object] = [_MISSING]
    stack: list[tuple[object, object, object, int, tuple[dict, object] | None]] = [
        (existing, baseline, new, 0, None)
    ]
    while stack:
        cur_existing, cur_baseline, cur_new, depth, slot = stack.pop()

        def emit(value: object, slot=slot) -> None:
            if slot is None:
                root_holder[0] = value
            elif value is not _MISSING:
                slot[0][slot[1]] = value

        if (
            depth < _MAX_MERGE_DEPTH
            and isinstance(cur_existing, dict)
            and isinstance(cur_baseline, dict)
            and isinstance(cur_new, dict)
        ):
            result: dict = {}
            emit(result)
            keys: list[object] = []
            seen_keys: set[object] = set()
            for source in (cur_existing, cur_baseline, cur_new):
                for key in source:
                    if key not in seen_keys:
                        seen_keys.add(key)
                        keys.append(key)
            for key in reversed(keys):
                stack.append(
                    (
                        cur_existing.get(key, _MISSING),
                        cur_baseline.get(key, _MISSING),
                        cur_new.get(key, _MISSING),
                        depth + 1,
                        (result, key),
                    )
                )
            continue
        if cur_existing is _MISSING:
            emit(_deep_copy(cur_new))
        elif _deep_equal(cur_new, cur_baseline):
            emit(_deep_copy(cur_existing))
        else:
            emit(_deep_copy(cur_new))
    return root_holder[0]
