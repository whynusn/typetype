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

import copy
from typing import Any

from PySide6.QtCore import QObject, QThreadPool, QTimer, Signal, Slot
from PySide6.QtGui import QColor, QTextCharFormat, QTextCursor, QTextDocument
from PySide6.QtQuick import QQuickTextDocument

from ...application.gateways.score_gateway import ScoreGateway
from ...application.session_context import SourceMode, TypingSessionContext
from ...config.runtime_config import RuntimeConfig
from ...domain.metrics import MetricContext, PeakValues, build_slice_stats
from ...domain.services.typing_service import TypingService
from ...utils.safe_numbers import (
    MAX_QT_INT,
    clamp_integral,
    clamp_metric,
    clean_bounded_text,
    finite_float,
    clean_cursor_position,
    clean_text_id,
    is_valid_identity_text,
)
from ...utils.slice_snapshot import clean_pending_slice_params, sanitize_slice_stats
from ...utils.text_normalize import normalize_text, shuffle_text_clusters

_MAX_SOURCE_KEY_CHARS = 4096
_MAX_TITLE_CHARS = 4096

# ADR-806：上栏字符状态配色单点。此前正确字 gray 底、错字 red 底，
# 两主题共用：与主题文字色（浅 #1b1b1b / 深 #ffffff）的对比度
# 浅色 4.36/4.31、深色 3.95/4.00，均低于 WCAG AA 正文 4.5；
# 两底色相对亮度差仅 0.0033，对/错只靠色相区分，红绿色觉异常
# 下红底近灰、与正确字难分。现按主题分开取色：错字底色与下划线
# 色取 RinUI 主题 systemCriticalBackgroundColor / systemCriticalColor
# 令牌值（light.qml / dark.qml），正确字保留中性灰语义（已打完），
# 错字另加下划线作非颜色线索（拼写检查惯例，不改变字宽不重排）。
# 文字对比度：浅 12.2/14.6、深 10.9/13.4；下划线对错字底色
# 浅 6.09（ADR-809 令牌加深后）、深 6.61。由 tests/test_adr806 锁死下限。
_CHAR_STATE_COLORS = {
    False: ("#d9d9d9", "#fde7e9", "#a72518"),  # ADR-809 随 systemCriticalColor 加深
    True: ("#3d3d3d", "#442726", "#ff99a4"),
}


def char_state_formats(
    dark: bool,
) -> tuple[QTextCharFormat, QTextCharFormat]:
    """按主题构造（正确字， 错字）字符格式。dark 只认严格 True。"""
    correct_bg, error_bg, underline = _CHAR_STATE_COLORS[dark is True]
    correct_fmt = QTextCharFormat()
    correct_fmt.setBackground(QColor(correct_bg))
    correct_fmt.setFontUnderline(False)
    error_fmt = QTextCharFormat()
    error_fmt.setBackground(QColor(error_bg))
    error_fmt.setFontUnderline(True)
    error_fmt.setUnderlineStyle(QTextCharFormat.UnderlineStyle.SingleUnderline)
    error_fmt.setUnderlineColor(QColor(underline))
    return correct_fmt, error_fmt


def _clamp_or_none(value: Any, low: int = 0, high: int = MAX_QT_INT) -> int | None:
    """整数量清洗：非法类型回 None（与钳到边界区分），巨数钳界。"""
    result = clamp_integral(value, low, high, low - 1)
    return None if result == low - 1 else result


def _valid_source_key(value: Any, *, allow_empty: bool = False) -> bool:
    if allow_empty and value == "":
        return True
    return is_valid_identity_text(value, _MAX_SOURCE_KEY_CHARS)


def _deep_copy(value: Any) -> Any:
    """返回值深拷贝断别名；不可拷贝对象原样返回不裸崩。"""
    try:
        return copy.deepcopy(value)
    except Exception:
        return value


