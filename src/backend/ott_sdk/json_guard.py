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


def json_depth_exceeds(text: str, limit: int = MAX_JSON_DEPTH) -> bool:
    """预扫 JSON 括号深度是否超限（防深度炸弹触发 RecursionError）。"""
    if text.count("[") + text.count("{") <= limit:
        return False
    depth = 0
    for match in _TOKEN_RE.finditer(text):
        token = match.group()
        if token in "[{":
            depth += 1
            if depth > limit:
                return True
        elif token in "]}":
            depth = max(depth - 1, 0)
    return False


def bounded_json_loads(text: str | bytes | bytearray, **kwargs: Any) -> Any:
    """深度有界的 ``json.loads``：超限抛 ``JSONDecodeError``。"""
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
    if _SURROGATE_HINT_RE.search(text):
        result = _replace_lone_surrogates(result)
    return result
