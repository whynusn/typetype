"""ADR-564：typing_adapter.py 代理/属性段剩余单点盲区目标测试收口。

范围：TypingAdapter 的纯委托层——TypingService 只读属性、成绩网关代理、
暂停控制、分片/会话代理（含无 session_context 的默认分支与 ->exit 弧）；
生产代码与 QML 一字未动。

夹具：TypingService / ScoreGateway 一律 MagicMock（只断言委托关系）；
TypingSessionContext 用真实对象（断言状态变化）；分片会话沿用既有
_make_ctx（9 字符 / slice_size 3 → 3 片）。
"""

from unittest.mock import MagicMock

from src.backend.application.session_context import (
    SessionPhase,
    SourceMode,
    TypingSessionContext,
)
from src.backend.presentation.adapters.typing_adapter import TypingAdapter


def _make_ctx() -> TypingSessionContext:
    """9 字符 / slice_size 3 → 3 片的分片会话。"""
    ctx = TypingSessionContext()
    ctx.setup_slice_mode("一二三四五六七八九", 3, 1, 6.0, 100, 95, 1, "retype")
    return ctx


def _make_adapter(service=None, gateway=None, ctx=None) -> TypingAdapter:
    return TypingAdapter(
        typing_service=service if service is not None else MagicMock(),
        score_gateway=gateway if gateway is not None else MagicMock(),
        session_context=ctx,
    )


def _make_started_service(total_chars: int = 10, char_count: int = 3) -> MagicMock:
    """已开始且未打完的 service mock（暂停/恢复路径用）。"""
    service = MagicMock()
    service.state.is_started = True
    service.state.total_chars = total_chars
    service.score_data.char_count = char_count
    return service


# ---------------------------------------------------------------------------
# A. TypingService 只读属性（ADR-722：读时清洗，具体值断言）
# ---------------------------------------------------------------------------


def test_cursor_position_proxies_service_state():
    service = MagicMock()
    adapter = _make_adapter(service=service)
    service.state.cursor_position = 7
    assert adapter.cursor_position == 7


def test_total_time_proxies_service():
    service = MagicMock()
    adapter = _make_adapter(service=service)
    service.total_time = 12.5
    assert adapter.total_time == 12.5


def test_type_speed_proxies_service():
    service = MagicMock()
    adapter = _make_adapter(service=service)
    service.type_speed = 80.0
    assert adapter.type_speed == 80.0


def test_key_stroke_proxies_service():
    service = MagicMock()
    adapter = _make_adapter(service=service)
    service.key_stroke = 4.5
    assert adapter.key_stroke == 4.5


def test_code_length_proxies_service():
    service = MagicMock()
    adapter = _make_adapter(service=service)
    service.code_length = 1.25
    assert adapter.code_length == 1.25


def test_wrong_num_proxies_service():
    service = MagicMock()
    adapter = _make_adapter(service=service)
    service.wrong_num = 3
    assert adapter.wrong_num == 3


def test_backspace_count_proxies_service():
    service = MagicMock()
    adapter = _make_adapter(service=service)
    service.backspace_count = 2
    assert adapter.backspace_count == 2


def test_correction_count_proxies_service():
    service = MagicMock()
    adapter = _make_adapter(service=service)
    service.correction_count = 1
    assert adapter.correction_count == 1


def test_key_accuracy_proxies_service():
    service = MagicMock()
    adapter = _make_adapter(service=service)
    service.key_accuracy = 98.0
    assert adapter.key_accuracy == 98.0


def test_typing_progress_proxies_service():
    service = MagicMock()
    adapter = _make_adapter(service=service)
    service.typing_progress = 0.5
    assert adapter.typing_progress == 0.5


def test_plain_doc_proxies_service():
    service = MagicMock()
    adapter = _make_adapter(service=service)
    service.plain_doc = "正文"
    assert adapter.plain_doc == "正文"


# ---------------------------------------------------------------------------
# B. 成绩网关代理（委托对象、参数与返回值）
# ---------------------------------------------------------------------------


def test_get_score_message_delegates_to_gateway():
    service = MagicMock()
    gateway = MagicMock()
    gateway.build_score_message.return_value = "成绩"
    adapter = _make_adapter(service=service, gateway=gateway)

    result = adapter.get_score_message()

    gateway.build_score_message.assert_called_once_with(service.score_data)
    assert result == "成绩"


def test_copy_score_message_delegates_to_gateway():
    service = MagicMock()
    gateway = MagicMock()
    adapter = _make_adapter(service=service, gateway=gateway)

    assert adapter.copy_score_message() is None
    gateway.copy_score_to_clipboard.assert_called_once_with(service.score_data)