def _clean_criteria(
    *,
    on_fail_action: Any,
    key_stroke_min: Any,
    speed_min: Any,
    accuracy_min: Any,
    pass_count_min: Any,
    auto_decrease_enabled: Any,
    key_stroke_decrease: Any,
    speed_decrease: Any,
    accuracy_decrease: Any,
    default_on_fail: str,
) -> dict[str, Any]:
    """达标指标清洗单点：clean_pending_slice_params（ADR-722）。"""
    return clean_pending_slice_params(
        {
            "on_fail_action": on_fail_action,
            "key_stroke_min": key_stroke_min,
            "speed_min": speed_min,
            "accuracy_min": accuracy_min,
            "pass_count_min": pass_count_min,
            "auto_decrease_enabled": auto_decrease_enabled,
            "key_stroke_decrease": key_stroke_decrease,
            "speed_decrease": speed_decrease,
            "accuracy_decrease": accuracy_decrease,
        },
        base={"on_fail_action": default_on_fail},
    )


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
        # time_interval 毒化不崩：有限正数钳 [0.001, 60]，非法回默认
        interval = finite_float(time_interval, 0.15)
        self.timeInterval = min(max(interval, 0.001), 60.0) if interval > 0 else 0.15

        # Qt 相关
        self._rich_doc = None
        self._cursor = None
        # ADR-806：当前主题深浅（QML 经 setDarkMode 同步）与已着色
        # 位置登记（pos -> is_error），主题切换时按登记重着色，
        # 不靠从文档反推对错。载文清格式时一并清空。
        self._dark_mode = False
        self._colored: dict[int, bool] = {}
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

    def _match_color_format(self) -> None:
        self._no_fmt.setBackground(QColor("transparent"))
        self._no_fmt.setFontUnderline(False)
        self._correct_fmt, self._error_fmt = char_state_formats(self._dark_mode)

    @Slot(bool)
    def setDarkMode(self, dark: bool) -> None:
        """同步当前主题深浅并重着色已打字符（ADR-806）。

        只认严格 bool（与 ADR-803 reduced_motion 同口径），等值
        不重复重着色；无文档/无已着色字符时只更新格式供后续着色。
        """
        if not isinstance(dark, bool) or dark == self._dark_mode:
            return
        self._dark_mode = dark
        self._match_color_format()
        if not self._cursor or not self._colored:
            return
        self._cursor.beginEditBlock()
        try:
            for pos, is_error in self._colored.items():
                self._color_char_at(
                    pos, self._error_fmt if is_error else self._correct_fmt
                )
        finally:
            self._cursor.endEditBlock()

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
        # ADR-687：按已打文本镜像尾部的实际字宽换算——旧实现拿
        # plain_doc 当代理，已打星平面字（UTF-16 两单位）退格时
        # 按原文 BMP 字数满两单位，连带多删一个已打对的字。
        text_before_cursor = self._typing_service.state.typed_text
        if not isinstance(text_before_cursor, str) or not text_before_cursor:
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
        self._colored.clear()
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
        if callable(sync):
            sync()
        self._emit_typing_signals()

    @property
    def chord_mode_enabled(self) -> bool:
        """当前是否开启和弦模式（实时读取配置，未注入配置时视为关闭）。"""
        if self._runtime_config is None:
            return False
        try:
            return self._runtime_config.typing.chord_mode_enabled is True
        except Exception:
            return False

    def _is_started(self) -> bool:
        try:
            return self._typing_service.state.is_started is True
        except Exception:
            return False

    def _emit_typing_signals(self) -> None:
        self._typing_service.update_peaks()
        self.charNumChanged.emit()
        self.codeLengthChanged.emit()
        self.typeSpeedChanged.emit()
        self.keyStrokeChanged.emit()
        self.keyAccuracyChanged.emit()

    def _set_paused(self, paused: bool) -> None:
        if not isinstance(paused, bool):
            return
        if self._is_paused != paused:
            self._is_paused = paused
            self.pauseChanged.emit()

    def _check_typing_complete(self) -> bool:
        total_chars = clamp_integral(
            self._typing_service.state.total_chars, 0, MAX_QT_INT, 0
        )
        char_count = clamp_integral(
            self._typing_service.state.score_data.char_count, 0, MAX_QT_INT, 0
        )
        if total_chars > 0 and char_count >= total_chars and self._is_started():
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
            if changed is True:
                self.readOnlyChanged.emit()
            # 捕获慢字和峰值（必须在 flush_char_stats 之前，否则 _dirty 被清空）
            ts = self._typing_service
            ts.update_peaks()
            ts.snapshot_peaks()
            ts.capture_slow_chars()

            self._typing_service.flush_char_stats()

            # 分片模式：在任何清理之前捕获 score_data 快照
            slice_index = _clamp_or_none(self._slice_index)
            if slice_index is not None:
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
            raw_record = self._typing_service.get_history_record()
            record = _deep_copy(raw_record) if isinstance(raw_record, dict) else {}
            if slice_index is not None:
                record["slice_index"] = slice_index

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
        if changed is True:
            self.readOnlyChanged.emit()

    def shuffle_and_prepare(self) -> tuple[str, str] | None:
        """乱序当前文本并准备加载。

        Returns:
            (shuffled_text, title) 元组，或 None（无文本时）。
        """
        text = self._typing_service.plain_doc
        if not isinstance(text, str) or not text:
            return None

        # ADR-689：簇级乱序单点（旧 list(text) 码点乱序拆簇）
        shuffled = shuffle_text_clusters(text)
        title = clean_bounded_text(self._typing_service.text_title, _MAX_TITLE_CHARS)

        self.prepare_for_text_load()
        return shuffled, title

    # 对外公开的 Slot 方法

    def handlePressed(self) -> None:
        if self._is_started():
            # 暂停态下用户直接打字：重启计时器，清除暂停标记（无需 Enter 解冻）
            if self._is_paused is True and not self._second_timer.isActive():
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
        if self._is_started():
            self._typing_service.accumulate_backspace()
            # 和弦模式：退格作为一次独立逻辑击键（普通模式已由 handlePressed
            # 计入，和弦模式下 handlePressed 被抑制，故在此补计一次）。
            if self.chord_mode_enabled:
                self._typing_service.accumulate_logical_key()
            self.keyStrokeChanged.emit()
            self.keyAccuracyChanged.emit()

    def handleCorrection(self) -> None:
        if self._is_started():
            self._typing_service.accumulate_correction()
            self.keyStrokeChanged.emit()
            self.keyAccuracyChanged.emit()

    def recordPunctKey(self, key_code: int) -> None:
        # 键码只认 [0, MAX_QT_INT] 整数（evdev/macOS 偏移键码
        # 与 Qt 键码同域）；容器/假 bool/巨数不派发不冒充他键。
        cleaned = _clamp_or_none(key_code)
        if cleaned is None or cleaned != key_code:
            if not (
                isinstance(key_code, float)
                and key_code.is_integer()
                and cleaned is not None
            ):
                return
        if self._is_started():
            self._typing_service.record_punct_key(cleaned)

    def handleCommittedText(self, s: str, grow_length: int) -> None:
        # ADR-715：上屏直达面形状收口——非 str 文本/非整数增量
        # 直接忽略（normalize 对 None 裸崩、增量比较对容器裸崩）；
        # 增量饱和到 Qt int 界，防 abs 巨数空转。
        if not isinstance(s, str):
            return
        if isinstance(grow_length, bool) or not isinstance(grow_length, int):
            if isinstance(grow_length, float) and grow_length.is_integer():
                grow_length = int(grow_length)
            else:
                return
        grow_length = max(-MAX_QT_INT, min(MAX_QT_INT, grow_length))
        # 评分完成后的异步窗口内 UpperPane 可能已被清空，此时残留的 IME
        # 回流或 onTextChanged 会产生越界 setPosition。read_only 已在
        # _check_typing_complete 中优先设置，直接拒绝即可。
        if self._typing_service.state.is_read_only is True:
            return

        # 特殊平台（Wayland/macOS）：handlePressed 不在 onTextChanged 中调用，
        # 需要在此处处理暂停恢复——重启计时器，让当前字符被正常计入。
        if self._is_paused is True and self._is_started():
            if not self._second_timer.isActive():
                self._second_timer.start()
            self._set_paused(False)
        # ADR-657：上屏文本统一 NFC 再比对。载文侧已 NFC；个别输入法/
        # 粘贴上屏可能带 NFD（e + 组合符），不规范化会把视觉相同的字
        # 判错。规范化改变码点数时，增量按规范化后段长计（grow_length
        # 是下 pane 的 UTF-16 增量，与规范化后的计分口径不再对应）。
        normalized = normalize_text(s)
        if normalized != s and grow_length > 0:
            codepoint_grow_length = len(normalized)
        else:
            codepoint_grow_length = self._codepoint_delta_from_utf16_delta(
                s, grow_length
            )
        scored_before = clamp_integral(
            self._typing_service.score_data.char_count, 0, MAX_QT_INT, 0
        )
        char_updates, is_completed = self._typing_service.handle_committed_text(
            normalized, codepoint_grow_length
        )
        scored_delta = (
            clamp_integral(self._typing_service.score_data.char_count, 0, MAX_QT_INT, 0)
            - scored_before
        )

        # 和弦模式：按本次实际提交的字符数计逻辑击键（和弦内多余物理按键
        # 不重复累加）；删除/退格路径由 handleBackspace 单独计一次，避免
        # 重复计数。计码点数而非 UTF-16 长度，与 char_count 口径一致。
        # ADR-687：逻辑击键按钳制后的计分增量计，超打不灌水。
        if self.chord_mode_enabled and scored_delta > 0:
            self._typing_service.accumulate_logical_key(scored_delta)

        if self._cursor and char_updates:
            self._cursor.beginEditBlock()
            try:
                if codepoint_grow_length > 0:
                    # 新增字符：着色并登记（ADR-806 主题切换重着色）
                    for pos, char, is_error in char_updates:
                        if char:
                            self._colored[pos] = is_error is True
                            self._color_char_at(
                                pos,
                                self._correct_fmt if not is_error else self._error_fmt,
                            )
                else:
                    # 删除/替换：着色并同步登记
                    for pos, char, is_error in char_updates:
                        if char:
                            self._colored[pos] = is_error is True
                            self._color_char_at(
                                pos,
                                self._correct_fmt if not is_error else self._error_fmt,
                            )
                        else:
                            self._colored.pop(pos, None)
                            self._color_char_at(pos, self._no_fmt)
            finally:
                self._cursor.endEditBlock()

        self._emit_typing_signals()

        if is_completed:
            self._check_typing_complete()

    @Slot(QQuickTextDocument)
    @Slot(QQuickTextDocument, str)
    def handleLoadedText(self, quick_doc: QQuickTextDocument, text: str = "") -> None:
        # 非 str 文本/非文档对象不派发不写状态（ADR-722）：
        # 先全量校验再写 _rich_doc/_cursor。
        if not isinstance(text, str):
            return
        text_document = getattr(quick_doc, "textDocument", None)
        if not callable(text_document):
            return
        try:
            doc = text_document()
        except Exception:
            return
        if not isinstance(doc, QTextDocument):
            return
        plain_doc = doc.toPlainText()
        if not isinstance(plain_doc, str):
            return
        self._rich_doc = doc
        # 清除上一轮打字留下的着色格式，不改文本内容
        self._clear_formatting()
        self._cursor = QTextCursor(self._rich_doc)
        # 停止计时器（F3 重打等路径直接调用 handleLoadedText，不经过 prepare_for_text_load）
        self._second_timer.stop()
        # 先 set_total_chars（归零 char_count），再 set_plain_doc（设置文本）
        # 避免 set_plain_doc 触发 onTextChanged 时 char_count 仍为旧值导致负位置
        self._typing_service.set_total_chars(len(plain_doc))
        self._typing_service.set_plain_doc(plain_doc)
        self._typing_service.clear()
        self._typing_service.stop()
        self._set_paused(False)
        self._emit_typing_signals()
        changed = self._typing_service.set_read_only(False)
        if changed is True:
            self.readOnlyChanged.emit()

    def handleLoadFailed(self) -> None:
        """Leave the loading state without turning an error message into text."""
        self._cursor = None
        self._colored.clear()
        changed = self._typing_service.set_read_only(False)
        if changed is True:
            self.readOnlyChanged.emit()

    def setTextTitle(self, title: str) -> None:
        """设置当前文本标题（用于上传）。非 str 不派发保留原标题。"""
        if isinstance(title, str):
            self._typing_service.set_text_title(
                clean_bounded_text(title, _MAX_TITLE_CHARS)
            )

    def setTextId(self, text_id: int | None) -> None:
        """设置当前文本ID（用于成绩提交）。"""
        cleaned = clean_text_id(text_id) or None
        self._typing_service.set_text_id(cleaned)
        if self._session_context:
            self._session_context.set_text_id(cleaned)

    def handleStartStatus(self, status: bool) -> None:
        # ADR-715：只认真 bool——"false" 字符串为真会误启动计时。
        if not isinstance(status, bool):
            return
        if self._is_started() != status:
            if status:
                was_paused = self._is_paused is True
                self._set_paused(False)
                # 从暂停恢复时不应清空已有成绩；只有全新开始才归零
                if not was_paused:
                    self._typing_service.clear()
                self._typing_service.start()
                self._second_timer.start()
                if self._session_context:
                    self._session_context.start_typing()
            else:
                self._second_timer.stop()
                self._typing_service.stop()
                # 不清除 is_paused：保留暂停状态以便 QML 检测恢复路径
                self._typing_service.clear()
        elif not status:
            # is_started 已为 False 时再次调用（如清空输入区）：保留 is_paused
            self._typing_service.clear()
        changed = self._typing_service.set_read_only(False)
        if changed is True:
            self.readOnlyChanged.emit()

    @property
    def text_read_only(self) -> bool:
        return self._typing_service.state.is_read_only is True

    @property
    def score_data(self):
        # 深拷贝断别名（ADR-722）：外部改返回对象不驻留服务内
        return _deep_copy(self._typing_service.score_data)

    @property
    def cursor_position(self) -> int:
        return clean_cursor_position(self._typing_service.state.cursor_position)

    @property
    def is_started(self) -> bool:
        return self._is_started()

    @property
    def is_paused(self) -> bool:
        return self._is_paused is True

    @property
    def total_time(self) -> float:
        return clamp_metric(self._typing_service.total_time)

    @property
    def type_speed(self) -> float:
        return clamp_metric(self._typing_service.type_speed)

    @property
    def key_stroke(self) -> float:
        return clamp_metric(self._typing_service.key_stroke)

    @property
    def code_length(self) -> float:
        return clamp_metric(self._typing_service.code_length)

    @property
    def wrong_num(self) -> int:
        return clamp_integral(self._typing_service.wrong_num, 0, MAX_QT_INT, 0)

    @property
    def backspace_count(self) -> int:
        return clamp_integral(self._typing_service.backspace_count, 0, MAX_QT_INT, 0)

    @property
    def correction_count(self) -> int:
        return clamp_integral(self._typing_service.correction_count, 0, MAX_QT_INT, 0)

    @property
    def key_accuracy(self) -> float:
        return clamp_metric(self._typing_service.key_accuracy)

    @property
    def char_num(self) -> str:
        value = self._typing_service.char_num
        return value if isinstance(value, str) else ""

    @property
    def typing_progress(self) -> float:
        return clamp_metric(self._typing_service.typing_progress)

    @property
    def text_title(self) -> str:
        return clean_bounded_text(self._typing_service.text_title, _MAX_TITLE_CHARS)

    @property
    def plain_doc(self) -> str:
        value = self._typing_service.plain_doc
        return value if isinstance(value, str) else ""

    def pauseTyping(self) -> bool:
        """暂停当前跟打：保留成绩，停止计时，但不锁定输入区（可被输入打断）。

        与完成态（read_only=True）不同，暂停态下输入区仍可编辑，
        用户直接打字即可恢复计时，无需先按 Enter 解冻。
        """
        if self._is_paused is True:
            return False
        if not self._is_started():
            return False
        total_chars = clamp_integral(
            self._typing_service.state.total_chars, 0, MAX_QT_INT, 0
        )
        char_count = clamp_integral(
            self._typing_service.score_data.char_count, 0, MAX_QT_INT, 0
        )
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
        if self._is_paused is not True:
            return False
        total_chars = clamp_integral(
            self._typing_service.state.total_chars, 0, MAX_QT_INT, 0
        )
        char_count = clamp_integral(
            self._typing_service.score_data.char_count, 0, MAX_QT_INT, 0
        )
        if total_chars <= 0 or char_count >= total_chars:
            self._set_paused(False)
            return False

        self._typing_service.start()
        self._second_timer.start()
        self._set_paused(False)
        return True

    def toggleTypingPause(self) -> bool:
        if self._is_paused is True:
            return self.resumeTyping()
        return self.pauseTyping()

    def setCursorPosition(self, new_pos: int):
        self._typing_service.set_cursor_position(clean_cursor_position(new_pos))

    def get_score_message(self) -> str:
        result = self._score_gateway.build_score_message(
            self._typing_service.score_data
        )
        return result if isinstance(result, str) else ""

    def get_score_plain_text(self) -> str:
        result = self._score_gateway.build_score_plain_text(
            self._typing_service.score_data
        )
        return result if isinstance(result, str) else ""

    def copy_score_message(self) -> None:
        self._score_gateway.copy_score_to_clipboard(self._typing_service.score_data)

    def get_score_text_options(self) -> list[dict[str, str]]:
        # 清洗拷贝断别名：非 list 回空，条目只留 str key/label
        options = self._score_gateway.get_score_text_options()
        if not isinstance(options, (list, tuple)):
            return []
        result: list[dict[str, str]] = []
        for item in options[:1000]:
            if not isinstance(item, dict):
                continue
            key = item.get("key")
            label = item.get("label")
            if isinstance(key, str) and isinstance(label, str):
                result.append(
                    {
                        "key": clean_bounded_text(key, 512),
                        "label": clean_bounded_text(label, 512),
                    }
                )
        return result

    def is_score_text_item_enabled(self, key: str) -> bool:
        if not is_valid_identity_text(key, 512):
            return False
        return self._score_gateway.is_score_text_item_enabled(key) is True

    def set_score_text_item_enabled(self, key: str, enabled: bool) -> None:
        if not is_valid_identity_text(key, 512) or not isinstance(enabled, bool):
            return
        self._score_gateway.set_score_text_item_enabled(key, enabled)

    def get_score_text_slow_chars_limit(self) -> int:
        return clamp_integral(self._score_gateway.slow_chars_limit, 1, 10, 10)

    def set_score_text_slow_chars_limit(self, limit: int) -> None:
        cleaned = _clamp_or_none(limit, 1, 10)
        if cleaned is not None:
            self._score_gateway.update_score_text_config(slow_chars_limit=cleaned)

    def set_slice_index(self, idx: int | None) -> None:
        """设置载文模式的片索引（None = 非分片模式）。

        先清洗再写自有字段/派发（ADR-722）：非法类型保留原值
        不派发，巨数钳 Qt 界，0 合法（无当前片）。
        """
        if idx is None:
            self._slice_index = None
            return
        cleaned = _clamp_or_none(idx)
        if cleaned is None:
            return
        self._slice_index = cleaned
        if self._session_context:
            self._session_context.set_slice_index(cleaned)

    def reset_slice_pass_count(self, idx: int) -> None:
        """代理：重置指定段的达标次数（无尽模式循环回绕时使用）。"""
        cleaned = _clamp_or_none(idx)
        if self._session_context and cleaned is not None:
            self._session_context.reset_slice_pass_count(cleaned)

    def save_current_slice_metrics(self) -> None:
        """代理：保存当前片的指标到 per-slice 存储。"""
        if self._session_context:
            self._session_context.save_current_slice_metrics()

    def restore_slice_metrics(self, idx: int) -> None:
        """代理：从 per-slice 存储恢复指定片的指标。"""
        cleaned = _clamp_or_none(idx)
        if self._session_context and cleaned is not None:
            self._session_context.restore_slice_metrics(cleaned)

    def get_slice_metrics(self, idx: int) -> dict | None:
        """代理：获取指定片的指标字典（拷贝断别名）。"""
        cleaned = _clamp_or_none(idx)
        if self._session_context and cleaned is not None:
            result = self._session_context.get_slice_metrics(cleaned)
            return _deep_copy(result) if isinstance(result, dict) else None
        return None

    def restore_slice_progress(self, rp: dict) -> None:
        """从保存的进度 dict 恢复分片状态（达标次数 + per-slice 指标 + 成绩快照）。

        Bridge 等调用方禁止直接访问 SessionContext；恢复与值域
        清洗统一收敛到 SessionContext.restore_progress（ADR-698），
        本方法只做代理。越界条目静默忽略；数据缺失时安全跳过。
        """
        if self._session_context and isinstance(rp, dict):
            self._session_context.restore_progress(rp)

    def get_last_slice_stats(self) -> dict | None:
        """获取最近一次分片完成时的 score_data 快照（深拷贝断别名）。"""
        if not isinstance(self._last_slice_stats, dict):
            return None
        return _deep_copy(self._last_slice_stats)

    def get_slice_progress_snapshot(self) -> dict:
        """代理：返回分片会话状态快照（进度序列化用，禁止直读 SessionContext）。

        字段与 SessionContext.slice_progress_state() 一致：slice_text /
        slice_size / slice_total / slice_index / slice_pass_counts /
        slice_stats / slice_metrics / metrics。
        """
        if self._session_context:
            state = self._session_context.slice_progress_state()
            return _deep_copy(state) if isinstance(state, dict) else {}
        return {}

    @property
    def slice_text(self) -> str:
        """代理：当前分片文本（进度键计算用）。"""
        if self._session_context:
            value = self._session_context.slice_text
            return value if isinstance(value, str) else ""
        return ""

    def get_slice_criteria_text(self) -> str:
        """代理：返回当前达标条件文字（含降击后更新）。"""
        if not self._session_context:
            return ""
        state = self._session_context.slice_progress_state()
        raw_metrics = state.get("metrics", {}) if isinstance(state, dict) else {}
        # metrics 毒化读时清洗，不格式化裸崩（ADR-722）
        metrics = clean_pending_slice_params(raw_metrics)
        return (
            f"击键≥{metrics['key_stroke_min']:.2f}  "
            f"速度≥{metrics['speed_min']}  "
            f"键准≥{metrics['accuracy_min']}%  "
            f"达标≥{metrics['pass_count_min']}次"
        )

    def build_aggregate_score(self, slice_stats: list[dict], slice_count: int) -> str:
        """计算所有片的聚合成绩，返回 HTML 消息。"""
        if not isinstance(slice_stats, (list, tuple)):
            return ""
        count = _clamp_or_none(slice_count)
        result = self._score_gateway.build_aggregate_message(
            list(slice_stats), count if count is not None else len(slice_stats)
        )
        return result if isinstance(result, str) else ""

    def copy_aggregate_score(self, slice_stats: list[dict], slice_count: int) -> str:
        """计算聚合成绩纯文本并返回（用于剪贴板）。"""
        if not isinstance(slice_stats, (list, tuple)):
            return ""
        count = _clamp_or_none(slice_count)
        result = self._score_gateway.build_aggregate_plain_text(
            list(slice_stats), count if count is not None else len(slice_stats)
        )
        return result if isinstance(result, str) else ""

    # ==========================================
    # 会话状态机代理方法
    # ==========================================

    def setup_network_session(self, text_id: int, source_key: str) -> None:
        """代理：设置网络来源会话。

        text_id 身份清洗、source_key 身份校验在派发之前
        （ADR-722）：非法不写会话状态。source_key 空串合法
        （无来源键的网络文本）。
        """
        cleaned_id = clean_text_id(text_id)
        if not cleaned_id or not _valid_source_key(source_key, allow_empty=True):
            return
        if self._session_context:
            self._session_context.setup_network_session(cleaned_id, source_key)

    def setup_local_session(self, source_key: str, text_id: int | None = None) -> None:
        """代理：设置本地来源会话。source_key 身份非法不派发。"""
        if not _valid_source_key(source_key):
            return
        if self._session_context:
            self._session_context.setup_local_session(
                source_key, clean_text_id(text_id) or None
            )

    def setup_custom_session(self, source_key: str) -> None:
        """代理：设置自定义文本会话（loadFullText 路径）。"""
        if not _valid_source_key(source_key):
            return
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
        """代理：总分片数（毒化读时钳界回 0）。"""
        if self._session_context:
            return clamp_integral(self._session_context.slice_total, 0, MAX_QT_INT, 0)
        return 0

    @property
    def slice_index(self) -> int:
        """代理：当前片索引（从1开始，毒化读时钳界回 0）。"""
        if self._session_context:
            return clamp_integral(self._session_context.slice_index, 0, MAX_QT_INT, 0)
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
        """代理：设置基于外部来源的分片模式。

        先全量清洗再写自有字段/派发 session（ADR-722）：
        index/total/size 只认整数钳 Qt 界（非法整动作拒绝，
        不先写后崩），criteria 走 pending 清洗单点（非法
        on_fail 回本方法默认 none），bool 只认真 bool。
        """
        index = _clamp_or_none(slice_index)
        total = _clamp_or_none(slice_total)
        size = _clamp_or_none(slice_size)
        if index is None or total is None or size is None:
            return
        criteria = _clean_criteria(
            on_fail_action=on_fail_action,
            key_stroke_min=key_stroke_min,
            speed_min=speed_min,
            accuracy_min=accuracy_min,
            pass_count_min=pass_count_min,
            auto_decrease_enabled=auto_decrease_enabled,
            key_stroke_decrease=key_stroke_decrease,
            speed_decrease=speed_decrease,
            accuracy_decrease=accuracy_decrease,
            default_on_fail="none",
        )
        self._slice_index = index
        if self._session_context:
            self._session_context.setup_sourced_slice_mode(
                slice_index=index,
                slice_total=total,
                slice_size=size,
                on_fail_action=criteria["on_fail_action"],
                key_stroke_min=criteria["key_stroke_min"],
                speed_min=criteria["speed_min"],
                accuracy_min=criteria["accuracy_min"],
                pass_count_min=criteria["pass_count_min"],
                reset_counts=reset_counts is True,
                auto_decrease_enabled=criteria["auto_decrease_enabled"],
                key_stroke_decrease=criteria["key_stroke_decrease"],
                speed_decrease=criteria["speed_decrease"],
                accuracy_decrease=criteria["accuracy_decrease"],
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
        """代理：初始化分片载文模式。返回总片数。

        text 只认 str、slice_size 正整数钳界、start_slice
        钳 [1, MAX_QT_INT]、criteria 走清洗单点，全部校验
        在派发 session 之前（ADR-722）；非法回 0 不写状态。
        """
        if not isinstance(text, str) or not text:
            return 0
        size = _clamp_or_none(slice_size)
        if size is None or size <= 0:
            return 0
        start = _clamp_or_none(start_slice, 1, MAX_QT_INT)
        if start is None:
            return 0
        criteria = _clean_criteria(
            on_fail_action=on_fail_action,
            key_stroke_min=key_stroke_min,
            speed_min=speed_min,
            accuracy_min=accuracy_min,
            pass_count_min=pass_count_min,
            auto_decrease_enabled=auto_decrease_enabled,
            key_stroke_decrease=key_stroke_decrease,
            speed_decrease=speed_decrease,
            accuracy_decrease=accuracy_decrease,
            default_on_fail="retype",
        )
        if self._session_context:
            total = self._session_context.setup_slice_mode(
                text=text,
                slice_size=size,
                start_slice=start,
                key_stroke_min=criteria["key_stroke_min"],
                speed_min=criteria["speed_min"],
                accuracy_min=criteria["accuracy_min"],
                pass_count_min=criteria["pass_count_min"],
                on_fail_action=criteria["on_fail_action"],
                auto_decrease_enabled=criteria["auto_decrease_enabled"],
                key_stroke_decrease=criteria["key_stroke_decrease"],
                speed_decrease=criteria["speed_decrease"],
                accuracy_decrease=criteria["accuracy_decrease"],
            )
            cleaned_total = clamp_integral(total, 0, MAX_QT_INT, 0)
            if cleaned_total > 0:
                self._slice_index = clamp_integral(
                    self._session_context.slice_index, 0, MAX_QT_INT, start
                )
            return cleaned_total
        return 0

    def get_current_slice_text(self) -> str:
        """代理：返回当前片文本。"""
        if self._session_context:
            value = self._session_context.get_current_slice_text()
            return value if isinstance(value, str) else ""
        return ""

    def get_shuffled_slice_text(self) -> str:
        """代理：返回乱序后的当前片文本。"""
        if self._session_context:
            value = self._session_context.get_shuffled_slice_text()
            return value if isinstance(value, str) else ""
        return ""

    def set_current_slice_content(self, content: str) -> None:
        """缓存当前段文本内容（所有分片模式统一入口）。

        SessionContext 有公开 current_slice_content setter
        （内含 prepare_typing_text），清洗后走公开入口；
        非 str 不写保留原内容（ADR-722）。
        """
        if self._session_context and isinstance(content, str):
            self._session_context.current_slice_content = content

    def set_session_slice_size(self, slice_size: int) -> None:
        """设置分片大小（local_article 导航时使用）。

        SessionContext 无公开 slice_size setter：本层清洗
        （整数钳 Qt 界、非法保留原值）后写私有字段。
        """
        cleaned = _clamp_or_none(slice_size)
        if self._session_context and cleaned is not None:
            self._session_context._slice_size = cleaned

    def collect_slice_result(self, stats: dict | None) -> None:
        """代理：收集当前片的 SessionStat 快照。

        非 dict 不驻留不派发；dict 经 sanitize_slice_stats
        清洗补全后派发，与入参断别名（ADR-722）。
        """
        if self._session_context and isinstance(stats, dict):
            cleaned = sanitize_slice_stats(stats)
            if cleaned is not None:
                self._session_context.collect_slice_result(cleaned)

    def is_last_slice(self) -> bool:
        """代理：当前片是否为最后一片。"""
        if self._session_context:
            return self._session_context.is_last_slice() is True
        return False

    def should_retype(self) -> bool:
        """代理：检查当前片成绩是否触发重打条件。"""
        if self._session_context:
            return self._session_context.should_retype() is True
        return False

    def check_slice_result(self) -> str:
        """代理：检查当前片结果（fail/pass/advance）。"""
        if self._session_context:
            result = self._session_context.check_slice_result()
            return result if result in ("fail", "pass", "advance") else "fail"
        return "fail"

    @property
    def on_fail_action(self) -> str:
        """代理：未达标时的处理动作。"""
        if self._session_context:
            value = self._session_context.on_fail_action
            return value if value in ("retype", "none", "shuffle") else "retype"
        return "retype"

    @property
    def auto_decrease_enabled(self) -> bool:
        if self._session_context:
            return self._session_context.auto_decrease_enabled is True
        return False

    @property
    def key_stroke_decrease(self) -> float:
        if self._session_context:
            return clamp_metric(self._session_context.key_stroke_decrease)
        return 0.0

    @property
    def speed_decrease(self) -> int:
        if self._session_context:
            return clamp_integral(
                self._session_context.speed_decrease, 0, MAX_QT_INT, 0
            )
        return 0

    @property
    def accuracy_decrease(self) -> int:
        if self._session_context:
            return clamp_integral(
                self._session_context.accuracy_decrease, 0, MAX_QT_INT, 0
            )
        return 0

    def decrease_metrics_on_fail(self) -> None:
        if self._session_context:
            self._session_context.decrease_metrics_on_fail()

    def get_slice_status(self) -> str:
        """代理：返回当前片进度摘要。"""
        if self._session_context:
            value = self._session_context.get_slice_status()
            return value if isinstance(value, str) else ""
        return ""

    def get_slice_pass_count(self) -> int:
        """代理：返回当前片累计达标次数。"""
        if self._session_context:
            return clamp_integral(
                self._session_context.get_slice_pass_count(), 0, MAX_QT_INT, 0
            )
        return 0

    def get_aggregate_data(self) -> tuple[list[dict], int] | None:
        """代理：返回聚合成绩所需数据（深拷贝断别名）。"""
        if self._session_context:
            data = self._session_context.get_aggregate_data()
            if isinstance(data, tuple) and len(data) == 2 and isinstance(data[0], list):
                count = _clamp_or_none(data[1])
                return _deep_copy(data[0]), (
                    count if count is not None else len(data[0])
                )
            return None
        return None

    def exit_slice_mode(self) -> None:
        """代理：退出载文模式并清理状态。"""
        self.set_slice_index(None)
        if self._session_context:
            self._session_context.exit_slice_mode()
