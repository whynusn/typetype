"""ADR-558: runtime_config.py 第一段剩余单点盲区目标测试收口。

目标：``src/backend/config/runtime_config.py`` 81%（911 句 / 144 缺失 /
89 未走完弧）中各配置 dataclass 的 ``__post_init__`` 校验段（31–392
行）→ 该段 0 缺失。剩余缺口（``load_from_file`` / 迁移 / ``_from_dict`` /
写盘与 repo 写操作等）按段留待后续 ADR 收口。

生产代码与 QML 一字未动；本文件只加测试。
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from src.backend.config.runtime_config import (
    AiConfig,
    OttConfig,
    ScoreTextConfig,
    SourceRefreshOverridesConfig,
    SourceRepoEntry,
    SourceReposConfig,
    TextSessionConfig,
    TypingConfig,
    UpdateConfig,
    WenlaiConfig,
)
from src.backend.models.dto.score_dto import SCORE_TEXT_OPTIONAL_KEYS

_REPO_ROOT = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------------------
# 模块顶层：fcntl 导入回退（Windows 无 fcntl）
# ---------------------------------------------------------------------------


def test_fcntl_import_fallback_is_none() -> None:
    """子进程里挡住 fcntl 导入，file_lock 顶层回退分支置 fcntl=None（ADR-679 下沉）。"""
    code = (
        "import sys\n"
        "class _BlockFcntl:\n"
        "    def find_spec(self, name, path=None, target=None):\n"
        "        if name == 'fcntl':\n"
        "            raise ImportError('blocked for test')\n"
        "        return None\n"
        "sys.meta_path.insert(0, _BlockFcntl())\n"
        "import src.backend.utils.file_lock as fl\n"
        "assert fl.fcntl is None\n"
    )
    env = dict(os.environ)
    env["PYTHONPATH"] = str(_REPO_ROOT)
    result = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        env=env,
        timeout=120,
        encoding="utf-8",
        errors="replace",
    )
    assert result.returncode == 0, result.stderr


# ---------------------------------------------------------------------------
# WenlaiConfig.__post_init__
# ---------------------------------------------------------------------------


def test_wenlai_base_url_non_str_falls_back_to_default() -> None:
    cfg = WenlaiConfig(base_url=123)  # type: ignore[arg-type]
    assert cfg.base_url == "https://qingfawen.fcxxz.com"


def test_wenlai_base_url_blank_falls_back_to_default() -> None:
    cfg = WenlaiConfig(base_url="   ")
    assert cfg.base_url == "https://qingfawen.fcxxz.com"


def test_wenlai_category_non_str_falls_back_to_empty() -> None:
    cfg = WenlaiConfig(category=123)  # type: ignore[arg-type]
    assert cfg.category == ""


def test_wenlai_segment_mode_non_str_falls_back_to_manual() -> None:
    cfg = WenlaiConfig(segment_mode=123)  # type: ignore[arg-type]
    assert cfg.segment_mode == "manual"


def test_wenlai_username_non_str_falls_back_to_empty() -> None:
    cfg = WenlaiConfig(username=123)  # type: ignore[arg-type]
    assert cfg.username == ""


def test_wenlai_display_name_non_str_falls_back_to_empty() -> None:
    cfg = WenlaiConfig(display_name=123)  # type: ignore[arg-type]
    assert cfg.display_name == ""


def test_wenlai_negative_length_clamped_to_zero() -> None:
    cfg = WenlaiConfig(length=-5)
    assert cfg.length == 0


def test_wenlai_negative_difficulty_clamped_to_zero() -> None:
    cfg = WenlaiConfig(difficulty_level=-2)
    assert cfg.difficulty_level == 0


def test_wenlai_segment_mode_invalid_value_falls_back_to_manual() -> None:
    cfg = WenlaiConfig(segment_mode="fast")
    assert cfg.segment_mode == "manual"


# ---------------------------------------------------------------------------
# AiConfig.__post_init__ / _resolve_defaults
# ---------------------------------------------------------------------------


def test_ai_unknown_provider_falls_back_to_deepseek_defaults() -> None:
    cfg = AiConfig(provider="unknown")
    assert cfg.provider == "deepseek"
    assert cfg.base_url == "https://api.deepseek.com"
    assert cfg.model == "deepseek-chat"


def test_ai_unknown_api_format_falls_back_to_openai_chat() -> None:
    cfg = AiConfig(api_format="weird")
    assert cfg.api_format == "openai_chat"


def test_ai_resolve_defaults_with_unknown_provider_keeps_explicit_values() -> None:
    cfg = AiConfig(base_url="https://custom.example", model="custom-model")
    cfg.provider = "bogus"
    cfg._resolve_defaults()
    assert cfg.base_url == "https://custom.example"
    assert cfg.model == "custom-model"


def test_ai_timeout_below_minimum_clamped_to_five() -> None:
    cfg = AiConfig(timeout=1.0)
    assert cfg.timeout == 5.0


def test_ai_max_chars_below_minimum_clamped_to_fifty() -> None:
    cfg = AiConfig(max_chars=10)
    assert cfg.max_chars == 50


# ---------------------------------------------------------------------------
# OttConfig.__post_init__
# ---------------------------------------------------------------------------


def test_ott_negative_cache_ttl_falls_back_to_default() -> None:
    cfg = OttConfig(cache_ttl_seconds=-1)
    assert cfg.cache_ttl_seconds == 3600


def test_ott_scripts_enabled_non_bool_falls_back_to_platform_default() -> None:
    cfg = OttConfig(scripts_enabled="yes")  # type: ignore[arg-type]
    assert cfg.scripts_enabled == (sys.platform != "win32")


# ---------------------------------------------------------------------------
# UpdateConfig.__post_init__
# ---------------------------------------------------------------------------


def test_update_enabled_non_bool_falls_back_to_true() -> None:
    cfg = UpdateConfig(enabled="yes")  # type: ignore[arg-type]
    assert cfg.enabled is True


def test_update_auto_check_non_bool_falls_back_to_true() -> None:
    cfg = UpdateConfig(auto_check=1)  # type: ignore[arg-type]
    assert cfg.auto_check is True


def test_update_zero_check_interval_falls_back_to_24h() -> None:
    cfg = UpdateConfig(check_interval_hours=0)
    assert cfg.check_interval_hours == 24


def test_update_non_int_check_interval_falls_back_to_24h() -> None:
    cfg = UpdateConfig(check_interval_hours="bad")  # type: ignore[arg-type]
    assert cfg.check_interval_hours == 24


def test_update_unknown_channel_falls_back_to_stable() -> None:
    cfg = UpdateConfig(channel="nightly")
    assert cfg.channel == "stable"


def test_update_non_str_channel_falls_back_to_stable() -> None:
    cfg = UpdateConfig(channel=123)  # type: ignore[arg-type]
    assert cfg.channel == "stable"


def test_update_mirrors_non_list_falls_back_to_empty() -> None:
    cfg = UpdateConfig(mirrors="https://example.com")  # type: ignore[arg-type]
    assert cfg.mirrors == []


# ---------------------------------------------------------------------------
# SourceRepoEntry.__post_init__
# ---------------------------------------------------------------------------


def test_repo_entry_url_non_str_falls_back_to_empty() -> None:
    entry = SourceRepoEntry(url=123)  # type: ignore[arg-type]
    assert entry.url == ""


def test_repo_entry_url_blank_falls_back_to_empty() -> None:
    entry = SourceRepoEntry(url="   ")
    assert entry.url == ""


def test_repo_entry_enabled_non_bool_falls_back_to_true() -> None:
    entry = SourceRepoEntry(url="https://example.com", enabled="yes")  # type: ignore[arg-type]
    assert entry.enabled is True


def test_repo_entry_unknown_trust_state_falls_back_to_unverified() -> None:
    entry = SourceRepoEntry(url="https://example.com", trust_state="bogus")
    assert entry.trust_state == "unverified"


def test_repo_entry_pinned_pubkey_non_str_falls_back_to_empty() -> None:
    entry = SourceRepoEntry(url="https://example.com", pinned_pubkey=123)  # type: ignore[arg-type]
    assert entry.pinned_pubkey == ""


def test_repo_entry_zero_refresh_ttl_falls_back_to_default() -> None:
    entry = SourceRepoEntry(url="https://example.com", refresh_ttl_seconds=0)
    assert entry.refresh_ttl_seconds == 86400


def test_repo_entry_etag_non_str_falls_back_to_empty() -> None:
    entry = SourceRepoEntry(url="https://example.com", etag=123)  # type: ignore[arg-type]
    assert entry.etag == ""


def test_repo_entry_added_at_non_str_falls_back_to_empty() -> None:
    entry = SourceRepoEntry(url="https://example.com", added_at=123)  # type: ignore[arg-type]
    assert entry.added_at == ""


def test_repo_entry_last_snapshot_hash_non_str_falls_back_to_empty() -> None:
    entry = SourceRepoEntry(url="https://example.com", last_snapshot_hash=123)  # type: ignore[arg-type]
    assert entry.last_snapshot_hash == ""


# ---------------------------------------------------------------------------
# SourceReposConfig / SourceRefreshOverridesConfig
# ---------------------------------------------------------------------------


def test_source_repos_non_list_falls_back_to_empty() -> None:
    cfg = SourceReposConfig(repos="x")  # type: ignore[arg-type]
    assert cfg.repos == []


def test_refresh_overrides_non_dict_falls_back_to_empty() -> None:
    cfg = SourceRefreshOverridesConfig(overrides="x")  # type: ignore[arg-type]
    assert cfg.overrides == {}


def test_refresh_overrides_eq_same_type_compares_overrides() -> None:
    left = SourceRefreshOverridesConfig(
        overrides={"a.example": {"mode": "interval", "interval_seconds": 60}}
    )
    right = SourceRefreshOverridesConfig(
        overrides={"a.example": {"mode": "interval", "interval_seconds": 60}}
    )
    other = SourceRefreshOverridesConfig(overrides={})
    assert left == right
    assert left != other


def test_refresh_overrides_eq_unrelated_type_is_not_implemented() -> None:
    cfg = SourceRefreshOverridesConfig(overrides={})
    assert cfg.__eq__(123) is NotImplemented
    assert (cfg == 123) is False


# ---------------------------------------------------------------------------
# TextSessionConfig / TypingConfig
# ---------------------------------------------------------------------------


def test_text_session_negative_small_threshold_clamped() -> None:
    cfg = TextSessionConfig(small_file_threshold=-1)
    assert cfg.small_file_threshold == 100_000


def test_text_session_negative_full_shuffle_threshold_clamped() -> None:
    cfg = TextSessionConfig(full_shuffle_threshold=-1)
    assert cfg.full_shuffle_threshold == 1_000_000


def test_typing_chord_mode_non_bool_falls_back_to_false() -> None:
    cfg = TypingConfig(chord_mode_enabled="yes")  # type: ignore[arg-type]
    assert cfg.chord_mode_enabled is False


def test_typing_penalized_speed_non_bool_falls_back_to_false() -> None:
    cfg = TypingConfig(penalized_speed_enabled=1)  # type: ignore[arg-type]
    assert cfg.penalized_speed_enabled is False


# ---------------------------------------------------------------------------
# ScoreTextConfig.__post_init__
# ---------------------------------------------------------------------------


def test_score_text_non_list_items_fall_back_to_all_optional_keys() -> None:
    cfg = ScoreTextConfig(enabled_optional_items="x")  # type: ignore[arg-type]
    assert cfg.enabled_optional_items == list(SCORE_TEXT_OPTIONAL_KEYS)


def test_score_text_slow_chars_limit_invalid_string_falls_back_to_ten() -> None:
    cfg = ScoreTextConfig(slow_chars_limit="abc")  # type: ignore[arg-type]
    assert cfg.slow_chars_limit == 10


def test_score_text_slow_chars_limit_none_falls_back_to_ten() -> None:
    cfg = ScoreTextConfig(slow_chars_limit=None)  # type: ignore[arg-type]
    assert cfg.slow_chars_limit == 10
