"""ADR-759 坏 HTTP 响应 / 非法 URL 异常归一化收口测试。

探针实证（本地坏服务器）：坏状态行、超长头行、头数超限、
坏 chunk 抛 ``http.client.HTTPException``（非 OSError），
穿透 hub_client / registry 的
``except (OSError, ValueError, URLError)`` 裸崩；
Content-Length 声明 1000 只送 5 字节时截断正文假成功。
httpx 侧：孤立代理主机名漏检抛 ``InvalidURL``（plain
Exception），文本抓取路径连 ValueError 都不接。
"""

from __future__ import annotations

import http.client
import socket
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import httpx
import pytest

from src.backend.ott_sdk.http_body import read_limited
from src.backend.ott_sdk.hub_client import _fetch_bytes
from src.backend.ott_sdk.registry import default_fetch_registry_json
from src.backend.utils.http_body import fetch_limited

ROOT = Path(__file__).resolve().parents[1]


@contextmanager
def _bad_server(response: bytes) -> Iterator[str]:
    sock = socket.socket()
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("127.0.0.1", 0))
    sock.listen(5)
    port = sock.getsockname()[1]

    def run() -> None:
        while True:
            try:
                conn, _ = sock.accept()
            except OSError:
                return
            with conn:
                conn.recv(65536)
                if response:
                    conn.sendall(response)

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{port}/x.json"
    finally:
        sock.close()


_BAD_RESPONSES = {
    "bad-status-line": b"HELLO WORLD\r\n\r\n",
    "huge-header-line": (b"HTTP/1.1 200 OK\r\nX-Big: " + b"a" * 200000 + b"\r\n\r\nok"),
    "many-headers": (
        b"HTTP/1.1 200 OK\r\n"
        + b"".join(b"X-H%d: v\r\n" % i for i in range(500))
        + b"Content-Length: 2\r\n\r\nok"
    ),
    "bad-chunk-size": (
        b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n"
        b"Connection: close\r\n\r\nZZZ\r\nhello\r\n0\r\n\r\n"
    ),
    "chunk-incomplete": (
        b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n"
        b"Connection: close\r\n\r\n64\r\nshort"
    ),
    "content-length-truncated": (
        b"HTTP/1.1 200 OK\r\nContent-Length: 1000\r\nConnection: close\r\n\r\nshort"
    ),
}


@pytest.mark.parametrize("name", sorted(_BAD_RESPONSES))
def test_malformed_response_returns_none_not_raise(name: str) -> None:
    with _bad_server(_BAD_RESPONSES[name]) as url:
        assert _fetch_bytes(url, 100000) is None
        assert default_fetch_registry_json(url) is None


def test_well_formed_response_still_returned() -> None:
    body = b'{"ok": true}'
    response = (
        b"HTTP/1.1 200 OK\r\nContent-Length: "
        + str(len(body)).encode()
        + b"\r\nConnection: close\r\n\r\n"
        + body
    )
    with _bad_server(response) as url:
        assert _fetch_bytes(url, 100000) == body
        assert default_fetch_registry_json(url) == {"ok": True}


class _RaisingResponse:
    def __init__(self, exc: BaseException) -> None:
        self._exc = exc

    def read1(self, size: int) -> bytes:
        raise self._exc


@pytest.mark.parametrize(
    "exc",
    [
        http.client.IncompleteRead(b"partial"),
        http.client.BadStatusLine("HELLO"),
        http.client.LineTooLong("header line"),
        http.client.HTTPException("too many headers"),
    ],
)
def test_read_limited_protocol_error_returns_none(
    exc: BaseException,
) -> None:
    assert read_limited(_RaisingResponse(exc), 1000) is None


class _LengthResponse:
    def __init__(self, body: bytes, length: object) -> None:
        self._body = body
        self.length = length
        self._sent = False

    def read1(self, size: int) -> bytes:
        if self._sent:
            return b""
        self._sent = True
        return self._body


def test_read_limited_truncated_declared_length_rejected() -> None:
    assert read_limited(_LengthResponse(b"short", 995), 100000) is None


@pytest.mark.parametrize("length", [0, None, True, "995"])
def test_read_limited_non_positive_or_poisoned_length_ignored(
    length: object,
) -> None:
    assert read_limited(_LengthResponse(b"hello", length), 100000) == b"hello"


@pytest.mark.parametrize(
    "url",
    [
        "https://\ud800.example/x",
        "http://xn--a.example/x",
        "http://" + "a" * 64 + ".example/x",
    ],
)
def test_fetch_limited_invalid_host_normalized_to_value_error(
    url: str,
) -> None:
    client = httpx.Client(timeout=5, trust_env=False)
    with pytest.raises(ValueError):
        fetch_limited(client, "GET", url, 1000)


def test_call_sites_catch_normalized_exceptions() -> None:
    cached = (ROOT / "src/backend/integration/ott_cached_fetcher.py").read_text(
        encoding="utf-8"
    )
    # 文本路径与 JSON 路径同口径接 ValueError（两处）
    assert cached.count("except (ValueError, TypeError, OSError) as e:") >= 2
    router = (ROOT / "src/backend/integration/smart_router.py").read_text(
        encoding="utf-8"
    )
    assert "except (httpx.HTTPError, httpx.InvalidURL) as e:" in router
    checker = (ROOT / "src/backend/integration/update_checker.py").read_text(
        encoding="utf-8"
    )
    assert "except (httpx.HTTPError, httpx.InvalidURL, ValueError) as e:" in checker
