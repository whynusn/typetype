"""ADR-560: runtime_config.py 第三段 Part 1 剩余单点盲区目标测试收口。

目标：``src/backend/config/runtime_config.py`` 93%（911 句 / 47 缺失 /
39 未走完弧）中 ``_from_dict`` 后段非 dict 回退（884–1023 行）+
``_ui_get`` / ``_safe_str`` 辅助（1087、1105 行）+
``remove_blocked_content_hash`` 不存在分支（1222 行）+
``_save_to_file`` 锁 / 合并 / 原子写分支与 ``reload`` 空路径分支
（1457–1509 行）→ 该段 0 缺失。repo 写操作段（1295–1431 行）与
尾部 update_* 段（1638–1726 行）留待后续 ADR 按段收口。

生产代码与 QML 一字未动；本文件只加测试。
"""

from __future__ import annotations

import json
import types
import os
from pathlib import Path

from src.backend.config.runtime_config import (
    SCORE_TEXT_OPTIONAL_KEYS,
    RuntimeConfig,
)


def _raise_oserror(*args, **kwargs):
    raise OSError("mocked failure for test")


def _raise_runtime_error(*args, **kwargs):
    raise RuntimeError("mocked failure for test")


def _fresh_config_with_path(tmp_path: Path) -> tuple[RuntimeConfig, Path]:
    """新建默认配置并把 _config_path 绑定到 tmp 内目标文件（不触碰真实配置）。"""
    config = RuntimeConfig._fresh_with_builtin()
    target = tmp_path / "config.json"
    config._config_path = str(target)
    return config, target


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# _from_dict：各段非 dict 回退（884–1023 行）
# ---------------------------------------------------------------------------


def test_from_dict_wenlai_non_dict_falls_back_to_defaults() -> None:
    """wenlai 段非 dict → 默认值（884 行）。"""
    config = RuntimeConfig._from_dict({"wenlai": "not-a-dict"})

    assert config.wenlai.base_url == "https://qingfawen.fcxxz.com"
    assert config.wenlai.length == 0
    assert config.wenlai.difficulty_level == 0
    assert config.wenlai.category == ""
    assert config.wenlai.segment_mode == "manual"
    assert config.wenlai.strict_length is False
    assert config.wenlai.username == ""
    assert config.wenlai.display_name == ""
    assert config.wenlai.user_id == 0


def test_from_dict_ott_non_dict_falls_back_to_defaults() -> None:
    """ott 段非 dict → 默认值（903 行）。"""
    config = RuntimeConfig._from_dict({"ott": 42})

    assert config.ott.cache_ttl_seconds == 3600
    assert config.ott.max_content_bytes == 1_048_576
    assert config.ott.route_mirrors == []
    assert config.ott.route_probe_ttl_seconds == 300


def test_from_dict_update_non_dict_falls_back_to_defaults() -> None:
    """update 段非 dict → 默认值（924 行）。"""
    config = RuntimeConfig._from_dict({"update": None})

    assert config.update.enabled is True
    assert config.update.auto_check is True
    assert config.update.check_interval_hours == 24
    assert config.update.channel == "stable"
    assert config.update.mirrors == []


def test_from_dict_text_session_non_dict_falls_back_to_defaults() -> None:
    """text_session 段非 dict → 默认值（962 行）。"""
    config = RuntimeConfig._from_dict({"text_session": ["x"]})

    assert config.text_session.small_file_threshold == 100_000
    assert config.text_session.full_shuffle_threshold == 1_000_000


def test_from_dict_typing_non_dict_falls_back_to_defaults() -> None:
    """typing 段非 dict → 默认值（974 行）。"""
    config = RuntimeConfig._from_dict({"typing": "x"})

    assert config.typing.chord_mode_enabled is False
    assert config.typing.penalized_speed_enabled is False


