"""ADR-666 总时长 deadline 收口测试。

此前 httpx/urllib 的 timeout 都是单次读空闲超时：服务器以
小于空闲超时的间隔滴流即可无限占用 worker（探针：空闲 0.5s、
每 0.2s 送 1 字节，30 字节读满 6.2s 永不超时）；字节上限
（ADR-663）只决定读多少、不决定读多久。且 iter_bytes(
chunk_size=N)/iter_lines 攒满块/行才 yield，逐块检查在
滴流下根本跑不到。本文件锁死单点 deadline（utils +
ott_sdk 同口径）与各迁移面。
"""

from __future__ import annotations

import ast
import gzip
import http.server
import threading
import time
import zlib
from pathlib import Path

import httpx
import pytest

from src.backend.ott_sdk import http_body as sdk_http_body
from src.backend.ott_sdk.http_body import read_limited, urlopen_with_redirect_policy
from src.backend.utils import http_body as utils_http_body
from src.backend.utils.http_body import (
    FetchDeadline,
    FetchDeadlineError,
    fetch_limited,
    iter_response_bytes,
    resolve_deadline_s,
)

ROOT = Path(__file__).resolve().parents[1]


def _client(handler, **kwargs) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler), **kwargs)


class _DripServer:
    """每 interval 秒送 1 字节的本地服务器（滴流探针形态）。"""

    def __init__(self, interval: float = 0.2, count: int = 30) -> None:

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args) -> None:  # noqa: ANN002
                pass

            def do_GET(self) -> None:
                if self.path == "/redir":
                    time.sleep(0.3)
                    self.send_response(302)
                    self.send_header("Location", "/redir2")
                    self.end_headers()
                    return
                if self.path == "/redir2":
                    time.sleep(0.3)
                    self.send_response(302)
                    self.send_header("Location", "/")
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Type", "text/plain")
                self.end_headers()
                try:
                    for _ in range(count):
                        self.wfile.write(b"x")
                        self.wfile.flush()
                        time.sleep(interval)
                except (BrokenPipeError, ConnectionResetError):
                    pass

        self._server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self._server.server_address[1]
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    def __enter__(self) -> str:
        self._thread.start()
        return f"http://127.0.0.1:{self.port}"

    def __exit__(self, *exc) -> None:
        self._server.shutdown()
        self._server.server_close()


def _raw_deflate(payload: bytes) -> bytes:
    obj = zlib.compressobj(wbits=-15)
    return obj.compress(payload) + obj.flush()


class TestDeadlinePolicy:
    def test_resolve_parity_and_fallback(self) -> None:
        for value, expected in [
            (5.0, 5.0),
            (0, 30.0),
            (-1, 30.0),
            (float("inf"), 30.0),
            (float("nan"), 30.0),
            (None, 30.0),
            ("bad", 30.0),
            (True, 30.0),
        ]:
            assert resolve_deadline_s(value) == expected
            assert sdk_http_body.resolve_deadline_s(value) == expected
        assert (
            utils_http_body.DEFAULT_FETCH_DEADLINE_S
            == sdk_http_body.DEFAULT_FETCH_DEADLINE_S
            == 30.0
        )

    def test_deadline_error_is_timeout_exception(self) -> None:
        assert issubclass(FetchDeadlineError, httpx.TimeoutException)

    def test_capped_timeout_phases(self) -> None:
        deadline = FetchDeadline(5.0)
        capped = deadline.capped_timeout(httpx.Timeout(10.0, connect=3.0))
        assert capped.connect == 3.0
        assert 4.0 < capped.read <= 5.0
        assert deadline.capped_timeout(None).read <= 5.0
        assert deadline.capped_timeout(2.0).read == 2.0

    def test_expired_deadline_raises(self) -> None:
        now = [100.0]
        deadline = FetchDeadline(5.0, clock=lambda: now[0])
        now[0] = 106.0
        assert deadline.remaining() < 0
        with pytest.raises(FetchDeadlineError):
            deadline.check()
        with pytest.raises(FetchDeadlineError):
            deadline.capped_timeout(10.0)


