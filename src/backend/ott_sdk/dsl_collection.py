"""OTT SDK：L1.5 DSL 容器与 URL 拼装原语纯核心（Phase 3b-part45）。

边界与 ott_sdk.dsl_value / ott_sdk.dsl_encode / ott_sdk.dsl_hash
相同：仅标准库，无 Qt、无应用配置、无网络、无日志、
无时间/随机、无子进程、无 bs4、无 cryptography。本机原先在
``integration/ott_dsl.py`` 的容器原语（``_p_dict_get`` /
``_p_list_get`` / ``_p_list_len`` / ``_p_list_join``）与 URL
拼装原语（``_p_url_join`` / ``_p_url_query``），语义现收敛于此，
调用方只剩原语表装配与求值器。

有意保留的边界口径（改动任一条即改语义）：
- 容器与键/下标均严格守卫（复用 dsl_value 的 require_str /
  require_int）：dict 非 dict 报错、list 非 list 报错、键非 str
  报错、下标非 int 报错（bool 亦报错，因 require_int 排除 bool）。
- ``dict_get`` 缺省值直通：缺键时返回调用方传入的 default
  （缺省 None），不对缺省值做归一化。
- ``list_get`` 越界口径为闭区间外返回缺省值：下标 < 0 或
  >= len 时返回 default，不走 Python 负下标语义。
- ``list_join`` 的每一项均须为严格 str（原实现对每一项用
  require_str），非 str 项报错，不走宽松 coerce_str。
- ``url_join`` 即 ``urllib.parse.urljoin`` 原口径：相对路径
  按 RFC 合并，base 末段无斜杠时被替换，不做额外规范化。
- ``url_query`` 即 ``parse_qs`` 原口径：同名多值取首个；
  键不存在或值为空（parse_qs 默认丢弃空值）时返回空串，
  不返回 None、不抛错。
- 错误类型：本机统一抛 ``DslValueError``（复用 dsl_value 的
  错误；调用方求值器将其统一转为对外暴露的 ``DslError``，
  故 DSL 对外错误身份不变）。
"""

from __future__ import annotations

from typing import Any
from urllib.parse import parse_qs, urljoin, urlparse

from .dsl_value import DslValueError, require_int, require_str

__all__ = [
    "dict_get",
    "list_get",
    "list_join",
    "list_len",
    "url_join",
    "url_query",
]


def _require_dict(value: Any) -> dict:
    """严格 dict 守卫：非 dict 即报错（不做归一化）。"""
    if not isinstance(value, dict):
        raise DslValueError
    return value


def _require_list(value: Any) -> list:
    """严格 list 守卫：非 list 即报错（不做归一化）。"""
    if not isinstance(value, list):
        raise DslValueError
    return value


def dict_get(d: Any, key: Any, default: Any = None) -> Any:
    """dict 取值：键须为严格 str，缺键返回 default（缺省 None）。"""
    return _require_dict(d).get(require_str(key), default)


def list_get(lst: Any, i: Any, default: Any = None) -> Any:
    """list 取值：下标须为严格 int，越界（含负下标）返回 default。"""
    items, idx = _require_list(lst), require_int(i)
    return items[idx] if 0 <= idx < len(items) else default


def list_len(lst: Any) -> int:
    """list 长度：非 list 报错。"""
    return len(_require_list(lst))


# ADR-672：拼接结果长度是「项数 × 分隔符长」的乘积，两输入
# 各自在 1 MiB 值上限内也能乘出百 GB（探针 5 万项 × 2 万字
# 分隔符 = 10 亿字、1.8s；上限内极值约 26 万项 × 1 MiB）。
# 结果超值上限本就会被引擎拒绝，故拼接前按字符数预估、
# 超限直接报错，合法结果（≤1 MiB 字节 ⇒ ≤1 MiB 字符）不受影响。
MAX_LIST_JOIN_CHARS = 1_048_576


def list_join(lst: Any, sep: Any) -> str:
    """list 拼接：每一项均须为严格 str，分隔符须为严格 str。

    预估结果字符数超 ``MAX_LIST_JOIN_CHARS`` 在拼接前报错
    （ADR-672），不先物化再由引擎拒绝。
    """
    items, sep_s = _require_list(lst), require_str(sep)
    total = len(sep_s) * max(0, len(items) - 1)
    for x in items:
        total += len(require_str(x))
        if total > MAX_LIST_JOIN_CHARS:
            raise DslValueError
    return sep_s.join(items)


def url_join(base: Any, path: Any) -> str:
    """URL 合并：即 urljoin 原口径，base 与 path 均须为严格 str。

    ADR-724：结果超 DSL 值上限（1 MiB 字符）报错，不驻留巨串。
    """
    result = urljoin(require_str(base), require_str(path))
    if len(result) > MAX_LIST_JOIN_CHARS:
        raise DslValueError
    return result


# ADR-672：parse_qs 无字段数上限时 1 MiB 查询串可物化数十万
# 字段 dict；合法签名 URL 字段个位数，1024 留足余量。
MAX_URL_QUERY_FIELDS = 1024


def url_query(url: Any, key: Any) -> str:
    """URL 查询取值：同名多值取首个，缺键或空值返回空串。

    查询字段数超 ``MAX_URL_QUERY_FIELDS`` 报错（ADR-672），
    不整份物化字段 dict。
    """
    parsed = urlparse(require_str(url))
    try:
        fields = parse_qs(parsed.query, max_num_fields=MAX_URL_QUERY_FIELDS)
    except ValueError:
        raise DslValueError from None
    values = fields.get(require_str(key), [""])
    # ADR-724：单值超 DSL 值上限报错，不把巨串驻留进求值。
    if len(values[0]) > MAX_LIST_JOIN_CHARS:
        raise DslValueError
    return values[0]
