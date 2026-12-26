"""ADR-561: runtime_config.py 第三段 Part 2 剩余单点盲区目标测试收口。

目标：``src/backend/config/runtime_config.py`` 96%（911 句 / 29 缺失 /
22 未走完弧）中 repo 写操作段（1295–1431 行）剩余缺口 →
该段 0 缺失。尾部 update_* 段（1638–1726 行）与 fcntl 盲区
（10–11 行）留待后续 ADR 按段收口。

生产代码与 QML 一字未动；本文件只加测试。
"""

from __future__ import annotations

import json
from pathlib import Path

from src.backend.config.runtime_config import RuntimeConfig

RAW_URL = "https://raw.githubusercontent.com/whynusn/ott-source-hub/main/manifest.json"
A_URL = "https://a.org/r.json"
B_URL = "https://b.org/r.json"


def _config_with_repos(tmp_path: Path, repos: list[dict]) -> tuple[RuntimeConfig, Path]:
    """用 _from_dict 搭含订阅的配置并把 _config_path 绑定到 tmp 内目标文件。

    _from_dict 不写盘：目标文件不存在时，任何写盘调用都会留下可断言的
    痕迹；未写盘时目标文件保持不存在。
    """
    config = RuntimeConfig._from_dict({"source_repos": repos})
    target = tmp_path / "config.json"
    config._config_path = str(target)
    return config, target


def _repo(config: RuntimeConfig, url: str):
    return next(r for r in config.source_repos.repos if r.url == url)


def _reload_repo(target: Path, url: str):
    config = RuntimeConfig.load_from_file(str(target))
    return next(r for r in config.source_repos.repos if r.url == url)


# ---------------------------------------------------------------------------
# set_source_repo_enabled：未命中 / 跳过不匹配条目（1295->exit、1296->1295）
# ---------------------------------------------------------------------------


def test_enabled_missing_url_is_noop_and_writes_nothing(tmp_path: Path) -> None:
    """订阅不存在 → 循环走完无返回、两条目原样、目标文件未创建（1295->exit）。"""
    config, target = _config_with_repos(tmp_path, [{"url": A_URL}, {"url": B_URL}])

    assert config.set_source_repo_enabled("https://missing.org/r.json", False) is None
    assert [r.enabled for r in config.source_repos.repos] == [True, True]
    assert not target.exists()


def test_enabled_scans_past_non_matching_repo_and_persists(tmp_path: Path) -> None:
    """首条不匹配继续扫描、第二条命中后禁用并写盘（1296->1295）。"""
    config, target = _config_with_repos(tmp_path, [{"url": A_URL}, {"url": B_URL}])

    config.set_source_repo_enabled(B_URL, False)

    assert _repo(config, A_URL).enabled is True
    assert _repo(config, B_URL).enabled is False
    assert config.source_repos.enabled_repos == [_repo(config, A_URL)]
    assert target.exists()
    assert _reload_repo(target, B_URL).enabled is False
    assert _reload_repo(target, A_URL).enabled is True


# ---------------------------------------------------------------------------
# set_source_repo_pinned_ref：相同钉扎早退（1322）
# ---------------------------------------------------------------------------


def test_pinned_ref_same_value_returns_true_without_writing(
    tmp_path: Path,
) -> None:
    """钉扎值与现有相同 → 返回 True、不清除旧 etag、不写盘（1322 行）。"""
    config, target = _config_with_repos(
        tmp_path,
        [{"url": RAW_URL, "pinned_ref": "v1.2.3", "etag": '"old-etag"'}],
    )

    assert config.set_source_repo_pinned_ref(RAW_URL, "v1.2.3") is True
    assert _repo(config, RAW_URL).pinned_ref == "v1.2.3"
    assert _repo(config, RAW_URL).etag == '"old-etag"'
    assert not target.exists()


