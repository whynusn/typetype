"""OTT SDK DSL AES-CBC 原语测试（Phase 3b-part46）。

本测试只引 ott_sdk.dsl_crypto（不引解释器、不做子进程/网络）：
aes_cbc_encrypt / aes_cbc_decrypt 的口径必须与原
integration/ott_dsl.py 的 _p_aes_cbc_* 逐项一致。
"""

import pytest

from src.backend.ott_sdk.dsl_crypto import aes_cbc_decrypt, aes_cbc_encrypt
from src.backend.ott_sdk.dsl_value import DslValueError

KEY = b"c9ec834c80f77237"
IV = b"db4d6bfde3057dca"


def test_aes_cbc_roundtrip_and_determinism():
    encrypted = aes_cbc_encrypt(KEY, IV, b"Hello World!")
    assert aes_cbc_encrypt(KEY, IV, b"Hello World!") == encrypted  # 确定性
    assert aes_cbc_decrypt(KEY, IV, encrypted) == b"Hello World!"


def test_zero_padding_block_boundaries():
    # 12 字节 → 补 4 零 → 16 字节密文；16 字节 → 追加一整块零 → 32 字节。
    assert len(aes_cbc_encrypt(KEY, IV, b"Hello World!")) == 16
    assert len(aes_cbc_encrypt(KEY, IV, b"0123456789abcdef")) == 32
    assert aes_cbc_decrypt(KEY, IV, aes_cbc_encrypt(KEY, IV, b"")) == b""
    assert (
        aes_cbc_decrypt(KEY, IV, aes_cbc_encrypt(KEY, IV, b"0123456789abcdef"))
        == b"0123456789abcdef"
    )


def test_trailing_zero_bytes_are_stripped_on_decrypt():
    # 原实现口径（不“修正”）：明文尾部零字节在往返后丢失。
    assert aes_cbc_decrypt(KEY, IV, aes_cbc_encrypt(KEY, IV, b"ab\x00\x00")) == b"ab"


def test_key_iv_length_and_strict_bytes_guard():
    with pytest.raises(DslValueError):
        aes_cbc_encrypt(b"short", IV, b"x")
    with pytest.raises(DslValueError):
        aes_cbc_encrypt(KEY, b"short", b"x")
    with pytest.raises(DslValueError):
        aes_cbc_decrypt(KEY, IV, b"x")  # 非 16 倍数
    with pytest.raises(DslValueError):
        aes_cbc_encrypt("notbytes", IV, b"x")
    with pytest.raises(DslValueError):
        aes_cbc_encrypt(KEY, IV, "notbytes")
