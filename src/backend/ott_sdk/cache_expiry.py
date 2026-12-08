"""缓存过期判定纯核心（Phase 3b-part48）。

原属三处调用方的重复判定段，原样迁移，判定逻辑、容错口径与
返回形状零改动：

- TTL 过期：``is_cache_expired``（mtime / now / ttl 三段纯比较；
  文件不存在与 stat 失败的“视为过期”仍在调用方，属磁盘 I/O）。
  边界口径按调用方原样保留，不可统一：脚本缓存用 ``>=``
  （ttl=0 表示“总是刷新”，见 ott_script_client 注释），其余两处
  用 ``>``；以 ``inclusive`` 显式区分，不得把一处口径偷换成另一处。
- manifest 自身过期（TUF-lite）：``manifest_expired``（缺失
  ``expires_at`` → 无过期（老 manifest 兼容）；ISO8601 解析失败
  → 视为无过期（不崩溃、不硬失败）；无时区的时间按 UTC 解释；
  恰到期（now == expires）不算过期，``>`` 才算）。

不含磁盘遍历、缓存读写与网络：mtime 读取、now 取值与缓存
文件缺失/OSError 兜底仍在调用方。
"""

from __future__ import annotations

from datetime import datetime, timezone


def is_cache_expired(
    mtime: float, now: float, ttl_seconds: float, *, inclusive: bool = False
) -> bool:
    """缓存是否已过 TTL：age = now - mtime。

    ``inclusive=False``（默认）：age > ttl 才过期；
    ``inclusive=True``：age >= ttl 即过期（脚本缓存口径，ttl=0
    时 age 恒 >= 0，等于“总是刷新”）。时钟回拨致 age 为负时两
    种口径均不过期。
    """
    age = now - mtime
    if inclusive:
        return age >= ttl_seconds
    return age > ttl_seconds


def manifest_expired(manifest: dict, now: datetime | None = None) -> bool:
    """manifest 自身 ``expires_at`` 是否已过（TUF-lite 口径）。

    缺失或空白 → False；解析失败 → False；无时区按 UTC 解释；
    ``now`` 为空时取当前 UTC 时间（调用方注入 now 仅供测试）。
    恰到期（now == expires）返回 False，只有 ``now > expires``
    才算过期。
    """
    raw = str(manifest.get("expires_at") or "").strip()
    if not raw:
        return False
    try:
        expires = datetime.fromisoformat(raw)
    except ValueError:
        return False
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    current = now if now is not None else datetime.now(timezone.utc)
    return current > expires


__all__ = [
    "is_cache_expired",
    "manifest_expired",
]
