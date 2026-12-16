"""和弦模式（ADR-145）：逻辑击键口径。

绝不用延时/时间窗口检测：逻辑击键只在明确的输入事件边界计数——
物理按键在和弦模式下被抑制，正向由提交按字符数计，退格单独计一次。
"""

from unittest.mock import MagicMock

from src.backend.application.session_context import TypingSessionContext
from src.backend.config.runtime_config import RuntimeConfig
from src.backend.domain.services.char_stats_service import CharStatsService
from src.backend.domain.services.typing_service import TypingService
from src.backend.integration.noop_char_stats_repository import (
    NoopCharStatsRepository,
)
from src.backend.presentation.adapters.typing_adapter import TypingAdapter

DOC = "你好世界"


def _make_adapter(chord: bool) -> tuple[TypingAdapter, TypingService, RuntimeConfig]:
    config = RuntimeConfig()
    config.typing.chord_mode_enabled = chord
    service = TypingService(
        char_stats_service=CharStatsService(repository=NoopCharStatsRepository())
    )
    adapter = TypingAdapter(
        typing_service=service,
        score_gateway=MagicMock(),
        session_context=TypingSessionContext(),
        runtime_config=config,
    )
    service.set_plain_doc(DOC)
    service.set_total_chars(len(DOC))
    service.start()
    return adapter, service, config


def test_logical_key_counts_and_replays():
    service = TypingService()
    service.accumulate_logical_key(3)
    assert service.state.score_data.key_stroke_count == 3
    service.accumulate_logical_key(0)
    service.accumulate_logical_key(-2)
    assert service.state.score_data.key_stroke_count == 3
    assert service.verify_replay()


def test_normal_mode_counts_physical_keys():
    adapter, service, _ = _make_adapter(chord=False)
    adapter.handlePressed()
    adapter.handlePressed()
    adapter.handlePressed()
    adapter.handleCommittedText("你", 1)
    assert service.state.score_data.key_stroke_count == 3
    assert service.state.score_data.char_count == 1
    assert service.verify_replay()


def test_chord_mode_counts_submitted_chars_not_physical_keys():
    adapter, service, _ = _make_adapter(chord=True)
    adapter.handlePressed()
    adapter.handlePressed()
    adapter.handlePressed()
    adapter.handleCommittedText("你", 1)
    assert service.state.score_data.key_stroke_count == 1
    assert service.state.score_data.char_count == 1
    assert service.state.score_data.codeLength == 1.0
    assert service.verify_replay()


def test_chord_mode_multi_char_commit_counts_chars():
    adapter, service, _ = _make_adapter(chord=True)
    for _ in range(5):
        adapter.handlePressed()
    adapter.handleCommittedText("你好世", 3)
    assert service.state.score_data.key_stroke_count == 3
    assert service.state.score_data.char_count == 3
    assert service.verify_replay()


def test_chord_mode_backspace_counts_once():
    adapter, service, _ = _make_adapter(chord=True)
    adapter.handleBackspace()
    assert service.state.score_data.backspace_count == 1
    assert service.state.score_data.key_stroke_count == 1
    assert service.verify_replay()


def test_chord_switch_applies_in_real_time():
    adapter, service, config = _make_adapter(chord=False)
    adapter.handlePressed()
    adapter.handlePressed()
    assert service.state.score_data.key_stroke_count == 2
    config.typing.chord_mode_enabled = True
    adapter.handlePressed()
    adapter.handlePressed()
    assert service.state.score_data.key_stroke_count == 2
    adapter.handleCommittedText("你", 1)
    assert service.state.score_data.key_stroke_count == 3
    assert service.verify_replay()


def test_chord_config_round_trips():
    assert RuntimeConfig().typing.chord_mode_enabled is False
    config = RuntimeConfig._from_dict({"typing": {"chord_mode_enabled": True}})
    assert config.typing.chord_mode_enabled is True
    assert config._to_dict()["typing"]["chord_mode_enabled"] is True
    bad = RuntimeConfig._from_dict({"typing": {"chord_mode_enabled": {}}})
    assert bad.typing.chord_mode_enabled is False
