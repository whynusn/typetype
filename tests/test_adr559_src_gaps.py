"""ADR-559: runtime_config.py 第二段剩余单点盲区目标测试收口。

目标：``src/backend/config/runtime_config.py`` 87%（911 句 / 105 缺失 /
53 未走完弧）中 ``load_from_file`` / 迁移 / ``_from_dict`` 前段（448–860
行）→ 该段 0 缺失。剩余缺口（``_from_dict`` 后段 / 写盘与 repo 写操作
段，884 行之后）按段留待后续 ADR 收口。

生产代码与 QML 一字未动；本文件只加测试。
"""

from __future__ import annotations

import json
import types
import os
from pathlib import Path

from src.backend.config.runtime_config import (
    RuntimeConfig,
    SourceRepoEntry,
)


def _fresh_v2() -> dict:
    return RuntimeConfig._fresh_with_builtin()._to_dict()


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _raise_oserror(*args, **kwargs):
    raise OSError("mocked failure for test")


# ---------------------------------------------------------------------------
# load_from_file：默认路径 / 损坏文件 / 迁移后不再写回 / 占位清理
# ---------------------------------------------------------------------------


def test_load_from_file_none_path_uses_user_config_path(
    monkeypatch, tmp_path: Path
) -> None:
    """load_from_file() 无参时走 user_config_path()（448 行）。"""
    user_config = tmp_path / "user" / "config.json"
    _write_json(user_config, _fresh_v2())
    monkeypatch.setattr(
        "src.backend.config.runtime_config.user_config_path",
        lambda: user_config,
    )

    config = RuntimeConfig.load_from_file()

    assert config._config_path == str(user_config)
    assert config.text_source_config.default_key == "builtin_demo"


def test_load_corrupted_json_falls_back_to_defaults_and_rewrites(
    monkeypatch, tmp_path: Path
) -> None:
    """损坏 JSON → 默认配置 + 补默认订阅/来源并写回（454–461 行）。"""
    monkeypatch.setattr(
        "src.backend.config.runtime_config.user_config_dir",
        lambda: tmp_path,  # 隔离真实 font_config.json 副作用
    )
    user_config = tmp_path / "user" / "config.json"
    user_config.parent.mkdir(parents=True)
    user_config.write_text("{not json", encoding="utf-8")

    config = RuntimeConfig.load_from_file(str(user_config))

    assert config.text_source_config.default_key == "builtin_demo"
    assert len(config.text_source_config.sources) == 5
    assert len(config.source_repos.repos) == 2
    saved = _read_json(user_config)
    assert saved["schema_version"] == 2
    assert "builtin_demo" in saved["text_sources"]


def test_load_migrated_v1_without_reseed_or_default_fix_does_not_resave(
    monkeypatch, tmp_path: Path
) -> None:
    """迁移后无须补种/修默认键 → elif 为假，不再 _save_to_file（486->488 弧）。

    断言：文件仍是 _write_migrated 写回的迁移后原文（无 wenlai 等全量段），
    内存里的配置则已按 _from_dict 补全。
    """
    monkeypatch.setattr(
        "src.backend.config.runtime_config.user_config_dir",
        lambda: tmp_path,
    )
    user_config = tmp_path / "user" / "config.json"
    _write_json(
        user_config,
        {
            "text_sources": {
                "local1": {"label": "本地一", "local_path": "/data/one.txt"},
            },
            "source_repos": [
                {"url": "https://real.example.com/repo.json", "enabled": True},
            ],
        },
    )

    config = RuntimeConfig.load_from_file(str(user_config))

    saved = _read_json(user_config)
    assert saved["schema_version"] == 2
    assert "wenlai" not in saved, "迁移后无变更时不应再全量写回"
    assert config.text_source_config.default_key == "local1"
    assert [r.url for r in config.source_repos.repos] == [
        "https://real.example.com/repo.json",
    ]


