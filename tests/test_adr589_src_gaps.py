"""ADR-589: ott_repo_manifest.py 剩余单点盲区目标测试收口。

生产代码零改动；只锁 ott_repo_manifest.py 的剩余分支。
缺口来源：ADR-588 轮全量覆盖报告（ott_repo_manifest.py 81%，62 缺失 /
27 未走完弧）。分组：A 空 URL 守卫与 load_local_manifest、B 镜像循环
非 dict 条目、C IPFS 网关、D 智能路由、E _fetch_manifest 解析态、
F 本地 manifest、G 后台刷新闭包、H 缓存读写磁盘兜底、I 快照参照取自
缓存、J revocations 应用、K clear_cache、L 验签异常。
"""

import json
import os
import shutil
import time
from pathlib import Path
from unittest.mock import MagicMock

import httpx
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
)
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    PublicFormat,
)

from src.backend.config.runtime_config import RuntimeConfig, SourceRepoEntry
from src.backend.integration.ott_repo_manifest import (
    RepoManifestCache,
    repo_cache_key,
)

_CID = "QmYwAPJzv5CZsnA625s3Xf2nemtYgPpHdWEz79ojWnPbdG"
_RAW_URL = "https://raw.githubusercontent.com/whynusn/ott-source-hub/main/manifest.json"
_JSDELIVR_URL = "https://cdn.jsdelivr.net/gh/whynusn/ott-source-hub@main/manifest.json"


def _valid_manifest() -> dict:
    return {
        "protocol": "ott-repo",
        "version": "1.0",
        "type": "repository",
        "repo_id": "texts.example.org",
        "name": "示例文库",
        "description": "精选中文文本",
        "maintainer": {"name": "someone", "homepage": "https://example.org"},
        "license": "CC-BY-SA-4.0",
        "updated_at": "2026-08-01T00:00:00+08:00",
        "mirrors": [
            {"url": "https://texts.example.org/ott-repo.json", "priority": 1},
        ],
        "trust": {
            "signature": "minisign:...",
            "pubkey": "ed25519:abc",
            "required": False,
        },
        "requires": {"ott_core": ">=1.0", "client_features": ["segmented_content"]},
        "sources": [
            {
                "type": "ott-instance",
                "authority": "texts.example.org",
                "label": "示例静态文库",
                "endpoints": [
                    {
                        "url": "https://texts.example.org/ott/",
                        "profile": "static",
                        "priority": 1,
                    }
                ],
                "tags": ["chinese"],
                "default_enabled": True,
            }
        ],
    }


def _mock_response(json_data=None, text="", status_code=200):
    response = MagicMock(spec=httpx.Response)
    response.status_code = status_code
    response.content = (
        json.dumps(json_data).encode("utf-8")
        if json_data is not None
        else text.encode("utf-8")
    )
    response.text = text
    response.headers = {}
    if json_data is not None:
        response.json.return_value = json_data
        response.content = json.dumps(json_data).encode(
            "utf-8"
        )  # ADR-661: 生产改读 content
    if status_code >= 400:
        response.raise_for_status.side_effect = httpx.HTTPStatusError(
            str(status_code), request=MagicMock(), response=response
        )
    else:
        response.raise_for_status = MagicMock()
    return response