def test_from_dict_score_text_non_dict_falls_back_to_defaults() -> None:
    """score_text 段非 dict → 默认值（986 行）。"""
    config = RuntimeConfig._from_dict({"score_text": 0})

    assert config.score_text.enabled_optional_items == list(SCORE_TEXT_OPTIONAL_KEYS)
    assert config.score_text.slow_chars_limit == 10


def test_from_dict_weak_practice_non_dict_falls_back_to_defaults() -> None:
    """weak_practice 段非 dict → 默认值（996 行）。"""
    config = RuntimeConfig._from_dict({"weak_practice": None})

    assert config.weak_practice.char_count == 10
    assert config.weak_practice.repetitions_per_char == 5
    assert config.weak_practice.line_length == 20
    assert config.weak_practice.seed == -1
    assert config.weak_practice.weighted_repetitions is False


def test_from_dict_ai_non_dict_falls_back_to_defaults() -> None:
    """ai 段非 dict → 默认值（1011 行）。"""
    config = RuntimeConfig._from_dict({"ai": "x"})

    assert config.ai.provider == "deepseek"
    # __post_init__ 按 provider 补默认 base_url / model（deepseek）
    assert config.ai.base_url == "https://api.deepseek.com"
    assert config.ai.model == "deepseek-chat"
    assert config.ai.api_format == "openai_chat"
    assert config.ai.timeout == 30.0
    assert config.ai.max_chars == 300


def test_from_dict_ui_non_dict_falls_back_to_empty() -> None:
    """ui 段非 dict → 空 dict（1023 行）。"""
    config = RuntimeConfig._from_dict({"ui": 42})

    assert config.ui == {}


def test_from_dict_overrides_invalid_entries_are_dropped() -> None:
    """刷新覆盖里非法 mode / 非 int 秒数 / bool 秒数 → 丢弃该条目
    （950 行非法 mode、953 行非 int 秒数；953 行已有既有测试覆盖，
    本则锁定非法 mode 分支并回归非 int 秒数语义）。"""
    config = RuntimeConfig._from_dict(
        {
            "source_refresh_overrides": {
                "a.example.com": {"mode": "interval", "interval_seconds": "60"},
                "b.example.com": {"mode": "interval", "interval_seconds": True},
                "c.example.com": {"mode": "interval", "interval_seconds": 120},
                "d.example.com": {"mode": "bogus", "interval_seconds": 60},
            }
        }
    )

    assert config.source_refresh_overrides.overrides == {
        "c.example.com": {"mode": "interval", "interval_seconds": 120}
    }


# ---------------------------------------------------------------------------
# _ui_get / _safe_str 辅助（1087、1105 行）
# ---------------------------------------------------------------------------


def test_ui_get_returns_default_when_intermediate_is_not_dict() -> None:
    """_ui_get 中间值非 dict → 返回 default（1087 行）。"""
    config = RuntimeConfig._fresh_with_builtin()
    config.ui = {"reader": "not-a-dict"}

    assert config._ui_get("reader", "font") == ""
    assert config._ui_get("reader", "font", default="fallback") == "fallback"


def test_safe_str_blank_with_allow_empty_false_returns_default() -> None:
    """_safe_str 空白串 + allow_empty=False → 默认值（1105 行）。"""
    assert RuntimeConfig._safe_str("", "dflt", allow_empty=False) == "dflt"
    assert RuntimeConfig._safe_str("   ", "dflt", allow_empty=False) == "dflt"
    assert RuntimeConfig._safe_str("ok", "dflt", allow_empty=False) == "ok"


# ---------------------------------------------------------------------------
# remove_blocked_content_hash：不存在分支（1222 行）
# ---------------------------------------------------------------------------


def test_remove_blocked_content_hash_missing_returns_false_without_save(
    tmp_path: Path,
) -> None:
    """移除不存在的屏蔽哈希 → 返回 False 且不写盘（1222 行）。"""
    config, target = _fresh_config_with_path(tmp_path)
    config.blocked_content_hashes = ["abc"]

    assert config.remove_blocked_content_hash("zzz") is False

    assert config.blocked_content_hashes == ["abc"]
    assert not target.exists()  # 未调用 _save_to_file