def test_load_v2_cleans_stale_repo_but_keeps_valid_repo(tmp_path: Path) -> None:
    """干净 v2：占位清理后订阅非空 → 内层 if 为假，直接写回（497->499 弧）。"""
    user_config = tmp_path / "user" / "config.json"
    v2 = _fresh_v2()
    v2["source_repos"] = [
        {"url": "https://real.example.com/repo.json", "enabled": True},
        {"url": "https://example.org/ott-repo.json", "enabled": True},
    ]
    _write_json(user_config, v2)

    config = RuntimeConfig.load_from_file(str(user_config))

    assert [r.url for r in config.source_repos.repos] == [
        "https://real.example.com/repo.json",
    ]
    saved = _read_json(user_config)
    assert [r["url"] for r in saved["source_repos"]] == [
        "https://real.example.com/repo.json",
    ]


# ---------------------------------------------------------------------------
# _migrate_legacy_v1 / _merge_font_config：非 dict 条目与 font 折叠分支
# ---------------------------------------------------------------------------


def test_migrate_skips_non_dict_text_source_entry(monkeypatch, tmp_path: Path) -> None:
    """text_sources 里的非 dict 条目直接跳过（587 行）。"""
    monkeypatch.setattr(
        "src.backend.config.runtime_config.user_config_dir",
        lambda: tmp_path,
    )

    migrated = RuntimeConfig._migrate_legacy_v1(
        {
            "text_sources": {
                "bad": "not-a-dict",
                "good": {"label": "好", "local_path": "/data/good.txt"},
            },
        }
    )

    assert migrated["text_sources"] == {
        "good": {"label": "好", "local_path": "/data/good.txt"},
    }


def test_merge_font_config_invalid_json_is_noop(monkeypatch, tmp_path: Path) -> None:
    """font_config.json 解析失败 → 直接返回，不写 ui（638–639 行）。"""
    monkeypatch.setattr(
        "src.backend.config.runtime_config.user_config_dir",
        lambda: tmp_path,
    )
    (tmp_path / "font_config.json").write_text("{bad json", encoding="utf-8")

    data: dict = {}
    RuntimeConfig._merge_font_config(data)

    assert data == {}


def test_merge_font_config_unreadable_file_is_noop(monkeypatch, tmp_path: Path) -> None:
    """font_config.json 不可读（OSError）→ 直接返回（638–639 行）。"""
    monkeypatch.setattr(
        "src.backend.config.runtime_config.user_config_dir",
        lambda: tmp_path,
    )
    (tmp_path / "font_config.json").mkdir()

    data: dict = {}
    RuntimeConfig._merge_font_config(data)

    assert data == {}


def test_merge_font_config_non_string_reader_font_path_is_noop(
    monkeypatch, tmp_path: Path
) -> None:
    """reader_font_path 非字符串 / 为空 → 直接返回（642 行）。"""
    monkeypatch.setattr(
        "src.backend.config.runtime_config.user_config_dir",
        lambda: tmp_path,
    )
    font_cfg = tmp_path / "font_config.json"

    font_cfg.write_text(json.dumps({"reader_font_path": 123}), encoding="utf-8")
    data: dict = {}
    RuntimeConfig._merge_font_config(data)
    assert data == {}

    font_cfg.write_text(json.dumps({"reader_font_path": ""}), encoding="utf-8")
    data = {}
    RuntimeConfig._merge_font_config(data)
    assert data == {}


def test_merge_font_config_non_dict_ui_is_replaced(monkeypatch, tmp_path: Path) -> None:
    """ui 非 dict → 重建为空 dict 再合入 reader_font_path（645 行）。"""
    monkeypatch.setattr(
        "src.backend.config.runtime_config.user_config_dir",
        lambda: tmp_path,
    )
    (tmp_path / "font_config.json").write_text(
        json.dumps({"reader_font_path": "/fonts/x.ttf"}), encoding="utf-8"
    )

    data: dict = {"ui": "not-a-dict"}
    RuntimeConfig._merge_font_config(data)

    assert data["ui"] == {"reader_font_path": "/fonts/x.ttf"}


