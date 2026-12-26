"""ADR-663 响应体流式上限收口测试。

此前各抓取点 ``client.get()`` 全量下载后才查大小（manifest /
桥接 / 更新检查 / 晴发文连查都不查），无 content-length 的
chunked 大响应或 gzip 炸弹可把内存吃满；探针实测上限
1024 字节时 64 MiB 被完整消费后才拒绝。本文件锁死单点
口径（``utils.http_body`` + ``ott_sdk.http_body`` 同口径
内联）与各迁移面：边读边停、声明超限不读 body、恰好等于
上限放行、未给上限回落默认、替身旧形态兼容。
"""

from __future__ import annotations

import ast
from pathlib import Path

import httpx
import pytest

from src.backend.ott_sdk.http_body import read_limited
from src.backend.utils.http_body import (
    DEFAULT_MAX_RESPONSE_BYTES,
    ResponseTooLargeError,
    fetch_limited,
    resolve_max_bytes,
)

ROOT = Path(__file__).resolve().parents[1]


def _client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


class TestFetchLimitedStreaming:
    def test_oversize_stops_reading_early(self) -> None:
        consumed = {"chunks": 0}

        def handler(request: httpx.Request) -> httpx.Response:
            def gen():
                for _ in range(1000):
                    consumed["chunks"] += 1
                    yield b"x" * 65536

            return httpx.Response(200, content=gen())

        with pytest.raises(ResponseTooLargeError):
            fetch_limited(_client(handler), "GET", "https://e.invalid/", 1024)
        assert consumed["chunks"] <= 2

    def test_declared_length_rejected_without_reading_body(self) -> None:
        consumed = {"chunks": 0}

        def handler(request: httpx.Request) -> httpx.Response:
            def gen():
                consumed["chunks"] += 1
                yield b"x" * 10

            return httpx.Response(
                200, content=gen(), headers={"content-length": "999999"}
            )

        with pytest.raises(ResponseTooLargeError) as exc:
            fetch_limited(_client(handler), "GET", "https://e.invalid/", 1024)
        assert exc.value.observed == 999999
        assert consumed["chunks"] == 0

    def test_exact_limit_and_text_charset_preserved(self) -> None:
        body = "你好世界".encode("gbk")

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                content=body,
                headers={"content-type": "text/plain; charset=gbk"},
            )

        resp = fetch_limited(_client(handler), "GET", "https://e.invalid/", len(body))
        assert resp.content == body
        assert resp.text == "你好世界"
        resp.raise_for_status()

    def test_status_not_raised_until_asked(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(304, content=b"")

        resp = fetch_limited(_client(handler), "GET", "https://e.invalid/", 10)
        assert resp.status_code == 304
        resp.raise_for_status()  # 304 不抛，口径同旧代码

        def handler500(request: httpx.Request) -> httpx.Response:
            return httpx.Response(500, content=b"err")

        resp = fetch_limited(_client(handler500), "GET", "https://e.invalid/", 10)
        with pytest.raises(httpx.HTTPStatusError):
            resp.raise_for_status()

    def test_unset_limit_falls_back_to_default(self) -> None:
        assert resolve_max_bytes(0) == DEFAULT_MAX_RESPONSE_BYTES
        assert resolve_max_bytes(-5) == DEFAULT_MAX_RESPONSE_BYTES
        assert resolve_max_bytes(7) == 7


class _FakeResponse:
    def __init__(self, content: bytes, status_code: int = 200) -> None:
        self.content = content
        self.status_code = status_code
        self.headers = {"content-length": str(len(content))}
        self.text = content.decode("utf-8", "replace")


class _FakeClient:
    def __init__(self, content: bytes) -> None:
        self._content = content
        self.calls: list[str] = []

    def get(self, url: str, **kwargs):
        self.calls.append(url)
        return _FakeResponse(self._content)


class TestFetchLimitedFakeFallback:
    def test_fake_client_old_shape_and_limit(self) -> None:
        fake = _FakeClient(b'{"a": 1}')
        resp = fetch_limited(fake, "GET", "https://e.invalid/", 100)
        assert resp.content == b'{"a": 1}'
        assert fake.calls == ["https://e.invalid/"]
        with pytest.raises(ResponseTooLargeError):
            fetch_limited(_FakeClient(b"x" * 101), "GET", "https://e.invalid/", 100)


class TestSdkReadLimited:
    def test_reads_at_most_limit_plus_one(self) -> None:
        seen: list[int] = []

        class Resp:
            def read(self, n: int = -1) -> bytes:
                seen.append(n)
                return b"x" * n

        assert read_limited(Resp(), 10) is None
        assert seen == [11]

    def test_exact_limit_ok_and_fake_no_arg_read(self) -> None:
        class Resp:
            def read(self, n: int = -1) -> bytes:
                return b"x" * 10

        assert read_limited(Resp(), 10) == b"x" * 10

        class FakeResp:
            def read(self) -> bytes:
                return b"hello"

        assert read_limited(FakeResp(), 10) == b"hello"
        assert read_limited(FakeResp(), 3) is None


class TestMigratedSurfaces:
    def test_cached_fetcher_oversize_none_and_small_ok(self, tmp_path) -> None:
        from src.backend.config.runtime_config import OttConfig
        from src.backend.integration.ott_cached_fetcher import OttCachedFetcher

        def big(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, content=b'{"a": "' + b"x" * 100000 + b'"}')

        fetcher = OttCachedFetcher(OttConfig(), tmp_path, _client(big), None)
        assert fetcher._fetch_json_once("https://e.invalid/", max_bytes=1024) is None
        assert fetcher._fetch_text_once("https://e.invalid/", max_bytes=1024) is None

        def small(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, content=b'{"a": 1}')

        fetcher = OttCachedFetcher(OttConfig(), tmp_path, _client(small), None)
        assert fetcher._fetch_json_once("https://e.invalid/", max_bytes=1024) == {
            "a": 1
        }

    def test_hub_and_registry_bounded_read(self, monkeypatch) -> None:
        from src.backend.ott_sdk import hub_client, registry

        class Resp:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self, n: int = -1) -> bytes:
                assert n > 0, "必须有界读"
                return b'{"a": "' + b"x" * n + b'"}'

        monkeypatch.setattr(
            hub_client, "urlopen_with_redirect_policy", lambda url, timeout=10: Resp()
        )
        assert hub_client.default_fetch_json(64)("https://e.invalid/") is None
        assert hub_client.default_fetch_text(64)("https://e.invalid/") is None
        monkeypatch.setattr(
            registry, "urlopen_with_redirect_policy", lambda url, timeout=10: Resp()
        )
        assert registry.default_fetch_registry_json("https://e.invalid/") is None

    def test_api_client_oversize_is_decode_failure(self) -> None:
        from src.backend.infrastructure.api_client import ApiClient

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200, content=b'{"a": "' + b"x" * (9 * 1024 * 1024) + b'"}'
            )

        client = ApiClient.__new__(ApiClient)
        client._timeout = 20.0
        client._client = _client(handler)
        client._last_error = None
        assert client.request("GET", "https://e.invalid/") is None
        assert client.last_error is not None

    def test_api_stream_total_cap(self) -> None:
        from src.backend.infrastructure.api_client import AiStreamError, ApiClient

        def handler(request: httpx.Request) -> httpx.Response:
            lines = b"".join(b"data: " + b"x" * 65536 + b"\n" for _ in range(200))
            return httpx.Response(200, content=lines)

        client = ApiClient.__new__(ApiClient)
        client._timeout = 20.0
        client._client = _client(handler)
        client._last_error = None
        with pytest.raises(AiStreamError):
            list(client.stream("https://e.invalid/", json={}))

    def test_update_download_disk_cap(self, tmp_path, monkeypatch) -> None:
        from src.backend.integration import update_checker
        from src.backend.integration.update_checker import UpdateChecker

        monkeypatch.setattr(update_checker, "_DOWNLOAD_MAX_BYTES", 1000)

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, content=b"x" * 5000)

        checker = UpdateChecker.__new__(UpdateChecker)
        checker._client = _client(handler)
        with pytest.raises(OSError):
            checker._stream_download("https://e.invalid/a.zip", tmp_path / "a.part")

    def test_rule_fetch_stream_truncates(self) -> None:
        from src.backend.integration.ott_rule_interpreter import OttRuleInterpreter

        consumed = {"chunks": 0}

        def handler(request: httpx.Request) -> httpx.Response:
            def gen():
                for _ in range(100):
                    consumed["chunks"] += 1
                    yield b"y" * 65536

            return httpx.Response(200, content=gen())

        interp = OttRuleInterpreter.__new__(OttRuleInterpreter)
        interp._client = _client(handler)
        interp._max_bytes = 1000
        interp._pin_url = lambda url, headers: (url, headers)
        text = interp._fetch("https://e.invalid/", "GET", {})
        assert text is not None and len(text) == 1000
        assert consumed["chunks"] <= 2


