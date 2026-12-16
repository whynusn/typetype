"""OTT L1.5 受限 DSL 纯函数求值器（薄壳，Phase 3b-part49 收尾）。

安全红线：客户端从网络订阅的一切内容均无任意代码执行。表达式树仅
白名单原语，资源上限硬约束（深度/调用/值大小/步数），异常统一
DslError 不暴露细节。全部原语为纯函数、无状态、无 I/O 副作用；
正则与加密原语仅做计算，网络仅由规则 request 声明发生。

本模块自 Phase 3b-part49 起只剩三样东西，其余逻辑全部在 ott_sdk：

- 效应注入：时钟取值（``time.time`` / ``datetime.now``）、随机源
  （``random.randint``）与正则子进程通道（``_run_regex``）——
  它们的纯判定（转换、上下界、守卫、失败折叠）在
  ``ott_sdk.dsl_effects``，本模块只把效应值/函数注进去；
- 原语表装配：45 原语白名单 ``PRIMITIVES``，各原语实现直引
  ott_sdk（值/编解码/哈希/容器/AES/效应），不再经 ``_p_*`` 别名；
- 求值器包装：引擎错误统一转为对外 ``DslError``，上限取本模块
  常量（不得放松，见 AGENTS.md 陷阱）。

用法：
    steps = [{"fn": "utf8_encode", "args": ["文本"]},
             {"fn": "sha256", "args": []}]
    run_steps(steps)  # 前一步输出作为后一步首参
"""

from __future__ import annotations

import json
import random
import time
from datetime import datetime, timezone
from typing import Any, Callable

