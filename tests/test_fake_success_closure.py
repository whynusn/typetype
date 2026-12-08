"""ADR-639 假成功收口目标测试。

口径：显式复制动作回 bool 且读回验证，QML 成功反馈只认真落地；
薄弱字两路无服务回失败信号，不再发空成功冒充无记录/空材料。
断言状态不断言文案细节（R5），文案只断言非空中文。
"""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import PySide6.QtGui as qt_gui

from src.backend.presentation.adapters.char_stats_adapter import CharStatsAdapter
from src.backend.presentation.bridge import Bridge

SRC = Path(__file__).resolve().parent.parent / "src"


def _bridge() -> Bridge:
    return Bridge.__new__(Bridge)


class _Clipboard:
    def __init__(self, readback: str | None = None) -> None:
        self._text = ""
        self._readback = readback

    def setText(self, text: str) -> None:  # noqa: N802 - Qt API 名
        self._text = text

    def text(self) -> str:
        return self._text if self._readback is None else self._readback


def _patch_app(monkeypatch, clipboard) -> None:
    fake = SimpleNamespace(
        instance=lambda: object(),
        clipboard=lambda: clipboard,
    )
    monkeypatch.setattr(qt_gui, "QGuiApplication", fake)


def test_copy_empty_text_fails_without_touching_clipboard(monkeypatch) -> None:
    clipboard = _Clipboard()
    _patch_app(monkeypatch, clipboard)
    assert _bridge().copyToClipboard("") is False
    assert clipboard.text() == ""


def test_copy_success_requires_readback_match(monkeypatch) -> None:
    _patch_app(monkeypatch, _Clipboard())
    assert _bridge().copyToClipboard("成绩文本") is True
    # Wayland 焦点不在本窗口时 setText 不落地：读回是旧内容，必须报失败。
    _patch_app(monkeypatch, _Clipboard(readback="旧内容"))
    assert _bridge().copyToClipboard("成绩文本") is False


def test_copy_no_app_or_no_clipboard_fails(monkeypatch) -> None:
    monkeypatch.setattr(
        qt_gui,
        "QGuiApplication",
        SimpleNamespace(instance=lambda: None, clipboard=lambda: _Clipboard()),
    )
    assert _bridge().copyToClipboard("x") is False
    _patch_app(monkeypatch, None)
    assert _bridge().copyToClipboard("x") is False


def test_copy_score_and_aggregate_propagate_result(monkeypatch) -> None:
    bridge = _bridge()
    bridge._build_current_score_plain_text = lambda: "成绩"  # type: ignore[method-assign]
    _patch_app(monkeypatch, _Clipboard())
    assert bridge.copyScoreMessage() is True
    _patch_app(monkeypatch, _Clipboard(readback="旧"))
    assert bridge.copyScoreMessage() is False

    bridge._typing_adapter = MagicMock()
    bridge._typing_adapter.get_aggregate_data.return_value = None
    assert bridge.copyAggregateScore() is False
    bridge._typing_adapter.get_aggregate_data.return_value = ([], 2)
    bridge._typing_adapter.copy_aggregate_score.return_value = ""
    assert bridge.copyAggregateScore() is False
    bridge._typing_adapter.copy_aggregate_score.return_value = "聚合成绩"
    _patch_app(monkeypatch, _Clipboard())
    assert bridge.copyAggregateScore() is True


def test_weak_chars_no_service_emits_failure_not_empty_success() -> None:
    adapter = CharStatsAdapter(char_stats_service=None)
    loaded: list = []
    failed: list[str] = []
    generated: list = []
    practice_failed: list[str] = []
    adapter.weakestCharsLoaded.connect(loaded.append)
    adapter.weakestCharsLoadFailed.connect(failed.append)
    adapter.weakPracticeGenerated.connect(generated.append)
    adapter.weakPracticeFailed.connect(practice_failed.append)

    adapter.loadWeakChars()
    adapter.generateWeakPractice()

    assert loaded == [] and generated == []
    assert len(failed) == 1 and failed[0]
    assert len(practice_failed) == 1 and practice_failed[0]


def test_qml_success_feedback_gated_on_copy_result() -> None:
    anchors = {
        "qml/pages/TypingPage.qml": [
            "if (appBridge.copyScoreMessage())",
            "if (appBridge.copyToClipboard(output))",
        ],
        "qml/pages/TextLoadHubPage.qml": ["!appBridge.copyToClipboard(text)"],
        "qml/typing/HistoryArea.qml": ["var copied = appBridge.copyToClipboard"],
        "qml/typing/TextInfoCard.qml": ["var copied = appBridge.copyToClipboard"],
        "qml/profile/ProfileRecentResults.qml": [
            "var copied = appBridge.copyToClipboard"
        ],
        "qml/weakchars/WeakPracticeGenerator.qml": [
            "materialCopied = bridge.copyToClipboard(practiceText)"
        ],
    }
    for rel, needles in anchors.items():
        text = (SRC / rel).read_text(encoding="utf-8")
        for needle in needles:
            assert needle in text, (rel, needle)
    # 全仓 QML 不得再有丢弃返回值的显式复制调用（注释行除外）。
    for qml in SRC.rglob("*.qml"):
        for line in qml.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if stripped.startswith("//"):
                continue
            if "copyToClipboard(" in stripped or "copyScoreMessage(" in stripped:
                assert (
                    "if (" in stripped
                    or "= appBridge.copy" in stripped
                    or "= bridge.copy" in stripped
                ), (qml, line)