def test_get_score_text_options_delegates_to_gateway():
    gateway = MagicMock()
    gateway.get_score_text_options.return_value = [{"key": "speed", "label": "速度"}]
    adapter = _make_adapter(gateway=gateway)

    result = adapter.get_score_text_options()

    gateway.get_score_text_options.assert_called_once_with()
    assert result == [{"key": "speed", "label": "速度"}]
    assert result is not gateway.get_score_text_options.return_value


def test_is_score_text_item_enabled_delegates_to_gateway():
    gateway = MagicMock()
    gateway.is_score_text_item_enabled.return_value = True
    adapter = _make_adapter(gateway=gateway)

    result = adapter.is_score_text_item_enabled("speed")

    gateway.is_score_text_item_enabled.assert_called_once_with("speed")
    assert result is True


def test_set_score_text_item_enabled_delegates_to_gateway():
    gateway = MagicMock()
    adapter = _make_adapter(gateway=gateway)

    adapter.set_score_text_item_enabled("speed", False)

    gateway.set_score_text_item_enabled.assert_called_once_with("speed", False)


def test_get_score_text_slow_chars_limit_proxies_gateway():
    gateway = MagicMock()
    gateway.slow_chars_limit = 7
    adapter = _make_adapter(gateway=gateway)

    assert adapter.get_score_text_slow_chars_limit() == 7


def test_set_score_text_slow_chars_limit_delegates_to_gateway():
    gateway = MagicMock()
    adapter = _make_adapter(gateway=gateway)

    adapter.set_score_text_slow_chars_limit(5)

    gateway.update_score_text_config.assert_called_once_with(slow_chars_limit=5)


# ---------------------------------------------------------------------------
# C. 暂停控制（pause / resume / toggle / setCursorPosition）
# ---------------------------------------------------------------------------


def test_pause_typing_already_paused_returns_false():
    service = _make_started_service()
    adapter = _make_adapter(service=service)
    adapter._is_paused = True

    assert adapter.pauseTyping() is False
    service.stop.assert_not_called()


def test_pause_typing_not_started_returns_false():
    service = MagicMock()
    service.state.is_started = False
    adapter = _make_adapter(service=service)

    assert adapter.pauseTyping() is False
    service.stop.assert_not_called()


def test_pause_typing_no_total_chars_returns_false():
    service = _make_started_service(total_chars=0, char_count=0)
    adapter = _make_adapter(service=service)

    assert adapter.pauseTyping() is False
    service.stop.assert_not_called()


def test_pause_typing_completed_returns_false():
    service = _make_started_service(total_chars=10, char_count=10)
    adapter = _make_adapter(service=service)

    assert adapter.pauseTyping() is False
    service.stop.assert_not_called()


def test_pause_typing_success_stops_service_and_marks_paused():
    service = _make_started_service()
    adapter = _make_adapter(service=service)

    assert adapter.pauseTyping() is True
    service.stop.assert_called_once_with()
    assert adapter.is_paused is True
    assert adapter._second_timer.isActive() is False


def test_resume_typing_not_paused_returns_false():
    service = _make_started_service()
    adapter = _make_adapter(service=service)

    assert adapter.resumeTyping() is False
    service.start.assert_not_called()


def test_resume_typing_completed_clears_pause_and_returns_false():
    service = _make_started_service(total_chars=10, char_count=10)
    adapter = _make_adapter(service=service)
    adapter._is_paused = True

    assert adapter.resumeTyping() is False
    assert adapter.is_paused is False
    service.start.assert_not_called()


def test_resume_typing_success_restarts_service():
    service = _make_started_service()
    adapter = _make_adapter(service=service)
    adapter._is_paused = True

    assert adapter.resumeTyping() is True
    service.start.assert_called_once_with()
    assert adapter.is_paused is False


def test_toggle_typing_pause_pauses_when_running():
    service = _make_started_service()
    adapter = _make_adapter(service=service)

    assert adapter.toggleTypingPause() is True
    assert adapter.is_paused is True
    service.stop.assert_called_once_with()


def test_toggle_typing_pause_resumes_when_paused():
    service = _make_started_service()
    adapter = _make_adapter(service=service)
    adapter._is_paused = True

    assert adapter.toggleTypingPause() is True
    assert adapter.is_paused is False
    service.start.assert_called_once_with()


def test_set_cursor_position_delegates_to_service():
    service = MagicMock()
    adapter = _make_adapter(service=service)

    adapter.setCursorPosition(7)

    service.set_cursor_position.assert_called_once_with(7)


# ---------------------------------------------------------------------------
# D. 分片/会话代理（有 ctx 走委托、无 ctx 走默认）
# ---------------------------------------------------------------------------


def test_save_current_slice_metrics_with_context():
    ctx = _make_ctx()
    adapter = _make_adapter(ctx=ctx)
    ctx._key_stroke_min = 7.0

    adapter.save_current_slice_metrics()

    assert ctx._slice_metrics[0]["key_stroke_min"] == 7.0


