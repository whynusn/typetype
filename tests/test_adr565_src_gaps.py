"""ADR-565：typing_adapter.py Qt 着色与输入处理段剩余单点盲区目标测试收口（Part 2a）。

范围：TypingAdapter 的 Qt 着色核心（_color_text / _codepoint_delta_from_utf16_delta /
_color_char_at / _clear_formatting）、信号发射变化分支（_emit_typing_signals）、
开关同步（sync_penalized_speed）、按键处理（handlePressed / handleBackspace /
handleCorrection / recordPunctKey）；生产代码与 QML 一字未动。

Part 2 剩余（Part 2b，下轮）：_check_typing_complete / shuffle_and_prepare /
handleCommittedText / handleLoadedText / handleLoadFailed / handleStartStatus，
需完成态状态机与载文流程搭建，单轮做不完，按任务规则拆为连贯子部分。

夹具：TypingService 用真实对象（NoopCharStatsRepository 隔离字符统计写盘，
断言真实状态变化）；_codepoint_delta 负向分支与 _color_text 的 document()
异常分支用 MagicMock service / cursor（只断言委托与守卫行为）；QTextDocument
用真实对象（离屏，QGuiApplication 由模块级 fixture 提供）。
"""

from unittest.mock import MagicMock

import pytest
from PySide6.QtGui import QGuiApplication, QTextCursor, QTextDocument

from src.backend.config.runtime_config import RuntimeConfig
from src.backend.domain.services.char_stats_service import CharStatsService
from src.backend.domain.services.typing_service import TypingService
from src.backend.integration.noop_char_stats_repository import NoopCharStatsRepository
from src.backend.presentation.adapters.typing_adapter import TypingAdapter


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    app = QGuiApplication.instance() or QGuiApplication([])
    yield app


def _make_service() -> TypingService:
    char_stats = CharStatsService(repository=NoopCharStatsRepository())
    return TypingService(char_stats_service=char_stats)


def _make_adapter(service=None, gateway=None, config=None, ctx=None) -> TypingAdapter:
    return TypingAdapter(
        typing_service=service if service is not None else _make_service(),
        score_gateway=gateway if gateway is not None else MagicMock(),
        session_context=ctx,
        runtime_config=config,
    )


def _make_started_adapter(config=None) -> tuple[TypingAdapter, TypingService]:
    """已开始的真实 service + adapter。"""
    service = _make_service()
    service.start()
    return _make_adapter(service=service, config=config), service


def _attach_doc(adapter: TypingAdapter, text: str) -> QTextDocument:
    """给 adapter 挂真实文档与游标，返回文档。"""
    doc = QTextDocument(text)
    adapter._rich_doc = doc
    adapter._cursor = QTextCursor(doc)
    return doc


def _char_bg(doc: QTextDocument, pos: int) -> str:
    """文档 UTF-16 位置 pos 处字符的背景色名（#rrggbb）。

    QTextCursor.charFormat() 取的是游标前一字符的格式，故读 pos 处字符
    需把游标放到 pos + 1。
    """
    cursor = QTextCursor(doc)
    cursor.setPosition(pos + 1)
    return cursor.charFormat().background().color().name()


# ---------------------------------------------------------------------------
# A. _color_text 守卫与成功着色
# ---------------------------------------------------------------------------


def test_color_text_without_cursor_is_noop():
    adapter = _make_adapter()
    doc = _attach_doc(adapter, "abc")
    adapter._cursor = None

    adapter._color_text(0, 2, adapter._correct_fmt)

    assert doc.toHtml().count("background-color") == 0


def test_color_text_without_rich_doc_is_noop():
    adapter = _make_adapter()
    doc = _attach_doc(adapter, "abc")
    adapter._rich_doc = None

    adapter._color_text(0, 2, adapter._correct_fmt)

    assert doc.toHtml().count("background-color") == 0


