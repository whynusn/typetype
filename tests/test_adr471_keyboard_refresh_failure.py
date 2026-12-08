"""ADR-471（收口 ADR-470 已知局限两项）：

- 扫描失败时 QML 展示失败文案：失败信号 keyboardDevicesRefreshFailed
  已带文案，接错误行（_refreshErrorMessage + refreshErrorText，见
  tests/test_qml_no_labels_pass3_remaining.py 的 I14 静态契约）。
- _resolve_cache 类级 dict 跨线程无锁共享：加 _resolve_cache_lock，
  _resolve_stable_path 整段解析持锁，get-then-set 原子化。

本文件只测后端锁行为；QML 接线由静态契约测试锁死，失败信号本身
（抛错发 keyboardDevicesRefreshFailed、带“操作失败”前缀、守卫清零）
已由 tests/test_adr470_keyboard_refresh_worker.py 覆盖。
"""

import threading
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from src.backend.integration.global_key_listener import GlobalKeyListener


def test_resolve_cache_lock_is_threading_lock() -> None:
    """类级缓存锁存在且为 threading.Lock（worker 扫描与 GUI 线程共用）。

    threading.Lock 是工厂函数、本身不是类型，用“与新建锁同类型”断言。
    """
    assert type(GlobalKeyListener._resolve_cache_lock) is type(threading.Lock())


def test_resolve_stable_path_blocks_while_cache_lock_held() -> None:
    """解析整段持锁：主线程持锁时，另一线程的解析不返回；放锁后返回。"""
    lock = GlobalKeyListener._resolve_cache_lock
    path = "/dev/input/event471-lock-test"
    lock.acquire()
    try:
        done = threading.Event()
        result: list[str] = []

        def _resolve() -> None:
            result.append(GlobalKeyListener._resolve_stable_path(path))
            done.set()

        worker = threading.Thread(target=_resolve, daemon=True)
        worker.start()
        assert not done.wait(timeout=0.5), "持锁期间解析不应返回"
    finally:
        lock.release()
    assert done.wait(timeout=5.0), "放锁后解析应返回"
    worker.join(timeout=5.0)
    # 本机无 /dev/input/by-id，解析回退到原路径。
    assert result == [path]


def test_resolve_stable_path_concurrent_same_path_consistent() -> None:
    """多线程同时解析同一路径：结果唯一、缓存只有一条记录，无异常。"""
    path = "/dev/input/event471-concurrent"
    target = "/dev/input/by-id/usb-Test471-event-kbd"
    with (
        patch("os.path.isdir", return_value=True),
        patch("os.listdir", return_value=["usb-Test471-event-kbd"]),
        patch("os.path.islink", return_value=True),
        patch(
            "os.path.realpath",
            side_effect=lambda p: path if p in (path, target) else p,
        ),
    ):
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(
                pool.map(
                    lambda _: GlobalKeyListener._resolve_stable_path(path),
                    range(64),
                )
            )
    assert set(results) == {target}
    assert GlobalKeyListener._resolve_cache.get(path) == target


def test_resolve_stable_path_concurrent_distinct_paths_isolated() -> None:
    """多线程同时解析不同路径：各回各的 by-id 目标，不串缓存。"""
    paths = [f"/dev/input/event471-d{i}" for i in range(4)]
    targets = [f"/dev/input/by-id/usb-Test471-d{i}" for i in range(4)]
    basenames = [f"usb-Test471-d{i}" for i in range(4)]
    mapping = {t: p for p, t in zip(paths, targets)}
    mapping.update({p: p for p in paths})
    with (
        patch("os.path.isdir", return_value=True),
        patch("os.listdir", return_value=basenames),
        patch("os.path.islink", return_value=True),
        patch("os.path.realpath", side_effect=lambda p: mapping.get(p, p)),
    ):
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(GlobalKeyListener._resolve_stable_path, paths * 8))
    assert results == targets * 8
    for path, target in zip(paths, targets):
        assert GlobalKeyListener._resolve_cache.get(path) == target
