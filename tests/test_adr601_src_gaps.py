"""ADR-601: api_client.py 剩余单点盲区目标测试收口。

覆盖 ADR-600 轮全量报告中 api_client.py 的 21 行缺失（57% -> 100%）：
stream() 整方法（103-125 行）从未被驱动 —— SSE 行解析 / [DONE] 截断 /
成功清错 / 超时与请求异常映射 / 通用异常映射 / AiStreamError 原样重抛。
全部以假 httpx 客户端注入，无真实网络、无 Qt 调用；流式响应以
上下文管理器替身 + iter_lines 生成器驱动，不改生产代码。
"""

import httpx
import pytest

from src.backend.infrastructure.api_client import AiStreamError, ApiClient
from src.backend.infrastructure.network_errors import (
    NetworkError,
    NetworkRequestError,
    NetworkTimeoutError,
)


class _FakeStreamResponse:
    """模拟 httpx 流式响应（上下文管理器 + iter_lines）。"""

    def __init__(self, lines=None, status_error=None, iter_error=None):
        self._lines = list(lines or [])
        self._status_error = status_error
        self._iter_error = iter_error
        self.entered = False
        self.exited = False

    def raise_for_status(self):
        if self._status_error is not None:
            raise self._status_error

    def iter_lines(self):
        yield from self._lines
        if self._iter_error is not None:
            raise self._iter_error

    def __enter__(self):
        self.entered = True
        return self

    def __exit__(self, *exc):
        self.exited = True
        return False


class _FakeStreamClient:
    """模拟 httpx.Client 的 stream 一侧，只记录调用、不发真实请求。"""

    def __init__(self, response=None, stream_error=None):
        self._response = response
        self._stream_error = stream_error
        self.last_call = None
        self.closed = False

    def stream(self, method, url, json=None, headers=None):
        if self._stream_error is not None:
            raise self._stream_error
        self.last_call = {
            "method": method,
            "url": url,
            "json": json,
            "headers": headers,
        }
        return self._response

    def close(self):
        self.closed = True


def _build_client(response=None, stream_error=None) -> ApiClient:
    """构造 ApiClient 并注入假流式客户端，避免依赖真实网络环境。"""
    client = ApiClient.__new__(ApiClient)
    client._timeout = 20.0
    client._client = _FakeStreamClient(response, stream_error)
    client._last_error = None
    return client


def _status_error():
    """构造 raise_for_status 抛出的 HTTPStatusError（非 RequestError 子类）。"""
    request = httpx.Request("POST", "https://example.com/stream")
    response = httpx.Response(500, request=request)
    return httpx.HTTPStatusError(
        "500 Internal Server Error", request=request, response=response
    )


# S. 成功路


def test_s1_data_lines_yielded_non_data_skipped_done_breaks():
    """data: 行按序 yield；非 data 行跳过；[DONE] 截断、其后行不 yield。"""
    response = _FakeStreamResponse(
        lines=[
            ": ping",
            "",
            "event: x",
            'data: {"a":1}',
            "data:xxx",
            "data: second",
            "data: [DONE]",
            "data: after",
        ]
    )
    client = _build_client(response)

    assert list(client.stream("https://example.com/stream")) == ['{"a":1}', "second"]
    assert response.entered and response.exited


def test_s2_done_with_surrounding_whitespace_breaks():
    """payload 两侧空白时 strip 后仍认作 [DONE] 并截断。"""
    response = _FakeStreamResponse(lines=["data:  [DONE]  ", "data: after"])
    client = _build_client(response)

    assert list(client.stream("https://example.com/stream")) == []


def test_s3_empty_payload_after_prefix_yielded():
    """'data: ' 后无内容时 yield 空字符串 payload。"""
    client = _build_client(_FakeStreamResponse(lines=["data: "]))

    assert list(client.stream("https://example.com/stream")) == [""]


def test_s4_success_clears_previous_error():
    """流式成功后清除此前残留的 last_error。"""
    client = _build_client(_FakeStreamResponse(lines=["data: ok"]))
    client._last_error = NetworkError("old")

    assert list(client.stream("https://example.com/stream")) == ["ok"]
    assert client.last_error is None


