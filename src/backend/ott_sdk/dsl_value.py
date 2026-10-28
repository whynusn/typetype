"""OTT SDK：L1.5 DSL 值类型归一化与基础算术纯核心（Phase 3b-part42）。

边界与 ott_sdk.rule 相同：仅标准库，无 Qt、无应用配置、
无网络、无日志、无时间/随机、无子进程、无 bs4、无 cryptography。
本机原先在 ``integration/ott_dsl.py`` 的类型守卫（``_t_*``）、
宽松归一化（``_p_str/_p_int/_p_bool/_p_len``）、条件/比较/
取反（``_p_if/_p_eq/_p_not``）、整数二元运算工厂（``_bin_int``）、
除法/取模/位移（``_p_div/_p_mod/_p_bit_shift``）与值字节估算
（``_value_bytes``），语义现收敛于此，调用方只剩原语表装配与
求值器（深度/调用次数/步数上限仍在解释层）。

有意保留的边界口径（改动任一条即改语义）：
- ``require_int`` 拒绝 bool：bool 是 int 的子类，原实现显式排除。
- ``coerce_int`` 对 str 直接用 ``int(v)``：接受首尾空白与正负号，
  ``int()`` 抛 ValueError 时转为本机错误，不做额外清洗。
- ``coerce_str`` 对 bytes 用 utf-8 ``replace`` 解码；其余值用 ``str(v)``。
- ``coerce_bool`` 即 ``bool(v)``，不做字符串 \"true\"/\"false\" 特判。
- ``value_bytes`` 对 int 取 ``max(1, abs(v).bit_length() // 8)``：
  0 计 1 字节，256（bit_length 9）计 1 字节，65536 计 2 字节。
- list/dict 的字节估算走 ``json.dumps`` 再计 utf-8 长度，
  序列化失败计 0；其余类型计 0。
- ``div_int`` / ``mod_int`` 用 Python 地板语义（``//`` / ``%``），
  除数为 0 报错（不是返回 0 或 None）。
- ``bit_shift`` 的位移上限由调用方以 ``max_shift_bits`` 传入：
  原实现取 ``MAX_VALUE_BYTES * 8``，本机不硬编码该常量；
  负位移表示右移，位移绝对值超限报错。
- 错误类型：本机统一抛 ``DslValueError``；调用方求值器
  （``integration/ott_dsl.py`` 的 ``_evaluate``）将其统一转为
  对外暴露的 ``DslError``，故 DSL 对外错误身份不变。
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any


class DslValueError(Exception):
    """DSL 值归一化/算术失败（调用方求值器转为 DslError）。"""


def value_bytes(value: Any) -> int:
    """估算值占用字节数，用于资源上限检查。"""
    if isinstance(value, str):
        return len(value.encode("utf-8", "replace"))
    if isinstance(value, bytes):
        return len(value)
    if isinstance(value, int):
        return max(1, abs(value).bit_length() // 8)
    if isinstance(value, (list, dict)):
        try:
            return len(json.dumps(value).encode("utf-8"))
        except (TypeError, ValueError):
            return 0
    return 0


def require_str(value: Any) -> str:
    """严格 str 守卫：非 str 即报错（不做归一化）。"""
    if not isinstance(value, str):
        raise DslValueError
    return value


def require_bytes(value: Any) -> bytes:
    """严格 bytes 守卫：非 bytes 即报错。"""
    if not isinstance(value, bytes):
        raise DslValueError
    return value


def require_int(value: Any) -> int:
    """严格 int 守卫：bool 显式排除（bool 是 int 的子类）。"""
    if isinstance(value, bool) or not isinstance(value, int):
        raise DslValueError
    return value


def require_bool(value: Any) -> bool:
    """严格 bool 守卫：非 bool 即报错。"""
    if not isinstance(value, bool):
        raise DslValueError
    return value


def coerce_str(value: Any) -> str:
    """宽松转 str：bytes 按 utf-8 replace 解码，其余 ``str(v)``。"""
    if isinstance(value, bytes):
        return value.decode("utf-8", "replace")
    return str(value)


def coerce_int(value: Any) -> int:
    """宽松转 int：bool 报错；int 直传；str 走 ``int(v)``；其余报错。"""
    if isinstance(value, bool):
        raise DslValueError
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        try:
            return int(value)
        except ValueError:
            raise DslValueError from None
    raise DslValueError


def coerce_bool(value: Any) -> bool:
    """宽松转 bool：即 ``bool(v)``。"""
    return bool(value)


def value_len(value: Any) -> int:
    """取长度：仅 str/bytes/list/dict，其余报错。"""
    if not isinstance(value, (str, bytes, list, dict)):
        raise DslValueError
    return len(value)


def if_value(cond: Any, a: Any, b: Any) -> Any:
    """条件取值：cond 须为严格 bool，否则报错。"""
    return a if require_bool(cond) else b


def eq_values(a: Any, b: Any) -> bool:
    """相等比较：即 ``a == b``。"""
    return a == b


def not_value(value: Any) -> bool:
    """取反：value 须为严格 bool，否则报错。"""
    return not require_bool(value)


def int_binop(fn: Callable[[int, int], int]) -> Callable[[Any, Any], int]:
    """整数二元运算工厂：两参均须为严格 int，再交 fn 计算。"""

    def op(a: Any, b: Any) -> int:
        return fn(require_int(a), require_int(b))

    return op


def div_int(a: Any, b: Any) -> int:
    """整数除法（地板语义）：除数为 0 报错。"""
    a_i, b_i = require_int(a), require_int(b)
    if b_i == 0:
        raise DslValueError
    return a_i // b_i


def mod_int(a: Any, b: Any) -> int:
    """整数取模（地板语义）：除数为 0 报错。"""
    a_i, b_i = require_int(a), require_int(b)
    if b_i == 0:
        raise DslValueError
    return a_i % b_i


def bit_shift(value: Any, shift: Any, max_shift_bits: int) -> int:
    """位移：负位移为右移；位移绝对值超过 ``max_shift_bits`` 报错。"""
    v_i, n_i = require_int(value), require_int(shift)
    if abs(n_i) > max_shift_bits:
        raise DslValueError
    return v_i << n_i if n_i >= 0 else v_i >> (-n_i)
