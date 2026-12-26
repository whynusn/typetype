"""ADR-586: ott_cached_fetcher.py 剩余单点盲区目标测试收口。

缺口来源：ADR-585 轮全量覆盖报告（ott_cached_fetcher.py 67%，272 句 /
82 缺失）。既有 tests/test_ott_text_provider_cache.py 只覆盖基础缓存决策树
（命中 / 过期同步刷新 / 镜像 failover / force 成功 / 声明超限 JSON 面）；
本文件补齐 force 失败、文本面缓存决策、后台刷新锁、智能选路、超限与
解析失败、file:// 本地读取、clear_cache / write_cache / is_cache_expired
磁盘兜底等剩余分支。生产代码零改动。
"""

from __future__ import annotations

import json
import os
import shutil
import time
from pathlib import Path
from unittest.mock import MagicMock

import httpx
import pytest

from src.backend.config.runtime_config import OttConfig
from src.backend.integration.ott_cached_fetcher import OttCachedFetcher
from src.backend.ott_sdk.normalize import ipfs_gateway_urls

CID_V1 = "bafybeigdyrzt5sfp7udm7hu76uh7y26nf3efuylqabf3oclgtqy55fbzdi"
RAW_TXT_URL = "https://raw.githubusercontent.com/owner/repo/main/text.txt"
JSDELIVR_TXT_URL = "https://cdn.jsdelivr.net/gh/owner/repo@main/text.txt"


class _FakeResponse:
    """按表分发的假响应：data 为 dict → JSON 面；text 为 str → 文本面。"""

    def __init__(
        self,
        data: dict | None = None,
        text: str | None = None,
        headers: dict | None = None,
    ) -> None:
        self._data = data
        self.status_code = 200
        self.headers = headers or {}
        if text is not None:
            self.content = text.encode("utf-8")
            self.text = text
        else:
            body = json.dumps(data) if data is not None else b""
            self.content = body if isinstance(body, bytes) else body.encode("utf-8")
            self.text = self.content.decode("utf-8")

    def raise_for_status(self) -> None:
        return None

    def json(self):
        return self._data


class _FakeHttp:
    """按 URL 分发表：值 None = 该地址失败（ConnectError），其余为响应。"""

    def __init__(self, table: dict[str, dict | str | None]) -> None:
        self.table = table
        self.requested: list[str] = []

    def get(self, url: str, **kwargs):
        self.requested.append(url)
        if url not in self.table or self.table[url] is None:
            raise httpx.ConnectError(f"offline: {url}")
        value = self.table[url]
        if isinstance(value, str):
            return _FakeResponse(text=value)
        return _FakeResponse(data=value)


class _SyncExecutor:
    """同步执行后台刷新任务。"""

    def submit(self, fn) -> None:
        fn()


def _make_fetcher(
    tmp_path: Path,
    client=None,
    executor=None,
    router=None,
    ttl: int = 3600,
) -> OttCachedFetcher:
    return OttCachedFetcher(
        OttConfig(cache_ttl_seconds=ttl),
        tmp_path / "cache",
        client if client is not None else MagicMock(spec=httpx.Client),
        executor,
        router=router,
    )


def _mock_response(
    json_data=None,
    text: str | None = None,
    headers: dict | None = None,
    content: bytes | None = None,
    json_error: Exception | None = None,
):
    response = MagicMock(spec=httpx.Response)
    response.status_code = 200
    response.headers = headers if headers is not None else {}
    if content is not None:
        response.content = content
    elif text is not None:
        response.content = text.encode("utf-8")
    elif json_data is not None:
        response.content = json.dumps(json_data).encode("utf-8")
    else:
        response.content = b""
    response.text = text if text is not None else ""
    response.raise_for_status = MagicMock()
    if json_error is not None:
        response.json.side_effect = json_error
    else:
        response.json.return_value = json_data
    return response


def _age_cache_file(cache_dir: Path, cache_key: str, seconds_old: float) -> None:
    path = cache_dir / f"{cache_key}.json"
    if path.exists():
        old_time = time.time() - seconds_old
        os.utime(path, (old_time, old_time))


# ----------------------------------------------------------------------
# A. fetch_json_with_cache：force 失败不读旧缓存
# ----------------------------------------------------------------------


