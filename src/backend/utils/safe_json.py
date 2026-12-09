"""外部 JSON 解析单点：嵌套深度有界（ADR-661）。

配置 / 历史 / 状态文件、远端注册表 / manifest / HTTP 响应、
导入文件、子进程 stdout 里的 JSON 全部不可信。Python 的
``json`` C 扫描器对深嵌套（实测约 2 万层）抛 ``RecursionError``
而非 ``JSONDecodeError``：各处既有 ``except (JSONDecodeError,
OSError)`` / ``except ValueError`` 都捕不住，配置含深嵌套时
启动即崩、远端一份深嵌套注册表即可打崩发现页。深度在
1000–5000 层时解析虽成功，下游 ``copy.deepcopy`` / 递归校验
同样会爆栈。

收敛到本叶子模块，任何层可导入（``ott_sdk`` 零依赖纯核心
除外，其内部同口径内联于 ``ott_sdk.json_guard``，见 ADR-661）：

- ``bounded_json_loads`` / ``bounded_json_load``：预扫括号深度，
  超过 ``MAX_JSON_DEPTH``（与 ott_sdk 规则响应既有上限同值
  256）即抛 ``json.JSONDecodeError``——既有调用方的损坏文件 /
  解析失败处理原样生效，不新增异常类型。预扫忽略字符串内
  括号与转义引号；括号总数不超限时走 C 计数快路，不逐字扫。
- 解析期残余 ``RecursionError``（如 parse 钩子递归）同样转
  ``JSONDecodeError``。
- ``bytes`` / ``bytearray`` 输入按 ``json.detect_encoding``
  解码，与 ``json.loads(bytes)`` 既有口径一致；非法类型仍抛
  ``TypeError``，不掩盖编程错误。
"""

from __future__ import annotations

import json
import re
from typing import Any

__all__ = [
    "MAX_JSON_DEPTH",
    "bounded_json_load",
    "bounded_json_loads",
    "json_depth_exceeds",
]

MAX_JSON_DEPTH = 256

# 字符串整体跳过（括号不计深度），其余只认结构括号。
_TOKEN_RE = re.compile(r'"(?:\\[\s\S]|[^"\\])*"|[\[\]{}]')


def json_depth_exceeds(text: str, limit: int = MAX_JSON_DEPTH) -> bool:
    """预扫 JSON 括号深度是否超限（字符串内括号不计）。"""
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


def bounded_json_load(fp: Any, **kwargs: Any) -> Any:
    """深度有界的 ``json.load``：读全文后走 ``bounded_json_loads``。"""
    return bounded_json_loads(fp.read(), **kwargs)
