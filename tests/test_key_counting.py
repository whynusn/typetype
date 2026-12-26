"""按键计量单一来源测试（Phase 2c）。

计量模型（核查结论，见 ADR-019）：
- 无论按键来自 QML（Windows / Linux X11）还是全局监听器（Wayland evdev /
  macOS），最终都汇入 TypingAdapter 同一组方法：handlePressed（键数）、
  handleBackspace（退格）、recordPunctKey（标点）；文本提交
  handleCommittedText 本身不计键数。
- 因此 Windows 不需要 WH_KEYBOARD_LL 全局钩子：QML 按键路径可用时再挂
  全局钩子会使同一物理键走两条路重复计数。

本文件锁死该不变式：监听器按键恰好 +1 键、提交不计键、退格 +1 退格 +1 键、
修饰键忽略。"""

from unittest.mock import MagicMock

from PySide6.QtCore import QObject, Signal

from src.backend.application.gateways.score_gateway import ScoreGateway
from src.backend.domain.services.char_stats_service import CharStatsService
from src.backend.domain.services.typing_service import TypingService
from src.backend.integration.noop_char_stats_repository import NoopCharStatsRepository
from src.backend.ports.key_codes import KeyCodes
from src.backend.presentation.adapters.char_stats_adapter import CharStatsAdapter
from src.backend.presentation.adapters.text_adapter import TextAdapter
from src.backend.presentation.adapters.typing_adapter import TypingAdapter
from src.backend.presentation.bridge import Bridge


class DummyListener(QObject):
    keyPressed = Signal(int, str)


def _make_adapter() -> TypingAdapter:
    typing_service = TypingService(
        char_stats_service=CharStatsService(repository=NoopCharStatsRepository())
    )
    return TypingAdapter(
        typing_service=typing_service,
        score_gateway=MagicMock(spec=ScoreGateway),
    )


def _make_bridge(typing_adapter: TypingAdapter) -> Bridge:
    return Bridge(
        typing_adapter=typing_adapter,
        text_adapter=MagicMock(spec=TextAdapter),
        char_stats_adapter=MagicMock(spec=CharStatsAdapter),
        key_listener=DummyListener(),
    )


def test_listener_key_counts_exactly_once():
    adapter = _make_adapter()
    bridge = _make_bridge(adapter)
    adapter.handleStartStatus(True)
    bridge.setLowerPaneFocused(True)
    bridge.on_key_received(65, "kbd0")
    bridge.on_key_received(65, "kbd0")
    assert adapter.score_data.key_stroke_count == 2


def test_text_commit_does_not_count_keys():
    adapter = _make_adapter()
    adapter._typing_service.set_plain_doc("你好世界")
    adapter._typing_service.set_total_chars(4)
    adapter.handleStartStatus(True)
    adapter.handleCommittedText("你", 1)
    assert adapter.score_data.key_stroke_count == 0
    adapter.handlePressed()
    assert adapter.score_data.key_stroke_count == 1


def test_listener_backspace_counts_backspace_and_key():
    adapter = _make_adapter()
    bridge = _make_bridge(adapter)
    adapter.handleStartStatus(True)
    bridge.setLowerPaneFocused(True)
    bridge.on_key_received(KeyCodes.EVDEV_BACKSPACE, "kbd0")
    assert adapter.score_data.backspace_count == 1
    assert adapter.score_data.key_stroke_count == 1


def test_listener_modifier_key_ignored():
    adapter = _make_adapter()
    bridge = _make_bridge(adapter)
    adapter.handleStartStatus(True)
    bridge.setLowerPaneFocused(True)
    bridge.on_key_received(KeyCodes.EVDEV_LEFT_SHIFT, "kbd0")
    assert adapter.score_data.key_stroke_count == 0
    assert adapter.score_data.backspace_count == 0
