"""ADR-713：RinUI ui 段 / RuntimeConfig ui / runner 配置形状收口。

探针：ui 为 list/str 让 AppUIConfigManager._deep_merge 裸崩；
theme/theme_color/backdrop 容器与 win10 非 int 直达
ThemeManager；未知键十万字/五千键/深嵌套写回驻留；save 遇
损坏文件拿 ui 段覆盖整份配置。runner fd=True/负数/巨数、
十万字凭据名、五千条白名单原样入列，get_secret 无界读。
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from RinUI.core.config import DEFAULT_CONFIG, AppUIConfigManager, clean_ui_config
from src.backend.config.runtime_config import RuntimeConfig, clean_ui_section
from src.backend.integration.ott_script_runner import (
    _NetworkGate,
    _SandboxSecrets,
    _parse_runner_config,
)
from src.backend.utils.safe_json import clean_bounded_json_value

HUGE = "x" * 100_000


def _manager(tmp_path: Path, payload) -> AppUIConfigManager:
    path = tmp_path / "config.json"
    if isinstance(payload, str):
        path.write_text(payload, encoding="utf-8")
    else:
        path.write_text(json.dumps(payload), encoding="utf-8")
    return AppUIConfigManager(path, DEFAULT_CONFIG)


# --- RinUI ui 清洗 -----------------------------------------------------


@pytest.mark.parametrize("ui", [[1, 2], "Dark", 123, True, None])
def test_rinui_non_dict_ui_falls_back_to_defaults(tmp_path, ui):
    manager = _manager(tmp_path, {"ui": ui, "source_repos": []})
    assert manager.config["theme"]["current_theme"] == "Auto"
    assert manager.config["theme_color"] == DEFAULT_CONFIG["theme_color"]


def test_rinui_poisoned_known_fields_fall_back(tmp_path):
    manager = _manager(
        tmp_path,
        {
            "ui": {
                "theme": {"current_theme": ["Dark"]},
                "theme_color": {"x": 1},
                "backdrop_effect": ["mica"],
                "win10_feat": {"backdrop_light": "red", "backdrop_dark": 10**30},
            }
        },
    )
    assert manager.config["theme"]["current_theme"] == "Auto"
    assert manager.config["theme_color"] == DEFAULT_CONFIG["theme_color"]
    assert manager.config["backdrop_effect"] == DEFAULT_CONFIG["backdrop_effect"]
    assert manager.config["win10_feat"] == DEFAULT_CONFIG["win10_feat"]


def test_rinui_valid_and_unknown_bounded_keys_kept_verbatim(tmp_path):
    ui = {
        "theme": {"current_theme": "Dark"},
        "theme_color": "#123456",
        "backdrop_effect": "acrylic",
        "win10_feat": {"backdrop_light": 1, "backdrop_dark": 2},
        "reader_font_path": "/fonts/旧.ttf",
        "future": {"nested": [1, "a", True, None]},
    }
    manager = _manager(tmp_path, {"ui": ui})
    for key, value in ui.items():
        assert manager.config[key] == value


def test_rinui_huge_unknown_dropped_and_not_resaved(tmp_path):
    deep = current = {}
    for _ in range(300):
        current["a"] = {}
        current = current["a"]
    manager = _manager(
        tmp_path,
        {
            "ui": {
                "junk_str": HUGE,
                "junk_deep": deep,
                **{f"k{i}": i for i in range(5000)},
            },
            "source_repos": [{"url": "https://example.org/x"}],
        },
    )
    assert "junk_str" not in manager.config
    assert "junk_deep" not in manager.config
    assert len(manager.config) <= 256
    manager.save_config()
    saved = json.loads((tmp_path / "config.json").read_text(encoding="utf-8"))
    assert saved["source_repos"] == [{"url": "https://example.org/x"}]
    assert "junk_str" not in saved["ui"]
    assert len((tmp_path / "config.json").read_bytes()) < 100_000


def test_rinui_save_preserves_corrupt_existing_file(tmp_path):
    path = tmp_path / "config.json"
    path.write_text("{broken json with subscriptions", encoding="utf-8")
    manager = AppUIConfigManager(path, DEFAULT_CONFIG)
    manager["theme_color"] = "#abcdef"
    assert path.read_text(encoding="utf-8") == "{broken json with subscriptions"


def test_rinui_save_preserves_non_dict_existing_file(tmp_path):
    path = tmp_path / "config.json"
    path.write_text("[1, 2]", encoding="utf-8")
    manager = AppUIConfigManager(path, DEFAULT_CONFIG)
    manager.save_config()
    assert path.read_text(encoding="utf-8") == "[1, 2]"


def test_rinui_setitem_and_nested_mutation_cleaned_on_save(tmp_path):
    manager = _manager(tmp_path, {"ui": {}, "source_repos": []})
    manager["theme_color"] = HUGE
    assert manager.config["theme_color"] == DEFAULT_CONFIG["theme_color"]
    manager.config["theme"]["current_theme"] = ["Dark"]
    manager.save_config()
    saved = json.loads((tmp_path / "config.json").read_text(encoding="utf-8"))
    assert saved["ui"]["theme"]["current_theme"] == "Auto"


def test_clean_ui_config_non_dict_raw():
    assert clean_ui_config([1], DEFAULT_CONFIG)["theme"]["current_theme"] == "Auto"


# --- RuntimeConfig ui / bounded value ----------------------------------


@pytest.mark.parametrize(
    "bad", [HUGE, {"a": HUGE}, [HUGE], 10**30, float("inf"), float("nan"), b"x"]
)
def test_clean_bounded_json_value_rejects_poison(bad):
    assert clean_bounded_json_value(bad) is None


def test_clean_bounded_json_value_keeps_valid():
    value = {"a": [1, 2.5, "旧", True, None], "b": {"c": "d"}}
    assert clean_bounded_json_value(value) == value


def test_clean_ui_section_bounds_unknown_and_reader_path():
    section = clean_ui_section(
        {
            "reader_font_path": HUGE,
            "junk": HUGE,
            "theme": {"current_theme": "Dark"},
            **{f"k{i}": i for i in range(5000)},
        }
    )
    assert "reader_font_path" not in section
    assert "junk" not in section
    assert section["theme"] == {"current_theme": "Dark"}
    assert len(section) <= 256
    assert clean_ui_section([1]) == {}


def test_runtime_config_from_dict_cleans_ui():
    cfg = RuntimeConfig._from_dict(
        {"ui": {"junk": HUGE, "reader_font_path": "/f.ttf", "future": [1, 2]}}
    )
    assert "junk" not in cfg.ui
    assert cfg.ui["reader_font_path"] == "/f.ttf"
    assert cfg.ui["future"] == [1, 2]


# --- runner 配置 --------------------------------------------------------


@pytest.mark.parametrize("fd", [True, False, -1, 10**30, 3.0, "3", None])
def test_parse_runner_config_rejects_poison_fd(fd):
    secrets, _ = _parse_runner_config(json.dumps({"secrets": {"a": {"fd": fd}}}))
    assert secrets == {}


def test_parse_runner_config_caps_and_dedupes():
    payload = {
        "secrets": {
            **{f"s{i}": {"fd": i + 3} for i in range(5000)},
            HUGE: {"fd": 9999},
            "dup_fd": {"fd": 3},
        },
        "network_allowlist": ["a.example.com"] * 5000 + [HUGE + ".example.com"],
    }
    secrets, allowlist = _parse_runner_config(json.dumps(payload))
    assert len(secrets) <= 64
    assert len(set(secrets.values())) == len(secrets)
    assert allowlist == ["a.example.com"]


def test_parse_runner_config_valid_verbatim():
    secrets, allowlist = _parse_runner_config(
        json.dumps(
            {
                "secrets": {"token": {"fd": 7}},
                "network_allowlist": ["api.example.com", "https://x.example.org/p"],
            }
        )
    )
    assert secrets == {"token": 7}
    assert allowlist == ["api.example.com", "https://x.example.org/p"]


def test_sandbox_secrets_filters_and_caps_read():
    read_fd, write_fd = os.pipe()
    os.write(write_fd, b"hello")
    os.close(write_fd)
    secrets = _SandboxSecrets({"a": read_fd, "b": True, "c": read_fd})
    assert secrets.get_secret("a") == "hello"
    with pytest.raises(RuntimeError):
        secrets.get_secret("a")
    with pytest.raises(RuntimeError):
        secrets.get_secret(["a"])  # type: ignore[arg-type]


def test_sandbox_secrets_oversize_rejected():
    read_fd, write_fd = os.pipe()
    payload = b"x" * (64 * 1024 + 1)
    # pipe 容量可能小于 payload：分片写并在读端同步消费不可行，
    # 改用临时文件 fd 模拟超限凭据源。
    os.close(read_fd)
    os.close(write_fd)
    import tempfile

    with tempfile.TemporaryFile() as handle:
        handle.write(payload)
        handle.seek(0)
        secrets = _SandboxSecrets({"a": os.dup(handle.fileno())})
        with pytest.raises(RuntimeError):
            secrets.get_secret("a")


def test_network_gate_caps_and_dedupes():
    gate = _NetworkGate(
        ["EXAMPLE.com.", "example.com"] + [f"h{i}.example.com" for i in range(5000)]
    )
    assert gate._entries[0] == "example.com"
    assert len(gate._entries) <= 256
    assert gate.allows("https://api.example.com/x")
