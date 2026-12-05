"""ADR-566：typing_adapter.py 完成态与载文段剩余单点盲区目标测试收口（Part 2b）。

范围：TypingAdapter 的完成态（_check_typing_complete）与载文流程
（shuffle_and_prepare / handleCommittedText 剩余分支 / handleLoadedText /
handleLoadFailed / handleStartStatus）；生产代码与 QML 一字未动。

Part 2 至此收口：typing_adapter.py 剩余 55 缺失行全部落在本文件范围
（ADR-565 轮全量报告 coverage_adr565_src.txt）。

夹具：TypingService 用真实对象（NoopCharStatsRepository 隔离字符统计写盘，
断言真实状态变化）；完成态的会话通知与载文文档用 MagicMock（只断言委托与
守卫行为）；QTextDocument 用真实对象（离屏，QGuiApplication 由模块级
fixture 提供）；_color_text 空字符更新分支（append 路径 char 为空在真实
service 下不可达）用 MagicMock service 注入单点更新。
"""

from unittest.mock import MagicMock

import pytest
from PySide6.QtGui import (
    QColor,
    QGuiApplication,
    QTextCharFormat,
    QTextCursor,
    QTextDocument,
)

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


def _count(signal) -> list[int]:
    """接住无参信号的发射次数。"""
    seen: list[int] = []
    signal.connect(lambda: seen.append(1))
    return seen


def _prepare_text(adapter: TypingAdapter, service: TypingService, text: str) -> None:
    """已开始会话：设总字数与目标文本。"""
    service.set_total_chars(len(text))
    service.set_plain_doc(text)


# ---------------------------------------------------------------------------
# A. _check_typing_complete 完成态
# ---------------------------------------------------------------------------


def test_complete_not_ready_returns_false():
    adapter = _make_adapter()
    ended = _count(adapter.typingEnded)

    assert adapter._check_typing_complete() is False
    assert ended == []


def test_complete_partial_chars_returns_false():
    adapter, service = _make_started_adapter()
    _prepare_text(adapter, service, "ab")
    service.handle_committed_text("a", 1)
    ended = _count(adapter.typingEnded)

    assert adapter._check_typing_complete() is False
    assert service.state.score_data.char_count == 1
    assert ended == []


def test_complete_full_text_emits_and_locks():
    adapter, service = _make_started_adapter()
    _prepare_text(adapter, service, "ab")
    _attach_doc(adapter, "ab")
    ended = _count(adapter.typingEnded)
    read_only_seen = _count(adapter.readOnlyChanged)
    records: list[dict] = []
    adapter.historyRecordUpdated.connect(lambda r: records.append(r))

    adapter.handleCommittedText("ab", 2)

    assert ended == [1]
    assert len(records) == 1
    assert "slice_index" not in records[0]
    assert adapter._cursor is None
    assert adapter._last_slice_stats is None
    assert service.state.is_read_only is True
    assert service.state.is_started is False
    assert read_only_seen == [1]


def test_complete_slice_mode_snapshots_stats():
    adapter, service = _make_started_adapter()
    _prepare_text(adapter, service, "ab")
    _attach_doc(adapter, "ab")
    adapter._slice_index = 0
    records: list[dict] = []
    adapter.historyRecordUpdated.connect(lambda r: records.append(r))

    adapter.handleCommittedText("ab", 2)

    assert adapter._last_slice_stats is not None
    assert "slowChars" in adapter._last_slice_stats
    assert len(records) == 1
    assert records[0]["slice_index"] == 0


def test_complete_with_session_context_calls_complete_typing():
    ctx = MagicMock()
    adapter, service = _make_started_adapter()
    adapter._session_context = ctx
    _prepare_text(adapter, service, "ab")
    _attach_doc(adapter, "ab")

    adapter.handleCommittedText("ab", 2)

    ctx.complete_typing.assert_called_once()


def test_complete_read_only_already_true_skips_emit():
    """read_only 已是 True 时 set_read_only(True) 返回 False，不再发信号。"""
    adapter, service = _make_started_adapter()
    _prepare_text(adapter, service, "ab")
    service.handle_committed_text("ab", 2)
    service.set_read_only(True)
    ended = _count(adapter.typingEnded)
    read_only_seen = _count(adapter.readOnlyChanged)

    assert adapter._check_typing_complete() is True

    assert ended == [1]
    assert read_only_seen == []
    assert service.state.is_started is False


# ---------------------------------------------------------------------------
# B. shuffle_and_prepare 乱序载文
# ---------------------------------------------------------------------------


def test_shuffle_empty_text_returns_none():
    adapter = _make_adapter(service=_make_service())

    assert adapter.shuffle_and_prepare() is None