def test_force_json_failure_returns_none_without_cache(tmp_path):
    client = MagicMock(spec=httpx.Client)
    client.get.side_effect = httpx.ConnectError("offline")
    fetcher = _make_fetcher(tmp_path, client=client)

    assert (
        fetcher.fetch_json_with_cache("k", "https://example.com/a.json", force=True)
        is None
    )
    assert not (tmp_path / "cache" / "k.json").exists()


def test_force_json_failure_ignores_fresh_cache(tmp_path):
    client = MagicMock(spec=httpx.Client)
    client.get.return_value = _mock_response({"content": "旧缓存"})
    fetcher = _make_fetcher(tmp_path, client=client)
    assert (
        fetcher.fetch_json_with_cache("k", "https://example.com/a.json")["content"]
        == "旧缓存"
    )

    client.get.side_effect = httpx.ConnectError("offline")
    assert (
        fetcher.fetch_json_with_cache("k", "https://example.com/a.json", force=True)
        is None
    )
    # 失败不读旧缓存：返回 None，且磁盘上的旧缓存原样保留（未被覆盖）。
    assert fetcher.read_cache("k") == {"content": "旧缓存"}


# ----------------------------------------------------------------------
# B. fetch_text_with_cache：force 成功写回 / 失败不读旧缓存
# ----------------------------------------------------------------------


def test_force_text_success_writes_cache(tmp_path):
    client = MagicMock(spec=httpx.Client)
    client.get.return_value = _mock_response(text="新文本")
    fetcher = _make_fetcher(tmp_path, client=client)

    assert (
        fetcher.fetch_text_with_cache("tk", "https://example.com/a.txt", force=True)
        == "新文本"
    )
    assert fetcher.read_cache("tk") == {"content": "新文本"}


def test_force_text_failure_returns_none_without_cache(tmp_path):
    client = MagicMock(spec=httpx.Client)
    client.get.side_effect = httpx.ConnectError("offline")
    fetcher = _make_fetcher(tmp_path, client=client)

    assert (
        fetcher.fetch_text_with_cache("tk", "https://example.com/a.txt", force=True)
        is None
    )
    assert not (tmp_path / "cache" / "tk.json").exists()


def test_force_text_failure_ignores_fresh_cache(tmp_path):
    client = MagicMock(spec=httpx.Client)
    client.get.return_value = _mock_response(text="旧文本")
    fetcher = _make_fetcher(tmp_path, client=client)
    assert fetcher.fetch_text_with_cache("tk", "https://example.com/a.txt") == "旧文本"

    client.get.side_effect = httpx.ConnectError("offline")
    assert (
        fetcher.fetch_text_with_cache("tk", "https://example.com/a.txt", force=True)
        is None
    )
    assert fetcher.read_cache("tk") == {"content": "旧文本"}


# ----------------------------------------------------------------------
# C. fetch_text_with_cache：新鲜缓存命中不碰网络
# ----------------------------------------------------------------------


def test_text_cache_hit_fresh_returns_cached_without_network(tmp_path):
    client = MagicMock(spec=httpx.Client)
    client.get.return_value = _mock_response(text="缓存文本")
    fetcher = _make_fetcher(tmp_path, client=client)
    assert (
        fetcher.fetch_text_with_cache("tk", "https://example.com/a.txt") == "缓存文本"
    )

    client.get.reset_mock()
    assert (
        fetcher.fetch_text_with_cache("tk", "https://example.com/a.txt") == "缓存文本"
    )
    client.get.assert_not_called()


# ----------------------------------------------------------------------
# D. fetch_text_with_cache：过期返回旧文并后台刷新
# ----------------------------------------------------------------------


def test_text_cache_expired_returns_stale_and_refreshes(tmp_path):
    client = MagicMock(spec=httpx.Client)
    client.get.side_effect = [
        _mock_response(text="旧文本"),
        _mock_response(text="新文本"),
    ]
    fetcher = _make_fetcher(tmp_path, client=client, executor=_SyncExecutor(), ttl=60)
    assert fetcher.fetch_text_with_cache("tk", "https://example.com/a.txt") == "旧文本"
    _age_cache_file(tmp_path / "cache", "tk", seconds_old=120)

    assert fetcher.fetch_text_with_cache("tk", "https://example.com/a.txt") == "旧文本"
    assert client.get.call_count == 2
    assert fetcher.read_cache("tk") == {"content": "新文本"}


