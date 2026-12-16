"""OTT SDK：外部 JSON 深度守卫纯核心（ADR-661/662）。

与 ``utils.safe_json`` 同口径的零依赖内联版（ott_sdk 不得导入
utils，见分层规则）：远端注册表 / manifest、脚本子进程 stdout、
DSL ``json_decode`` 的输入全部不可信，深嵌套使 ``json`` 抛
``RecursionError`` 而非 ``JSONDecodeError``，既有
``except ValueError`` 捕不住。预扫括号深度（字符串内括号不计、
转义引号不结束字符串），超过 ``MAX_JSON_DEPTH`` 即抛
``json.JSONDecodeError``，调用方既有解析失败处理原样生效；
解析期残余 ``RecursionError`` 同样转换。括号总数不超限时走
C 计数快路。值域同口径（ADR-662）：超 4300 位整数的裸
``ValueError`` 转 ``JSONDecodeError``，孤立代理换 U+FFFD。
"""

from __future__ import annotations

import json
import re
from typing import Any

__all__ = [
    "MAX_JSON_BYTES",
    "MAX_JSON_DEPTH",
    "bounded_json_loads",
    "json_depth_exceeds",
]

MAX_JSON_DEPTH = 256
# ADR-664：与 utils.file_read.MAX_LOCAL_JSON_BYTES 同值内联。
MAX_JSON_BYTES = 64 * 1024 * 1024

_TOKEN_RE = re.compile(r'"(?:\\[\s\S]|[^"\\])*"|[\[\]{}]')


# 孤立代理提示：\\uD800–\\uDFFF 转义（成对转义解析时已合并为
# 星平面字符，残留者必孤立）或原文已含代理码点（CESU-8 字节
# 解码）。无提示时整棵结果零遍历，正常 JSON 零额外成本。
_SURROGATE_HINT_RE = re.compile(r"\\u[dD][89a-fA-F][0-9a-fA-F]{2}|[\ud800-\udfff]")
_LONE_SURROGATE_RE = re.compile("[\ud800-\udfff]")


def _replace_lone_surrogates(value: Any) -> Any:
    """孤立代理一律换 U+FFFD（键与值、嵌套容器全覆盖）。

    无变化时原样返回同一对象（成对转义合并后的正常文本、
    字面 ``\\ud800`` 文本都不动）。深度已由预扫 bound 在
    ``MAX_JSON_DEPTH``，递归深度有界。
    """
    if isinstance(value, str):
        if _LONE_SURROGATE_RE.search(value):
            return _LONE_SURROGATE_RE.sub("\ufffd", value)
        return value
    if isinstance(value, list):
        items = [_replace_lone_surrogates(item) for item in value]
        if all(new is old for new, old in zip(items, value)):
            return value
        return items
    if isinstance(value, tuple):
        items = tuple(_replace_lone_surrogates(item) for item in value)
        if all(new is old for new, old in zip(items, value)):
            return value
        return items
    if isinstance(value, (set, frozenset)):
        # ADR-724：调用方钩子可注入 set 形态孤立代理。
        cleaned = {_replace_lone_surrogates(item) for item in value}
        return value if cleaned == value else type(value)(cleaned)
    if isinstance(value, dict):
        changed = False
        result: dict[Any, Any] = {}
        for key, item in value.items():
            new_key = _replace_lone_surrogates(key)
            new_item = _replace_lone_surrogates(item)
            changed = changed or new_key is not key or new_item is not item
            result[new_key] = new_item
        return result if changed else value
    return value


# ADR-724：与 utils.safe_json（ADR-723）同口径同步——
# limit 本身封顶，毒化 limit 不把深度守卫变无界。
_MAX_DEPTH_LIMIT_CAP = 4096


def _clean_depth_limit(limit: Any) -> int:
    """limit 清洗：只认非负真 int / 整数值 float 并封顶。

    字符串/容器/bool/NaN/inf/非整数回默认上限（守卫照常
    生效，不裸崩、不绕过）；负数回 0（任何嵌套都超限）。
    """
    if isinstance(limit, bool):
        return MAX_JSON_DEPTH
    if isinstance(limit, int):
        return min(max(limit, 0), _MAX_DEPTH_LIMIT_CAP)
    if (
        isinstance(limit, float)
        and limit == limit
        and abs(limit) != float("inf")
        and limit.is_integer()
    ):
        return min(max(int(limit), 0), _MAX_DEPTH_LIMIT_CAP)
    return MAX_JSON_DEPTH