def test_shuffle_returns_permutation_and_prepares():
    adapter, service = _make_started_adapter()
    service.set_plain_doc("abcdef")
    service.set_text_title("T")

    result = adapter.shuffle_and_prepare()

    assert result is not None
    shuffled, title = result
    assert sorted(shuffled) == sorted("abcdef")
    assert title == "T"
    # prepare_for_text_load 的副作用：停表、停会话、锁定输入区
    assert service.state.is_started is False
    assert service.state.is_read_only is True
    assert not adapter._second_timer.isActive()


# ---------------------------------------------------------------------------
# C. handleCommittedText 剩余分支
# ---------------------------------------------------------------------------


def test_committed_read_only_is_rejected():
    adapter, service = _make_started_adapter()
    _prepare_text(adapter, service, "ab")
    service.set_read_only(True)
    char_num_seen = _count(adapter.charNumChanged)

    adapter.handleCommittedText("a", 1)

    assert service.state.score_data.char_count == 0
    assert char_num_seen == []


def test_committed_paused_resumes_and_restarts_timer():
    adapter, service = _make_started_adapter()
    _prepare_text(adapter, service, "abcde")
    _attach_doc(adapter, "abcde")
    adapter._set_paused(True)
    assert not adapter._second_timer.isActive()

    adapter.handleCommittedText("a", 1)

    assert adapter._second_timer.isActive()
    assert adapter.is_paused is False
    assert service.state.score_data.char_count == 1


def test_committed_paused_timer_running_keeps_timer():
    adapter, service = _make_started_adapter()
    _prepare_text(adapter, service, "abcde")
    _attach_doc(adapter, "abcde")
    adapter._set_paused(True)
    adapter._second_timer.start()

    adapter.handleCommittedText("a", 1)

    assert adapter._second_timer.isActive()
    assert adapter.is_paused is False
    assert service.state.score_data.char_count == 1


def test_committed_append_empty_char_update_skips_coloring():
    """append 路径里 char 为空的更新不着色。

    真实 service 的 append 路径 char 恒为目标文本的真实字符，不可达；
    用 MagicMock service 注入 (pos, "", False) 单点更新，断言守卫分支。
    """
    service = MagicMock()
    service.state.is_read_only = False
    service.state.is_started = True
    service.handle_committed_text.return_value = ([(0, "", False)], False)
    adapter = _make_adapter(service=service)
    doc = _attach_doc(adapter, "x")

    adapter.handleCommittedText("x", 1)

    assert doc.toHtml().count("background-color") == 0


def test_committed_delete_clears_removed_char_color():
    adapter, service = _make_started_adapter()
    _prepare_text(adapter, service, "abcde")
    doc = _attach_doc(adapter, "abcde")

    adapter.handleCommittedText("abc", 3)
    # 三字同色并进同一个 span，toHtml 只计 1 处；逐字用 _char_bg 断言
    assert _char_bg(doc, 0) == "#808080"
    assert _char_bg(doc, 1) == "#808080"
    assert _char_bg(doc, 2) == "#808080"

    adapter.handleCommittedText("ab", -1)

    assert service.state.score_data.char_count == 2
    assert _char_bg(doc, 0) == "#808080"
    assert _char_bg(doc, 1) == "#808080"
    assert _char_bg(doc, 2) != "#808080"
    # 被删字符改涂 _no_fmt（transparent 背景），灰色只剩 ab 两字一个 span
    assert doc.toHtml().count("#808080") == 1


# ---------------------------------------------------------------------------
# D. handleLoadedText 载文初始化
# ---------------------------------------------------------------------------


def test_loaded_none_doc_is_noop():
    adapter = _make_adapter()

    adapter.handleLoadedText(None)

    assert adapter._rich_doc is None
    assert adapter._cursor is None


def test_loaded_text_initializes_session():
    adapter, service = _make_started_adapter()
    _prepare_text(adapter, service, "ab")
    service.handle_committed_text("ab", 2)
    service.accumulate_key()
    service.accumulate_key()  # clear() 才会归零的量：set_total_chars 不碰它
    adapter._set_paused(True)
    adapter._second_timer.start()
    service.set_read_only(True)
    doc = QTextDocument("hello")
    cursor = QTextCursor(doc)
    cursor.setPosition(0)
    cursor.setPosition(2, QTextCursor.MoveMode.KeepAnchor)
    fmt = QTextCharFormat()
    fmt.setBackground(QColor("gray"))
    cursor.setCharFormat(fmt)
    assert doc.toHtml().count("background-color") == 1
    quick_doc = MagicMock()
    quick_doc.textDocument.return_value = doc
    read_only_seen = _count(adapter.readOnlyChanged)

    adapter.handleLoadedText(quick_doc)

    assert adapter._rich_doc is doc
    assert adapter._cursor is not None
    assert service.state.total_chars == 5
    assert service.state.plain_doc == "hello"
    assert service.state.score_data.char_count == 0
    assert service.state.score_data.key_stroke_count == 0
    assert service.state.is_started is False
    assert service.state.is_read_only is False
    assert adapter.is_paused is False
    assert not adapter._second_timer.isActive()
    assert read_only_seen == [1]
    # 上一轮着色被清除，文本内容不变
    assert doc.toHtml().count("background-color") == 0
    assert doc.toPlainText() == "hello"