# ---------------------------------------------------------------------------
# _write_migrated：fcntl 缺失 / 锁失败 / 写回失败清理
# ---------------------------------------------------------------------------


def test_write_migrated_without_fcntl(monkeypatch, tmp_path: Path) -> None:
    """fcntl 为 None 时跳过加锁、照常原子写回（660->664 弧）。"""
    monkeypatch.setattr("src.backend.config.runtime_config.fcntl", None)
    target = tmp_path / "config.json"

    RuntimeConfig._write_migrated(str(target), {"schema_version": 2, "x": 1})

    assert _read_json(target) == {"schema_version": 2, "x": 1}


def test_write_migrated_lock_failure_degrades(monkeypatch, tmp_path: Path) -> None:
    """lockf 抛 OSError → 降级继续写（662–663 行）。"""
    monkeypatch.setattr(
        "src.backend.config.runtime_config.fcntl",
        types.SimpleNamespace(lockf=_raise_oserror),
    )
    target = tmp_path / "config.json"

    RuntimeConfig._write_migrated(str(target), {"schema_version": 2, "x": 1})

    assert _read_json(target) == {"schema_version": 2, "x": 1}


def test_write_migrated_replace_failure_cleans_tmp(monkeypatch, tmp_path: Path) -> None:
    """os.replace 失败 → 记错并清理临时文件，不抛错（671–676 行）。"""
    monkeypatch.setattr(os, "replace", _raise_oserror)
    target = tmp_path / "config.json"

    RuntimeConfig._write_migrated(str(target), {"schema_version": 2})

    assert not (tmp_path / "config.json.tmp").exists()
    assert target.exists()  # "a+" 打开创建的空目标仍在
    assert target.read_text(encoding="utf-8") == ""


def test_write_migrated_replace_failure_tmp_unlink_failure_is_swallowed(
    monkeypatch, tmp_path: Path
) -> None:
    """os.replace 与 tmp unlink 双双失败 → 仍不抛错（676–677 行）。"""
    monkeypatch.setattr(os, "replace", _raise_oserror)
    monkeypatch.setattr(os, "unlink", _raise_oserror)
    target = tmp_path / "config.json"

    RuntimeConfig._write_migrated(str(target), {"schema_version": 2})

    assert (tmp_path / "config.json.tmp").exists()  # unlink 失败，tmp 残留


def test_write_migrated_target_is_directory_skips_tmp_cleanup(
    tmp_path: Path,
) -> None:
    """目标是目录 → 打开即失败，tmp 从未创建，exists 假分支直出（674->exit 弧）。"""
    target = tmp_path / "cfgdir"
    target.mkdir()

    RuntimeConfig._write_migrated(str(target), {"schema_version": 2})  # 不抛错

    assert not (tmp_path / "cfgdir.tmp").exists()


# ---------------------------------------------------------------------------
# ensure 辅助：默认订阅早退 / 用户配置首次生成
# ---------------------------------------------------------------------------


def test_ensure_builtin_default_repo_is_noop_when_repos_exist() -> None:
    """已有订阅时 _ensure_builtin_default_repo 直接返回（681 行）。"""
    config = RuntimeConfig()
    config.source_repos.repos.append(
        SourceRepoEntry(url="https://real.example.com/repo.json", enabled=True)
    )

    config._ensure_builtin_default_repo()

    assert len(config.source_repos.repos) == 1
    assert config.source_repos.repos[0].url == "https://real.example.com/repo.json"


