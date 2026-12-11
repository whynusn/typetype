"""OTT SDK：L1 执行管线纯核心（Phase 3b-part4）。

边界与 ott_sdk.rule 相同：仅标准库，无 Qt、无应用配置、无
网络（含 DNS 解析）、无日志、无 httpx、无 bs4、无子进程、
无 DSL 求值。

本机原先在 ``integration/ott_rule_interpreter.py`` 的
``OttRuleInterpreter`` 方法里，语义现收敛于此，调用方只剩
“网络 / DNS pin / DSL 求值 / 正则子进程 / bs4 / 时间戳与
normalize_summary 拼装”的薄壳。

本批只抽“校验 → 规划 → 解析 → 身份”四段纯逻辑，尚未把
“校验 → 确认（TOFU）→ 受限执行”串成单一管线对象——那是
3b 下一批的事；本机函数即那一步的输入构件。

仍留在解释器（不在此）：
- ``validate_url`` / ``_resolve_host`` / ``_url_dns_failed`` /
  ``_pin_url``：DNS 与请求时重解析，属网络层（``_url_dns_failed``
  的纯分类段已抽至 ``ott_sdk.url.dns_failure_host``，Phase
  3b-part10）。
- ``_build_request_body`` 的 DSL 求值分支：``run_steps`` 属
  执行层；本机只提供它调用的 ``normalize_request_body``。
- ``_fetch``：httpx 抓取属执行层；流式截断已抽至本机
  ``accumulate_response_text``（Phase 3b-part14）。
- ``_build_entry`` 的时间戳本身：调用方在调用本机
  ``build_entry`` 前生成 ``fetched_at`` 并注入（Phase
  3b-part12 起，拼装本身已是纯函数，时间获取仍在调用方）。
- ``list_entries`` 的抓取循环本身：分页 URL 模板替换后仍须
  逐页 ``validate_url``（DNS），故循环留在解释器；本机只
  提供循环消费的 ``PaginationPlan``。

不变式（自原实现逐条保留，改动任一条即改语义）：
- 规则形态校验顺序：request/extract 非 dict → 拒绝；
  ``steps`` 与 ``transform``/``replace`` 并存 → 拒绝；
  ``rights.min_api_level`` 非 int 或高于客户端 API level →
  拒绝；``rights`` 非 dict 时跳过该项检查（原实现
  ``isinstance(rights, dict)`` 守卫）。
- 方法归一化：``request.method`` 缺省 GET；大小写归一后
  非 GET/POST → GET（原实现先 ``.upper()`` 再回落，故非
  字符串 method 与原实现一样抛 AttributeError，不在此吞掉）。
- 请求头归一化：缺失或非 dict → ``{}``。
- 分页规划：``param`` 缺省 ``"page"``，非字符串或空串 →
  ``"page"``；``start``/``step``/``max_pages`` 经
  ``parse_page_int`` 安全解析（bool 非法、抛错吸收为
  None），任一非法 → 整个规划失败（调用方拒绝整条规则）；
  有效页数 = ``min(调用方 max_pages, 规则 max_pages, 20)``；
  ``step <= 0`` 归一为 1（防同 URL 重复请求）。
- 请求体归一化：str/bytes 直传；dict/list → JSON 序列化
  （失败返回 None）；int/float/bool → 字符串化；其余
  （含 None）→ None。
- 响应解析：JSON 深度超限 → ``[]``；JSON 数组直返；含
  ``entries``/``items``/``data``/``results``/``list`` 键的
  对象取第一个为列表的键；单条对象包装为单元素列表；
  非 JSON → ``[]``（调用方按 HTML/text 处理为无条目而非
  抛错；原实现解析失败后 ``data`` 为 None 落到末尾返回
  ``[]``）。
- entry 身份：``entry_id`` = sha256(content) 前 16 hex，
  不掺 page（同内容多页不得产生不同 entry_id，否则联邦
  去重失效）；``revision_id`` = sha256(``f"{url}:{page}"``)
  前 12 hex，掺 page（同内容不同页 = 新修订）。
- 标题回退：``title`` 为空且 ``content`` 非空 →
  ``content[:60]``。
- authority 解析：非空 ``authority`` 直用（同时作
  ``source_key``）；为空回退 ``f"rule:{rule_id}"``。
- 来源元数据：``source_label`` = ``rule.label`` 或
  ``rule_id``；``tags`` 非列表 → ``[]``。
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from typing import Any

from .json_guard import bounded_json_loads
from .limits import (
    MAX_EXTRACT_SPEC_CHARS,
    MAX_HEADER_CHARS,
    MAX_REPLACE_CHARS,
    MAX_RULE_EXTRACT_FIELDS,
    MAX_RULE_HEADERS,
    MAX_RULE_REPLACE_ENTRIES,
    MAX_RULE_TRANSFORMS,
)
from .normalize import normalize_summary
from .rule import parse_page_int

# ---------------------------------------------------------------------------
# 规则形态校验（list_entries 前置拒绝，顺序即原实现顺序）
# ---------------------------------------------------------------------------


def check_rule_shape(rule: Any, api_level: int) -> str | None:
    """校验规则形态，返回拒绝原因码，通过返回 None。

    原因码：``not_a_rule``（rule 非 dict）、
    ``bad_request_or_extract``（request/extract 非 dict，或
    extract/transform/replace/headers 内嵌类型非法——此前
    非 str spec、非 dict replace 会在执行中途抛 AttributeError
    穿透刷新）、``steps_and_transform``（steps 与
    transform/replace 并存）、``rule_too_large``（ADR-671：
    extract 字段/transform/replace/headers 超
    ``ott_sdk.limits`` 上限，执行放大与 manifest 字节数
    不成比例，整条拒绝不静默截断）、``api_level``
    （rights.min_api_level 非 int 或高于客户端）。
    调用方对任一原因码均返回 ``[]``（规则配置非法），与原
    实现逐分支返回 ``[]`` 等价；DNS 失败的 None 分支不在此，
    它发生在 URL 校验之后，由调用方单独处理。
    """
    if not isinstance(rule, dict):
        return "not_a_rule"

    request_spec = rule.get("request") or {}
    extract_spec = rule.get("extract") or {}
    if not isinstance(request_spec, dict) or not isinstance(extract_spec, dict):
        return "bad_request_or_extract"

    transforms = rule.get("transform") or []
    replace_map = rule.get("replace") or {}
    steps = rule.get("steps")
    if steps is not None and (transforms or replace_map):
        return "steps_and_transform"

    # ADR-671：内嵌集合类型与规模。类型非法此前不在此拒绝，
    # 而是执行中途崩（extract 值非 str 时 spec.strip、
    # replace 非 dict 时 .items）；规模超限整条拒绝。
    if len(extract_spec) > MAX_RULE_EXTRACT_FIELDS:
        return "rule_too_large"
    for key, spec in extract_spec.items():
        if not isinstance(key, str) or not isinstance(spec, str):
            return "bad_request_or_extract"
        if len(spec) > MAX_EXTRACT_SPEC_CHARS:
            return "rule_too_large"
    if not isinstance(transforms, list) or not all(
        isinstance(t, str) for t in transforms
    ):
        return "bad_request_or_extract"
    if len(transforms) > MAX_RULE_TRANSFORMS:
        return "rule_too_large"
    if not isinstance(replace_map, dict) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in replace_map.items()
    ):
        return "bad_request_or_extract"
    if len(replace_map) > MAX_RULE_REPLACE_ENTRIES or any(
        len(k) > MAX_REPLACE_CHARS or len(v) > MAX_REPLACE_CHARS
        for k, v in replace_map.items()
    ):
        return "rule_too_large"
    headers = request_spec.get("headers")
    if isinstance(headers, dict):
        if len(headers) > MAX_RULE_HEADERS:
            return "rule_too_large"
        for name, value in headers.items():
            if not isinstance(name, str) or not isinstance(value, str):
                return "bad_request_or_extract"
            if len(name) > MAX_HEADER_CHARS or len(value) > MAX_HEADER_CHARS:
                return "rule_too_large"

    rights = rule.get("rights") or {}
    if isinstance(rights, dict):
        min_level = rights.get("min_api_level", 1)
        if not isinstance(min_level, int) or min_level > api_level:
            return "api_level"

    return None


# ---------------------------------------------------------------------------
# 请求归一化（方法 / 请求头 / 请求体）
# ---------------------------------------------------------------------------


def normalize_request_method(request_spec: dict) -> str:
    """方法归一化：缺省 GET，大小写归一后非 GET/POST → GET。"""
    method = request_spec.get("method", "GET").upper()
    if method not in ("GET", "POST"):
        method = "GET"
    return method


def normalize_request_headers(request_spec: dict) -> dict:
    """请求头归一化：缺失或非 dict → {}。"""
    headers = request_spec.get("headers") or {}
    if not isinstance(headers, dict):
        headers = {}
    return headers


def normalize_request_body(value: Any) -> str | bytes | None:
    """将 body 值规范化为可发送的 str/bytes；不支持类型返回 None。"""
    if value is None:
        return None
    if isinstance(value, (str, bytes)):
        return value
    if isinstance(value, (dict, list)):
        try:
            # ADR-660：allow_nan=False 拒绝把 NaN/Infinity 写成非标准 JSON。
            return json.dumps(value, ensure_ascii=False, allow_nan=False)
        except (TypeError, ValueError):
            return None
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return str(value) if math.isfinite(value) else None
    return None


# ---------------------------------------------------------------------------
# 分页规划
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PaginationPlan:
    """分页执行计划（纯数据，循环本身仍在解释器，因逐页 URL 须重校验）。"""

    page_param: str
    page_start: int
    page_step: int
    effective_max_pages: int


def plan_pagination(pagination: Any, max_pages: int) -> PaginationPlan | None:
    """由规则 pagination 与调用方 max_pages 得出分页计划。

    任一分页整数非法 → 返回 None（调用方拒绝整条规则）。
    非 dict 的 pagination 一律取缺省（param/start/step/max_pages
    均回落调用方值），与原实现 ``isinstance(pagination, dict)``
    三元守卫一致。
    """
    page_param = (
        pagination.get("param", "page") if isinstance(pagination, dict) else "page"
    )
    if not isinstance(page_param, str) or not page_param:
        page_param = "page"
    page_start = (
        parse_page_int(pagination.get("start", 1))
        if isinstance(pagination, dict)
        else 1
    )
    page_step = (
        parse_page_int(pagination.get("step", 1)) if isinstance(pagination, dict) else 1
    )
    rule_max_pages = (
        parse_page_int(pagination.get("max_pages", max_pages))
        if isinstance(pagination, dict)
        else max_pages
    )
    if page_start is None or page_step is None or rule_max_pages is None:
        return None
    effective_max_pages = min(int(max_pages), int(rule_max_pages), 20)
    if page_step <= 0:
        # 不可信 manifest 可能声明 step=0：page 永不前进，循环只会被
        # MAX_TOTAL_ENTRIES 截断 → 同 URL 重复请求。归一到 1。
        page_step = 1
    return PaginationPlan(
        page_param=page_param,
        page_start=page_start,
        page_step=page_step,
        effective_max_pages=effective_max_pages,
    )


# ---------------------------------------------------------------------------
# 响应解析
# ---------------------------------------------------------------------------


def parse_response_items(text: str) -> list[Any]:
    """解析响应为条目列表。JSON 数组或含 entries/items 键的对象优先。"""
    # 尝试 JSON
    try:
        data = bounded_json_loads(text)
    except (ValueError, TypeError):
        data = None

    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("entries", "items", "data", "results", "list"):
            if isinstance(data.get(key), list):
                return data[key]
        # 单条对象包装为列表
        return [data]
    return []


# ---------------------------------------------------------------------------
# 流式响应截断（Phase 3b-part14：原 OttRuleInterpreter._fetch 内循环）
# ---------------------------------------------------------------------------


def accumulate_response_text(chunks: Any, max_bytes: int) -> str:
    """按 max_bytes 上限累积流式文本块（纯函数，不做网络）。

    原实现逐条保留：空块跳过；剩余量 = max_bytes - 已累积长度，
    剩余 ≤ 0 即停；块长超剩余时只取前剩余部分并停；否则整块累积。
    不依赖 content-length 头（chunked 传输可绕过该检查），与原
    ``_fetch`` 的边读边截断语义一致；httpx 请求与 DNS pin 仍在
    调用方（执行层），不在此。
    """
    accumulated: list[str] = []
    total = 0
    for chunk in chunks:
        if not chunk:
            continue
        remaining = max_bytes - total
        if remaining <= 0:
            break
        if len(chunk) > remaining:
            accumulated.append(chunk[:remaining])
            break
        accumulated.append(chunk)
        total += len(chunk)
    return "".join(accumulated)


# ---------------------------------------------------------------------------
# entry 纯构件（标题 / 身份 / authority / 来源元数据）
# ---------------------------------------------------------------------------


def entry_title(extracted: dict[str, str]) -> str:
    """标题回退：title 为空且 content 非空 → content 前 60 字。

    ADR-707：提取结果毒化时 title/content 可能是容器——只认 str，
    非 str 归空串走回退，不把容器原样进 entry 标题。
    """
    title = extracted.get("title", "")
    content = extracted.get("content", "")
    if not isinstance(title, str):
        title = ""
    if not isinstance(content, str):
        content = ""
    if not title and content:
        title = content[:60]
    return title


def entry_identity(content: str, url: str, page: int) -> tuple[str, str]:
    """确定性 entry 身份：(entry_id, revision_id)。

    entry_id = sha256(content) 前 16 hex，不掺 page；
    revision_id = sha256(f"{url}:{page}") 前 12 hex，掺 page。
    """
    entry_id_raw = hashlib.sha256(content.encode("utf-8")).hexdigest()[:16]
    revision_raw = hashlib.sha256(f"{url}:{page}".encode()).hexdigest()[:12]
    return entry_id_raw, revision_raw


def resolve_entry_authority(authority: str, rule_id: str) -> tuple[str, str]:
    """authority 解析：(entry_authority, source_key)，为空回退 rule:{rule_id}。"""
    if authority:
        return authority, authority
    return f"rule:{rule_id}", f"rule:{rule_id}"


def entry_source_label(rule: dict, rule_id: str) -> str:
    """来源标签：rule.label 或 rule_id（ADR-707：label 只认 str）。"""
    label = rule.get("label")
    return label if isinstance(label, str) and label else rule_id


def entry_tags(rule: dict) -> list:
    """来源标签列表：非列表 → []。"""
    tags = rule.get("tags", [])
    return tags if isinstance(tags, list) else []


# ---------------------------------------------------------------------------
# entry 拼装（Phase 3b-part12：原 OttRuleInterpreter._build_entry）
# ---------------------------------------------------------------------------


def build_entry(
    extracted: dict[str, str],
    rule: dict,
    rule_id: str,
    page: int,
    url: str,
    authority: str,
    fetched_at: str,
) -> dict:
    """由提取字段拼装标准化 entry dict（纯函数，时间由调用方注入）。

    原实现逐条保留：``content`` 取 ``extracted["content"]``（缺省
    ``""``）；``preview`` 为 ``content[:200]``；``char_count`` /
    ``charCount`` 均为 ``len(content)``；固定形状经
    ``normalize_summary`` 归一（tags 非 list 回 [] 等口径见
    ``ott_sdk.normalize``）；拼装后再补回 ``content``（normalize
    不保留该字段）与 ``_rule_id`` / ``_page`` 调试字段。
    ``fetched_at`` 原为调用方 ``datetime.now(timezone.utc)`` 现取，
    在此只作直传，不在此生成时间——否则不再是纯函数。
    """
    # ADR-707：content 非 str（提取毒化）归空串——此前 entry_identity
    # 对容器调 encode 抛 AttributeError，整源 list_entries 崩。
    content = extracted.get("content", "")
    if not isinstance(content, str):
        content = ""
    title = entry_title(extracted)

    entry_id_raw, revision_raw = entry_identity(content, url, page)
    entry_authority, source_key = resolve_entry_authority(authority, rule_id)
    source_label = entry_source_label(rule, rule_id)

    base = {
        "entry_id": entry_id_raw,
        "title": title,
        "preview": content[:200],
        "source_key": source_key,
        "source_label": source_label,
        "char_count": len(content),
        "charCount": len(content),
        "fetched_at": fetched_at,
        "category": "",
        "tags": entry_tags(rule),
        "content_mode": "inline",
        "current_revision_id": revision_raw,
        "segment_count": 0,
        "segment_size_hint": 0,
        "authority": entry_authority,
    }
    # 复用 normalize_summary 保证字段形状一致，再补回 content
    # （normalize 不保留）——与原 _build_entry 顺序一致。
    normalized = normalize_summary(base, entry_authority)
    normalized["content"] = content
    normalized["_rule_id"] = rule_id
    normalized["_page"] = page
    return normalized