def test_color_text_negative_begin_pos_is_noop():
    adapter = _make_adapter()
    doc = _attach_doc(adapter, "abc")

    adapter._color_text(-1, 2, adapter._correct_fmt)

    assert adapter._cursor.position() == 0
    assert doc.toHtml().count("background-color") == 0


def test_color_text_cursor_document_none_is_noop():
    adapter = _make_adapter()
    doc = _attach_doc(adapter, "abc")
    cursor = MagicMock()
    cursor.document.return_value = None
    adapter._cursor = cursor

    adapter._color_text(0, 2, adapter._correct_fmt)

    cursor.document.assert_called_once()
    assert doc.toHtml().count("background-color") == 0


def test_color_text_cursor_document_runtime_error_is_noop():
    adapter = _make_adapter()
    _attach_doc(adapter, "abc")
    cursor = MagicMock()
    cursor.document.side_effect = RuntimeError("document gone")
    adapter._cursor = cursor

    adapter._color_text(0, 2, adapter._correct_fmt)  # 不抛异常

    cursor.document.assert_called_once()


def test_color_text_range_beyond_doc_len_is_noop():
    adapter = _make_adapter()
    doc = _attach_doc(adapter, "abc")  # characterCount() == 4（含末尾分隔符）

    adapter._color_text(2, 3, adapter._correct_fmt)  # 2 + 3 > 4

    assert adapter._cursor.position() == 0
    assert doc.toHtml().count("background-color") == 0


def test_color_text_begin_pos_at_doc_len_is_noop():
    """begin_pos == doc_len 即越界（守卫用 >=），游标一次也不动。"""
    adapter = _make_adapter()
    doc = _attach_doc(adapter, "abc")
    cursor = MagicMock()
    cursor.document.return_value = doc
    adapter._cursor = cursor

    adapter._color_text(4, 0, adapter._correct_fmt)  # begin_pos == characterCount()

    cursor.setPosition.assert_not_called()
    cursor.setCharFormat.assert_not_called()


def test_color_text_success_colors_range_and_moves_cursor():
    adapter = _make_adapter()
    doc = _attach_doc(adapter, "abc")

    adapter._color_text(0, 2, adapter._correct_fmt)

    assert adapter._cursor.position() == 2
    assert _char_bg(doc, 0) == "#808080"
    assert _char_bg(doc, 1) == "#808080"
    assert _char_bg(doc, 2) != "#808080"


def test_color_text_boundary_end_passes_guard_at_doc_len():
    """begin_pos + n == doc_len 是守卫的合法边界（> 才拒绝）。

    用 mock 游标断言调用（真实游标在位置 4 会钳制并刷 Qt 警告；
    生产路径 _color_char_at 的 qt_pos + qt_len 永不超过 UTF-16 文本长，
    不会走到该边界）。
    """
    adapter = _make_adapter()
    doc = _attach_doc(adapter, "abc")  # characterCount() == 4
    cursor = MagicMock()
    cursor.document.return_value = doc
    adapter._cursor = cursor

    adapter._color_text(3, 1, adapter._correct_fmt)

    cursor.setPosition.assert_any_call(3)
    cursor.setPosition.assert_any_call(4, QTextCursor.MoveMode.KeepAnchor)
    cursor.setCharFormat.assert_called_once_with(adapter._correct_fmt)


# ---------------------------------------------------------------------------
# B. _codepoint_delta_from_utf16_delta
# ---------------------------------------------------------------------------


def test_codepoint_delta_zero_grow_is_zero():
    adapter = _make_adapter()
    assert adapter._codepoint_delta_from_utf16_delta("abc", 0) == 0


def test_codepoint_delta_positive_bmp_stops_at_boundary():
    adapter = _make_adapter()
    assert adapter._codepoint_delta_from_utf16_delta("abc", 2) == 2


