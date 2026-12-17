"""ADR-809：文字对比度收口（浅色主题徽章/强调/系统色过 AA）。

盘点实证（WCAG 相对亮度公式，浅底 #f3f3f3 为最差底）：
- 信任/权利/新鲜度/分段徽章文字色 = 系统色/primary，底 = 同色
  16-18% tint：成功 3.82、警告 3.73、错误 3.86、primary 3.72，
  Caption 小字全部低于 AA 正文 4.5。
- primary 作普通文字在行悬停底（subtleSecondary）上 4.33。
- systemNeutral 纯文字 2.99、白字填充 3.32。
- textTertialyColor alpha 0.4458 仅 3.25（只够图形下限）。
深色主题同口径全部 >=4.79，不动。

决策：浅色系统色按 0.85 等比加深（中性 #6e6e6e）、三级文字
alpha 提到 0.55、textAccentColor 改为 primary.darker(1.18)
（填充仍用 primaryColor），src 全部 Text 元素的主色文字迁到
textAccentColor；图标/边框/填充是图形与非文本（3:1 已过），
继续用 primaryColor。
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def _lum(rgb: tuple[float, float, float]) -> float:
    def f(c: float) -> float:
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (f(x) for x in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _cr(a: tuple[float, float, float], b: tuple[float, float, float]) -> float:
    la, lb = _lum(a), _lum(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def _hx(s: str) -> tuple[float, float, float]:
    return tuple(float(int(s[i : i + 2], 16)) for i in (1, 3, 5))  # type: ignore[return-value]


def _blend(fg, alpha: float, bg):
    return tuple(fg[i] * alpha + bg[i] * (1 - alpha) for i in range(3))


def _token(theme: str, name: str) -> str:
    m = re.search(rf"property color {name}: (.+)", theme)
    assert m, name
    return m.group(1).strip()


def test_light_system_colors_pass_on_badge_tint_and_fill():
    light = _read("RinUI/themes/light.qml")
    base = _hx("#f3f3f3")  # backgroundColor，最差浅底
    for name in (
        "systemSuccessColor",
        "systemCautionColor",
        "systemCriticalColor",
        "systemNeutralColor",
    ):
        col = _hx(_token(light, name).strip('"'))
        # 徽章文字：底是同色 18% tint（盘点最大 alpha）。中性色
        # 不作 tint 徽章文字（只作 InfoBadge 实心填充与图标），
        # 只验纯文字与填充两头。
        if name != "systemNeutralColor":
            assert _cr(col, _blend(col, 0.18, base)) >= 4.5, name
        # 纯文字与白字填充（InfoBadge 实心）
        assert _cr(col, base) >= 4.5, name
        assert _cr(_hx("#ffffff"), col) >= 4.5, name


def test_light_text_tokens_pass_aa():
    light = _read("RinUI/themes/light.qml")
    base = _hx("#f3f3f3")
    hover = _blend((0, 0, 0), 0.0373, base)  # subtleSecondaryColor
    # 次要/三级文字（alpha 黑）
    for name in ("textSecondaryColor", "textTertialyColor"):
        m = re.search(r'Qt\.alpha\("#000000", ([\d.]+)\)', _token(light, name))
        assert m, name
        fg = _blend((0, 0, 0), float(m.group(1)), base)
        assert _cr(fg, base) >= 4.5, name
    # 强调文字：primary #605ed2 darker(1.18) = #5150b2（探针实证）
    assert "Qt.color(primaryColor).darker(1.18)" in _token(light, "textAccentColor")
    accent = _hx("#5150b2")
    assert _cr(accent, base) >= 4.5
    assert _cr(accent, hover) >= 4.5
    # 新鲜度「随机」徽章：文字 textAccent、底 primary 16% tint
    assert _cr(accent, _blend(_hx("#605ed2"), 0.16, base)) >= 4.5


def test_dark_theme_pairs_still_pass():
    dark = _read("RinUI/themes/dark.qml")
    base = _hx("#2c2c2c")  # backgroundAcrylicColor，最差深底
    for name in (
        "systemSuccessColor",
        "systemCautionColor",
        "systemCriticalColor",
        "systemNeutralColor",
    ):
        col = _hx(_token(dark, name).strip('"'))
        if name != "systemNeutralColor":  # 同浅色：中性不作 tint 徽章文字
            assert _cr(col, _blend(col, 0.18, base)) >= 4.5, name
        assert _cr(_hx("#000000"), col) >= 4.5, name  # textOnAccent 深色为黑
    # 深色 primary = #605ed2 lighter(1.6).darker(1.2) = #a3a3d4（探针实证）
    assert _token(dark, "textAccentColor") == "primaryColor"
    assert _cr(_hx("#a3a3d4"), base) >= 4.5


def test_no_text_element_uses_primary_color():
    # src 全部 Text 元素的主色文字必须走 textAccentColor；
    # 图标/边框/填充（图形 3:1 已过）不在此列。
    offenders = []
    for p in sorted((ROOT / "src/qml").rglob("*.qml")):
        lines = p.read_text(encoding="utf-8").splitlines()
        for i, line in enumerate(lines):
            if "colors.primaryColor" not in line:
                continue
            if not line.strip().startswith("color:"):
                continue
            elem = "?"
            for j in range(i, -1, -1):
                m = re.match(r"\s*([A-Z]\w*(?:\.\w+)?)\s*\{", lines[j])
                if m:
                    elem = m.group(1)
                    break
            if elem == "Text":
                offenders.append(f"{p.relative_to(ROOT)}:{i + 1}")
    assert offenders == []


def test_badge_text_sites_use_accent_token():
    panel = _read("src/qml/components/RepoEntriesPanel.qml")
    # 新鲜度随机徽章文字走 textAccent，tint 底仍是 freshColor
    assert 'parent.fr === "on_demand"' in panel
    assert "colors.textAccentColor" in panel
    badge = _read("RinUI/components/StatusAndInfo/InfoBadge.qml")
    # 非实心 Info 徽章文字走 textAccent，其余 severity 用系统色
    assert "severity === Severity.Info" in badge
    assert "colors.textAccentColor" in badge


def test_char_state_underline_follows_critical_token():
    light = _read("RinUI/themes/light.qml")
    critical = _token(light, "systemCriticalColor").strip('"')
    adapter = _read("src/backend/presentation/adapters/typing_adapter.py")
    # ADR-806 错字下划线取 systemCriticalColor 令牌值，须同步加深
    assert f'"{critical}"' in adapter
    assert _cr(_hx(critical), _hx("#fde7e9")) >= 4.5
