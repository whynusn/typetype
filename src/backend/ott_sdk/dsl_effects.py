"""OTT SDK：L1.5 DSL 效应原语的纯判定核心（Phase 3b-part49）。

边界与 ott_sdk.dsl_value 相同：仅标准库，无 Qt、无应用配置、
无网络、无日志、无 bs4、无 cryptography。且本模块自身不产生
任何效应：不读时钟、不调随机源、不启动子进程。时钟值、随机
函数与正则执行器一律由调用方注入，本机只做纯判定、纯格式化
与失败折叠——这是 DSL 子系统收尾后 ``integration/ott_dsl.py``
里唯一剩下的效应部分（时钟取值、``random.randint``、子进程通道
``_run_regex``），其余原语逻辑至此全部收敛于 ott_sdk。

本机原先在 ``integration/ott_dsl.py`` 的效应原语段，语义现收敛于此：

- ``_p_now_unix`` / ``_p_now_iso``：原实现分别取 ``time.time()``
  与 ``datetime.now(timezone.utc)`` 再转换；取值仍在调用方，
  本机只留转换（``int(epoch)`` / ``datetime.isoformat()``），
  不替调用方决定“现在”。
- ``_p_random_int``：原实现以严格 int 守卫取上下界，``lo > hi``
  报错，否则 ``random.randint(lo, hi)``；随机源仍由调用方注入
  （生产传 ``random.randint``，测试可传确定性替身），本机只留
  守卫与上下界判定。
- ``_p_regex_extract`` / ``_p_regex_replace`` 与 ``_regex_worker``
  的守卫段：原实现先判 pattern/text 长度（``REGEX_MAX_INPUT_CHARS``，
  由 regex_worker 导出）与嵌套量词，再走子进程；长度上限与嵌套
  判定函数均由调用方传入，本机不硬编码、不 import regex_worker。
  子进程通道本身仍在调用方（``_run_regex``），本机只按其返回
  做失败折叠：extract 失败（守卫拒绝 / 执行器返回 None / 非 str）
  返回 ``""``；replace 失败返回原文本（不是 ``""``，原口径）。

有意保留的边界口径（改动任一条即改语义）：
- ``random_int`` 的上下界守卫是严格 int（bool 显式排除，复用
  ``require_int``）；str 上下界报错，不做宽松归一化。
- ``random_int`` 的 ``lo > hi`` 报错，``lo == hi`` 合法（调用方
  随机源决定返回值，原实现同理）。
- 正则守卫顺序不影响结果：长度超限与嵌套量词任一成立即拒绝，
  且拒绝时不调用执行器（原实现同样先守卫后执行）。
- extract 与 replace 的失败折叠不对称：extract 失败为空串，
  replace 失败为原文本；不得“统一”成同一种。
- 执行器返回非 str 时按失败处理（原 ``_regex_worker`` 只在
  content 为 str 时返回，否则返回 None；本机对直接返回非 str
  的执行器同样按 None 计）。
- 错误类型：本机统一抛 ``DslValueError``（复用 dsl_value 的错误）；
  调用方求值器将其统一转为对外 ``DslError``，故 DSL 对外错误
  身份不变；正则失败折叠本身不抛错（原实现返回空串/原文）。
"""

from __future__ import annotations

import math
from collections.abc import Callable
from datetime import datetime
from typing import Any

from .dsl_value import DslValueError, require_int, require_str

# 正则执行器：(pattern, text, op, repl) -> 命中内容或 None。
# op 为 "search"（extract）或 "replace"；调用方以子进程通道实现。
RegexRunner = Callable[[str, str, str, str], str | None]

# ADR-724：正则结果/repl 上限（与 regex worker stdout 上限同量级）。
MAX_REGEX_RESULT_CHARS = 8 * 1024 * 1024

# 嵌套量词判定：调用方传入 regex_worker 的 _has_nested_quantifier。
NestedQuantifierCheck = Callable[[str], bool]


# ADR-724：epoch 合法量级（约公元 33658 年），超界/非有限/
# 字符串冒充一律报错，不物化巨数、不裸崩。
MAX_EPOCH_SECONDS = 10**12