def test_codepoint_delta_positive_astral_counts_one_codepoint_per_two_units():
    adapter = _make_adapter()
    assert adapter._codepoint_delta_from_utf16_delta("a\U0001f600b", 2) == 2
    assert adapter._codepoint_delta_from_utf16_delta("a\U0001f600b", 3) == 2
    assert adapter._codepoint_delta_from_utf16_delta("\U0001f600\U0001f600", 2) == 1


def test_codepoint_delta_positive_exhausts_string():
    """grow 超出字符串总 UTF-16 长度：循环跑完不 break，返回全部码点数。"""
    adapter = _make_adapter()
    assert adapter._codepoint_delta_from_utf16_delta("ab", 5) == 2


def _make_delta_service(plain_doc: str, char_count: int) -> MagicMock:
    """负向分支用 mock service：只提供 score_data.char_count 与 state.plain_doc。"""
    service = MagicMock()
    service.score_data.char_count = char_count
    service.state.plain_doc = plain_doc
    return service


def test_codepoint_delta_negative_bmp():
    adapter = _make_adapter(service=_make_delta_service("abc", 3))
    assert adapter._codepoint_delta_from_utf16_delta("abc", -1) == -1
    assert adapter._codepoint_delta_from_utf16_delta("abc", -2) == -2


def test_codepoint_delta_negative_astral_uses_utf16_units():
    adapter = _make_adapter(service=_make_delta_service("a\U0001f600b", 3))
    assert adapter._codepoint_delta_from_utf16_delta("a\U0001f600b", -2) == -2
    assert adapter._codepoint_delta_from_utf16_delta("a\U0001f600b", -3) == -2


def test_codepoint_delta_negative_order_matters_reversed_walk():
    """从光标往回走：'😀a' 退 2 个 UTF-16 单位是 2 个码点（a + 😀），正向走是 1 个。"""
    adapter = _make_adapter(service=_make_delta_service("\U0001f600a", 2))
    assert adapter._codepoint_delta_from_utf16_delta("\U0001f600a", -2) == -2


def test_codepoint_delta_negative_exhausts_text_before_cursor():
    adapter = _make_adapter(service=_make_delta_service("ab", 2))
    assert adapter._codepoint_delta_from_utf16_delta("ab", -5) == -2


def test_codepoint_delta_negative_empty_before_cursor_is_zero():
    adapter = _make_adapter(service=_make_delta_service("abc", 0))
    assert adapter._codepoint_delta_from_utf16_delta("abc", -1) == 0


# ---------------------------------------------------------------------------
# C. _color_char_at
# ---------------------------------------------------------------------------


def test_color_char_at_negative_pos_is_noop():
    adapter = _make_adapter(service=_make_delta_service("a\U0001f600b", 3))
    doc = _attach_doc(adapter, "a\U0001f600b")

    adapter._color_char_at(-1, adapter._correct_fmt)

    assert adapter._cursor.position() == 0
    assert doc.toHtml().count("background-color") == 0


def test_color_char_at_past_end_is_noop():
    adapter = _make_adapter(service=_make_delta_service("a\U0001f600b", 3))
    doc = _attach_doc(adapter, "a\U0001f600b")

    adapter._color_char_at(3, adapter._correct_fmt)

    assert adapter._cursor.position() == 0
    assert doc.toHtml().count("background-color") == 0


def test_color_char_at_astral_char_colors_two_utf16_units():
    adapter = _make_adapter(service=_make_delta_service("a\U0001f600b", 3))
    doc = _attach_doc(adapter, "a\U0001f600b")

    adapter._color_char_at(1, adapter._correct_fmt)  # 😀：qt_pos 1，qt_len 2

    assert adapter._cursor.position() == 3
    assert _char_bg(doc, 1) == "#808080"
    assert _char_bg(doc, 2) == "#808080"
    assert _char_bg(doc, 0) != "#808080"