def test_ensure_user_config_exists_creates_missing_file(
    monkeypatch, tmp_path: Path
) -> None:
    """目标不存在 → 建父目录并写入全新默认配置（768–773 行）。"""
    target = tmp_path / "newdir" / "config.json"
    monkeypatch.setattr(
        "src.backend.config.runtime_config.user_config_path",
        lambda: target,
    )

    result = RuntimeConfig.ensure_user_config_exists()

    assert result == str(target)
    saved = _read_json(target)
    assert saved["schema_version"] == 2
    assert "builtin_demo" in saved["text_sources"]


# ---------------------------------------------------------------------------
# _ensure_config_sections：损坏重建 / 来源表合并 / 缺省段写回
# ---------------------------------------------------------------------------


def test_ensure_config_sections_regenerates_corrupted_file(
    tmp_path: Path,
) -> None:
    """损坏 JSON → 用默认配置重建并写回（786–799 行）。"""
    target = tmp_path / "config.json"
    target.write_text("{broken", encoding="utf-8")

    RuntimeConfig._ensure_config_sections(target)

    saved = _read_json(target)
    assert saved["schema_version"] == 2
    assert "builtin_demo" in saved["text_sources"]


def test_ensure_config_sections_regenerate_write_failure_is_swallowed(
    tmp_path: Path,
) -> None:
    """损坏文件且写回也失败（目标是目录）→ 两层异常都吞掉（797–798 行）。"""
    target = tmp_path / "cfgdir"
    target.mkdir()

    RuntimeConfig._ensure_config_sections(target)  # 不抛错

    assert target.is_dir()


def test_ensure_config_sections_regenerate_without_fcntl(
    monkeypatch, tmp_path: Path
) -> None:
    """损坏重建写回时 fcntl 为 None → 跳过加锁、照常重建（792->796 弧）。"""
    monkeypatch.setattr("src.backend.config.runtime_config.fcntl", None)
    target = tmp_path / "config.json"
    target.write_text("{broken", encoding="utf-8")

    RuntimeConfig._ensure_config_sections(target)

    saved = _read_json(target)
    assert saved["schema_version"] == 2
    assert "builtin_demo" in saved["text_sources"]


def test_ensure_config_sections_regenerate_lock_failure_degrades(
    monkeypatch, tmp_path: Path
) -> None:
    """损坏重建写回时 lockf 抛 OSError → 降级继续写（794–795 行）。"""
    monkeypatch.setattr(
        "src.backend.config.runtime_config.fcntl",
        types.SimpleNamespace(lockf=_raise_oserror),
    )
    target = tmp_path / "config.json"
    target.write_text("{broken", encoding="utf-8")

    RuntimeConfig._ensure_config_sections(target)

    saved = _read_json(target)
    assert saved["schema_version"] == 2
    assert "builtin_demo" in saved["text_sources"]


def test_ensure_config_sections_replaces_all_invalid_text_sources(
    tmp_path: Path,
) -> None:
    """text_sources 全是非 dict 条目 → 整体换成默认来源表（829–832 行）。"""
    target = tmp_path / "config.json"
    v2 = _fresh_v2()
    v2["text_sources"] = {"a": "not-a-dict"}
    _write_json(target, v2)

    RuntimeConfig._ensure_config_sections(target)

    saved = _read_json(target)
    assert set(saved["text_sources"]) == set(_fresh_v2()["text_sources"])
    assert saved["default_text_source_key"] == "builtin_demo"


def test_ensure_config_sections_drops_invalid_text_source_entries(
    tmp_path: Path,
) -> None:
    """text_sources 部分非法 → 只保留合法条目并修默认键（833–840 行）。"""
    target = tmp_path / "config.json"
    v2 = _fresh_v2()
    v2["text_sources"] = {
        "good": {"label": "好", "local_path": "/data/good.txt"},
        "bad": "not-a-dict",
    }
    _write_json(target, v2)

    RuntimeConfig._ensure_config_sections(target)

    saved = _read_json(target)
    assert saved["text_sources"] == {
        "good": {"label": "好", "local_path": "/data/good.txt"},
    }
    assert saved["default_text_source_key"] == "good"


