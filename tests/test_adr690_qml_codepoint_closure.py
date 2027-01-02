"""ADR-690 收口：QML 用户文本切字走码点口径单点。

JS 字符串 length/charAt/substring 是 UTF-16 码元口径，星平面字
（CJK 扩展 B 起生僻字、emoji）占两码元。探针（旧口径）：字提示
charAt 取到孤立高代理 U+D840、提示永远查不到（字提示正是为生僻
字而设）；上传截断与预览截断在代理对中间切开产孤立代理；等长
替换公共前缀停在共享高代理后、diff 尾段是孤立低代理 U+DC01
上报后端；发文字数把星平面字算两个。本文件用 QJSEngine 实跑
helpers/CodePointText.js 锁死单点语义，并静态锁死五处接线。
"""

from pathlib import Path

import pytest
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QJSEngine

ROOT = Path(__file__).resolve().parents[1]
ASTRAL = "\U00020000"  # CJK 扩展 B
ASTRAL2 = "\U00020001"  # 与 ASTRAL 共享高代理


@pytest.fixture(scope="module")
def engine():
    app = QGuiApplication.instance() or QGuiApplication([])
    eng = QJSEngine()
    source = (ROOT / "src/qml/helpers/CodePointText.js").read_text(encoding="utf-8")
    source = source.replace(".pragma library", "", 1)
    result = eng.evaluate(source)
    assert not result.isError(), result.toString()
    yield eng
    del app


def _eval(engine, expr):
    result = engine.evaluate(expr)
    assert not result.isError(), result.toString()
    return result


def test_code_point_count_matches_python_len(engine):
    for text in ("", "中文打字", ASTRAL * 10, f"中{ASTRAL}文{ASTRAL2}"):
        got = _eval(engine, f"codePointCount({text!r})".replace("'", '"')).toNumber()
        assert got == len(text)


def test_char_at_unit_returns_full_astral_char(engine):
    text = f"中{ASTRAL}文"
    # 码元位置 1 是星平面字起点，2 在代理对内（吸附回起点）
    for pos in (1, 2):
        got = _eval(engine, f'charAtUnit("{text}", {pos})').toString()
        assert got == ASTRAL
    assert _eval(engine, f'charAtUnit("{text}", 0)').toString() == "中"
    assert _eval(engine, f'charAtUnit("{text}", 3)').toString() == "文"
    assert _eval(engine, f'charAtUnit("{text}", 4)').toString() == ""
    assert _eval(engine, f'charAtUnit("{text}", -1)').toString() == ""


def test_truncate_never_splits_surrogate_pair(engine):
    text = "中" * 9 + ASTRAL + "文"
    got = _eval(engine, f'truncateToCodePoints("{text}", 10)').toString()
    assert got == "中" * 9 + ASTRAL
    assert not any(0xD800 <= ord(c) <= 0xDFFF for c in got)
    preview = "中" * 999 + ASTRAL + "尾"
    got = _eval(engine, f'truncateToCodePoints("{preview}", 1000)').toString()
    assert got == "中" * 999 + ASTRAL
    assert _eval(engine, 'truncateToCodePoints("中文", 5)').toString() == "中文"
    assert _eval(engine, 'truncateToCodePoints("中文", 0)').toString() == ""


def test_common_prefix_units_backs_off_pair(engine):
    a, b = f"中{ASTRAL}", f"中{ASTRAL2}"
    prefix = _eval(engine, f'commonPrefixUnits("{a}", "{b}")').toNumber()
    assert prefix == 1  # 只到「中」，不含共享高代理
    assert _eval(engine, 'commonPrefixUnits("中文打", "中文练")').toNumber() == 2
    assert _eval(engine, 'commonPrefixUnits("中文", "中文")').toNumber() == 2
    assert _eval(engine, 'commonPrefixUnits("", "中文")').toNumber() == 0


def test_wiring_surfaces_use_single_point():
    expectations = {
        "src/qml/typing/TypingZitiHint.qml": "CodePointText.charAtUnit(",
        "src/qml/typing/LowerPane.qml": "CodePointText.commonPrefixUnits(",
        "src/qml/typing/TypingShareFormatter.qml": (
            "CodePointText.codePointCount(text)"
        ),
        "src/qml/upload/UploadContentArea.qml": ("CodePointText.truncateToCodePoints("),
        "src/qml/upload/UploadSubmitHandler.qml": (
            "CodePointText.codePointCount(contentText)"
        ),
        "src/qml/helpers/TextSourceBehaviors.js": (
            "CodePointText.truncateToCodePoints("
        ),
    }
    for rel, needle in expectations.items():
        text = (ROOT / rel).read_text(encoding="utf-8")
        assert needle in text, rel
        assert "CodePointText.js" in text, rel
    ziti = (ROOT / "src/qml/typing/TypingZitiHint.qml").read_text(encoding="utf-8")
    assert ".charAt(cursorPos)" not in ziti
