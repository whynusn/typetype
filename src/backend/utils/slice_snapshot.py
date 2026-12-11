"""分片进度恢复值域单点（ADR-698）。

分片进度 JSON（slice_stats / slice_pass_counts / slice_metrics /
metrics）此前恢复时原样直灌 SessionContext：条目非 dict、缺键、
字符串/NaN/负数/巨数都会在状态摘要、达标判定、综合成绩聚合处
抛 TypeError/KeyError 或展示 nan，毒化值还会随下一次保存写回
文件永久驻留（与 ADR-681 历史记录同类，分片进度此前漏网）。

本模块是恢复边界的唯一清洗口径，合法数据逐字不变：

- ``sanitize_slice_stats``：非 dict 回 None（该片视为无成绩）；
  已知计数键 ``clamp_count``、指标键非负 ``clamp_metric``
  （分片派生指标恒非负），缺键/非法填 0 补全为
  ``build_slice_stats`` 的完整形状，消费者不再缺键；
  ``slowChars`` 有界净化；未知键只保留有界标量（前向兼容，
  嵌套结构丢弃，防毒化大对象经快照直达 QML/落盘）。
- ``sanitize_slice_metrics``：以 base（当前生效值）为底叠加
  在场且合法的已知键，缺键/非法保留 base（与旧恢复口径一致）；
  阈值/降幅非负有限，连达标次数钳到面板同款 [1, 9999]，
  on_fail_action 只认 retype/none/shuffle，自动降击只认 bool。
- ``sanitize_pass_count``：达标次数 ``clamp_count``。

bool 不算数值（True 不是 1 次达标/1 字），一律按非法处理。
键集合与 domain.metrics 注册表的 slice_key 对齐，由收口测试
锁死，注册表新增指标时此处必须同步。
"""

from __future__ import annotations

from typing import Any

from .safe_numbers import clamp_count, clamp_metric, is_finite_number

__all__ = [
    "SLICE_COUNT_KEYS",
    "SLICE_METRIC_KEYS",
    "sanitize_pass_count",
    "sanitize_slice_metrics",
    "sanitize_slice_stats",
]

# 与 domain.metrics.METRICS 的 slice_key 对齐（history_precision
# 为 None 的是计数键）；顺序即快照键顺序，slowChars 末位。
SLICE_COUNT_KEYS: tuple[str, ...] = (
    "wrong_char_count",
    "correction_count",
    "backspace_count",
    "char_count",
    "key_stroke_count",
    "penalized_char_count",
    "slow_char_count",
    "longest_correct_streak",
    "longest_wrong_streak",
)
SLICE_METRIC_KEYS: tuple[str, ...] = (
    "speed",
    "keyStroke",
    "codeLength",
    "accuracy",
    "keyAccuracy",
    "effectiveSpeed",
    "time",
    "peakSpeed",
    "peakKeyStroke",
    "peakCodeLength",
    "correction_rate",
    "backspace_rate",
    "biao_ding_rate",
    "slowest_char_time",
    "slow_char_total_time",
    "first_char_time",
    "fastest_char_time",
    "avg_correct_streak",
    "avg_wrong_streak",
)
# 快照完整键序（build_slice_stats 输出序）：指标与计数交错。
_SNAPSHOT_KEY_ORDER: tuple[str, ...] = (
    "speed",
    "keyStroke",
    "codeLength",
    "accuracy",
    "wrong_char_count",
    "correction_count",
    "backspace_count",
    "keyAccuracy",
    "effectiveSpeed",
    "char_count",
    "key_stroke_count",
    "time",
    "peakSpeed",
    "peakKeyStroke",
    "peakCodeLength",
    "penalized_char_count",
    "correction_rate",
    "backspace_rate",
    "biao_ding_rate",
    "slowest_char_time",
    "slow_char_count",
    "slow_char_total_time",
    "first_char_time",
    "fastest_char_time",
    "longest_correct_streak",
    "longest_wrong_streak",
    "avg_correct_streak",
    "avg_wrong_streak",
)
_KNOWN_KEYS = frozenset(_SNAPSHOT_KEY_ORDER) | {"slowChars"}
_ON_FAIL_ACTIONS = frozenset({"retype", "none", "shuffle"})
# 连达标次数面板上限（SliceCriteriaPanel SpinBox to: 9999）。
_PASS_COUNT_MAX = 9999


