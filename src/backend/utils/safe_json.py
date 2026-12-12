"""外部 JSON 解析单点：嵌套深度有界（ADR-661）+ 值域收口（ADR-662）。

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
- 值域（ADR-662）：超 Python 整数位数上限（4300 位）的整数
  使 ``int()`` 抛裸 ``ValueError`` 而非 ``JSONDecodeError``，
  默认 ``parse_int`` 统一转 ``JSONDecodeError``（调用方自带
  ``parse_int`` 时不干预）；字符串里的孤立代理（``\\ud800``
  转义 / CESU-8 字节）一律换 U+FFFD——孤立代理 UTF-8 编码
  必崩，下游哈希 / 落盘 / 导出逐个抛 ``UnicodeEncodeError``。
  无代理提示时零遍历，成对转义（星平面字符）与字面
  ``\\ud800`` 文本不动。
- ``bytes`` / ``bytearray`` 输入按 ``json.detect_encoding``
  解码，与 ``json.loads(bytes)`` 既有口径一致；非法类型仍抛
  ``TypeError``，不掩盖编程错误。
"""

from __future__ import annotations

import json
import re
from typing import Any

from .file_read import (
    MAX_LOCAL_JSON_BYTES,
    FileTooLargeError,
    read_stream_limited,
)

__all__ = [
    "MAX_JSON_DEPTH",
    "MAX_LOCAL_JSON_BYTES",
    "bounded_json_load",
    "bounded_json_loads",
    "clean_bounded_json_value",
    "json_depth_exceeds",
]

MAX_JSON_DEPTH = 256

# 字符串整体跳过（括号不计深度），其余只认结构括号。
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


# ADR-723：limit 本身封顶，毒化 limit 不把深度守卫变无界。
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
    """预扫 JSON 括号深度是否超限（字符串内括号不计）。

    ADR-723：bytes/bytearray 按 detect_encoding 解码后预扫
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
    """解析钩子校验（ADR-723）：spawn/解析前拒绝毒化钩子。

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
    if isinstance(text, (str, bytes, bytearray)) and len(text) > MAX_LOCAL_JSON_BYTES:
        # ADR-664：体量上限。输入虽已在内存，超限 JSON 的解析
        # 结果放大数倍；本地文件面由 file_read 先行拦截，此处
        # 兜住一切已物化输入（导入 / 缓存 / 远端同口径）。
        raise json.JSONDecodeError(f"JSON exceeds {MAX_LOCAL_JSON_BYTES} bytes", "", 0)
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
    # ADR-723：调用方钩子可注入孤立代理（原文无提示也驻留），
    # 带钩子时无条件遍历替换；钩子造深嵌套爆栈转解析失败。
    if _SURROGATE_HINT_RE.search(text) or has_caller_hook:
        try:
            result = _replace_lone_surrogates(result)
        except RecursionError:
            raise json.JSONDecodeError(
                f"JSON nesting exceeds {MAX_JSON_DEPTH} levels", text, 0
            ) from None
    return result


def bounded_json_load(fp: Any, **kwargs: Any) -> Any:
    """深度有界的 ``json.load``：有界读全文后走 loads（ADR-664）。

    全部 JSON store（配置 / 历史 / 状态 / 快照 / 缓存）经此
    单点，本地文件不再无上限全量读；超限转 ``JSONDecodeError``
    使既有损坏文件处理原样吸收。"""
    _validate_load_kwargs(kwargs)
    if not callable(getattr(fp, "read", None)):
        raise TypeError("bounded_json_load fp must have a callable read()")
    try:
        raw = read_stream_limited(fp, MAX_LOCAL_JSON_BYTES)
    except FileTooLargeError:
        raise json.JSONDecodeError(
            f"JSON exceeds {MAX_LOCAL_JSON_BYTES} bytes", "", 0
        ) from None
    return bounded_json_loads(raw, **kwargs)


# ADR-713：已物化 JSON 值的驻留形状上限。前向兼容的未知键
# （如 config.json ui 段）此前原样保留：十万字字符串、五千键、
# 三百层嵌套随每次保存写回驻留。清洗全有全无——任一处超界
# 整值拒绝（回 None 哨兵由调用方丢弃该键），不截断（截断的
# 值是另一个值）。界取合法量级数十倍以上，正常值逐字不变。
# RinUI vendored 侧同口径内联一份（不 import backend），改界
# 两处同步。
_BOUNDED_MAX_DEPTH = 8
_BOUNDED_MAX_NODES = 1024
_BOUNDED_MAX_ITEMS = 256
_BOUNDED_MAX_STR_CHARS = 4096
_BOUNDED_MAX_KEY_CHARS = 128
_BOUNDED_MAX_NUMBER = 10**15


def clean_bounded_json_value(value: Any) -> Any:
    """有界 JSON 值清洗：合法回深拷贝，毒化/超界回 ``None``。

    只认 JSON 形状（dict[str, …]/list/str/int/float/bool/None）；
    float 须有限、数值绝对值 ≤10^15（与 ADR-705 计数同界）。
    注意合法值本身为 None 时与拒绝同形——调用方对未知键
    丢弃 None 值键无语义损失（缺省即未设置）。ADR-723：
    孤立代理（值或键）整值拒绝不驻留；标量只认精确类型
    （str/int/float 子类冒充拒绝），容器深拷贝断别名。
    """
    nodes = 0

    def clean(item: Any, depth: int) -> Any:
        nonlocal nodes
        nodes += 1
        if nodes > _BOUNDED_MAX_NODES or depth > _BOUNDED_MAX_DEPTH:
            raise ValueError
        if item is None or isinstance(item, bool):
            return item
        if type(item) is str:
            if len(item) > _BOUNDED_MAX_STR_CHARS or _LONE_SURROGATE_RE.search(item):
                raise ValueError
            return item
        if type(item) is int:
            if abs(item) > _BOUNDED_MAX_NUMBER:
                raise ValueError
            return item
        if type(item) is float:
            if item != item or item in (float("inf"), float("-inf")):
                raise ValueError
            if abs(item) > _BOUNDED_MAX_NUMBER:
                raise ValueError
            return item
        if isinstance(item, list):
            if len(item) > _BOUNDED_MAX_ITEMS:
                raise ValueError
            return [clean(child, depth + 1) for child in item]
        if isinstance(item, dict):
            if len(item) > _BOUNDED_MAX_ITEMS:
                raise ValueError
            result: dict[str, Any] = {}
            for key, child in item.items():
                if (
                    type(key) is not str
                    or len(key) > _BOUNDED_MAX_KEY_CHARS
                    or _LONE_SURROGATE_RE.search(key)
                ):
                    raise ValueError
                result[key] = clean(child, depth + 1)
            return result
        raise ValueError

    try:
        return clean(value, 0)
    except (ValueError, RecursionError):
        return None