def test_color_char_at_after_astral_char_uses_qt_position():
    adapter = _make_adapter(service=_make_delta_service("a\U0001f600b", 3))
    doc = _attach_doc(adapter, "a\U0001f600b")

    adapter._color_char_at(2, adapter._correct_fmt)  # 'b'：qt_pos 3，qt_len 1

    assert adapter._cursor.position() == 4
    assert _char_bg(doc, 3) == "#808080"


# ---------------------------------------------------------------------------
# D. _clear_formatting
# ---------------------------------------------------------------------------


def test_clear_formatting_without_doc_is_noop():
    adapter = _make_adapter()
    adapter._clear_formatting()  # 不抛异常


def test_clear_formatting_removes_color_keeps_text():
    adapter = _make_adapter()
    doc = _attach_doc(adapter, "abc")
    adapter._color_text(0, 2, adapter._correct_fmt)
    assert _char_bg(doc, 0) == "#808080"

    adapter._clear_formatting()

    assert doc.toPlainText() == "abc"
    assert doc.toHtml().count("background-color") == 0


# ---------------------------------------------------------------------------
# E. sync_penalized_speed
# ---------------------------------------------------------------------------


def test_sync_penalized_speed_calls_service_sync_and_emits_signals():
    adapter, service = _make_started_adapter()
    called: list[bool] = []
    orig_sync = service.sync_penalized_speed
    service.sync_penalized_speed = lambda: called.append(orig_sync() or True)
    fired: list[str] = []
    adapter.charNumChanged.connect(lambda: fired.append("charNum"))

    adapter.sync_penalized_speed()

    assert called == [True]
    assert fired == ["charNum"]
    assert service.score_data.penalized_speed_enabled is False


def test_sync_penalized_speed_without_service_sync_still_emits_signals():
    """service 没有 sync_penalized_speed 方法时跳过同步，只发信号。"""

    class _ServiceWithoutSync:
        def __init__(self, score_data):
            self.score_data = score_data

        def update_peaks(self):
            pass

    service = _make_service()
    adapter = _make_adapter(service=_ServiceWithoutSync(service.score_data))
    fired: list[str] = []
    adapter.charNumChanged.connect(lambda: fired.append("charNum"))

    adapter.sync_penalized_speed()  # 不抛异常

    assert fired == ["charNum"]


# ---------------------------------------------------------------------------
# F. _emit_typing_signals 变化分支
# ---------------------------------------------------------------------------


def test_emit_typing_signals_backspace_change_emits_once():
    adapter, service = _make_started_adapter()
    fired: list[int] = []
    adapter.backspaceChanged.connect(lambda: fired.append(1))

    service.accumulate_backspace()
    adapter._emit_typing_signals()
    assert fired == [1]
    adapter._emit_typing_signals()  # 缓存已同步，不再发射
    assert fired == [1]


def test_emit_typing_signals_correction_change_emits_once():
    adapter, service = _make_started_adapter()
    fired: list[int] = []
    adapter.correctionChanged.connect(lambda: fired.append(1))

    service.accumulate_correction()
    adapter._emit_typing_signals()
    assert fired == [1]
    adapter._emit_typing_signals()
    assert fired == [1]


def test_emit_typing_signals_no_change_emits_neither():
    adapter, _service = _make_started_adapter()
    backspace_fired: list[int] = []
    correction_fired: list[int] = []
    adapter.backspaceChanged.connect(lambda: backspace_fired.append(1))
    adapter.correctionChanged.connect(lambda: correction_fired.append(1))

    adapter._emit_typing_signals()

    assert backspace_fired == []
    assert correction_fired == []


def test_emit_typing_signals_both_changed_emits_both():
    adapter, service = _make_started_adapter()
    backspace_fired: list[int] = []
    correction_fired: list[int] = []
    adapter.backspaceChanged.connect(lambda: backspace_fired.append(1))
    adapter.correctionChanged.connect(lambda: correction_fired.append(1))

    service.accumulate_backspace()
    service.accumulate_correction()
    adapter._emit_typing_signals()

    assert backspace_fired == [1]
    assert correction_fired == [1]


