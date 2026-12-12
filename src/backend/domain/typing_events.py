"""打字会话事件溯源（Phase 2a）。

TypingService 的每次状态变更先记为不可变事件，再由 apply_event 落到
TypingState；状态 = 事件折叠。事件日志是会话的完整审计轨迹：

- 排序/迟到/重复的 QML onTextChanged 事件不再直接改状态（现状的 begin_pos
  越界、clear() 提前清零等陷阱均源于此），后续步骤可在回放层校验与纠正。
- 计时口径（ADR-144 起为单调时钟实测）与事件解耦：时间以
  TimeAdvanced(interval) 的值进入日志；各事件的 timestamp_ms 均为单调
  毫秒（clock()*1000），只看差值，绝对值无意义，绝不与墙钟混用；
  历史记录日期由 datetime.now() 另行打戳，不走此字段。
- 回放不触碰字符统计服务（char_stats sink 为 None 时跳过累积），因此
  replay(log) 与 live 状态可逐字段比对，测试锁死该等价性。

注意：回放不复现 get_history_record 的读时副作用（date 打戳、
word_typing_rate 回写），二者仍在读取时计算。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from ..utils.logger import log_debug, log_debug_enabled
from ..utils.safe_numbers import (
    MAX_QT_INT,
    MAX_SAFE_COUNT,
    MAX_SAFE_METRIC,
    clamp_integral,
    clean_bounded_text,
    clean_cursor_position,
    clean_text_id,
    is_finite_number,
)
from ..utils.text_normalize import typing_chars_match
from .services.char_stats_service import CharStatsService

if TYPE_CHECKING:
    from .services.typing_service import TypingState


# 峰值开始计入的最小时长（秒），见 PeaksUpdated 分支与 ADR-143。
PEAK_DELAY_SECONDS = 1.0

# ADR-720：事件构造即清洗——日志里不再驻留原始毒值，回放与
# live 同口径。计数只认真 int/整数 float（"5"/3.7/True 不冒充），
# 时间/指标只认有限数值并钳界，bool 只认真 bool，慢字条目只认
# (有界文本, 有限秒数) 二元组且条数封顶（生产者 limit=10）。
_MAX_SLOW_ENTRIES = 100


def _clean_ms(value: object) -> float:
    if not is_finite_number(value):
        return 0.0
    return min(MAX_SAFE_METRIC, max(-MAX_SAFE_METRIC, float(value)))  # type: ignore[arg-type]


def _clean_metric(value: object) -> float:
    if not is_finite_number(value):
        return 0.0
    return min(MAX_SAFE_METRIC, max(0.0, float(value)))  # type: ignore[arg-type]


def clean_slow_entries(entries: object) -> tuple[tuple[str, float], ...]:
    if not isinstance(entries, (list, tuple)):
        return ()
    cleaned: list[tuple[str, float]] = []
    for entry in entries[:_MAX_SLOW_ENTRIES]:
        if not isinstance(entry, (list, tuple)) or len(entry) < 2:
            continue
        text = clean_bounded_text(entry[0], 512)
        if not text:
            continue
        cleaned.append((text, _clean_metric(entry[1])))
    return tuple(cleaned)


@dataclass(frozen=True)
class SessionStarted:
    timestamp_ms: float

    def __post_init__(self) -> None:
        object.__setattr__(self, "timestamp_ms", _clean_ms(self.timestamp_ms))


@dataclass(frozen=True)
class SessionStopped:
    pass


@dataclass(frozen=True)
class SessionCleared:
    """对应 clear()：刻意不重置 char_count / wrong_char_count /
    wrong_char_prefix_sum（QML 异步 onTextChanged 陷阱，见 AGENTS.md）。"""


@dataclass(frozen=True)
class SessionReset:
    """对应 reset()：状态整体换新。回放时将累加器重置为全新 TypingState。"""


@dataclass(frozen=True)
class TotalCharsSet:
    total: int

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "total", clamp_integral(self.total, 0, MAX_SAFE_COUNT, 0)
        )


@dataclass(frozen=True)
class PlainDocSet:
    text: str

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "text", self.text if isinstance(self.text, str) else ""
        )


@dataclass(frozen=True)
class TextIdSet:
    text_id: int | None

    def __post_init__(self) -> None:
        object.__setattr__(self, "text_id", clean_text_id(self.text_id) or None)


@dataclass(frozen=True)
class TextTitleSet:
    title: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "title", clean_bounded_text(self.title, 512))


@dataclass(frozen=True)
class ReadOnlySet:
    read_only: bool

    def __post_init__(self) -> None:
        object.__setattr__(self, "read_only", self.read_only is True)


@dataclass(frozen=True)
class CursorMoved:
    position: int

    def __post_init__(self) -> None:
        object.__setattr__(self, "position", clean_cursor_position(self.position))


@dataclass(frozen=True)
class KeyCounted:
    pass


@dataclass(frozen=True)
class BackspaceCounted:
    pass


@dataclass(frozen=True)
class LogicalKeyCounted:
    """和弦模式逻辑击键（ADR-145）：一次提交按字符数计，非正数不由
    服务侧产生；回放时与 KeyCounted 同样加到 key_stroke_count。"""

    count: int = 1

    def __post_init__(self) -> None:
        object.__setattr__(self, "count", clamp_integral(self.count, 0, MAX_QT_INT, 0))


@dataclass(frozen=True)
class CorrectionCounted:
    pass


@dataclass(frozen=True)
class TimeAdvanced:
    interval: float

    def __post_init__(self) -> None:
        object.__setattr__(self, "interval", _clean_metric(self.interval))


@dataclass(frozen=True)
class PunctKeyRecorded:
    key_code: int
    timestamp_ms: float

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "key_code",
            clamp_integral(self.key_code, -MAX_QT_INT, MAX_QT_INT, 0),
        )
        object.__setattr__(self, "timestamp_ms", _clean_ms(self.timestamp_ms))


@dataclass(frozen=True)
class TextCommitted:
    text: str
    grow_length: int
    timestamp_ms: float

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "text", self.text if isinstance(self.text, str) else ""
        )
        object.__setattr__(
            self,
            "grow_length",
            clamp_integral(self.grow_length, -MAX_SAFE_COUNT, MAX_SAFE_COUNT, 0),
        )
        object.__setattr__(self, "timestamp_ms", _clean_ms(self.timestamp_ms))


@dataclass(frozen=True)
class PeaksUpdated:
    pass


@dataclass(frozen=True)
class PeaksSnapshotted:
    """完成时把 TypingState 峰值回填到 SessionStat（供 ScoreDTO 读取）。"""

    speed: float
    key_stroke: float
    code_length: float

    def __post_init__(self) -> None:
        object.__setattr__(self, "speed", _clean_metric(self.speed))
        object.__setattr__(self, "key_stroke", _clean_metric(self.key_stroke))
        # peak_code_length 的 inf 是状态侧“未测得”哨兵，落到
        # SessionStat 时归一为 0（与 metrics 渲染口径一致）。
        object.__setattr__(self, "code_length", _clean_metric(self.code_length))


@dataclass(frozen=True)
class SlowCharsCaptured:
    entries: tuple[tuple[str, float], ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "entries", clean_slow_entries(self.entries))


@dataclass(frozen=True)
class FastestCharCaptured:
    # 本场最快字耗时已捕获：会话级单字平均耗时最小值（秒，2 位小数）。
    # 由 TypingService.capture_slow_chars 同调用点随慢字条目一并捕获，
    # 见 ADR-397。
    time_seconds: float = 0.0

    def __post_init__(self) -> None:
        object.__setattr__(self, "time_seconds", _clean_metric(self.time_seconds))


TypingEvent = (
    SessionStarted
    | SessionStopped
    | SessionCleared
    | SessionReset
    | TotalCharsSet
    | PlainDocSet
    | TextIdSet
    | TextTitleSet
    | ReadOnlySet
    | CursorMoved
    | KeyCounted
    | BackspaceCounted
    | LogicalKeyCounted
    | CorrectionCounted
    | TimeAdvanced
    | PunctKeyRecorded
    | TextCommitted
    | PeaksUpdated
    | PeaksSnapshotted
    | SlowCharsCaptured
    | FastestCharCaptured
)


def _count_non_punct(text: str, exclude: frozenset[str]) -> int:
    return sum(1 for c in text if c not in exclude)


def apply_event(
    state: TypingState,
    event: TypingEvent,
    char_stats: CharStatsService | None = None,
    exclude_puncts: frozenset[str] = frozenset(),
) -> tuple[list[tuple[int, str, bool]], bool]:
    """将单个事件落到状态，返回 (char_updates, is_completed)。

    与 TypingService 旧方法逐行同义；char_stats 为 None 时跳过字符统计
    累积（回放路径），其余状态变更完全一致。
    """
    from .services.typing_service import EXCLUDE_PUNCTS

    if not hasattr(state, "score_data"):
        raise TypeError("invalid typing state")
    puncts = (
        frozenset(ch for ch in exclude_puncts if isinstance(ch, str))
        if isinstance(exclude_puncts, (set, frozenset)) and exclude_puncts
        else EXCLUDE_PUNCTS
    )
    if char_stats is not None and not callable(getattr(char_stats, "accumulate", None)):
        char_stats = None
    s = state.score_data

    if isinstance(event, SessionStarted):
        state.last_commit_time_ms = _clean_ms(event.timestamp_ms)
        state.is_started = True
        return [], False
    if isinstance(event, SessionStopped):
        state.is_started = False
        return [], False
    if isinstance(event, SessionCleared):
        s.time = 0.0
        s.key_stroke_count = 0
        s.backspace_count = 0
        s.correction_count = 0
        s.date = ""
        s.slow_chars = []
        s.biao_ding_count = 0
        s.first_char_time = 0.0
        s.fastest_char_time = 0.0
        s.longest_correct_streak = 0
        state.current_correct_streak = 0
        s.longest_wrong_streak = 0
        state.current_wrong_streak = 0
        s.avg_correct_streak = 0.0
        state.closed_correct_streak_chars = 0
        state.closed_correct_streak_runs = 0
        s.avg_wrong_streak = 0.0
        state.closed_wrong_streak_chars = 0
        state.closed_wrong_streak_runs = 0
        s.peak_speed = 0.0
        s.peak_key_stroke = 0.0
        s.peak_code_length = 0.0
        state.last_commit_time_ms = 0.0
        state.char_commit_times.clear()
        state.phrase_positions.clear()
        state.last_punct_key_time_ms = 0.0
        state.last_punct_key_code = 0
        if char_stats is not None:
            char_stats.clear()
        return [], False
    if isinstance(event, SessionReset):
        raise TypeError("SessionReset 由回放循环处理，不可直接 apply")
    if isinstance(event, TotalCharsSet):
        # ADR-715/720：事件构造已清洗（只认真整数钳界），
        # 状态侧同口径复核，构造后改写的毒值同样不进状态。
        state.total_chars = clamp_integral(event.total, 0, MAX_SAFE_COUNT, 0)
        s.char_count = 0
        state.typed_text = ""  # ADR-687：与 char_count 同口径归零
        s.wrong_char_count = 0
        s.first_char_time = 0.0
        s.fastest_char_time = 0.0
        s.longest_correct_streak = 0
        state.current_correct_streak = 0
        s.longest_wrong_streak = 0
        state.current_wrong_streak = 0
        s.avg_correct_streak = 0.0
        state.closed_correct_streak_chars = 0
        state.closed_correct_streak_runs = 0
        s.avg_wrong_streak = 0.0
        state.closed_wrong_streak_chars = 0
        state.closed_wrong_streak_runs = 0
        state.wrong_char_prefix_sum = {}
        state.peak_speed = 0.0
        state.peak_key_stroke = 0.0
        state.peak_code_length = float("inf")
        return [], False
    if isinstance(event, PlainDocSet):
        state.plain_doc = event.text if isinstance(event.text, str) else ""
        return [], False
    if isinstance(event, TextIdSet):
        cleaned_id = clean_text_id(event.text_id)
        state.text_id = cleaned_id or None
        return [], False
    if isinstance(event, TextTitleSet):
        state.text_title = clean_bounded_text(event.title, 512)
        return [], False
    if isinstance(event, ReadOnlySet):
        state.is_read_only = event.read_only is True
        return [], False
    if isinstance(event, CursorMoved):
        state.cursor_position = clean_cursor_position(event.position)
        return [], False
    if isinstance(event, KeyCounted):
        s.key_stroke_count = min(
            clamp_integral(s.key_stroke_count, 0, MAX_SAFE_COUNT, 0) + 1,
            MAX_SAFE_COUNT,
        )
        return [], False
    if isinstance(event, BackspaceCounted):
        s.backspace_count = min(
            clamp_integral(s.backspace_count, 0, MAX_SAFE_COUNT, 0) + 1,
            MAX_SAFE_COUNT,
        )
        return [], False
    if isinstance(event, LogicalKeyCounted):
        count = clamp_integral(event.count, 0, MAX_QT_INT, 0)
        if count > 0:
            s.key_stroke_count = min(
                clamp_integral(s.key_stroke_count, 0, MAX_SAFE_COUNT, 0) + count,
                MAX_SAFE_COUNT,
            )
        return [], False
    if isinstance(event, CorrectionCounted):
        s.correction_count = min(
            clamp_integral(s.correction_count, 0, MAX_SAFE_COUNT, 0) + 1,
            MAX_SAFE_COUNT,
        )
        return [], False
    if isinstance(event, TimeAdvanced):
        s.time = min(
            _clean_metric(s.time) + _clean_metric(event.interval),
            MAX_SAFE_METRIC,
        )
        return [], False
    if isinstance(event, PunctKeyRecorded):
        state.last_punct_key_time_ms = _clean_ms(event.timestamp_ms)
        state.last_punct_key_code = clamp_integral(
            event.key_code, -MAX_QT_INT, MAX_QT_INT, 0
        )
        return [], False
    if isinstance(event, PeaksUpdated):
        if not is_finite_number(s.time) or s.time < PEAK_DELAY_SECONDS:
            # 峰值守卫（ADR-143，fork m205k9b 94a9c84 在事件系统的重实现）：
            # 开始 1 秒内速度虚高，不计入峰值；1 秒后正常取最大。
            # 时间口径仍是 TimeAdvanced 累计值，单调时钟重实现后会更准，
            # 但门槛本身不依赖时钟来源。
            return [], False
        state.peak_speed = max(_clean_metric(state.peak_speed), _clean_metric(s.speed))
        state.peak_key_stroke = max(
            _clean_metric(state.peak_key_stroke), _clean_metric(s.keyStroke)
        )
        if (
            isinstance(s.char_count, int)
            and not isinstance(s.char_count, bool)
            and s.char_count > 0
            and is_finite_number(s.codeLength)
            and s.codeLength < state.peak_code_length
        ):
            state.peak_code_length = _clean_metric(s.codeLength)
        return [], False
    if isinstance(event, SlowCharsCaptured):
        s.slow_chars = list(clean_slow_entries(event.entries))
        return [], False
    if isinstance(event, FastestCharCaptured):
        s.fastest_char_time = _clean_metric(event.time_seconds)
        return [], False
    if isinstance(event, PeaksSnapshotted):
        s.peak_speed = _clean_metric(event.speed)
        s.peak_key_stroke = _clean_metric(event.key_stroke)
        s.peak_code_length = _clean_metric(event.code_length)
        return [], False
    if isinstance(event, TextCommitted):
        return _apply_text_committed(state, event, char_stats, puncts)
    raise TypeError(f"未知事件类型：{type(event)!r}")


def _sync_avg_correct_streak(state: TypingState) -> None:
    """由已闭合正确段累计与当前正确段同步平均连对（ADR-405）。

    平均连对 = 已打文本各段连续正确字的长度均值（1 位小数）；无正确字
    场记 0.0（合法值，不是哨兵）。它是当前已打文本的函数，无“历史最
    大值不回退”语义——删除 / 覆盖后按新文本重算，与最长连对的峰值语
    义不同；纯追加路径由闭合累计逐字维护，覆盖 / 替换 / 删除路径由
    _recompute_correct_streak 全量重算后同步。
    """
    s = state.score_data
    total = state.closed_correct_streak_chars + state.current_correct_streak
    runs = state.closed_correct_streak_runs + (
        1 if state.current_correct_streak > 0 else 0
    )
    s.avg_correct_streak = round(total / runs, 1) if runs > 0 else 0.0


def _sync_avg_wrong_streak(state: TypingState) -> None:
    """由已闭合错误段累计与当前错误段同步平均连错（ADR-407）。

    平均连错 = 已打文本各段连续错误字的长度均值（1 位小数）；无错误字
    场记 0.0（合法值，不是哨兵）。它是当前已打文本的函数，无“历史最
    大值不回退”语义——删除 / 覆盖后按新文本重算，与最长连错的峰值语
    义不同；纯追加路径由闭合累计逐字维护，覆盖 / 替换 / 删除路径由
    _recompute_correct_streak 全量重算后同步。
    """
    s = state.score_data
    total = state.closed_wrong_streak_chars + state.current_wrong_streak
    runs = state.closed_wrong_streak_runs + (1 if state.current_wrong_streak > 0 else 0)
    s.avg_wrong_streak = round(total / runs, 1) if runs > 0 else 0.0


def _recompute_correct_streak(state: TypingState) -> None:
    """从 wrong_char_prefix_sum 全量重算当前连续与本场最长连续正确字数，
    同时重算当前连续错误字数与本场最长连续错误字数（最长连错，见 ADR-403），
    以及已闭合正确段累计与平均连对（见 ADR-405），以及已闭合错误段累计
    与平均连错（见 ADR-407）。

    用于覆盖 / 替换 / 删除路径：已提交位置的正确性被改写或已打文本缩短后，
    增量维护的当前连续不再可信，按已打文本逐位重算。无前缀和条目的位置
    （未实际对文提交，如超打越过 total_chars 的位置）按打断计，不计入
    连续；历史最大值不回退（max(旧最长, 现算最大)，与峰值速度“峰值不
    回退”同款语义，见 ADR-399）。平均连对无不回退语义：它是当前已打
    文本的函数，重算即按新文本取值（见 _sync_avg_correct_streak）。平均连错
    亦然（见 _sync_avg_wrong_streak）。
    """
    s = state.score_data
    prefix = state.wrong_char_prefix_sum
    current = 0
    best = 0
    current_wrong = 0
    best_wrong = 0
    closed_chars = 0
    closed_runs = 0
    closed_wrong_chars = 0
    closed_wrong_runs = 0
    for pos in range(s.char_count):
        if pos not in prefix:
            if current > 0:
                closed_chars += current
                closed_runs += 1
            current = 0
            if current_wrong > 0:
                closed_wrong_chars += current_wrong
                closed_wrong_runs += 1
            current_wrong = 0
            continue
        prev = prefix.get(pos - 1, 0) if pos > 0 else 0
        if prefix[pos] > prev:
            if current > 0:
                closed_chars += current
                closed_runs += 1
            current = 0
            current_wrong += 1
            best_wrong = max(best_wrong, current_wrong)
        else:
            current += 1
            if current > best:
                best = current
            if current_wrong > 0:
                closed_wrong_chars += current_wrong
                closed_wrong_runs += 1
            current_wrong = 0
    state.current_correct_streak = current
    if best > s.longest_correct_streak:
        s.longest_correct_streak = best
    state.current_wrong_streak = current_wrong
    s.longest_wrong_streak = max(s.longest_wrong_streak, best_wrong)
    state.closed_correct_streak_chars = closed_chars
    state.closed_correct_streak_runs = closed_runs
    state.closed_wrong_streak_chars = closed_wrong_chars
    state.closed_wrong_streak_runs = closed_wrong_runs
    _sync_avg_correct_streak(state)
    _sync_avg_wrong_streak(state)


def _apply_text_committed(
    state: TypingState,
    event: TextCommitted,
    char_stats: CharStatsService | None,
    puncts: frozenset[str],
) -> tuple[list[tuple[int, str, bool]], bool]:
    """handle_committed_text 的事件版（逻辑逐行同义）。"""
    s = state.score_data
    text = event.text if isinstance(event.text, str) else ""
    grow_length = clamp_integral(event.grow_length, -MAX_SAFE_COUNT, MAX_SAFE_COUNT, 0)
    if not isinstance(state.plain_doc, str):
        state.plain_doc = ""
    if not isinstance(state.typed_text, str):
        state.typed_text = ""
    state.total_chars = clamp_integral(state.total_chars, 0, MAX_SAFE_COUNT, 0)
    s.char_count = clamp_integral(s.char_count, 0, MAX_SAFE_COUNT, 0)
    char_updates: list[tuple[int, str, bool]] = []
    is_completed = False
    # ADR-687：以已打文本镜像长度为原始字数（char_count 是钳制
    # 后的计分字数，超打时小于镜像）。旧状态/测试替身只有
    # char_count 无镜像时按 plain_doc 前缀补齐（最佳努力）。
    if not state.typed_text and s.char_count > 0:
        state.typed_text = state.plain_doc[: s.char_count]
    state.last_commit_time_ms = _clean_ms(state.last_commit_time_ms)
    state.last_punct_key_time_ms = _clean_ms(state.last_punct_key_time_ms)
    raw_before = len(state.typed_text)
    begin_pos = raw_before + grow_length - len(text)
    if begin_pos < 0:
        return char_updates, is_completed
    new_typed = state.typed_text[:begin_pos] + text
    scored_before = s.char_count
    scored_after = (
        min(len(new_typed), state.total_chars)
        if state.total_chars > 0
        else len(new_typed)
    )
    now_ms = _clean_ms(event.timestamp_ms)

    if grow_length > 0:
        # 纯追加路径（begin_pos == 提交前字数）：新提交的字全部落在未提交
        # 位置，可逐字增量更新当前连续；否则本次提交覆盖了已提交位置的正
        # 确性，增量值不再可信，循环后全量重算，见 ADR-399。
        is_pure_append = begin_pos == raw_before
        if (
            s.char_count == 0
            and s.first_char_time == 0.0
            and state.last_commit_time_ms > 0.0
        ):
            # 首字耗时（ADR-395）：按下「开始」到打出第一个字之间计时器
            # 累计的用时（秒，1 位小数）。锚点是 SessionStarted 写下的
            # last_commit_time_ms；暂停后恢复会重锚，暂停区间不计入，与
            # 用时口径一致；未按「开始」直接提交时锚点为 0，不计量；只计
            # 一次，删光重打不重计（char_count == 0 亦防重开不清字数时
            # 的误计量，见 typing_adapter.py 的 handleStartStatus）。
            s.first_char_time = round((now_ms - state.last_commit_time_ms) / 1000, 1)
        if state.last_commit_time_ms == 0.0:
            state.last_commit_time_ms = now_ms
        elapsed_ms = now_ms - state.last_commit_time_ms
        per_char_ms = elapsed_ms / max(grow_length, 1)

        non_punct_count = _count_non_punct(text, puncts)
        for i in range(len(text)):
            pos = begin_pos + i
            if pos >= state.total_chars or pos >= len(state.plain_doc):
                break
            char = state.plain_doc[pos]
            is_error = not typing_chars_match(text[i], char)
            char_updates.append((pos, char, is_error))

            pre_sum = state.wrong_char_prefix_sum.get(pos - 1, 0) if pos > 0 else 0
            state.wrong_char_prefix_sum[pos] = pre_sum + (1 if is_error else 0)
            s.wrong_char_count = state.wrong_char_prefix_sum.get(pos, 0)
            if is_pure_append:
                # 最长连对（ADR-399）：纯追加路径逐字增量更新——正确字延
                # 续当前连续，错字打断清零；历史最大值不回退。
                # 平均连对（ADR-405）：错字闭合当前正确段（计入已闭合累计），
                # 正确字延续当前连续；同步在本次提交循环后，见下 _sync_avg_correct_streak。
                if is_error:
                    if state.current_correct_streak > 0:
                        state.closed_correct_streak_chars += (
                            state.current_correct_streak
                        )
                        state.closed_correct_streak_runs += 1
                    state.current_correct_streak = 0
                else:
                    state.current_correct_streak += 1
                    if state.current_correct_streak > s.longest_correct_streak:
                        s.longest_correct_streak = state.current_correct_streak
                # 最长连错（ADR-403）：与最长连对对称——错字延续当前连续
                # 错误，正确字打断清零；历史最大值不回退。
                if is_error:
                    state.current_wrong_streak += 1
                    s.longest_wrong_streak = max(
                        s.longest_wrong_streak, state.current_wrong_streak
                    )
                else:
                    # 平均连错（ADR-407）：正确字闭合当前错误段（计入已闭合累计）。
                    if state.current_wrong_streak > 0:
                        state.closed_wrong_streak_chars += state.current_wrong_streak
                        state.closed_wrong_streak_runs += 1
                    state.current_wrong_streak = 0

            state.char_commit_times[pos] = now_ms
            is_phrase = (
                grow_length > 1
                and pos >= s.char_count
                and non_punct_count >= 2
                and text[i] not in puncts
            )
            if is_phrase:
                state.phrase_positions.add(pos)
            if log_debug_enabled():
                log_debug(
                    f"[TypingService] handle_committed_text: "
                    f"s='{text}' grow_length={grow_length} begin_pos={begin_pos} "
                    f"pos={pos} char='{char}' char_count_before={scored_before} "
                    f"elapsed_ms={elapsed_ms:.0f} per_char_ms={per_char_ms:.0f} "
                    f"is_phrase={is_phrase} phrase_positions={sorted(state.phrase_positions)}"
                )
            if char_stats is not None:
                char_stats.accumulate(char, per_char_ms, is_error)

        state.last_commit_time_ms = now_ms
        # ADR-687：超打部分不计分——char_count 钳制到 total_chars
        # （旧实现全额累加，粘贴越界字数灌进成绩/history/totals）。
        s.char_count = scored_after
        if not is_pure_append:
            # 覆盖路径：已提交位置的正确性被改写，增量维护的当前连续不再
            # 可信，按已打文本全量重算（历史最大值不回退），见 ADR-399。
            # 平均连对由重算内同步，见 _recompute_correct_streak。
            _recompute_correct_streak(state)
        else:
            # 平均连对（ADR-405）与平均连错（ADR-407）：纯追加路径的闭合累计
            # 已在循环内逐字维护，提交结束时各同步一次。
            _sync_avg_correct_streak(state)
            _sync_avg_wrong_streak(state)

        if text and state.last_punct_key_time_ms > 0:
            key_ms = state.last_punct_key_time_ms
            if now_ms - key_ms <= 20 and text[-1] in puncts:
                s.biao_ding_count += 1
                state.last_punct_key_time_ms = 0.0

    else:
        for i in range(len(text)):
            if begin_pos + i >= state.total_chars or begin_pos + i >= len(
                state.plain_doc
            ):
                break
            char = state.plain_doc[begin_pos + i]
            is_error = not typing_chars_match(text[i], char)
            char_updates.append((begin_pos + i, char, is_error))

            pre_sum = (
                state.wrong_char_prefix_sum.get(begin_pos + i - 1, 0)
                if begin_pos + i > 0
                else 0
            )
            state.wrong_char_prefix_sum[begin_pos + i] = pre_sum + (
                1 if is_error else 0
            )
            s.wrong_char_count = state.wrong_char_prefix_sum.get(begin_pos + i, 0)

        if grow_length < 0:
            # ADR-687：只清计分区间内真正被删的位置（删超额字
            # 不动计分区间）；提交时刻一并清理，防重打沿用旧时刻。
            for i in range(scored_after, scored_before):
                char_updates.append((i, "", False))
                state.phrase_positions.discard(i)
                state.char_commit_times.pop(i, None)
            state.last_commit_time_ms = now_ms

        s.char_count = scored_after
        # 替换 / 删除路径：已打文本缩短或位置正确性被改写，当前连续按
        # 删除后的已打文本末尾重算（历史最大值不回退），见 ADR-399。
        _recompute_correct_streak(state)

    # ADR-687 不变式收口：错字数恒等于计分区间前缀和末值
    # （删除传空串时旧实现循环不执行、错字残留，字准可为负）；
    # 完成判定统一在收口处（等长替换改对末字同样完成，
    # 旧实现只在追加分支判定）。
    state.typed_text = new_typed
    s.wrong_char_count = (
        state.wrong_char_prefix_sum.get(scored_after - 1, 0) if scored_after > 0 else 0
    )
    if state.total_chars > 0 and scored_after >= state.total_chars and state.is_started:
        last_pos = state.total_chars - 1
        prev_wrong = state.wrong_char_prefix_sum.get(last_pos - 1, 0)
        last_wrong = state.wrong_char_prefix_sum.get(last_pos, prev_wrong)
        if last_wrong == prev_wrong:
            is_completed = True
    return char_updates, is_completed


def replay(
    events: list[TypingEvent] | tuple[TypingEvent, ...],
    char_stats: CharStatsService | None = None,
    penalized_speed_enabled: bool = False,
) -> TypingState:
    """从事件日志折叠出状态（SessionReset 将累加器换新）。
    错一罚五是会话级设置而非事件，故以参数传入并作用于每次换新的
    状态（含 SessionReset 后），否则峰值在罚五开/关时与 live 分叉。"""
    from .services.typing_service import TypingState

    if not isinstance(events, (list, tuple)):
        raise TypeError("events must be a list or tuple")
    enabled = penalized_speed_enabled is True
    state = TypingState()
    state.score_data.penalized_speed_enabled = enabled
    for event in events:
        if isinstance(event, SessionReset):
            state = TypingState()
            state.score_data.penalized_speed_enabled = enabled
            continue
        apply_event(state, event, char_stats)
    return state


def states_equal(a: TypingState, b: TypingState) -> bool:
    """回放等价性比较：除 get_history_record 读时副作用字段
    （date 打戳、word_typing_rate 回写）外逐项比对。"""
    if not hasattr(a, "score_data") or not hasattr(b, "score_data"):
        return False
    sa, sb = a.score_data, b.score_data
    score_fields = (
        "time",
        "key_stroke_count",
        "char_count",
        "wrong_char_count",
        "backspace_count",
        "correction_count",
        "peak_speed",
        "peak_key_stroke",
        "peak_code_length",
        "biao_ding_count",
        "first_char_time",
        "fastest_char_time",
        "longest_correct_streak",
        "longest_wrong_streak",
        "avg_correct_streak",
        "avg_wrong_streak",
        "slow_chars",
        "penalized_speed_enabled",
    )
    if any(getattr(sa, f) != getattr(sb, f) for f in score_fields):
        return False
    state_fields = (
        "total_chars",
        "cursor_position",
        "is_started",
        "is_read_only",
        "wrong_char_prefix_sum",
        "last_commit_time_ms",
        "plain_doc",
        "typed_text",
        "text_id",
        "text_title",
        "peak_speed",
        "peak_key_stroke",
        "peak_code_length",
        "char_commit_times",
        "phrase_positions",
        "current_correct_streak",
        "current_wrong_streak",
        "closed_correct_streak_chars",
        "closed_correct_streak_runs",
        "closed_wrong_streak_chars",
        "closed_wrong_streak_runs",
        "last_punct_key_time_ms",
        "last_punct_key_code",
    )
    return all(getattr(a, f) == getattr(b, f) for f in state_fields)
