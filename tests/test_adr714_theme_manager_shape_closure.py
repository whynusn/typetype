"""ADR-714：ThemeManager / RinUI 主题直达面形状收口。

探针：非法主题色（"not-a-color"/"#12"）落盘后 QML 解析回
透明且不自愈；未知 backdrop 在 Windows 上先 emit 信号后回
-1、十万字入参整串 print；set_window(None) 裸崩、同句柄
重复登记无界；darkdetect 抛异常让 get_theme 裸崩/监听线程
静默死亡、回怪值让 theme_dict KeyError；platform.version
少段/非数字让 is_win10/11 在 import 期裸崩、release 词典序
让 Win8.1 判支持 darkdetect；launcher setTheme/
setBackdropEffect 传字符串 .value 裸崩、setIcon(None) 裸崩；
toggle_theme 只改内存等退出才落盘。
"""

from __future__ import annotations

import platform

import pytest
from PySide6.QtCore import QObject

import RinUI.core.config as rin_config
import RinUI.core.theme as rin_theme
from RinUI.core.config import (
    DEFAULT_CONFIG,
    BackdropEffect,
    Theme,
    clean_ui_config,
    is_valid_theme_color,
)
from RinUI.core.launcher import RinUIWindow
from RinUI.core.theme import ThemeManager, _system_theme, check_darkdetect_support

HUGE = pytest.param("x" * 100_000, id="huge")
HUGE_STR = "x" * 100_000


class _FakeConfig:
    def __init__(self):
        self.data = {
            "theme": {"current_theme": "Auto"},
            "theme_color": "#605ed2",
            "backdrop_effect": "none",
            "win10_feat": dict(DEFAULT_CONFIG["win10_feat"]),
        }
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
    m.listener = None
    m.windows = []
    m.current_theme = "Auto"
    m.is_darkdetect_supported = False
    m.theme_dict = {"Light": 0, "Dark": 1}
    m.fake_config = fake
    return m


# --- 主题色值域 ---------------------------------------------------------


@pytest.mark.parametrize(
    "color", ["#605ed2", "#123", "#80123456", "red", "transparent", "#ABCDEF"]
)
def test_valid_theme_colors_kept(color):
    assert is_valid_theme_color(color)
    cleaned = clean_ui_config({"theme_color": color}, DEFAULT_CONFIG)
    assert cleaned["theme_color"] == color


@pytest.mark.parametrize(
    "color", ["not-a-color", "#12", "#1234", "", HUGE, None, 123, ["#fff"], {"c": 1}]
)
def test_invalid_theme_colors_rejected(color):
    assert not is_valid_theme_color(color)
    cleaned = clean_ui_config({"theme_color": color}, DEFAULT_CONFIG)
    assert cleaned["theme_color"] == DEFAULT_CONFIG["theme_color"]


def test_set_theme_color_invalid_does_not_persist(manager):
    assert manager.set_theme_color("not-a-color") is False
    assert manager.set_theme_color(HUGE_STR) is False
    assert manager.fake_config.data["theme_color"] == "#605ed2"
    assert manager.set_theme_color("#112233") is True
    assert manager.get_theme_color() == "#112233"


def test_get_theme_color_poisoned_falls_back(manager):
    manager.fake_config.data["theme_color"] = "not-a-color"
    assert manager.get_theme_color() == DEFAULT_CONFIG["theme_color"]


# --- backdrop -----------------------------------------------------------


@pytest.mark.parametrize("effect", ["bogus", "", HUGE, None, 123, ["mica"]])
def test_apply_backdrop_invalid_no_signal_no_config(manager, effect):
    seen = []
    manager.backdropChanged.connect(seen.append)
    manager.windows = [4242]
    assert manager.apply_backdrop_effect(effect) == -1
    assert seen == []
    assert manager.fake_config.data["backdrop_effect"] == "none"


def test_apply_backdrop_valid_non_windows(manager, monkeypatch):
    monkeypatch.setattr(rin_theme, "is_windows", lambda: False)
    manager.windows = [4242]
    assert manager.apply_backdrop_effect("mica") == -2
    assert manager.fake_config.data["backdrop_effect"] == "none"


def test_apply_backdrop_unsupported_no_signal(manager, monkeypatch):
    monkeypatch.setattr(rin_theme, "is_windows", lambda: True)
    monkeypatch.setattr(
        rin_theme,
        "ACCENT_SUPPORT",
        {"acrylic": True, "mica": False, "tabbed": True, "none": True},
    )
    seen = []
    manager.backdropChanged.connect(seen.append)
    manager.windows = [4242]
    assert manager.apply_backdrop_effect("mica") == -1
    assert seen == []
    assert manager.fake_config.data["backdrop_effect"] == "none"


def test_apply_backdrop_none_success_emits_after_config(manager, monkeypatch):
    monkeypatch.setattr(rin_theme, "is_windows", lambda: True)
    monkeypatch.setattr(rin_theme, "is_win11", lambda: False)
    monkeypatch.setattr(rin_theme, "is_win10", lambda: False)
    seen = []
    manager.backdropChanged.connect(seen.append)
    manager.windows = [4242]
    assert manager.apply_backdrop_effect("none") == 0
    assert seen == ["none"]
    assert manager.fake_config.data["backdrop_effect"] == "none"


def test_get_backdrop_effect_poisoned_falls_back(manager):
    manager.fake_config.data["backdrop_effect"] = "bogus"
    assert manager.get_backdrop_effect() == DEFAULT_CONFIG["backdrop_effect"]


# --- set_window ---------------------------------------------------------


