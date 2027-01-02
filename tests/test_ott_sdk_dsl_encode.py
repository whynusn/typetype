"""OTT SDK DSL 编解码原语测试（Phase 3b-part43）。

本测试只引 ott_sdk.dsl_encode（不引解释器、不做子进程/网络）：
base64 / URL / hex / UTF-8 / JSON 编解码与拼接的口径
必须与原 integration/ott_dsl.py 的 _p_* 逐项一致。
"""

import pytest

from src.backend.ott_sdk.dsl_encode import (
    base64_decode,
    base64_encode,
    concat,
    hex_decode,
    hex_encode,
    json_decode,
    json_encode,
    url_decode,
    url_encode,
    utf8_decode,
    utf8_encode,
)
from src.backend.ott_sdk.dsl_value import DslValueError


def test_base64_roundtrip_and_strict_guard():
    assert base64_encode(b"hello") == "aGVsbG8="
    assert base64_decode("aGVsbG8=") == b"hello"
    assert base64_encode("中文".encode("utf-8")) == "5Lit5paH"
    with pytest.raises(DslValueError):
        base64_encode("hello")
    with pytest.raises(DslValueError):
        base64_decode(b"aGVsbG8=")
    # 填充错误报错（b64decode 默认口径：非法字符被丢弃，不设 validate）
    with pytest.raises(DslValueError):
        base64_decode("aGVsbG8")


def test_url_encode_encodes_reserved_chars():
    assert url_encode("a/b?c=d&e f") == "a%2Fb%3Fc%3Dd%26e%20f"
    assert url_decode("a%2Fb%3Fc%3Dd%26e%20f") == "a/b?c=d&e f"
    assert url_encode("中文") == "%E4%B8%AD%E6%96%87"
    with pytest.raises(DslValueError):
        url_encode(b"a")
    with pytest.raises(DslValueError):
        url_decode(1)


def test_hex_roundtrip_and_errors():
    assert hex_encode(b"\x00\xff") == "00ff"
    assert hex_decode("00ff") == b"\x00\xff"
    with pytest.raises(DslValueError):
        hex_decode("0")  # 奇长
    with pytest.raises(DslValueError):
        hex_decode("zz")  # 非法字符
    with pytest.raises(DslValueError):
        hex_encode("ff")


def test_utf8_roundtrip_and_strict_decode():
    assert utf8_encode("中文") == "中文".encode("utf-8")
    assert utf8_decode("中文".encode("utf-8")) == "中文"
    with pytest.raises(DslValueError):
        utf8_encode(b"a")
    with pytest.raises(DslValueError):
        utf8_decode("a")
    with pytest.raises(DslValueError):
        utf8_decode(b"\xff")  # 非法字节序列不做 replace 容错


def test_json_roundtrip_and_errors():
    assert json_encode({"a": "中文"}) == '{"a": "中文"}'  # ensure_ascii=False
    assert json_decode('{"a": 1}') == {"a": 1}
    assert json_decode("[1, 2]") == [1, 2]
    with pytest.raises(DslValueError):
        json_decode("{bad")
    with pytest.raises(DslValueError):
        json_decode(1)
    with pytest.raises(DslValueError):
        json_encode(object())


def test_concat_strict():
    assert concat("a", "b") == "ab"
    assert concat("", "中文") == "中文"
    with pytest.raises(DslValueError):
        concat("a", 1)
    with pytest.raises(DslValueError):
        concat(b"a", "b")