def test_save_current_slice_metrics_without_context_is_noop():
    adapter = _make_adapter(ctx=None)
    adapter.save_current_slice_metrics()  # 不抛异常


def test_get_slice_metrics_with_context():
    ctx = _make_ctx()
    adapter = _make_adapter(ctx=ctx)

    assert adapter.get_slice_metrics(1) == ctx._slice_metrics[0]
    assert adapter.get_slice_metrics(1)["key_stroke_min"] == 6.0


def test_get_slice_metrics_out_of_range_returns_none():
    ctx = _make_ctx()
    adapter = _make_adapter(ctx=ctx)

    assert adapter.get_slice_metrics(99) is None


def test_get_slice_metrics_without_context_returns_none():
    adapter = _make_adapter(ctx=None)
    assert adapter.get_slice_metrics(1) is None


def test_get_slice_criteria_text_without_context_returns_empty():
    adapter = _make_adapter(ctx=None)
    assert adapter.get_slice_criteria_text() == ""


def test_build_aggregate_score_delegates_to_gateway():
    gateway = MagicMock()
    gateway.build_aggregate_message.return_value = "综合"
    adapter = _make_adapter(gateway=gateway)
    stats = [{"speed": 120}]

    result = adapter.build_aggregate_score(stats, 2)

    gateway.build_aggregate_message.assert_called_once_with(stats, 2)
    assert result == "综合"


def test_copy_aggregate_score_delegates_to_gateway():
    gateway = MagicMock()
    gateway.build_aggregate_plain_text.return_value = "综合"
    adapter = _make_adapter(gateway=gateway)
    stats = [{"speed": 120}]

    result = adapter.copy_aggregate_score(stats, 2)

    gateway.build_aggregate_plain_text.assert_called_once_with(stats, 2)
    assert result == "综合"


def test_setup_network_session_sets_context_state():
    ctx = TypingSessionContext()
    adapter = _make_adapter(ctx=ctx)

    adapter.setup_network_session(42, "ott://example")

    assert ctx._source_mode == SourceMode.NETWORK
    assert ctx._text_id == 42
    assert ctx.phase == SessionPhase.READY


def test_setup_custom_session_sets_context_state():
    ctx = TypingSessionContext()
    adapter = _make_adapter(ctx=ctx)

    adapter.setup_custom_session("custom-key")

    assert ctx._source_mode == SourceMode.CUSTOM
    assert ctx._text_id is None
    assert ctx.phase == SessionPhase.READY


def test_setup_clipboard_session_sets_context_state():
    ctx = TypingSessionContext()
    adapter = _make_adapter(ctx=ctx)

    adapter.setup_clipboard_session()

    assert ctx._source_mode == SourceMode.CLIPBOARD
    assert ctx._text_id is None
    assert ctx.phase == SessionPhase.READY


def test_setup_shuffle_session_sets_context_state():
    ctx = TypingSessionContext()
    adapter = _make_adapter(ctx=ctx)

    adapter.setup_shuffle_session()

    assert ctx._source_mode == SourceMode.SHUFFLE
    assert ctx._text_id is None
    assert ctx.phase == SessionPhase.READY


def test_advance_slice_moves_to_next_slice():
    ctx = _make_ctx()
    adapter = _make_adapter(ctx=ctx)

    adapter.advance_slice()
    assert ctx._slice_index == 2
    adapter.advance_slice()
    assert ctx._slice_index == 3
    adapter.advance_slice()  # 已是最后一片，不再推进
    assert ctx._slice_index == 3


def test_advance_slice_without_context_is_noop():
    adapter = _make_adapter(ctx=None)
    adapter.advance_slice()  # 不抛异常


def test_back_slice_moves_to_previous_slice():
    ctx = _make_ctx()
    ctx._slice_index = 3
    adapter = _make_adapter(ctx=ctx)

    adapter.back_slice()
    assert ctx._slice_index == 2
    adapter.back_slice()
    assert ctx._slice_index == 1
    adapter.back_slice()  # 已是第一片，不再回退
    assert ctx._slice_index == 1


def test_back_slice_without_context_is_noop():
    adapter = _make_adapter(ctx=None)
    adapter.back_slice()  # 不抛异常


def test_get_current_slice_text_without_context_returns_empty():
    adapter = _make_adapter(ctx=None)
    assert adapter.get_current_slice_text() == ""


def test_get_shuffled_slice_text_without_context_returns_empty():
    adapter = _make_adapter(ctx=None)
    assert adapter.get_shuffled_slice_text() == ""


def test_is_last_slice_with_and_without_context():
    ctx = _make_ctx()
    adapter = _make_adapter(ctx=ctx)

    assert adapter.is_last_slice() is False
    ctx._slice_index = 3
    assert adapter.is_last_slice() is True
    assert _make_adapter(ctx=None).is_last_slice() is False


