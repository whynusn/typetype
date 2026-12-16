"""动态源刷新策略（快照到期时间计算）。

本模块为规范位置（ADR-485：纯数据类 + 纯函数，原在
``integration/refresh_policy.py``，现为 ott_sdk 纯核心；旧模块仅作
兼容 re-export 薄垫片）。

模式：
- static    永不过期（不调度）
- interval  按 interval_seconds 周期到期（到期自动刷新）
- on_demand 立即过期（仅手动刷新，防无限刷新循环）

ADR-724：构造后直写毒化（mode/interval_seconds 被改成容器/串/
巨数）在读侧再清洗并写回，不驻留、不裸崩；captured_at 只认
有限 epoch 秒，毒化返回 None（不调度）而非 NaN 到期时间驻留。
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

MODE_STATIC = "static"
MODE_INTERVAL = "interval"
MODE_ON_DEMAND = "on_demand"

_VALID_MODES = frozenset({MODE_STATIC, MODE_INTERVAL, MODE_ON_DEMAND})
_MAX_INTERVAL_SECONDS = 366 * 86400
_MAX_TIMESTAMP = 253402300799.0
_MAX_IDENTITY_CHARS = 4096


def _clean_mode(value: object) -> str:
    return value if isinstance(value, str) and value in _VALID_MODES else MODE_ON_DEMAND


def _clean_interval(value: object) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        return 0
    return min(value, _MAX_INTERVAL_SECONDS)


def _clean_timestamp(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    if not math.isfinite(number) or not 0.0 <= number <= _MAX_TIMESTAMP:
        return None
    return number


def _clean_identity(value: object) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    if len(value) > _MAX_IDENTITY_CHARS or "\x00" in value:
        return None
    if any(0xD800 <= ord(ch) <= 0xDFFF for ch in value):
        return None
    return value


@dataclass
class RefreshPolicy:
    mode: str = MODE_ON_DEMAND
    interval_seconds: int = 0

    def __post_init__(self) -> None:
        # ADR-700：不可哈希 mode 判定本身抛错；interval 钳一年防溢出
        self.mode = _clean_mode(self.mode)
        self.interval_seconds = _clean_interval(self.interval_seconds)

    def _revalidate(self) -> None:
        """ADR-724：构造后直写毒化在读侧清洗写回，不驻留。"""
        self.mode = _clean_mode(self.mode)
        self.interval_seconds = _clean_interval(self.interval_seconds)

    def next_refresh_at(self, captured_at: float) -> float | None:
        """static → None（永不过期）；on_demand/interval≤0 → captured_at；否则 captured_at + interval。

        captured_at 毒化（非真数值/NaN/inf/越界）→ None，不把
        NaN 到期时间写进快照驻留（ADR-724）。
        """
        self._revalidate()
        if self.mode == MODE_STATIC:
            return None
        captured = _clean_timestamp(captured_at)
        if captured is None:
            return None
        if self.interval_seconds > 0:
            return captured + self.interval_seconds
        return captured

    def to_dict(self) -> dict[str, Any]:
        self._revalidate()
        return {
            "mode": self.mode,
            **(
                {"interval_seconds": self.interval_seconds}
                if self.interval_seconds > 0
                else {}
            ),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "RefreshPolicy":
        if not isinstance(data, dict):
            return cls()
        return cls(
            mode=_clean_mode(data.get("mode", "")),
            interval_seconds=_clean_interval(data.get("interval_seconds", 0)),
        )


def source_type_of(entry: dict) -> str | None:
    """从 entry 提取源类型（联邦客户端注入的私有字段）。"""
    if not isinstance(entry, dict):
        return None
    return _clean_identity(entry.get("_source_type"))


def infer_policy(source_type: str | None) -> RefreshPolicy:
    """缺省推断：ott-instance → static；其余（rule/script/bridge）→ on_demand。"""
    if source_type == "ott-instance":
        return RefreshPolicy(MODE_STATIC)
    return RefreshPolicy(MODE_ON_DEMAND)
