"""ADR-909：脚本缓存 ttl<=0「总是刷新」不得被未来 mtime 绕过。

PR #55 head eec026d0（ADR-908）CI 十六项十五绿，Windows
一事件失败：test_oversized_script_does_not_fall_back_to_
existing_cache 以 ttl_seconds=0 强制刷新，期望超大新脚本
被拒且不回退旧缓存，实际返回旧缓存。根因：inclusive 口径
只比 age >= ttl，假设 age 恒 >= 0；Windows 上文件 mtime
与 time.time() 时钟粒度不同，刚写入文件的 mtime 可略在
未来、age 为负，ttl=0 也判未过期，连下载都不发生——
超大/checksum 不匹配/不安全三类安全拒绝全被绕过。
"""

from __future__ import annotations

import os
import time
from pathlib import Path
from unittest.mock import MagicMock

import httpx

from src.backend.integration.ott_script_client import (
    SCRIPT_MAX_BYTES,
    ScriptCache,
    script_cache_key,
)
from src.backend.ott_sdk.cache_expiry import is_cache_expired

NOW = 1_000_000.0


def test_inclusive_ttl_zero_expires_even_with_future_mtime() -> None:
    # mtime 在未来（age 为负）：ttl=0 仍必须过期（总是刷新）。
    assert is_cache_expired(NOW + 0.01, NOW, 0, inclusive=True)
    assert is_cache_expired(NOW + 3600, NOW, 0, inclusive=True)
    assert is_cache_expired(NOW + 3600, NOW, -5, inclusive=True)


def test_clock_skew_still_not_expired_for_positive_ttl() -> None:
    # ttl>0 时时钟回拨口径不变：age 为负不过期（两种口径）。
    assert not is_cache_expired(NOW + 10, NOW, 60, inclusive=True)
    assert not is_cache_expired(NOW + 10, NOW, 60)
    # 默认口径边界不变：ttl=0、age=0 恰到期不过期。
    assert not is_cache_expired(NOW, NOW, 0)


def _write_future_cached_script(cache_dir: Path, url: str, source: str) -> None:
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_file = cache_dir / f"{script_cache_key(url)}.py"
    cache_file.write_text(source, encoding="utf-8", newline="\n")
    future = time.time() + 3600
    os.utime(cache_file, (future, future))


def _stream_response(mock_http: MagicMock, source: str) -> None:
    resp = MagicMock(spec=httpx.Response)
    resp.status_code = 200
    resp.text = source
    resp.headers = {"content-length": str(len(source.encode("utf-8")))}
    resp.raise_for_status = MagicMock()
    resp.iter_text.return_value = iter([source])
    stream_ctx = MagicMock()
    stream_ctx.__enter__.return_value = resp
    stream_ctx.__exit__.return_value = False
    mock_http.stream.return_value = stream_ctx


def test_oversized_download_not_bypassed_by_future_mtime(tmp_path) -> None:
    """Windows CI 失败的确定性复现：未来 mtime + ttl=0。"""
    url = "https://example.com/large.py"
    cache_dir = tmp_path / "scripts"
    _write_future_cached_script(cache_dir, url, "def fetch_entries():\n    return []\n")
    mock_http = MagicMock(spec=httpx.Client)
    _stream_response(mock_http, "x" * (SCRIPT_MAX_BYTES + 1))
    cache = ScriptCache(cache_dir, mock_http)

    assert cache.get_script(url, ttl_seconds=0) is None
    mock_http.stream.assert_called()


def test_checksum_refusal_not_bypassed_by_future_mtime(tmp_path) -> None:
    url = "https://example.com/checksum.py"
    cache_dir = tmp_path / "scripts"
    _write_future_cached_script(cache_dir, url, "def fetch_entries():\n    return []\n")
    mock_http = MagicMock(spec=httpx.Client)
    _stream_response(
        mock_http, "def fetch_entries():\n    return [{'content': 'new'}]\n"
    )
    cache = ScriptCache(cache_dir, mock_http)

    assert cache.get_script(url, ttl_seconds=0, expected_checksum="0" * 64) is None
    mock_http.stream.assert_called()
