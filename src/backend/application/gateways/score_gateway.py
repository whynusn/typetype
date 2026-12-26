"""Score Gateway - DTO 转换 + 剪贴板操作。

将领域对象转换为 DTO，供 UI 层使用。
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from ...models.dto.score_dto import (
    SCORE_TEXT_OPTIONAL_ITEM_DEFINITIONS,
    SCORE_TEXT_OPTIONAL_KEYS,
    ScoreSummaryDTO,
)
from ...models.entity.session_stat import SessionStat
from ...ports.clipboard import ClipboardWriter
from ...utils.safe_numbers import MAX_QT_INT, clamp_integral
from ...utils.slice_snapshot import sanitize_slice_stats

if TYPE_CHECKING:
    from ...config.runtime_config import RuntimeConfig


@dataclass(frozen=True)
class _AggregateMetrics:
    """分片综合成绩的聚合指标（ADR-697 单点，HTML/纯文本共用）。"""

    speed: float
    key_stroke: float
    code_length: float
    key_accuracy: float
    total_chars: int
    total_wrong: int
    total_backspace: int
    total_correction: int
    total_time: float
    total_key_strokes: float


def _clean_slice_stats(slice_stats: list[dict]) -> list[dict]:
    """聚合入口值域清洗（ADR-698）：非 dict 条目丢弃，其余补全钳制。

    快照可能来自恢复进度或 QML 直传，缺键/NaN/负数/巨数不得
    让聚合抛错或展示 nan（ADR-697 已知局限在此收口）。
    """
    if not isinstance(slice_stats, (list, tuple)):
        return []
    return [
        clean for s in slice_stats if (clean := sanitize_slice_stats(s)) is not None
    ]


def _aggregate_metrics(slice_stats: list[dict]) -> _AggregateMetrics:
    """把各片快照聚合成「整篇当一场」的综合指标（ADR-697）。

    派生指标不做简单平均：速度/击键按用时加权（等价于总计数
    字数/总键数除以总用时，罚分速度的计数口径随各片 speed
    一并带入），码长按字数加权（等价于总键数/总字数）；键准
    沿用单场公式（退格 + 回改×综合码长），钳制在 0–100。
    分母为 0 时与单场定义一致：用时 0 → 速度/击键 0，字数
    0 → 码长 0，键数 0（旧快照缺键）→ 键准 100。
    """
    total_chars = sum(s["char_count"] for s in slice_stats)
    total_time = sum(s["time"] for s in slice_stats)
    total_backspace = sum(s["backspace_count"] for s in slice_stats)
    total_correction = sum(s["correction_count"] for s in slice_stats)
    total_key_strokes = sum(s.get("key_stroke_count", 0) for s in slice_stats)
    code_length = (
        sum(s["codeLength"] * s["char_count"] for s in slice_stats) / total_chars
        if total_chars > 0
        else 0.0
    )
    if total_key_strokes > 0:
        wrong_keys = total_backspace + total_correction * code_length
        key_accuracy = min(
            100.0,
            max(0.0, (total_key_strokes - wrong_keys) / total_key_strokes * 100),
        )
    else:
        key_accuracy = 100.0
    return _AggregateMetrics(
        speed=(
            sum(s["speed"] * s["time"] for s in slice_stats) / total_time
            if total_time > 0
            else 0.0
        ),
        key_stroke=(
            sum(s["keyStroke"] * s["time"] for s in slice_stats) / total_time
            if total_time > 0
            else 0.0
        ),
        code_length=code_length,
        key_accuracy=key_accuracy,
        total_chars=total_chars,
        total_wrong=sum(s["wrong_char_count"] for s in slice_stats),
        total_backspace=total_backspace,
        total_correction=total_correction,
        total_time=total_time,
        total_key_strokes=total_key_strokes,
    )


class ScoreGateway:
    """成绩网关，封装 DTO 转换和剪贴板操作。

    职责：
    - 将 SessionStat 转换为 ScoreSummaryDTO
    - 将分数摘要复制到剪贴板

    不负责：
    - 业务流程编排
    - 数据持久化
    """

    def __init__(
        self,
        clipboard: ClipboardWriter,
        runtime_config: "RuntimeConfig | None" = None,
    ):
        self._clipboard = clipboard
        self._runtime_config = runtime_config
        self._enabled_optional_items = list(SCORE_TEXT_OPTIONAL_KEYS)
        self._slow_chars_limit = 10

    @property
    def enabled_optional_items(self) -> list[str]:
        # ADR-719：config 直达毒化（非 list / 毒化条目）不驻留展示面。
        raw = (
            self._runtime_config.score_text.enabled_optional_items
            if self._runtime_config
            else self._enabled_optional_items
        )
        if not isinstance(raw, (list, tuple)):
            return list(SCORE_TEXT_OPTIONAL_KEYS)
        allowed = set(SCORE_TEXT_OPTIONAL_KEYS)
        seen: set[str] = set()
        cleaned: list[str] = []
        for item in raw:
            if isinstance(item, str) and item in allowed and item not in seen:
                cleaned.append(item)
                seen.add(item)
        return cleaned

    @property
    def slow_chars_limit(self) -> int:
        raw = (
            self._runtime_config.score_text.slow_chars_limit
            if self._runtime_config
            else self._slow_chars_limit
        )
        return clamp_integral(raw, 1, 10, 10)

    def get_score_text_options(self) -> list[dict[str, str]]:
        return [
            {"key": key, "label": label}
            for key, label in SCORE_TEXT_OPTIONAL_ITEM_DEFINITIONS
        ]

    def is_score_text_item_enabled(self, key: str) -> bool:
        # ADR-715：unhashable 键（list/dict 直达）不裸崩。
        return isinstance(key, str) and key in set(self.enabled_optional_items)

    def set_score_text_item_enabled(self, key: str, enabled: bool) -> None:
        if not isinstance(key, str) or key not in SCORE_TEXT_OPTIONAL_KEYS:
            return
        if not isinstance(enabled, bool):
            return
        current = set(self.enabled_optional_items)
        if enabled:
            current.add(key)
        else:
            current.discard(key)
        self.update_score_text_config(
            enabled_optional_items=[k for k in SCORE_TEXT_OPTIONAL_KEYS if k in current]
        )

    def update_score_text_config(
        self,
        *,
        enabled_optional_items: list[str] | None = None,
        slow_chars_limit: int | None = None,
    ) -> None:
        # ADR-719：校验在派发/写状态之前，任一字段毒化整包拒绝；
        # items 只认 list/tuple（字符串迭代冒充键集、int 裸崩），
        # limit 只认整数（"5"/True/3.7 不冒充，与 ScoreTextConfig
        # 值域 1–10 对齐钳制）。
        if enabled_optional_items is not None and not isinstance(
            enabled_optional_items, (list, tuple)
        ):
            return
        clean_limit = (
            None
            if slow_chars_limit is None
            else clamp_integral(slow_chars_limit, 1, 10, 0)
        )
        if clean_limit is not None and clean_limit <= 0:
            return
        cleaned_items: list[str] | None = None
        if enabled_optional_items is not None:
            allowed = set(SCORE_TEXT_OPTIONAL_KEYS)
            seen: set[str] = set()
            cleaned_items = []
            for item in enabled_optional_items:
                if isinstance(item, str) and item in allowed and item not in seen:
                    cleaned_items.append(item)
                    seen.add(item)
        if self._runtime_config:
            self._runtime_config.update_score_text_config(
                enabled_optional_items=cleaned_items,
                slow_chars_limit=clean_limit,
            )
            return
        if cleaned_items is not None:
            self._enabled_optional_items = cleaned_items
        if clean_limit is not None:
            self._slow_chars_limit = clean_limit

    def build_score_message(self, score_data: SessionStat | None) -> str:
        """构建分数摘要 HTML。"""
        if not isinstance(score_data, SessionStat):
            return "获取分数失败"
        return ScoreSummaryDTO.from_score_data(score_data).to_html(
            enabled_optional_keys=self.enabled_optional_items,
            slow_chars_limit=self.slow_chars_limit,
        )

    def build_score_plain_text(self, score_data: SessionStat | None) -> str:
        """构建分数摘要纯文本。"""
        if not isinstance(score_data, SessionStat):
            return ""
        return ScoreSummaryDTO.from_score_data(score_data).to_clipboard_text(
            enabled_optional_keys=self.enabled_optional_items,
            slow_chars_limit=self.slow_chars_limit,
        )

    def copy_score_to_clipboard(self, score_data: SessionStat | None) -> None:
        """复制分数摘要纯文本到剪贴板。"""
        plain_text = self.build_score_plain_text(score_data)
        if not plain_text:
            return
        self._clipboard.setText(plain_text)

    def build_aggregate_message(self, slice_stats: list[dict], slice_count: int) -> str:
        """构建分片模式综合成绩 HTML 消息。

        Args:
            slice_stats: 每片 SessionStat 快照列表（dict 格式）
            slice_count: 片数
        """
        cleaned = _clean_slice_stats(slice_stats)
        if not cleaned:
            return ""
        # ADR-719：片数只认整数钳 Qt 界，容器/十万字不进成绩文本；
        # 非法时以实际快照条数为准，不冒充。
        slice_count = clamp_integral(slice_count, 0, MAX_QT_INT, len(cleaned))
        agg = _aggregate_metrics(cleaned)

        # 统一指标顺序：速度 → 击键 → 码长 → 错字 → 回改 → 退格 → 键准 → 字数 → 用时 → 键数
        # 格式：秒/% 单位紧贴值，其他单位前有空格，无单位无空格
        items = [
            ("速度", f"{agg.speed:.2f}", "字/分"),
            ("击键", f"{agg.key_stroke:.2f}", "击/秒"),
            ("码长", f"{agg.code_length:.2f}", "击/字"),
            ("错字", f"{agg.total_wrong}", "字"),
            ("回改", f"{agg.total_correction}", "次"),
            ("退格", f"{agg.total_backspace}", "次"),
            ("键准", f"{agg.key_accuracy:.2f}", "%"),
            ("字数", f"{agg.total_chars}", ""),
            ("用时", f"{agg.total_time:.3f}", "秒"),
            ("键数", f"{agg.total_key_strokes}", ""),
        ]

        lines = [f"<b>综合成绩（{slice_count}片）</b><br>"]
        for label, value_str, unit in items:
            if unit in ("秒", "%"):
                lines.append(f"{label}: <b>{value_str}</b>{unit}<br>")
            elif unit:
                lines.append(f"{label}: <b>{value_str}</b> {unit}<br>")
            else:
                lines.append(f"{label}: <b>{value_str}</b><br>")
        return "".join(lines)

    def build_aggregate_plain_text(
        self, slice_stats: list[dict], slice_count: int
    ) -> str:
        """构建分片模式综合成绩纯文本（木易单行格式，用于剪贴板）。"""
        cleaned = _clean_slice_stats(slice_stats)
        if not cleaned:
            return ""
        # ADR-719：片数只认整数钳 Qt 界，容器/十万字不进成绩文本；
        # 非法时以实际快照条数为准，不冒充。
        slice_count = clamp_integral(slice_count, 0, MAX_QT_INT, len(cleaned))
        agg = _aggregate_metrics(cleaned)

        return (
            f"综合成绩（{slice_count}片）"
            f" 速度{agg.speed:.2f}"
            f" 击键{agg.key_stroke:.2f}"
            f" 码长{agg.code_length:.2f}"
            f" 字数{agg.total_chars}"
            f" 错字{agg.total_wrong}"
            f" 用时{agg.total_time:.3f}秒"
            f" 键准{agg.key_accuracy:.2f}%"
            f" 回改{agg.total_correction}"
            f" 键数{agg.total_key_strokes}"
            f" 退格{agg.total_backspace}"
        )
