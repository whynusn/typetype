"""分片进度恢复值域单点（ADR-698/699）。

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
- ``sanitize_progress_entry``（ADR-699）：进度条目信封字段
  （标题/预览/时间/片号/总片数/片大小/advance_mode/
  shuffle_seed 及四路数据的形状）统一净化；metrics 保持
  部分字典语义（只留合法已知键，缺键仍由消费者回退生效
  值），advance_mode 非法时省略键（保留消费者回退语义），
  shuffle_seed 只认生成口径 [0, 2**31) 内的 int。

bool 不算数值（True 不是 1 次达标/1 字），一律按非法处理。
键集合与 domain.metrics 注册表的 slice_key 对齐，由收口测试
锁死，注册表新增指标时此处必须同步。
"""

from __future__ import annotations

from typing import Any

from .safe_numbers import clamp_count, clamp_metric, is_finite_number
from .slice_criteria import infer_condition_on

__all__ = [
    "clean_pending_slice_params",
    "SLICE_COUNT_KEYS",
    "SLICE_METRIC_KEYS",
    "sanitize_advance_mode",
    "sanitize_pass_count",
    "sanitize_progress_entry",
    "sanitize_slice_metrics_prefs",
    "sanitize_shuffle_seed",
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
# ADR-723：快照未知键（前向兼容）驻留上限与键长上限。
_MAX_UNKNOWN_KEYS = 64
_MAX_UNKNOWN_KEY_CHARS = 128
# ADR-723：进度条目三路列表上限（合法分片数远不及此；
# 毒化 20 万条列表不再原样驻留/落盘）。
_MAX_PROGRESS_SLICES = 100_000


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
    # ADR-723：未知键有界驻留——个数/键长封顶，含 NUL/孤立
    # 代理的键拒绝；达上限即停扫描（已知键已提取完）。
    unknown_kept = 0
    for key, item in value.items():
        if unknown_kept >= _MAX_UNKNOWN_KEYS:
            break
        if key in _KNOWN_KEYS or not isinstance(key, str):
            continue
        if (
            not key
            or len(key) > _MAX_UNKNOWN_KEY_CHARS
            or "\x00" in key
            or any(0xD800 <= ord(ch) <= 0xDFFF for ch in key)
        ):
            continue
        if isinstance(item, bool) or item is None:
            result[key] = item
        elif isinstance(item, int):
            result[key] = clamp_count(item) if item >= 0 else -clamp_count(-item)
        elif isinstance(item, float):
            result[key] = clamp_metric(item)
        elif isinstance(item, str):
            result[key] = _safe_text(item, 4096)
        else:
            continue
        unknown_kept += 1
    return result


def sanitize_pass_count(value: Any) -> int:
    """一片累计达标次数净化。"""
    return _count(value)


# 指标完整形状默认底（键序同 SessionContext 生效值快照）。
_METRICS_DEFAULTS: dict[str, Any] = {
    "key_stroke_min": 0.0,
    "speed_min": 0,
    "accuracy_min": 0,
    "pass_count_min": 1,
    "on_fail_action": "none",
    "auto_decrease_enabled": False,
    "key_stroke_decrease": 0.0,
    "speed_decrease": 0,
    "accuracy_decrease": 0,
}


def sanitize_slice_metrics(value: Any, base: dict[str, Any]) -> dict[str, Any]:
    """达标指标 dict 净化：base 为底，在场合法键才覆盖。

    value 非 dict 时返回清洗后的 base（该片指标保持生效值）。
    ADR-723：base 本身先清洗——非 dict/缺键以默认底补全，
    已知键毒化（巨串/NaN/假 bool）回默认底，未知键（含
    嵌套容器）丢弃不断别名驻留；合法 base 逐字不变。
    阈值非法（字符串/NaN/巨数）保留 base：钳成 0 会静默
    关掉达标门、NaN 会让判定恒 fail，都不如用生效值。
    """
    result = dict(_METRICS_DEFAULTS)
    result.update(_sanitize_metrics_partial(base))
    result.update(_sanitize_metrics_partial(value))
    return result


_ADVANCE_MODES = frozenset({"sequential", "random"})
# 全文乱序 seed 生成口径：random.randint(0, 2**31 - 1)（bridge 三处）。
_SHUFFLE_SEED_MAX = 2**31 - 1


def sanitize_shuffle_seed(value: Any) -> int | None:
    """全文乱序 seed 净化：只认生成口径内的 int，其余回 None。

    字符串/float/bool seed 虽能喂 random.Random，却会在大文本
    Feistel 路径（seed.to_bytes）抛 AttributeError，负数/巨数
    抛 OverflowError；回 None 让调用方按「无保存 seed」重新
    生成，毒化值不再随保存写回驻留。
    """
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value if 0 <= value <= _SHUFFLE_SEED_MAX else None


def sanitize_advance_mode(value: Any) -> str | None:
    """推进模式净化：只认 sequential/random，其余回 None。

    回 None 而非 sequential：消费者对缺键有各自回退（信息
    弹窗回退当前面板值、恢复时不覆盖 pending 参数），
    毒化值不应冒充用户显式选了顺序推进。
    """
    return value if isinstance(value, str) and value in _ADVANCE_MODES else None


def _sanitize_metrics_partial(value: Any) -> dict[str, Any]:
    """指标 dict 部分净化：只留合法已知键，缺键语义不变。

    与 sanitize_slice_metrics（base 叠加、补全形状）不同：
    信封层 metrics 是部分字典，消费者按缺键回退生效值/
    默认值，补全会把「没保存」误报成「保存了默认值」并
    覆盖用户当前面板参数。非法值（字符串/NaN/巨数/未知
    on_fail_action）直接丢键，同理回退。
    """
    if not isinstance(value, dict):
        return {}
    result: dict[str, Any] = {}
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
    on_fail = value.get("on_fail_action")
    if isinstance(on_fail, str) and on_fail in _ON_FAIL_ACTIONS:
        result["on_fail_action"] = on_fail
    if isinstance(value.get("auto_decrease_enabled"), bool):
        result["auto_decrease_enabled"] = value["auto_decrease_enabled"]
    return result


def sanitize_progress_entry(value: Any) -> dict[str, Any] | None:
    """一条分片进度条目净化（ADR-699 信封收口）。

    非 dict 回 None（该条目视为不存在）；dict 归一为
    TextSliceProgressStore.save_progress 的落盘形状：文本
    字段有界字符串、片号/总片数/片大小 clamp_count、四路
    数据（pass_counts/stats/metrics/slice_metrics）形状与
    值域同 ADR-698、advance_mode 只认枚举（非法省略键）、
    shuffle_seed 只认生成口径。未知键丢弃——落盘本就只写
    已知键，读侧保留只会让毒化大对象直达 QML。
    合法条目逐字不变（advance_mode 在场合法时保留原位）。
    """
    if not isinstance(value, dict):
        return None
    pass_counts = value.get("slice_pass_counts")
    stats = value.get("slice_stats")
    slice_metrics = value.get("slice_metrics")
    result: dict[str, Any] = {
        "text_title": _safe_text(value.get("text_title"), 4096),
        "text_preview": _safe_text(value.get("text_preview"), 4096),
        "last_accessed": _safe_text(value.get("last_accessed"), 64),
        "total_slices": _count(value.get("total_slices")),
        "current_slice": _count(value.get("current_slice")),
        "slice_size": _count(value.get("slice_size")),
        # ADR-723：三路列表封顶，毒化巨列表不无界驻留/落盘。
        "slice_pass_counts": (
            [sanitize_pass_count(c) for c in pass_counts[:_MAX_PROGRESS_SLICES]]
            if isinstance(pass_counts, (list, tuple))
            else []
        ),
        "slice_stats": (
            [sanitize_slice_stats(s) for s in stats[:_MAX_PROGRESS_SLICES]]
            if isinstance(stats, (list, tuple))
            else []
        ),
        "metrics": _sanitize_metrics_partial(value.get("metrics")),
        "slice_metrics": (
            [_sanitize_metrics_partial(m) for m in slice_metrics[:_MAX_PROGRESS_SLICES]]
            if isinstance(slice_metrics, (list, tuple))
            else []
        ),
    }
    advance_mode = sanitize_advance_mode(value.get("advance_mode"))
    if advance_mode is not None:
        result["advance_mode"] = advance_mode
    result["shuffle_seed"] = sanitize_shuffle_seed(value.get("shuffle_seed"))
    return result


def sanitize_slice_metrics_prefs(
    value: Any, defaults: dict[str, Any]
) -> dict[str, Any]:
    """分片指标偏好文件读回净化（ADR-701）。

    偏好是完整形状（defaults 补全）：指标值域同
    sanitize_slice_metrics（阈值/降幅非负有限、连达标钳
    [1, 9999]、on_fail 只认枚举、自动降击只认 bool，
    非法保留 defaults 而非钳 0 关门）；condition_on 只认
    bool，缺键/非 bool 时由清洗后的指标推断（ADR-696
    旧文件口径，毒化真值 []/{} 不再误判为开）。未知键
    丢弃（同 ADR-699 落盘口径），合法偏好逐字不变。
    ADR-723：defaults 本身毒化不透传（经 base 清洗，
    condition_on="false"/speed_min=巨串回默认/推断）；
    defaults 非 dict/空回完整默认形状不裸崩。
    """
    result = sanitize_slice_metrics(value, defaults)
    raw_condition = value.get("condition_on") if isinstance(value, dict) else None
    if isinstance(raw_condition, bool):
        result["condition_on"] = raw_condition
    else:
        result["condition_on"] = infer_condition_on(result, on_fail_counts=False)
    if not isinstance(defaults, dict) or not defaults:
        return {
            "condition_on": result["condition_on"],
            **{key: result[key] for key in _METRICS_DEFAULTS},
        }
    # 键序对齐 defaults（condition_on 首位），合法文件逐字不变
    return {key: result[key] for key in defaults if key in result}


# pending 分片参数默认形状（ADR-722 单点）：与 coordinator 初始
# pending 同口径，键序即默认键序。
_PENDING_DEFAULTS: dict[str, Any] = {
    "key_stroke_min": 0.0,
    "speed_min": 0,
    "accuracy_min": 0,
    "pass_count_min": 1,
    "on_fail_action": "retype",
    "advance_mode": "sequential",
    "full_shuffle": False,
    "auto_decrease_enabled": False,
    "key_stroke_decrease": 0.0,
    "speed_decrease": 0,
    "accuracy_decrease": 0,
}


def _clean_pending_base(base: Any) -> dict[str, Any]:
    """base 清洗为完整 pending 形状：指标叠加 + 推进/乱序枚举。"""
    # ADR-723：sanitize_slice_metrics 只回指标键，advance/full
    # 以 pending 默认底保留，base 合法值再覆盖。
    result = dict(_PENDING_DEFAULTS)
    result.update(sanitize_slice_metrics(base, dict(_PENDING_DEFAULTS)))
    if isinstance(base, dict):
        advance = sanitize_advance_mode(base.get("advance_mode"))
        if advance is not None:
            result["advance_mode"] = advance
        if isinstance(base.get("full_shuffle"), bool):
            result["full_shuffle"] = base["full_shuffle"]
    return {key: result[key] for key in _PENDING_DEFAULTS}


def clean_pending_slice_params(value: Any, base: Any = None) -> dict[str, Any]:
    """pending 分片参数清洗单点（ADR-722）。

    以默认 pending（或 base 的清洗结果）为底，复用
    ``sanitize_slice_metrics`` 叠加在场合法指标，再叠加
    advance_mode（只认 sequential/random）与 full_shuffle
    （只认真 bool）。非 dict 回底副本；未知键丢弃，缺键/毒化
    保留底值——消费者不再 KeyError、假 bool 不驻留。
    """
    bottom = _clean_pending_base(base)
    if not isinstance(value, dict):
        return bottom
    result = dict(bottom)
    result.update(sanitize_slice_metrics(value, bottom))
    advance = sanitize_advance_mode(value.get("advance_mode"))
    if advance is not None:
        result["advance_mode"] = advance
    if isinstance(value.get("full_shuffle"), bool):
        result["full_shuffle"] = value["full_shuffle"]
    return {key: result[key] for key in _PENDING_DEFAULTS}
