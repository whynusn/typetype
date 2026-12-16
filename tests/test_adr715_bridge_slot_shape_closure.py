"""ADR-715：Bridge Slot / 打字身份直达面形状收口。

探针：setTextId(None/list) `> 0` 裸崩、True/3.7/10**30 照单
驻留且 textId 属性 emit 溢出；setCursorPos(None/巨数) 灌入
状态、cursorPosChanged emit OverflowError；download 版本
None/list/十万字直达 worker；setTextTitle None/十万字驻留；
handleCommittedText None 让 normalize 裸崩；成绩项 unhashable
键裸崩、slow limit 非法 int() 裸崩；"false" 字符串当真启动
计时/置焦点。
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QObject

from src.backend.application.gateways.score_gateway import ScoreGateway
from src.backend.application.session_context import TypingSessionContext
from src.backend.domain.services.typing_service import TypingService
from src.backend.domain.typing_events import (
    CursorMoved,
    PlainDocSet,
    ReadOnlySet,
    TextIdSet,
    TextTitleSet,
    TotalCharsSet,
    apply_event,
)
from src.backend.presentation.adapters.update_adapter import UpdateAdapter
from src.backend.presentation.bridge import Bridge
from src.backend.utils.safe_numbers import (
    MAX_QT_INT,
    clean_bounded_text,
    clean_cursor_position,
    clean_text_id,
)

HUGE = "x" * 100_000


def _bridge():
    bridge = Bridge.__new__(Bridge)
    QObject.__init__(bridge)
    bridge._typing_adapter = MagicMock()
    bridge._update_adapter = MagicMock()
    bridge._text_id = 7
    bridge._lower_pane_focused = False
    bridge._update_available = False
    bridge._update_version = ""
    return bridge


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (5, 5),
        (5.0, 5),
        (MAX_QT_INT, MAX_QT_INT),
        (0, 0),
        (-1, 0),
        (True, 0),
        (3.7, 0),
        (10**30, 0),
        (None, 0),
        ([1], 0),
        ("5", 0),
        (float("nan"), 0),
        (float("inf"), 0),
    ],
)
def test_clean_text_id(value, expected):
    assert clean_text_id(value) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (0, 0),
        (42, 42),
        (42.0, 42),
        (-1, 0),
        (True, 0),
        (None, 0),
        ([1], 0),
        (10**30, MAX_QT_INT),
        (3.7, 0),
    ],
)
def test_clean_cursor_position(value, expected):
    assert clean_cursor_position(value) == expected


def test_clean_bounded_text():
    assert clean_bounded_text("abc", 512) == "abc"
    assert clean_bounded_text(HUGE, 512) == "x" * 512
    assert clean_bounded_text(None, 512) == ""
    assert clean_bounded_text(["a"], 512) == ""


@pytest.mark.parametrize("bad", [None, [1], True, 3.7, 10**30, -2])
def test_bridge_set_text_id_poison_clears(bad):
    bridge = _bridge()
    bridge.setTextId(bad)
    assert bridge._text_id == 0
    bridge._typing_adapter.setTextId.assert_called_once_with(None)


def test_bridge_set_text_id_legal():
    bridge = _bridge()
    bridge.setTextId(123)
    assert bridge._text_id == 123
    bridge._typing_adapter.setTextId.assert_called_once_with(123)


@pytest.mark.parametrize("bad", [None, [1], True, -5])
def test_bridge_set_cursor_pos_poison_zero(bad):
    bridge = _bridge()
    bridge.setCursorPos(bad)
    bridge._typing_adapter.setCursorPosition.assert_called_once_with(0)


def test_bridge_set_cursor_pos_huge_saturates():
    bridge = _bridge()
    bridge.setCursorPos(10**30)
    bridge._typing_adapter.setCursorPosition.assert_called_once_with(MAX_QT_INT)


@pytest.mark.parametrize("bad", [None, ["1"], "", "  ", "v" + "9" * 200])
def test_bridge_download_poison_rejected(bad):
    bridge = _bridge()
    seen = []
    bridge.updateStatusChanged.connect(seen.append)
    bridge.downloadAndInstallUpdate(bad)
    bridge._update_adapter.download_and_install.assert_not_called()
    assert seen == ["error:更新版本无效"]


def test_bridge_download_legal():
    bridge = _bridge()
    bridge.downloadAndInstallUpdate("v1.2.3")
    bridge._update_adapter.download_and_install.assert_called_once_with("v1.2.3")


def test_bridge_title_bounded():
    bridge = _bridge()
    bridge.setTextTitle(HUGE)
    bridge._typing_adapter.setTextTitle.assert_called_once_with("x" * 512)
    bridge.setTextTitle(None)
    bridge._typing_adapter.setTextTitle.assert_called_with("")


def test_bridge_bool_slots_reject_strings():
    bridge = _bridge()
    bridge.setLowerPaneFocused("false")
    assert bridge._lower_pane_focused is False
    bridge.setLowerPaneFocused(True)
    assert bridge._lower_pane_focused is True
    bridge.handleStartStatus("false")
    bridge._typing_adapter.handleStartStatus.assert_not_called()
    bridge.handleStartStatus(True)
    bridge._typing_adapter.handleStartStatus.assert_called_once_with(True)


def test_bridge_committed_non_str_ignored():
    bridge = _bridge()
    bridge.handleCommittedText(None, 1)
    bridge._typing_adapter.handleCommittedText.assert_not_called()


def test_bridge_score_item_unhashable():
    bridge = _bridge()
    assert bridge.isScoreTextItemEnabled(["k"]) is False
    bridge.setScoreTextItemEnabled(["k"], True)
    bridge.setScoreTextItemEnabled("peak", "false")
    bridge._typing_adapter.set_score_text_item_enabled.assert_not_called()


def test_bridge_on_key_poison_ignored():
    bridge = _bridge()
    bridge._lower_pane_focused = True
    bridge.on_key_received(None, "dev")
    bridge.on_key_received(True, "dev")
    bridge._typing_adapter.handlePressed.assert_not_called()


def test_bridge_update_check_poison():
    bridge = _bridge()
    seen = []
    bridge.updateCheckFinished.connect(lambda *a: seen.append(a))
    bridge._on_update_check_finished("yes", ["v"], None)
    assert bridge._update_available is False
    assert bridge._update_version == ""
    assert seen == [(False, "", "")]


def test_bridge_request_load_poison():
    bridge = _bridge()
    bridge.requestLoadText(None)
    bridge.requestLoadText(HUGE)
    bridge._typing_adapter.is_slice_mode.assert_not_called()


def test_service_identity_closure():
    service = TypingService()
    service.set_text_id(10**30)
    assert service.state.text_id is None
    service.set_text_id(9)
    assert service.state.text_id == 9
    service.set_cursor_position(None)
    assert service.state.cursor_position == 0
    service.set_text_title(HUGE)
    assert len(service.state.text_title) == 512
    service.set_plain_doc(None)
    assert service.state.plain_doc == ""
    service.set_total_chars([3])
    assert service.state.total_chars == 0
    service.set_total_chars(10**30)
    assert service.state.total_chars == 10**15


def test_event_replay_poison():
    service = TypingService()
    state = service.state
    apply_event(state, TextIdSet(text_id=True))
    assert state.text_id is None
    apply_event(state, TextTitleSet(title=None))
    assert state.text_title == ""
    apply_event(state, CursorMoved(position=-3))
    assert state.cursor_position == 0
    apply_event(state, PlainDocSet(text=["x"]))
    assert state.plain_doc == ""
    apply_event(state, ReadOnlySet(read_only="false"))
    assert state.is_read_only is False
    apply_event(state, TotalCharsSet(total=True))
    assert state.total_chars == 0


def test_session_context_text_id():
    context = TypingSessionContext()
    context.set_text_id(10**30)
    assert context._text_id is None
    context.set_text_id(4)
    assert context._text_id == 4


def test_score_gateway_poison():
    gateway = ScoreGateway(MagicMock())
    assert gateway.is_score_text_item_enabled(["k"]) is False
    gateway.set_score_text_item_enabled(["k"], True)
    gateway.set_score_text_item_enabled("peak", "false")
    gateway.update_score_text_config(slow_chars_limit="x")
    assert gateway.slow_chars_limit == 10
    gateway.update_score_text_config(slow_chars_limit=10**30)
    assert gateway.slow_chars_limit == 10
    gateway.update_score_text_config(enabled_optional_items=[["peak"], "peak"])
    assert gateway.enabled_optional_items == ["peak"]


def test_update_adapter_version_key():
    assert UpdateAdapter._version_key("v1.2.3") == "1.2.3"
    assert UpdateAdapter._version_key(["1"]) == ""
    assert UpdateAdapter._version_key("v" + "9" * 200) == ""
    assert UpdateAdapter._version_key(None) == ""