from ..ott_sdk.dsl_collection import (
    dict_get,
    list_get,
    list_join,
    list_len,
    url_join,
    url_query,
)
from ..ott_sdk.dsl_crypto import (
    aes_cbc_decrypt,
    aes_cbc_encrypt,
)
from ..ott_sdk.dsl_effects import (
    iso_from_datetime,
    random_int as _sdk_random_int,
)
from ..ott_sdk.dsl_effects import (
    regex_extract as _sdk_regex_extract,
)
from ..ott_sdk.dsl_effects import (
    regex_replace as _sdk_regex_replace,
)
from ..ott_sdk.dsl_effects import (
    unix_from_epoch,
)
from ..ott_sdk.dsl_encode import (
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
from ..ott_sdk.dsl_engine import (
    CallBudget,
    DslEngineError,
    EngineLimits,
    evaluate_expression,
    evaluate_with_budget,
    resolve_refs,
    run_pipeline,
)
from ..ott_sdk.dsl_hash import (
    hmac_sha256,
    md5,
    sha1,
    sha256,
    xor,
)
from ..ott_sdk.dsl_value import (
    bit_shift,
    coerce_bool,
    coerce_int,
    coerce_str,
    div_int,
    eq_values,
    if_value,
    int_binop,
    mod_int,
    mul_int,
    not_value,
    value_len,
)
from .regex_worker import (
    REGEX_WORKER_MAX_INPUT_CHARS as REGEX_MAX_INPUT_CHARS,
)
from .regex_worker import (
    _has_nested_quantifier,
)
from .worker_command import worker_command
from ..utils.safe_json import bounded_json_loads
from ..utils.subprocess_output import run_bounded

MAX_VALUE_BYTES = 1_048_576
MAX_DEPTH = 32
MAX_CALLS = 1000
# ADR-672：正则原语每次起子进程（1s 硬超时），单次求值
# 上限 32 次（与普通调用预算分开计），防 1000 次 × 1s 占用。
MAX_REGEX_CALLS = 32
MAX_STEPS = 8
MAX_STEP_TRANSFER_BYTES = 2 * 1_048_576
# ReDoS 防护（安全红线 3）：正则输入截断 ≤10KB（常量由 regex_worker 导出）；
# 子进程执行 + 1s 硬超时。常量与子进程调度统一归本模块（低层），
# L1 解释器（ott_rule_interpreter）import 复用，避免重复定义。
REGEX_TIMEOUT_S = 1.0
# regex worker 输出上限（ADR-669）：输入 ≤10k 字符，合法结果 JSON
# 远小于此；超限即 kill 按失败计，不全量读入再判。
REGEX_STDOUT_MAX_BYTES = 8 * 1024 * 1024
REGEX_STDERR_TAIL_BYTES = 64 * 1024


def _run_regex(payload: dict) -> dict | None:
    """子进程执行 regex_worker；超时/启动失败/非 JSON 输出返回 None。

    供本模块正则原语与 L1 解释器（_extract_regex）复用的唯一子进程通道。
    """
    try:
        proc = run_bounded(
            worker_command("regex"),
            timeout=REGEX_TIMEOUT_S,
            stdout_limit=REGEX_STDOUT_MAX_BYTES,
            stderr_limit=REGEX_STDERR_TAIL_BYTES,
            input_bytes=json.dumps(payload).encode("utf-8"),
        )
    except OSError:
        return None
    if proc.timed_out or proc.stdout_overflow or proc.returncode != 0:
        return None
    try:
        result = bounded_json_loads(proc.stdout)
    except (json.JSONDecodeError, ValueError):
        return None
    if not isinstance(result, dict) or not result.get("ok"):
        return None
    return result


class DslError(Exception):
    """统一求值错误，不暴露实现细节。"""


# --- 效应注入（Phase 3b-part49）：纯判定在 ott_sdk.dsl_effects，
# 本模块只注入时钟值、随机源与子进程通道。 ---


def _p_now_unix() -> int:
    return unix_from_epoch(time.time())


def _p_now_iso() -> str:
    return iso_from_datetime(datetime.now(timezone.utc))


def _p_random_int(min_v: Any, max_v: Any) -> int:
    return _sdk_random_int(min_v, max_v, random.randint)


def _regex_runner(pattern: str, text: str, op: str, repl: str) -> str | None:
    """正则子进程通道的 SDK 适配：只跑子进程并取 content，不过守卫。

    守卫（长度/嵌套量词）在 ott_sdk.dsl_effects 的 regex_* 内做，
    本函数被 SDK 原语调用时守卫已通过；直接调用本函数不设防。
    """
    result = _run_regex({"op": op, "pattern": pattern, "text": text, "repl": repl})
    if result is None:
        return None
    content = result.get("content")
    return content if isinstance(content, str) else None


def _p_regex_extract(text: Any, pattern: Any) -> str:
    return _sdk_regex_extract(
        text,
        pattern,
        _regex_runner,
        max_input_chars=REGEX_MAX_INPUT_CHARS,
        has_nested_quantifier=_has_nested_quantifier,
    )


def _p_regex_replace(text: Any, pattern: Any, repl: Any) -> str:
    return _sdk_regex_replace(
        text,
        pattern,
        repl,
        _regex_runner,
        max_input_chars=REGEX_MAX_INPUT_CHARS,
        has_nested_quantifier=_has_nested_quantifier,
    )


def _p_bit_shift(v: Any, n: Any) -> int:
    return bit_shift(v, n, MAX_VALUE_BYTES * 8)


PRIMITIVES: dict[str, Callable[..., Any]] = {
    "str": coerce_str,
    "int": coerce_int,
    "bool": coerce_bool,
    "len": value_len,
    "if": if_value,
    "eq": eq_values,
    "not": not_value,
    "add": int_binop(lambda a, b: a + b),
    "sub": int_binop(lambda a, b: a - b),
    "mul": mul_int,
    "div": div_int,
    "mod": mod_int,
    "bit_and": int_binop(lambda a, b: a & b),
    "bit_or": int_binop(lambda a, b: a | b),
    "bit_xor": int_binop(lambda a, b: a ^ b),
    "bit_shift": _p_bit_shift,
    "now_unix": _p_now_unix,
    "now_iso": _p_now_iso,
    "random_int": _p_random_int,
    "regex_extract": _p_regex_extract,
    "regex_replace": _p_regex_replace,
    "base64_encode": base64_encode,
    "base64_decode": base64_decode,
    "url_encode": url_encode,
    "url_decode": url_decode,
    "hex_encode": hex_encode,
    "hex_decode": hex_decode,
    "utf8_encode": utf8_encode,
    "utf8_decode": utf8_decode,
    "json_encode": json_encode,
    "json_decode": json_decode,
    "dict_get": dict_get,
    "list_get": list_get,
    "list_len": list_len,
    "list_join": list_join,
    "url_join": url_join,
    "url_query": url_query,
    "concat": concat,
    "md5": md5,
    "sha1": sha1,
    "sha256": sha256,
    "hmac_sha256": hmac_sha256,
    "aes_cbc_encrypt": aes_cbc_encrypt,
    "aes_cbc_decrypt": aes_cbc_decrypt,
    "xor": xor,
}


# 求值引擎纯实现已抽至 ott_sdk.dsl_engine（Phase 3b-part47）；
# 本模块只留薄包装：引擎错误统一转为对外 DslError，
# 上限取本模块常量（不得放松，见 AGENTS.md 陷阱）。
_Budget = CallBudget


def _engine_limits() -> EngineLimits:
    return EngineLimits(
        max_value_bytes=MAX_VALUE_BYTES,
        max_depth=MAX_DEPTH,
        max_calls=MAX_CALLS,
        max_steps=MAX_STEPS,
        max_step_transfer_bytes=MAX_STEP_TRANSFER_BYTES,
        max_regex_calls=MAX_REGEX_CALLS,
    )


def _evaluate(expr: Any, budget: _Budget, depth: int = 0) -> Any:
    try:
        return evaluate_with_budget(expr, PRIMITIVES, budget, depth, _engine_limits())
    except DslEngineError:
        raise DslError from None


def evaluate(expr: Any) -> Any:
    """求值单个表达式树；字面量原样返回。

    生产路径经 run_steps（解释器 list_entries 内求值 steps），
    此函数仅供测试与调试。
    """
    try:
        return evaluate_expression(expr, PRIMITIVES, _engine_limits())
    except DslEngineError:
        raise DslError from None


_resolve_refs = resolve_refs


def run_steps(steps: Any, initial: Any = None) -> Any:
    """顺序管道：前一步输出作为后一步首参。返回末步结果。

    args 中的 ``{"ref": "body"}`` 引用对象被替换为 initial；该步不再
    前置首参（ref 显式声明了数据来源）。
    """
    try:
        return run_pipeline(steps, PRIMITIVES, initial, _engine_limits())
    except DslEngineError:
        raise DslError from None
