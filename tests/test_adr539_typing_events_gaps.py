"""ADR-539：`typing_events.py` 剩余盲区目标测试收口（94% → 100%）。

全量覆盖（ADR-538 轮）显示 `src/backend/domain/typing_events.py`
362 句 / 122 分支，15 处行缺失 + 9 条未走完弧。生产代码一字未动，
只加测试锁定每条未测分支的语义。
"""

import logging

import pytest

from src.backend.domain.services.typing_service import TypingState
from src.backend.domain.typing_events import (
    KeyCounted,
    LogicalKeyCounted,
    PlainDocSet,
    SessionReset,
    SessionStarted,
    TextCommitted,
    TotalCharsSet,
    _recompute_correct_streak,
    apply_event,
    replay,
    states_equal,
)


def _fresh_state() -> TypingState:
    return TypingState()


def _over_committed_state() -> TypingState:
    """total=2、plain_doc='ab'，一次超打提交后镜像 3 字、char_count 钳制 2。

    该状态是 553 行与 568->575 弧的前提：替换提交（grow_length=0）
    从 begin_pos=1 起写，第二个字越过 total_chars。
    """
    state = _fresh_state()
    apply_event(state, TotalCharsSet(2))
    apply_event(state, PlainDocSet("ab"))
    apply_event(state, SessionStarted(1000.0))
    updates, completed = apply_event(state, TextCommitted("abc", 3, 1100.0))
    assert updates == [(0, "a", False), (1, "b", False)]
    assert completed is True
    assert state.score_data.char_count == 2
    assert state.last_commit_time_ms == 1100.0
    return state


def test_apply_event_session_reset_raises():
    """238 行：SessionReset 不可直接 apply，只能由回放循环换新状态。"""
    state = _fresh_state()
    with pytest.raises(TypeError, match="回放循环处理"):
        apply_event(state, SessionReset())


@pytest.mark.parametrize("count", [0, -3])
def test_logical_key_counted_non_positive_ignored(count):
    """弧 282->284：和弦逻辑击键 count <= 0 时不计入击键数。"""
    state = _fresh_state()
    apply_event(state, LogicalKeyCounted(count=count))
    assert state.score_data.key_stroke_count == 0


def test_logical_key_counted_positive_adds():
    """对照：count > 0 时按字符数计入击键数。"""
    state = _fresh_state()
    apply_event(state, LogicalKeyCounted(count=2))
    assert state.score_data.key_stroke_count == 2


def test_apply_event_unknown_event_raises():
    """320 行：未知事件类型干净拒绝，不静默落空。"""
    state = _fresh_state()
    with pytest.raises(TypeError, match="未知事件类型"):
        apply_event(state, object())  # type: ignore[arg-type]


def test_recompute_gap_closes_correct_run():
    """381-389 行（正确段）：前缀和缺失的位置按打断计，打开的正确段闭合。

    prefix {0: 0, 1: 0}、char_count=3：第 0、1 位正确（current=2），
    第 2 位无前缀和条目 → 闭合 2 字 / 1 段，平均连对 2.0。
    """
    state = _fresh_state()
    state.score_data.char_count = 3
    state.wrong_char_prefix_sum = {0: 0, 1: 0}
    _recompute_correct_streak(state)
    assert state.current_correct_streak == 0
    assert state.closed_correct_streak_chars == 2
    assert state.closed_correct_streak_runs == 1
    assert state.score_data.longest_correct_streak == 2
    assert state.score_data.avg_correct_streak == 2.0
    assert state.closed_wrong_streak_chars == 0
    assert state.closed_wrong_streak_runs == 0
    assert state.score_data.avg_wrong_streak == 0.0


def test_recompute_gap_closes_wrong_run():
    """381-389 行（错误段）：前缀和缺失的位置按打断计，打开的错误段闭合。

    prefix {0: 1}、char_count=2：第 0 位错误（current_wrong=1），
    第 1 位无前缀和条目 → 闭合 1 字 / 1 段，平均连错 1.0。
    """
    state = _fresh_state()
    state.score_data.char_count = 2
    state.wrong_char_prefix_sum = {0: 1}
    _recompute_correct_streak(state)
    assert state.current_wrong_streak == 0
    assert state.closed_wrong_streak_chars == 1
    assert state.closed_wrong_streak_runs == 1
    assert state.score_data.longest_wrong_streak == 1
    assert state.score_data.avg_wrong_streak == 1.0
    assert state.closed_correct_streak_chars == 0
    assert state.closed_correct_streak_runs == 0
    assert state.score_data.avg_correct_streak == 0.0


def test_append_breaks_past_total_chars():
    """463 行：纯追加循环写到 total_chars 即停，超打的字不落库。

    total=2 时提交 3 字：第 2 字 pos=2 越界 break；ADR-687 起
    char_count 钳制到 total（2），超打只留 typed_text 镜像。
    """
    state = _over_committed_state()
    assert state.wrong_char_prefix_sum == {0: 0, 1: 0}
    assert state.score_data.char_count == 2
    assert state.typed_text == "abc"


def test_replace_breaks_past_total_chars_and_skips_delete():
    """553 行 + 弧 568->575：替换提交（grow_length=0）同样在 total 处截断，
    且不走删除分支（last_commit_time_ms 不被重锚）。

    前置超打状态镜像 3 字、char_count=2、total=2；提交 'xy' grow=0：
    begin_pos=1，第 1 字 pos=2 越界 break；grow_length == 0 故
    `grow_length < 0` 为假，last_commit_time_ms 保持 1100.0。
    """
    state = _over_committed_state()
    updates, completed = apply_event(state, TextCommitted("xy", 0, 1200.0))
    assert updates == [(1, "b", True)]
    assert completed is False
    assert state.score_data.char_count == 2
    assert state.last_commit_time_ms == 1100.0
    # 替换路径全量重算（ADR-687 钳制后计分区间 2 字）：pos 0 对段闭合，
    # pos 1 错字是当前连错段（未闭合），不再有 pos 2 缺失打断的假闭合。
    assert state.closed_correct_streak_chars == 1
    assert state.closed_correct_streak_runs == 1
    assert state.closed_wrong_streak_chars == 0
    assert state.closed_wrong_streak_runs == 0
    assert state.current_wrong_streak == 1


def test_append_commit_emits_debug_log(caplog):
    """511 行：debug 开启时纯追加循环逐字写调试日志。"""
    state = _fresh_state()
    apply_event(state, TotalCharsSet(2))
    apply_event(state, PlainDocSet("ab"))
    apply_event(state, SessionStarted(1000.0))
    with caplog.at_level(logging.DEBUG, logger="src.backend.utils.logger"):
        apply_event(state, TextCommitted("a", 1, 1100.0))
    assert "handle_committed_text" in caplog.text
    assert "pos=0" in caplog.text


def test_states_equal_false_on_score_field():
    """629 行：任一 score 字段不同即不等。"""
    with_key = replay([SessionStarted(1000.0), KeyCounted()])
    without_key = replay([SessionStarted(1000.0)])
    assert states_equal(with_key, without_key) is False
    assert (
        states_equal(replay([SessionStarted(1000.0), KeyCounted()]), with_key) is True
    )
