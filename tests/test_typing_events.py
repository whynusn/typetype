"""事件溯源测试：服务驱动的会话脚本经回放后必须与 live 状态逐项一致，
且事件日志完整记录了全部变更（含无操作提交与峰值快照）。"""

from src.backend.domain.services.typing_service import TypingService
from src.backend.domain.typing_events import (
    PeaksSnapshotted,
    TextCommitted,
    replay,
    states_equal,
)

DOC = "你好世界这是一个测试文本"


def _drive(service: TypingService) -> None:
    """一段覆盖主路径的会话脚本（时间戳固定，保证回放确定性）。"""
    service.set_plain_doc(DOC)
    service.set_total_chars(len(DOC))
    service.set_text_title("测试")
    service.start()
    # 首字正确 + 第二字错误 + 词组提交（一次 2 字，触发 phrase 标记）
    service.handle_committed_text("你", 1)
    service.handle_committed_text("好", 1)  # 实际应为“好”？DOC[1] 是“好”，故正确
    service.handle_committed_text("世错", 2)  # DOC[2:4]="世界"，"错"为错字
    service.accumulate_key()
    service.accumulate_key()
    service.accumulate_backspace()
    service.accumulate_correction()
    service.accumulate_time(0.15)
    service.accumulate_time(0.15)
    service.update_peaks()
    # 删除 1 字（回删“错”）
    service.handle_committed_text("", -1)
    # 标点键 + 20ms 内提交标点 → 标顶计数
    service.record_punct_key(44)
    service.handle_committed_text("，", 1)
    service.snapshot_peaks()
    service.set_cursor_position(5)
    service.set_read_only(True)
    service.stop()


def test_replay_matches_live_state():
    service = TypingService()
    _drive(service)
    assert service.verify_replay()
    assert states_equal(replay(service.events), service.state)


def test_replay_after_clear_and_reset():
    service = TypingService()
    _drive(service)
    service.clear()
    assert service.verify_replay()
    service.reset()
    assert service.verify_replay()
    assert service.state.score_data.char_count == 0
    # reset 后的新会话同样可回放
    service.set_plain_doc(DOC)
    service.set_total_chars(len(DOC))
    service.start()
    service.handle_committed_text("你好", 2)
    assert service.verify_replay()


def test_noop_commit_is_logged_but_changes_nothing():
    """begin_pos 越界的提交旧逻辑静默丢弃；事件仍入账，回放同样无操作。"""
    service = TypingService()
    service.set_plain_doc(DOC)
    service.set_total_chars(len(DOC))
    before = service.state.score_data.char_count
    updates, completed = service.handle_committed_text("xxxx", -99)
    assert updates == [] and completed is False
    assert service.state.score_data.char_count == before
    assert service.verify_replay()
    assert isinstance(service.events[-1], TextCommitted)


def test_peaks_start_after_one_second():
    """峰值守卫（ADR-143）：1 秒内不计峰值，1 秒后正常计入。"""
    service = TypingService()
    service.set_plain_doc(DOC)
    service.set_total_chars(len(DOC))
    service.start()
    service.handle_committed_text("你好", 2)
    service.accumulate_time(0.9)
    service.update_peaks()
    assert service.state.peak_speed == 0.0
    assert service.state.peak_key_stroke == 0.0
    assert service.state.peak_code_length == float("inf")
    service.accumulate_time(0.1)
    service.update_peaks()
    assert service.state.peak_speed == service.state.score_data.speed
    assert service.state.peak_key_stroke == service.state.score_data.keyStroke
    assert service.state.peak_code_length == service.state.score_data.codeLength
    assert service.verify_replay()


def test_peak_snapshot_is_an_event():
    service = TypingService()
    service.set_plain_doc(DOC)
    service.set_total_chars(len(DOC))
    service.start()
    service.accumulate_time(1.0)
    service.handle_committed_text("你好", 2)
    service.update_peaks()
    service.snapshot_peaks()
    assert service.state.score_data.peak_speed == service.state.peak_speed
    assert any(isinstance(e, PeaksSnapshotted) for e in service.events)
    assert service.verify_replay()


def test_event_log_covers_all_mutation_types():
    service = TypingService()
    _drive(service)
    kinds = {type(e).__name__ for e in service.events}
    assert {
        "PlainDocSet",
        "TotalCharsSet",
        "TextTitleSet",
        "SessionStarted",
        "TextCommitted",
        "KeyCounted",
        "BackspaceCounted",
        "CorrectionCounted",
        "TimeAdvanced",
        "PeaksUpdated",
        "PunctKeyRecorded",
        "PeaksSnapshotted",
        "CursorMoved",
        "ReadOnlySet",
        "SessionStopped",
    } <= kinds


def test_event_log_is_bounded_and_marks_truncation(monkeypatch):
    """上限：超限丢最旧、长度恒等于上限、置截断标记（ADR-141）。"""
    service = TypingService()
    monkeypatch.setattr(TypingService, "MAX_EVENTS", 10)
    for _ in range(15):
        service.accumulate_key()
    assert len(service.events) == 10
    assert service.events_truncated is True
    # 提交路径（handle_committed_text）同样走上限，不绕过
    service.set_plain_doc(DOC)
    service.set_total_chars(len(DOC))
    service.start()
    for _ in range(5):
        service.handle_committed_text("你", 1)
    assert len(service.events) == 10


def test_reset_clears_event_log_without_truncation_flag():
    """reset 换新状态，旧事件直接清空，回放仍与新状态一致。"""
    service = TypingService()
    _drive(service)
    assert len(service.events) > 0
    service.reset()
    assert len(service.events) == 1
    assert service.events_truncated is False
    assert service.verify_replay()


def test_read_only_commit_rejected_without_event_or_state_change():
    """2b：完成态/锁定期的迟到提交由状态所有者直接拒收，不入事件日志。"""
    service = TypingService()
    service.set_plain_doc(DOC)
    service.set_total_chars(len(DOC))
    service.start()
    service.handle_committed_text("你好", 2)
    service.set_read_only(True)
    events_before = len(service.events)
    char_before = service.state.score_data.char_count
    updates, completed = service.handle_committed_text("世界", 2)
    assert updates == [] and completed is False
    assert service.state.score_data.char_count == char_before
    assert len(service.events) == events_before
    assert service.rejected_commits == 1
    assert service.verify_replay()
    # 解锁后提交恢复正常
    service.set_read_only(False)
    service.handle_committed_text("世界", 2)
    assert service.state.score_data.char_count == char_before + 2
    assert service.verify_replay()