class _Win:
    def __init__(self, hwnd):
        self._hwnd = hwnd

    def winId(self):
        return self._hwnd


@pytest.mark.parametrize(
    "window", [None, object(), "x", _Win(0), _Win(-1), _Win("bad")]
)
def test_set_window_invalid_rejected(manager, window):
    assert manager.set_window(window) is False
    assert manager.windows == []


def test_set_window_dedupes_and_caps(manager):
    for _ in range(5):
        manager.set_window(_Win(4242))
    assert manager.windows == [4242]
    for hwnd in range(1, 500):
        manager.set_window(_Win(hwnd))
    assert len(manager.windows) == rin_theme.MAX_WINDOW_HANDLES


# --- 主题切换 / 系统主题 -------------------------------------------------


@pytest.mark.parametrize("theme", [None, 123, ["Dark"], "dark", HUGE])
def test_toggle_theme_invalid_rejected(manager, theme):
    assert manager.toggle_theme(theme) is False
    assert manager.current_theme == "Auto"


def test_toggle_theme_persists_immediately(manager):
    seen = []
    manager.themeChanged.connect(seen.append)
    assert manager.toggle_theme("Dark") is True
    assert manager.fake_config.data["theme"]["current_theme"] == "Dark"
    assert manager.fake_config.saves >= 1
    assert seen == ["Dark"]
    assert manager.get_theme() == "Dark"
    assert manager.get_theme_name() == "Dark"


def test_actual_theme_poisoned_current_falls_back(manager):
    manager.current_theme = ["Dark"]
    assert manager.get_theme() == "Light"
    assert manager.get_theme_name() == DEFAULT_CONFIG["theme"]["current_theme"]


@pytest.mark.parametrize("value", ["Purple", "", None, 123, ["Dark"]])
def test_system_theme_weird_values(monkeypatch, value):
    monkeypatch.setattr(rin_theme.darkdetect, "theme", lambda: value)
    assert _system_theme() is None


def test_system_theme_exception_and_valid(monkeypatch, manager):
    def boom():
        raise RuntimeError("dbus gone")

    monkeypatch.setattr(rin_theme.darkdetect, "theme", boom)
    assert _system_theme() is None
    manager.is_darkdetect_supported = True
    assert manager.get_theme() == "Light"  # 不裸崩
    monkeypatch.setattr(rin_theme.darkdetect, "theme", lambda: "Dark")
    assert _system_theme() == "Dark"
    assert manager.get_theme() == "Dark"
    assert manager.is_dark_theme() is True


# --- 平台版本解析 --------------------------------------------------------


@pytest.mark.parametrize(
    ("version", "win10", "win11"),
    [
        ("10.0.10240", True, False),
        ("10.0.22631", True, True),
        ("6.3.9600", False, False),
        ("", False, False),
        ("10.0", False, False),
        ("10.0.abc", False, False),
    ],
)
def test_windows_build_parsing(monkeypatch, version, win10, win11):
    monkeypatch.setattr(platform, "system", lambda: "Windows")
    monkeypatch.setattr(platform, "version", lambda: version)
    assert rin_config.is_win10() is win10
    assert rin_config.is_win11() is win11


@pytest.mark.parametrize(
    ("mac_ver", "supported"),
    [
        ("10.14.6", True),
        ("10.13.6", False),
        ("14.2", True),
        ("", False),
        ("abc", False),
    ],
)
def test_darkdetect_support_mac(monkeypatch, mac_ver, supported):
    monkeypatch.setattr(platform, "system", lambda: "Darwin")
    monkeypatch.setattr(platform, "mac_ver", lambda: (mac_ver, ("", "", ""), ""))
    assert check_darkdetect_support() is supported


@pytest.mark.parametrize(
    ("release", "supported"), [("10", True), ("11", True), ("8.1", False), ("", False)]
)
def test_darkdetect_support_windows(monkeypatch, release, supported):
    monkeypatch.setattr(platform, "system", lambda: "Windows")
    monkeypatch.setattr(platform, "release", lambda: release)
    assert check_darkdetect_support() is supported


# --- launcher 入口 --------------------------------------------------------


class _FakeThemeManager:
    def __init__(self):
        self.effects = []
        self.themes = []

    def apply_backdrop_effect(self, effect):
        self.effects.append(effect)
        return 0

    def toggle_theme(self, theme):
        self.themes.append(theme)
        return True


@pytest.fixture()
def window():
    w = object.__new__(RinUIWindow)
    w.theme_manager = _FakeThemeManager()
    return w


def test_launcher_set_theme_enum_and_str(window):
    window.setTheme(Theme.Dark)
    window.setTheme("Light")
    assert window.theme_manager.themes == ["Dark", "Light"]


@pytest.mark.parametrize("theme", ["bogus", None, 123, HUGE])
def test_launcher_set_theme_invalid(window, theme):
    with pytest.raises(ValueError):
        window.setTheme(theme)


def test_launcher_set_backdrop_none_str_and_enum(window):
    window.setBackdropEffect(BackdropEffect.None_)
    window.setBackdropEffect("none")
    assert window.theme_manager.effects == ["none", "none"]


@pytest.mark.parametrize("effect", ["bogus", None, 123, HUGE])
def test_launcher_set_backdrop_invalid(window, effect):
    with pytest.raises(ValueError):
        window.setBackdropEffect(effect)


@pytest.mark.parametrize("path", [None, "", 123, HUGE])
def test_launcher_set_icon_invalid(window, path):
    with pytest.raises(ValueError):
        window.setIcon(path)
