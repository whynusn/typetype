"""后台任务在途去重单点（ADR-675）。

旧实现是「dict[key, Lock] + acquire/release」：release 先
``lock.release()`` 再从 dict pop 登记，两步非原子——交错下
第二者拿到同一把锁后，第一者的 pop 把第二者的登记删掉，
第三者再拿到一把新锁，同 key 两个后台刷新并发跑。

这里只用一把锁护一个在途集合：try_acquire 的「查 + 登记」与
release 的「摘除」各自原子，不存在可被击穿的中间态。
"""

from __future__ import annotations

import threading


class InflightKeys:
    """按 key 去重的在途登记：同一 key 同时只允许一个持有者。"""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._keys: set[str] = set()

    def try_acquire(self, key: str) -> bool:
        """key 不在途时登记并返回 True；在途返回 False（不排队）。"""
        with self._lock:
            if key in self._keys:
                return False
            self._keys.add(key)
            return True

    def release(self, key: str) -> None:
        """摘除登记；未登记时静默（重复 release 不抛错）。"""
        with self._lock:
            self._keys.discard(key)

    def __contains__(self, key: str) -> bool:
        with self._lock:
            return key in self._keys