def json_depth_exceeds(text: str, limit: int = MAX_JSON_DEPTH) -> bool:
    """预扫 JSON 括号深度是否超限（防深度炸弹触发 RecursionError）。

    ADR-724：bytes/bytearray 按 detect_encoding 解码后预扫
    （与 bounded_json_loads 同口径，不再裸崩）；非 str/bytes
    毒化输入回 True（拒绝口径）；limit 先清洗封顶，NaN/
    字符串 limit 不再绕过深检。
    """
    clean_limit = _clean_depth_limit(limit)
    if isinstance(text, (bytes, bytearray)):
        raw = bytes(text)
        try:
            text = raw.decode(json.detect_encoding(raw), errors="surrogatepass")
        except (UnicodeDecodeError, LookupError):
            return True
    if not isinstance(text, str):
        return True
    if text.count("[") + text.count("{") <= clean_limit:
        return False
    depth = 0
    for match in _TOKEN_RE.finditer(text):
        token = match.group()
        if token in "[{":
            depth += 1
            if depth > clean_limit:
                return True
        elif token in "]}":
            depth = max(depth - 1, 0)
    return False


_HOOK_KWARGS = frozenset(
    {"parse_int", "parse_float", "parse_constant", "object_hook", "object_pairs_hook"}
)


def _validate_load_kwargs(kwargs: dict[str, Any]) -> None:
    """解析钩子校验（ADR-724，与 utils.safe_json 同口径）。

    非 callable 钩子旧口径在 json 扫描器深处裸崩 TypeError；
    未知 kwarg / 非类型 cls 同理。校验在解析前，异常仍是
    TypeError（编程错误口径不变），只是不再半途崩。
    """
    for key, hook in kwargs.items():
        if key in _HOOK_KWARGS:
            if hook is not None and not callable(hook):
                raise TypeError(f"json {key} hook must be callable or None")
        elif key == "cls":
            if hook is not None and not (
                isinstance(hook, type) and issubclass(hook, json.JSONDecoder)
            ):
                raise TypeError("json cls must be a JSONDecoder subclass or None")
        else:
            raise TypeError(f"unexpected json loads keyword: {key!r}")


def bounded_json_loads(text: str | bytes | bytearray, **kwargs: Any) -> Any:
    """深度有界的 ``json.loads``：超限抛 ``JSONDecodeError``。"""
    _validate_load_kwargs(kwargs)
    if isinstance(text, (str, bytes, bytearray)) and len(text) > MAX_JSON_BYTES:
        # ADR-664：体量上限，与 utils.safe_json 同口径。
        raise json.JSONDecodeError(f"JSON exceeds {MAX_JSON_BYTES} bytes", "", 0)
    if isinstance(text, (bytes, bytearray)):
        raw = bytes(text)
        encoding = json.detect_encoding(raw)
        try:
            # surrogatepass：CESU-8 的代理编码解出孤立代理，
            # 随后统一换 U+FFFD（与 json.loads(bytes) 能解
            # CESU 的既有口径一致，只是结果不再带毒）。
            text = raw.decode(encoding, errors="surrogatepass")
        except UnicodeDecodeError as exc:
            # 非法字节（远端回 GBK 错误页等）此前抛
            # UnicodeDecodeError，只捕 JSONDecodeError 的
            # 调用方捕不住；统一成解析失败（ADR-662）。
            raise json.JSONDecodeError(
                f"JSON bytes are not valid {encoding}: {exc.reason}", "", 0
            ) from None
    if not isinstance(text, str):
        raise TypeError(
            f"the JSON object must be str, bytes or bytearray, "
            f"not {type(text).__name__}"
        )
    if json_depth_exceeds(text):
        raise json.JSONDecodeError(
            f"JSON nesting exceeds {MAX_JSON_DEPTH} levels", text, 0
        )
    has_caller_hook = any(kwargs.get(key) is not None for key in _HOOK_KWARGS)
    if "parse_int" not in kwargs:

        def _parse_int(digits: str) -> int:
            # 超 Python 整数位数上限（4300 位）时 int() 抛裸
            # ValueError 而非 JSONDecodeError，调用方既有
            # except JSONDecodeError 捕不住（ADR-662）。
            try:
                return int(digits)
            except ValueError:
                raise json.JSONDecodeError(
                    "JSON integer exceeds the digit limit", text, 0
                ) from None

        kwargs["parse_int"] = _parse_int
    try:
        result = json.loads(text, **kwargs)
    except RecursionError:
        raise json.JSONDecodeError(
            f"JSON nesting exceeds {MAX_JSON_DEPTH} levels", text, 0
        ) from None
    # ADR-724：调用方钩子可注入孤立代理（原文无提示也驻留），
    # 带钩子时无条件遍历替换；钩子造深嵌套爆栈转解析失败。
    if _SURROGATE_HINT_RE.search(text) or has_caller_hook:
        try:
            result = _replace_lone_surrogates(result)
        except RecursionError:
            raise json.JSONDecodeError(
                f"JSON nesting exceeds {MAX_JSON_DEPTH} levels", text, 0
            ) from None
    return result
