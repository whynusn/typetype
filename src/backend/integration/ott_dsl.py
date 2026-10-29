"""OTT L1.5 受限 DSL 纯函数求值器。

安全红线：客户端从网络订阅的一切内容均无任意代码执行。表达式树仅
白名单原语，资源上限硬约束（深度/调用/值大小/步数），异常统一
DslError 不暴露细节。全部原语为纯函数、无状态、无 I/O 副作用；
正则与加密原语仅做计算，网络仅由规则 request 声明发生。

用法：
    steps = [{"fn": "utf8_encode", "args": ["文本"]},
             {"fn": "sha256", "args": []}]
    run_steps(steps)  # 前一步输出作为后一步首参
"""

from __future__ import annotations

import json
import random
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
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
    not_value,
    require_bytes,
    require_int,
    require_str,
    value_bytes,
    value_len,
)
from .regex_worker import (
    REGEX_WORKER_MAX_INPUT_CHARS as REGEX_MAX_INPUT_CHARS,
)
from .regex_worker import (
    _has_nested_quantifier,
)

MAX_VALUE_BYTES = 1_048_576
MAX_DEPTH = 32
MAX_CALLS = 1000
MAX_STEPS = 8
MAX_STEP_TRANSFER_BYTES = 2 * 1_048_576
# ReDoS 防护（安全红线 3）：正则输入截断 ≤10KB（常量由 regex_worker 导出）；
# 子进程执行 + 1s 硬超时。常量与子进程调度统一归本模块（低层），
# L1 解释器（ott_rule_interpreter）import 复用，避免重复定义。
REGEX_TIMEOUT_S = 1.0
REGEX_WORKER_PATH = Path(__file__).with_name("regex_worker.py")


def _run_regex(payload: dict) -> dict | None:
    """子进程执行 regex_worker；超时/启动失败/非 JSON 输出返回 None。

    供本模块正则原语与 L1 解释器（_extract_regex）复用的唯一子进程通道。
    """
    try:
        proc = subprocess.run(
            [sys.executable, str(REGEX_WORKER_PATH)],
            input=json.dumps(payload).encode("utf-8"),
            capture_output=True,
            timeout=REGEX_TIMEOUT_S,
        )
    except (subprocess.TimeoutExpired, OSError):
        return None
    if proc.returncode != 0:
        return None
    try:
        result = json.loads(proc.stdout)
    except (json.JSONDecodeError, ValueError):
        return None
    if not isinstance(result, dict) or not result.get("ok"):
        return None
    return result


class DslError(Exception):
    """统一求值错误，不暴露实现细节。"""


# 值类型归一化与基础算术纯实现已抽至 ott_sdk.dsl_value
# （Phase 3b-part42）；本模块只留旧私有名为薄转发别名
# 与一位移上限薄壳：位移上限取 MAX_VALUE_BYTES * 8，属本模块常量。
_t_str = require_str
_t_bytes = require_bytes
_t_int = require_int
_p_str = coerce_str
_p_int = coerce_int
_p_bool = coerce_bool
_p_len = value_len
_p_if = if_value
_p_eq = eq_values
_p_not = not_value
_bin_int = int_binop
_p_div = div_int
_p_mod = mod_int
_value_bytes = value_bytes


def _p_bit_shift(v: Any, n: Any) -> int:
    return bit_shift(v, n, MAX_VALUE_BYTES * 8)


def _p_now_unix() -> int:
    return int(time.time())


def _p_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _p_random_int(min_v: Any, max_v: Any) -> int:
    lo, hi = _t_int(min_v), _t_int(max_v)
    if lo > hi:
        raise DslError
    return random.randint(lo, hi)


def _regex_worker(
    pattern: str, text: str, op: str = "search", repl: str = ""
) -> str | None:
    if len(pattern) > REGEX_MAX_INPUT_CHARS or len(text) > REGEX_MAX_INPUT_CHARS:
        return None
    if _has_nested_quantifier(pattern):
        return None
    result = _run_regex({"op": op, "pattern": pattern, "text": text, "repl": repl})
    if result is None:
        return None
    content = result.get("content")
    return content if isinstance(content, str) else None


def _p_regex_extract(text: Any, pattern: Any) -> str:
    text_s, pattern_s = _t_str(text), _t_str(pattern)
    result = _regex_worker(pattern_s, text_s)
    return result if result is not None else ""


def _p_regex_replace(text: Any, pattern: Any, repl: Any) -> str:
    text_s, pattern_s, repl_s = _t_str(text), _t_str(pattern), _t_str(repl)
    result = _regex_worker(pattern_s, text_s, op="replace", repl=repl_s)
    return result if result is not None else text_s


