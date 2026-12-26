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
import re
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
from .limits import capped_tags as _capped_tags
from .normalize import clean_identity, clean_text, normalize_summary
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
    # ADR-724：steps 只认 list（字符串/dict 不冒充步表），
    # 步数超界整条拒绝；request.url/headers/permissions
    # 声明了却形状畸形同样在形态段拒绝，不留到执行中途。
    if steps is not None:
        if not isinstance(steps, list):
            return "bad_request_or_extract"
        if len(steps) > 64:
            return "rule_too_large"
    if "url" in request_spec and not isinstance(request_spec["url"], str):
        return "bad_request_or_extract"
    if "headers" in request_spec and request_spec["headers"] is not None:
        if not isinstance(request_spec["headers"], dict):
            return "bad_request_or_extract"
    permissions = rule.get("permissions")
    if permissions is not None:
        if not isinstance(permissions, dict):
            return "bad_request_or_extract"
        network = permissions.get("network")
        if network is not None and not isinstance(network, list):
            return "bad_request_or_extract"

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

    # ADR-724：api_level 本身毒化（NaN 比较恒假）或 rights
    # 声明了却非 dict、min_api_level 为 bool/负数，一律
    # fail-closed 拒绝，不按「未声明」放行。
    if isinstance(api_level, bool) or not isinstance(api_level, int) or api_level < 0:
        return "api_level"
    rights = rule.get("rights")
    if rights is not None:
        if not isinstance(rights, dict):
            return "api_level"
        min_level = rights.get("min_api_level", 1)
        if (
            isinstance(min_level, bool)
            or not isinstance(min_level, int)
            or min_level < 0
            or min_level > api_level
        ):
            return "api_level"

    return None


# ---------------------------------------------------------------------------
# 请求归一化（方法 / 请求头 / 请求体）
# ---------------------------------------------------------------------------


def normalize_request_method(request_spec: dict) -> str:
    """方法归一化：缺省 GET，大小写归一后非 GET/POST → GET。

    ADR-724：request_spec/method 非 str 回 GET（最小权限），
    不再 AttributeError 穿透刷新。
    """
    if not isinstance(request_spec, dict):
        return "GET"
    raw = request_spec.get("method", "GET")
    method = raw.upper() if isinstance(raw, str) else "GET"
    if method not in ("GET", "POST"):
        method = "GET"
    return method


def normalize_request_headers(request_spec: dict) -> dict:
    """请求头归一化：缺失或非 dict → {}。

    ADR-724：返回拷贝断别名；只留 str 名/值且有界，含
    CRLF/NUL 的条目丢弃（请求头注入不直达 HTTP 层）。
    """
    if not isinstance(request_spec, dict):
        return {}
    headers = request_spec.get("headers") or {}
    if not isinstance(headers, dict):
        return {}
    result: dict[str, str] = {}
    for name, value in headers.items():
        if len(result) >= MAX_RULE_HEADERS:
            break
        if not isinstance(name, str) or not isinstance(value, str):
            continue
        if len(name) > MAX_HEADER_CHARS or len(value) > MAX_HEADER_CHARS:
            continue
        if any(c in name or c in value for c in ("\r", "\n", "\x00")):
            continue
        result[name] = value
    return result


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
        except (TypeError, ValueError, RecursionError):
            return None
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, int):
        # ADR-724：巨数 str() 位数上限裸崩，超界回 None。
        return str(value) if value.bit_length() <= 16384 else None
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

    def __post_init__(self) -> None:
        # ADR-724：直达构造同样清洗——参数名只认有界无注入
        # 字符的 str，计数钳界，毒化回安全缺省。
        param = self.page_param
        if (
            not isinstance(param, str)
            or not param
            or len(param) > 128
            or re.search(r"[\s&=?#\x00-\x1f\x7f]", param)
        ):
            object.__setattr__(self, "page_param", "page")
        start = self.page_start
        object.__setattr__(
            self,
            "page_start",
            min(max(start, 0), 10**9)
            if isinstance(start, int) and not isinstance(start, bool)
            else 1,
        )
        step = self.page_step
        object.__setattr__(
            self,
            "page_step",
            min(max(step, 1), 10_000)
            if isinstance(step, int) and not isinstance(step, bool)
            else 1,
        )
        pages = self.effective_max_pages
        object.__setattr__(
            self,
            "effective_max_pages",
            min(max(pages, 0), 20)
            if isinstance(pages, int) and not isinstance(pages, bool)
            else 0,
        )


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
    # ADR-724：调用方 max_pages 毒化（NaN/字符串/bool）规划失败，
    # 不强转冒充；负数钳到 0 页（PaginationPlan 清洗）。
    caller_max = (
        max_pages
        if isinstance(max_pages, int) and not isinstance(max_pages, bool)
        else None
    )
    if (
        page_start is None
        or page_step is None
        or rule_max_pages is None
        or caller_max is None
    ):
        return None
    effective_max_pages = min(caller_max, rule_max_pages, 20)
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
    # ADR-724：只认 str 响应文本，bytes/容器不冒充。
    if not isinstance(text, str):
        return []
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