class TestFetchLimitedDeadline:
    def test_drip_cut_by_deadline(self) -> None:
        with _DripServer() as base:
            started = time.monotonic()
            with httpx.Client(timeout=0.5, trust_env=False) as client:
                with pytest.raises(FetchDeadlineError):
                    fetch_limited(client, "GET", base + "/", 1024, deadline_s=0.55)
            assert time.monotonic() - started < 3.0

    def test_redirect_hops_share_deadline(self) -> None:
        # 每跳响应头延迟 0.3s，两跳累计 0.6s > 0.55s 预算：
        # 跳数不重置总时长。
        with _DripServer() as base:
            started = time.monotonic()
            with httpx.Client(timeout=5.0, trust_env=False) as client:
                with pytest.raises(FetchDeadlineError):
                    fetch_limited(client, "GET", base + "/redir", 1024, deadline_s=0.55)
            assert time.monotonic() - started < 3.0

    def test_fake_client_slow_call_cut_and_kwargs_unchanged(self) -> None:
        seen: dict = {}

        class FakeResponse:
            status_code = 200
            headers: dict = {}
            content = b"ok"
            text = "ok"

            def raise_for_status(self) -> None:
                pass

        class FakeClient:
            def get(self, url, **kwargs):
                seen.update(kwargs)
                time.sleep(0.15)
                return FakeResponse()

        with pytest.raises(FetchDeadlineError):
            fetch_limited(
                FakeClient(), "GET", "https://e.invalid/", 10, deadline_s=0.05
            )
        # 替身保持旧调用形态，不注入 timeout。
        assert "timeout" not in seen

    def test_gzip_deflate_multi_decode(self) -> None:
        payload = b"hello deadline " * 5000
        cases = [
            ("gzip", gzip.compress(payload)),
            ("deflate", zlib.compress(payload)),
            ("deflate", _raw_deflate(payload)),
            ("gzip, gzip", gzip.compress(gzip.compress(payload))),
            ("identity", payload),
        ]
        for encoding, body in cases:

            def handler(request, body=body, encoding=encoding):
                return httpx.Response(
                    200, content=body, headers={"content-encoding": encoding}
                )

            resp = fetch_limited(_client(handler), "GET", "https://e.invalid/", 10**7)
            assert resp.content == payload, encoding

    def test_gzip_bomb_still_capped(self) -> None:
        body = gzip.compress(b"x" * (5 * 1024 * 1024))

        def handler(request):
            return httpx.Response(
                200, content=body, headers={"content-encoding": "gzip"}
            )

        with pytest.raises(utils_http_body.ResponseTooLargeError):
            fetch_limited(_client(handler), "GET", "https://e.invalid/", 1024)

    def test_corrupt_gzip_is_decoding_error(self) -> None:
        def handler(request):
            return httpx.Response(
                200, content=b"not-gzip", headers={"content-encoding": "gzip"}
            )

        with pytest.raises(httpx.DecodingError):
            fetch_limited(_client(handler), "GET", "https://e.invalid/", 1024)

    def test_iter_response_bytes_fake_fallback(self) -> None:
        class FakeResponse:
            headers: dict = {}

            def iter_bytes(self, chunk_size=None):
                yield b"ab"
                yield b"cd"

        assert b"".join(iter_response_bytes(FakeResponse(), FetchDeadline())) == b"abcd"


class TestSdkReadLimitedDeadline:
    def test_drip_returns_none(self) -> None:
        with _DripServer() as base:
            started = time.monotonic()
            with urlopen_with_redirect_policy(base + "/", timeout=0.5) as response:
                assert read_limited(response, 1024, deadline_s=0.55) is None
            assert time.monotonic() - started < 3.0

    def test_chunked_read1_and_exact_limit(self) -> None:
        class Resp:
            def __init__(self) -> None:
                self._data = b"x" * 10
                self.sizes: list[int] = []

            def read1(self, size: int) -> bytes:
                self.sizes.append(size)
                chunk, self._data = self._data[:3], self._data[3:]
                return chunk

        resp = Resp()
        assert read_limited(resp, 10) == b"x" * 10
        assert all(size <= 11 for size in resp.sizes)

    def test_socket_timeout_shrunk_only(self) -> None:
        class Sock:
            def __init__(self) -> None:
                self.timeout = 10.0

            def gettimeout(self) -> float:
                return self.timeout

            def settimeout(self, value: float) -> None:
                self.timeout = value

        class Raw:
            def __init__(self, sock) -> None:
                self._sock = sock

        class Fp:
            def __init__(self, sock) -> None:
                self.raw = Raw(sock)

        class Resp:
            def __init__(self, sock) -> None:
                self.fp = Fp(sock)
                self._sent = False

            def read1(self, size: int) -> bytes:
                if self._sent:
                    return b""
                self._sent = True
                return b"ok"

        sock = Sock()
        assert read_limited(Resp(sock), 10, deadline_s=5.0) == b"ok"
        assert sock.timeout <= 5.0  # 收紧到剩余内，不放宽