def test_s5_stream_call_passthrough():
    """stream 以 POST 透传 url / json / headers 到底层客户端。"""
    response = _FakeStreamResponse(lines=[])
    client = _build_client(response)

    list(
        client.stream(
            "https://example.com/stream",
            json={"model": "x", "stream": True},
            headers={"Authorization": "Bearer t"},
        )
    )

    assert client._client.last_call == {
        "method": "POST",
        "url": "https://example.com/stream",
        "json": {"model": "x", "stream": True},
        "headers": {"Authorization": "Bearer t"},
    }


def test_s6_empty_stream_yields_nothing_and_clears_error():
    """空流 yield 不出东西，仍走成功清错路。"""
    client = _build_client(_FakeStreamResponse(lines=[]))
    client._last_error = NetworkError("old")

    assert list(client.stream("https://example.com/stream")) == []
    assert client.last_error is None


# E. 异常路


def test_e1_timeout_from_stream_call():
    """stream 建连时超时 -> NetworkTimeoutError + AiStreamError。"""
    client = _build_client(stream_error=httpx.TimeoutException("timeout"))

    with pytest.raises(AiStreamError):
        list(client.stream("https://example.com/stream"))

    assert isinstance(client.last_error, NetworkTimeoutError)


def test_e2_request_error_from_stream_call():
    """stream 建连时请求异常 -> NetworkRequestError + AiStreamError。"""
    client = _build_client(stream_error=httpx.ConnectError("conn refused"))

    with pytest.raises(AiStreamError):
        list(client.stream("https://example.com/stream"))

    assert isinstance(client.last_error, NetworkRequestError)


def test_e3_timeout_from_raise_for_status():
    """with 块内 raise_for_status 超时，同样走超时映射。"""
    client = _build_client(
        _FakeStreamResponse(status_error=httpx.TimeoutException("timeout"))
    )

    with pytest.raises(AiStreamError):
        list(client.stream("https://example.com/stream"))

    assert isinstance(client.last_error, NetworkTimeoutError)


def test_e4_http_status_error_maps_to_generic():
    """HTTPStatusError 不是 RequestError 子类，走通用异常路。"""
    client = _build_client(_FakeStreamResponse(status_error=_status_error()))

    with pytest.raises(AiStreamError):
        list(client.stream("https://example.com/stream"))

    assert type(client.last_error) is NetworkError


def test_e5_generic_error_mid_iteration():
    """迭代中途通用异常 -> 已 yield 的照常收到，随后 AiStreamError。"""
    client = _build_client(
        _FakeStreamResponse(lines=["data: first"], iter_error=RuntimeError("boom"))
    )

    gen = client.stream("https://example.com/stream")
    assert next(gen) == "first"
    with pytest.raises(AiStreamError):
        next(gen)
    assert type(client.last_error) is NetworkError


def test_e6_aistream_error_inside_reraised_unchanged():
    """块内已是 AiStreamError 时原样重抛，不改写 last_error。"""
    sentinel = AiStreamError("inner")
    client = _build_client(_FakeStreamResponse(iter_error=sentinel))
    client._last_error = NetworkError("old")

    with pytest.raises(AiStreamError) as excinfo:
        list(client.stream("https://example.com/stream"))

    assert excinfo.value is sentinel
    assert isinstance(client.last_error, NetworkError)
    assert str(client.last_error) == "old"


def test_e7_generic_error_from_stream_call():
    """stream 建连时通用异常 -> NetworkError + AiStreamError。"""
    client = _build_client(stream_error=ValueError("bad"))

    with pytest.raises(AiStreamError):
        list(client.stream("https://example.com/stream"))

    assert type(client.last_error) is NetworkError


def test_e8_request_error_from_raise_for_status():
    """with 块内 raise_for_status 抛请求异常，走请求异常映射。"""
    client = _build_client(
        _FakeStreamResponse(status_error=httpx.ConnectError("conn reset"))
    )

    with pytest.raises(AiStreamError):
        list(client.stream("https://example.com/stream"))

    assert isinstance(client.last_error, NetworkRequestError)
