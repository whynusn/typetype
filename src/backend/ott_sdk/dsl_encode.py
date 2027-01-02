"""OTT SDK：L1.5 DSL 编解码原语纯核心（Phase 3b-part43）。

边界与 ott_sdk.dsl_value 相同：仅标准库，无 Qt、无应用配置、
无网络、无日志、无时间/随机、无子进程、无 bs4、无 cryptography。
本机原先在 ``integration/ott_dsl.py`` 的编解码原语
（``_p_base64_encode/_p_base64_decode``、``_p_url_encode/_p_url_decode``、
``_p_hex_encode/_p_hex_decode``、``_p_utf8_encode/_p_utf8_decode``、
``_p_json_encode/_p_json_decode``、``_p_concat``），语义现收敛于此，
调用方只剩原语表装配与求值器。

有意保留的边界口径（改动任一条即改语义）：
- 全部守卫均严格：base64/hex 编码只接受 bytes，url/utf8 编码、
  解码输入与 concat 两参只接受 str（不走宽松归一化）。
- ``base64_decode`` 沿用 ``base64.b64decode`` 默认口径（不设
  ``validate=True``）：非法字符被丢弃而非报错，填充错误才报错。
- ``url_encode`` 用 ``quote(..., safe="")``：斜杠等保留字符亦编码。
- ``json_encode`` 用 ``json.dumps(..., ensure_ascii=False)``：
  中文等非 ASCII 字符不转义为 ``\\uXXXX``。
- ``utf8_decode`` 严格解码：非法字节序列报错，不做 replace 容错。
- 错误类型：本机统一抛 ``DslValueError``（复用 dsl_value 的错误；
  原实现里 hex/json 解码失败抛 ``DslError``，其余解码失败（如
  base64 填充错误、utf8 非法字节）经求值器统一转为 ``DslError``，
  故 DSL 对外错误身份不变）。
"""

from __future__ import annotations

import base64
import binascii
import json
import math
from typing import Any
from urllib.parse import quote, unquote

from .dsl_value import DslValueError, require_bytes, require_str
from .json_guard import bounded_json_loads

__all__ = [
    "base64_decode",
    "base64_encode",
    "concat",
    "hex_decode",
    "hex_encode",
    "json_decode",
    "json_encode",
    "url_decode",
    "url_encode",
    "utf8_decode",
    "utf8_encode",
]


def base64_encode(value: Any) -> str:
    """base64 编码：bytes → ascii 字符串。"""
    return base64.b64encode(require_bytes(value)).decode("ascii")


def base64_decode(value: Any) -> bytes:
    """base64 解码：str → bytes；填充错误报错。"""
    try:
        return base64.b64decode(require_str(value))
    except (binascii.Error, ValueError):
        raise DslValueError from None


def url_encode(value: Any) -> str:
    """URL 百分号编码：保留字符亦编码（safe=""）。

    ADR-724：孤立代理无法 utf-8 编码，统一转 DslValueError。
    """
    try:
        return quote(require_str(value), safe="")
    except UnicodeEncodeError:
        raise DslValueError from None


def url_decode(value: Any) -> str:
    """URL 百分号解码。"""
    return unquote(require_str(value))


def hex_encode(value: Any) -> str:
    """十六进制编码：bytes → 小写 hex 字符串。"""
    return require_bytes(value).hex()


def hex_decode(value: Any) -> bytes:
    """十六进制解码：奇长/非法字符报错。"""
    try:
        return bytes.fromhex(require_str(value))
    except ValueError:
        raise DslValueError from None


def utf8_encode(value: Any) -> bytes:
    """UTF-8 编码：str → bytes；孤立代理报错（ADR-724）。"""
    try:
        return require_str(value).encode("utf-8")
    except UnicodeEncodeError:
        raise DslValueError from None


def utf8_decode(value: Any) -> str:
    """UTF-8 解码：bytes → str；非法字节序列报错。"""
    try:
        return require_bytes(value).decode("utf-8")
    except UnicodeDecodeError:
        raise DslValueError from None


def json_encode(value: Any) -> str:
    """JSON 编码：ensure_ascii=False，不可序列化值报错。"""
    try:
        # ADR-660：NaN/Infinity 不是合法 JSON，编码即报错不产出毒串。
        return json.dumps(value, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError, RecursionError):
        raise DslValueError from None


def _reject_non_finite(text: str) -> float:
    """json parse_float/parse_constant 钩子：非有限数即非法（ADR-660）。

    ``NaN`` / ``Infinity`` 常量与 ``1e999`` 溢出浮点都不是合法
    JSON 数值，不让它们以毒 float 进入 DSL 求值。
    """
    result = float(text)
    if not math.isfinite(result):
        raise ValueError(f"non-finite JSON number: {text}")
    return result


def json_decode(value: Any) -> Any:
    """JSON 解码：非法 JSON 报错（含 NaN/Infinity/溢出浮点）。"""
    try:
        return bounded_json_loads(
            require_str(value),
            parse_float=_reject_non_finite,
            parse_constant=_reject_non_finite,
        )
    except (json.JSONDecodeError, ValueError):
        raise DslValueError from None


# ADR-724：拼接结果超 DSL 值上限本会被引擎拒绝，拼接前
# 按长度预检，不先物化巨串（与 list_join 同口径）。
MAX_CONCAT_CHARS = 1_048_576


def concat(a: Any, b: Any) -> str:
    """字符串拼接：两参均须为严格 str，结果有界（ADR-724）。"""
    a_s, b_s = require_str(a), require_str(b)
    if len(a_s) + len(b_s) > MAX_CONCAT_CHARS:
        raise DslValueError
    return a_s + b_s
