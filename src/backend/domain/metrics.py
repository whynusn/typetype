"""成绩指标注册表（治分析 E2）。

新增统计维度只需在此注册一处：取值方式 + 参与哪份输出 + 双格式渲染精度
+ 展示元数据（label/unit）。历史记录 dict 与分片快照 dict 均由注册表生成，
不再由 TypingService / TypingAdapter 各自手工拼键，避免两份输出口径漂移。

本模块属纯领域层，不依赖 Qt，可直接单测。

输出口径说明（历史行为，原样保留）：
- 历史记录：派生指标保留 2 位小数；计数原样输出；peakCodeLength 在峰值
  未出现（inf）时记 0.0；date 与 slowChars 不是指标，由调用方随构建传入。
- 分片快照：全部原样输出（不取整），键名与历史记录不完全相同
  （计数类用 snake_case），由每条指标的 history_key / slice_key 分别声明。
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from ..models.entity.session_stat import SessionStat
from ..utils.safe_numbers import (
    clamp_count,
    clamp_integral,
    clamp_metric,
    clean_bounded_text,
    is_finite_number,
    is_valid_identity_text,
)

# ADR-720：渲染单点清洗——precision 只决定取整、不决定是否
# 清洗；bool/str/容器/非有限一律回 0，计数钳 MAX_SAFE_COUNT、
# 指标钳 MAX_SAFE_METRIC，history 与 slice 同口径。派生属性
# 因字段毒化裸崩时该指标回 0，不拖垮整份记录。


@dataclass(frozen=True)
class PeakValues:
    """运行时峰值三元组。

    峰值由 TypingState 在会话中维护（非 SessionStat 字段；SessionStat 上的
    peak_* 字段仅为完成时由 TypingAdapter 回填的快照，不作为取值来源）。
    """

    speed: float = 0.0
    key_stroke: float = 0.0
    code_length: float = float("inf")

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "speed",
            max(0.0, clamp_metric(self.speed)) if is_finite_number(self.speed) else 0.0,
        )
        object.__setattr__(self, "key_stroke", max(0.0, clamp_metric(self.key_stroke)))
        code = self.code_length
        object.__setattr__(
            self,
            "code_length",
            max(0.0, clamp_metric(code)) if is_finite_number(code) else float("inf"),
        )


@dataclass(frozen=True)
class MetricContext:
    """指标取值上下文：一次会话的统计实体 + 峰值 + 派生输入。"""

    stat: SessionStat
    peaks: PeakValues = PeakValues()
    word_typing_rate: float = 0.0

    def __post_init__(self) -> None:
        if not isinstance(self.peaks, PeakValues):
            object.__setattr__(self, "peaks", PeakValues())
        rate = self.word_typing_rate
        object.__setattr__(
            self,
            "word_typing_rate",
            min(100.0, max(0.0, clamp_metric(rate))) if is_finite_number(rate) else 0.0,
        )


@dataclass(frozen=True)
class Metric:
    """一条指标定义。

    history_key / slice_key 为 None 表示不进入该份输出；precision 为 None
    表示原样输出（计数与分片快照的派生值均属此类）。
    """

    history_key: str | None
    slice_key: str | None
    label: str
    unit: str = ""
    history_precision: int | None = 2
    slice_precision: int | None = None
    value: Callable[[MetricContext], float | int] = lambda ctx: 0

    def __post_init__(self) -> None:
        for field_name in ("history_key", "slice_key"):
            key = getattr(self, field_name)
            object.__setattr__(
                self, field_name, key if is_valid_identity_text(key, 64) else None
            )
        object.__setattr__(self, "label", clean_bounded_text(self.label, 512))
        object.__setattr__(self, "unit", clean_bounded_text(self.unit, 64))
        for field_name in ("history_precision", "slice_precision"):
            precision = getattr(self, field_name)
            object.__setattr__(
                self,
                field_name,
                None if precision is None else clamp_integral(precision, 0, 10, 2),
            )
        if not callable(self.value):
            object.__setattr__(self, "value", lambda ctx: 0)

    def render_history(self, ctx: MetricContext) -> float | int:
        return self._render_safe(ctx, self.history_precision)

    def render_slice(self, ctx: MetricContext) -> float | int:
        return self._render_safe(ctx, self.slice_precision)

    def _render_safe(self, ctx: MetricContext, precision: int | None) -> float | int:
        try:
            value = self.value(ctx)
        except Exception:
            return 0 if precision is None else 0.0
        return _render(value, precision)


def _render(value: object, precision: int | None) -> float | int:
    clean_precision = None if precision is None else clamp_integral(precision, 0, 10, 2)
    if isinstance(value, bool) or not is_finite_number(value):
        return 0 if clean_precision is None else 0.0
    if isinstance(value, int):
        return clamp_count(value)
    cleaned = clamp_metric(value)
    if clean_precision is None:
        return cleaned
    return round(cleaned, clean_precision)


def _clean_slow_chars(slow_chars: object) -> list:
    if not isinstance(slow_chars, (list, tuple)):
        return []
    cleaned: list = []
    for entry in slow_chars[:100]:
        if not isinstance(entry, (list, tuple)) or len(entry) < 2:
            continue
        text = clean_bounded_text(entry[0], 512)
        if not text:
            continue
        seconds = entry[1]
        cleaned.append(
            (
                text,
                max(0.0, clamp_metric(seconds)) if is_finite_number(seconds) else 0.0,
            )
        )
    return cleaned


def _clean_registry(registry: object) -> list[Metric]:
    if not isinstance(registry, (list, tuple)):
        return list(METRICS)
    return [metric for metric in registry if isinstance(metric, Metric)]


def _peak_code_length(ctx: MetricContext) -> float:
    return 0.0 if ctx.peaks.code_length == float("inf") else ctx.peaks.code_length


# 注册顺序即历史记录 dict 的键顺序（分片快照的键集合与取值与旧手工 dict
# 完全一致，键顺序随注册表走，不再单独维护）。
METRICS: tuple[Metric, ...] = (
    Metric(
        history_key="speed",
        slice_key="speed",
        label="速度",
        unit="字/分",
        value=lambda ctx: ctx.stat.speed,
    ),
    Metric(
        history_key="keyStroke",
        slice_key="keyStroke",
        label="击键",
        unit="键/秒",
        value=lambda ctx: ctx.stat.keyStroke,
    ),
    Metric(
        history_key="codeLength",
        slice_key="codeLength",
        label="码长",
        unit="键/字",
        value=lambda ctx: ctx.stat.codeLength,
    ),
    Metric(
        history_key="accuracy",
        slice_key="accuracy",
        label="字准",
        unit="%",
        value=lambda ctx: ctx.stat.accuracy,
    ),
    Metric(
        history_key="wrongNum",
        slice_key="wrong_char_count",
        label="错字",
        history_precision=None,
        value=lambda ctx: ctx.stat.wrong_char_count,
    ),
    Metric(
        history_key="correctionCount",
        slice_key="correction_count",
        label="回改",
        history_precision=None,
        value=lambda ctx: ctx.stat.correction_count,
    ),
    Metric(
        history_key="backspaceCount",
        slice_key="backspace_count",
        label="退格",
        history_precision=None,
        value=lambda ctx: ctx.stat.backspace_count,
    ),
    Metric(
        history_key="keyAccuracy",
        slice_key="keyAccuracy",
        label="键准",
        unit="%",
        value=lambda ctx: ctx.stat.keyAccuracy,
    ),
    Metric(
        history_key="effectiveSpeed",
        slice_key="effectiveSpeed",
        label="有效速度",
        unit="字/分",
        value=lambda ctx: ctx.stat.effectiveSpeed,
    ),
    Metric(
        history_key="charNum",
        slice_key="char_count",
        label="字数",
        history_precision=None,
        value=lambda ctx: ctx.stat.char_count,
    ),
    Metric(
        history_key="keyStrokeCount",
        slice_key="key_stroke_count",
        label="键数",
        history_precision=None,
        value=lambda ctx: ctx.stat.key_stroke_count,
    ),
    Metric(
        history_key="time",
        slice_key="time",
        label="时间",
        unit="秒",
        value=lambda ctx: ctx.stat.time,
    ),
    Metric(
        history_key="peakSpeed",
        slice_key="peakSpeed",
        label="最高速度",
        unit="字/分",
        value=lambda ctx: ctx.peaks.speed,
    ),
    Metric(
        history_key="peakKeyStroke",
        slice_key="peakKeyStroke",
        label="最高击键",
        unit="键/秒",
        value=lambda ctx: ctx.peaks.key_stroke,
    ),
    Metric(
        history_key="peakCodeLength",
        slice_key="peakCodeLength",
        # 最短码长：单场峰值码长是会话内逐次提交 codeLength 的最小值
        # （见 typing_events.PeaksUpdated：仅当 codeLength 更小时才更新，
        # 码长越低越好），不是最大值；旧 label“最长码长”与该语义相反，
        # 见 ADR-313。
        label="最短码长",
        unit="键/字",
        value=_peak_code_length,
    ),
    Metric(
        history_key="wordTypingRate",
        slice_key=None,
        label="打词率",
        unit="%",
        history_precision=None,
        value=lambda ctx: ctx.word_typing_rate,
    ),
    Metric(
        history_key="biaoDingCount",
        slice_key=None,
        label="标顶",
        history_precision=None,
        value=lambda ctx: ctx.stat.biao_ding_count,
    ),
    Metric(
        history_key="penalizedCharCount",
        slice_key="penalized_char_count",
        label="有效字数",
        history_precision=None,
        value=lambda ctx: ctx.stat.penalized_char_count,
    ),
    Metric(
        history_key="correctionRate",
        slice_key="correction_rate",
        label="回改率",
        unit="%",
        value=lambda ctx: ctx.stat.correction_rate,
    ),
    Metric(
        history_key="backspaceRate",
        slice_key="backspace_rate",
        label="退格率",
        unit="%",
        value=lambda ctx: ctx.stat.backspace_rate,
    ),
    Metric(
        history_key="biaoDingRate",
        slice_key="biao_ding_rate",
        label="标顶率",
        unit="%",
        value=lambda ctx: ctx.stat.biao_ding_rate,
    ),
    Metric(
        history_key="slowestCharTime",
        slice_key="slowest_char_time",
        label="最慢字耗时",
        unit="秒",
        value=lambda ctx: ctx.stat.slowest_char_time,
    ),
    Metric(
        history_key="slowCharCount",
        slice_key="slow_char_count",
        label="慢字个数",
        unit="个",
        history_precision=None,
        value=lambda ctx: ctx.stat.slow_char_count,
    ),
    Metric(
        history_key="slowCharTotalTime",
        slice_key="slow_char_total_time",
        label="慢字总耗时",
        unit="秒",
        value=lambda ctx: ctx.stat.slow_char_total_time,
    ),
    Metric(
        history_key="firstCharTime",
        slice_key="first_char_time",
        label="首字耗时",
        unit="秒",
        value=lambda ctx: ctx.stat.first_char_time,
    ),
    Metric(
        history_key="fastestCharTime",
        slice_key="fastest_char_time",
        label="最快字耗时",
        unit="秒",
        history_precision=2,
        value=lambda ctx: ctx.stat.fastest_char_time,
    ),
    Metric(
        history_key="longestCorrectStreak",
        slice_key="longest_correct_streak",
        label="最长连对",
        unit="字",
        history_precision=None,
        value=lambda ctx: ctx.stat.longest_correct_streak,
    ),
    Metric(
        history_key="longestWrongStreak",
        slice_key="longest_wrong_streak",
        label="最长连错",
        unit="字",
        history_precision=None,
        value=lambda ctx: ctx.stat.longest_wrong_streak,
    ),
    Metric(
        history_key="avgCorrectStreak",
        slice_key="avg_correct_streak",
        label="平均连对",
        unit="字",
        history_precision=1,
        value=lambda ctx: ctx.stat.avg_correct_streak,
    ),
    Metric(
        history_key="avgWrongStreak",
        slice_key="avg_wrong_streak",
        label="平均连错",
        unit="字",
        history_precision=1,
        value=lambda ctx: ctx.stat.avg_wrong_streak,
    ),
)


def build_history_record(
    ctx: MetricContext,
    *,
    date: str = "",
    slow_chars: list | None = None,
    registry: tuple[Metric, ...] = METRICS,
) -> dict[str, float | int | str | list]:
    """生成历史记录 dict（键顺序与旧手工 dict 一致）。

    date 插在 time 之后、slowChars 插在 peakCodeLength 之后，与旧输出同序。
    """
    if not isinstance(ctx, MetricContext) or not isinstance(ctx.stat, SessionStat):
        raise ValueError("invalid metric context")
    clean_date = clean_bounded_text(date, 64)
    clean_slow = _clean_slow_chars(slow_chars)
    out: dict[str, float | int | str | list] = {}
    for metric in _clean_registry(registry):
        key = metric.history_key
        if key is not None and key not in out and key not in ("date", "slowChars"):
            out[key] = metric.render_history(ctx)
        if key == "time" and "date" not in out:
            out["date"] = clean_date
        if key == "peakCodeLength" and "slowChars" not in out:
            out["slowChars"] = clean_slow
    return out


def build_slice_stats(
    ctx: MetricContext,
    *,
    slow_chars: list | None = None,
    registry: tuple[Metric, ...] = METRICS,
) -> dict[str, float | int | list]:
    """生成分片快照 dict（键顺序与旧手工 dict 一致，slowChars 末位）。"""
    if not isinstance(ctx, MetricContext) or not isinstance(ctx.stat, SessionStat):
        raise ValueError("invalid metric context")
    out: dict[str, float | int | list] = {}
    for metric in _clean_registry(registry):
        key = metric.slice_key
        if key is not None and key not in out and key != "slowChars":
            out[key] = metric.render_slice(ctx)
    out["slowChars"] = _clean_slow_chars(slow_chars)
    return out