# ---------------------------------------------------------------------------
# _save_to_file：锁 / 合并 / 原子写分支（1457–1505 行）
# ---------------------------------------------------------------------------


def test_save_to_file_without_fcntl(monkeypatch, tmp_path: Path) -> None:
    """fcntl 为 None 时跳过加锁、照常写回（1457->1462 弧）。"""
    monkeypatch.setattr("src.backend.config.runtime_config.fcntl", None)
    config, target = _fresh_config_with_path(tmp_path)

    config._save_to_file()

    assert _read_json(target)["schema_version"] == 2


def test_save_to_file_lock_failure_degrades(monkeypatch, tmp_path: Path) -> None:
    """lockf 抛 OSError → 降级继续写（1459–1460 行）。"""
    monkeypatch.setattr(
        "src.backend.config.runtime_config.fcntl",
        types.SimpleNamespace(lockf=_raise_oserror),
    )
    config, target = _fresh_config_with_path(tmp_path)

    config._save_to_file()

    assert _read_json(target)["schema_version"] == 2


def test_save_to_file_existing_non_dict_is_treated_as_empty(
    tmp_path: Path,
) -> None:
    """磁盘已有文件是合法 JSON 但非 dict → 按空表合并、照常写回（1466 行）。"""
    config, target = _fresh_config_with_path(tmp_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("[1, 2, 3]", encoding="utf-8")

    config._save_to_file()

    saved = _read_json(target)
    assert saved["schema_version"] == 2
    assert "text_sources" in saved


def test_save_to_file_serialize_failure_skips_tmp_cleanup(
    monkeypatch, tmp_path: Path
) -> None:
    """_to_dict 抛错 → tmp 从未创建，exists 假分支直出、不抛错（1502->exit 弧）。"""
    monkeypatch.setattr(RuntimeConfig, "_to_dict", _raise_runtime_error)
    config, target = _fresh_config_with_path(tmp_path)

    config._save_to_file()  # 不抛错

    assert not list(tmp_path.glob(".*.tmp"))  # ADR-656 唯一名 staged 已清理
    assert not target.exists()


def test_save_to_file_replace_failure_cleans_tmp(monkeypatch, tmp_path: Path) -> None:
    """os.replace 失败 → 记错并清理临时文件，不抛错（1502 真分支 + 1503 行）。"""
    monkeypatch.setattr(os, "replace", _raise_oserror)
    config, target = _fresh_config_with_path(tmp_path)

    config._save_to_file()

    assert not list(tmp_path.glob(".*.tmp"))  # ADR-656 唯一名 staged 已清理
    assert target.exists()  # "a+" 打开创建的空目标仍在
    assert target.read_text(encoding="utf-8") == ""


def test_save_to_file_replace_and_unlink_failure_is_swallowed(
    monkeypatch, tmp_path: Path
) -> None:
    """os.replace 与 tmp unlink 双双失败 → 仍不抛错（1504–1505 行）。"""
    monkeypatch.setattr(os, "replace", _raise_oserror)
    monkeypatch.setattr(os, "unlink", _raise_oserror)
    config, target = _fresh_config_with_path(tmp_path)

    config._save_to_file()

    # unlink 失败，唯一名 staged tmp 残留（ADR-656）
    assert list(tmp_path.glob(".*.tmp"))


# ---------------------------------------------------------------------------
# reload：空路径分支（1509 行）
# ---------------------------------------------------------------------------


def test_reload_missing_path_is_noop(tmp_path: Path) -> None:
    """reload 时 _config_path 指向不存在的文件 → 不做任何事（1509->exit 弧）。"""
    config, target = _fresh_config_with_path(tmp_path)
    config.typing_history_max_records = 1234

    config.reload()

    assert config.typing_history_max_records == 1234
    assert not target.exists()