def unix_from_epoch(epoch: float) -> int:
    """时钟值转换：epoch 秒取整（原 ``int(time.time())`` 的转换段）。"""
    if isinstance(epoch, bool) or not isinstance(epoch, (int, float)):
        raise DslValueError
    if isinstance(epoch, float) and not math.isfinite(epoch):
        raise DslValueError
    if abs(epoch) > MAX_EPOCH_SECONDS:
        raise DslValueError
    return int(epoch)


def iso_from_datetime(value: datetime) -> str:
    """时钟值转换：datetime 的 ISO8601 文本（原 now_iso 的转换段）。

    ADR-724：只认真 datetime，字符串/容器/假 isoformat 不冒充。
    """
    if not isinstance(value, datetime):
        raise DslValueError
    return value.isoformat()


def random_int(min_v: Any, max_v: Any, randint: Callable[[int, int], int]) -> int:
    """有界随机整数：严格守卫 + 上下界判定，随机源由调用方注入。"""
    lo, hi = require_int(min_v), require_int(max_v)
    if lo > hi or not callable(randint):
        raise DslValueError
    try:
        result = randint(lo, hi)
    except Exception:
        raise DslValueError from None
    # ADR-724：注入随机源回包只认界内真 int，毒化不驻留。
    result = require_int(result)
    if not lo <= result <= hi:
        raise DslValueError
    return result


def regex_input_allowed(
    pattern: str,
    text: str,
    *,
    max_input_chars: int,
    has_nested_quantifier: NestedQuantifierCheck,
) -> bool:
    """正则输入守卫：长度超限或含嵌套量词即拒绝（不调用执行器）。

    ADR-724：上限毒化（NaN/inf/bool/字符串）比较恒假会绕过
    守卫——只认真 int 有界上限；判定函数回包只认真 bool，
    非 bool/抛错一律拒绝（fail-closed）。
    """
    if not isinstance(pattern, str) or not isinstance(text, str):
        return False
    if (
        isinstance(max_input_chars, bool)
        or not isinstance(max_input_chars, int)
        or not 0 <= max_input_chars <= 16 * 1024 * 1024
    ):
        return False
    if len(pattern) > max_input_chars or len(text) > max_input_chars:
        return False
    if not callable(has_nested_quantifier):
        return False
    try:
        nested = has_nested_quantifier(pattern)
    except Exception:
        return False
    return nested is False


def regex_extract(
    text: Any,
    pattern: Any,
    runner: RegexRunner,
    *,
    max_input_chars: int,
    has_nested_quantifier: NestedQuantifierCheck,
) -> str:
    """正则提取原语：严格守卫 + 守卫拒绝/执行失败一律折叠为空串。"""
    text_s, pattern_s = require_str(text), require_str(pattern)
    if not regex_input_allowed(
        pattern_s,
        text_s,
        max_input_chars=max_input_chars,
        has_nested_quantifier=has_nested_quantifier,
    ):
        return ""
    if not callable(runner):
        return ""
    try:
        result = runner(pattern_s, text_s, "search", "")
    except Exception:
        return ""
    # ADR-724：执行器回包超界按失败折叠，不驻留巨串。
    if not isinstance(result, str) or len(result) > MAX_REGEX_RESULT_CHARS:
        return ""
    return result


def regex_replace(
    text: Any,
    pattern: Any,
    repl: Any,
    runner: RegexRunner,
    *,
    max_input_chars: int,
    has_nested_quantifier: NestedQuantifierCheck,
) -> str:
    """正则替换原语：严格守卫 + 守卫拒绝/执行失败一律折叠为原文本。"""
    text_s, pattern_s, repl_s = (
        require_str(text),
        require_str(pattern),
        require_str(repl),
    )
    if not regex_input_allowed(
        pattern_s,
        text_s,
        max_input_chars=max_input_chars,
        has_nested_quantifier=has_nested_quantifier,
    ):
        return text_s
    # ADR-724：repl 此前不在长度守卫内，巨串直达子进程通道。
    if len(repl_s) > MAX_REGEX_RESULT_CHARS or not callable(runner):
        return text_s
    try:
        result = runner(pattern_s, text_s, "replace", repl_s)
    except Exception:
        return text_s
    if not isinstance(result, str) or len(result) > MAX_REGEX_RESULT_CHARS:
        return text_s
    return result


__all__ = [
    "NestedQuantifierCheck",
    "RegexRunner",
    "iso_from_datetime",
    "random_int",
    "regex_extract",
    "regex_input_allowed",
    "regex_replace",
    "unix_from_epoch",
]