def test_text_cache_expired_refresh_failure_keeps_stale(tmp_path):
    client = MagicMock(spec=httpx.Client)
    client.get.side_effect = [
        _mock_response(text="旧文本"),
        httpx.ConnectError("offline"),
    ]
    fetcher = _make_fetcher(tmp_path, client=client, executor=_SyncExecutor(), ttl=60)
    assert fetcher.fetch_text_with_cache("tk", "https://example.com/a.txt") == "旧文本"
    _age_cache_file(tmp_path / "cache", "tk", seconds_old=120)

    assert fetcher.fetch_text_with_cache("tk", "https://example.com/a.txt") == "旧文本"
    assert fetcher.read_cache("tk") == {"content": "旧文本"}


# ----------------------------------------------------------------------
# E. fetch_text_with_cache：缓存 content 非 str 时走网络拉取
# ----------------------------------------------------------------------


@pytest.mark.parametrize("bad_content", [123, None, ["x"], {"nested": True}])
def test_text_cache_non_string_content_falls_through_to_network(tmp_path, bad_content):
    client = MagicMock(spec=httpx.Client)
    client.get.return_value = _mock_response(text="网络文本")
    fetcher = _make_fetcher(tmp_path, client=client)
    fetcher.write_cache("tk", {"content": bad_content})

    assert (
        fetcher.fetch_text_with_cache("tk", "https://example.com/a.txt") == "网络文本"
    )
    assert client.get.call_count == 1
    assert fetcher.read_cache("tk") == {"content": "网络文本"}


# ----------------------------------------------------------------------
# F. fetch_text_with_cache：miss 且网络失败返回 None
# ----------------------------------------------------------------------


def test_text_cache_miss_network_failure_returns_none(tmp_path):
    client = MagicMock(spec=httpx.Client)
    client.get.side_effect = httpx.ConnectError("offline")
    fetcher = _make_fetcher(tmp_path, client=client)

    assert fetcher.fetch_text_with_cache("tk", "https://example.com/a.txt") is None


# ----------------------------------------------------------------------
# G/H. 过期缓存 + 无后台执行器：返回旧值，不刷新、不碰网络
# ----------------------------------------------------------------------


def test_json_cache_expired_without_executor_returns_stale(tmp_path):
    client = MagicMock(spec=httpx.Client)
    client.get.return_value = _mock_response({"content": "旧内容"})
    fetcher = _make_fetcher(tmp_path, client=client, executor=None, ttl=60)
    assert (
        fetcher.fetch_json_with_cache("k", "https://example.com/a.json")["content"]
        == "旧内容"
    )
    _age_cache_file(tmp_path / "cache", "k", seconds_old=120)

    assert (
        fetcher.fetch_json_with_cache("k", "https://example.com/a.json")["content"]
        == "旧内容"
    )
    assert client.get.call_count == 1


def test_text_cache_expired_without_executor_returns_stale(tmp_path):
    client = MagicMock(spec=httpx.Client)
    client.get.return_value = _mock_response(text="旧文本")
    fetcher = _make_fetcher(tmp_path, client=client, executor=None, ttl=60)
    assert fetcher.fetch_text_with_cache("tk", "https://example.com/a.txt") == "旧文本"
    _age_cache_file(tmp_path / "cache", "tk", seconds_old=120)

    assert fetcher.fetch_text_with_cache("tk", "https://example.com/a.txt") == "旧文本"
    assert client.get.call_count == 1


# ----------------------------------------------------------------------
# I. _submit_refresh：无执行器时不执行回调
# ----------------------------------------------------------------------


def test_submit_refresh_without_executor_does_not_run(tmp_path):
    fetcher = _make_fetcher(tmp_path, executor=None)
    called: list[bool] = []
    fetcher._submit_refresh(lambda: called.append(True), "k")
    assert called == []


def test_submit_refresh_with_executor_runs(tmp_path):
    fetcher = _make_fetcher(tmp_path, executor=_SyncExecutor())
    called: list[bool] = []
    fetcher._submit_refresh(lambda: called.append(True), "k")
    assert called == [True]


# ----------------------------------------------------------------------
# J. 刷新锁：竞争时第二把拿不到，释放后可再拿
# ----------------------------------------------------------------------


