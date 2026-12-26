"""ADR-537：update_checker.py 剩余单点盲区目标测试收口（97% → 100%）。

全量 coverage（ADR-536 轮）显示
``src/backend/integration/update_checker.py`` 318 句 / 120 分支，
仅剩 6 处行/弧未走过：``_parse_version`` 短段补零（110 行）、
``_compare_prerelease`` 相等数值标识符 continue（125 行）、
数值/字母数字标识符分流（127 行）、prerelease 全等返回 0（132 行）、
API 无 sha256 时 manifest 补 hash 的循环回边（268->267）、
``_remove_file`` 的 OSError 吞没（492-493 行）。

生产代码一字未动，只加测试锁定上述语义；网络经注入的 fetch_json
模拟，不发起任何真实请求。
"""

import json
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from src.backend.integration.update_checker import (
    GITHUB_API_URL,
    UpdateChecker,
    _compare_prerelease,
    _parse_version,
    _version_gt,
)

ASSET_NAME = "typetype-linux-amd64.tar.gz"
ASSET_NAME_WIN = "typetype-windows-amd64.zip"
DIRECT_URL = (
    "https://github.com/whynusn/typetype/releases/download/v0.6.0/"
    "typetype-linux-amd64.tar.gz"
)
DIRECT_URL_WIN = (
    "https://github.com/whynusn/typetype/releases/download/v0.6.0/"
    "typetype-windows-amd64.zip"
)


def _make_keypair() -> tuple[Ed25519PrivateKey, str]:
    private_key = Ed25519PrivateKey.generate()
    pubkey = private_key.public_key().public_bytes_raw().hex()
    return private_key, pubkey


def _make_manifest(
    version: str,
    assets: list[dict],
    private_key: Ed25519PrivateKey,
) -> dict:
    """用私钥对剔除 signature 键的 canonical JSON 签名，返回完整 manifest。"""
    manifest = {"version": version, "assets": assets}
    canonical = json.dumps(
        manifest, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")
    manifest["signature"] = private_key.sign(canonical).hex()
    return manifest


# ---- _parse_version 短段补零（110 行） ----


def test_parse_version_single_segment_padded_to_three():
    assert _parse_version("1") == ((1, 0, 0), None)
    assert _parse_version("1.2") == ((1, 2, 0), None)
    # v 前缀 + 短段同样补零
    assert _parse_version("v2") == ((2, 0, 0), None)
    # 对照：三段完整不补零
    assert _parse_version("1.2.3") == ((1, 2, 3), None)


def test_version_gt_short_form_segments():
    assert _version_gt("1", "0.9.9")
    assert _version_gt("1.2", "1.1.9")
    assert not _version_gt("1.2", "1.2.0")


# ---- _compare_prerelease（125 / 127 / 132 行） ----


def test_compare_prerelease_equal_numeric_identifiers_continue():
    # 首对数值标识符相等走 continue（125 行），次对 2 > 1 决出大小
    assert _compare_prerelease(["1", "2"], ["1", "1"]) == 1
    assert _compare_prerelease(["1", "1"], ["1", "2"]) == -1
    # 经 _version_gt 的同一路径：rc.1 相等后继续比较 .2 / .1
    assert _version_gt("1.0.0-rc.1.2", "1.0.0-rc.1.1")
    assert not _version_gt("1.0.0-rc.1.1", "1.0.0-rc.1.2")


def test_compare_prerelease_numeric_vs_alphanumeric():
    # 数值标识符 < 字母数字标识符（127 行）：两个方向都要走
    assert _compare_prerelease(["1"], ["alpha"]) == -1
    assert _compare_prerelease(["alpha"], ["1"]) == 1
    assert _version_gt("1.0.0-alpha", "1.0.0-1")
    assert not _version_gt("1.0.0-1", "1.0.0-alpha")


def test_compare_prerelease_equal_lists_return_zero():
    # prerelease 标识符全等 → 返回 0（132 行），_version_gt 判为不大于
    assert _compare_prerelease(["rc", "1"], ["rc", "1"]) == 0
    assert _compare_prerelease(["alpha"], ["alpha"]) == 0
    assert not _version_gt("1.0.0-rc.1", "1.0.0-rc.1")


# ---- manifest 补 hash 循环回边（268->267） ----


def test_api_without_sha256_two_assets_completed_from_manifest():
    """两资产都缺 sha256：循环须迭代两次（268->267 回边），两 hash 都补上。"""
    private_key, pubkey = _make_keypair()
    release = {
        "tag_name": "v0.6.0",
        "body": "release notes",
        "assets": [
            {"name": ASSET_NAME, "browser_download_url": DIRECT_URL},
            {"name": ASSET_NAME_WIN, "browser_download_url": DIRECT_URL_WIN},
        ],
    }
    manifest = _make_manifest(
        "0.6.0",
        [
            {"name": ASSET_NAME, "url": DIRECT_URL, "sha256": "cc" * 32},
            {"name": ASSET_NAME_WIN, "url": DIRECT_URL_WIN, "sha256": "dd" * 32},
        ],
        private_key,
    )

    def fetch_json(url):
        if url == GITHUB_API_URL:
            return release
        return manifest

    checker = UpdateChecker(
        fetch_json=fetch_json, update_pubkey=pubkey, current_version="0.1.0"
    )
    info = checker.check_for_update()

    assert info is not None
    assert info.source == "github_api"
    assert info.version == "0.6.0"
    assert info.assets[0]["sha256"] == "cc" * 32
    assert info.assets[1]["sha256"] == "dd" * 32


def test_api_mixed_sha256_manifest_fills_only_missing():
    """一资产已有有效 sha256、另一资产缺失：循环里 if 为假仍须回到下一轮
    （268->267 回边），已有 hash 原样保留、缺失的从 manifest 补上。"""
    private_key, pubkey = _make_keypair()
    digest = "ee" * 32
    release = {
        "tag_name": "v0.6.0",
        "assets": [
            {
                "name": ASSET_NAME,
                "browser_download_url": DIRECT_URL,
                "sha256": digest,
            },
            {"name": ASSET_NAME_WIN, "browser_download_url": DIRECT_URL_WIN},
        ],
    }
    manifest = _make_manifest(
        "0.6.0",
        [
            {"name": ASSET_NAME, "url": DIRECT_URL, "sha256": "cc" * 32},
            {"name": ASSET_NAME_WIN, "url": DIRECT_URL_WIN, "sha256": "dd" * 32},
        ],
        private_key,
    )

    def fetch_json(url):
        if url == GITHUB_API_URL:
            return release
        return manifest

    checker = UpdateChecker(
        fetch_json=fetch_json, update_pubkey=pubkey, current_version="0.1.0"
    )
    info = checker.check_for_update()

    assert info is not None
    assert info.assets[0]["sha256"] == digest
    assert info.assets[1]["sha256"] == "dd" * 32


# ---- _remove_file OSError 吞没（492-493 行） ----


def test_remove_file_on_directory_swallows_os_error(tmp_path: Path):
    """对目录调用 unlink 抛 IsADirectoryError（OSError 子类），须静默吞没。"""
    subdir = tmp_path / "subdir"
    subdir.mkdir()
    UpdateChecker._remove_file(subdir)  # 不抛异常
    assert subdir.is_dir()


def test_remove_file_missing_path_is_noop(tmp_path: Path):
    """对照：不存在的路径（missing_ok=True）同样静默通过。"""
    UpdateChecker._remove_file(tmp_path / "does-not-exist.part")
