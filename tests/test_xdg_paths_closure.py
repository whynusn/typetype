"""ADR-651 收口：Linux 路径尊重 XDG_CONFIG_HOME / XDG_DATA_HOME。

此前 app_paths Linux 分支硬编码 ~/.config 与 ~/.local/share，
Qt（QStandardPaths）/ platformdirs 却优先读 XDG_*——桌面会话
或 Flatpak 沙箱把 XDG 指向别处时同一应用两套目录分裂，沙箱
HOME 不可写时后端写失败。相对路径按 XDG 规范视为无效忽略。
"""

from pathlib import Path

import pytest

from src.backend.config import app_paths


@pytest.fixture
def linux_home(monkeypatch, tmp_path: Path) -> Path:
    monkeypatch.setattr("src.backend.config.app_paths.platform.system", lambda: "Linux")
    monkeypatch.setattr("src.backend.config.app_paths.Path.home", lambda: tmp_path)
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    return tmp_path


def test_xdg_absolute_dirs_are_honored(linux_home, monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg-config"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "xdg-data"))

    assert app_paths.user_config_dir() == tmp_path / "xdg-config" / "typetype"
    assert app_paths.user_data_dir() == tmp_path / "xdg-data" / "typetype"
    # 派生路径全部跟随，不再有一条写回 HOME
    assert app_paths.user_config_path() == (
        tmp_path / "xdg-config" / "typetype" / "config.json"
    )
    assert app_paths.char_stats_db_path() == (
        tmp_path / "xdg-data" / "typetype" / "char_stats.db"
    )
    assert app_paths.user_texts_dir() == tmp_path / "xdg-data" / "typetype" / "texts"


def test_xdg_config_and_data_are_independent(linux_home, monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "only-config"))

    assert app_paths.user_config_dir() == tmp_path / "only-config" / "typetype"
    assert app_paths.user_data_dir() == linux_home / ".local" / "share" / "typetype"


@pytest.mark.parametrize("value", ["", "relative/config", "./config"])
def test_xdg_relative_or_empty_falls_back(linux_home, monkeypatch, value):
    monkeypatch.setenv("XDG_CONFIG_HOME", value)
    monkeypatch.setenv("XDG_DATA_HOME", value)

    assert app_paths.user_config_dir() == linux_home / ".config" / "typetype"
    assert app_paths.user_data_dir() == linux_home / ".local" / "share" / "typetype"


def test_xdg_unset_keeps_legacy_defaults(linux_home):
    assert app_paths.user_config_dir() == linux_home / ".config" / "typetype"
    assert app_paths.user_data_dir() == linux_home / ".local" / "share" / "typetype"


def test_darwin_ignores_xdg(monkeypatch, tmp_path):
    monkeypatch.setattr(
        "src.backend.config.app_paths.platform.system", lambda: "Darwin"
    )
    monkeypatch.setattr("src.backend.config.app_paths.Path.home", lambda: tmp_path)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg-config"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "xdg-data"))

    expected = tmp_path / "Library" / "Application Support" / "TypeType"
    assert app_paths.user_config_dir() == expected
    assert app_paths.user_data_dir() == expected


def test_windows_ignores_xdg_and_keeps_appdata(monkeypatch, tmp_path):
    monkeypatch.setattr(
        "src.backend.config.app_paths.platform.system", lambda: "Windows"
    )
    monkeypatch.setattr("src.backend.config.app_paths.Path.home", lambda: tmp_path)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg-config"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "Roaming"))

    assert app_paths.user_config_dir() == tmp_path / "Roaming" / "TypeType"
    assert app_paths.user_data_dir() == tmp_path / "Roaming" / "TypeType"
