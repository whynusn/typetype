"""ADR-555: 两处近失模块剩余单点盲区目标测试收口。

目标：
- ``src/backend/config/app_paths.py`` 62%（129 句 / 42 缺失 / 9 未走完弧）
  → 100%。
- ``src/backend/integration/json_typing_history_store.py`` 30%（38 句 / 25 缺失）
  → 100%。

生产代码与 QML 一字未动；本文件只加测试。
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.backend.config import app_paths
from src.backend.integration.json_typing_history_store import (
    JsonTypingHistoryStore,
)


# ---------------------------------------------------------------------------
# app_paths.py：平台分支
# ---------------------------------------------------------------------------


def _darwin(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(
        "src.backend.config.app_paths.platform.system", lambda: "Darwin"
    )
    monkeypatch.setattr("src.backend.config.app_paths.Path.home", lambda: tmp_path)


def _windows(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, appdata: Path | None
) -> None:
    monkeypatch.setattr(
        "src.backend.config.app_paths.platform.system", lambda: "Windows"
    )
    monkeypatch.setattr("src.backend.config.app_paths.Path.home", lambda: tmp_path)
    if appdata is None:
        monkeypatch.delenv("APPDATA", raising=False)
    else:
        monkeypatch.setenv("APPDATA", str(appdata))


def _linux(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr("src.backend.config.app_paths.platform.system", lambda: "Linux")
    monkeypatch.setattr("src.backend.config.app_paths.Path.home", lambda: tmp_path)
    # ADR-651 起 Linux 尊重 XDG_*，默认口径断言须先清掉宿主环境
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)


def test_windows_root_with_appdata(monkeypatch, tmp_path: Path) -> None:
    appdata = tmp_path / "roaming"
    _windows(monkeypatch, tmp_path, appdata)

    assert app_paths.user_config_dir() == appdata / "TypeType"
    assert app_paths.user_config_path() == appdata / "TypeType" / "config.json"


def test_windows_root_without_appdata_falls_back_to_home(
    monkeypatch, tmp_path: Path
) -> None:
    _windows(monkeypatch, tmp_path, None)

    assert app_paths.user_config_dir() == tmp_path / "AppData" / "Roaming" / "TypeType"


def test_windows_user_data_dir_is_root(monkeypatch, tmp_path: Path) -> None:
    appdata = tmp_path / "roaming"
    _windows(monkeypatch, tmp_path, appdata)

    assert app_paths.user_data_dir() == appdata / "TypeType"
    assert app_paths.user_texts_dir() == appdata / "TypeType" / "texts"


def test_linux_user_data_dir(monkeypatch, tmp_path: Path) -> None:
    _linux(monkeypatch, tmp_path)

    assert app_paths.user_data_dir() == tmp_path / ".local" / "share" / "typetype"
    assert app_paths.user_config_dir() == tmp_path / ".config" / "typetype"


def test_typing_history_path(monkeypatch, tmp_path: Path) -> None:
    _darwin(monkeypatch, tmp_path)

    assert (
        app_paths.typing_history_path()
        == tmp_path
        / "Library"
        / "Application Support"
        / "TypeType"
        / "typing_history.json"
    )


def test_slice_metrics_prefs_path(monkeypatch, tmp_path: Path) -> None:
    _darwin(monkeypatch, tmp_path)

    assert (
        app_paths.slice_metrics_prefs_path()
        == tmp_path
        / "Library"
        / "Application Support"
        / "TypeType"
        / "slice_metrics_prefs.json"
    )


def test_open_library_view_state_path(monkeypatch, tmp_path: Path) -> None:
    _darwin(monkeypatch, tmp_path)

    assert (
        app_paths.open_library_view_state_path()
        == tmp_path
        / "Library"
        / "Application Support"
        / "TypeType"
        / "open_library_view_state.json"
    )


def test_text_slice_progress_path(monkeypatch, tmp_path: Path) -> None:
    _darwin(monkeypatch, tmp_path)

    assert (
        app_paths.text_slice_progress_path()
        == tmp_path
        / "Library"
        / "Application Support"
        / "TypeType"
        / "text_slice_progress.json"
    )


def test_user_indexes_and_registry_cache_dirs(monkeypatch, tmp_path: Path) -> None:
    _darwin(monkeypatch, tmp_path)
    root = tmp_path / "Library" / "Application Support" / "TypeType"

    assert app_paths.user_indexes_dir() == root / "indexes"
    assert app_paths.registry_cache_dir() == root / "registry_cache"


def test_user_ziti_trainer_fonts_dir_names(monkeypatch, tmp_path: Path) -> None:
    # 目录名用字面量钉死：播种测试只断言“落在 user_*_dir() 返回处”，
    # 目录名本身被改时测不出来（ADR-555 探针 A8/A9/A10 曾漏网）。
    _darwin(monkeypatch, tmp_path)
    root = tmp_path / "Library" / "Application Support" / "TypeType"

    assert app_paths.user_ziti_dir() == root / "ziti"
    assert app_paths.user_trainer_dir() == root / "trainer"
    assert app_paths.user_fonts_dir() == root / "fonts"


# ---------------------------------------------------------------------------
# app_paths.py：播种函数
# ---------------------------------------------------------------------------


def _repo_resources() -> Path:
    return Path(app_paths.__file__).resolve().parents[3] / "resources"


def test_ensure_user_texts_seeded_missing_source_returns_zero(
    monkeypatch, tmp_path: Path
) -> None:
    _darwin(monkeypatch, tmp_path)

    assert app_paths.ensure_user_texts_seeded(tmp_path / "no-such-dir") == 0


def test_ensure_user_texts_seeded_empty_source_returns_zero(
    monkeypatch, tmp_path: Path
) -> None:
    _darwin(monkeypatch, tmp_path)
    source_dir = tmp_path / "empty"
    source_dir.mkdir()

    assert app_paths.ensure_user_texts_seeded(source_dir) == 0


def test_ensure_user_texts_seeded_default_source(monkeypatch, tmp_path: Path) -> None:
    _darwin(monkeypatch, tmp_path)
    expected = sorted(p.name for p in (_repo_resources() / "texts").glob("*.txt"))
    assert expected

    copied = app_paths.ensure_user_texts_seeded()

    target_dir = app_paths.user_texts_dir()
    assert copied == len(expected)
    assert sorted(p.name for p in target_dir.glob("*.txt")) == expected


def test_ensure_user_ziti_seeded_missing_source_returns_zero(
    monkeypatch, tmp_path: Path
) -> None:
    _darwin(monkeypatch, tmp_path)

    assert app_paths.ensure_user_ziti_seeded(tmp_path / "no-such-dir") == 0


def test_ensure_user_ziti_seeded_empty_source_returns_zero(
    monkeypatch, tmp_path: Path
) -> None:
    _darwin(monkeypatch, tmp_path)
    source_dir = tmp_path / "empty"
    source_dir.mkdir()

    assert app_paths.ensure_user_ziti_seeded(source_dir) == 0


def test_ensure_user_ziti_seeded_default_source(monkeypatch, tmp_path: Path) -> None:
    _darwin(monkeypatch, tmp_path)
    expected = sorted(p.name for p in (_repo_resources() / "ziti").glob("*.txt"))
    assert expected

    copied = app_paths.ensure_user_ziti_seeded()

    target_dir = app_paths.user_ziti_dir()
    assert copied == len(expected)
    assert sorted(p.name for p in target_dir.glob("*.txt")) == expected


def test_ensure_user_ziti_seeded_does_not_overwrite_existing_file(
    monkeypatch, tmp_path: Path
) -> None:
    _darwin(monkeypatch, tmp_path)
    source_dir = tmp_path / "seed"
    source_dir.mkdir()
    (source_dir / "demo.txt").write_text("seed", encoding="utf-8")
    (source_dir / "other.txt").write_text("other", encoding="utf-8")
    target_dir = app_paths.user_ziti_dir()
    target_dir.mkdir(parents=True)
    (target_dir / "demo.txt").write_text("user", encoding="utf-8")

    copied = app_paths.ensure_user_ziti_seeded(source_dir)

    assert copied == 1
    assert (target_dir / "demo.txt").read_text(encoding="utf-8") == "user"
    assert (target_dir / "other.txt").read_text(encoding="utf-8") == "other"


def test_ensure_user_trainer_seeded_missing_source_returns_zero(
    monkeypatch, tmp_path: Path
) -> None:
    _darwin(monkeypatch, tmp_path)

    assert app_paths.ensure_user_trainer_seeded(tmp_path / "no-such-dir") == 0


def test_ensure_user_trainer_seeded_empty_source_returns_zero(
    monkeypatch, tmp_path: Path
) -> None:
    _darwin(monkeypatch, tmp_path)
    source_dir = tmp_path / "empty"
    source_dir.mkdir()

    assert app_paths.ensure_user_trainer_seeded(source_dir) == 0


def test_ensure_user_trainer_seeded_default_source(monkeypatch, tmp_path: Path) -> None:
    _darwin(monkeypatch, tmp_path)
    expected = sorted(p.name for p in (_repo_resources() / "trainer").glob("*.txt"))
    assert expected

    copied = app_paths.ensure_user_trainer_seeded()

    target_dir = app_paths.user_trainer_dir()
    assert copied == len(expected)
    assert sorted(p.name for p in target_dir.glob("*.txt")) == expected


def test_ensure_user_trainer_seeded_does_not_overwrite_existing_file(
    monkeypatch, tmp_path: Path
) -> None:
    _darwin(monkeypatch, tmp_path)
    source_dir = tmp_path / "seed"
    source_dir.mkdir()
    (source_dir / "demo.txt").write_text("seed", encoding="utf-8")
    (source_dir / "other.txt").write_text("other", encoding="utf-8")
    target_dir = app_paths.user_trainer_dir()
    target_dir.mkdir(parents=True)
    (target_dir / "demo.txt").write_text("user", encoding="utf-8")

    copied = app_paths.ensure_user_trainer_seeded(source_dir)

    assert copied == 1
    assert (target_dir / "demo.txt").read_text(encoding="utf-8") == "user"
    assert (target_dir / "other.txt").read_text(encoding="utf-8") == "other"


def test_ensure_user_fonts_seeded_missing_source_returns_zero(
    monkeypatch, tmp_path: Path
) -> None:
    _darwin(monkeypatch, tmp_path)

    assert app_paths.ensure_user_fonts_seeded(tmp_path / "no-such-dir") == 0


def test_ensure_user_fonts_seeded_empty_source_returns_zero(
    monkeypatch, tmp_path: Path
) -> None:
    _darwin(monkeypatch, tmp_path)
    source_dir = tmp_path / "empty"
    source_dir.mkdir()

    assert app_paths.ensure_user_fonts_seeded(source_dir) == 0


def test_ensure_user_fonts_seeded_copies_ttf_and_otf_only(
    monkeypatch, tmp_path: Path
) -> None:
    _darwin(monkeypatch, tmp_path)
    source_dir = tmp_path / "seed"
    source_dir.mkdir()
    (source_dir / "a.ttf").write_bytes(b"ttf-a")
    (source_dir / "b.otf").write_bytes(b"otf-b")
    (source_dir / "c.txt").write_text("ignored", encoding="utf-8")

    copied = app_paths.ensure_user_fonts_seeded(source_dir)

    target_dir = app_paths.user_fonts_dir()
    assert copied == 2
    assert (target_dir / "a.ttf").read_bytes() == b"ttf-a"
    assert (target_dir / "b.otf").read_bytes() == b"otf-b"
    assert not (target_dir / "c.txt").exists()


def test_ensure_user_fonts_seeded_only_otf_covers_empty_ttf_loop(
    monkeypatch, tmp_path: Path
) -> None:
    _darwin(monkeypatch, tmp_path)
    source_dir = tmp_path / "seed"
    source_dir.mkdir()
    (source_dir / "only.otf").write_bytes(b"otf")

    copied = app_paths.ensure_user_fonts_seeded(source_dir)

    assert copied == 1
    assert (app_paths.user_fonts_dir() / "only.otf").read_bytes() == b"otf"


def test_ensure_user_fonts_seeded_does_not_overwrite_existing_files(
    monkeypatch, tmp_path: Path
) -> None:
    _darwin(monkeypatch, tmp_path)
    source_dir = tmp_path / "seed"
    source_dir.mkdir()
    (source_dir / "a.ttf").write_bytes(b"seed-ttf")
    (source_dir / "b.otf").write_bytes(b"seed-otf")
    (source_dir / "c.ttf").write_bytes(b"seed-c")
    target_dir = app_paths.user_fonts_dir()
    target_dir.mkdir(parents=True)
    (target_dir / "a.ttf").write_bytes(b"user-ttf")
    (target_dir / "b.otf").write_bytes(b"user-otf")

    copied = app_paths.ensure_user_fonts_seeded(source_dir)

    assert copied == 1
    assert (target_dir / "a.ttf").read_bytes() == b"user-ttf"
    assert (target_dir / "b.otf").read_bytes() == b"user-otf"
    assert (target_dir / "c.ttf").read_bytes() == b"seed-c"


def test_ensure_user_fonts_seeded_default_source(monkeypatch, tmp_path: Path) -> None:
    _darwin(monkeypatch, tmp_path)
    fonts_dir = _repo_resources() / "fonts"
    expected_ttf = sorted(p.name for p in fonts_dir.glob("*.ttf"))
    expected_otf = sorted(p.name for p in fonts_dir.glob("*.otf"))
    assert expected_ttf

    copied = app_paths.ensure_user_fonts_seeded()

    target_dir = app_paths.user_fonts_dir()
    assert copied == len(expected_ttf) + len(expected_otf)
    assert sorted(p.name for p in target_dir.glob("*.ttf")) == expected_ttf
    assert sorted(p.name for p in target_dir.glob("*.otf")) == expected_otf


# ---------------------------------------------------------------------------
# app_paths.py：OTT 默认地址与高频字
# ---------------------------------------------------------------------------


def test_builtin_ott_repo_dir() -> None:
    assert (
        app_paths.builtin_ott_repo_dir()
        == Path(app_paths.__file__).resolve().parents[3] / "resources" / "ott-repo"
    )


def test_builtin_ott_repo_url() -> None:
    url = app_paths.builtin_ott_repo_url()

    assert url.startswith("file://")
    assert url == (app_paths.builtin_ott_repo_dir() / "ott-repo.json").as_uri()


def test_default_ott_hub_url() -> None:
    assert (
        app_paths.default_ott_hub_url()
        == "https://cdn.jsdelivr.net/gh/whynusn/ott-source-hub@main/ott-repo.json"
    )


def test_load_common_chars_happy_path() -> None:
    chars = app_paths.load_common_chars()

    assert len(chars) == 500
    assert len(set(chars)) == 500
    assert all("一" <= c <= "鿿" for c in chars)
    assert "的" in chars


def test_load_common_chars_filters_non_cjk(monkeypatch) -> None:
    def _mixed(*args, **kwargs):
        return "a一b的c"

    # ADR-664：有界读单点替身（旧 Path.read_text 形态已退役）
    monkeypatch.setattr(app_paths, "read_text_limited", _mixed)

    assert app_paths.load_common_chars() == ["一", "的"]


def test_load_common_chars_read_error_returns_empty(monkeypatch) -> None:
    def _boom(*args, **kwargs):
        raise OSError("boom")

    monkeypatch.setattr(app_paths, "read_text_limited", _boom)

    assert app_paths.load_common_chars() == []


# ---------------------------------------------------------------------------
# json_typing_history_store.py：load
# ---------------------------------------------------------------------------


def test_history_store_init_accepts_str_path(tmp_path: Path) -> None:
    store = JsonTypingHistoryStore(str(tmp_path / "history.json"))

    assert store.load() == {"version": 1, "records": []}


def test_history_store_load_missing_file_returns_empty(tmp_path: Path) -> None:
    store = JsonTypingHistoryStore(tmp_path / "history.json")

    assert store.load() == {"version": 1, "records": []}


def test_history_store_load_valid_file(tmp_path: Path) -> None:
    path = tmp_path / "history.json"
    path.write_text(
        json.dumps(
            {"version": 2, "records": [{"text": "你好", "wpm": 42}]},
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    store = JsonTypingHistoryStore(path)

    assert store.load() == {
        "version": 2,
        "records": [{"text": "你好", "wpm": 42}],
    }


def test_history_store_load_corrupt_json_returns_empty(tmp_path: Path) -> None:
    path = tmp_path / "history.json"
    path.write_text("{not json", encoding="utf-8")
    store = JsonTypingHistoryStore(path)

    assert store.load() == {"version": 1, "records": []}


def test_history_store_load_directory_path_returns_empty(
    tmp_path: Path,
) -> None:
    path = tmp_path / "history.json"
    path.mkdir()
    store = JsonTypingHistoryStore(path)

    assert store.load() == {"version": 1, "records": []}


def test_history_store_load_non_dict_returns_empty(tmp_path: Path) -> None:
    path = tmp_path / "history.json"
    path.write_text("[1, 2]", encoding="utf-8")
    store = JsonTypingHistoryStore(path)

    assert store.load() == {"version": 1, "records": []}


def test_history_store_load_missing_records_returns_empty(
    tmp_path: Path,
) -> None:
    path = tmp_path / "history.json"
    path.write_text(json.dumps({"version": 1}), encoding="utf-8")
    store = JsonTypingHistoryStore(path)

    assert store.load() == {"version": 1, "records": []}


def test_history_store_load_records_not_list_returns_empty(
    tmp_path: Path,
) -> None:
    path = tmp_path / "history.json"
    path.write_text(json.dumps({"version": 1, "records": "nope"}), encoding="utf-8")
    store = JsonTypingHistoryStore(path)

    assert store.load() == {"version": 1, "records": []}


def test_history_store_load_missing_version_normalizes_to_zero(
    tmp_path: Path,
) -> None:
    # 注意：缺 version 时 _safe_int(None) 得 0，而非 CURRENT_VERSION；
    # 此处锁定既有语义，不改生产代码。
    path = tmp_path / "history.json"
    path.write_text(json.dumps({"records": []}), encoding="utf-8")
    store = JsonTypingHistoryStore(path)

    assert store.load() == {"version": 0, "records": []}


def test_history_store_load_string_version_coerced(tmp_path: Path) -> None:
    path = tmp_path / "history.json"
    path.write_text(json.dumps({"version": "3", "records": []}), encoding="utf-8")
    store = JsonTypingHistoryStore(path)

    assert store.load()["version"] == 3


def test_history_store_load_negative_version_clamped_to_zero(
    tmp_path: Path,
) -> None:
    path = tmp_path / "history.json"
    path.write_text(json.dumps({"version": -5, "records": []}), encoding="utf-8")
    store = JsonTypingHistoryStore(path)

    assert store.load()["version"] == 0


def test_history_store_load_float_version_truncated(tmp_path: Path) -> None:
    path = tmp_path / "history.json"
    path.write_text(json.dumps({"version": 2.7, "records": []}), encoding="utf-8")
    store = JsonTypingHistoryStore(path)

    assert store.load()["version"] == 2


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, 0),
        ("bad", 7),
        ([1], 7),
        (-3, 0),
        (5, 5),
        ("12", 12),
        (2.7, 2),
        (0, 0),
        ("", 0),
    ],
)
def test_history_store_safe_int(value, expected) -> None:
    assert JsonTypingHistoryStore._safe_int(value, 7) == expected


# ---------------------------------------------------------------------------
# json_typing_history_store.py：save
# ---------------------------------------------------------------------------


def test_history_store_save_writes_payload_and_round_trips(
    tmp_path: Path,
) -> None:
    path = tmp_path / "history.json"
    store = JsonTypingHistoryStore(path)

    store.save({"records": [{"text": "你好"}], "version": 99, "extra": 1})

    assert path.exists()
    assert not list(tmp_path.glob(".*.tmp"))  # ADR-656 唯一名 staged 已清理
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert raw == {"version": 1, "records": [{"text": "你好"}]}
    assert "你好" in path.read_text(encoding="utf-8")
    assert store.load() == {"version": 1, "records": [{"text": "你好"}]}


def test_history_store_save_creates_parent_dirs(tmp_path: Path) -> None:
    path = tmp_path / "nested" / "deep" / "history.json"
    store = JsonTypingHistoryStore(path)

    store.save({"records": [{"text": "x"}]})

    assert store.load() == {"version": 1, "records": [{"text": "x"}]}


def test_history_store_save_defaults_records_to_empty(tmp_path: Path) -> None:
    path = tmp_path / "history.json"
    store = JsonTypingHistoryStore(path)

    store.save({})

    assert json.loads(path.read_text(encoding="utf-8")) == {
        "version": 1,
        "records": [],
    }


def test_history_store_save_overwrites_existing_file(tmp_path: Path) -> None:
    path = tmp_path / "history.json"
    store = JsonTypingHistoryStore(path)
    store.save({"records": [{"text": "old"}]})

    store.save({"records": [{"text": "new"}]})

    assert store.load() == {"version": 1, "records": [{"text": "new"}]}
    assert "old" not in path.read_text(encoding="utf-8")
