"""ADR-806：上栏字符状态不只靠颜色（错字下划线 + 主题配色对比度）。

探针实证：此前正确字 gray 底、错字 red 底，两主题共用——与主题
文字色（浅 #1b1b1b / 深 #ffffff）对比度浅 4.36/4.31、深
3.95/4.00，均低于 WCAG AA 正文 4.5；两底色相对亮度差仅
0.0033，对/错只靠色相区分，红绿色觉异常下红底近灰难分。

决策：配色按主题分开（错字取 RinUI systemCritical 令牌值，正确
字保留中性灰语义），错字加下划线作非颜色线索；适配层登记已着色
位置，QML 启动/主题切换经 setDarkMode 同步并重着色。
"""

from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PySide6.QtGui import QColor, QGuiApplication, QTextCursor, QTextDocument

from src.backend.domain.services.char_stats_service import CharStatsService
from src.backend.domain.services.typing_service import TypingService
from src.backend.integration.noop_char_stats_repository import (
    NoopCharStatsRepository,
)
from src.backend.presentation.adapters.typing_adapter import (
    TypingAdapter,
    char_state_formats,
)

ROOT = Path(__file__).resolve().parents[1]

# RinUI 主题文字色（light.qml / dark.qml textColor）
_TEXT_COLOR = {False: "#1b1b1b", True: "#ffffff"}


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    app = QGuiApplication.instance() or QGuiApplication([])
    yield app


def _luminance(color: QColor) -> float:
    def lin(v: int) -> float:
        v = v / 255.0
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4

    return (
        0.2126 * lin(color.red())
        + 0.7152 * lin(color.green())
        + 0.0722 * lin(color.blue())
    )


def _ratio(fg: QColor, bg: QColor) -> float:
    hi, lo = sorted((_luminance(fg), _luminance(bg)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def _make_adapter() -> TypingAdapter:
    service = TypingService(
        char_stats_service=CharStatsService(repository=NoopCharStatsRepository())
    )
    return TypingAdapter(typing_service=service, score_gateway=MagicMock())


def _char_format(doc: QTextDocument, pos: int):
    cursor = QTextCursor(doc)
    cursor.setPosition(pos + 1)
    return cursor.charFormat()


def test_char_state_contrast_meets_aa_both_themes():
    for dark, text_hex in _TEXT_COLOR.items():
        correct_fmt, error_fmt = char_state_formats(dark)
        text = QColor(text_hex)
        # 已打字符是正文，对比度须过 WCAG AA 4.5（旧 gray/red 两主题全不过）
        assert _ratio(text, correct_fmt.background().color()) >= 4.5
        assert _ratio(text, error_fmt.background().color()) >= 4.5
        # 下划线是非颜色线索，本身对错字底色也要看得见（非文本 3.0）
        assert _ratio(error_fmt.underlineColor(), error_fmt.background().color()) >= 3.0


def test_error_char_has_underline_correct_does_not():
    for dark in (False, True):
        correct_fmt, error_fmt = char_state_formats(dark)
        assert error_fmt.fontUnderline() is True
        assert correct_fmt.fontUnderline() is False
    # dark 只认严格 True，毒化值回浅色口径不裸崩
    assert char_state_formats("yes")[0].background().color() == (
        char_state_formats(False)[0].background().color()
    )


def test_set_dark_mode_recolors_colored_chars():
    adapter = _make_adapter()
    doc = QTextDocument("山重水复")
    adapter._rich_doc = doc
    adapter._cursor = QTextCursor(doc)
    adapter._typing_service.set_plain_doc("山重水复")
    adapter._colored = {0: False, 1: True}
    adapter._color_char_at(0, adapter._correct_fmt)
    adapter._color_char_at(1, adapter._error_fmt)
    light_error_bg = _char_format(doc, 1).background().color().name()

    adapter.setDarkMode(True)

    dark_correct, dark_error = char_state_formats(True)
    assert _char_format(doc, 0).background().color() == (
        dark_correct.background().color()
    )
    assert _char_format(doc, 1).background().color() == (
        dark_error.background().color()
    )
    assert _char_format(doc, 1).background().color().name() != light_error_bg
    assert _char_format(doc, 1).fontUnderline() is True
    # 未登记位置不动
    assert _char_format(doc, 2).fontUnderline() is False

    # 非 bool 与等值不派发：主题保持深色
    adapter.setDarkMode("dark")
    adapter.setDarkMode(True)
    assert adapter._dark_mode is True
    adapter.setDarkMode(False)
    assert _char_format(doc, 1).background().color().name() == light_error_bg


def test_clear_formatting_drops_colored_registry():
    adapter = _make_adapter()
    doc = QTextDocument("山重")
    adapter._rich_doc = doc
    adapter._cursor = QTextCursor(doc)
    adapter._colored = {0: True}
    adapter._clear_formatting()
    assert adapter._colored == {}
    adapter._colored = {0: False}
    adapter.handleLoadFailed()
    assert adapter._colored == {}


def test_qml_syncs_dark_mode_on_start_and_theme_change():
    sync = (ROOT / "src/qml/typing/TypingBridgeSync.qml").read_text(encoding="utf-8")
    assert "signal darkModeRequested(bool dark)" in sync
    assert "Component.onCompleted: _emitDarkMode()" in sync
    assert "function onCurrentThemeChanged()" in sync
    page = (ROOT / "src/qml/pages/TypingPage.qml").read_text(encoding="utf-8")
    assert "onDarkModeRequested: function(dark)" in page
    assert "appBridge.setDarkMode(dark)" in page
    bridge = (ROOT / "src/backend/presentation/bridge.py").read_text(encoding="utf-8")
    assert "def setDarkMode(self, dark: bool)" in bridge
