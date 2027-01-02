"""ADR-803：减少动态效果落地（死代码 reducedMotion 接通全链）。

盘点实证：Utils.reducedMotion + animationDuration 早已存在，
但 reducedMotion 从未被赋值（无设置项、无持久化、无系统
检测，恒 false），且全仓 184 处动画 duration 只有 6 处经
animationDuration 路由——前庭敏感用户无路可关动画。

决策：ui.reduced_motion 持久化（默认关、只认严格 bool）+
ThemeManager get/set 槽与 reducedMotionChanged 信号 +
theme.qml 启动同步与信号同步 Utils + 外观设置开关 +
src/RinUI 全部动画 duration 经 animationDuration 路由
（166 处新增）。例外不归零：不确定态 ProgressBar/
ProgressRing 无限循环（加载指示本质信息，duration 0 会
让无限循环空转）、ScrollBar PauseAnimation 淡出延迟
（不是运动）、通知自动关闭时长（不是动画）。
"""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import QObject

import RinUI.core.theme as rin_theme
from RinUI.core.config import DEFAULT_CONFIG, clean_ui_config
from RinUI.core.theme import ThemeManager
from src.backend.config.runtime_config import clean_ui_section

ROOT = Path(__file__).resolve().parents[1]


def test_config_default_and_strict_bool_cleaning():
    assert DEFAULT_CONFIG["reduced_motion"] is False
    assert (
        clean_ui_config({"reduced_motion": True}, DEFAULT_CONFIG)["reduced_motion"]
        is True
    )
    for poisoned in (1, 0, "true", [], {}, None):
        cleaned = clean_ui_config({"reduced_motion": poisoned}, DEFAULT_CONFIG)
        assert cleaned["reduced_motion"] is False, poisoned
    # RuntimeConfig 双写 ui 段时未知键有界保留，bool 不被抹掉
    assert clean_ui_section({"reduced_motion": True}) == {"reduced_motion": True}


class _FakeConfig:
    def __init__(self):
        self.data = {"reduced_motion": False}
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
    manager.reducedMotionChanged.connect(seen.append)
    assert manager.get_reduced_motion() is False
    assert manager.set_reduced_motion(True) is True
    assert manager.fake_config.data["reduced_motion"] is True
    assert manager.fake_config.saves == 1
    assert seen == [True]
    # 等值不重复落盘/发信号
    assert manager.set_reduced_motion(True) is True
    assert manager.fake_config.saves == 1
    assert seen == [True]
    assert manager.set_reduced_motion(False) is True
    assert seen == [True, False]


def test_theme_manager_rejects_non_bool(manager):
    seen = []
    manager.reducedMotionChanged.connect(seen.append)
    for poisoned in (1, 0, "true", None, []):
        assert manager.set_reduced_motion(poisoned) is False
    assert manager.fake_config.data["reduced_motion"] is False
    assert manager.fake_config.saves == 0
    assert seen == []
    # 配置被毒化时 get 回默认关，不透传怪值给 QML bool 面
    manager.fake_config.data["reduced_motion"] = "yes"
    assert manager.get_reduced_motion() is False


def test_all_animation_durations_routed():
    """src+RinUI 每处 duration: 必须经 animationDuration，例外逐项锁死。"""
    routed = 0
    exceptions = []
    for base in ("src", "RinUI"):
        for qml in sorted((ROOT / base).rglob("*.qml")):
            for line in qml.read_text(encoding="utf-8").splitlines():
                if "duration:" not in line:
                    continue
                if "Utils.animationDuration(" in line:
                    routed += 1
                else:
                    exceptions.append((qml.relative_to(ROOT).as_posix(), line.strip()))
    # 既有 6 + ADR-803 新增 166 + ADR-811 ComboBox 底边 2
    assert routed == 174
    assert len(exceptions) == 12
    # RinUI 别名导入的文件里裸 Utils 未定义（UpperPane 实测
    # ReferenceError 刷屏），必须带 Rin. 前缀
    import re

    for base in ("src", "RinUI"):
        for qml in sorted((ROOT / base).rglob("*.qml")):
            text = qml.read_text(encoding="utf-8")
            if "import RinUI as Rin" in text:
                assert not re.search(r"(?<![\w.])Utils\.animationDuration", text), qml
    for path, line in exceptions:
        assert (
            "PauseAnimation" in line
            or "progressBarAnimationSpeed" in line
            or "property int duration:" in line
            or path == "src/qml/managers/AppNotificationManager.qml"
        ), (path, line)


def test_qml_wiring():
    theme = (ROOT / "RinUI/themes/theme.qml").read_text(encoding="utf-8")
    # 启动同步 + 信号同步 + 读写入口
    assert "Utils.reducedMotion = ThemeManager.get_reduced_motion()" in theme
    assert "function onReducedMotionChanged(enabled)" in theme
    assert "function setReducedMotion(enabled)" in theme
    appearance = (ROOT / "src/qml/settings/AppearanceSection.qml").read_text(
        encoding="utf-8"
    )
    assert 'title: qsTr("减少动态效果")' in appearance
    assert "checked: Utils.reducedMotion" in appearance
    assert "Theme.setReducedMotion(checked)" in appearance
    assert 'Accessible.name: qsTr("减少动态效果")' in appearance