def test_refresh_lock_contention_and_release(tmp_path):
    fetcher = _make_fetcher(tmp_path, executor=_SyncExecutor())

    lock1 = fetcher._acquire_refresh_lock("k")
    assert lock1 is not None
    # 同 key 第二把锁：字典里已有锁且正被持有，拿不到。
    assert fetcher._acquire_refresh_lock("k") is None
    # 不同 key 不受影响。
    lock_other = fetcher._acquire_refresh_lock("other")
    assert lock_other is not None

    fetcher._release_refresh_lock("k", lock1)
    fetcher._release_refresh_lock("other", lock_other)
    # 释放后字典已清，可重新拿到。
    lock2 = fetcher._acquire_refresh_lock("k")
    assert lock2 is not None
    fetcher._release_refresh_lock("k", lock2)


def test_acquire_refresh_lock_without_executor_returns_none(tmp_path):
    fetcher = _make_fetcher(tmp_path, executor=None)
    assert fetcher._acquire_refresh_lock("k") is None


# ----------------------------------------------------------------------
# K. _fetch_json：智能选路成功 / 全失败
# ----------------------------------------------------------------------


def test_fetch_json_router_second_candidate_wins(tmp_path):
    router = MagicMock()
    router.ordered_candidates.return_value = [
        "https://a.example.com/x.json",
        "https://b.example.com/x.json",
    ]
    client = MagicMock(spec=httpx.Client)
    client.get.side_effect = [
        httpx.ConnectError("offline"),
        _mock_response({"ok": True}),
    ]
    fetcher = _make_fetcher(tmp_path, client=client, router=router)

    assert fetcher._fetch_json("https://primary.example.com/x.json") == {"ok": True}
    assert client.get.call_count == 2
    assert router.record.call_count == 2
    assert router.record.call_args_list[0].kwargs["ok"] is False
    assert router.record.call_args_list[1].kwargs["ok"] is True


def test_fetch_json_router_all_fail_returns_none(tmp_path):
    router = MagicMock()
    router.ordered_candidates.return_value = [
        "https://a.example.com/x.json",
        "https://b.example.com/x.json",
    ]
    client = MagicMock(spec=httpx.Client)
    client.get.side_effect = httpx.ConnectError("offline")
    fetcher = _make_fetcher(tmp_path, client=client, router=router)

    assert fetcher._fetch_json("https://primary.example.com/x.json") is None
    assert router.record.call_count == 2
    assert all(call.kwargs["ok"] is False for call in router.record.call_args_list)


# ----------------------------------------------------------------------
# L. _fetch_json_once：声明非法 / 体超限 / 解析失败 / 非 dict
# ----------------------------------------------------------------------


def test_fetch_json_once_invalid_content_length_header_still_parses(tmp_path):
    client = MagicMock(spec=httpx.Client)
    client.get.return_value = _mock_response(
        {"a": 1}, headers={"content-length": "not-a-number"}
    )
    fetcher = _make_fetcher(tmp_path, client=client)

    assert fetcher._fetch_json_once("https://example.com/a.json", max_bytes=100) == {
        "a": 1
    }


def test_fetch_json_once_body_over_limit_returns_none(tmp_path):
    client = MagicMock(spec=httpx.Client)
    resp = _mock_response({"a": "x" * 200}, content=b'{"a": "' + b"x" * 200 + b'"}')
    client.get.return_value = resp
    fetcher = _make_fetcher(tmp_path, client=client)

    assert fetcher._fetch_json_once("https://example.com/a.json", max_bytes=100) is None
    resp.json.assert_not_called()


def test_fetch_json_once_json_parse_error_returns_none(tmp_path):
    client = MagicMock(spec=httpx.Client)
    client.get.return_value = _mock_response(json_error=ValueError("bad json"))
    fetcher = _make_fetcher(tmp_path, client=client)

    assert fetcher._fetch_json_once("https://example.com/a.json") is None


def test_fetch_json_once_non_dict_json_returns_none(tmp_path):
    client = MagicMock(spec=httpx.Client)
    client.get.return_value = _mock_response([1, 2])
    fetcher = _make_fetcher(tmp_path, client=client)

    assert fetcher._fetch_json_once("https://example.com/a.json") is None


# ----------------------------------------------------------------------
# M. _fetch_text：file:// 本地读取 / 截断 / 缺失
# ----------------------------------------------------------------------


