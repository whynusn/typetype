"""OTT SDK DSL 哈希与异或原语测试（Phase 3b-part44）。

本测试只引 ott_sdk.dsl_hash（不引解释器、不做子进程/网络）：
md5 / sha1 / sha256 / hmac_sha256 / xor 的口径必须与原
integration/ott_dsl.py 的 _p_* 逐项一致。
"""

import hashlib
import hmac

import pytest

from src.backend.ott_sdk.dsl_hash import (
    hmac_sha256,
    md5,
    sha1,
    sha256,
    xor,
)
from src.backend.ott_sdk.dsl_value import DslValueError


def test_hash_digests_match_stdlib_and_strict_guard():
    assert md5(b"hello") == hashlib.md5(b"hello").hexdigest()
    assert md5(b"") == "d41d8cd98f00b204e9800998ecf8427e"
    assert sha1(b"hello") == hashlib.sha1(b"hello").hexdigest()
    assert sha256(b"hello") == hashlib.sha256(b"hello").hexdigest()
    assert (
        sha256("中文".encode("utf-8"))
        == hashlib.sha256("中文".encode("utf-8")).hexdigest()
    )
    for fn in (md5, sha1, sha256):
        with pytest.raises(DslValueError):
            fn("hello")  # 严格 bytes，不接受 str
        with pytest.raises(DslValueError):
            fn(123)


def test_hmac_sha256_key_msg_order_and_strict_guard():
    assert (
        hmac_sha256(b"key", b"msg")
        == hmac.new(b"key", b"msg", hashlib.sha256).hexdigest()
    )
    # key/msg 互换即不同摘要，顺序不得颠倒
    assert hmac_sha256(b"key", b"msg") != hmac_sha256(b"msg", b"key")
    with pytest.raises(DslValueError):
        hmac_sha256("key", b"msg")
    with pytest.raises(DslValueError):
        hmac_sha256(b"key", "msg")


def test_xor_truncates_to_shorter_and_strict_guard():
    assert xor(b"\x00\xff", b"\xff\x00") == b"\xff\xff"
    assert xor(b"\x01\x02\x03", b"\xff") == b"\xfe"  # zip 截断，不补零
    assert xor(b"", b"abc") == b""
    assert xor(b"abc", b"") == b""
    with pytest.raises(DslValueError):
        xor("a", b"b")
    with pytest.raises(DslValueError):
        xor(b"a", "b")