def test_pinned_ref_clear_when_already_empty_returns_true_without_writing(
    tmp_path: Path,
) -> None:
    """已无钉扎时再清除（空串 / 空白串）→ 返回 True、不写盘（1322 行）。"""
    config, target = _config_with_repos(tmp_path, [{"url": RAW_URL}])

    assert config.set_source_repo_pinned_ref(RAW_URL, "") is True
    assert config.set_source_repo_pinned_ref(RAW_URL, "   ") is True
    assert _repo(config, RAW_URL).pinned_ref == ""
    assert not target.exists()


# ---------------------------------------------------------------------------
# set_source_refresh_override：非法 authority 早退（1337）
# ---------------------------------------------------------------------------


def test_refresh_override_empty_authority_ignored(tmp_path: Path) -> None:
    """authority 为空串 / 空白串 → 忽略、不写盘（1337 行）。"""
    config, target = _config_with_repos(tmp_path, [])

    config.set_source_refresh_override("", "static")
    config.set_source_refresh_override("   ", "interval", 60)

    assert config.source_refresh_overrides.overrides == {}
    assert not target.exists()


def test_refresh_override_non_str_authority_ignored(tmp_path: Path) -> None:
    """authority 非 str → 忽略、不写盘（1337 行 isinstance 分支）。"""
    config, target = _config_with_repos(tmp_path, [])

    config.set_source_refresh_override(123, "static")  # type: ignore[arg-type]

    assert config.source_refresh_overrides.overrides == {}
    assert config.get_source_refresh_override("123") is None
    assert not target.exists()


# ---------------------------------------------------------------------------
# set_source_repo_trust：未命中 / 跳过不匹配条目（1363->exit、1364->1363）
# ---------------------------------------------------------------------------


def test_trust_missing_url_is_noop_and_writes_nothing(tmp_path: Path) -> None:
    """订阅不存在 → 循环走完无返回、条目原样、目标文件未创建（1363->exit）。"""
    config, target = _config_with_repos(
        tmp_path, [{"url": A_URL, "trust_state": "pending"}]
    )

    config.set_source_repo_trust("https://missing.org/r.json", "verified")

    assert _repo(config, A_URL).trust_state == "pending"
    assert not target.exists()


def test_trust_scans_past_non_matching_repo_and_persists(tmp_path: Path) -> None:
    """首条不匹配继续扫描、第二条命中后更新信任态与公钥并写盘（1364->1363）。"""
    config, target = _config_with_repos(tmp_path, [{"url": A_URL}, {"url": B_URL}])

    config.set_source_repo_trust(B_URL, "verified", "ed25519:abc")

    assert _repo(config, A_URL).trust_state == "unverified"
    assert _repo(config, A_URL).pinned_pubkey == ""
    assert _repo(config, B_URL).trust_state == "verified"
    assert _repo(config, B_URL).pinned_pubkey == "ed25519:abc"
    assert target.exists()
    reloaded = _reload_repo(target, B_URL)
    assert reloaded.trust_state == "verified"
    assert reloaded.pinned_pubkey == "ed25519:abc"


# ---------------------------------------------------------------------------
# confirm_source_repo_trust：未命中 / 扫描 / 决策不变（1380->exit、
# 1381->1380、1386->1390）
# ---------------------------------------------------------------------------


def test_confirm_missing_url_is_noop_and_writes_nothing(tmp_path: Path) -> None:
    """订阅不存在 → 循环走完无返回、条目原样、目标文件未创建（1380->exit）。"""
    config, target = _config_with_repos(
        tmp_path,
        [{"url": A_URL, "trust_state": "pending", "pinned_pubkey": "ed25519:abc"}],
    )

    config.confirm_source_repo_trust("https://missing.org/r.json")

    assert _repo(config, A_URL).trust_state == "pending"
    assert not target.exists()


def test_confirm_scans_past_non_matching_repo_and_persists(
    tmp_path: Path,
) -> None:
    """首条不匹配继续扫描、第二条 pending+公钥确认后 verified 并写盘（1381->1380）。"""
    config, target = _config_with_repos(
        tmp_path,
        [
            {"url": A_URL, "trust_state": "unverified"},
            {"url": B_URL, "trust_state": "pending", "pinned_pubkey": "ed25519:abc"},
        ],
    )

    config.confirm_source_repo_trust(B_URL)

    assert _repo(config, A_URL).trust_state == "unverified"
    assert _repo(config, B_URL).trust_state == "verified"
    assert _repo(config, B_URL).pinned_pubkey == "ed25519:abc"
    assert target.exists()
    assert _reload_repo(target, B_URL).trust_state == "verified"