def test_fetch_text_from_local_file(tmp_path):
    local = tmp_path / "text.txt"
    local.write_text("本地文本", encoding="utf-8")
    fetcher = _make_fetcher(tmp_path)

    assert fetcher.fetch_text_with_cache("tk", local.as_uri()) == "本地文本"
    assert fetcher.read_cache("tk") == {"content": "本地文本"}


def test_fetch_text_from_local_file_truncates(tmp_path):
    local = tmp_path / "text.txt"
    local.write_text("0123456789", encoding="utf-8")
    fetcher = _make_fetcher(tmp_path)

    assert fetcher._fetch_text(local.as_uri(), max_bytes=4) == "0123"


def test_fetch_text_from_missing_local_file_returns_none(tmp_path):
    missing = tmp_path / "nope.txt"
    fetcher = _make_fetcher(tmp_path)

    assert fetcher._fetch_text(missing.as_uri()) is None
    assert fetcher.fetch_text_with_cache("tk", missing.as_uri()) is None


def test_fetch_json_from_local_file(tmp_path):
    local = tmp_path / "data.json"
    local.write_text('{"content": "本地 JSON"}', encoding="utf-8")
    fetcher = _make_fetcher(tmp_path)

    assert fetcher.fetch_json_with_cache("jk", local.as_uri()) == {
        "content": "本地 JSON"
    }
    assert fetcher.read_cache("jk") == {"content": "本地 JSON"}


def test_fetch_json_from_missing_local_file_returns_none(tmp_path):
    missing = tmp_path / "nope.json"
    fetcher = _make_fetcher(tmp_path)

    assert fetcher.fetch_json_with_cache("jk", missing.as_uri()) is None


# ----------------------------------------------------------------------
# N. _fetch_text：固定 failover（无 jsDelivr 候选 / 降级也失败）
# ----------------------------------------------------------------------


def test_fetch_text_failover_skips_jsdelivr_for_plain_url(tmp_path):
    fake = _FakeHttp(
        {
            "https://example.com/x.txt": None,
            "https://mirror.example.com/x.txt": "镜像文本",
        }
    )
    fetcher = _make_fetcher(tmp_path, client=fake)
    assert (
        fetcher.fetch_text_with_cache(
            "tk",
            "https://example.com/x.txt",
            mirror_url="https://mirror.example.com/x.txt",
        )
        == "镜像文本"
    )
    # 普通 URL 派生不出 jsDelivr 候选，直接走到下一个候选。
    assert fake.requested == [
        "https://example.com/x.txt",
        "https://mirror.example.com/x.txt",
    ]


def test_fetch_text_jsdelivr_fallback_failure_continues_to_mirror(tmp_path):
    fake = _FakeHttp(
        {
            RAW_TXT_URL: None,
            JSDELIVR_TXT_URL: None,
            "https://mirror.example.com/text.txt": "镜像文本",
        }
    )
    fetcher = _make_fetcher(tmp_path, client=fake)
    assert (
        fetcher.fetch_text_with_cache(
            "tk",
            RAW_TXT_URL,
            mirror_url="https://mirror.example.com/text.txt",
        )
        == "镜像文本"
    )
    assert fake.requested == [
        RAW_TXT_URL,
        JSDELIVR_TXT_URL,
        "https://mirror.example.com/text.txt",
    ]


# ----------------------------------------------------------------------
# O. _fetch_text：IPFS 网关降级
# ----------------------------------------------------------------------


def test_fetch_text_falls_back_to_ipfs_gateway(tmp_path):
    gw1, gw2, gw3 = ipfs_gateway_urls(CID_V1, "text.txt")
    fake = _FakeHttp({RAW_TXT_URL: None, JSDELIVR_TXT_URL: None, gw1: "网关文本"})
    fetcher = _make_fetcher(tmp_path, client=fake)

    assert (
        fetcher.fetch_text_with_cache("tk", RAW_TXT_URL, ipfs_cid=CID_V1) == "网关文本"
    )
    assert fake.requested == [RAW_TXT_URL, JSDELIVR_TXT_URL, gw1]


