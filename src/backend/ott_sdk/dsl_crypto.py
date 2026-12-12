"""OTT SDK：L1.5 DSL AES-CBC 原语纯核心（Phase 3b-part46）。

边界：纯计算，只依赖 cryptography（Phase 3c 加密收敛口径：
第一方代码统一用 cryptography，DSL AES 原语此前已由该库实现，
字节输出与旧实现一致），无 Qt、无应用配置、无网络、无日志、
无时间/随机、无子进程、无 bs4。本机原先在
``integration/ott_dsl.py`` 的 AES-CBC 原语（``_p_aes_cbc_encrypt`` /
``_p_aes_cbc_decrypt``）与零填充辅助（``_zero_pad``），语义现收敛于此，
调用方只剩原语表装配与求值器。

与 ott_sdk.dsl_value / ott_sdk.dsl_encode / ott_sdk.dsl_hash /
ott_sdk.dsl_collection 的“仅标准库”口径不同：本模块明确允许
cryptography，因为标准库没有 AES；除该库外不引入其他第三方依赖。
manifest.py 已有同样先例（Ed25519 验签依赖 cryptography）。

有意保留的边界口径（改动任一条即改语义）：
- 全部输入均严格 bytes 守卫（复用 dsl_value 的 require_bytes）：
  str 等非 bytes 输入报错，不走宽松归一化。
- key 与 iv 长度均须恰为 16 字节（AES-128），否则报错；
  不接受 24/32 字节密钥，不做密钥派生。
- 填充为零填充（ZeroPadding），不是 PKCS#7：加密时把明文补
  ``\\x00`` 至 16 的倍数；恰为倍数时仍追加一整块零字节。
- 解密剥离全部尾部 ``\\x00``：明文尾部原有的零字节在往返后
  丢失，这是原实现口径，不“修正”为 PKCS#7。
- 解密输入长度非 16 倍数时，cryptography 抛错，本机统一转
  为 DslValueError（调用方求值器再统一转为对外暴露的
  ``DslError``，故 DSL 对外错误身份不变）。
- 错误类型：本机统一抛 ``DslValueError``（复用 dsl_value 的
  错误；调用方求值器将其统一转为对外暴露的 ``DslError``）。
"""

from __future__ import annotations

from typing import Any

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from .dsl_value import DslValueError, require_bytes

__all__ = [
    "aes_cbc_decrypt",
    "aes_cbc_encrypt",
]


def _zero_pad(data: bytes) -> bytes:
    """零填充至 16 的倍数；恰为倍数时追加一整块零字节。"""
    pad_len = 16 - (len(data) % 16)
    return data + b"\x00" * pad_len


def _aes_cbc_cipher(key_b: bytes, iv_b: bytes) -> Cipher:
    """构造 AES-128-CBC 密码器：key/iv 均须恰为 16 字节。"""
    if len(key_b) != 16 or len(iv_b) != 16:
        raise DslValueError
    return Cipher(algorithms.AES(key_b), modes.CBC(iv_b))


# ADR-724：数据超 DSL 值上限本会被引擎拒绝，加解密物化前预检。
MAX_AES_DATA_BYTES = 1_048_576


def aes_cbc_encrypt(key: Any, iv: Any, data: Any) -> bytes:
    """AES-128-CBC 加密（零填充）：bytes → 密文字节。"""
    key_b, iv_b, data_b = require_bytes(key), require_bytes(iv), require_bytes(data)
    if len(data_b) > MAX_AES_DATA_BYTES:
        raise DslValueError
    encryptor = _aes_cbc_cipher(key_b, iv_b).encryptor()
    return encryptor.update(_zero_pad(data_b)) + encryptor.finalize()


def aes_cbc_decrypt(key: Any, iv: Any, data: Any) -> bytes:
    """AES-128-CBC 解密（剥离全部尾部零字节）：bytes → 明文字节。"""
    key_b, iv_b, data_b = require_bytes(key), require_bytes(iv), require_bytes(data)
    if len(data_b) > MAX_AES_DATA_BYTES + 16:
        raise DslValueError
    try:
        decryptor = _aes_cbc_cipher(key_b, iv_b).decryptor()
        return (decryptor.update(data_b) + decryptor.finalize()).rstrip(b"\x00")
    except DslValueError:
        raise
    except Exception:
        raise DslValueError from None