def _safe_text(value: Any, limit: int) -> str:
    """字符串字段：非 str 回空串，截断并剔除孤立代理（同 ADR-681）。"""
    if not isinstance(value, str):
        return ""
    return "".join(
        "\ufffd" if 0xD800 <= ord(ch) <= 0xDFFF else ch for ch in value[:limit]
    )


def _count(value: Any) -> int:
    return 0 if isinstance(value, bool) else clamp_count(value)


def _metric(value: Any) -> float:
    # 分片派生指标恒非负：负值是毒化/旧坏数据，钳到 0 不展示负速度。
    return 0.0 if isinstance(value, bool) else max(0.0, clamp_metric(value))


def _safe_slow_chars(value: Any) -> list[list[Any]]:
    """slowChars 明细：[字, 秒] 列表，上限 100 条（同 ADR-681）。"""
    if not isinstance(value, (list, tuple)):
        return []
    result: list[list[Any]] = []
    for entry in value[:1000]:
        if len(result) >= 100:
            break
        if not isinstance(entry, (list, tuple)) or len(entry) < 2:
            continue
        text = _safe_text(entry[0], 64)
        if not text:
            continue
        result.append([text, _metric(entry[1])])
    return result


def sanitize_slice_stats(value: Any) -> dict[str, Any] | None:
    """一片成绩快照净化：非 dict 回 None，dict 补全为完整形状。"""
    if not isinstance(value, dict):
        return None
    result: dict[str, Any] = {}
    for key in _SNAPSHOT_KEY_ORDER:
        if key in SLICE_COUNT_KEYS:
            result[key] = _count(value.get(key))
        else:
            result[key] = _metric(value.get(key))
    result["slowChars"] = _safe_slow_chars(value.get("slowChars"))
    for key, item in value.items():
        if key in _KNOWN_KEYS or not isinstance(key, str):
            continue
        if isinstance(item, bool) or item is None:
            result[key] = item
        elif isinstance(item, int):
            result[key] = clamp_count(item) if item >= 0 else -clamp_count(-item)
        elif isinstance(item, float):
            result[key] = clamp_metric(item)
        elif isinstance(item, str):
            result[key] = _safe_text(item, 4096)
    return result


def sanitize_pass_count(value: Any) -> int:
    """一片累计达标次数净化。"""
    return _count(value)


def sanitize_slice_metrics(value: Any, base: dict[str, Any]) -> dict[str, Any]:
    """达标指标 dict 净化：base 为底，在场合法键才覆盖。

    value 非 dict 时原样返回 base 副本（该片指标保持生效值）。
    """
    result = dict(base)
    if not isinstance(value, dict):
        return result
    # 阈值非法（字符串/NaN/巨数）保留 base：钳成 0 会静默关掉
    # 达标门、NaN 会让判定恒 fail，都不如用当前生效值。
    for key in ("key_stroke_min", "key_stroke_decrease"):
        if is_finite_number(value.get(key)):
            result[key] = _metric(value[key])
    for key in (
        "speed_min",
        "accuracy_min",
        "speed_decrease",
        "accuracy_decrease",
    ):
        if is_finite_number(value.get(key)):
            result[key] = _count(value[key])
    if is_finite_number(value.get("pass_count_min")):
        result["pass_count_min"] = min(
            max(_count(value["pass_count_min"]), 1), _PASS_COUNT_MAX
        )
    if value.get("on_fail_action") in _ON_FAIL_ACTIONS:
        result["on_fail_action"] = value["on_fail_action"]
    if isinstance(value.get("auto_decrease_enabled"), bool):
        result["auto_decrease_enabled"] = value["auto_decrease_enabled"]
    return result
