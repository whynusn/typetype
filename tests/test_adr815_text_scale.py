"""ADR-815：界面文字大小落地（WCAG 1.4.4 文字缩放残差收口）。

盘点实证：字阶集中在 RinUI themes/light|dark 的 typography
（12–68px 固定值），Text/TextField/TextArea/ComboBox 等全仓
文字都经字阶取字号，但无应用内缩放设置——界面文字放大只能
靠 OS 显示缩放（ADR-814 记为 1.4.4 部分达标残差）。硬编码
14px 只有 6 处：跟打上/下栏 2 处是跟打字号初值（有自己的
Ctrl+加/减 8–72，不归界面档位管），其余 4 处（薄弱字/导入
预览正文、导航量宽）此前不随任何缩放走。

决策：ui.text_scale 持久化（档位 1.0/1.25/1.5/2.0，合法
数值吸附最近档、毒化回默认）+ ThemeManager get/set 槽与
textScaleChanged 信号 + theme.qml 启动/信号同步
Utils.textScale + 两主题字阶乘倍率 + 外观设置「界面文字
大小」下拉 + 4 处硬编码 14 改走 bodySize。
"""

from __future__ import annotations

import math
import re
from pathlib import Path

import pytest
from PySide6.QtCore import QObject

import RinUI.core.theme as rin_theme
from RinUI.core.config import (
    DEFAULT_CONFIG,
    TEXT_SCALE_STEPS,
    clean_text_scale,
    clean_ui_config,
)
from RinUI.core.theme import ThemeManager
from src.backend.config.runtime_config import clean_ui_section

ROOT = Path(__file__).resolve().parents[1]


def test_config_default_and_cleaning():
    assert DEFAULT_CONFIG["text_scale"] == 1.0
    assert TEXT_SCALE_STEPS == (1.0, 1.25, 1.5, 2.0)
    for step in TEXT_SCALE_STEPS:
        assert clean_text_scale(step) == step
        cleaned = clean_ui_config({"text_scale": step}, DEFAULT_CONFIG)
        assert cleaned["text_scale"] == step
    # 中间值吸附最近档位，越界吸附端点，不打到不可读
    assert clean_text_scale(1.3) == 1.25
    assert clean_text_scale(1.8) == 2.0
    assert clean_text_scale(10) == 2.0
    assert clean_text_scale(0.1) == 1.0
    assert clean_text_scale(2) == 2.0
    for poisoned in (True, False, "1.5", [], {}, None, math.inf, math.nan):
        assert clean_text_scale(poisoned) is None, poisoned
        cleaned = clean_ui_config({"text_scale": poisoned}, DEFAULT_CONFIG)
        assert cleaned["text_scale"] == 1.0, poisoned
    # RuntimeConfig 双写 ui 段时数值不被抹掉
    assert clean_ui_section({"text_scale": 1.5}) == {"text_scale": 1.5}


class _FakeConfig:
    def __init__(self):
        self.data = {"text_scale": 1.0}
        self.saves = 0

    def __getitem__(self, key):
        return self.data.get(key)

    def __setitem__(self, key, value):
        self.data[key] = value
        self.save_config()

    def save_config(self):
        self.saves += 1


@pytest.fixture()
def manager(monkeypatch):
    fake = _FakeConfig()
    monkeypatch.setattr(rin_theme, "AppUIConfig", fake)
    m = QObject.__new__(ThemeManager)
    QObject.__init__(m)
    m.fake_config = fake
    return m


def test_theme_manager_slots_persist_and_signal(manager):
    seen = []
    manager.textScaleChanged.connect(seen.append)
    assert manager.get_text_scale() == 1.0
    assert manager.set_text_scale(1.5) is True
    assert manager.fake_config.data["text_scale"] == 1.5
    assert manager.fake_config.saves == 1
    assert seen == [1.5]
    # 等值（含吸附后等值）不重复落盘/发信号
    assert manager.set_text_scale(1.5) is True
    assert manager.set_text_scale(1.45) is True
    assert manager.fake_config.saves == 1
    assert seen == [1.5]
    assert manager.set_text_scale(2.0) is True
    assert seen == [1.5, 2.0]


def test_theme_manager_rejects_poisoned(manager):
    seen = []
    manager.textScaleChanged.connect(seen.append)
    for poisoned in (True, "1.5", None, [], math.inf, math.nan):
        assert manager.set_text_scale(poisoned) is False
    assert manager.fake_config.data["text_scale"] == 1.0
    assert manager.fake_config.saves == 0
    assert seen == []
    # 配置被毒化时 get 回默认，不透传怪值给 QML 字阶绑定
    manager.fake_config.data["text_scale"] = "big"
    assert manager.get_text_scale() == 1.0
    # 配置是中间值时 get 吸附档位（手改 1.3 显示 125%）
    manager.fake_config.data["text_scale"] = 1.3
    assert manager.get_text_scale() == 1.25


def test_typography_scale_wiring():
    """两主题 8 级字阶全部乘 Utils.textScale，基准值不变。"""
    bases = {
        "displaySize": 68,
        "titleLargeSize": 40,
        "titleSize": 28,
        "subtitleSize": 20,
        "bodyLargeSize": 18,
        "bodySize": 14,
        "bodyStrongSize": 14,
        "captionSize": 12,
    }
    for theme_file in ("light.qml", "dark.qml"):
        text = (ROOT / "RinUI/themes" / theme_file).read_text(encoding="utf-8")
        for name, base in bases.items():
            assert (
                f"property int {name}: Math.round({base} * Utils.textScale)" in text
            ), (theme_file, name)
    utils = (ROOT / "RinUI/themes/utils.qml").read_text(encoding="utf-8")
    assert "property real textScale: 1.0" in utils


def test_no_hardcoded_body_font_size_outside_typing_panes():
    """硬编码 font.pixelSize 数字只剩跟打上/下栏字号初值。

    新增硬编码字号会绕过界面文字大小档位（ADR-815），要么
    走 typography 字阶，要么在此说明理由。
    """
    found = []
    for base in ("src", "RinUI"):
        for qml in sorted((ROOT / base).rglob("*.qml")):
            for line in qml.read_text(encoding="utf-8").splitlines():
                if re.search(r"font\.pixelSize:\s*\d", line):
                    found.append(qml.relative_to(ROOT).as_posix())
    assert found == [
        "src/qml/typing/LowerPane.qml",
        "src/qml/typing/UpperPane.qml",
    ]


def test_qml_wiring():
    theme = (ROOT / "RinUI/themes/theme.qml").read_text(encoding="utf-8")
    assert "Utils.textScale = ThemeManager.get_text_scale()" in theme
    assert "function onTextScaleChanged(scale)" in theme
    assert "function setTextScale(scale)" in theme
    appearance = (ROOT / "src/qml/settings/AppearanceSection.qml").read_text(
        encoding="utf-8"
    )
    assert 'title: qsTr("界面文字大小")' in appearance
    assert 'Accessible.name: qsTr("界面文字大小")' in appearance
    assert 'model: ["100%", "125%", "150%", "200%"]' in appearance
    assert "Theme.setTextScale(steps[currentIndex])" in appearance
    # 预览正文与导航量宽走 bodySize，不再硬编码 14
    for path in (
        "src/qml/weakchars/WeakPracticeGenerator.qml",
        "src/qml/upload/UploadContentArea.qml",
        "RinUI/components/Navigation/NavigationBar.qml",
    ):
        text = (ROOT / path).read_text(encoding="utf-8")
        assert "font.pixelSize: Theme.currentTheme.typography.bodySize" in text, path
