"""纯业务逻辑的打字统计服务，无 Qt 依赖。

负责：
- 打字状态管理
- 键数/字数/错误数统计
- 字符统计累积（通过 CharStatsService）

不负责：
- 计时器控制（由 TypingAdapter 负责）
- 文本上色（由 TypingAdapter 负责）
- 信号发射（由 TypingAdapter 负责）
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from time import monotonic

from ...models.entity.session_stat import SessionStat
from ...utils.logger import log_debug, log_debug_enabled
from ...utils.safe_numbers import clamp_integral, is_finite_number
from ..metrics import MetricContext, PeakValues, build_history_record
from ..typing_events import (
    BackspaceCounted,
    CorrectionCounted,
    CursorMoved,
    FastestCharCaptured,
    KeyCounted,
    LogicalKeyCounted,
    PeaksSnapshotted,
    PeaksUpdated,
    PlainDocSet,
    PunctKeyRecorded,
    ReadOnlySet,
    SessionCleared,
    SessionReset,
    SessionStarted,
    SessionStopped,
    SlowCharsCaptured,
    TextCommitted,
    TextIdSet,
    TextTitleSet,
    TimeAdvanced,
    TotalCharsSet,
    TypingEvent,
    apply_event,
    clean_slow_entries,
    replay,
    states_equal,
)
from .char_stats_service import CharStatsService

# 标顶排除标点集——输入法使用标点符号把首选字顶上屏时，
# 标点字符不应参与打词率计算。
# 参考：TypeSunny Score.AddInputStack() 的 ExcludePuncts
EXCLUDE_PUNCTS: frozenset[str] = frozenset(
    "~!@#$%^&*()_+|}{\":?><`[]\\;',./"
    "~！@#￥%……&*（）——+{}|：“”《》？·、【】；‘’，。"
    "…—"  # 省略号、破折号（WPF 特殊处理）
)


@dataclass
class TypingState:
    """打字会话状态。"""

    score_data: SessionStat = field(
        default_factory=lambda: SessionStat(
            time=0.0,
            key_stroke_count=0,
            char_count=0,
            wrong_char_count=0,
            date="",
        )
    )
    total_chars: int = 0
    cursor_position: int = 0
    is_started: bool = False
    is_read_only: bool = False
    wrong_char_prefix_sum: dict[int, int] = field(default_factory=dict)
    last_commit_time_ms: float = 0.0
    plain_doc: str = ""
    # ADR-687：已打文本镜像（下 pane 实际文本，含超打部分）。
    # 计分字数 char_count 钳制到 total_chars，镜像保留超额，
    # 删超额字时计分不回退；删除的 UTF-16 换算按镜像尾部
    # 实际字宽，不再拿 plain_doc 当代理。clear() 与
    # char_count 同口径不清（QML 异步删除事件靠它对齐）。
    typed_text: str = ""
    text_id: int | None = None
    text_title: str = ""
    peak_speed: float = 0.0
    peak_key_stroke: float = 0.0
    peak_code_length: float = float("inf")
    char_commit_times: dict[int, float] = field(default_factory=dict)
    phrase_positions: set[int] = field(default_factory=set)
    last_punct_key_time_ms: float = 0.0
    last_punct_key_code: int = 0
    # 当前连续正确字数（字）：已打文本末尾连续打对的字数，随 TextCommitted
    # 事件折叠；错字打断清零，删除 / 替换后按已打文本末尾重算；是 longest_correct_streak
    # 的计算中间态，不直接落库，见 ADR-399。
    current_correct_streak: int = 0
    # 当前连续错误字数（字）：已打文本末尾连续打错的字数，随 TextCommitted
    # 事件折叠；正确字打断清零，删除 / 替换后按已打文本末尾重算；是 longest_wrong_streak
    # 的计算中间态，不直接落库，见 ADR-403。
    current_wrong_streak: int = 0
    # 已闭合连续正确段的累计字数（字）与段数（段）：随 TextCommitted
    # 事件折叠；正确段被错字打断时闭合计数，删除 / 替换后按已打文本全量
    # 重算；是 avg_correct_streak 的计算中间态，不直接落库，见 ADR-405。
    closed_correct_streak_chars: int = 0
    closed_correct_streak_runs: int = 0
    # 已闭合连续错误段的累计字数（字）与段数（段）：随 TextCommitted
    # 事件折叠；错误段被正确字打断时闭合计数，删除 / 替换后按已打文本全量
    # 重算；是 avg_wrong_streak 的计算中间态，不直接落库，见 ADR-407。
    closed_wrong_streak_chars: int = 0
    closed_wrong_streak_runs: int = 0


class TypingService:
    """打字统计服务，纯业务逻辑。

    职责：
    - 管理打字状态（TypingState）
    - 累积键数、字数、错误数
    - 判断打字完成
    - 字符统计累积（通过 CharStatsService）

    不负责：
    - Qt 计时器（由 TypingAdapter 负责）
    - 文本着色（由 TypingAdapter 负责）
    - 信号发射（由 TypingAdapter 负责）
    """

    # 事件日志上限（ADR-141）：内存中只保留审计轨迹，不写盘。
    # 实测约 242 字节/条，100000 条约 24 MB，约覆盖 1.5 小时持续打字；
    # 超限丢最旧并置 events_truncated，生产代码不调用 verify_replay，
    # 故超限后回放不再等价是可接受的审计损失，不是用户数据丢失
    # （历史记录与字符统计另有持久化）。测试可临时改小该值验证。
    MAX_EVENTS = 100000

    def __init__(
        self,
        char_stats_service: CharStatsService | None = None,
        clock: Callable[[], float] = monotonic,
        penalized_speed_provider: Callable[[], bool] | None = None,
    ):
        self._state = TypingState()
        self._char_stats_service = char_stats_service
        self._events: list[TypingEvent] = []
        self._events_truncated = False
        self._rejected_commits = 0
        # 单调时钟（ADR-144）：用时按真实经过时间实测，不受系统时钟调整影响。
        # clock 只返回单调秒数，绝不用于日期；历史记录日期仍由 datetime.now()
        # 单独打戳。_elapsed_base 为已结算秒数，_run_start 为本次连续运行起点
        # （None 表示未在运行，暂停/停止区间不计入）。二者是服务侧算时间的
        # 草稿，不进 TypingState，故回放比对时不看它们；用时本身仍经
        # TimeAdvanced 事件落到状态，live 与回放一致。
        self._clock = clock if callable(clock) else monotonic
        self._penalized_speed_provider = (
            penalized_speed_provider if callable(penalized_speed_provider) else None
        )
        if isinstance(
            char_stats_service, (str, bytes, list, tuple, dict, set, int, float, bool)
        ):
            self._char_stats_service = None
        self._sync_penalized_speed()
        self._elapsed_base: float = 0.0
        self._run_start: float | None = None

    @property
    def rejected_commits(self) -> int:
        """因只读态被拒的提交次数（实例生命周期累计，仅诊断用）。"""
        return self._rejected_commits

    @property
    def events(self) -> tuple[TypingEvent, ...]:
        """本次服务实例的事件日志（审计轨迹；回放可复现 live 状态）。"""
        return tuple(self._events)

    @property
    def events_truncated(self) -> bool:
        """事件日志是否因超限丢过最旧事件（此时回放可能不再等价）。"""
        return self._events_truncated

    def _penalized_speed_enabled(self) -> bool:
        if self._penalized_speed_provider is None:
            return False
        try:
            return self._penalized_speed_provider() is True
        except Exception:
            return False

    def _sync_penalized_speed(self) -> None:
        """把配置开关同步进当前 score_data（speed 的唯一口径，ADR-147）。
        回放侧以同一参数重建，峰值才不会在罚五开/关时分叉。"""
        self._state.score_data.penalized_speed_enabled = self._penalized_speed_enabled()

    def sync_penalized_speed(self) -> None:
        """供 Adapter 在开关切换时立即同步，无需等下一个事件。"""
        self._sync_penalized_speed()

    def _now(self) -> float:
        """单调时钟读数清洗（ADR-720）：非有限/非数值回退 monotonic，
        杜绝 'x'*1000 字符串重复驻留 timestamp。"""
        try:
            value = self._clock()
        except Exception:
            return monotonic()
        return float(value) if is_finite_number(value) else monotonic()

    def verify_replay(self) -> bool:
        """回放等价性：事件日志折叠出的状态与 live 状态逐项一致。"""
        self._sync_penalized_speed()
        return states_equal(
            replay(
                self._events,
                penalized_speed_enabled=self._penalized_speed_enabled(),
            ),
            self._state,
        )

    def _append_event(self, event: TypingEvent) -> None:
        self._events.append(event)
        cap = clamp_integral(self.MAX_EVENTS, 1, 10_000_000, 100000)
        if len(self._events) > cap:
            excess = len(self._events) - cap
            del self._events[:excess]
            self._events_truncated = True

    def _record(self, event: TypingEvent) -> None:
        self._append_event(event)
        apply_event(self._state, event, self._char_stats_service)
        self._sync_penalized_speed()

    @property
    def state(self) -> TypingState:
        return self._state

    @property
    def score_data(self) -> SessionStat:
        return self._state.score_data

    @property
    def type_speed(self) -> float:
        return self._state.score_data.speed

    @property
    def key_stroke(self) -> float:
        return self._state.score_data.keyStroke

    @property
    def code_length(self) -> float:
        return self._state.score_data.codeLength

    @property
    def wrong_num(self) -> int:
        return self._state.score_data.wrong_char_count

    @property
    def backspace_count(self) -> int:
        return self._state.score_data.backspace_count

    @property
    def correction_count(self) -> int:
        return self._state.score_data.correction_count

    @property
    def key_accuracy(self) -> float:
        return self._state.score_data.keyAccuracy

    @property
    def char_num(self) -> str:
        return f"{self._state.score_data.char_count}/{self._state.total_chars}"

    @property
    def typing_progress(self) -> float:
        if self._state.total_chars <= 0:
            return 0.0
        return self._state.score_data.char_count / self._state.total_chars

    @property
    def total_time(self) -> float:
        return self._state.score_data.time

    @property
    def text_id(self) -> int | None:
        return self._state.text_id

    @property
    def plain_doc(self) -> str:
        return self._state.plain_doc

    @property
    def text_title(self) -> str:
        return self._state.text_title

    @property
    def peak_speed(self) -> float:
        return self._state.peak_speed

    @property
    def peak_key_stroke(self) -> float:
        return self._state.peak_key_stroke

    @property
    def peak_code_length(self) -> float:
        return self._state.peak_code_length

    def update_peaks(self) -> None:
        self._record(PeaksUpdated())

    def snapshot_peaks(self) -> None:
        """完成时把运行时峰值回填到 SessionStat（供 ScoreDTO 读取）。"""
        self._record(
            PeaksSnapshotted(
                speed=self._state.peak_speed,
                key_stroke=self._state.peak_key_stroke,
                code_length=self._state.peak_code_length,
            )
        )

    def start(self) -> None:
        """开始打字。

        timestamp_ms 从此是单调毫秒（clock()*1000），只看差值，绝对值
        无意义；已在运行则不重锚起点，暂停恢复同样经此重锚。
        """
        self._record(SessionStarted(timestamp_ms=self._now() * 1000))
        if self._run_start is None:
            self._run_start = self._now()

    def update_elapsed(self) -> None:
        """按单调时钟刷新 score_data.time（ADR-144）。

        用时 = 已结算秒数 + 本次连续运行区间。差值经 TimeAdvanced 事件
        落到状态，绝不直接赋值 score_data.time，否则回放对不上。
        差值 <= 0 时不记事件（已结算、时钟未前进、或此前混用
        accumulate_time 把时间推前时，单调时钟追上前不重复计）。
        """
        base = self._elapsed_base if is_finite_number(self._elapsed_base) else 0.0
        if self._run_start is not None and is_finite_number(self._run_start):
            current = base + (self._now() - float(self._run_start))
        else:
            current = base
        score_time = self._state.score_data.time
        delta = current - (score_time if is_finite_number(score_time) else 0.0)
        if delta > 0:
            self._record(TimeAdvanced(interval=delta))

    def stop(self) -> None:
        """停止打字：先结算本次运行区间并冻结用时，再记停止事件。"""
        if self._run_start is not None and is_finite_number(self._run_start):
            base = self._elapsed_base if is_finite_number(self._elapsed_base) else 0.0
            self._elapsed_base = base + (self._now() - float(self._run_start))
        self._run_start = None
        self.update_elapsed()
        self._record(SessionStopped())

    def clear(self) -> None:
        """清空统计数据。

        注意：char_count 和 wrong_char_count 不在此处归零。
        它们由 handle_committed_text 触发更新对应方法隐式归零。
        若在此提前归零，QML 侧尚未完成的 onTextChanged 事件会以 char_count=0
        计算出负数 beginPos，导致 QTextCursor 越界。
        单调时钟草稿同步归零：全新开始时 start() 会重新锚定。
        """
        self._record(SessionCleared())
        self._elapsed_base = 0.0
        self._run_start = None

    def reset(self) -> None:
        """重置所有状态。"""
        # 状态换新，旧事件不再是当前状态的审计轨迹，直接清空：
        # 回放从 [SessionReset] 起仍与新状态一致，且不跨会话攒内存。
        self._events = []
        self._events_truncated = False
        self._events.append(SessionReset())
        self._state = TypingState()
        self._sync_penalized_speed()
        self._elapsed_base = 0.0
        self._run_start = None

    def set_total_chars(self, total: int) -> None:
        """设置总字符数。"""
        self._record(TotalCharsSet(total=total))

    def set_plain_doc(self, text: str) -> None:
        """设置目标文本。"""
        self._record(PlainDocSet(text=text))

    def set_text_id(self, text_id: int | None) -> None:
        """设置当前文本ID。"""
        self._record(TextIdSet(text_id=text_id))

    def set_text_title(self, title: str) -> None:
        """设置当前文本标题。"""
        self._record(TextTitleSet(title=title))

    def set_read_only(self, read_only: bool) -> bool:
        """设置只读状态，返回是否发生变化。"""
        if not isinstance(read_only, bool):
            return False
        if self._state.is_read_only != read_only:
            self._record(ReadOnlySet(read_only=read_only))
            return True
        return False

    def set_cursor_position(self, pos: int) -> None:
        """设置光标位置。"""
        self._record(CursorMoved(position=pos))

    def accumulate_key(self) -> None:
        """累积键数。"""
        self._record(KeyCounted())

    def accumulate_logical_key(self, count: int = 1) -> None:
        """和弦模式：按逻辑击键数累积（ADR-145）。

        一个和弦（一次提交的若干字符）视为若干次逻辑击键；非正数忽略。
        正向逻辑击键与退格击键均由 TypingAdapter 在明确的输入事件边界
        调用，不在此处做时间窗口去重，避免把普通输入误判为和弦。
        """
        if clamp_integral(count, 0, 2**31 - 1, 0) <= 0:
            return
        self._record(LogicalKeyCounted(count=count))

    def accumulate_backspace(self) -> None:
        """累积退格键按下次数。"""
        self._record(BackspaceCounted())

    def accumulate_correction(self) -> None:
        """累积回改次数（一次删除操作算一次）。"""
        self._record(CorrectionCounted())

    def accumulate_time(self, interval: float) -> None:
        """累积时间（遗留/测试用，生产路径改走 update_elapsed）。

        保留以兼容只用固定步长推进时间的旧测试；生产适配器不再调用它。
        注意：同一会话内不要与 update_elapsed 混用，否则单调时钟追上
        accumulate_time 推前的时间之前，update_elapsed 的差值为负会被忽略。
        """
        self._record(TimeAdvanced(interval=interval))

    def record_punct_key(self, key_code: int) -> None:
        self._record(
            PunctKeyRecorded(key_code=key_code, timestamp_ms=self._now() * 1000)
        )

    @staticmethod
    def _count_non_punct(text: str) -> int:
        """统计文本中非标点字符数（用于标顶场景的打词判定）。"""
        return sum(1 for c in text if c not in EXCLUDE_PUNCTS)

    def handle_committed_text(
        self, s: str, grow_length: int
    ) -> tuple[list[tuple[int, str, bool]], bool]:
        """处理文本提交事件。

        Args:
            s: 本次提交的子串
            grow_length: 字符数增量（>0 增, <0 删, =0 替换）

        Returns:
            tuple: (char_updates, is_completed)
                char_updates: [(pos, char, is_error), ...] 需要更新的字符列表
                is_completed: 是否打字完成
        """
        if self._state.is_read_only:
            # 完成态/载文锁定期的迟到 onTextChanged：状态所有者直接拒收，
            # 不再只依赖 Adapter 的调用方守卫（防御纵深）。
            self._rejected_commits += 1
            if log_debug_enabled():
                log_debug("[TypingService] handle_committed_text rejected: read-only")
            return [], False
        event = TextCommitted(
            text=s, grow_length=grow_length, timestamp_ms=self._now() * 1000
        )
        self._append_event(event)
        return apply_event(self._state, event, self._char_stats_service)

    def flush_char_stats(self) -> None:
        """刷新字符统计。"""
        flush = getattr(self._char_stats_service, "flush_async", None)
        if callable(flush):
            flush()

    def capture_slow_chars(self) -> None:
        """捕获慢字条目与最快字耗时到 score_data 中。

        必须在 flush_char_stats() 之前调用，否则 _dirty 被清空后无法获取。
        最快字耗时与慢字条目同调用点捕获（见 ADR-397）。
        """
        if self._char_stats_service is not None and callable(
            getattr(self._char_stats_service, "get_slow_entries", None)
        ):
            log_debug(
                f"[TypingService] capture_slow_chars: "
                f"plain_doc='{self._state.plain_doc}' "
                f"phrase_positions={sorted(self._state.phrase_positions)}"
            )
            try:
                entries = self._char_stats_service.get_slow_entries(
                    self._state.plain_doc,
                    phrase_positions=self._state.phrase_positions,
                )
            except Exception:
                entries = ()
            self._record(SlowCharsCaptured(entries=clean_slow_entries(entries)))
            fastest_getter = getattr(
                self._char_stats_service, "get_fastest_char_time", None
            )
            if callable(fastest_getter):
                try:
                    fastest = fastest_getter()
                except Exception:
                    fastest = 0.0
                self._record(FastestCharCaptured(time_seconds=fastest))
            log_debug(
                f"[TypingService] capture_slow_chars result: {self._state.score_data.slow_chars}"
            )

    def get_history_record(self) -> dict[str, float | int | str | list]:
        """获取历史记录。

        NOTE: slow_chars 可能已由外部在 flush_char_stats() 之前捕获到
        score_data.slow_chars 中（见 TypingAdapter._check_typing_complete）。
        优先使用预捕获值，避免 flush 后 _dirty 为空导致数据丢失。
        """
        self._state.score_data.date = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        word_typing_rate = self._compute_word_typing_rate()
        self._state.score_data.word_typing_rate = word_typing_rate
        slow_chars = list(clean_slow_entries(self._state.score_data.slow_chars))
        if not slow_chars and self._char_stats_service:
            try:
                slow_chars = list(
                    clean_slow_entries(
                        self._char_stats_service.get_slow_entries(
                            self._state.plain_doc,
                            phrase_positions=self._state.phrase_positions,
                        )
                    )
                )
            except Exception:
                slow_chars = []
        # 最慢字耗时与记录 slowChars 同源：回退路径现算出的慢字条目也在此
        # 回写进 score_data，注册表取值（ctx.stat.slowest_char_time）与
        # 记录 slowChars 读同一份慢字条目，见 ADR-389。
        self._state.score_data.slow_chars = slow_chars
        # 最快字耗时与记录 fastestCharTime 同源：回退路径现算的最快字耗时
        # 也在此回写进 score_data，注册表取值（ctx.stat.fastest_char_time）
        # 与记录 fastestCharTime 读同一份会话缓存，见 ADR-397；已捕获场
        # fastest_char_time 非 0 不重算（只计一次）。
        if self._state.score_data.fastest_char_time == 0.0:
            fastest_getter = getattr(
                self._char_stats_service, "get_fastest_char_time", None
            )
            if callable(fastest_getter):
                try:
                    fastest = fastest_getter()
                except Exception:
                    fastest = 0.0
                self._state.score_data.fastest_char_time = (
                    float(fastest) if is_finite_number(fastest) and fastest > 0 else 0.0
                )
        return build_history_record(
            MetricContext(
                stat=self._state.score_data,
                peaks=PeakValues(
                    speed=self._state.peak_speed,
                    key_stroke=self._state.peak_key_stroke,
                    code_length=self._state.peak_code_length,
                ),
                word_typing_rate=word_typing_rate,
            ),
            date=self._state.score_data.date,
            slow_chars=slow_chars,
        )

    def _compute_word_typing_rate(self) -> float:
        """计算打词率：词组字符数 / 总已输入字符数 × 100。

        词组判定基于文本长度变化（grow_length > 1），而非时间间隔。
        分母为当前已输入的全部字符（含标点、英文、数字），
        符合「打词数占总字数比率」的直觉定义。
        标点字符不参与打词率计算（由 EXCLUDE_PUNCTS 过滤）。
        """
        phrase = self._state.phrase_positions
        total_input = self._state.score_data.char_count

        if log_debug_enabled():
            log_debug(
                f"[TypingService] _compute_word_typing_rate: "
                f"total_input={total_input} phrase_positions={sorted(phrase)}"
            )

        if total_input <= 0 or not phrase:
            log_debug(
                "[TypingService] _compute_word_typing_rate: no input or no phrases → 0.0"
            )
            return 0.0

        word_chars = sum(1 for pos in phrase if pos < total_input)

        log_debug(
            f"[TypingService] _compute_word_typing_rate: "
            f"total_input={total_input} word_chars={word_chars}"
        )

        rate = round(word_chars / total_input * 100, 2)
        log_debug(f"[TypingService] _compute_word_typing_rate: result={rate}%")
        return rate
