"""打字统计 Qt 适配层。

将纯业务逻辑的 TypingService 与 Qt 框架连接。

负责：
- Qt 计时器管理
- 文本着色（QTextCursor）
- 信号发射

不负责：
- 打字统计逻辑（由 TypingService 负责）
- 状态管理（由 TypingService 负责）
- 字符统计累积（由 TypingService 负责）
- 成绩提交（typetype-server 耦合已移除，ADR-013）
"""

from PySide6.QtCore import QObject, QThreadPool, QTimer, Signal, Slot
from PySide6.QtGui import QColor, QTextCharFormat, QTextCursor
from PySide6.QtQuick import QQuickTextDocument

from ...application.gateways.score_gateway import ScoreGateway
from ...application.session_context import SourceMode, TypingSessionContext
from ...config.runtime_config import RuntimeConfig
from ...domain.metrics import MetricContext, PeakValues, build_slice_stats
from ...domain.services.typing_service import TypingService


class TypingAdapter(QObject):
    """打字统计 Qt 适配层。"""

    # 信号定义
    typeSpeedChanged = Signal()
    keyStrokeChanged = Signal()
    codeLengthChanged = Signal()
    charNumChanged = Signal()
    totalTimeChanged = Signal()
    typingEnded = Signal()
    readOnlyChanged = Signal()
    historyRecordUpdated = Signal(dict)
    backspaceChanged = Signal()
    correctionChanged = Signal()
    keyAccuracyChanged = Signal()
    pauseChanged = Signal()

    def __init__(
        self,
        typing_service: TypingService,
        score_gateway: ScoreGateway,
        time_interval: float = 0.15,
        session_context: TypingSessionContext | None = None,
        runtime_config: RuntimeConfig | None = None,
    ):
        super().__init__()
        self._typing_service = typing_service
        self._score_gateway = score_gateway
        self._session_context = session_context
        self._runtime_config = runtime_config
        self.timeInterval = time_interval

        # Qt 相关
        self._rich_doc = None
        self._cursor = None
        self._no_fmt = QTextCharFormat()
        self._correct_fmt = QTextCharFormat()
        self._error_fmt = QTextCharFormat()
        self._match_color_format()

        # 刷新定时器：仅用于周期性刷新显示，用时由 TypingService 按单调
        # 时钟实测（ADR-144），与 tick 频率无关，不在此处累加固定步长。
        self._second_timer = QTimer()
        self._second_timer.timeout.connect(self._refresh_time)
        self._second_timer.setInterval(int(self.timeInterval * 1000))

        # 后台线程池
        self._thread_pool = QThreadPool.globalInstance()

        # 载文模式片索引（None = 非分片模式）
        self._slice_index: int | None = None
        # 分片完成时的 score_data 快照（在 _check_typing_complete 中捕获）
        self._last_slice_stats: dict | None = None
        self._is_paused = False

        # 信号发射缓存（避免无变化时重复触发 QML 重新评估）
        self._last_backspace_count = 0
        self._last_correction_count = 0

    def _match_color_format(self) -> None:
        self._no_fmt.setBackground(QColor("transparent"))
        self._correct_fmt.setBackground(QColor("gray"))
        self._error_fmt.setBackground(QColor("red"))

    def _color_text(self, begin_pos: int, n: int, fmt: QTextCharFormat) -> None:
        if not self._cursor or not self._rich_doc:
            return
        if begin_pos < 0:
            return
        # 从 cursor 自身的 document 获取长度，避免 _rich_doc 被 QML 替换后长度不同步
        try:
            cursor_doc = self._cursor.document()
            if cursor_doc is None:
                return
            doc_len = cursor_doc.characterCount()
        except RuntimeError:
            return
        # characterCount 包含末尾隐含段落分隔符（+1），setPosition 允许 [0, characterCount]
        # 还需确保 begin_pos + n 不超出文档范围，避免 movePosition 越界
        if begin_pos + n > doc_len or begin_pos >= doc_len:
            return
        self._cursor.setPosition(begin_pos)
        self._cursor.setPosition(begin_pos + n, QTextCursor.MoveMode.KeepAnchor)
        self._cursor.setCharFormat(fmt)

    @staticmethod
    def _utf16_len(text: str) -> int:
        return len(text.encode("utf-16-le")) // 2

    def _codepoint_delta_from_utf16_delta(self, s: str, grow_length: int) -> int:
        if grow_length == 0:
            return 0

        if grow_length > 0:
            units = 0
            count = 0
            for char in s:
                units += self._utf16_len(char)
                count += 1
                if units >= grow_length:
                    break
            return count

        target_units = abs(grow_length)
        units = 0
        count = 0
        char_count = self._typing_service.score_data.char_count
        text_before_cursor = self._typing_service.state.plain_doc[:char_count]
        for char in reversed(text_before_cursor):
            units += self._utf16_len(char)
            count += 1
            if units >= target_units:
                break
        return -count

    def _color_char_at(self, char_pos: int, fmt: QTextCharFormat) -> None:
        plain_doc = self._typing_service.state.plain_doc
        if char_pos < 0 or char_pos >= len(plain_doc):
            return
        qt_pos = self._utf16_len(plain_doc[:char_pos])
        qt_len = self._utf16_len(plain_doc[char_pos])
        self._color_text(qt_pos, qt_len, fmt)

    def _clear_formatting(self) -> None:
        """清除 QTextDocument 上的所有字符格式（着色），不改文本内容。"""
        if not self._rich_doc:
            return
        cursor = QTextCursor(self._rich_doc)
        cursor.select(QTextCursor.SelectionType.Document)
        cursor.setCharFormat(QTextCharFormat())

    def _refresh_time(self) -> None:
        """刷新用时显示。用时由 TypingService 按单调时钟实测，此处只负责取值与通知。"""
        self._typing_service.update_elapsed()
        self.totalTimeChanged.emit()
        self.typeSpeedChanged.emit()
        self.keyStrokeChanged.emit()
        self.keyAccuracyChanged.emit()

    def sync_penalized_speed(self) -> None:
        """把错一罚五开关同步进当前会话（开关切换时立即生效）。"""
        sync = getattr(self._typing_service, "sync_penalized_speed", None)
        if sync is not None:
            sync()
        self._emit_typing_signals()

    @property
    def chord_mode_enabled(self) -> bool:
        """当前是否开启和弦模式（实时读取配置，未注入配置时视为关闭）。"""
        if self._runtime_config is None:
            return False
        return bool(self._runtime_config.typing.chord_mode_enabled)

    def _reset_signal_cache(self) -> None:
        """同步 backspace/correction 缓存，避免 clear() 后重复发射信号。"""
        self._last_backspace_count = self._typing_service.score_data.backspace_count
        self._last_correction_count = self._typing_service.score_data.correction_count

    def _emit_typing_signals(self) -> None:
        self._typing_service.update_peaks()
        self.charNumChanged.emit()
        self.codeLengthChanged.emit()
        self.typeSpeedChanged.emit()
        self.keyStrokeChanged.emit()
        self.keyAccuracyChanged.emit()
        backspace_count = self._typing_service.score_data.backspace_count
        if backspace_count != self._last_backspace_count:
            self._last_backspace_count = backspace_count
            self.backspaceChanged.emit()
        correction_count = self._typing_service.score_data.correction_count
        if correction_count != self._last_correction_count:
            self._last_correction_count = correction_count
            self.correctionChanged.emit()

    def _set_paused(self, paused: bool) -> None:
        if self._is_paused != paused:
            self._is_paused = paused
            self.pauseChanged.emit()

    def _check_typing_complete(self) -> bool:
        if (
            self._typing_service.state.total_chars > 0
            and self._typing_service.state.score_data.char_count
            >= self._typing_service.state.total_chars
            and self._typing_service.state.is_started
        ):
            self._typing_service.stop()
            self._second_timer.stop()
            # stop() 已按单调时钟结算最终用时；补发时间信号，让上方实时
            # 用时刷新到最终值，与随后写入历史记录的快照值一致（ADR-144，
            # 否则完成瞬间上下两处对不上，分片模式每片重现）。
            self.totalTimeChanged.emit()
            self.typeSpeedChanged.emit()
            self.keyStrokeChanged.emit()
            self.keyAccuracyChanged.emit()
            self._set_paused(False)
            changed = self._typing_service.set_read_only(True)
            if changed:
                self.readOnlyChanged.emit()
            # 捕获慢字和峰值（必须在 flush_char_stats 之前，否则 _dirty 被清空）
            ts = self._typing_service
            ts.update_peaks()
            ts.snapshot_peaks()
            ts.capture_slow_chars()

            self._typing_service.flush_char_stats()

            # 分片模式：在任何清理之前捕获 score_data 快照
            if self._slice_index is not None:
                s = self._typing_service.score_data
                self._last_slice_stats = build_slice_stats(
                    MetricContext(
                        stat=s,
                        peaks=PeakValues(
                            speed=self._typing_service.peak_speed,
                            key_stroke=self._typing_service.peak_key_stroke,
                            code_length=self._typing_service.peak_code_length,
                        ),
                    ),
                    slow_chars=s.slow_chars,
                )

            # 通知状态机完成当前会话
            if self._session_context:
                self._session_context.complete_typing()

            # 必须在 typingEnded.emit() 之前构建 history record，
            # 因为 QML 的 onTypingEnded 回调会同步触发 loadNextSlice →
            # prepare_for_text_load → clear()，清零 time/key_stroke 等数据
            record = self._typing_service.get_history_record()
            if self._slice_index is not None:
                record["slice_index"] = self._slice_index

            # 分片完成后到下一段加载前存在异步窗口，upperPane 可能被先清空。
            # 若此时残留 onTextChanged 进入 handleCommittedText，旧位置会命中空文档导致
            # QTextCursor::setPosition 越界。先置空 cursor，待 handleLoadedText 恢复。
            self._cursor = None

            self.typingEnded.emit()
            self.historyRecordUpdated.emit(record)
            return True
        return False

    def prepare_for_text_load(self) -> None:
        """为新一轮载文做准备：停止当前输入并锁定输入区。

        无论是全文载文还是分片载文，都走此方法准备。
        后续 QML 侧 applyLoadedText → handleLoadedText 会完成完整初始化。

        注意：不在此处调用 clear() 归零 char_count/time 等数据。
        原因：QML 侧 lowerPane.text = "" 触发的 onTextChanged 事件是异步的，
        可能在 clear() 之后才执行，此时 char_count 已归零，
        onTextChanged 用旧 growLength 计算出的 begin_pos 会是负数，
        导致 QTextCursor::setPosition 越界。
        清零逻辑统一在 handleLoadedText 中执行，此时新文本已就绪，
        不会有旧 onTextChanged 事件产生负位置。
        """
        self._second_timer.stop()
        self._typing_service.stop()
        self._set_paused(False)
        changed = self._typing_service.set_read_only(True)
        if changed:
            self.readOnlyChanged.emit()

    def shuffle_and_prepare(self) -> tuple[str, str] | None:
        """乱序当前文本并准备加载。

        Returns:
            (shuffled_text, title) 元组，或 None（无文本时）。
        """
        import random

        text = self._typing_service.plain_doc
        if not text:
            return None

        chars = list(text)
        random.shuffle(chars)
        shuffled = "".join(chars)
        title = self._typing_service.text_title

        self.prepare_for_text_load()
        return shuffled, title

    # 对外公开的 Slot 方法

    def handlePressed(self) -> None:
        if self._typing_service.state.is_started:
            # 暂停态下用户直接打字：重启计时器，清除暂停标记（无需 Enter 解冻）
            if self._is_paused and not self._second_timer.isActive():
                self._second_timer.start()
                self._set_paused(False)
            # 和弦模式：物理按键不在此处计数，正向逻辑击键由文本提交统一统计
            # （避免 Wayland/macOS 全局监听器对和弦内每个物理键重复累加）。
            if self.chord_mode_enabled:
                return
            self._typing_service.accumulate_key()
            self._typing_service.update_peaks()
            self.keyStrokeChanged.emit()
            self.codeLengthChanged.emit()
            self.keyAccuracyChanged.emit()

    def handleBackspace(self) -> None:
        if self._typing_service.state.is_started:
            self._typing_service.accumulate_backspace()
            # 和弦模式：退格作为一次独立逻辑击键（普通模式已由 handlePressed
            # 计入，和弦模式下 handlePressed 被抑制，故在此补计一次）。
            if self.chord_mode_enabled:
                self._typing_service.accumulate_logical_key()
            self.backspaceChanged.emit()
            self.keyStrokeChanged.emit()
            self.keyAccuracyChanged.emit()

    def handleCorrection(self) -> None:
        if self._typing_service.state.is_started:
            self._typing_service.accumulate_correction()
            self.correctionChanged.emit()
            self.keyStrokeChanged.emit()
            self.keyAccuracyChanged.emit()

    def recordPunctKey(self, key_code: int) -> None:
        if self._typing_service.state.is_started:
            self._typing_service.record_punct_key(key_code)

    def handleCommittedText(self, s: str, grow_length: int) -> None:
        # 评分完成后的异步窗口内 UpperPane 可能已被清空，此时残留的 IME
        # 回流或 onTextChanged 会产生越界 setPosition。read_only 已在
        # _check_typing_complete 中优先设置，直接拒绝即可。
        if self._typing_service.state.is_read_only:
            return

        # 特殊平台（Wayland/macOS）：handlePressed 不在 onTextChanged 中调用，
        # 需要在此处处理暂停恢复——重启计时器，让当前字符被正常计入。
        if self._is_paused and self._typing_service.state.is_started:
            if not self._second_timer.isActive():
                self._second_timer.start()
            self._set_paused(False)
        codepoint_grow_length = self._codepoint_delta_from_utf16_delta(s, grow_length)
        char_updates, is_completed = self._typing_service.handle_committed_text(
            s, codepoint_grow_length
        )

        # 和弦模式：按本次实际提交的字符数计逻辑击键（和弦内多余物理按键
        # 不重复累加）；删除/退格路径由 handleBackspace 单独计一次，避免
        # 重复计数。计码点数而非 UTF-16 长度，与 char_count 口径一致。
        if self.chord_mode_enabled and codepoint_grow_length > 0:
            self._typing_service.accumulate_logical_key(codepoint_grow_length)

        if self._cursor and char_updates:
            self._cursor.beginEditBlock()
            try:
                if codepoint_grow_length > 0:
                    # 新增字符：着色
                    for pos, char, is_error in char_updates:
                        if char:
                            self._color_char_at(
                                pos,
                                self._correct_fmt if not is_error else self._error_fmt,
                            )
                else:
                    # 删除/替换：着色
                    for pos, char, is_error in char_updates:
                        if char:
                            self._color_char_at(
                                pos,
                                self._correct_fmt if not is_error else self._error_fmt,
                            )
                        else:
                            self._color_char_at(pos, self._no_fmt)
            finally:
                self._cursor.endEditBlock()

        self._emit_typing_signals()

        if is_completed:
            self._check_typing_complete()

    @Slot(QQuickTextDocument)
    @Slot(QQuickTextDocument, str)
    def handleLoadedText(self, quick_doc: QQuickTextDocument, text: str = "") -> None:
        if not quick_doc:
            return
        self._rich_doc = quick_doc.textDocument()
        # 清除上一轮打字留下的着色格式，不改文本内容
        self._clear_formatting()
        plain_doc = self._rich_doc.toPlainText()
        self._cursor = QTextCursor(self._rich_doc)
        # 停止计时器（F3 重打等路径直接调用 handleLoadedText，不经过 prepare_for_text_load）
        self._second_timer.stop()
        # 先 set_total_chars（归零 char_count），再 set_plain_doc（设置文本）
        # 避免 set_plain_doc 触发 onTextChanged 时 char_count 仍为旧值导致负位置
        self._typing_service.set_total_chars(len(plain_doc))
        self._typing_service.set_plain_doc(plain_doc)
        self._typing_service.clear()
        self._reset_signal_cache()
        self._typing_service.stop()
        self._set_paused(False)
        self._emit_typing_signals()
        changed = self._typing_service.set_read_only(False)
        if changed:
            self.readOnlyChanged.emit()

    def handleLoadFailed(self) -> None:
        """Leave the loading state without turning an error message into text."""
        self._cursor = None
        changed = self._typing_service.set_read_only(False)
        if changed:
            self.readOnlyChanged.emit()

    def setTextTitle(self, title: str) -> None:
        """设置当前文本标题（用于上传）。"""
        self._typing_service.set_text_title(title)

    def setTextId(self, text_id: int | None) -> None:
        """设置当前文本ID（用于成绩提交）。"""
        self._typing_service.set_text_id(text_id)
        if self._session_context:
            self._session_context.set_text_id(text_id)

    def handleStartStatus(self, status: bool) -> None:
        if self._typing_service.state.is_started != status:
            if status:
                was_paused = self._is_paused
                self._set_paused(False)
                # 从暂停恢复时不应清空已有成绩；只有全新开始才归零
                if not was_paused:
                    self._typing_service.clear()
                    self._reset_signal_cache()
                self._typing_service.start()
                self._second_timer.start()
                if self._session_context:
                    self._session_context.start_typing()
                self.backspaceChanged.emit()
                self.correctionChanged.emit()
            else:
                self._second_timer.stop()
                self._typing_service.stop()
                # 不清除 is_paused：保留暂停状态以便 QML 检测恢复路径
                self._typing_service.clear()
                self._reset_signal_cache()
                self.backspaceChanged.emit()
                self.correctionChanged.emit()
        elif not status:
            # is_started 已为 False 时再次调用（如清空输入区）：保留 is_paused
            self._typing_service.clear()
            self._reset_signal_cache()
            self.backspaceChanged.emit()
            self.correctionChanged.emit()
        changed = self._typing_service.set_read_only(False)
        if changed:
            self.readOnlyChanged.emit()

    @property
    def text_read_only(self) -> bool:
        return self._typing_service.state.is_read_only

    @property
    def score_data(self):
        return self._typing_service.score_data

    @property
    def cursor_position(self) -> int:
        return self._typing_service.state.cursor_position

    @property
    def is_started(self) -> bool:
        return self._typing_service.state.is_started

    @property
    def is_paused(self) -> bool:
        return self._is_paused

    @property
    def total_time(self) -> float:
        return self._typing_service.total_time

    @property
    def type_speed(self) -> float:
        return self._typing_service.type_speed

    @property
    def key_stroke(self) -> float:
        return self._typing_service.key_stroke

    @property
    def code_length(self) -> float:
        return self._typing_service.code_length

    @property
    def wrong_num(self) -> int:
        return self._typing_service.wrong_num

    @property
    def backspace_count(self) -> int:
        return self._typing_service.backspace_count

    @property
    def correction_count(self) -> int:
        return self._typing_service.correction_count

    @property
    def key_accuracy(self) -> float:
        return self._typing_service.key_accuracy

    @property
    def char_num(self) -> str:
        return self._typing_service.char_num

    @property
    def typing_progress(self) -> float:
        return self._typing_service.typing_progress

    @property
    def text_title(self) -> str:
        return self._typing_service.text_title

    @property
    def plain_doc(self) -> str:
        return self._typing_service.plain_doc

    def pauseTyping(self) -> bool:
        """暂停当前跟打：保留成绩，停止计时，但不锁定输入区（可被输入打断）。

        与完成态（read_only=True）不同，暂停态下输入区仍可编辑，
        用户直接打字即可恢复计时，无需先按 Enter 解冻。
        """
        if self._is_paused:
            return False
        if not self._typing_service.state.is_started:
            return False
        total_chars = self._typing_service.state.total_chars
        char_count = self._typing_service.score_data.char_count
        if total_chars <= 0 or char_count >= total_chars:
            return False

        self._second_timer.stop()
        self._typing_service.stop()
        self._set_paused(True)
        return True

    def resumeTyping(self) -> bool:
        """恢复暂停的跟打（Enter 键触发的显式恢复）。

        注意：输入区从未被锁定，所以无需 set_read_only(False)。
        计时器在此处重启；字符统计在用户下次打字时自然恢复。
        """
        if not self._is_paused:
            return False
        total_chars = self._typing_service.state.total_chars
        char_count = self._typing_service.score_data.char_count
        if total_chars <= 0 or char_count >= total_chars:
            self._set_paused(False)
            return False

        self._typing_service.start()
        self._second_timer.start()
        self._set_paused(False)
        return True

    def toggleTypingPause(self) -> bool:
        if self._is_paused:
            return self.resumeTyping()
        return self.pauseTyping()

    def setCursorPosition(self, new_pos: int):
        self._typing_service.set_cursor_position(new_pos)

    def get_score_message(self) -> str:
        return self._score_gateway.build_score_message(self._typing_service.score_data)

    def get_score_plain_text(self) -> str:
        return self._score_gateway.build_score_plain_text(
            self._typing_service.score_data
        )

    def copy_score_message(self) -> None:
        self._score_gateway.copy_score_to_clipboard(self._typing_service.score_data)

    def get_score_text_options(self) -> list[dict[str, str]]:
        return self._score_gateway.get_score_text_options()

    def is_score_text_item_enabled(self, key: str) -> bool:
        return self._score_gateway.is_score_text_item_enabled(key)

    def set_score_text_item_enabled(self, key: str, enabled: bool) -> None:
        self._score_gateway.set_score_text_item_enabled(key, enabled)

    def get_score_text_slow_chars_limit(self) -> int:
        return self._score_gateway.slow_chars_limit

    def set_score_text_slow_chars_limit(self, limit: int) -> None:
        self._score_gateway.update_score_text_config(slow_chars_limit=limit)

    def set_slice_index(self, idx: int | None) -> None:
        """设置载文模式的片索引（None = 非分片模式）。"""
        self._slice_index = idx  # 适配器自有字段，用于模式检测和历史记录
        if self._session_context and idx is not None:
            self._session_context.set_slice_index(idx)

    def reset_slice_pass_count(self, idx: int) -> None:
        """代理：重置指定段的达标次数（无尽模式循环回绕时使用）。"""
        if self._session_context:
            self._session_context.reset_slice_pass_count(idx)

    def save_current_slice_metrics(self) -> None:
        """代理：保存当前片的指标到 per-slice 存储。"""
        if self._session_context:
            self._session_context.save_current_slice_metrics()

    def restore_slice_metrics(self, idx: int) -> None:
        """代理：从 per-slice 存储恢复指定片的指标。"""
        if self._session_context:
            self._session_context.restore_slice_metrics(idx)

    def get_slice_metrics(self, idx: int) -> dict | None:
        """代理：获取指定片的指标字典。"""
        if self._session_context:
            return self._session_context.get_slice_metrics(idx)
        return None

    def restore_slice_progress(self, rp: dict) -> None:
        """从保存的进度 dict 恢复分片状态（达标次数 + per-slice 指标 + 成绩快照）。

        Bridge 等调用方禁止直接访问 SessionContext，恢复逻辑统一收敛到本代理方法。
        越界条目静默忽略；数据缺失（None / 空 dict）时安全跳过。
        """
        ctx = self._session_context
        if not ctx:
            return
        # 恢复标量指标（含降击值，metrics 是当前片阈值快照）
        saved_metrics = rp.get("metrics")
        if saved_metrics and isinstance(saved_metrics, dict):
            ctx.apply_metrics_dict(saved_metrics)
        # 恢复达标次数
        saved_counts = rp.get("slice_pass_counts")
        if saved_counts:
            for i, count in enumerate(saved_counts):
                if i < len(ctx._slice_pass_counts):
                    ctx._slice_pass_counts[i] = count
        # 恢复 per-slice 指标（保存端截断到 slice_index，恢复端逐条覆盖 + 默认值填充）
        saved_slice_metrics = rp.get("slice_metrics")
        if saved_slice_metrics:
            for i, m in enumerate(saved_slice_metrics):
                if i < len(ctx._slice_metrics):
                    ctx._slice_metrics[i] = m.copy() if isinstance(m, dict) else m
            ctx.restore_slice_metrics(ctx.slice_index)
        # 恢复成绩快照（用于 get_slice_status / check_slice_result 显示历史成绩）
        saved_slice_stats = rp.get("slice_stats")
        if saved_slice_stats and ctx._slice_stats is not None:
            # 初始化 _slice_stats 到正确大小，用 None 填充，再用保存值覆盖
            while len(ctx._slice_stats) < ctx.slice_total:
                ctx._slice_stats.append(None)
            for i, s in enumerate(saved_slice_stats):
                if i < ctx.slice_total:
                    ctx._slice_stats[i] = s

    def get_last_slice_stats(self) -> dict | None:
        """获取最近一次分片完成时的 score_data 快照。"""
        return self._last_slice_stats

    def get_slice_progress_snapshot(self) -> dict:
        """代理：返回分片会话状态快照（进度序列化用，禁止直读 SessionContext）。

        字段与 SessionContext.slice_progress_state() 一致：slice_text /
        slice_size / slice_total / slice_index / slice_pass_counts /
        slice_stats / slice_metrics / metrics。
        """
        if self._session_context:
            return self._session_context.slice_progress_state()
        return {}

    @property
    def slice_text(self) -> str:
        """代理：当前分片文本（进度键计算用）。"""
        if self._session_context:
            return self._session_context.slice_text
        return ""

    def get_slice_criteria_text(self) -> str:
        """代理：返回当前达标条件文字（含降击后更新）。"""
        if not self._session_context:
            return ""
        metrics = self._session_context.slice_progress_state().get("metrics", {})
        return (
            f"击键≥{metrics.get('key_stroke_min', 0.0):.2f}  "
            f"速度≥{metrics.get('speed_min', 0)}  "
            f"键准≥{metrics.get('accuracy_min', 0)}%  "
            f"达标≥{metrics.get('pass_count_min', 0)}次"
        )

    def build_aggregate_score(self, slice_stats: list[dict], slice_count: int) -> str:
        """计算所有片的聚合成绩，返回 HTML 消息。"""
        return self._score_gateway.build_aggregate_message(slice_stats, slice_count)

    def copy_aggregate_score(self, slice_stats: list[dict], slice_count: int) -> str:
        """计算聚合成绩纯文本并返回（用于剪贴板）。"""
        return self._score_gateway.build_aggregate_plain_text(slice_stats, slice_count)

    # ==========================================
    # 会话状态机代理方法
    # ==========================================

    def setup_network_session(self, text_id: int, source_key: str) -> None:
        """代理：设置网络来源会话。"""
        if self._session_context:
            self._session_context.setup_network_session(text_id, source_key)

    def setup_local_session(self, source_key: str, text_id: int | None = None) -> None:
        """代理：设置本地来源会话。"""
        if self._session_context:
            self._session_context.setup_local_session(source_key, text_id)

    def setup_custom_session(self, source_key: str) -> None:
        """代理：设置自定义文本会话（loadFullText 路径）。"""
        if self._session_context:
            self._session_context.setup_custom_session(source_key)

    def setup_clipboard_session(self) -> None:
        """代理：设置剪贴板会话。"""
        if self._session_context:
            self._session_context.setup_clipboard_session()

    def setup_shuffle_session(self) -> None:
        """代理：设置乱序会话。"""
        if self._session_context:
            self._session_context.setup_shuffle_session()

    def setup_wenlai_session(self) -> None:
        """代理：设置晴发文文本会话。"""
        if self._session_context:
            self._session_context.setup_wenlai_session()

    def setup_local_article_session(self) -> None:
        """代理：设置本地长文会话。"""
        if self._session_context:
            self._session_context.setup_local_article_session()

    def setup_trainer_session(self) -> None:
        """代理：设置练单器会话。"""
        if self._session_context:
            self._session_context.setup_trainer_session()

    def reset_session_context(self) -> None:
        """代理：清理当前会话来源状态。"""
        if self._session_context:
            self._session_context.reset()

    def advance_slice(self) -> None:
        """代理：推进到下一片。"""
        if self._session_context:
            self._session_context.advance_slice()

    def back_slice(self) -> None:
        """代理：回退到上一片。"""
        if self._session_context:
            self._session_context.back_slice()

    def is_slice_mode(self) -> bool:
        """代理：当前是否为分片载文模式。"""
        if self._session_context:
            return self._session_context.source_mode == SourceMode.SLICE
        return False

    @property
    def slice_total(self) -> int:
        """代理：总分片数。"""
        if self._session_context:
            return self._session_context.slice_total
        return 0

    @property
    def slice_index(self) -> int:
        """代理：当前片索引（从1开始）。"""
        if self._session_context:
            return self._session_context.slice_index
        return 0

    def setup_sourced_slice_mode(
        self,
        slice_index: int,
        slice_total: int,
        slice_size: int = 0,
        on_fail_action: str = "none",
        key_stroke_min: float = 0.0,
        speed_min: int = 0,
        accuracy_min: int = 0,
        pass_count_min: int = 1,
        reset_counts: bool = True,
        auto_decrease_enabled: bool = False,
        key_stroke_decrease: float = 0.0,
        speed_decrease: int = 0,
        accuracy_decrease: int = 0,
    ) -> None:
        """代理：设置基于外部来源的分片模式。"""
        self._slice_index = (
            slice_index  # 同步适配器自有字段，用于 _check_typing_complete
        )
        if self._session_context:
            self._session_context.setup_sourced_slice_mode(
                slice_index=slice_index,
                slice_total=slice_total,
                slice_size=slice_size,
                on_fail_action=on_fail_action,
                key_stroke_min=key_stroke_min,
                speed_min=speed_min,
                accuracy_min=accuracy_min,
                pass_count_min=pass_count_min,
                reset_counts=reset_counts,
                auto_decrease_enabled=auto_decrease_enabled,
                key_stroke_decrease=key_stroke_decrease,
                speed_decrease=speed_decrease,
                accuracy_decrease=accuracy_decrease,
            )

    def setup_slice_mode(
        self,
        text: str,
        slice_size: int,
        start_slice: int,
        key_stroke_min: float,
        speed_min: int,
        accuracy_min: int,
        pass_count_min: int,
        on_fail_action: str,
        auto_decrease_enabled: bool = False,
        key_stroke_decrease: float = 0.0,
        speed_decrease: int = 0,
        accuracy_decrease: int = 0,
    ) -> int:
        """代理：初始化分片载文模式。返回总片数。"""
        if self._session_context:
            total = self._session_context.setup_slice_mode(
                text=text,
                slice_size=slice_size,
                start_slice=start_slice,
                key_stroke_min=key_stroke_min,
                speed_min=speed_min,
                accuracy_min=accuracy_min,
                pass_count_min=pass_count_min,
                on_fail_action=on_fail_action,
                auto_decrease_enabled=auto_decrease_enabled,
                key_stroke_decrease=key_stroke_decrease,
                speed_decrease=speed_decrease,
                accuracy_decrease=accuracy_decrease,
            )
            self._slice_index = self._session_context.slice_index  # 同步适配器字段
            return total
        return 0

    def get_current_slice_text(self) -> str:
        """代理：返回当前片文本。"""
        if self._session_context:
            return self._session_context.get_current_slice_text()
        return ""

    def get_shuffled_slice_text(self) -> str:
        """代理：返回乱序后的当前片文本。"""
        if self._session_context:
            return self._session_context.get_shuffled_slice_text()
        return ""

    def set_current_slice_content(self, content: str) -> None:
        """缓存当前段文本内容（所有分片模式统一入口）。"""
        if self._session_context:
            self._session_context.current_slice_content = content

    def set_session_slice_size(self, slice_size: int) -> None:
        """设置分片大小（local_article 导航时使用）。"""
        if self._session_context:
            self._session_context._slice_size = slice_size

    def collect_slice_result(self, stats: dict | None) -> None:
        """代理：收集当前片的 SessionStat 快照。"""
        if self._session_context:
            self._session_context.collect_slice_result(stats)

    def is_last_slice(self) -> bool:
        """代理：当前片是否为最后一片。"""
        if self._session_context:
            return self._session_context.is_last_slice()
        return False

    def should_retype(self) -> bool:
        """代理：检查当前片成绩是否触发重打条件。"""
        if self._session_context:
            return self._session_context.should_retype()
        return False

    def check_slice_result(self) -> str:
        """代理：检查当前片结果（fail/pass/advance）。"""
        if self._session_context:
            return self._session_context.check_slice_result()
        return "fail"

    @property
    def on_fail_action(self) -> str:
        """代理：未达标时的处理动作。"""
        if self._session_context:
            return self._session_context.on_fail_action
        return "retype"

    @property
    def auto_decrease_enabled(self) -> bool:
        if self._session_context:
            return self._session_context.auto_decrease_enabled
        return False

    @property
    def key_stroke_decrease(self) -> float:
        if self._session_context:
            return self._session_context.key_stroke_decrease
        return 0.0

    @property
    def speed_decrease(self) -> int:
        if self._session_context:
            return self._session_context.speed_decrease
        return 0

    @property
    def accuracy_decrease(self) -> int:
        if self._session_context:
            return self._session_context.accuracy_decrease
        return 0

    def decrease_metrics_on_fail(self) -> None:
        if self._session_context:
            self._session_context.decrease_metrics_on_fail()

    def get_slice_status(self) -> str:
        """代理：返回当前片进度摘要。"""
        if self._session_context:
            return self._session_context.get_slice_status()
        return ""

    def get_slice_pass_count(self) -> int:
        """代理：返回当前片累计达标次数。"""
        if self._session_context:
            return self._session_context.get_slice_pass_count()
        return 0

    def get_aggregate_data(self) -> tuple[list[dict], int] | None:
        """代理：返回聚合成绩所需数据。"""
        if self._session_context:
            return self._session_context.get_aggregate_data()
        return None

    def exit_slice_mode(self) -> None:
        """代理：退出载文模式并清理状态。"""
        self.set_slice_index(None)
        if self._session_context:
            self._session_context.exit_slice_mode()