def test_loaded_text_already_unlocked_no_emit():
    adapter = _make_adapter()
    service = adapter._typing_service
    doc = QTextDocument("hi")
    quick_doc = MagicMock()
    quick_doc.textDocument.return_value = doc
    read_only_seen = _count(adapter.readOnlyChanged)

    adapter.handleLoadedText(quick_doc)

    assert service.state.total_chars == 2
    assert service.state.plain_doc == "hi"
    assert read_only_seen == []


# ---------------------------------------------------------------------------
# E. handleLoadFailed 载文失败
# ---------------------------------------------------------------------------


def test_load_failed_locked_unlocks_and_emits():
    adapter = _make_adapter()
    service = adapter._typing_service
    _attach_doc(adapter, "abc")
    service.set_read_only(True)
    read_only_seen = _count(adapter.readOnlyChanged)

    adapter.handleLoadFailed()

    assert adapter._cursor is None
    assert service.state.is_read_only is False
    assert read_only_seen == [1]


def test_load_failed_unlocked_no_emit():
    adapter = _make_adapter()
    service = adapter._typing_service
    _attach_doc(adapter, "abc")
    read_only_seen = _count(adapter.readOnlyChanged)

    adapter.handleLoadFailed()

    assert adapter._cursor is None
    assert service.state.is_read_only is False
    assert read_only_seen == []


# ---------------------------------------------------------------------------
# F. handleStartStatus 开始/停止状态机
# ---------------------------------------------------------------------------


def test_start_fresh_starts_timer_and_session():
    ctx = MagicMock()
    adapter = _make_adapter(ctx=ctx)
    service = adapter._typing_service
    service.accumulate_key()
    service.accumulate_key()  # 全新开始时 clear() 归零
    backspace_seen = _count(adapter.backspaceChanged)
    correction_seen = _count(adapter.correctionChanged)

    adapter.handleStartStatus(True)

    assert service.state.is_started is True
    assert service.state.score_data.key_stroke_count == 0
    assert adapter._second_timer.isActive()
    ctx.start_typing.assert_called_once()
    assert backspace_seen == [1]
    assert correction_seen == [1]


def test_start_from_paused_keeps_scores():
    """暂停后恢复不清空已有成绩：clear() 只在全新开始时跑。"""
    adapter, service = _make_started_adapter()
    _prepare_text(adapter, service, "abcde")
    adapter.handleCommittedText("ab", 2)
    assert service.state.score_data.char_count == 2
    adapter._set_paused(True)

    adapter.handleStartStatus(False)  # 停止：保留暂停态与字数
    assert service.state.is_started is False
    assert adapter.is_paused is True
    assert service.state.score_data.char_count == 2
    service.accumulate_key()
    service.accumulate_key()  # 停表后新攒的键数：暂停恢复时 clear() 不跑才保留

    adapter.handleStartStatus(True)  # 从暂停恢复：不清空

    assert service.state.is_started is True
    assert adapter.is_paused is False
    assert service.state.score_data.char_count == 2
    assert service.state.score_data.key_stroke_count == 2


def test_stop_preserves_paused():
    adapter, service = _make_started_adapter()
    adapter.handleStartStatus(False)  # 先停一次，再全新开始，计时器才跑起来
    adapter.handleStartStatus(True)
    assert adapter._second_timer.isActive()
    adapter._set_paused(True)

    adapter.handleStartStatus(False)

    assert service.state.is_started is False
    assert adapter.is_paused is True
    assert not adapter._second_timer.isActive()


def test_stop_twice_runs_elif_branch():
    adapter, service = _make_started_adapter()
    backspace_seen = _count(adapter.backspaceChanged)

    adapter.handleStartStatus(False)
    assert backspace_seen == [1]

    adapter.handleStartStatus(False)  # 已停止时再停：走 elif 分支

    assert backspace_seen == [1, 1]
    assert service.state.is_started is False


def test_start_when_already_started_is_noop():
    adapter, service = _make_started_adapter()
    _prepare_text(adapter, service, "abcde")
    adapter.handleCommittedText("ab", 2)
    backspace_seen = _count(adapter.backspaceChanged)

    adapter.handleStartStatus(True)

    assert service.state.is_started is True
    assert service.state.score_data.char_count == 2
    assert backspace_seen == []


def test_start_status_unlocks_read_only():
    adapter = _make_adapter()
    service = adapter._typing_service
    service.set_read_only(True)
    read_only_seen = _count(adapter.readOnlyChanged)

    adapter.handleStartStatus(False)

    assert service.state.is_read_only is False
    assert read_only_seen == [1]
