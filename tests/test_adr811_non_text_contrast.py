"""ADR-811：非文字对比度收口（WCAG 1.4.11 下限 3:1）。

盘点实证（相对亮度公式，浅底 #f3f3f3 / 深底 #202020 为最差底）：
- 输入族底边：TextField/TextArea/SpinBox 走 textControlBorderColor
  （浅 alpha 0.45 = 3.30、深 alpha 0.54 = 5.68）已达标；唯独
  ComboBox 走 controlBottomBorderColor（浅 alpha 0.16 = 1.45、
  深 alpha 0.03 = 1.01），边界几乎不可见——src 15 处 ComboBox
  全受影响，且聚焦时底边无任何状态变化。
- 其余必需非文字信息已达标：CheckBox/RadioButton/Switch 未选边框
  controlBorderStrongColor（浅 5.70 / 深 6.76）、Slider 轨道
  controlStrongColor（浅 3.25 / 深 5.13）、焦点环 focusBorderOuter
  2px（浅 alpha 0.8956 / 深纯白）、选中指示条与图表系列 primary/
  systemCritical（>=3，ADR-809 后）、ScrollBar 滑块
  controlStrongColor、图标 textSecondaryColor（浅 5.70 / 深 6.76）。

决策：ComboBox 底边与输入族对齐 textControlBorderColor，聚焦走
primary + 高 2（可编辑时内层 frameless TextField 聚焦指示同款
primary，两条路径都覆盖）。例外（不改，理由记 ADR-811）：Button
边框/底边是 Fluent 深度装饰，按钮由文字标签标识、非必需边界；
卡片边框/分隔线/图表网格线是装饰；禁用态属 WCAG 非活动例外。
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIGHT_BG = (243.0, 243.0, 243.0)  # #f3f3f3
DARK_BG = (32.0, 32.0, 32.0)  # #202020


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


def _alpha_token(theme: str, name: str) -> tuple[tuple[float, float, float], float]:
    m = re.search(
        rf"property color {name}: Qt\.alpha\(\"#([0-9a-fA-F]{{6}})\", ([\d.]+)\)",
        _read(f"RinUI/themes/{theme}.qml"),
    )
    assert m, (theme, name)
    hexpart = m.group(1)
    rgb = tuple(float(int(hexpart[i : i + 2], 16)) for i in (0, 2, 4))
    return rgb, float(m.group(2))  # type: ignore[return-value]


def _token_contrast(theme: str, name: str, bg) -> float:
    fg, alpha = _alpha_token(theme, name)
    blended = tuple(fg[i] * alpha + bg[i] * (1 - alpha) for i in range(3))
    return _cr(blended, bg)


def test_input_family_bottom_border_at_least_3_to_1():
    # 输入族共用令牌两主题都过 1.4.11 下限
    assert _token_contrast("light", "textControlBorderColor", LIGHT_BG) >= 3.0
    assert _token_contrast("dark", "textControlBorderColor", DARK_BG) >= 3.0
    # 旧 ComboBox 令牌两主题都不过——回归时先在这里暴露
    assert _token_contrast("light", "controlBottomBorderColor", LIGHT_BG) < 3.0
    assert _token_contrast("dark", "controlBottomBorderColor", DARK_BG) < 3.0


def test_combobox_bottom_indicator_aligned_with_input_family():
    qml = _read("RinUI/components/BasicInput/ComboBox.qml")
    assert "colors.controlBottomBorderColor" not in qml
    assert (
        "color: root.activeFocus ? Theme.currentTheme.colors.primaryColor"
        " : Theme.currentTheme.colors.textControlBorderColor" in qml
    )
    assert "borderWidth * 2" in qml  # 聚焦高 2，与 TextField 同族
    # 同族三件套的底边令牌不变（对齐的参照系本身不许漂移）
    for rel in (
        "RinUI/components/Text/TextField.qml",
        "RinUI/components/Text/TextArea.qml",
        "RinUI/components/Text/SpinBox.qml",
    ):
        assert "textControlBorderColor" in _read(rel), rel


def test_strong_border_and_slider_track_at_least_3_to_1():
    for theme, bg in (("light", LIGHT_BG), ("dark", DARK_BG)):
        assert _token_contrast(theme, "controlBorderStrongColor", bg) >= 3.0
        assert _token_contrast(theme, "controlStrongColor", bg) >= 3.0
        assert _token_contrast(theme, "textSecondaryColor", bg) >= 3.0
    # 强边框确实挂在未选态三件套上，轨道确实挂在 Slider/ScrollBar 上
    for rel in (
        "RinUI/components/BasicInput/CheckBox.qml",
        "RinUI/components/BasicInput/RadioButton.qml",
        "RinUI/components/BasicInput/Switch.qml",
    ):
        assert "controlBorderStrongColor" in _read(rel), rel
    assert "controlStrongColor" in _read("RinUI/components/BasicInput/Slider.qml")
    assert "controlStrongColor" in _read("RinUI/components/ScrollBar.qml")


def test_focus_ring_outer_at_least_3_to_1_and_2px():
    assert _token_contrast("light", "focusBorderOuter", LIGHT_BG) >= 3.0
    dark = _read("RinUI/themes/dark.qml")
    assert 'property color focusBorderOuter: "#ffffff"' in dark
    assert _cr((255.0, 255.0, 255.0), DARK_BG) >= 3.0
    indicator = _read("RinUI/components/FocusIndicator.qml")
    assert "border.width: 2" in indicator
    assert "focusBorderOuter" in indicator


def test_primary_indicator_at_least_3_to_1():
    # 选中指示条（Segmented/Navigation/条目行）与聚焦底边共用 primary
    m = re.search(
        r'property color primaryColor: "#([0-9a-f]{6})"',
        _read("RinUI/themes/utils.qml"),
    )
    assert m
    hexpart = m.group(1)
    rgb = tuple(float(int(hexpart[i : i + 2], 16)) for i in (0, 2, 4))
    assert _cr(rgb, LIGHT_BG) >= 3.0  # type: ignore[arg-type]
    assert "primaryColor" in _read("RinUI/components/Indicator.qml")