def test_fetch_text_all_candidates_fail_returns_none(tmp_path):
    gw1, gw2, gw3 = ipfs_gateway_urls(CID_V1, "text.txt")
    fake = _FakeHttp({RAW_TXT_URL: None, JSDELIVR_TXT_URL: None})
    fetcher = _make_fetcher(tmp_path, client=fake)

    assert fetcher.fetch_text_with_cache("tk", RAW_TXT_URL, ipfs_cid=CID_V1) is None
    assert fake.requested == [RAW_TXT_URL, JSDELIVR_TXT_URL, gw1, gw2, gw3]


# ----------------------------------------------------------------------
# P. _fetch_text：智能选路成功 / 全失败
# ----------------------------------------------------------------------


def test_fetch_text_router_second_candidate_wins(tmp_path):
    router = MagicMock()
    router.ordered_candidates.return_value = [
        "https://a.example.com/x.txt",
        "https://b.example.com/x.txt",
    ]
    client = MagicMock(spec=httpx.Client)
    client.get.side_effect = [
        httpx.ConnectError("offline"),
        _mock_response(text="路由文本"),
    ]
    fetcher = _make_fetcher(tmp_path, client=client, router=router)

    assert fetcher._fetch_text("https://primary.example.com/x.txt") == "路由文本"
    assert router.record.call_count == 2
    assert router.record.call_args_list[0].kwargs["ok"] is False
    assert router.record.call_args_list[1].kwargs["ok"] is True


def test_fetch_text_router_all_fail_returns_none(tmp_path):
    router = MagicMock()
    router.ordered_candidates.return_value = [
        "https://a.example.com/x.txt",
        "https://b.example.com/x.txt",
    ]
    client = MagicMock(spec=httpx.Client)
    client.get.side_effect = httpx.ConnectError("offline")
    fetcher = _make_fetcher(tmp_path, client=client, router=router)

    assert fetcher._fetch_text("https://primary.example.com/x.txt") is None
    assert router.record.call_count == 2


# ----------------------------------------------------------------------
# Q. _fetch_text_once：声明超限 / 体超限
# ----------------------------------------------------------------------


def test_fetch_text_once_declared_over_limit_returns_none(tmp_path):
    client = MagicMock(spec=httpx.Client)
    client.get.return_value = _mock_response(
        text="小文本", headers={"content-length": "5000"}
    )
    fetcher = _make_fetcher(tmp_path, client=client)

    assert fetcher._fetch_text_once("https://example.com/a.txt", max_bytes=100) is None


def test_fetch_text_once_body_over_limit_returns_none(tmp_path):
    client = MagicMock(spec=httpx.Client)
    client.get.return_value = _mock_response(text="x" * 200)
    fetcher = _make_fetcher(tmp_path, client=client)

    assert fetcher._fetch_text_once("https://example.com/a.txt", max_bytes=100) is None


def test_fetch_text_once_invalid_content_length_header_still_reads(tmp_path):
    client = MagicMock(spec=httpx.Client)
    client.get.return_value = _mock_response(
        text="小文本", headers={"content-length": "not-a-number"}
    )
    fetcher = _make_fetcher(tmp_path, client=client)

    assert (
        fetcher._fetch_text_once("https://example.com/a.txt", max_bytes=100) == "小文本"
    )


# ----------------------------------------------------------------------
# R. _read_local_json：缺失 / 无效 JSON / 非 dict
# ----------------------------------------------------------------------


def test_read_local_json_missing_file_returns_none(tmp_path):
    assert OttCachedFetcher._read_local_json((tmp_path / "nope.json").as_uri()) is None