def test_confirm_pending_without_pin_is_noop(tmp_path: Path) -> None:
    """pending 但无固定公钥 → 决策不变、不写盘（1386->1390）。"""
    config, target = _config_with_repos(
        tmp_path, [{"url": A_URL, "trust_state": "pending", "pinned_pubkey": ""}]
    )

    config.confirm_source_repo_trust(A_URL)

    assert _repo(config, A_URL).trust_state == "pending"
    assert not target.exists()


def test_confirm_already_verified_is_noop(tmp_path: Path) -> None:
    """已是 verified → 决策不变、公钥保留、不写盘（1386->1390）。"""
    config, target = _config_with_repos(
        tmp_path,
        [{"url": A_URL, "trust_state": "verified", "pinned_pubkey": "ed25519:abc"}],
    )

    config.confirm_source_repo_trust(A_URL)

    assert _repo(config, A_URL).trust_state == "verified"
    assert _repo(config, A_URL).pinned_pubkey == "ed25519:abc"
    assert not target.exists()


# ---------------------------------------------------------------------------
# reject_source_repo_trust：未命中 / 扫描 / 决策不变（1400->exit、
# 1401->1400、1406->1411）
# ---------------------------------------------------------------------------


def test_reject_missing_url_is_noop_and_writes_nothing(tmp_path: Path) -> None:
    """订阅不存在 → 循环走完无返回、条目原样、目标文件未创建（1400->exit）。"""
    config, target = _config_with_repos(
        tmp_path,
        [{"url": A_URL, "trust_state": "pending", "pinned_pubkey": "ed25519:abc"}],
    )

    config.reject_source_repo_trust("https://missing.org/r.json")

    assert _repo(config, A_URL).trust_state == "pending"
    assert _repo(config, A_URL).pinned_pubkey == "ed25519:abc"
    assert not target.exists()


def test_reject_scans_past_non_matching_repo_and_persists(
    tmp_path: Path,
) -> None:
    """首条不匹配继续扫描、第二条 pending 拒绝后 unverified、公钥清空并写盘（1401->1400）。"""
    config, target = _config_with_repos(
        tmp_path,
        [
            {"url": A_URL, "trust_state": "verified", "pinned_pubkey": "ed25519:aaa"},
            {"url": B_URL, "trust_state": "pending", "pinned_pubkey": "ed25519:abc"},
        ],
    )

    config.reject_source_repo_trust(B_URL)

    assert _repo(config, A_URL).trust_state == "verified"
    assert _repo(config, A_URL).pinned_pubkey == "ed25519:aaa"
    assert _repo(config, B_URL).trust_state == "unverified"
    assert _repo(config, B_URL).pinned_pubkey == ""
    assert target.exists()
    reloaded = _reload_repo(target, B_URL)
    assert reloaded.trust_state == "unverified"
    assert reloaded.pinned_pubkey == ""


def test_reject_non_pending_state_is_noop(tmp_path: Path) -> None:
    """非 pending（verified）→ 决策不变、公钥保留、不写盘（1406->1411）。"""
    config, target = _config_with_repos(
        tmp_path,
        [{"url": A_URL, "trust_state": "verified", "pinned_pubkey": "ed25519:abc"}],
    )

    config.reject_source_repo_trust(A_URL)

    assert _repo(config, A_URL).trust_state == "verified"
    assert _repo(config, A_URL).pinned_pubkey == "ed25519:abc"
    assert not target.exists()


# ---------------------------------------------------------------------------
# update_source_repo_refresh：未命中 / 各字段分支（1423->exit、1426、
# 1428、1429->1431）
# ---------------------------------------------------------------------------