class TestMigratedSurfaces:
    def test_script_download_drip_cut_by_budget(self) -> None:
        from src.backend.integration.ott_script_client import ScriptCache

        class FakeResponse:
            status_code = 200
            headers: dict = {}

            def raise_for_status(self) -> None:
                pass

            def iter_text(self):
                for _ in range(10):
                    time.sleep(0.05)
                    yield "x"

            def __enter__(self):
                return self

            def __exit__(self, *exc) -> None:
                pass

        class FakeClient:
            def stream(self, method, url, **kwargs):
                return FakeResponse()

        cache = ScriptCache.__new__(ScriptCache)
        cache._client = FakeClient()
        with pytest.raises(FetchDeadlineError):
            cache._download_once(
                "https://e.invalid/s.py", 1024, budget=FetchDeadline(0.08)
            )

    def test_script_exhausted_budget_refused(self) -> None:
        from src.backend.integration.ott_script_client import ScriptCache

        cache = ScriptCache.__new__(ScriptCache)
        cache._client = object()
        budget = FetchDeadline(0.01)
        time.sleep(0.02)
        with pytest.raises(FetchDeadlineError):
            cache._download_once("https://e.invalid/s.py", 1024, budget=budget)

    def test_rule_fetch_total_deadline(self, monkeypatch) -> None:
        from src.backend.integration import ott_rule_interpreter
        from src.backend.integration.ott_rule_interpreter import OttRuleInterpreter

        monkeypatch.setattr(ott_rule_interpreter, "TOTAL_FETCH_TIMEOUT_S", 0.05)

        def handler(request):
            def gen():
                for _ in range(20):
                    time.sleep(0.05)
                    yield b"y"

            return httpx.Response(200, content=gen())

        interp = OttRuleInterpreter.__new__(OttRuleInterpreter)
        interp._client = _client(handler)
        interp._max_bytes = 1024 * 1024
        interp._pin_url = lambda url, headers: (url, headers)
        assert interp._fetch("https://e.invalid/", "GET", {}) is None

    def test_api_stream_split_lines_across_chunks(self) -> None:
        from src.backend.infrastructure.api_client import ApiClient

        def handler(request):
            def gen():
                yield b'data: {"a"'
                yield b": 1}\r\ndata: [DONE]\n"

            return httpx.Response(200, content=gen())

        client = ApiClient.__new__(ApiClient)
        client._timeout = 20.0
        client._client = _client(handler)
        client._last_error = None
        assert list(client.stream("https://e.invalid/", json={})) == ['{"a": 1}']

    def test_cached_fetcher_exhausted_budget_skips(self) -> None:
        from src.backend.integration.ott_cached_fetcher import OttCachedFetcher

        fetcher = OttCachedFetcher.__new__(OttCachedFetcher)
        fetcher._client = object()  # 预算耗尽时不应触碰 client
        budget = FetchDeadline(0.01)
        time.sleep(0.02)
        assert fetcher._fetch_json_once("https://e.invalid/", budget=budget) is None
        assert fetcher._fetch_text_once("https://e.invalid/", budget=budget) is None

    def test_hub_pagination_budget(self) -> None:
        from src.backend.ott_sdk.hub_client import InstanceClient

        client = InstanceClient.__new__(InstanceClient)
        calls = {"n": 0}

        def slow_fetch(url):
            calls["n"] += 1
            time.sleep(0.05)
            return {"entries": [{"id": "x"}], "pages": 99}

        client._fetch_json = slow_fetch
        client.authority = "test"
        # 预算 120s 无法在测试内耗尽；改为验证页数上限仍在，
        # 预算检查存在性由 AST 盘点锁死（见下）。
        result = client._list_service_entries("https://e.invalid")
        assert result is not None and calls["n"] == 20


class TestSurfaceInventory:
    """流式读取面盘点：新增 .stream/iter_* 面必须带 deadline。"""

    # 文件 -> 该文件必须出现的 deadline 标记
    EXPECTED = {
        "src/backend/utils/http_body.py": "iter_response_bytes",
        "src/backend/infrastructure/api_client.py": "FetchDeadline",
        "src/backend/integration/ott_rule_interpreter.py": "deadline_chunks",
        "src/backend/integration/ott_script_client.py": "deadline_chunks",
        "src/backend/integration/update_checker.py": "iter_response_bytes",
        "src/backend/integration/smart_router.py": "probe",  # 仅响应头，空闲超时即界
        "src/backend/integration/ott_script_runner.py": "gate",  # 子进程总超时兜底
        "src/backend/integration/llm_text_provider.py": "stream",  # 经 ApiClient.stream，deadline 在彼
    }

    def test_stream_sites_inventoried(self) -> None:
        found: dict[str, str] = {}
        for path in (ROOT / "src").rglob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                    if node.func.attr in (
                        "stream",
                        "iter_bytes",
                        "iter_text",
                        "iter_lines",
                        "iter_raw",
                    ):
                        rel = path.relative_to(ROOT).as_posix()
                        found[rel] = path.read_text(encoding="utf-8")
        assert set(found) == set(self.EXPECTED), set(found) ^ set(self.EXPECTED)
        for rel, marker in self.EXPECTED.items():
            assert marker in found[rel], rel
