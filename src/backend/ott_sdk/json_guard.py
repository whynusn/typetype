"""OTT SDK：外部 JSON 深度守卫纯核心（ADR-661）。

与 ``utils.safe_json`` 同口径的零依赖内联版（ott_sdk 不得导入
utils，见分层规则）：远端注册表 / manifest、脚本子进程 stdout、
DSL ``json_decode`` 的输入全部不可信，深嵌套使 ``json`` 抛
``RecursionError`` 而非 ``JSONDecodeError``，既有
``except ValueError`` 捕不住。预扫括号深度（字符串内括号不计、
转义引号不结束字符串），超过 ``MAX_JSON_DEPTH`` 即抛
``json.JSONDecodeError``，调用方既有解析失败处理原样生效；
解析期残余 ``RecursionError`` 同样转换。括号总数不超限时走
C 计数快路。
"""

from __future__ import annotations

import json
import re
from typing import Any

__all__ = ["MAX_JSON_DEPTH", "bounded_json_loads", "json_depth_exceeds"]

MAX_JSON_DEPTH = 256

_TOKEN_RE = re.compile(r'"(?:\\[\s\S]|[^"\\])*"|[\[\]{}]')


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
    if isinstance(text, (bytes, bytearray)):
        text = bytes(text).decode(json.detect_encoding(bytes(text)))
    if not isinstance(text, str):
        raise TypeError(
            f"the JSON object must be str, bytes or bytearray, "
            f"not {type(text).__name__}"
        )
    if json_depth_exceeds(text):
        raise json.JSONDecodeError(
            f"JSON nesting exceeds {MAX_JSON_DEPTH} levels", text, 0
        )
    try:
        return json.loads(text, **kwargs)
    except RecursionError:
        raise json.JSONDecodeError(
            f"JSON nesting exceeds {MAX_JSON_DEPTH} levels", text, 0
        ) from None
