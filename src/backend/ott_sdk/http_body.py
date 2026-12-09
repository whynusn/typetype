"""远程响应体有界读取（ADR-663，零依赖内联）。

``ott_sdk`` 是零依赖纯核心，不能导入 ``utils.http_body``，
同口径在此内联：urllib 响应只读 ``上限 + 1`` 字节，超限
返回 ``None``，不把整份远端 body 先读进内存再查大小
（此前 ``response.read()`` 无参全量，注册表 1 MB / 条目
上限都只是事后丢弃）。``max_bytes <= 0`` 回落默认上限，
远程响应不再有无上限形态。
"""

from __future__ import annotations

from typing import Any

__all__ = ["DEFAULT_MAX_RESPONSE_BYTES", "read_limited"]

DEFAULT_MAX_RESPONSE_BYTES = 16 * 1024 * 1024


def read_limited(response: Any, max_bytes: int = 0) -> bytes | None:
    """有界读 urllib 响应体；超限返回 ``None``。

    只请求 ``limit + 1`` 字节：多出的 1 字节用来区分
    「恰好等于上限」与「超过上限」。测试替身的 ``read()``
    不接受参数时回落无参读后按同一上限校验（生产路径恒为
    真实 urllib 响应，替身只存在于测试）。
    """
    limit = max_bytes if max_bytes > 0 else DEFAULT_MAX_RESPONSE_BYTES
    try:
        raw = response.read(limit + 1)
    except TypeError:
        raw = response.read()
    if raw is None:
        return None
    if len(raw) > limit:
        return None
    return bytes(raw)