_LONE_SURROGATE_RE = re.compile("[\ud800-\udfff]")


def accumulate_response_text(chunks: Any, max_bytes: int) -> str:
    """按 max_bytes 上限累积流式文本块（纯函数，不做网络）。

    原实现逐条保留：空块跳过；剩余量 = max_bytes - 已累积长度，
    剩余 ≤ 0 即停；块长超剩余时只取前剩余部分并停；否则整块累积。
    不依赖 content-length 头（chunked 传输可绕过该检查），与原
    ``_fetch`` 的边读边截断语义一致；httpx 请求与 DNS pin 仍在
    调用方（执行层），不在此。
    ADR-724：上限毒化（NaN 比较恒假会无界累积）回空串且不
    消费迭代器；chunks 只认可迭代的 str 块，字符串/dict 不
    逐字/逐键冒充块流，非 str 块跳过；孤立代理换 U+FFFD。
    """
    if isinstance(max_bytes, bool) or not isinstance(max_bytes, int) or max_bytes < 0:
        return ""
    max_bytes = min(max_bytes, 64 * 1024 * 1024)
    if isinstance(chunks, (str, bytes, dict)) or chunks is None:
        return ""
    try:
        iterator = iter(chunks)
    except TypeError:
        return ""
    accumulated: list[str] = []
    total = 0
    for chunk in iterator:
        if not isinstance(chunk, str) or not chunk:
            continue
        if _LONE_SURROGATE_RE.search(chunk):
            chunk = _LONE_SURROGATE_RE.sub("\ufffd", chunk)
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
    if not isinstance(extracted, dict):
        return ""
    title = extracted.get("title", "")
    content = extracted.get("content", "")
    if not isinstance(title, str):
        title = ""
    if not isinstance(content, str):
        content = ""
    if not title and content:
        title = content[:60]
    # ADR-724：标题是展示字段，截断有界不驻留巨串。
    return clean_text(title, 512)


def entry_identity(content: str, url: str, page: int) -> tuple[str, str]:
    """确定性 entry 身份：(entry_id, revision_id)。

    entry_id = sha256(content) 前 16 hex，不掺 page；
    revision_id = sha256(f"{url}:{page}") 前 12 hex，掺 page。
    """
    # ADR-724：content/url/page 毒化不裸崩、不 str() 冒充身份。
    content_text = content if isinstance(content, str) else ""
    url_text = url if isinstance(url, str) else ""
    page_num = (
        min(max(page, -(10**9)), 10**9)
        if isinstance(page, int) and not isinstance(page, bool)
        else 0
    )
    entry_id_raw = hashlib.sha256(content_text.encode("utf-8", "replace")).hexdigest()[
        :16
    ]
    revision_raw = hashlib.sha256(
        f"{url_text}:{page_num}".encode("utf-8", "replace")
    ).hexdigest()[:12]
    return entry_id_raw, revision_raw


def resolve_entry_authority(authority: str, rule_id: str) -> tuple[str, str]:
    """authority 解析：(entry_authority, source_key)，为空回退 rule:{rule_id}。

    ADR-724：authority/rule_id 只认合法身份串，容器/巨串不驻留。
    """
    clean_authority = clean_identity(authority)
    if clean_authority:
        return clean_authority, clean_authority
    fallback = f"rule:{clean_identity(rule_id) or 'unknown'}"
    return fallback, fallback


def entry_source_label(rule: dict, rule_id: str) -> str:
    """来源标签：rule.label 或 rule_id（ADR-707：label 只认 str）。"""
    if not isinstance(rule, dict):
        return clean_text(rule_id, 512)
    # ADR-724：标签展示截断，rule_id 回落同样清洗。
    return clean_text(rule.get("label"), 512) or clean_text(rule_id, 512)


def entry_tags(rule: dict) -> list:
    """来源标签列表：非列表 → []。

    ADR-724：拷贝并清洗（条数/单条长度封顶），别名断开、
    毒化条目不驻留。
    """
    if not isinstance(rule, dict):
        return []
    return _capped_tags(rule.get("tags", []))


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
    # ADR-724：extracted/rule/rule_id/page/url 毒化整组清洗，
    # 不裸崩、不把容器写进 entry 身份/调试字段。
    if not isinstance(extracted, dict):
        extracted = {}
    if not isinstance(rule, dict):
        rule = {}
    rule_id = clean_identity(rule_id)
    page = (
        min(max(page, -(10**9)), 10**9)
        if isinstance(page, int) and not isinstance(page, bool)
        else 0
    )
    if not isinstance(url, str):
        url = ""
    content = extracted.get("content", "")
    if not isinstance(content, str):
        content = ""
    elif _LONE_SURROGATE_RE.search(content):
        content = _LONE_SURROGATE_RE.sub("\ufffd", content)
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
