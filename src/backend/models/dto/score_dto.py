"""成绩传输对象（DTO）。

用于隔离网络/界面传输结构，避免与领域模型耦合。
"""

import html
import math
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any, TYPE_CHECKING

from ...utils.safe_numbers import MAX_SAFE_COUNT, MAX_SAFE_METRIC, clamp_integral
from .._shape import display, identity, metric, slow_chars as _clean_slow_chars

if TYPE_CHECKING:
    from ...models.entity.session_stat import SessionStat


SCORE_TEXT_REQUIRED_KEYS: tuple[str, ...] = ("speed", "key_stroke", "code_length")
# 可选项定义（ADR-148）：fork a732bb1 有 12 项，dev 无选重统计字段，
# 故去掉 selections 一项，余 11 项；默认全开，旧文本不变。
SCORE_TEXT_OPTIONAL_ITEM_DEFINITIONS: tuple[tuple[str, str], ...] = (
    ("wrong_chars", "错字"),
    ("corrections", "回改"),
    ("backspaces", "退格"),
    ("key_accuracy", "键准"),
    ("char_count", "字数"),
    ("time", "用时"),
    ("key_count", "键数"),
    ("word_typing_rate", "打词率"),
    ("biao_ding", "标顶"),
    ("peak", "峰值"),
    ("slow_chars", "慢字词"),
)
SCORE_TEXT_OPTIONAL_KEYS: tuple[str, ...] = tuple(
    key for key, _label in SCORE_TEXT_OPTIONAL_ITEM_DEFINITIONS
)


# ADR-723：value_format 白名单——任意格式串可填充爆炸
# （'>100000'）或裸崩，只认既有定点/整数格式。
_ALLOWED_VALUE_FORMATS = frozenset({"d", "f"} | {f".{digits}f" for digits in range(10)})


def _clean_value(value: Any, value_format: str) -> float | int:
    """指标值清洗：bool/字符串/容器/NaN/inf 回 0，巨数钳界；
    'd' 格式归一 int 防格式化裸崩。"""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        result: float | int = 0
    elif isinstance(value, int):
        result = min(max(value, -MAX_SAFE_COUNT), MAX_SAFE_COUNT)
    elif not math.isfinite(value):
        result = 0
    else:
        result = min(max(value, -MAX_SAFE_METRIC), MAX_SAFE_METRIC)
    if value_format == "d":
        return int(result)
    return result


def _clean_format(value: Any, cleaned_value: float | int) -> str:
    if isinstance(value, str) and value in _ALLOWED_VALUE_FORMATS:
        return value
    return "d" if isinstance(cleaned_value, int) else ".2f"


@dataclass
class ScoreSummaryItemDTO:
    """成绩摘要项 DTO。"""

    key: str
    label: str
    value: float | int
    unit: str
    value_format: str

    def __post_init__(self) -> None:
        self.key = identity(self.key, 128)
        self.label = display(self.label)
        self.unit = display(self.unit, 128)
        self.value_format = _clean_format(self.value_format, self.value)
        self.value = _clean_value(self.value, self.value_format)


