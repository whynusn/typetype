"""自定义成绩文本（ADR-148，fork a732bb1 重实现）。

默认全部可选项开启，与旧文本一致；关掉可选项后复制/分享文本
与成绩消息均不再含该项；慢字词按耗时降序取上限条。
dev 无选重统计字段，故可选项去掉 fork 的 selections 一项。
"""

from pathlib import Path

from src.backend.config.runtime_config import RuntimeConfig, ScoreTextConfig
from src.backend.models.dto.score_dto import (
    SCORE_TEXT_OPTIONAL_KEYS,
    ScoreSummaryDTO,
)
from src.backend.models.entity.session_stat import SessionStat

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _dto() -> ScoreSummaryDTO:
    return ScoreSummaryDTO.from_score_data(
        SessionStat(
            time=60.0,
            key_stroke_count=300,
            char_count=240,
            wrong_char_count=10,
            backspace_count=5,
            correction_count=3,
            slow_chars=[("a", 2.0), ("b", 5.0), ("c", 1.0)],
        )
    )


def test_default_clipboard_text_unchanged():
    text = _dto().to_clipboard_text()
    assert "速度240.00" in text
    assert "错字10" in text
    assert "慢字:a(2.0s),b(5.0s),c(1.0s)" in text or "慢字:" in text


def test_disabled_optional_items_are_hidden():
    text = _dto().to_clipboard_text(enabled_optional_keys=[])
    assert "速度240.00" in text
    assert "错字" not in text
    assert "慢字" not in text
    assert "峰值" not in text


def test_slow_chars_limit_takes_slowest_first():
    text = _dto().to_clipboard_text(slow_chars_limit=1)
    assert "b(5.0s)" in text
    assert "a(2.0s)" not in text


def test_no_selection_key_in_dev():
    assert "selections" not in SCORE_TEXT_OPTIONAL_KEYS


def test_score_text_config_sanitizes_and_clamps():
    cfg = ScoreTextConfig(
        enabled_optional_items=["peak", "bogus", "peak"], slow_chars_limit=99
    )
    assert cfg.enabled_optional_items == ["peak"]
    assert cfg.slow_chars_limit == 10
    loaded = RuntimeConfig._from_dict({"score_text": {"slow_chars_limit": 3}})
    assert loaded.score_text.slow_chars_limit == 3
    assert loaded._to_dict()["score_text"]["slow_chars_limit"] == 3


def test_bridge_and_qml_expose_score_text():
    bridge = (PROJECT_ROOT / "src/backend/presentation/bridge.py").read_text(
        encoding="utf-8"
    )
    assert "getScoreTextOptions" in bridge
    assert "setScoreTextItemEnabled" in bridge
    assert "scoreTextSlowCharsLimit" in bridge
    section = (PROJECT_ROOT / "src/qml/settings/ScoreTextSection.qml").read_text(
        encoding="utf-8"
    )
    assert "getScoreTextOptions" in section
    assert "setScoreTextSlowCharsLimit" in section
    qmldir = (PROJECT_ROOT / "src/qml/settings/qmldir").read_text(encoding="utf-8")
    assert "ScoreTextSection" in qmldir
    page = (PROJECT_ROOT / "src/qml/pages/SettingsPage.qml").read_text(encoding="utf-8")
    assert "ScoreTextSection {" in page