# ---------------------------------------------------------------------------
# G. handlePressed
# ---------------------------------------------------------------------------


def test_handle_pressed_not_started_is_noop():
    adapter = _make_adapter()
    fired: list[int] = []
    adapter.keyStrokeChanged.connect(lambda: fired.append(1))

    adapter.handlePressed()

    assert adapter._typing_service.score_data.key_stroke_count == 0
    assert fired == []


def test_handle_pressed_started_counts_key_and_emits():
    adapter, service = _make_started_adapter()
    fired: list[int] = []
    adapter.keyStrokeChanged.connect(lambda: fired.append(1))

    adapter.handlePressed()

    assert service.score_data.key_stroke_count == 1
    assert fired == [1]


def test_handle_pressed_paused_restarts_timer_and_clears_pause():
    adapter, service = _make_started_adapter()
    adapter._is_paused = True
    assert not adapter._second_timer.isActive()

    try:
        adapter.handlePressed()

        assert adapter._second_timer.isActive()
        assert adapter._is_paused is False
        assert service.score_data.key_stroke_count == 1
    finally:
        adapter._second_timer.stop()


def test_handle_pressed_paused_with_active_timer_keeps_paused():
    """计时器已在跑时不重启、不清暂停标记，但按键照常计数。"""
    adapter, service = _make_started_adapter()
    adapter._is_paused = True
    adapter._second_timer.start()
    assert adapter._second_timer.isActive()

    try:
        adapter.handlePressed()

        assert adapter._is_paused is True
        assert service.score_data.key_stroke_count == 1
    finally:
        adapter._second_timer.stop()


def test_handle_pressed_chord_mode_does_not_count_physical_key():
    config = RuntimeConfig()
    config.typing.chord_mode_enabled = True
    adapter, service = _make_started_adapter(config=config)
    fired: list[int] = []
    adapter.keyStrokeChanged.connect(lambda: fired.append(1))

    adapter.handlePressed()

    assert service.score_data.key_stroke_count == 0
    assert fired == []


# ---------------------------------------------------------------------------
# H. handleBackspace
# ---------------------------------------------------------------------------


def test_handle_backspace_not_started_is_noop():
    adapter = _make_adapter()

    adapter.handleBackspace()

    assert adapter._typing_service.score_data.backspace_count == 0


def test_handle_backspace_started_counts_backspace_only():
    adapter, service = _make_started_adapter()

    adapter.handleBackspace()

    assert service.score_data.backspace_count == 1
    assert service.score_data.key_stroke_count == 0


def test_handle_backspace_chord_mode_counts_one_logical_key():
    config = RuntimeConfig()
    config.typing.chord_mode_enabled = True
    adapter, service = _make_started_adapter(config=config)

    adapter.handleBackspace()

    assert service.score_data.backspace_count == 1
    assert service.score_data.key_stroke_count == 1


# ---------------------------------------------------------------------------
# I. handleCorrection
# ---------------------------------------------------------------------------


def test_handle_correction_not_started_is_noop():
    adapter = _make_adapter()

    adapter.handleCorrection()

    assert adapter._typing_service.score_data.correction_count == 0


def test_handle_correction_started_counts_and_emits():
    adapter, service = _make_started_adapter()
    fired: list[int] = []
    adapter.correctionChanged.connect(lambda: fired.append(1))

    adapter.handleCorrection()

    assert service.score_data.correction_count == 1
    assert fired == [1]


# ---------------------------------------------------------------------------
# J. recordPunctKey
# ---------------------------------------------------------------------------


def test_record_punct_key_not_started_is_noop():
    adapter = _make_adapter()

    adapter.recordPunctKey(42)

    assert adapter._typing_service.state.last_punct_key_code == 0


def test_record_punct_key_started_delegates_to_service():
    adapter, service = _make_started_adapter()

    adapter.recordPunctKey(42)

    assert service.state.last_punct_key_code == 42