def _sign_manifest(manifest: dict, priv: Ed25519PrivateKey) -> dict:
    """对 manifest 做 ed25519 签名并写入 trust 字段（与 _verify_trust 同构）。"""
    canonical = {k: v for k, v in manifest.items() if k != "trust"}
    canonical_bytes = json.dumps(
        canonical, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")
    sig = priv.sign(canonical_bytes)
    pubkey_hex = priv.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex()
    manifest["trust"] = {
        "signature": f"ed25519:{sig.hex()}",
        "pubkey": f"ed25519:{pubkey_hex}",
        "required": False,
    }
    return manifest


def _config_with_repo(
    tmp_path, *, url: str = "https://repo.example.com/r.json", **entry_kwargs
) -> tuple[RuntimeConfig, SourceRepoEntry]:
    cfg = {"source_repos": [{"url": url, **entry_kwargs}]}
    config = RuntimeConfig._from_dict(cfg)
    config._config_path = str(tmp_path / "config.json")
    return config, config.source_repos.repos[0]


class _SyncExecutor:
    """同步执行提交任务的 executor（测试替身）。"""

    def __init__(self) -> None:
        self.tasks: list = []

    def submit(self, task) -> None:
        self.tasks.append(task)
        task()


class _CaptureExecutor:
    """只记录不执行的 executor（测试锁争用）。"""

    def __init__(self) -> None:
        self.tasks: list = []

    def submit(self, task) -> None:
        self.tasks.append(task)


def _write_stale_cache(tmp_path, manifest, *, ttl_age_seconds=3600) -> Path:
    """写一份 TTL 已过期的缓存（mtime 回拨），返回缓存目录。"""
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    key = repo_cache_key("https://stale.org/r.json")
    path = cache_dir / f"{key}.json"
    path.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
    old = time.time() - ttl_age_seconds
    os.utime(path, (old, old))
    return cache_dir


def _cached_repo_id(cache_dir: Path, url: str) -> str:
    path = cache_dir / f"{repo_cache_key(url)}.json"
    return json.loads(path.read_text(encoding="utf-8"))["repo_id"]


# ---------------------------------------------------------------------------
# A: 空 URL 守卫与 load_local_manifest
# ---------------------------------------------------------------------------


def test_get_manifest_empty_url_returns_none(tmp_path):
    client = MagicMock(spec=httpx.Client)
    client.get.side_effect = RuntimeError("must not fetch for empty url")
    cache = RepoManifestCache(tmp_path / "cache", client, None)
    assert cache.get_manifest(SourceRepoEntry(url="")) is None
    client.get.assert_not_called()


def test_refresh_manifest_empty_url_returns_none(tmp_path):
    client = MagicMock(spec=httpx.Client)
    client.get.side_effect = RuntimeError("must not fetch for empty url")
    cache = RepoManifestCache(tmp_path / "cache", client, None)
    assert cache.refresh_manifest(SourceRepoEntry(url="")) is None
    client.get.assert_not_called()


def test_load_local_manifest_delegates_non_file_url(tmp_path):
    manifest = _valid_manifest()
    client = MagicMock(spec=httpx.Client)
    client.get.return_value = _mock_response(manifest)
    cache = RepoManifestCache(tmp_path / "cache", client, None)
    repo = SourceRepoEntry(url="https://texts.example.org/ott-repo.json")
    result = cache.load_local_manifest(repo)
    assert result is not None
    assert result["repo_id"] == "texts.example.org"
    assert client.get.call_count == 1
    assert client.get.call_args.args[0] == repo.url


def test_load_local_manifest_missing_file_returns_none(tmp_path):
    cache = RepoManifestCache(tmp_path / "cache", MagicMock(spec=httpx.Client), None)
    repo = SourceRepoEntry(url="file:///adr589-no-such-dir/ott-repo.json")
    assert cache.load_local_manifest(repo) is None


def test_load_local_manifest_valid_file_returns_validated(tmp_path):
    manifest_path = tmp_path / "ott-repo.json"
    manifest_path.write_text(
        json.dumps(_valid_manifest(), ensure_ascii=False), encoding="utf-8"
    )
    cache = RepoManifestCache(tmp_path / "cache", MagicMock(spec=httpx.Client), None)
    result = cache.load_local_manifest(SourceRepoEntry(url=manifest_path.as_uri()))
    assert result is not None
    assert result["repo_id"] == "texts.example.org"


# ---------------------------------------------------------------------------
# B: 镜像循环非 dict 条目
# ---------------------------------------------------------------------------


def test_mirror_loop_skips_non_dict_entry(tmp_path, monkeypatch):
    """已缓存 manifest 的 mirrors 含非 dict 条目 → 跳过，继续走有效镜像。"""
    manifest = _valid_manifest()
    client = MagicMock(spec=httpx.Client)
    client.get.side_effect = [
        _mock_response(None, status_code=500),
        _mock_response(manifest),
    ]
    cache = RepoManifestCache(tmp_path / "cache", client, None)
    cached = {
        "mirrors": [
            "not-a-dict",
            {"url": "https://mirror.example.org/ott-repo.json", "priority": 1},
        ]
    }
    monkeypatch.setattr(cache, "_read_validated_cache", lambda key: cached)
    repo = SourceRepoEntry(url="https://texts.example.org/ott-repo.json")
    result = cache.refresh_manifest(repo)
    assert result is not None
    assert result["repo_id"] == "texts.example.org"
    urls = [call.args[0] for call in client.get.call_args_list]
    assert urls == [
        "https://texts.example.org/ott-repo.json",
        "https://mirror.example.org/ott-repo.json",
    ]


# ---------------------------------------------------------------------------
# C: IPFS 网关
# ---------------------------------------------------------------------------


def test_ipfs_gateway_skipped_when_path_not_derivable(tmp_path):
    """有 CID 但 effective URL 非 GitHub/jsDelivr 形 → 路径不可派生，不发请求。"""
    client = MagicMock(spec=httpx.Client)
    client.get.return_value = _mock_response(None, status_code=500)
    cache = RepoManifestCache(tmp_path / "cache", client, None)
    repo = SourceRepoEntry(url="https://texts.example.org/r.json", ipfs_cid=_CID)
    assert cache.refresh_manifest(repo) is None
    assert client.get.call_count == 1


def test_ipfs_gateway_matching_repo_url_skipped(tmp_path, monkeypatch):
    """网关候选与订阅原地址相同 → 跳过该网关，继续下一个。"""
    client = MagicMock(spec=httpx.Client)
    fail_resp = _mock_response(None, status_code=500)
    client.get.side_effect = [fail_resp, fail_resp, fail_resp]
    cache = RepoManifestCache(tmp_path / "cache", client, None)
    repo = SourceRepoEntry(url=_RAW_URL, ipfs_cid=_CID)
    gateway_hit = f"https://ipfs.io/ipfs/{_CID}/manifest.json"
    monkeypatch.setattr(
        "src.backend.integration.ott_repo_manifest.ipfs_gateway_urls",
        lambda cid, path: [repo.url, gateway_hit],
    )
    assert cache.refresh_manifest(repo) is None
    urls = [call.args[0] for call in client.get.call_args_list]
    assert urls == [_RAW_URL, _JSDELIVR_URL, gateway_hit]


def test_ipfs_gateway_hit_returns_data(tmp_path):
    """主地址与 jsDelivr 均失败 → 首个 IPFS 网关命中即返。"""
    manifest = _valid_manifest()
    client = MagicMock(spec=httpx.Client)
    fail_resp = _mock_response(None, status_code=500)
    client.get.side_effect = [fail_resp, fail_resp, _mock_response(manifest)]
    cache = RepoManifestCache(tmp_path / "cache", client, None)
    repo = SourceRepoEntry(url=_RAW_URL, ipfs_cid=_CID)
    result = cache.refresh_manifest(repo)
    assert result is not None
    assert result["repo_id"] == "texts.example.org"
    urls = [call.args[0] for call in client.get.call_args_list]
    assert urls == [
        _RAW_URL,
        _JSDELIVR_URL,
        f"https://ipfs.io/ipfs/{_CID}/manifest.json",
    ]


def test_ipfs_gateways_all_fail_returns_none(tmp_path):
    """三个网关逐个失败 → 循环走完返回 (None, "")。"""
    client = MagicMock(spec=httpx.Client)
    fail_resp = _mock_response(None, status_code=500)
    client.get.side_effect = [fail_resp] * 5
    cache = RepoManifestCache(tmp_path / "cache", client, None)
    repo = SourceRepoEntry(url=_RAW_URL, ipfs_cid=_CID)
    assert cache.refresh_manifest(repo) is None
    urls = [call.args[0] for call in client.get.call_args_list]
    assert urls == [
        _RAW_URL,
        _JSDELIVR_URL,
        f"https://ipfs.io/ipfs/{_CID}/manifest.json",
        f"https://dweb.link/ipfs/{_CID}/manifest.json",
        f"https://cf-ipfs.com/ipfs/{_CID}/manifest.json",
    ]


# ---------------------------------------------------------------------------
# D: 智能路由
# ---------------------------------------------------------------------------


def _routed_cache(tmp_path, candidates):
    router = MagicMock()
    router.ordered_candidates.return_value = candidates
    client = MagicMock(spec=httpx.Client)
    cache = RepoManifestCache(tmp_path / "cache", client, None, router=router)
    return cache, client, router


def test_routed_hit_on_effective_url(tmp_path):
    """路由命中主地址：无后缀、record 记成功。"""
    manifest = _valid_manifest()
    cache, client, router = _routed_cache(
        tmp_path, ["https://texts.example.org/r.json"]
    )
    client.get.return_value = _mock_response(manifest)
    repo = SourceRepoEntry(url="https://texts.example.org/r.json")
    result = cache.refresh_manifest(repo)
    assert result is not None
    assert result["repo_id"] == "texts.example.org"
    router.record.assert_called_once()
    assert router.record.call_args.kwargs["ok"] is True
    _, kwargs = router.ordered_candidates.call_args
    assert kwargs["mirrors"] is None
    assert kwargs["ipfs_cid"] is None


def test_routed_hit_on_mirror(tmp_path):
    """路由命中镜像地址：命中即返、record 记成功。"""
    manifest = _valid_manifest()
    cache, client, router = _routed_cache(
        tmp_path, ["https://mirror.example.org/r.json"]
    )
    client.get.return_value = _mock_response(manifest)
    repo = SourceRepoEntry(url="https://texts.example.org/r.json")
    result = cache.refresh_manifest(repo)
    assert result is not None
    assert result["repo_id"] == "texts.example.org"
    assert client.get.call_args.args[0] == "https://mirror.example.org/r.json"
    router.record.assert_called_once()
    assert router.record.call_args.kwargs["ok"] is True


def test_routed_mirrors_from_cached_manifest(tmp_path, monkeypatch):
    """路由版镜像收集：非 dict 跳过、与订阅同地址跳过、非 http 跳过。"""
    cache, _client, router = _routed_cache(tmp_path, [])
    cached = {
        "mirrors": [
            "not-a-dict",
            {"url": "https://texts.example.org/r.json", "priority": 1},
            {"url": "ftp://example.org/r.json", "priority": 2},
            {"url": "https://mirror.example.org/r.json", "priority": 3},
        ],
        "ipfs_cid": _CID,
    }
    monkeypatch.setattr(cache, "_read_validated_cache", lambda key: cached)
    repo = SourceRepoEntry(url="https://texts.example.org/r.json")
    result = cache.refresh_manifest(repo)
    assert result == cached  # 无候选 → _fetch_and_cache 回退已缓存内容
    _, kwargs = router.ordered_candidates.call_args
    assert kwargs["mirrors"] == ["https://mirror.example.org/r.json"]
    assert kwargs["ipfs_cid"] == _CID


def test_routed_all_candidates_fail(tmp_path):
    """候选全部失败 → 返回 (None, "")，record 逐个记失败。"""
    cache, client, router = _routed_cache(
        tmp_path,
        ["https://a.example.org/r.json", "https://b.example.org/r.json"],
    )
    client.get.return_value = _mock_response(None, status_code=500)
    repo = SourceRepoEntry(url="https://texts.example.org/r.json")
    assert cache.refresh_manifest(repo) is None
    assert client.get.call_count == 2
    assert router.record.call_count == 2
    assert all(call.kwargs["ok"] is False for call in router.record.call_args_list)


def test_routed_ipfs_cid_from_repo_when_no_cache(tmp_path):
    """无缓存时路由 CID 取订阅携带的注册表 CID。"""
    cache, _client, router = _routed_cache(tmp_path, [])
    repo = SourceRepoEntry(url="https://texts.example.org/r.json", ipfs_cid=_CID)
    assert cache.refresh_manifest(repo) is None
    _, kwargs = router.ordered_candidates.call_args
    assert kwargs["ipfs_cid"] == _CID
    assert kwargs["mirrors"] is None


def test_routed_ipfs_cid_none_when_no_cid_anywhere(tmp_path):
    """缓存与订阅均无 CID → 路由收到的 ipfs_cid 为 None。"""
    cache, _client, router = _routed_cache(tmp_path, [])
    repo = SourceRepoEntry(url="https://texts.example.org/r.json")
    assert cache.refresh_manifest(repo) is None
    _, kwargs = router.ordered_candidates.call_args
    assert kwargs["ipfs_cid"] is None


# ---------------------------------------------------------------------------
# E: _fetch_manifest 解析态
# ---------------------------------------------------------------------------


def test_fetch_manifest_304_without_cache_key_returns_none(tmp_path):
    """304 且无 cache_key → 不 touch、直接返 (None, "")。"""
    client = MagicMock(spec=httpx.Client)
    client.get.return_value = _mock_response(None, status_code=304)
    cache = RepoManifestCache(tmp_path / "cache", client, None)
    data, etag = cache._fetch_manifest("https://texts.example.org/r.json")
    assert data is None
    assert etag == ""


def test_fetch_manifest_parse_error_returns_none(tmp_path):
    """响应 JSON 解析抛 ValueError → (None, "")，不向上传播。"""
    resp = MagicMock(spec=httpx.Response)
    resp.status_code = 200
    resp.headers = {}
    resp.raise_for_status = MagicMock()
    resp.json.side_effect = ValueError("bad json")
    resp.content = b"{invalid json"  # ADR-661: 生产改读 content
    client = MagicMock(spec=httpx.Client)
    client.get.return_value = resp
    cache = RepoManifestCache(tmp_path / "cache", client, None)
    data, etag = cache._fetch_manifest("https://texts.example.org/r.json")
    assert data is None
    assert etag == ""


def test_fetch_manifest_non_dict_json_returns_none(tmp_path):
    """JSON 合法但不是 dict（如列表）→ (None, "")。"""
    resp = MagicMock(spec=httpx.Response)
    resp.status_code = 200
    resp.headers = {}
    resp.raise_for_status = MagicMock()
    resp.json.return_value = [1, 2, 3]
    resp.content = b"[1, 2, 3]"  # ADR-661: 生产改读 content
    client = MagicMock(spec=httpx.Client)
    client.get.return_value = resp
    cache = RepoManifestCache(tmp_path / "cache", client, None)
    data, etag = cache._fetch_manifest("https://texts.example.org/r.json")
    assert data is None
    assert etag == ""


# ---------------------------------------------------------------------------
# F: 本地 manifest
# ---------------------------------------------------------------------------


def test_fetch_local_manifest_missing_file_returns_none(tmp_path):
    assert (
        RepoManifestCache._fetch_local_manifest("file:///adr589-no-such-dir/r.json")
        is None
    )


def test_fetch_local_manifest_invalid_json_returns_none(tmp_path):
    bad_path = tmp_path / "bad.json"
    bad_path.write_text("{not json", encoding="utf-8")
    assert RepoManifestCache._fetch_local_manifest(bad_path.as_uri()) is None


def test_fetch_local_manifest_non_dict_returns_none(tmp_path):
    list_path = tmp_path / "list.json"
    list_path.write_text("[1, 2, 3]", encoding="utf-8")
    assert RepoManifestCache._fetch_local_manifest(list_path.as_uri()) is None


def test_resolve_builtin_paths_relative_base_dir():
    """相对 base_dir 的 __BUILTIN_DIR__ 替换后补前导 /。"""
    data = {"path": "__BUILTIN_DIR__/texts/a.txt"}
    result = RepoManifestCache._resolve_builtin_paths(data, Path("rel/dir"))
    assert result["path"] == "/rel/dir/texts/a.txt"


def test_resolve_builtin_paths_absolute_base_dir_unchanged():
    """绝对 base_dir 的替换不补斜杠。"""
    data = {"path": "__BUILTIN_DIR__/texts/a.txt"}
    result = RepoManifestCache._resolve_builtin_paths(data, Path("/abs/dir"))
    assert result["path"] == "/abs/dir/texts/a.txt"


def test_resolve_builtin_paths_without_placeholder_returns_copy():
    """无占位符 → 返回等值深拷贝（原 dict 不动）。"""
    data = {"path": "/plain/a.txt"}
    result = RepoManifestCache._resolve_builtin_paths(data, Path("/abs/dir"))
    assert result == data
    assert result is not data


# ---------------------------------------------------------------------------
# G: 后台刷新闭包（stale-while-revalidate）
# ---------------------------------------------------------------------------


def test_background_refresh_success_replaces_cache(tmp_path):
    """stale 命中 + 同步 executor：先服务旧缓存，后台刷新成功替换磁盘缓存。"""
    old = _valid_manifest()
    old["repo_id"] = "stale-org"
    new = _valid_manifest()
    new["repo_id"] = "fresh-org"
    cache_dir = _write_stale_cache(tmp_path, old)
    client = MagicMock(spec=httpx.Client)
    client.get.return_value = _mock_response(new)
    executor = _SyncExecutor()
    cache = RepoManifestCache(cache_dir, client, executor)
    repo = SourceRepoEntry(url="https://stale.org/r.json", refresh_ttl_seconds=60)
    result = cache.get_manifest(repo)
    assert result is not None
    assert result["repo_id"] == "stale-org"
    assert len(executor.tasks) == 1
    assert _cached_repo_id(cache_dir, repo.url) == "fresh-org"


def test_background_refresh_rejected_keeps_old_cache(tmp_path):
    """后台刷新拉到非法 manifest → 拒绝替换，旧缓存原样保留。"""
    old = _valid_manifest()
    old["repo_id"] = "stale-org"
    cache_dir = _write_stale_cache(tmp_path, old)
    client = MagicMock(spec=httpx.Client)
    client.get.return_value = _mock_response({"protocol": "nope"})
    executor = _SyncExecutor()
    cache = RepoManifestCache(cache_dir, client, executor)
    repo = SourceRepoEntry(url="https://stale.org/r.json", refresh_ttl_seconds=60)
    result = cache.get_manifest(repo)
    assert result is not None
    assert result["repo_id"] == "stale-org"
    assert len(executor.tasks) == 1
    assert _cached_repo_id(cache_dir, repo.url) == "stale-org"


def test_background_refresh_network_failure_keeps_old_cache(tmp_path):
    """后台刷新网络全失败 → 记失败日志，旧缓存原样保留并继续服务。"""
    old = _valid_manifest()
    old["repo_id"] = "stale-org"
    cache_dir = _write_stale_cache(tmp_path, old)
    client = MagicMock(spec=httpx.Client)
    client.get.side_effect = httpx.ConnectError("offline")
    executor = _SyncExecutor()
    cache = RepoManifestCache(cache_dir, client, executor)
    repo = SourceRepoEntry(url="https://stale.org/r.json", refresh_ttl_seconds=60)
    result = cache.get_manifest(repo)
    assert result is not None
    assert result["repo_id"] == "stale-org"
    assert len(executor.tasks) == 1
    assert _cached_repo_id(cache_dir, repo.url) == "stale-org"


def test_background_refresh_lock_contention_skips_second(tmp_path):
    """刷新任务未执行完时第二次 stale 命中不再重复提交（锁被占）。"""
    old = _valid_manifest()
    old["repo_id"] = "stale-org"
    new = _valid_manifest()
    new["repo_id"] = "fresh-org"
    cache_dir = _write_stale_cache(tmp_path, old)
    client = MagicMock(spec=httpx.Client)
    client.get.return_value = _mock_response(new)
    executor = _CaptureExecutor()
    cache = RepoManifestCache(cache_dir, client, executor)
    repo = SourceRepoEntry(url="https://stale.org/r.json", refresh_ttl_seconds=60)

    first = cache.get_manifest(repo)
    assert first is not None and first["repo_id"] == "stale-org"
    assert len(executor.tasks) == 1

    second = cache.get_manifest(repo)
    assert second is not None and second["repo_id"] == "stale-org"
    assert len(executor.tasks) == 1  # 锁被占，不重复提交
    assert client.get.call_count == 0  # 刷新尚未执行

    executor.tasks[0]()  # 手动放行刷新（finally 释放锁）
    assert client.get.call_count == 1
    assert _cached_repo_id(cache_dir, repo.url) == "fresh-org"

    third = cache.get_manifest(repo)
    assert third is not None and third["repo_id"] == "fresh-org"
    assert client.get.call_count == 1  # 已是 fresh 命中，不再发网


def test_submit_refresh_without_executor_is_noop(tmp_path):
    """async_executor=None 时 _submit_refresh 静默返回。"""
    cache = RepoManifestCache(tmp_path / "cache", MagicMock(spec=httpx.Client), None)
    cache._submit_refresh(lambda: None, "k")  # 不抛错、不执行


def test_acquire_refresh_lock_without_executor_returns_none(tmp_path):
    """async_executor=None 时拿不到刷新锁。"""
    cache = RepoManifestCache(tmp_path / "cache", MagicMock(spec=httpx.Client), None)
    assert cache._acquire_refresh_lock("any-key") is None


# ---------------------------------------------------------------------------
# H: 缓存读写磁盘兜底
# ---------------------------------------------------------------------------


def test_read_cache_corrupt_json_returns_none(tmp_path):
    """缓存文件 JSON 损坏 → 视为无缓存，走网络拉取。"""
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    key = repo_cache_key("https://corrupt.org/r.json")
    (cache_dir / f"{key}.json").write_text("{broken json", encoding="utf-8")
    client = MagicMock(spec=httpx.Client)
    client.get.return_value = _mock_response(_valid_manifest())
    cache = RepoManifestCache(cache_dir, client, None)
    repo = SourceRepoEntry(url="https://corrupt.org/r.json")
    result = cache.get_manifest(repo)
    assert result is not None
    assert result["repo_id"] == "texts.example.org"


def test_read_cache_non_dict_json_returns_none(tmp_path):
    """缓存文件 JSON 合法但不是 dict → 视为无缓存。"""
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    key = repo_cache_key("https://listcache.org/r.json")
    (cache_dir / f"{key}.json").write_text("[1, 2]", encoding="utf-8")
    client = MagicMock(spec=httpx.Client)
    client.get.return_value = _mock_response(_valid_manifest())
    cache = RepoManifestCache(cache_dir, client, None)
    repo = SourceRepoEntry(url="https://listcache.org/r.json")
    result = cache.get_manifest(repo)
    assert result is not None
    assert result["repo_id"] == "texts.example.org"


def test_write_cache_oserror_swallowed(tmp_path):
    """缓存目标路径被目录占位 → 落盘 OSError 被吞掉，仍服务新内容。"""
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    key = repo_cache_key("https://wfail.org/r.json")
    (cache_dir / f"{key}.json").mkdir()  # 目录占位：replace 落盘必报 OSError
    client = MagicMock(spec=httpx.Client)
    client.get.return_value = _mock_response(_valid_manifest())
    cache = RepoManifestCache(cache_dir, client, None)
    repo = SourceRepoEntry(url="https://wfail.org/r.json")
    result = cache.refresh_manifest(repo)
    assert result is not None
    assert result["repo_id"] == "texts.example.org"
    assert (cache_dir / f"{key}.json").is_dir()  # 仍是目录，未被覆盖


def test_touch_cache_missing_file_is_noop(tmp_path):
    """touch 不存在的缓存文件 → 静默跳过，不抛错。"""
    cache = RepoManifestCache(tmp_path / "cache", MagicMock(spec=httpx.Client), None)
    cache._touch_cache("no-such-key")


def test_touch_cache_oserror_swallowed(tmp_path, monkeypatch):
    """utime 抛 OSError → _touch_cache 吞掉，不向上传播。"""
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    key = repo_cache_key("https://touch.org/r.json")
    (cache_dir / f"{key}.json").write_text("{}", encoding="utf-8")
    cache = RepoManifestCache(cache_dir, MagicMock(spec=httpx.Client), None)

    def _boom(*args, **kwargs):
        raise OSError("utime boom")

    monkeypatch.setattr(os, "utime", _boom)
    cache._touch_cache(key)


def test_is_expired_missing_file_returns_true(tmp_path):
    """缓存文件不存在 → 视为过期。"""
    cache = RepoManifestCache(tmp_path / "cache", MagicMock(spec=httpx.Client), None)
    assert cache._is_expired("no-such-key", 3600) is True


def test_is_expired_stat_error_returns_true(tmp_path, monkeypatch):
    """stat 抛 OSError → 视为过期。"""
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    key = repo_cache_key("https://stat.org/r.json")
    (cache_dir / f"{key}.json").write_text("{}", encoding="utf-8")
    cache = RepoManifestCache(cache_dir, MagicMock(spec=httpx.Client), None)

    def _boom(self, *args, **kwargs):
        raise OSError("stat boom")

    # exists() 内部同样走 stat：须先把 exists 钉为 True，stat 的 OSError
    # 才落在 _is_expired 的 except 分支（490-491），而非缺失分支（488）。
    monkeypatch.setattr(Path, "exists", lambda self: True)
    monkeypatch.setattr(Path, "stat", _boom)
    assert cache._is_expired(key, 3600) is True


# ---------------------------------------------------------------------------
# I: 快照参照取自缓存
# ---------------------------------------------------------------------------


def test_snapshot_reference_falls_back_to_cached_manifest(tmp_path):
    """无 last_snapshot_hash 时防回滚参照取自本槽缓存的已接受内容。"""
    m1 = _valid_manifest()
    m1.pop("trust", None)
    m1["repo_id"] = "cached-v1"
    m2 = _valid_manifest()
    m2.pop("trust", None)
    m2["repo_id"] = "rolled-back"
    m2["snapshot_hash"] = "sha256:" + "0" * 64
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    key = repo_cache_key("https://snap2.org/r.json")
    (cache_dir / f"{key}.json").write_text(
        json.dumps(m1, ensure_ascii=False), encoding="utf-8"
    )
    client = MagicMock(spec=httpx.Client)
    client.get.return_value = _mock_response(m2)
    cache = RepoManifestCache(cache_dir, client, None)
    repo = SourceRepoEntry(url="https://snap2.org/r.json")
    assert repo.last_snapshot_hash == ""
    result = cache.refresh_manifest(repo)
    assert result is not None
    assert result["repo_id"] == "cached-v1"  # 回滚拒绝，服务旧缓存
    assert repo.last_snapshot_hash == ""  # 拒绝接受，不推进链参照


# ---------------------------------------------------------------------------
# J: revocations 应用
# ---------------------------------------------------------------------------


def test_apply_revocations_without_runtime_config_is_noop(tmp_path):
    """无 RuntimeConfig 时 _apply_revocations 静默返回。"""
    cache = RepoManifestCache(tmp_path / "cache", MagicMock(spec=httpx.Client), None)
    cache._apply_revocations({"revocations": [{"content_hash": "sha256:x"}]})


def test_apply_revocations_skips_invalid_entries(tmp_path):
    """revocations 含非 dict / 空 hash / 非字符串 hash → 只应用合法条目。"""
    config, _repo = _config_with_repo(tmp_path, url="https://rev2.org/r.json")
    cache = RepoManifestCache(
        tmp_path / "cache", MagicMock(spec=httpx.Client), None, runtime_config=config
    )
    cache._apply_revocations(
        {
            "revocations": [
                {"content_hash": "sha256:good"},
                "not-a-dict",
                {"content_hash": ""},
                {"content_hash": 123},
                {"other": True},
            ]
        }
    )
    assert config.blocked_content_hashes == ["sha256:good"]


def test_manifest_revokes_pubkey_empty_pubkey_returns_false():
    """pubkey 为空 → 不判定撤销。"""
    assert (
        RepoManifestCache._manifest_revokes_pubkey(
            {"revocations": [{"pubkey": "ed25519:x"}]}, ""
        )
        is False
    )


def test_manifest_revokes_pubkey_non_dict_entries_skipped():
    """revocations 含非 dict 条目 → 跳过，不误判。"""
    assert (
        RepoManifestCache._manifest_revokes_pubkey(
            {"revocations": ["not-a-dict", {"pubkey": "ed25519:x"}]},
            "ed25519:x",
        )
        is True
    )
    assert (
        RepoManifestCache._manifest_revokes_pubkey(
            {"revocations": ["not-a-dict"]}, "ed25519:x"
        )
        is False
    )


# ---------------------------------------------------------------------------
# K: clear_cache
# ---------------------------------------------------------------------------


def test_clear_cache_all_when_dir_missing_is_noop(tmp_path, caplog):
    """clear_cache() 时缓存目录已不存在 → 静默跳过，不记失败警告。"""
    cache = RepoManifestCache(tmp_path / "cache", MagicMock(spec=httpx.Client), None)
    shutil.rmtree(tmp_path / "cache")
    with caplog.at_level("WARNING"):
        cache.clear_cache()
    assert "清除缓存失败" not in caplog.text


def test_clear_cache_missing_file_is_noop(tmp_path, caplog):
    """清不存在的缓存文件 → 跳过 unlink，不记失败警告。"""
    cache = RepoManifestCache(tmp_path / "cache", MagicMock(spec=httpx.Client), None)
    with caplog.at_level("WARNING"):
        cache.clear_cache("https://ghost.org/r.json")
    assert "清除缓存失败" not in caplog.text


def test_clear_cache_unlink_error_swallowed(tmp_path, monkeypatch, caplog):
    """unlink 抛 OSError → clear_cache 吞掉并记警告，文件仍在。"""
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    key = repo_cache_key("https://del.org/r.json")
    path = cache_dir / f"{key}.json"
    path.write_text("{}", encoding="utf-8")
    cache = RepoManifestCache(cache_dir, MagicMock(spec=httpx.Client), None)

    def _boom(self, missing_ok=False):
        raise OSError("unlink boom")

    monkeypatch.setattr(Path, "unlink", _boom)
    with caplog.at_level("WARNING"):
        cache.clear_cache("https://del.org/r.json")
    assert "清除缓存失败" in caplog.text  # 正向锁定：警告确能进 caplog
    assert path.exists()


# ---------------------------------------------------------------------------
# L: 验签异常
# ---------------------------------------------------------------------------


def test_verify_trust_signature_exception_sets_failed(tmp_path, monkeypatch):
    """验签本身抛异常 → 记警告、判定 failed，不向上传播。"""
    priv = Ed25519PrivateKey.generate()
    manifest = _sign_manifest(_valid_manifest(), priv)
    config, repo = _config_with_repo(tmp_path)
    cache = RepoManifestCache(
        tmp_path / "cache",
        MagicMock(spec=httpx.Client),
        None,
        runtime_config=config,
    )

    def _boom(*args, **kwargs):
        raise RuntimeError("ed25519 boom")

    monkeypatch.setattr(cache, "_verify_ed25519_signature", _boom)
    assert cache._verify_trust(manifest, repo) == "failed"
    assert repo.trust_state == "failed"


def test_verify_trust_without_runtime_config_is_unverified(tmp_path):
    """无 RuntimeConfig 时 _verify_trust 直接返 unverified（不验签）。"""
    priv = Ed25519PrivateKey.generate()
    manifest = _sign_manifest(_valid_manifest(), priv)
    cache = RepoManifestCache(tmp_path / "cache", MagicMock(spec=httpx.Client), None)
    repo = SourceRepoEntry(url="https://notrust.org/r.json")
    assert cache._verify_trust(manifest, repo) == "unverified"
