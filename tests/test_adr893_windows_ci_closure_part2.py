"""ADR-893：Windows CI 收口（二）守卫。

子集字体不得再是 WOFF2 容器（Windows Qt 加载不了，
打字区默认字体静默失败）；退出期良性噪声过滤与
_record 同口径；扫描类测试相对路径不得裸 str()。
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))


def test_subset_fonts_are_real_ttf_not_woff2() -> None:
    for name in (
        "LXGWWenKai-Regular-subset.ttf",
        "HarmonyOS_Sans_SC_Regular-subset.ttf",
    ):
        magic = (ROOT / "resources" / "fonts" / name).read_bytes()[:4]
        assert magic != b"wOF2", f"{name} 是 WOFF2 容器，Windows Qt 加载不了"
        assert magic in (b"\x00\x01\x00\x00", b"true", b"OTTO"), (name, magic)


def test_parse_exit_messages_filters_benign_font_noise() -> None:
    from ui_probe.message_capture import parse_exit_messages

    stderr = (
        "13:00:00 [WARNING] [Qt:default] "
        "QFontDatabase: Cannot find font directory C:/x/lib/fonts.\n"
        "13:00:01 [WARNING] [Qt:qml] Binding loop detected\n"
    )
    found = parse_exit_messages(stderr)
    assert [m.message for m in found] == ["Binding loop detected"]


def test_no_naive_relative_path_str_in_tests() -> None:
    offenders = []
    for path in sorted((ROOT / "tests").glob("*.py")):
        if path.name == Path(__file__).name:
            continue
        text = path.read_text(encoding="utf-8")
        if "str(path.relative_to(" in text or "str(qml.relative_to(" in text:
            offenders.append(path.name)
    assert offenders == []