def test_update_refresh_missing_url_is_noop_and_writes_nothing(
    tmp_path: Path,
) -> None:
    """订阅不存在 → 循环走完无返回、条目原样、目标文件未创建（1423->exit）。"""
    config, target = _config_with_repos(
        tmp_path, [{"url": A_URL, "etag": '"old"', "trust_state": "pending"}]
    )

    config.update_source_repo_refresh("https://missing.org/r.json", etag='"new"')

    assert _repo(config, A_URL).etag == '"old"'
    assert _repo(config, A_URL).trust_state == "pending"
    assert not target.exists()


def test_update_refresh_etag_only_sets_etag(tmp_path: Path) -> None:
    """只传 etag → 仅 etag 更新、其余字段不动、仍写盘（1426 行 + 1429->1431）。"""
    config, target = _config_with_repos(
        tmp_path,
        [
            {
                "url": A_URL,
                "etag": "",
                "trust_state": "pending",
                "last_snapshot_hash": "",
            }
        ],
    )

    config.update_source_repo_refresh(A_URL, etag='"e1"')

    assert _repo(config, A_URL).etag == '"e1"'
    assert _repo(config, A_URL).trust_state == "pending"
    assert _repo(config, A_URL).last_snapshot_hash == ""
    assert target.exists()
    assert _reload_repo(target, A_URL).etag == '"e1"'


def test_update_refresh_trust_state_only_sets_trust_state(
    tmp_path: Path,
) -> None:
    """只传 trust_state → 仅信任态更新、其余字段不动、仍写盘（1428 行 + 1429->1431）。"""
    config, target = _config_with_repos(
        tmp_path,
        [
            {
                "url": A_URL,
                "etag": '"keep"',
                "trust_state": "pending",
                "last_snapshot_hash": "",
            }
        ],
    )

    config.update_source_repo_refresh(A_URL, trust_state="verified")

    assert _repo(config, A_URL).etag == '"keep"'
    assert _repo(config, A_URL).trust_state == "verified"
    assert _repo(config, A_URL).last_snapshot_hash == ""
    assert target.exists()
    assert _reload_repo(target, A_URL).trust_state == "verified"


def test_update_refresh_scans_past_non_matching_repo_and_persists(
    tmp_path: Path,
) -> None:
    """首条不匹配继续扫描、第二条命中后更新 etag 并写盘（1424->1423 弧）。"""
    config, target = _config_with_repos(
        tmp_path,
        [{"url": A_URL, "etag": '"keep-a"'}, {"url": B_URL, "etag": ""}],
    )

    config.update_source_repo_refresh(B_URL, etag='"e3"')

    assert _repo(config, A_URL).etag == '"keep-a"'
    assert _repo(config, B_URL).etag == '"e3"'
    assert target.exists()
    assert _reload_repo(target, B_URL).etag == '"e3"'
    assert _reload_repo(target, A_URL).etag == '"keep-a"'


def test_update_refresh_all_fields_sets_all(tmp_path: Path) -> None:
    """三字段齐传 → etag / 信任态 / 快照哈希全部更新并写盘（1426、1428、1430 行）。"""
    config, target = _config_with_repos(
        tmp_path, [{"url": A_URL, "trust_state": "pending"}]
    )

    config.update_source_repo_refresh(
        A_URL,
        etag='"e2"',
        trust_state="verified",
        last_snapshot_hash="sha256:xyz",
    )

    repo = _repo(config, A_URL)
    assert repo.etag == '"e2"'
    assert repo.trust_state == "verified"
    assert repo.last_snapshot_hash == "sha256:xyz"
    assert target.exists()
    reloaded = _reload_repo(target, A_URL)
    assert reloaded.etag == '"e2"'
    assert reloaded.trust_state == "verified"
    assert reloaded.last_snapshot_hash == "sha256:xyz"
    saved = json.loads(target.read_text(encoding="utf-8"))
    saved_repo = next(r for r in saved["source_repos"] if r["url"] == A_URL)
    assert saved_repo["last_snapshot_hash"] == "sha256:xyz"