@dataclass
class ScoreSummaryDTO:
    """成绩摘要展示 DTO。"""

    items: list[ScoreSummaryItemDTO]
    peak_speed: float = 0.0
    peak_key_stroke: float = 0.0
    peak_code_length: float = 0.0
    slow_chars: list[tuple[str, float]] | None = None

    def __post_init__(self) -> None:
        # ADR-723：items 拷贝且只认 DTO 条目（str 不逐字拆）；
        # 峰值有限钳制（inf 回 0，与未测得哨兵口径一致）；
        # slow_chars 清洗拷贝断别名，None 语义保留。
        self.items = (
            [item for item in self.items if isinstance(item, ScoreSummaryItemDTO)]
            if isinstance(self.items, (list, tuple))
            else []
        )
        self.peak_speed = metric(self.peak_speed)
        self.peak_key_stroke = metric(self.peak_key_stroke)
        self.peak_code_length = metric(self.peak_code_length)
        self.slow_chars = (
            None if self.slow_chars is None else _clean_slow_chars(self.slow_chars)
        )

    @classmethod
    def from_score_data(cls, score_data: "SessionStat") -> "ScoreSummaryDTO":
        """从领域对象构建成绩摘要 DTO。

        ADR-723：鸭子读取 + 构造清洗——毒化字段（NaN/inf/字符串
        计数）不驻留，slow_chars 拷贝断别名，score_data 为
        None/容器时回空摘要不裸崩。
        """
        return cls(
            items=[
                ScoreSummaryItemDTO(
                    key="speed",
                    label="速度",
                    value=getattr(score_data, "speed", 0),
                    unit="字/分",
                    value_format=".2f",
                ),
                ScoreSummaryItemDTO(
                    key="key_stroke",
                    label="击键",
                    value=getattr(score_data, "keyStroke", 0),
                    unit="击/秒",
                    value_format=".2f",
                ),
                ScoreSummaryItemDTO(
                    key="code_length",
                    label="码长",
                    value=getattr(score_data, "codeLength", 0),
                    unit="击/字",
                    value_format=".2f",
                ),
                ScoreSummaryItemDTO(
                    key="wrong_chars",
                    label="错字",
                    value=getattr(score_data, "wrong_char_count", 0),
                    unit="字",
                    value_format="d",
                ),
                ScoreSummaryItemDTO(
                    key="corrections",
                    label="回改",
                    value=getattr(score_data, "correction_count", 0),
                    unit="次",
                    value_format="d",
                ),
                ScoreSummaryItemDTO(
                    key="backspaces",
                    label="退格",
                    value=getattr(score_data, "backspace_count", 0),
                    unit="次",
                    value_format="d",
                ),
                ScoreSummaryItemDTO(
                    key="key_accuracy",
                    label="键准",
                    value=getattr(score_data, "keyAccuracy", 0),
                    unit="%",
                    value_format=".2f",
                ),
                ScoreSummaryItemDTO(
                    key="char_count",
                    label="字数",
                    value=getattr(score_data, "char_count", 0),
                    unit="",
                    value_format="d",
                ),
                ScoreSummaryItemDTO(
                    key="time",
                    label="用时",
                    value=getattr(score_data, "time", 0),
                    unit="秒",
                    value_format=".3f",
                ),
                ScoreSummaryItemDTO(
                    key="key_count",
                    label="键数",
                    value=getattr(score_data, "key_stroke_count", 0),
                    unit="",
                    value_format=".2f",
                ),
                ScoreSummaryItemDTO(
                    key="word_typing_rate",
                    label="打词率",
                    value=getattr(score_data, "word_typing_rate", 0),
                    unit="%",
                    value_format=".1f",
                ),
                ScoreSummaryItemDTO(
                    key="biao_ding",
                    label="标顶",
                    value=getattr(score_data, "biao_ding_count", 0),
                    unit="次",
                    value_format="d",
                ),
            ],
            peak_speed=getattr(score_data, "peak_speed", 0.0),
            peak_key_stroke=getattr(score_data, "peak_key_stroke", 0.0),
            # peak_code_length 的 inf 是未测得哨兵：metric 同样回 0。
            peak_code_length=getattr(score_data, "peak_code_length", 0.0),
            slow_chars=getattr(score_data, "slow_chars", None) or None,
        )

    def to_clipboard_text(
        self,
        enabled_optional_keys: Iterable[str] | None = None,
        slow_chars_limit: int = 10,
    ) -> str:
        """渲染为木易跟打器风格单行纯文本（剪贴板用）。
        默认全部可选项开启，与旧文本一致；传 enabled_optional_keys
        可关掉其中几项，峰值与慢字亦受同一门控与上限约束。"""
        optional_keys = self._enabled_optional_keys(enabled_optional_keys)
        parts: list[str] = []
        for item in self._visible_items(optional_keys):
            value_str = self._format_item_value(item)
            label = display(item.label)
            unit = display(item.unit, 128)
            if unit in ("秒", "%"):
                parts.append(f"{label}{value_str}{unit}")
            else:
                parts.append(f"{label}{value_str}")
        if "peak" in optional_keys and metric(self.peak_speed) > 0:
            parts.append(
                f"峰值{metric(self.peak_speed):.2f}/{metric(self.peak_key_stroke):.2f}/{metric(self.peak_code_length):.2f}"
            )
        slow_chars = self._limited_slow_chars(optional_keys, slow_chars_limit)
        if slow_chars:
            slow_str = ",".join(f"{c}({t}s)" for c, t in slow_chars)
            parts.append(f"慢字:{slow_str}")
        return " ".join(parts)

    def _visible_items(self, optional_keys: set[str]) -> list[ScoreSummaryItemDTO]:
        # 渲染时再验形状：构造后直写毒化（items=str、条目换容器）
        # 不裸崩、不逐字拆。
        if not isinstance(self.items, (list, tuple)):
            return []
        return [
            item
            for item in self.items
            if isinstance(item, ScoreSummaryItemDTO)
            and isinstance(item.key, str)
            and (item.key in SCORE_TEXT_REQUIRED_KEYS or item.key in optional_keys)
        ]

    @staticmethod
    def _format_item_value(item: ScoreSummaryItemDTO) -> str:
        value_format = _clean_format(item.value_format, item.value)
        return f"{_clean_value(item.value, value_format):{value_format}}"

    @staticmethod
    def _enabled_optional_keys(enabled_optional_keys: Iterable[str] | None) -> set[str]:
        if enabled_optional_keys is None:
            return set(SCORE_TEXT_OPTIONAL_KEYS)
        # ADR-723：只认 list/tuple/set/frozenset 容器——str 不逐字
        # 拆、dict/生成器/容器条目（unhashable）不裸崩。
        if not isinstance(enabled_optional_keys, (list, tuple, set, frozenset)):
            return set()
        return {
            key
            for key in enabled_optional_keys
            if isinstance(key, str) and key in SCORE_TEXT_OPTIONAL_KEYS
        }

    def _limited_slow_chars(
        self, optional_keys: set[str], slow_chars_limit: int
    ) -> list[tuple[str, float]]:
        if "slow_chars" not in optional_keys:
            return []
        # limit 只认真 int/整数值 float 钳 [0, 100]：'5'/None/
        # NaN/inf/True/2.5 一律回 0（不显示），不裸崩。
        limit = clamp_integral(slow_chars_limit, 0, 100, 0)
        if limit <= 0:
            return []
        cleaned = _clean_slow_chars(self.slow_chars)
        return sorted(cleaned, key=lambda item: item[1], reverse=True)[:limit]

    def to_plain_text(
        self,
        enabled_optional_keys: Iterable[str] | None = None,
        slow_chars_limit: int = 10,
    ) -> str:
        """渲染为纯文本格式。"""
        return self._render(
            value_prefix="",
            value_suffix="",
            line_suffix="\n",
            escape_html=False,
            enabled_optional_keys=enabled_optional_keys,
            slow_chars_limit=slow_chars_limit,
        )

    def to_html(
        self,
        enabled_optional_keys: Iterable[str] | None = None,
        slow_chars_limit: int = 10,
    ) -> str:
        """渲染为 HTML 格式。"""
        return self._render(
            value_prefix="<b>",
            value_suffix="</b>",
            line_suffix="<br>",
            escape_html=True,
            enabled_optional_keys=enabled_optional_keys,
            slow_chars_limit=slow_chars_limit,
        )

    def _render(
        self,
        value_prefix: str,
        value_suffix: str,
        line_suffix: str,
        escape_html: bool = False,
        enabled_optional_keys: Iterable[str] | None = None,
        slow_chars_limit: int = 10,
    ) -> str:
        """按给定标记渲染文本。"""
        optional_keys = self._enabled_optional_keys(enabled_optional_keys)
        lines: list[str] = []

        def esc(text: Any) -> str:
            cleaned = display(text)
            return html.escape(cleaned) if escape_html else cleaned

        for item in self._visible_items(optional_keys):
            value_str = self._format_item_value(item)
            unit = esc(item.unit)
            unit_part = f" {unit}" if unit else ""
            lines.append(
                f"{esc(item.label)}: {value_prefix}{value_str}{value_suffix}{unit_part}{line_suffix}"
            )
        if "peak" in optional_keys and metric(self.peak_speed) > 0:
            lines.append(
                f"峰值: {value_prefix}{metric(self.peak_speed):.2f}/{metric(self.peak_key_stroke):.2f}/{metric(self.peak_code_length):.2f}{value_suffix}{line_suffix}"
            )
        slow_chars = self._limited_slow_chars(optional_keys, slow_chars_limit)
        if slow_chars:
            slow_str = ", ".join(f"{esc(c)}({t}s)" for c, t in slow_chars)
            lines.append(f"慢字: {slow_str}{line_suffix}")
        return "".join(lines)