def test_read_local_json_invalid_json_returns_none(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("NOT JSON {{{", encoding="utf-8")
    assert OttCachedFetcher._read_local_json(bad.as_uri()) is None


def test_read_local_json_non_dict_returns_none(tmp_path):
    arr = tmp_path / "arr.json"
    arr.write_text("[1, 2]", encoding="utf-8")
    assert OttCachedFetcher._read_local_json(arr.as_uri()) is None


def test_read_local_json_valid_dict(tmp_path):
    ok = tmp_path / "ok.json"
    ok.write_text('{"content": "本地"}', encoding="utf-8")
    assert OttCachedFetcher._read_local_json(ok.as_uri()) == {"content": "本地"}


# ----------------------------------------------------------------------
# S. _read_local_text：读取 / 截断 / 非 UTF-8
# ----------------------------------------------------------------------


def test_read_local_text_ok_and_truncate(tmp_path):
    local = tmp_path / "text.txt"
    local.write_text("0123456789", encoding="utf-8")
    assert OttCachedFetcher._read_local_text(local.as_uri()) == "0123456789"
    assert OttCachedFetcher._read_local_text(local.as_uri(), max_bytes=4) == "0123"


def test_read_local_text_invalid_utf8_returns_none(tmp_path):
    bad = tmp_path / "bad.txt"
    bad.write_bytes(b"\xff\xfe\x00bad")
    assert OttCachedFetcher._read_local_text(bad.as_uri()) is None


# ----------------------------------------------------------------------
# T. clear_cache：清文件 / 目录缺失 / rmtree 失败
# ----------------------------------------------------------------------


def test_clear_cache_removes_files_but_keeps_dir(tmp_path):
    fetcher = _make_fetcher(tmp_path)
    fetcher.write_cache("a", {"x": 1})
    fetcher.write_cache("b/c", {"y": 2})
    assert (tmp_path / "cache" / "a.json").exists()

    fetcher.clear_cache()

    cache_dir = tmp_path / "cache"
    assert cache_dir.is_dir()
    assert list(cache_dir.iterdir()) == []


def test_clear_cache_missing_dir_does_not_crash(tmp_path):
    fetcher = _make_fetcher(tmp_path)
    assert not (tmp_path / "cache").exists()
    fetcher.clear_cache()  # 不抛异常
    assert not (tmp_path / "cache").exists()


def test_clear_cache_rmtree_failure_does_not_crash(tmp_path, monkeypatch):
    fetcher = _make_fetcher(tmp_path)
    fetcher.write_cache("a", {"x": 1})

    def _boom(*args, **kwargs):
        raise OSError("rmtree boom")

    monkeypatch.setattr(shutil, "rmtree", _boom)
    fetcher.clear_cache()  # 不抛异常
    assert (tmp_path / "cache" / "a.json").exists()


# ----------------------------------------------------------------------
# U. write_cache：磁盘失败静默
# ----------------------------------------------------------------------


def test_write_cache_failure_does_not_crash(tmp_path):
    blocker = tmp_path / "cache"
    blocker.write_text("我是文件，不是目录", encoding="utf-8")
    fetcher = _make_fetcher(tmp_path)
    fetcher.write_cache("k", {"content": "x"})  # 不抛异常
    assert blocker.is_file()


# ----------------------------------------------------------------------
# V. is_cache_expired：缺失 / stat 失败视为过期
# ----------------------------------------------------------------------


def test_is_cache_expired_missing_file(tmp_path):
    fetcher = _make_fetcher(tmp_path)
    assert fetcher.is_cache_expired("nope") is True


def test_is_cache_expired_stat_failure(tmp_path, monkeypatch):
    fetcher = _make_fetcher(tmp_path)
    fetcher.write_cache("k", {"content": "x"})
    monkeypatch.setattr(Path, "exists", lambda self: True)
    monkeypatch.setattr(
        Path, "stat", lambda self: (_ for _ in ()).throw(OSError("stat boom"))
    )
    assert fetcher.is_cache_expired("k") is True


# ----------------------------------------------------------------------
# W. 文本后台刷新失败后锁释放：下次过期仍可再刷新
# ----------------------------------------------------------------------


def test_text_refresh_failure_releases_lock_for_retry(tmp_path):
    client = MagicMock(spec=httpx.Client)
    client.get.side_effect = [
        _mock_response(text="旧文本"),
        httpx.ConnectError("offline"),
        _mock_response(text="新文本"),
    ]
    fetcher = _make_fetcher(tmp_path, client=client, executor=_SyncExecutor(), ttl=60)
    assert fetcher.fetch_text_with_cache("tk", "https://example.com/a.txt") == "旧文本"
    _age_cache_file(tmp_path / "cache", "tk", seconds_old=120)

    # 第一次后台刷新失败：返回旧文，缓存不变。
    assert fetcher.fetch_text_with_cache("tk", "https://example.com/a.txt") == "旧文本"
    assert fetcher.read_cache("tk") == {"content": "旧文本"}
    # 锁已释放：第二次过期读取再次触发刷新并成功写回。
    assert fetcher.fetch_text_with_cache("tk", "https://example.com/a.txt") == "旧文本"
    assert fetcher.read_cache("tk") == {"content": "新文本"}
    assert client.get.call_count == 3
