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

ADR-724：直达面形状收口——时间戳/TTL 只认真数值（bool/字符串/
容器/NaN/inf/巨数不冒充，NaN 此前让比较恒假、缓存永不过期），
毒化一律视为过期（fail-safe 刷新）；``inclusive`` 只认真 True；
manifest 非 dict / expires_at 非 str / now 非 datetime 不裸崩。
"""

from __future__ import annotations

import math
from datetime import datetime, timezone

# 时间量级封顶（防 10**30 直达比较驻留；合法 epoch/TTL 远在界内）。
_MAX_TIME_VALUE = 10.0**15


def _finite_time(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    if not math.isfinite(number):
        return None
    return min(max(number, -_MAX_TIME_VALUE), _MAX_TIME_VALUE)


def is_cache_expired(
    mtime: float, now: float, ttl_seconds: float, *, inclusive: bool = False
) -> bool:
    """缓存是否已过 TTL：age = now - mtime。

    ``inclusive=False``（默认）：age > ttl 才过期；
    ``inclusive=True``：age >= ttl 即过期（脚本缓存口径）。
    inclusive 且 ttl <= 0 时无条件过期（“总是刷新”）：age
    并不恒 >= 0——Windows 上文件 mtime 与 time.time() 时钟
    粒度不同，刚写入的文件 mtime 可略在未来、age 为负，
    只比 age >= ttl 会把旧缓存误判未过期（ADR-909）。
    ttl > 0 时时钟回拨致 age 为负仍不过期（两种口径）。
    任一时间量毒化（非真数值/NaN/inf）视为过期——宁可
    刷新，不让坏时间戳把缓存钉死不过期（ADR-724）。
    """
    clean_mtime = _finite_time(mtime)
    clean_now = _finite_time(now)
    clean_ttl = _finite_time(ttl_seconds)
    if clean_mtime is None or clean_now is None or clean_ttl is None:
        return True
    if inclusive is True and clean_ttl <= 0:
        return True
    age = clean_now - clean_mtime
    if inclusive is True:
        return age >= clean_ttl
    return age > clean_ttl


def manifest_expired(manifest: dict, now: datetime | None = None) -> bool:
    """manifest 自身 ``expires_at`` 是否已过（TUF-lite 口径）。

    缺失或空白 → False；解析失败 → False；无时区按 UTC 解释；
    ``now`` 为空时取当前 UTC 时间（调用方注入 now 仅供测试）。
    恰到期（now == expires）返回 False，只有 ``now > expires``
    才算过期。manifest 非 dict、expires_at 非 str、now 非
    datetime 均按上述容错口径处理，不裸崩（ADR-724）。
    """
    if not isinstance(manifest, dict):
        return False
    raw_value = manifest.get("expires_at")
    raw = raw_value.strip() if isinstance(raw_value, str) else ""
    if not raw or len(raw) > 128:
        return False
    try:
        expires = datetime.fromisoformat(raw)
    except ValueError:
        return False
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    current = now if isinstance(now, datetime) else datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    return current > expires


__all__ = [
    "is_cache_expired",
    "manifest_expired",
]