def test_ensure_config_sections_repairs_unknown_default_key(
    tmp_path: Path,
) -> None:
    """默认键不在来源表里 → 指向第一个来源（838–840 行）。"""
    target = tmp_path / "config.json"
    v2 = _fresh_v2()
    v2["text_sources"] = {
        "good": {"label": "好", "local_path": "/data/good.txt"},
    }
    v2["default_text_source_key"] = "missing-key"
    _write_json(target, v2)

    RuntimeConfig._ensure_config_sections(target)

    saved = _read_json(target)
    assert saved["default_text_source_key"] == "good"


def test_ensure_config_sections_empty_text_sources_clears_default_key(
    tmp_path: Path,
) -> None:
    """text_sources 为空 dict 且缺默认键 → 默认键置空串（841–845 行）。"""
    target = tmp_path / "config.json"
    v2 = _fresh_v2()
    v2["text_sources"] = {}
    del v2["default_text_source_key"]
    _write_json(target, v2)

    RuntimeConfig._ensure_config_sections(target)

    saved = _read_json(target)
    assert saved["text_sources"] == {}
    assert saved["default_text_source_key"] == ""


def test_ensure_config_sections_empty_text_sources_with_valid_default_key_is_noop(
    tmp_path: Path,
) -> None:
    """text_sources 为空 dict 但默认键合法 → elif 为假，不写回（841->847 弧）。"""
    target = tmp_path / "config.json"
    v2 = _fresh_v2()
    v2["text_sources"] = {}
    v2["default_text_source_key"] = "builtin_demo"
    _write_json(target, v2)
    mtime_before = target.stat().st_mtime_ns

    RuntimeConfig._ensure_config_sections(target)

    saved = _read_json(target)
    assert saved["text_sources"] == {}
    assert saved["default_text_source_key"] == "builtin_demo"
    assert target.stat().st_mtime_ns == mtime_before, "无变更时不应写回"


def test_ensure_config_sections_merge_write_without_fcntl(
    monkeypatch, tmp_path: Path
) -> None:
    """合并写回时 fcntl 为 None → 跳过加锁、照常写（851->855 弧）。"""
    monkeypatch.setattr("src.backend.config.runtime_config.fcntl", None)
    target = tmp_path / "config.json"
    v2 = _fresh_v2()
    del v2["wenlai"]
    _write_json(target, v2)

    RuntimeConfig._ensure_config_sections(target)

    assert "wenlai" in _read_json(target)


def test_ensure_config_sections_merge_write_lock_failure_degrades(
    monkeypatch, tmp_path: Path
) -> None:
    """合并写回时 lockf 抛 OSError → 降级继续写（853–854 行）。"""
    monkeypatch.setattr(
        "src.backend.config.runtime_config.fcntl",
        types.SimpleNamespace(lockf=_raise_oserror),
    )
    target = tmp_path / "config.json"
    v2 = _fresh_v2()
    del v2["wenlai"]
    _write_json(target, v2)

    RuntimeConfig._ensure_config_sections(target)

    assert "wenlai" in _read_json(target)


def test_ensure_config_sections_merge_write_failure_is_swallowed(
    monkeypatch, tmp_path: Path
) -> None:
    """合并写回时 open("w") 抛 OSError → 记错、不抛错、文件不动（856–857 行）。"""
    target = tmp_path / "config.json"
    v2 = _fresh_v2()
    del v2["wenlai"]
    _write_json(target, v2)
    orig_open = Path.open

    def _guarded_open(self, mode="r", *args, **kwargs):
        if self == target and "w" in str(mode):
            raise OSError("mocked write failure")
        return orig_open(self, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", _guarded_open)

    RuntimeConfig._ensure_config_sections(target)  # 不抛错

    assert "wenlai" not in _read_json(target)
