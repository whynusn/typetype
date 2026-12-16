"""models DTO/entity 直达面形状清洗单点（ADR-723）。

口径与 ADR-718~722 一致：身份整串拒绝（截断造碰撞）、展示截断、
bool 只认真 bool、计数/指标钳界（NaN/inf/巨数/负数/字符串数字/
bool 冒充一律不驻留）、容器别名拷贝、毒化不裸崩。正文类字段
（content 等）无上限，只防非 str。
"""

from __future__ import annotations

import math
from typing import Any

from ..utils.safe_numbers import (
    MAX_QT_INT,
    MAX_SAFE_COUNT,
    MAX_SAFE_METRIC,
    clamp_integral,
)

MAX_IDENTITY_CHARS = 4096
MAX_DISPLAY_CHARS = 512
MAX_LABEL_CHARS = 128


def identity(value: Any, max_chars: int = MAX_IDENTITY_CHARS) -> str:
    """身份文本：非 str / 含 NUL / 超长整串拒绝回空串（空串保持空串）。"""
    if not isinstance(value, str) or len(value) > max_chars or "\x00" in value:
        return ""
    return value


def display(value: Any, max_chars: int = MAX_DISPLAY_CHARS) -> str:
    """展示文本：非 str 回空串，超长截断。"""
    return value[:max_chars] if isinstance(value, str) else ""


def content_text(value: Any) -> str:
    """正文：只认 str，无上限。"""
    return value if isinstance(value, str) else ""


def true_bool(value: Any) -> bool:
    """bool 只认真 bool（'false' / 1 / [] 一律 False）。"""
    return value is True


def count(value: Any, max_value: int = MAX_SAFE_COUNT) -> int:
    """计数钳 [0, max]：只认真 int / 整数值 float，其余回 0。"""
    return clamp_integral(value, 0, max_value, 0)


def qt_count(value: Any) -> int:
    """进 Qt int 界的计数钳 [0, MAX_QT_INT]。"""
    return clamp_integral(value, 0, MAX_QT_INT, 0)


def metric(value: Any, low: float = 0.0, high: float = MAX_SAFE_METRIC) -> float:
    """指标钳 [low, high]：bool/字符串/容器/NaN/±inf 回 0
    （再钳界，与 safe_numbers.clamp_metric 同口径），有限巨数封顶。"""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        result = 0.0
    elif isinstance(value, float) and math.isnan(value):
        result = 0.0
    elif isinstance(value, float) and math.isinf(value):
        result = 0.0
    else:
        try:
            result = float(value)
        except OverflowError:  # 巨 int
            result = high if value > 0 else low
    return min(max(result, low), high)


def percent(value: Any) -> float:
    """百分比指标钳 [0, 100]。"""
    return metric(value, 0.0, 100.0)


def deep_copy_json(value: Any, _depth: int = 0, _seen: frozenset = frozenset()) -> Any:
    """JSON 形深拷贝（别名断开）：dict/list/tuple 递归拷贝，
    非有限 float 回 0.0、巨 int 钳界、非 str 键与非 JSON 值丢弃
    （回 None）、环与超深回 None。字符串不可变原样保留（正文
    不截断）。"""
    if value is None or isinstance(value, (bool, str)):
        return value
    if isinstance(value, int):
        return min(max(value, -MAX_SAFE_COUNT), MAX_SAFE_COUNT)
    if isinstance(value, float):
        return value if math.isfinite(value) else 0.0
    if _depth > 12 or id(value) in _seen:
        return None
    if isinstance(value, dict):
        seen = _seen | {id(value)}
        return {
            key: deep_copy_json(item, _depth + 1, seen)
            for key, item in value.items()
            if isinstance(key, str)
        }
    if isinstance(value, (list, tuple)):
        seen = _seen | {id(value)}
        copied = [deep_copy_json(item, _depth + 1, seen) for item in value]
        return tuple(copied) if isinstance(value, tuple) else copied
    return None


def dict_list(value: Any) -> list[dict[str, Any]]:
    """dict 列表深拷贝：非 list/tuple 回 []，非 dict 条目丢弃。"""
    if not isinstance(value, (list, tuple)):
        return []
    return [deep_copy_json(item) for item in value if isinstance(item, dict)]


def str_tuple(value: Any, max_item_chars: int = MAX_DISPLAY_CHARS) -> tuple[str, ...]:
    """字符串元组拷贝：只认 list/tuple（str 不逐字拆），
    非 str 条目丢弃，条目展示截断。"""
    if not isinstance(value, (list, tuple)):
        return ()
    return tuple(item[:max_item_chars] for item in value if isinstance(item, str))


def slow_chars(value: Any, cap: int = 100) -> list[tuple[str, float]]:
    """慢字条目清洗拷贝：[(文本, 秒)]，文本展示截断、秒数钳界，
    毒化条目丢弃（与 domain _clean_slow_chars 同口径）。"""
    if not isinstance(value, (list, tuple)):
        return []
    cleaned: list[tuple[str, float]] = []
    for entry in value[:cap]:
        if not isinstance(entry, (list, tuple)) or len(entry) < 2:
            continue
        text = display(entry[0])
        if not text:
            continue
        cleaned.append((text, metric(entry[1])))
    return cleaned
