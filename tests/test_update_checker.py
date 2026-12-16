"""update_checker 模块测试（纯 mock，无真实网络）。

网络经注入的 fetch_json / fetch_bytes 函数或 MagicMock 客户端模拟，
不发起任何真实请求。验签测试生成独立 Ed25519 keypair，与内置
UPDATE_PUBKEY 占位符解耦。
"""

import hashlib
import json
from unittest.mock import MagicMock

import httpx
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from src.backend.integration.update_checker import (
    DEFAULT_DOWNLOAD_MIRRORS,
    GITHUB_API_MIRRORS,
    GITHUB_API_URL,
    VERSION_MANIFEST_PATHS,
    UpdateChecker,
    _direct_download_url,
    _version_gt,
)
from src.backend.version import APP_VERSION

ASSET_NAME = "typetype-linux-amd64.tar.gz"
DIRECT_URL = (
    "https://github.com/whynusn/typetype/releases/download/v0.5.0/"
    "typetype-linux-amd64.tar.gz"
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


# ---- 版本比较 ----


def test_version_gt():
    assert _version_gt("1.0.0", "0.9.9")
    assert not _version_gt("0.4.5", "0.4.5")
    assert _version_gt("0.5.0", "0.4.5")
    assert not _version_gt("0.4.5", "0.5.0")
    # 容忍 v 前缀
    assert _version_gt("v0.5.0", "0.4.5")
    # prerelease 边界：release > prerelease
    assert _version_gt("1.0.0", "1.0.0-rc.1")
    assert not _version_gt("1.0.0-rc.1", "1.0.0")
    # prerelease 内部比较
    assert _version_gt("1.0.0-rc.2", "1.0.0-rc.1")
    assert not _version_gt("1.0.0-alpha", "1.0.0-alpha.1")
    assert _version_gt("1.0.0-rc.1", "1.0.0-beta.2")
    assert not _version_gt("1.0.0-beta", "1.0.0-rc.1")


# ---- GitHub API 主路径 ----


def test_api_newer_version_returns_update():
    release = {
        "tag_name": "v0.5.0",
        "body": "修复若干问题\n新增功能",
        "assets": [
            {
                "name": ASSET_NAME,
                "browser_download_url": DIRECT_URL,
                "size": 1234,
            }
        ],
    }

    def fetch_json(url):
        return release if url == GITHUB_API_URL else None

    checker = UpdateChecker(fetch_json=fetch_json)
    info = checker.check_for_update()
    assert info is not None
    assert info.version == "0.5.0"
    assert info.source == "github_api"
    assert info.release_notes == "修复若干问题\n新增功能"
    assert info.assets[0]["name"] == ASSET_NAME
    assert info.assets[0]["url"] == DIRECT_URL
    assert info.assets[0]["sha256"] == ""


def test_api_digest_sha256_prefix_is_normalized():
    digest = "ab" * 32
    release = {
        "tag_name": "v0.5.0",
        "assets": [
            {
                "name": ASSET_NAME,
                "browser_download_url": DIRECT_URL,
                "digest": f"sha256:{digest.upper()}",
            }
        ],
    }
    checker = UpdateChecker(fetch_json=lambda url: release)

    info = checker.check_for_update()

    assert info is not None
    assert info.assets[0]["sha256"] == digest


def test_api_same_version_returns_none():
    release = {"tag_name": f"v{APP_VERSION}", "assets": []}

    def fetch_json(url):
        return release if url == GITHUB_API_URL else None

    checker = UpdateChecker(fetch_json=fetch_json)
    assert checker.check_for_update() is None


def test_router_orders_github_api_candidates_and_records_result():
    release = {"tag_name": "v0.5.0", "assets": []}
    router = MagicMock()
    mirror_url = GITHUB_API_MIRRORS[0]
    router.ordered_candidates.return_value = [mirror_url, GITHUB_API_URL]

    checker = UpdateChecker(
        fetch_json=lambda url: release if url == mirror_url else None,
        current_version="0.1.0",
        router=router,
    )
    info = checker.check_for_update()

    assert info is not None
    assert info.version == "0.5.0"
    router.ordered_candidates.assert_called_once_with(
        GITHUB_API_URL, mirrors=GITHUB_API_MIRRORS
    )
    router.record.assert_called_once()
    assert router.record.call_args.args[0] == mirror_url
    assert router.record.call_args.kwargs["ok"] is True


# ---- version.json 降级链 ----


def test_api_failure_falls_back_to_manifest():
    private_key, pubkey = _make_keypair()
    manifest = _make_manifest(
        "0.6.0",
        [{"name": ASSET_NAME, "url": DIRECT_URL, "sha256": "aa" * 32}],
        private_key,
    )
    calls = []

    def fetch_json(url):
        calls.append(url)
        if url == GITHUB_API_URL:
            raise httpx.ConnectError("network down")
        if url == VERSION_MANIFEST_PATHS[0]:
            return manifest
        return None

    checker = UpdateChecker(fetch_json=fetch_json, update_pubkey=pubkey)
    info = checker.check_for_update()
    assert info is not None
    assert info.source == "manifest"
    assert info.version == "0.6.0"
    assert calls[0] == GITHUB_API_URL
    assert calls[1] == GITHUB_API_MIRRORS[0]  # ADR-528：无路由器时 API 镜像也被试
    assert calls[2] == VERSION_MANIFEST_PATHS[0]


def test_router_orders_manifest_candidates_and_records_result():
    private_key, pubkey = _make_keypair()
    manifest = _make_manifest("0.6.0", [], private_key)
    router = MagicMock()
    router.ordered_candidates.return_value = [
        VERSION_MANIFEST_PATHS[1],
        VERSION_MANIFEST_PATHS[0],
    ]

    checker = UpdateChecker(
        fetch_json=lambda url: manifest if url == VERSION_MANIFEST_PATHS[1] else None,
        update_pubkey=pubkey,
        router=router,
    )
    info = checker.check_for_update()

    assert info is not None
    assert info.source == "manifest"
    assert (
        router.ordered_candidates.call_args_list[-1].args[0]
        == VERSION_MANIFEST_PATHS[0]
    )
    assert router.record.call_args.args[0] == VERSION_MANIFEST_PATHS[1]
    assert router.record.call_args.kwargs["ok"] is True


def test_manifest_signature_failure_still_records_network_success():
    private_key, pubkey = _make_keypair()
    manifest = _make_manifest("0.6.0", [], private_key)
    manifest["signature"] = "00" * 64
    router = MagicMock()
    router.ordered_candidates.return_value = [VERSION_MANIFEST_PATHS[0]]

    checker = UpdateChecker(
        fetch_json=lambda url: manifest,
        update_pubkey=pubkey,
        router=router,
    )

    assert checker._check_version_manifest() is None
    router.record.assert_called_once()
    assert router.record.call_args.kwargs["ok"] is True


def test_manifest_valid_signature_accepted():
    private_key, pubkey = _make_keypair()
    manifest = _make_manifest(
        "0.9.0",
        [{"name": ASSET_NAME, "url": DIRECT_URL, "sha256": "bb" * 32}],
        private_key,
    )
    checker = UpdateChecker(
        fetch_json=lambda url: None if url == GITHUB_API_URL else manifest,
        update_pubkey=pubkey,
    )
    info = checker.check_for_update()
    assert info is not None
    assert info.source == "manifest"
    assert info.version == "0.9.0"
    assert info.assets[0]["sha256"] == "bb" * 32
    assert info.release_notes == ""


def test_manifest_signature_with_ed25519_prefix_accepted():
    private_key, pubkey = _make_keypair()
    manifest = _make_manifest("0.9.1", [], private_key)
    manifest["signature"] = "ed25519:" + manifest["signature"]
    checker = UpdateChecker(
        fetch_json=lambda url: None if url == GITHUB_API_URL else manifest,
        update_pubkey=pubkey,
    )
    info = checker.check_for_update()
    assert info is not None
    assert info.source == "manifest"


def test_manifest_bad_signature_rejected():
    private_key, _ = _make_keypair()
    _, wrong_pubkey = _make_keypair()
    manifest = _make_manifest("0.6.0", [], private_key)
    checker = UpdateChecker(
        fetch_json=lambda url: None if url == GITHUB_API_URL else manifest,
        update_pubkey=wrong_pubkey,
    )
    assert checker.check_for_update() is None


def test_manifest_without_signature_rejected():
    manifest = {"version": "0.6.0", "assets": []}
    checker = UpdateChecker(
        fetch_json=lambda url: None if url == GITHUB_API_URL else manifest,
        update_pubkey="",
    )
    assert checker.check_for_update() is None


# ---- 下载 ----


def test_download_ok(tmp_path):
    content = b"hello update archive"
    expected = hashlib.sha256(content).hexdigest()
    checker = UpdateChecker(fetch_bytes=lambda url: content)
    dest = tmp_path / "update.tar.gz"
    assert checker.download("https://x/update.tar.gz", expected, dest) is True
    assert dest.read_bytes() == content
    assert not dest.with_name(dest.name + ".part").exists()


def test_download_sha256_mismatch_deletes_file(tmp_path):
    content = b"corrupted data"
    wrong = hashlib.sha256(b"something else").hexdigest()
    checker = UpdateChecker(fetch_bytes=lambda url: content)
    dest = tmp_path / "update.tar.gz"
    assert checker.download("https://x/update.tar.gz", wrong, dest) is False
    assert not dest.exists()
    assert not dest.with_name(dest.name + ".part").exists()


def test_download_records_failed_route(tmp_path):
    router = MagicMock()
    checker = UpdateChecker(fetch_bytes=lambda url: None, router=router)
    dest = tmp_path / "update.tar.gz"

    assert (
        checker.download("https://mirror.example/update.tar.gz", "aa" * 32, dest)
        is False
    )
    router.record.assert_called_once()
    assert router.record.call_args.args[0] == "https://mirror.example/update.tar.gz"
    assert router.record.call_args.kwargs["ok"] is False


def test_download_missing_sha256_rejected(tmp_path):
    checker = UpdateChecker()
    dest = tmp_path / "update.tar.gz"
    assert checker.download("https://x/update.tar.gz", "", dest) is False
    assert not dest.exists()


def test_download_ok_streaming_client(tmp_path):
    content = b"streamed payload"
    expected = hashlib.sha256(content).hexdigest()
    mock_response = MagicMock()
    mock_response.iter_bytes.return_value = iter([content])
    mock_client = MagicMock()
    mock_client.stream.return_value.__enter__.return_value = mock_response

    checker = UpdateChecker(client=mock_client)
    dest = tmp_path / "u.tar.gz"
    assert checker.download("https://x/u.tar.gz", expected, dest) is True
    assert dest.read_bytes() == content
    mock_client.stream.assert_called_once_with("GET", "https://x/u.tar.gz")


def test_download_streaming_http_error_cleans_up(tmp_path):
    mock_response = MagicMock()
    mock_response.raise_for_status.side_effect = httpx.HTTPStatusError(
        "403", request=MagicMock(), response=MagicMock(status_code=403)
    )
    mock_client = MagicMock()
    mock_client.stream.return_value.__enter__.return_value = mock_response

    checker = UpdateChecker(client=mock_client)
    dest = tmp_path / "u.tar.gz"
    assert checker.download("https://x/u.tar.gz", "aa" * 32, dest) is False
    assert not dest.exists()
    assert not dest.with_name(dest.name + ".part").exists()


# ---- 下载候选 ----


def test_build_download_candidates():
    checker = UpdateChecker()
    mirrors = ["https://ghproxy.com/", "https://mirror.ghproxy.com"]
    candidates = checker.build_download_candidates("v0.5.0", ASSET_NAME, mirrors)
    assert candidates[0] == DIRECT_URL
    assert candidates[1] == "https://ghproxy.com/" + DIRECT_URL
    assert candidates[2] == "https://mirror.ghproxy.com/" + DIRECT_URL
    # 去重
    dup = checker.build_download_candidates(
        "v0.5.0", ASSET_NAME, ["https://ghproxy.com/", "https://ghproxy.com/"]
    )
    assert dup == [DIRECT_URL, "https://ghproxy.com/" + DIRECT_URL]


def test_build_download_candidates_uses_default_mirrors():
    checker = UpdateChecker()
    candidates = checker.build_download_candidates("v0.5.0", ASSET_NAME, None)
    assert candidates[0] == DIRECT_URL
    assert len(candidates) > 1


def test_build_download_candidates_uses_router_order():
    router = MagicMock()
    direct = _direct_download_url("v0.5.0", ASSET_NAME)
    mirror = "https://ghproxy.example/" + direct
    router.ordered_candidates.return_value = [mirror, direct]
    checker = UpdateChecker(
        router=router,
        download_mirrors=["https://ghproxy.example/"],
    )

    assert checker.build_download_candidates("v0.5.0", ASSET_NAME) == [mirror, direct]
    router.ordered_candidates.assert_called_once_with(direct, mirrors=[mirror])


def test_direct_download_url_adds_v_prefix():
    assert _direct_download_url("0.5.0", ASSET_NAME) == DIRECT_URL


# ---- version.json 降级链逐级回退（ADR-520） ----

M1_URL = "https://m1.example/version.json"
M2_URL = "https://m2.example/version.json"


def _make_manifest_raw(payload: dict, private_key: Ed25519PrivateKey) -> dict:
    """对任意 payload（不强制含 version）签名，返回带 signature 的清单。"""
    canonical = json.dumps(
        payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")
    manifest = dict(payload)
    manifest["signature"] = private_key.sign(canonical).hex()
    return manifest


def _manifest_fetch(mapping: dict):
    """按 URL 分发表的 fetch：未列出的 URL 返回 None（不可达）。"""

    def fetch_json(url):
        return mapping.get(url)

    return fetch_json


def test_manifest_primary_unreachable_falls_to_next_mirror():
    private_key, pubkey = _make_keypair()
    manifest = _make_manifest(
        "0.6.0",
        [{"name": ASSET_NAME, "url": DIRECT_URL, "sha256": "aa" * 32}],
        private_key,
    )
    calls = []

    def fetch_json(url):
        calls.append(url)
        return {M2_URL: manifest}.get(url)

    checker = UpdateChecker(
        fetch_json=fetch_json,
        update_pubkey=pubkey,
        current_version="0.1.0",
        manifest_urls=[M1_URL, M2_URL],
    )
    info = checker.check_for_update()

    assert info is not None
    assert info.source == "manifest"
    assert info.version == "0.6.0"
    # 主清单先试、不可达后才走下一镜像；API 权威路径在最前
    # （ADR-528：无路由器时 API 镜像在主站之后、manifest 之前被试）
    assert calls == [
        GITHUB_API_URL,
        GITHUB_API_MIRRORS[0],
        M1_URL,
        M2_URL,
    ]


def test_manifest_bad_signature_on_primary_falls_to_next_mirror():
    private_key, pubkey = _make_keypair()
    bad = _make_manifest("0.6.0", [], private_key)
    bad["signature"] = "00" * 64
    good = _make_manifest("0.6.0", [], private_key)
    checker = UpdateChecker(
        fetch_json=_manifest_fetch({M1_URL: bad, M2_URL: good}),
        update_pubkey=pubkey,
        current_version="0.1.0",
        manifest_urls=[M1_URL, M2_URL],
    )

    info = checker._check_version_manifest()

    # 单个镜像被投毒（坏签名）不得毒化整条链：下一镜像的合法清单仍接受
    assert info is not None
    assert info.version == "0.6.0"


def test_manifest_stale_version_on_primary_falls_to_next_mirror():
    private_key, pubkey = _make_keypair()
    stale = _make_manifest("0.6.0", [], private_key)
    fresh = _make_manifest("0.7.0", [], private_key)
    checker = UpdateChecker(
        fetch_json=_manifest_fetch({M1_URL: stale, M2_URL: fresh}),
        update_pubkey=pubkey,
        current_version="0.6.0",
        manifest_urls=[M1_URL, M2_URL],
    )

    info = checker._check_version_manifest()

    # 主清单版本不新于当前版本时不直接判“无更新”，继续试下一镜像
    assert info is not None
    assert info.version == "0.7.0"


def test_manifest_missing_version_on_primary_falls_to_next_mirror():
    private_key, pubkey = _make_keypair()
    no_version = _make_manifest_raw({"assets": []}, private_key)
    good = _make_manifest("0.6.0", [], private_key)
    checker = UpdateChecker(
        fetch_json=_manifest_fetch({M1_URL: no_version, M2_URL: good}),
        update_pubkey=pubkey,
        current_version="0.1.0",
        manifest_urls=[M1_URL, M2_URL],
    )

    info = checker._check_version_manifest()

    assert info is not None
    assert info.version == "0.6.0"


def test_manifest_non_dict_response_falls_to_next_mirror():
    private_key, pubkey = _make_keypair()
    good = _make_manifest("0.6.0", [], private_key)
    checker = UpdateChecker(
        fetch_json=_manifest_fetch({M1_URL: ["not", "a", "dict"], M2_URL: good}),
        update_pubkey=pubkey,
        current_version="0.1.0",
        manifest_urls=[M1_URL, M2_URL],
    )

    info = checker._check_version_manifest()

    assert info is not None
    assert info.version == "0.6.0"


def test_manifest_fetch_raises_falls_to_next_mirror():
    private_key, pubkey = _make_keypair()
    good = _make_manifest("0.6.0", [], private_key)

    def fetch_json(url):
        if url == M1_URL:
            raise httpx.ConnectError("mirror down")
        return {M2_URL: good}.get(url)

    checker = UpdateChecker(
        fetch_json=fetch_json,
        update_pubkey=pubkey,
        current_version="0.1.0",
        manifest_urls=[M1_URL, M2_URL],
    )

    info = checker._check_version_manifest()

    assert info is not None
    assert info.version == "0.6.0"


def test_manifest_all_mirrors_fail_returns_none():
    checker = UpdateChecker(
        fetch_json=lambda url: None,
        update_pubkey="00" * 32,
        current_version="0.1.0",
        manifest_urls=[M1_URL, M2_URL],
    )

    assert checker._check_version_manifest() is None
    assert checker.check_for_update() is None


def test_manifest_same_version_on_all_mirrors_returns_none():
    private_key, pubkey = _make_keypair()
    same = _make_manifest("0.6.0", [], private_key)
    checker = UpdateChecker(
        fetch_json=_manifest_fetch({M1_URL: same, M2_URL: same}),
        update_pubkey=pubkey,
        current_version="0.6.0",
        manifest_urls=[M1_URL, M2_URL],
    )

    assert checker._check_version_manifest() is None
    assert checker.check_for_update() is None


def test_manifest_empty_urls_disables_chain():
    private_key, pubkey = _make_keypair()
    manifest = _make_manifest("0.9.0", [], private_key)
    checker = UpdateChecker(
        fetch_json=lambda url: manifest,
        update_pubkey=pubkey,
        current_version="0.1.0",
        manifest_urls=[],
    )

    # 显式空清单 = 禁用 manifest 链：_check_version_manifest 的空守卫须可达，
    # 构造器不得用 `or` 把 [] 悄悄换成默认链
    assert checker._manifest_urls == []
    assert checker._check_version_manifest() is None
    assert checker.check_for_update() is None


def test_manifest_urls_none_uses_defaults():
    private_key, pubkey = _make_keypair()
    manifest = _make_manifest("0.9.0", [], private_key)
    calls = []

    def fetch_json(url):
        calls.append(url)
        return manifest if url == VERSION_MANIFEST_PATHS[0] else None

    checker = UpdateChecker(
        fetch_json=fetch_json,
        update_pubkey=pubkey,
        current_version="0.1.0",
        manifest_urls=None,
    )

    assert checker._manifest_urls == VERSION_MANIFEST_PATHS
    info = checker.check_for_update()
    assert info is not None
    assert info.version == "0.9.0"
    assert calls == [
        GITHUB_API_URL,
        GITHUB_API_MIRRORS[0],  # ADR-528：无路由器时 API 镜像也被试
        VERSION_MANIFEST_PATHS[0],
    ]


# ---- 候选排序与路由器容错（ADR-520） ----


def test_ordered_candidates_without_router_preserves_fixed_order():
    checker = UpdateChecker(fetch_json=lambda url: None)

    assert checker._ordered_candidates("a", ["b", "c"]) == ["a", "b", "c"]
    assert checker._ordered_candidates("a", []) == ["a"]


def test_ordered_candidates_router_exception_falls_back_to_fixed_order():
    private_key, pubkey = _make_keypair()
    manifest = _make_manifest("0.6.0", [], private_key)
    router = MagicMock()
    router.ordered_candidates.side_effect = RuntimeError("router down")
    checker = UpdateChecker(
        fetch_json=_manifest_fetch({M1_URL: manifest}),
        update_pubkey=pubkey,
        current_version="0.1.0",
        manifest_urls=[M1_URL, M2_URL],
        router=router,
    )

    info = checker._check_version_manifest()

    # 路由异常不得阻断 OTA 检查：退回固定顺序，主清单仍被接受
    assert info is not None
    assert info.version == "0.6.0"
    assert router.ordered_candidates.called


def test_router_record_exception_does_not_break_check():
    private_key, pubkey = _make_keypair()
    manifest = _make_manifest("0.6.0", [], private_key)
    router = MagicMock()
    router.ordered_candidates.return_value = [M1_URL, M2_URL]
    router.record.side_effect = RuntimeError("stats down")
    checker = UpdateChecker(
        fetch_json=_manifest_fetch({M1_URL: manifest}),
        update_pubkey=pubkey,
        current_version="0.1.0",
        manifest_urls=[M1_URL, M2_URL],
        router=router,
    )

    info = checker.check_for_update()

    assert info is not None
    assert info.version == "0.6.0"


# ---- API→manifest 的 sha256 补齐（ADR-520） ----


def test_api_without_sha256_completed_from_same_version_manifest():
    private_key, pubkey = _make_keypair()
    release = {
        "tag_name": "v0.6.0",
        "body": "release notes",
        "assets": [{"name": ASSET_NAME, "browser_download_url": DIRECT_URL}],
    }
    manifest = _make_manifest(
        "0.6.0",
        [{"name": ASSET_NAME, "url": DIRECT_URL, "sha256": "cc" * 32}],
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
    assert info.release_notes == "release notes"
    assert info.assets[0]["sha256"] == "cc" * 32


def test_api_without_sha256_manifest_version_mismatch_keeps_empty():
    private_key, pubkey = _make_keypair()
    release = {
        "tag_name": "v0.6.0",
        "assets": [{"name": ASSET_NAME, "browser_download_url": DIRECT_URL}],
    }
    manifest = _make_manifest(
        "0.7.0",
        [{"name": ASSET_NAME, "url": DIRECT_URL, "sha256": "cc" * 32}],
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

    # 清单版本与 API 版本不一致时不补 hash（不同版本的资产集合不可混用）
    assert info is not None
    assert info.assets[0]["sha256"] == ""


def test_api_with_sha256_does_not_consult_manifest():
    digest = "dd" * 32
    release = {
        "tag_name": "v0.6.0",
        "assets": [
            {
                "name": ASSET_NAME,
                "browser_download_url": DIRECT_URL,
                "sha256": digest,
            }
        ],
    }
    calls = []

    def fetch_json(url):
        calls.append(url)
        return release if url == GITHUB_API_URL else None

    checker = UpdateChecker(fetch_json=fetch_json, current_version="0.1.0")
    info = checker.check_for_update()

    assert info is not None
    assert info.assets[0]["sha256"] == digest
    assert all(url not in VERSION_MANIFEST_PATHS for url in calls)


def test_api_newer_manifest_check_fails_keeps_api_info():
    release = {
        "tag_name": "v0.6.0",
        "assets": [{"name": ASSET_NAME, "browser_download_url": DIRECT_URL}],
    }

    def fetch_json(url):
        return release if url == GITHUB_API_URL else None

    checker = UpdateChecker(
        fetch_json=fetch_json, update_pubkey="00" * 32, current_version="0.1.0"
    )
    info = checker.check_for_update()

    # 清单链全灭时 API 的发现结果仍返回（hash 为空，下载时再校验拒绝）
    assert info is not None
    assert info.source == "github_api"
    assert info.assets[0]["sha256"] == ""


# ---- 清单资产结构过滤（ADR-520） ----


def test_manifest_assets_non_list_accepted_empty():
    private_key, pubkey = _make_keypair()
    manifest = _make_manifest_raw(
        {"version": "0.9.0", "assets": {"name": ASSET_NAME}}, private_key
    )
    checker = UpdateChecker(
        fetch_json=lambda url: manifest,
        update_pubkey=pubkey,
        current_version="0.1.0",
        manifest_urls=[M1_URL],
    )

    info = checker._check_version_manifest()

    assert info is not None
    assert info.version == "0.9.0"
    assert info.assets == []


def test_manifest_asset_items_without_name_skipped():
    private_key, pubkey = _make_keypair()
    manifest = _make_manifest(
        "0.9.0",
        [
            "not-a-dict",
            {"url": "https://x/no-name.tar.gz"},
            {"name": "  ", "url": "https://x/blank.tar.gz"},
            {
                "name": "a.tar.gz",
                "url": "https://x/a.tar.gz",
                "sha256": "SHA256:" + "EE" * 32,
            },
            {"name": "b.tar.gz", "url": "", "sha256": None},
        ],
        private_key,
    )
    checker = UpdateChecker(
        fetch_json=lambda url: manifest,
        update_pubkey=pubkey,
        current_version="0.1.0",
        manifest_urls=[M1_URL],
    )

    info = checker._check_version_manifest()

    assert info is not None
    assert info.assets == [
        {"name": "a.tar.gz", "url": "https://x/a.tar.gz", "sha256": "ee" * 32},
        {"name": "b.tar.gz", "url": "", "sha256": ""},
    ]


# ---- 下载侧目标测试收口（ADR-521） ----


def test_download_fetch_bytes_http_error_cleans_up(tmp_path):
    router = MagicMock()
    calls = []

    def fetch_bytes(url):
        calls.append(url)
        raise httpx.ConnectError("mirror down")

    checker = UpdateChecker(fetch_bytes=fetch_bytes, router=router)
    dest = tmp_path / "update.tar.gz"

    assert checker.download("https://x/update.tar.gz", "aa" * 32, dest) is False
    assert calls == ["https://x/update.tar.gz"]
    assert not dest.exists()
    assert not dest.with_name(dest.name + ".part").exists()
    router.record.assert_called_once()
    assert router.record.call_args.kwargs["ok"] is False


def test_download_fetch_bytes_os_error_cleans_up(tmp_path):
    def fetch_bytes(url):
        raise OSError("disk error")

    checker = UpdateChecker(fetch_bytes=fetch_bytes)
    dest = tmp_path / "update.tar.gz"

    assert checker.download("https://x/update.tar.gz", "aa" * 32, dest) is False
    assert not dest.exists()
    assert not dest.with_name(dest.name + ".part").exists()


def test_download_parent_mkdir_failure_rejected(tmp_path):
    blocker = tmp_path / "blocker"
    blocker.write_text("not a directory", encoding="utf-8")
    checker = UpdateChecker(fetch_bytes=lambda url: b"data")
    dest = blocker / "update.tar.gz"

    assert checker.download("https://x/update.tar.gz", "aa" * 32, dest) is False
    assert not dest.exists()


def test_download_replace_failure_cleans_up(tmp_path):
    content = b"hello update archive"
    expected = hashlib.sha256(content).hexdigest()
    checker = UpdateChecker(fetch_bytes=lambda url: content)
    dest = tmp_path / "update.tar.gz"
    dest.mkdir()  # 目标已是目录：os.replace 临时文件到目录上抛 OSError
    part = dest.with_name(dest.name + ".part")

    assert checker.download("https://x/update.tar.gz", expected, dest) is False
    assert dest.is_dir()
    assert not part.exists()


def test_download_sha256_prefix_and_case_normalized(tmp_path):
    content = b"hello update archive"
    expected = "SHA256:" + hashlib.sha256(content).hexdigest().upper()
    checker = UpdateChecker(fetch_bytes=lambda url: content)
    dest = tmp_path / "update.tar.gz"

    assert checker.download("https://x/update.tar.gz", expected, dest) is True
    assert dest.read_bytes() == content


def test_download_invalid_sha256_rejected_without_fetch(tmp_path):
    calls = []
    checker = UpdateChecker(fetch_bytes=lambda url: calls.append(url) or b"data")
    dest = tmp_path / "update.tar.gz"

    for bad in ("zz" * 32, "aa" * 16, 1234, "  "):
        assert checker.download("https://x/update.tar.gz", bad, dest) is False
    assert calls == []
    assert not dest.exists()
    assert not dest.with_name(dest.name + ".part").exists()


def test_download_success_records_route_ok(tmp_path):
    content = b"hello update archive"
    expected = hashlib.sha256(content).hexdigest()
    router = MagicMock()
    checker = UpdateChecker(fetch_bytes=lambda url: content, router=router)
    dest = tmp_path / "update.tar.gz"

    assert checker.download("https://x/update.tar.gz", expected, dest) is True
    router.record.assert_called_once()
    assert router.record.call_args.args[0] == "https://x/update.tar.gz"
    assert router.record.call_args.kwargs["ok"] is True


def test_download_router_record_exception_does_not_break_download(tmp_path):
    content = b"hello update archive"
    expected = hashlib.sha256(content).hexdigest()
    router = MagicMock()
    router.record.side_effect = RuntimeError("stats down")
    checker = UpdateChecker(fetch_bytes=lambda url: content, router=router)
    dest = tmp_path / "update.tar.gz"

    assert checker.download("https://x/update.tar.gz", expected, dest) is True
    assert dest.read_bytes() == content


def test_download_creates_nested_parent_dirs(tmp_path):
    content = b"hello update archive"
    expected = hashlib.sha256(content).hexdigest()
    checker = UpdateChecker(fetch_bytes=lambda url: content)
    dest = tmp_path / "a" / "b" / "update.tar.gz"

    assert checker.download("https://x/update.tar.gz", expected, dest) is True
    assert dest.read_bytes() == content


def test_download_empty_payload_accepted_when_hash_matches(tmp_path):
    expected = hashlib.sha256(b"").hexdigest()
    checker = UpdateChecker(fetch_bytes=lambda url: b"")
    dest = tmp_path / "update.tar.gz"

    # 空载荷不是失败：fetch_bytes 返回 None 才表示拉取失败，b"" 是合法内容
    assert checker.download("https://x/update.tar.gz", expected, dest) is True
    assert dest.read_bytes() == b""


def test_download_replaces_stale_part_file(tmp_path):
    content = b"hello update archive"
    expected = hashlib.sha256(content).hexdigest()
    checker = UpdateChecker(fetch_bytes=lambda url: content)
    dest = tmp_path / "update.tar.gz"
    part = dest.with_name(dest.name + ".part")
    part.write_bytes(b"stale garbage from a crashed run")

    assert checker.download("https://x/update.tar.gz", expected, dest) is True
    assert dest.read_bytes() == content
    assert not part.exists()


def test_download_streaming_multi_chunk_hash(tmp_path):
    chunks = [b"hello ", b"update", b" archive"]
    expected = hashlib.sha256(b"".join(chunks)).hexdigest()
    mock_response = MagicMock()
    mock_response.iter_bytes.return_value = iter(chunks)
    mock_client = MagicMock()
    mock_client.stream.return_value.__enter__.return_value = mock_response

    checker = UpdateChecker(client=mock_client)
    dest = tmp_path / "u.tar.gz"
    assert checker.download("https://x/u.tar.gz", expected, dest) is True
    assert dest.read_bytes() == b"hello update archive"


def test_download_streaming_write_os_error_cleans_up(tmp_path):
    mock_response = MagicMock()
    mock_response.iter_bytes.side_effect = OSError("disk full")
    mock_client = MagicMock()
    mock_client.stream.return_value.__enter__.return_value = mock_response

    checker = UpdateChecker(client=mock_client)
    dest = tmp_path / "u.tar.gz"
    assert checker.download("https://x/u.tar.gz", "aa" * 32, dest) is False
    assert not dest.exists()
    assert not dest.with_name(dest.name + ".part").exists()


def test_download_stream_connect_error_cleans_up(tmp_path):
    mock_client = MagicMock()
    mock_client.stream.side_effect = httpx.ConnectError("connection refused")
    checker = UpdateChecker(client=mock_client)
    dest = tmp_path / "u.tar.gz"

    assert checker.download("https://x/u.tar.gz", "aa" * 32, dest) is False
    assert not dest.exists()
    assert not dest.with_name(dest.name + ".part").exists()


# ---- 下载候选构造（ADR-521） ----


def test_build_download_candidates_router_exception_falls_back():
    router = MagicMock()
    router.ordered_candidates.side_effect = RuntimeError("router down")
    checker = UpdateChecker(
        router=router,
        download_mirrors=["https://ghproxy.example/"],
    )

    candidates = checker.build_download_candidates("v0.5.0", ASSET_NAME)

    # 路由异常不得阻断下载候选构造：退回固定顺序（直链 + 镜像）
    assert candidates == [
        DIRECT_URL,
        "https://ghproxy.example/" + DIRECT_URL,
    ]


def test_build_download_candidates_empty_mirrors_only_direct():
    checker = UpdateChecker()

    assert checker.build_download_candidates("v0.5.0", ASSET_NAME, []) == [DIRECT_URL]


def test_build_download_candidates_blank_mirrors_skipped():
    checker = UpdateChecker()

    candidates = checker.build_download_candidates(
        "v0.5.0", ASSET_NAME, ["", "   ", "https://m.example/"]
    )

    assert candidates == [DIRECT_URL, "https://m.example/" + DIRECT_URL]


def test_build_download_candidates_router_called_with_none_when_no_mirrors():
    router = MagicMock()
    direct = _direct_download_url("v0.5.0", ASSET_NAME)
    router.ordered_candidates.return_value = [direct]
    checker = UpdateChecker(router=router)

    assert checker.build_download_candidates("v0.5.0", ASSET_NAME, []) == [direct]
    router.ordered_candidates.assert_called_once_with(direct, mirrors=None)


def test_download_mirrors_empty_list_uses_defaults():
    checker = UpdateChecker(download_mirrors=[])

    # 与 manifest_urls=[] 的禁用语义不同：update.mirrors 默认 [] 在配置层即
    # 表示“用内置链”（ADR-520 已知局限），构造器 `or` 在此是有意的
    assert checker._download_mirrors == DEFAULT_DOWNLOAD_MIRRORS
    candidates = checker.build_download_candidates("v0.5.0", ASSET_NAME)
    assert candidates[0] == DIRECT_URL
    assert candidates[1] == DEFAULT_DOWNLOAD_MIRRORS[0] + DIRECT_URL
    assert len(candidates) == 1 + len(DEFAULT_DOWNLOAD_MIRRORS)


def test_build_download_candidates_uses_instance_default_mirrors():
    mirrors = ["https://a.example/", "https://b.example/"]
    checker = UpdateChecker(download_mirrors=mirrors)

    candidates = checker.build_download_candidates("v0.5.0", ASSET_NAME)

    assert candidates == [
        DIRECT_URL,
        "https://a.example/" + DIRECT_URL,
        "https://b.example/" + DIRECT_URL,
    ]


# ---- 检查侧收口（ADR-522）----


def _router_with_api_mirror() -> MagicMock:
    """API 候选按 [主站, 镜像] 固定顺序，manifest 链保持固定顺序。"""
    router = MagicMock()

    def ordered(primary, mirrors=None):
        if primary == GITHUB_API_URL:
            return [GITHUB_API_URL, GITHUB_API_MIRRORS[0]]
        return [primary, *(mirrors or [])]

    router.ordered_candidates.side_effect = ordered
    return router


def _mock_client_response(json_value=None, json_error=None, status_error=None):
    """构造 get() 返回指定 JSON / 抛指定错误的 MagicMock 客户端。"""
    response = MagicMock()
    response.status_code = 200  # ADR-723: status 毒化整包拒绝，替身须给真值
    response.headers = {}
    if json_error is not None:
        response.json.side_effect = json_error
        response.content = b"{invalid json"  # ADR-661: 生产改读 content
    else:
        response.json.return_value = json_value
        response.content = json.dumps(json_value).encode(
            "utf-8"
        )  # ADR-661: 生产改读 content
    if status_error is not None:
        response.raise_for_status.side_effect = status_error
    client = MagicMock()
    client.get.return_value = response
    return client


def test_get_json_client_connect_error_returns_none():
    client = MagicMock()
    client.get.side_effect = httpx.ConnectError("network down")
    checker = UpdateChecker(client=client, current_version="0.1.0")

    assert checker.check_for_update() is None
    # ADR-528：无路由器时 API 主站 + 镜像 + 5 条 manifest 候选逐一尝试，均走真实 httpx 路径
    assert client.get.call_count == 2 + len(VERSION_MANIFEST_PATHS)


def test_get_json_client_http_status_error_returns_none():
    client = _mock_client_response(
        json_value={"tag_name": "v9.9.9", "assets": []},
        status_error=httpx.HTTPStatusError(
            "403", request=MagicMock(), response=MagicMock(status_code=403)
        ),
    )
    checker = UpdateChecker(client=client, current_version="0.1.0")

    assert checker.check_for_update() is None
    assert client.get.call_count == 2 + len(VERSION_MANIFEST_PATHS)


def test_get_json_client_invalid_json_returns_none():
    client = _mock_client_response(json_error=ValueError("not json"))
    checker = UpdateChecker(client=client, current_version="0.1.0")

    assert checker.check_for_update() is None
    assert client.get.call_count == 2 + len(VERSION_MANIFEST_PATHS)


def test_get_json_client_non_dict_json_returns_none():
    client = _mock_client_response(json_value=["not", "a", "dict"])
    checker = UpdateChecker(client=client, current_version="0.1.0")

    assert checker.check_for_update() is None
    assert client.get.call_count == 2 + len(VERSION_MANIFEST_PATHS)


def test_get_json_client_happy_path_returns_release():
    release = {
        "tag_name": "v9.9.9",
        "body": "notes",
        "assets": [
            {"name": ASSET_NAME, "browser_download_url": DIRECT_URL},
        ],
    }
    client = _mock_client_response(json_value=release)
    checker = UpdateChecker(client=client, current_version="0.1.0")

    info = checker.check_for_update()

    assert info is not None
    assert info.version == "9.9.9"
    assert info.source == "github_api"
    assert info.release_notes == "notes"
    assert client.get.call_args_list[0].args[0] == GITHUB_API_URL


def test_api_missing_tag_continues_to_next_candidate():
    mirror_url = GITHUB_API_MIRRORS[0]
    release = {"tag_name": "v0.5.0", "assets": []}

    def fetch_json(url):
        if url == GITHUB_API_URL:
            return {"assets": []}  # 无 tag_name
        if url == mirror_url:
            return release
        return None

    checker = UpdateChecker(
        fetch_json=fetch_json,
        current_version="0.1.0",
        router=_router_with_api_mirror(),
    )

    info = checker.check_for_update()

    assert info is not None
    assert info.version == "0.5.0"
    assert info.source == "github_api"


def test_api_non_string_tag_continues_to_next_candidate():
    mirror_url = GITHUB_API_MIRRORS[0]
    release = {"tag_name": "v0.5.0", "assets": []}

    def fetch_json(url):
        if url == GITHUB_API_URL:
            return {"tag_name": 123, "assets": []}
        if url == mirror_url:
            return release
        return None

    checker = UpdateChecker(
        fetch_json=fetch_json,
        current_version="0.1.0",
        router=_router_with_api_mirror(),
    )

    info = checker.check_for_update()

    assert info is not None
    assert info.version == "0.5.0"


def test_api_blank_tag_continues_to_next_candidate():
    mirror_url = GITHUB_API_MIRRORS[0]
    release = {"tag_name": "v0.5.0", "assets": []}

    def fetch_json(url):
        if url == GITHUB_API_URL:
            return {"tag_name": "   ", "assets": []}
        if url == mirror_url:
            return release
        return None

    checker = UpdateChecker(
        fetch_json=fetch_json,
        current_version="0.1.0",
        router=_router_with_api_mirror(),
    )

    info = checker.check_for_update()

    assert info is not None
    assert info.version == "0.5.0"


def test_api_all_candidates_missing_tag_returns_none():
    checker = UpdateChecker(
        fetch_json=lambda url: {"assets": []},
        current_version="0.1.0",
        manifest_urls=[],
        router=_router_with_api_mirror(),
    )

    assert checker._check_github_api() is None
    assert checker.check_for_update() is None


def test_api_uppercase_v_prefix_accepted():
    release = {"tag_name": "V0.6.0", "assets": []}
    checker = UpdateChecker(fetch_json=lambda url: release, current_version="0.1.0")

    info = checker.check_for_update()

    assert info is not None
    assert info.version == "0.6.0"


def test_api_not_newer_returns_none_and_falls_back_to_manifest():
    private_key, pubkey = _make_keypair()
    manifest = _make_manifest(
        "0.6.0",
        [{"name": ASSET_NAME, "url": DIRECT_URL, "sha256": "aa" * 32}],
        private_key,
    )
    mirror_url = GITHUB_API_MIRRORS[0]
    calls = []

    def fetch_json(url):
        calls.append(url)
        if url == GITHUB_API_URL:
            return {"tag_name": "v0.1.0", "assets": []}  # 与当前版相同，不新
        if url == mirror_url:
            return {"tag_name": "v0.7.0", "assets": []}  # 绝不该被续试
        if url == VERSION_MANIFEST_PATHS[0]:
            return manifest
        return None

    checker = UpdateChecker(
        fetch_json=fetch_json,
        current_version="0.1.0",
        update_pubkey=pubkey,
        router=_router_with_api_mirror(),
    )

    # API 首候选报“不新”即返回 None，不续试下一候选
    assert checker._check_github_api() is None
    assert mirror_url not in calls

    info = checker.check_for_update()

    # 降级 manifest 链接手，版本取 manifest 的 0.6.0 而非镜像的 0.7.0
    assert info is not None
    assert info.source == "manifest"
    assert info.version == "0.6.0"


def test_api_assets_url_key_fallback():
    release = {
        "tag_name": "v0.5.0",
        "assets": [
            {"name": "a.tar.gz", "url": "https://m.example/a.tar.gz"},
            {
                "name": "b.tar.gz",
                "browser_download_url": DIRECT_URL,
                "url": "https://m.example/b.tar.gz",
            },
            {"name": "c.tar.gz"},
        ],
    }
    checker = UpdateChecker(fetch_json=lambda url: release, current_version="0.1.0")

    info = checker.check_for_update()

    assert info is not None
    assert info.assets[0]["url"] == "https://m.example/a.tar.gz"
    # 两键并存时 browser_download_url 优先
    assert info.assets[1]["url"] == DIRECT_URL
    # 两键皆无时为空串，不抛异常
    assert info.assets[2]["url"] == ""


def test_api_assets_non_list_and_invalid_items_skipped():
    assert UpdateChecker._parse_api_assets("not-a-list") == []
    assert UpdateChecker._parse_api_assets({"name": ASSET_NAME}) == []
    assert UpdateChecker._parse_api_assets(None) == []

    assets = UpdateChecker._parse_api_assets(
        [
            "not-a-dict",
            {"url": DIRECT_URL},  # 无 name
            {"name": "   ", "url": DIRECT_URL},  # 空白 name
            {
                "name": ASSET_NAME,
                "browser_download_url": DIRECT_URL,
                "sha256": f"SHA256:{'AB' * 32}",
            },
        ]
    )

    assert len(assets) == 1
    assert assets[0] == {
        "name": ASSET_NAME,
        "url": DIRECT_URL,
        "sha256": "ab" * 32,
    }


def test_verify_manifest_signature_rejects_bad_keys_and_signatures():
    private_key, pubkey = _make_keypair()
    manifest = _make_manifest("0.6.0", [], private_key)
    signature = manifest["signature"]
    good = UpdateChecker(update_pubkey=pubkey)

    assert good._verify_manifest_signature(manifest, signature) is True
    assert good._verify_manifest_signature(manifest, "ed25519:" + signature) is True
    assert (
        UpdateChecker(update_pubkey="ed25519:" + pubkey)._verify_manifest_signature(
            manifest, signature
        )
        is True
    )
    # 空公钥 / 畸形公钥 hex / 长度不足的公钥一律拒绝
    assert (
        UpdateChecker(update_pubkey="")._verify_manifest_signature(manifest, signature)
        is False
    )
    assert (
        UpdateChecker(update_pubkey="zzzz")._verify_manifest_signature(
            manifest, signature
        )
        is False
    )
    assert (
        UpdateChecker(update_pubkey="ab" * 16)._verify_manifest_signature(
            manifest, signature
        )
        is False
    )
    # 畸形签名 hex / 空签名 / 合法 hex 但错 key 的签名一律拒绝
    assert good._verify_manifest_signature(manifest, "zzzz") is False
    assert good._verify_manifest_signature(manifest, "") is False
    assert good._verify_manifest_signature(manifest, "00" * 64) is False


def test_manifest_malformed_pubkey_hex_rejected():
    private_key, _ = _make_keypair()
    manifest = _make_manifest("0.6.0", [], private_key)
    checker = UpdateChecker(
        fetch_json=lambda url: None if url == GITHUB_API_URL else manifest,
        update_pubkey="zzzz",
    )

    assert checker.check_for_update() is None


def test_manifest_malformed_signature_hex_rejected():
    private_key, pubkey = _make_keypair()
    manifest = _make_manifest("0.6.0", [], private_key)
    manifest["signature"] = "zzzz"
    checker = UpdateChecker(
        fetch_json=lambda url: None if url == GITHUB_API_URL else manifest,
        update_pubkey=pubkey,
    )

    assert checker.check_for_update() is None


# ---- 无路由器 API 镜像收口（ADR-528）----


def test_api_mirror_tried_without_router_when_main_unreachable():
    """无路由器时主站无响应，镜像按声明顺序被试且采纳。"""
    mirror_url = GITHUB_API_MIRRORS[0]
    release = {"tag_name": "v0.5.0", "body": "notes", "assets": []}
    calls = []

    def fetch_json(url):
        calls.append(url)
        if url == mirror_url:
            return release
        return None

    checker = UpdateChecker(fetch_json=fetch_json, current_version="0.1.0")

    info = checker.check_for_update()

    assert info is not None
    assert info.version == "0.5.0"
    assert info.source == "github_api"
    assert info.release_notes == "notes"
    assert calls == [GITHUB_API_URL, mirror_url]


def test_api_mirror_tried_without_router_when_main_tag_missing():
    """无路由器时主站返回无 tag 响应，续试镜像。"""
    mirror_url = GITHUB_API_MIRRORS[0]
    release = {"tag_name": "v0.5.0", "assets": []}
    calls = []

    def fetch_json(url):
        calls.append(url)
        if url == GITHUB_API_URL:
            return {"assets": []}  # 无 tag_name
        if url == mirror_url:
            return release
        return None

    checker = UpdateChecker(fetch_json=fetch_json, current_version="0.1.0")

    info = checker.check_for_update()

    assert info is not None
    assert info.version == "0.5.0"
    assert calls == [GITHUB_API_URL, mirror_url]


def test_api_mirror_not_tried_without_router_when_main_succeeds():
    """无路由器时主站成功，镜像零额外请求。"""
    release = {"tag_name": "v0.5.0", "assets": []}
    calls = []

    def fetch_json(url):
        calls.append(url)
        return release if url == GITHUB_API_URL else None

    checker = UpdateChecker(fetch_json=fetch_json, current_version="0.1.0")

    info = checker.check_for_update()

    assert info is not None
    assert info.version == "0.5.0"
    assert calls == [GITHUB_API_URL]


def test_api_not_newer_without_router_falls_back_to_manifest():
    """无路由器时首候选报“不新”仍短路，镜像绝不被续试，降级 manifest 链。"""
    private_key, pubkey = _make_keypair()
    manifest = _make_manifest(
        "0.6.0",
        [{"name": ASSET_NAME, "url": DIRECT_URL, "sha256": "aa" * 32}],
        private_key,
    )
    mirror_url = GITHUB_API_MIRRORS[0]
    calls = []

    def fetch_json(url):
        calls.append(url)
        if url == GITHUB_API_URL:
            return {"tag_name": "v0.1.0", "assets": []}  # 与当前版相同，不新
        if url == mirror_url:
            return {"tag_name": "v0.7.0", "assets": []}  # 绝不该被续试
        if url == VERSION_MANIFEST_PATHS[0]:
            return manifest
        return None

    checker = UpdateChecker(
        fetch_json=fetch_json,
        current_version="0.1.0",
        update_pubkey=pubkey,
    )

    # API 首候选报“不新”即返回 None，不续试下一候选
    assert checker._check_github_api() is None
    assert mirror_url not in calls

    info = checker.check_for_update()

    # 降级 manifest 链取 0.6.0 而非镜像的 0.7.0
    assert info is not None
    assert info.source == "manifest"
    assert info.version == "0.6.0"


def test_api_non_string_body_release_notes_empty():
    """非字符串 body（数字 / dict / list / 缺失）一律 release_notes 为空串。"""
    for body in (123, {"text": "x"}, ["notes"], None):
        release = {"tag_name": "v0.5.0", "assets": []}
        if body is not None:
            release["body"] = body
        checker = UpdateChecker(
            fetch_json=lambda url, r=release: r, current_version="0.1.0"
        )

        info = checker.check_for_update()

        assert info is not None
        assert info.release_notes == ""


def test_api_all_candidates_fail_without_router_returns_none():
    """无路由器且主站与镜像均失败时 API 侧返回 None（manifest 显式禁用）。"""
    calls = []

    def fetch_json(url):
        calls.append(url)
        return None

    checker = UpdateChecker(
        fetch_json=fetch_json,
        current_version="0.1.0",
        manifest_urls=[],
    )

    assert checker._check_github_api() is None
    assert calls == [GITHUB_API_URL, GITHUB_API_MIRRORS[0]]
    assert checker.check_for_update() is None