def test_should_retype_with_and_without_context():
    ctx = _make_ctx()
    adapter = _make_adapter(ctx=ctx)

    # 未打完、无成绩 → check_slice_result 为 fail → 应重打
    assert adapter.should_retype() is True
    assert _make_adapter(ctx=None).should_retype() is False


def test_check_slice_result_with_and_without_context():
    ctx = _make_ctx()
    adapter = _make_adapter(ctx=ctx)

    # 无成绩快照 → fail；无 ctx → 默认 fail（走不同行）
    assert adapter.check_slice_result() == "fail"
    assert _make_adapter(ctx=None).check_slice_result() == "fail"


def test_key_stroke_decrease_with_and_without_context():
    ctx = _make_ctx()
    ctx.apply_metrics_dict({"key_stroke_decrease": 0.5})
    adapter = _make_adapter(ctx=ctx)

    assert adapter.key_stroke_decrease == 0.5
    assert _make_adapter(ctx=None).key_stroke_decrease == 0.0


def test_speed_decrease_with_and_without_context():
    ctx = _make_ctx()
    ctx.apply_metrics_dict({"speed_decrease": 10})
    adapter = _make_adapter(ctx=ctx)

    assert adapter.speed_decrease == 10
    assert _make_adapter(ctx=None).speed_decrease == 0


def test_accuracy_decrease_with_and_without_context():
    ctx = _make_ctx()
    ctx.apply_metrics_dict({"accuracy_decrease": 1})
    adapter = _make_adapter(ctx=ctx)

    assert adapter.accuracy_decrease == 1
    assert _make_adapter(ctx=None).accuracy_decrease == 0


def test_decrease_metrics_on_fail_with_context():
    ctx = _make_ctx()
    ctx.apply_metrics_dict(
        {
            "auto_decrease_enabled": True,
            "key_stroke_decrease": 0.5,
            "speed_decrease": 10,
            "accuracy_decrease": 1,
        }
    )
    adapter = _make_adapter(ctx=ctx)

    adapter.decrease_metrics_on_fail()

    assert ctx._key_stroke_min == 5.5
    assert ctx._speed_min == 90
    assert ctx._accuracy_min == 94
    # 降击后写回当前片 per-slice 指标
    assert ctx._slice_metrics[0]["key_stroke_min"] == 5.5


def test_decrease_metrics_on_fail_without_context_is_noop():
    adapter = _make_adapter(ctx=None)
    adapter.decrease_metrics_on_fail()  # 不抛异常


def test_get_slice_status_without_context_returns_empty():
    adapter = _make_adapter(ctx=None)
    assert adapter.get_slice_status() == ""


def test_get_slice_pass_count_with_and_without_context():
    ctx = _make_ctx()
    ctx._slice_pass_counts = [1, 0, 2]
    ctx._slice_index = 3
    adapter = _make_adapter(ctx=ctx)

    assert adapter.get_slice_pass_count() == 2
    assert _make_adapter(ctx=None).get_slice_pass_count() == 0


def test_get_aggregate_data_with_and_without_context():
    ctx = _make_ctx()
    adapter = _make_adapter(ctx=ctx)

    assert adapter.get_aggregate_data() is None  # 无成绩
    ctx._slice_stats = [{"speed": 100}, None, {"speed": 80}]
    assert adapter.get_aggregate_data() == (
        [{"speed": 100}, {"speed": 80}],
        2,
    )
    assert _make_adapter(ctx=None).get_aggregate_data() is None


# ---------------------------------------------------------------------------
# E. 无 ctx 的 ->exit 弧收口（已有 ctx 分支覆盖的代理方法补无 ctx 调用）
# ---------------------------------------------------------------------------


def test_setup_session_proxies_without_context_are_noop():
    """setup_network / setup_custom / setup_clipboard / setup_shuffle 四处
    无 ctx 时静默返回（补 732/742/747/752 的 ->exit 弧）。"""
    adapter = _make_adapter(ctx=None)

    adapter.setup_network_session(42, "ott://example")
    adapter.setup_custom_session("custom-key")
    adapter.setup_clipboard_session()
    adapter.setup_shuffle_session()  # 不抛异常


def test_no_context_session_proxies_are_noop():
    """reset / restore / setup_local / slice_size / collect / exit 六处
    无 ctx 时静默返回，不抛异常、不改状态。"""
    adapter = _make_adapter(ctx=None)

    adapter.reset_slice_pass_count(1)
    adapter.restore_slice_metrics(1)
    adapter.setup_local_session("local-key")
    adapter.set_session_slice_size(5)
    adapter.collect_slice_result({"speed": 100})
    adapter.exit_slice_mode()

    assert adapter._slice_index is None