# 编解码原语纯实现已抽至 ott_sdk.dsl_encode
# （Phase 3b-part43）；本模块只留旧私有名为薄转发别名。
_p_base64_encode = base64_encode
_p_base64_decode = base64_decode
_p_url_encode = url_encode
_p_url_decode = url_decode
_p_hex_encode = hex_encode
_p_hex_decode = hex_decode
_p_utf8_encode = utf8_encode
_p_utf8_decode = utf8_decode
_p_json_encode = json_encode
_p_json_decode = json_decode


# 容器与 URL 拼装原语纯实现已抽至 ott_sdk.dsl_collection
# （Phase 3b-part45）；本模块只留旧私有名为薄转发别名。
_p_dict_get = dict_get
_p_list_get = list_get
_p_list_len = list_len
_p_list_join = list_join
_p_url_join = url_join
_p_url_query = url_query


_p_concat = concat


# 哈希原语纯实现已抽至 ott_sdk.dsl_hash
# （Phase 3b-part44）；本模块只留旧私有名为薄转发别名。
_p_md5 = md5
_p_sha1 = sha1
_p_sha256 = sha256
_p_hmac_sha256 = hmac_sha256


# AES-CBC 原语纯实现已抽至 ott_sdk.dsl_crypto
# （Phase 3b-part46）；本模块只留旧私有名为薄转发别名。
# 注意：原实现 key/iv 长度非法时抛 DslError，本机抛
# DslValueError；经求值器 _evaluate 统一转换后，对外仍是
# DslError，故 DSL 对外错误身份不变。
_p_aes_cbc_encrypt = aes_cbc_encrypt
_p_aes_cbc_decrypt = aes_cbc_decrypt


# 异或原语纯实现已抽至 ott_sdk.dsl_hash
# （Phase 3b-part44）；本模块只留旧私有名为薄转发别名。
_p_xor = xor


PRIMITIVES: dict[str, Callable[..., Any]] = {
    "str": _p_str,
    "int": _p_int,
    "bool": _p_bool,
    "len": _p_len,
    "if": _p_if,
    "eq": _p_eq,
    "not": _p_not,
    "add": _bin_int(lambda a, b: a + b),
    "sub": _bin_int(lambda a, b: a - b),
    "mul": _bin_int(lambda a, b: a * b),
    "div": _p_div,
    "mod": _p_mod,
    "bit_and": _bin_int(lambda a, b: a & b),
    "bit_or": _bin_int(lambda a, b: a | b),
    "bit_xor": _bin_int(lambda a, b: a ^ b),
    "bit_shift": _p_bit_shift,
    "now_unix": _p_now_unix,
    "now_iso": _p_now_iso,
    "random_int": _p_random_int,
    "regex_extract": _p_regex_extract,
    "regex_replace": _p_regex_replace,
    "base64_encode": _p_base64_encode,
    "base64_decode": _p_base64_decode,
    "url_encode": _p_url_encode,
    "url_decode": _p_url_decode,
    "hex_encode": _p_hex_encode,
    "hex_decode": _p_hex_decode,
    "utf8_encode": _p_utf8_encode,
    "utf8_decode": _p_utf8_decode,
    "json_encode": _p_json_encode,
    "json_decode": _p_json_decode,
    "dict_get": _p_dict_get,
    "list_get": _p_list_get,
    "list_len": _p_list_len,
    "list_join": _p_list_join,
    "url_join": _p_url_join,
    "url_query": _p_url_query,
    "concat": _p_concat,
    "md5": _p_md5,
    "sha1": _p_sha1,
    "sha256": _p_sha256,
    "hmac_sha256": _p_hmac_sha256,
    "aes_cbc_encrypt": _p_aes_cbc_encrypt,
    "aes_cbc_decrypt": _p_aes_cbc_decrypt,
    "xor": _p_xor,
}


# 求值引擎纯实现已抽至 ott_sdk.dsl_engine（Phase 3b-part47）；
# 本模块只留旧私有名为薄包装：引擎错误统一转为对外 DslError，
# 上限取本模块常量（不得放松，见 AGENTS.md 陷阱）。
_Budget = CallBudget


def _engine_limits() -> EngineLimits:
    return EngineLimits(
        max_value_bytes=MAX_VALUE_BYTES,
        max_depth=MAX_DEPTH,
        max_calls=MAX_CALLS,
        max_steps=MAX_STEPS,
        max_step_transfer_bytes=MAX_STEP_TRANSFER_BYTES,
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
