"""OTT SDK：L1.5 DSL 哈希与按字节异或原语纯核心（Phase 3b-part44）。

边界与 ott_sdk.dsl_value / ott_sdk.dsl_encode 相同：仅标准库，
无 Qt、无应用配置、无网络、无日志、无时间/随机、无子进程、
无 bs4、无 cryptography。本机原先在 ``integration/ott_dsl.py``
的哈希原语（``_p_md5/_p_sha1/_p_sha256/_p_hmac_sha256``）与
按字节异或原语（``_p_xor``），语义现收敛于此，调用方只剩
原语表装配与求值器。

有意保留的边界口径（改动任一条即改语义）：
- 全部输入均严格 bytes 守卫（复用 dsl_value 的 require_bytes）：
  str 等非 bytes 输入报错，不走宽松归一化。
- 哈希输出均为小写 hexdigest 字符串（md5/sha1/sha256 与
  hmac-sha256 一致），不返回原始摘要字节。
- ``hmac_sha256`` 的 key 与 msg 顺序即原实现口径：首参为 key，
  次参为 msg，不得互换。
- ``xor`` 按 zip 截断：结果长度等于两输入中较短者，超长部分
  直接丢弃，不补零、不循环密钥。
- 错误类型：本机统一抛 ``DslValueError``（复用 dsl_value 的错误；
  调用方求值器将其统一转为对外暴露的 ``DslError``，故 DSL
  对外错误身份不变）。
"""

from __future__ import annotations

import hashlib
import hmac
from typing import Any

from .dsl_value import DslValueError, require_bytes

# ADR-724：xor 结果超 DSL 值上限本会被引擎拒绝，巨数异或
# 物化前按较短长度预检。
MAX_XOR_BYTES = 1_048_576

__all__ = [
    "hmac_sha256",
    "md5",
    "sha1",
    "sha256",
    "xor",
]


def md5(value: Any) -> str:
    """MD5 摘要：bytes → 小写 hexdigest 字符串。"""
    return hashlib.md5(require_bytes(value)).hexdigest()


def sha1(value: Any) -> str:
    """SHA-1 摘要：bytes → 小写 hexdigest 字符串。"""
    return hashlib.sha1(require_bytes(value)).hexdigest()


def sha256(value: Any) -> str:
    """SHA-256 摘要：bytes → 小写 hexdigest 字符串。"""
    return hashlib.sha256(require_bytes(value)).hexdigest()


def hmac_sha256(key: Any, msg: Any) -> str:
    """HMAC-SHA256：首参 key、次参 msg → 小写 hexdigest 字符串。"""
    return hmac.new(require_bytes(key), require_bytes(msg), hashlib.sha256).hexdigest()


def xor(a: Any, b: Any) -> bytes:
    """按字节异或：结果长度为两输入中较短者（zip 截断）。

    ADR-672：经大整数异或走 C 实现，替代逐字节 Python 生成器
    （1 MiB 实测 55ms → 毫秒级）；截断口径与 zip 一致，
    结果补足前导零至较短者长度。
    """
    a_b, b_b = require_bytes(a), require_bytes(b)
    n = min(len(a_b), len(b_b))
    if n > MAX_XOR_BYTES:
        raise DslValueError
    if n == 0:
        return b""
    mixed = int.from_bytes(a_b[:n], "big") ^ int.from_bytes(b_b[:n], "big")
    return mixed.to_bytes(n, "big")