class TestInventory:
    """盘点锁死：远程 body 全量读形态不得回潮。"""

    def test_no_unbounded_response_reads(self) -> None:
        offenders: list[str] = []
        for path in (ROOT / "src").rglob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                func = node.func
                if (
                    isinstance(func, ast.Attribute)
                    and func.attr == "read"
                    and not node.args
                    and isinstance(func.value, ast.Name)
                    and func.value.id in ("response", "resp")
                ):
                    rel = path.relative_to(ROOT).as_posix()
                    if rel != "src/backend/ott_sdk/http_body.py":
                        offenders.append(f"{rel}:{node.lineno}")
        assert offenders == []

    def test_content_access_only_on_limited_response(self) -> None:
        allowed = {
            "src/backend/infrastructure/api_client.py",
            "src/backend/integration/ott_cached_fetcher.py",
            "src/backend/integration/ott_federation_provider.py",
            "src/backend/integration/ott_repo_manifest.py",
            "src/backend/integration/update_checker.py",
            "src/backend/utils/http_body.py",
        }
        offenders: list[str] = []
        for path in (ROOT / "src").rglob("*.py"):
            rel = path.relative_to(ROOT).as_posix()
            if rel in allowed:
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if (
                    isinstance(node, ast.Attribute)
                    and node.attr == "content"
                    and isinstance(node.value, ast.Name)
                    and node.value.id in ("response", "resp")
                ):
                    offenders.append(f"{rel}:{node.lineno}")
        assert offenders == []
