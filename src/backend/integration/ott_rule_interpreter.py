"""OTT Repo L1 声明式规则解释器。

执行 repo manifest 中内联的 ``ott-rule`` 规则对象，将抓取结果标准化为
entry 流，供联邦聚合层消费。

安全模型（不可突破）：
- ``extract`` 仅限 JSON path / 命名正则 / CSS 选择器
- ``transform`` 仅限 trim / replace / truncate
- ``request.url`` 仅允许公网 http(s)；禁 file:、环回、私有地址
- 单次 fetch ≤ max_bytes；总条目 ≤ 1000；max_pages 硬限制
"""

from __future__ import annotations

import hashlib
import ipaddress
import json
import socket
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

import httpx

from ..ott_sdk.rule import (
    CLIENT_API_LEVEL,
    DEFAULT_MAX_BYTES,
    DEFAULT_MAX_PAGES,
    MAX_JSON_DEPTH,
    MAX_TOTAL_ENTRIES,
    TOTAL_FETCH_TIMEOUT_S,
    apply_transform,  # noqa: F401 - 从本模块重导出，供测试导入
    apply_transforms_to_entry,
    declares_content_type,
    extract_json_path,
    is_blocked_address,
    json_depth_exceeds,
    parse_numeric_ip_literal,
    parse_page_int,
    stringify_value,
    url_allowed_by_permissions,
)
from ..utils.logger import log_warning

# 兼容别名：tests/test_ott_rule_interpreter.py 仍从本模块导入
# _json_depth_exceeds；其余私有实现已改用 ott_sdk.rule 公共名。
_json_depth_exceeds = json_depth_exceeds
from .ott_dsl import DslError, _run_regex, run_steps
from .ott_normalization import normalize_summary
from .regex_worker import (
    REGEX_WORKER_MAX_INPUT_CHARS as REGEX_MAX_INPUT_CHARS,
    _has_nested_quantifier,
)

# ---------------------------------------------------------------------------
# URL 校验
# ---------------------------------------------------------------------------
# 纯判定与常量已抽至 ott_sdk.rule（Phase 3b-part3）：字面量 IP
# 拦截、permissions 白名单、分页整数、Content-Type 声明、JSON path
# 提取、变换管道与 JSON 深度守卫；本模块只剩 DNS/网络/子进程/
# bs4 集成与执行管线，并直接使用 ott_sdk.rule 的公共名。


def _resolve_host(hostname: str) -> list[str]:
    """DNS 解析 host 为 IP 列表；失败返回空列表。"""
    try:
        resolved = socket.getaddrinfo(hostname, None)
    except (socket.gaierror, OSError):
        return []
    return [
        sockaddr[0]
        for family, _, _, _, sockaddr in resolved
        if family in (socket.AF_INET, socket.AF_INET6)
    ]


def validate_url(url: str) -> bool:
    """校验规则请求 URL 是否允许执行。

    拒绝：
    - 非 http/https scheme
    - file: scheme
    - 非 80/443 端口
    - host 含 %（URL 编码混淆）或非 ASCII（IDN）
    - localhost 字面量
    - 环回 / 私有 / 保留 / 链路本地地址，含编码、进制混淆、
      IPv4 映射 IPv6（::ffff:127.0.0.1）与非点分数值字面量
    - DNS 解析失败（不放行，防"校验过、请求挂"的假通过）
    """
    if not isinstance(url, str) or not url.strip():
        return False
    try:
        parsed = urlparse(url.strip())
    except (ValueError, OSError):
        return False

    if parsed.scheme not in ("http", "https"):
        return False

    try:
        port = parsed.port
    except ValueError:
        return False
    if port not in (None, 80, 443):
        return False

    hostname = parsed.hostname
    if not hostname:
        return False
    # urlparse 不做 percent-decode，host 出现 % 即视为编码混淆，直接拒绝
    if "%" in hostname or any(ord(ch) > 127 for ch in hostname):
        return False

    hostname_lower = hostname.lower().rstrip(".")
    if hostname_lower in ("localhost", "localhost.localdomain"):
        return False

    numeric_value = parse_numeric_ip_literal(hostname_lower)
    if numeric_value is not None:
        return not is_blocked_address(ipaddress.ip_address(numeric_value))

    try:
        addr = ipaddress.ip_address(hostname_lower)
    except ValueError:
        addr = None

    if addr is not None:
        # 字面 IP：无 DNS 环节，直接判地址
        return not is_blocked_address(addr)

    # 域名：DNS 解析全部结果逐一校验；解析失败一律拒绝
    addrs = _resolve_host(hostname_lower)
    if not addrs:
        return False
    for addr_text in addrs:
        try:
            addr = ipaddress.ip_address(addr_text)
        except ValueError:
            continue
        if is_blocked_address(addr):
            return False
    return True


# ---------------------------------------------------------------------------
# 提取
# ---------------------------------------------------------------------------
# JSON path 提取已抽至 ott_sdk.rule；本模块的 extract_field
# 直接调用 ott_sdk.rule 的 JSON 分支，正则/CSS 分支仍在此
# （子进程 / bs4，非纯函数）。


def _extract_regex(text: str, pattern: str) -> dict[str, str]:
    """用命名正则提取字段。失败返回空 dict。

    ReDoS 防护（安全红线 3）：正则不在宿主进程执行，由 regex_worker 子进程
    执行并受 1s 硬超时；输入截断 ≤10KB；嵌套量词静态拒绝。子进程调度复用
    ott_dsl._run_regex。
    """
    if not pattern or not text:
        return {}
    if len(text) > REGEX_MAX_INPUT_CHARS:
        text = text[:REGEX_MAX_INPUT_CHARS]
    if _has_nested_quantifier(pattern):
        return {}
    result = _run_regex({"pattern": pattern, "text": text})
    if result is None:
        return {}
    groups = result.get("groups")
    if isinstance(groups, dict):
        return {k: (v if v is not None else "") for k, v in groups.items()}
    content = result.get("content")
    if isinstance(content, str):
        return {"content": content}
    return {}


def _first_group_value(result: dict[str, str] | None) -> str:
    """从正则提取结果中取第一个非空值。"""
    if not result:
        return ""
    # 优先 content/title，否则取第一个值
    for key in ("content", "title", "text", "name"):
        if result.get(key):
            return result[key]
    for v in result.values():
        if v:
            return v
    return ""


def _extract_css_selector(html: str, selector: str) -> str:
    """用 CSS 选择器从 HTML 中提取第一个匹配元素的文本。"""
    if not selector or not html:
        return ""
    try:
        from bs4 import BeautifulSoup
    except ImportError:
        return ""
    try:
        soup = BeautifulSoup(html, "html.parser")
        elem = soup.select_one(selector)
    except Exception:
        return ""
    if elem is None:
        return ""
    return elem.get_text(strip=True)


def extract_field(data: Any, extract_spec: str) -> str:
    """根据 extract_spec 格式自动分派提取器。

    规则：
    - 以 "$." 开头 → JSON path
    - 以 "/" 开头和结尾 → 正则
    - 含 "(" 且含 "?P<" → 正则（命名组）
    - 否则 → CSS 选择器
    """
    if not extract_spec:
        return stringify_value(data)

    spec = extract_spec.strip()

    # JSON path（$.xxx 或 $[idx] 或 $[*]）
    if spec.startswith("$."):
        return extract_json_path(data, spec)
    if spec.startswith("$["):
        return extract_json_path(data, spec)
    if spec == "$":
        return stringify_value(data)

    # 正则：显式 /.../ 或命名组
    if spec.startswith("/") and spec.endswith("/"):
        pattern = spec[1:-1]
        text = stringify_value(data) if not isinstance(data, str) else data
        result = _extract_regex(text, pattern)
        return _first_group_value(result)

    if "?P<" in spec:
        text = stringify_value(data) if not isinstance(data, str) else data
        result = _extract_regex(text, spec)
        return _first_group_value(result)

    # CSS 选择器
    html = stringify_value(data) if not isinstance(data, str) else data
    return _extract_css_selector(html, spec)


def extract_fields(data: Any, extract_spec: dict[str, str]) -> dict[str, str]:
    """按 extract_spec 字典逐字段提取。"""
    if not isinstance(extract_spec, dict):
        return {}
    return {key: extract_field(data, pattern) for key, pattern in extract_spec.items()}


# ---------------------------------------------------------------------------
# 解释器
# ---------------------------------------------------------------------------
# 变换管道与 JSON 深度守卫已抽至 ott_sdk.rule；本模块直接
# 使用其公共名，另留 _json_depth_exceeds 兼容别名供旧测试导入。


def _url_dns_failed(url: str) -> bool:
    """http(s) 域名 URL 是否因 DNS 解析失败被 validate_url 拒绝。

    用于区分「规则配置非法（安全拒绝 → 空结果）」与「域名暂时无法解析
    （源不可用 → None，刷新统计计失败）」。只对域名形态再做一次解析；
    字面 IP 被拒与 DNS 无关。
    """
    if not isinstance(url, str) or not url:
        return False
    try:
        parsed = urlparse(url)
    except (ValueError, OSError):
        return False
    if parsed.scheme not in ("http", "https"):
        return False
    hostname = parsed.hostname
    if not hostname:
        return False
    # 与 validate_url 的拒绝理由对齐：这些是配置非法，不是 DNS 失败，
    # 不要为了判定再对非法 host 发一次解析请求。
    if "%" in hostname or any(ord(ch) > 127 for ch in hostname):
        return False
    try:
        ipaddress.ip_address(hostname)
    except ValueError:
        pass
    else:
        return False  # IP 字面量：validate_url 拒绝是安全策略，不是 DNS 失败
    return not _resolve_host(hostname)


class OttRuleInterpreter:
    """OTT Repo L1 声明式规则解释器。"""

    def __init__(
        self,
        http_client: httpx.Client,
        max_bytes: int = DEFAULT_MAX_BYTES,
        api_level: int = CLIENT_API_LEVEL,
    ) -> None:
        self._client = http_client
        self._max_bytes = max_bytes
        self._api_level = api_level

    # ---- 公开入口 ----

    def list_entries(
        self,
        rule: dict,
        rule_id: str,
        max_pages: int = DEFAULT_MAX_PAGES,
        *,
        authority: str = "",
    ) -> list[dict] | None:
        """执行规则，返回标准化 entry 列表；规则非法返回 []，源不可用返回 None。

        None 仅表示「网络不可达/抓取失败」（域名解析失败或请求失败且未抓到
        任何条目）——federation 据此把该 rule 源计入刷新失败；规则配置非法、
        主动跳过、成功但 0 条仍返回 []。
        ``authority`` 非空时，产出 entry 的 authority/source_key 均使用该值
        （federation 侧多 authority 命名空间隔离）；为空回退 ``rule:{rule_id}``。
        """
        if not isinstance(rule, dict):
            return []

        request_spec = rule.get("request") or {}
        extract_spec = rule.get("extract") or {}
        transforms = rule.get("transform") or []
        pagination = rule.get("pagination") or {}
        replace_map = rule.get("replace") or {}
        steps = rule.get("steps")
        permissions = rule.get("permissions") or {}
        rights = rule.get("rights") or {}

        if not isinstance(request_spec, dict) or not isinstance(extract_spec, dict):
            return []

        # schema v2 校验拒绝：transform 与 steps 并存
        if steps is not None and (transforms or replace_map):
            return []
        # rights.min_api_level：客户端低于声明值 → 规则不兼容，跳过
        if isinstance(rights, dict):
            min_level = rights.get("min_api_level", 1)
            if not isinstance(min_level, int) or min_level > self._api_level:
                return []

        url_template = request_spec.get("url", "")
        if not url_template or not validate_url(url_template):
            # 域名暂时解析失败 → 源不可用（None），与「规则配置非法（[]）」
            # 区分开，federation 才能把断网源计入刷新失败。
            if url_template and _url_dns_failed(url_template):
                return None
            return []
        # permissions.network 白名单（声明时生效）：URL 必须落在白名单内
        if not url_allowed_by_permissions(url_template, permissions):
            return []

        method = request_spec.get("method", "GET").upper()
        if method not in ("GET", "POST"):
            method = "GET"
        headers = request_spec.get("headers") or {}
        if not isinstance(headers, dict):
            headers = {}
        # Content-Type 强制：含请求体（request.body 或 steps）的规则必须显式
        # 声明 Content-Type（大小写不敏感），否则校验拒绝
        if steps is not None or "body" in request_spec:
            if not declares_content_type(headers):
                log_warning(
                    f"[OttRuleInterpreter] 规则 {rule_id} 含请求体但未声明 "
                    "Content-Type，整条规则拒绝"
                )
                return []
        body = self._build_request_body(request_spec.get("body", ""), steps)
        if body is None:
            # steps 求值失败（超限/未知原语）→ 整条规则跳过
            return []

        # 分页参数（不可信 manifest：安全解析，非法值 → 整条规则拒绝，不抛异常）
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
            parse_page_int(pagination.get("step", 1))
            if isinstance(pagination, dict)
            else 1
        )
        rule_max_pages = (
            parse_page_int(pagination.get("max_pages", max_pages))
            if (isinstance(pagination, dict))
            else max_pages
        )
        if page_start is None or page_step is None or rule_max_pages is None:
            log_warning(
                f"[OttRuleInterpreter] 规则 {rule_id} 分页参数非法，整条规则拒绝"
            )
            return []
        effective_max_pages = min(int(max_pages), int(rule_max_pages), 20)
        if page_step <= 0:
            # 不可信 manifest 可能声明 step=0：page 永不前进，循环只会被
            # MAX_TOTAL_ENTRIES 截断 → 同 URL 重复请求。归一到 1。
            page_step = 1

        all_entries: list[dict] = []
        page = page_start

        while (
            len(all_entries) < MAX_TOTAL_ENTRIES
            and page < page_start + effective_max_pages
        ):
            url = url_template.replace("{" + page_param + "}", str(page))
            # 二次校验（分页后 URL 可能变化）
            if not validate_url(url):
                if _url_dns_failed(url):
                    return all_entries or None
                break

            text = self._fetch(url, method, headers, body)
            if text is None:
                # 已抓到部分条目 → 返回部分结果（源可用，只是后续页失败）；
                # 一条都没抓到 → None（源不可用，刷新统计计失败）。
                return all_entries or None

            # 尝试 JSON 解析；失败则当 HTML/text 处理
            items = self._parse_response(text)

            if not items:
                break

            for item in items:
                if len(all_entries) >= MAX_TOTAL_ENTRIES:
                    break
                extracted = extract_fields(item, extract_spec)
                if not extracted:
                    continue
                entry = self._build_entry(
                    extracted, rule, rule_id, page, url, authority
                )
                entry = apply_transforms_to_entry(entry, transforms, replace_map)
                all_entries.append(entry)

            page += page_step

        return all_entries

    # ---- 内部 ----

    def _pin_url(self, url: str, headers: dict) -> tuple[str | None, dict]:
        """DNS pin：HTTP 请求解析为 IP 直连并携带原 Host 头，防 DNS rebinding。

        HTTPS 不 pin：TLS 证书按域名（而非 Host 头/IP）校验，rebinding 到内网后
        内网 IP 拿不到合法证书，证书验证天然拦截；能通过证书验证的攻击者
        已在 TLS 信任模型内，不属于 rebinding 威胁。
        域名在请求时重新解析可能指向内网（校验与请求间 DNS 变化），
        因此 HTTP 请求前再次解析并校验；命中内网/解析失败则放弃请求。
        """
        parsed = urlparse(url)
        if parsed.scheme == "https":
            return url, headers
        hostname = parsed.hostname
        if not hostname:
            return url, headers
        # 字面 IP 无需 pin（validate_url 已拦截内网地址）
        try:
            ipaddress.ip_address(hostname)
        except ValueError:
            pass
        else:
            return url, headers

        addrs = _resolve_host(hostname)
        if not addrs:
            return None, {}
        for addr_text in addrs:
            try:
                addr = ipaddress.ip_address(addr_text)
            except ValueError:
                continue
            if is_blocked_address(addr):
                return None, {}

        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        target = addrs[0]
        if ":" in target:
            target = f"[{target}]"
        pinned = parsed._replace(netloc=f"{target}:{port}").geturl()
        pin_headers = dict(headers)
        host_value = hostname if port in (80, 443) else f"{hostname}:{port}"
        pin_headers.setdefault("Host", host_value)
        return pinned, pin_headers

    def _build_request_body(self, body_template: Any, steps: Any) -> str | bytes | None:
        """构造 POST 请求体。

        无 ``steps`` 时返回 ``body_template`` 字面量；有 ``steps`` 时执行
        DSL 管道，末步输出作为请求体。body 类型规范化：str/bytes 直传，
        dict/list → JSON 序列化，int/bool → 字符串化，其余返回 None。
        求值失败（超限/未知原语/不支持类型）返回 None。
        """
        if steps is None:
            return self._normalize_body(body_template)
        try:
            output = run_steps(steps, initial=body_template)
        except DslError:
            return None
        return self._normalize_body(output)

    @staticmethod
    def _normalize_body(value: Any) -> str | bytes | None:
        """将 body 值规范化为可发送的 str/bytes；不支持类型返回 None。"""
        if value is None:
            return None
        if isinstance(value, (str, bytes)):
            return value
        if isinstance(value, (dict, list)):
            try:
                return json.dumps(value, ensure_ascii=False)
            except (TypeError, ValueError):
                return None
        if isinstance(value, (int, float, bool)):
            return str(value)
        return None

    def _fetch(
        self, url: str, method: str, headers: dict, body: str | bytes | None = None
    ) -> str | None:
        try:
            request_url, pin_headers = self._pin_url(url, headers)
            if request_url is None:
                return None
            if method == "POST":
                response = self._client.post(
                    request_url,
                    headers=pin_headers,
                    content=body,
                    timeout=TOTAL_FETCH_TIMEOUT_S,
                )
            else:
                response = self._client.get(
                    request_url, headers=pin_headers, timeout=TOTAL_FETCH_TIMEOUT_S
                )
            response.raise_for_status()
            # Streaming 截断：边读边累积，到达 max_bytes 立即停止。
            # 不依赖 content-length 头（chunked 传输可绕过该检查）。
            chunks: list[str] = []
            total = 0
            for chunk in response.iter_text():
                if not chunk:
                    continue
                remaining = self._max_bytes - total
                if remaining <= 0:
                    break
                if len(chunk) > remaining:
                    chunks.append(chunk[:remaining])
                    break
                chunks.append(chunk)
                total += len(chunk)
            return "".join(chunks)
        except (httpx.HTTPError, httpx.InvalidURL, OSError):
            return None

    def _parse_response(self, text: str) -> list[Any]:
        """解析响应为条目列表。JSON 数组或含 entries/items 键的对象优先。"""
        # 尝试 JSON
        if json_depth_exceeds(text, MAX_JSON_DEPTH):
            return []
        try:
            data = json.loads(text)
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

    def _build_entry(
        self,
        extracted: dict[str, str],
        rule: dict,
        rule_id: str,
        page: int,
        url: str,
        authority: str,
    ) -> dict:
        """构建标准化 entry dict。

        ``authority`` 非空时作为 entry 的 authority/source_key（federation
        多 authority 命名空间隔离）；为空回退 ``rule:{rule_id}``。
        """
        title = extracted.get("title", "")
        content = extracted.get("content", "")
        if not title and content:
            title = content[:60]

        # 确定性 ID：sha256(content) 前 16 hex——内容为身份，不掺 page。
        # page 参与 ID 会导致同内容多页产生不同 entry_id，federation 的
        # authority:entry_id 去重失效（2026-08-13 实测 hitokoto 同句 ×5）。
        entry_id_raw = hashlib.sha256(content.encode("utf-8")).hexdigest()[:16]

        # revision 掺 page：同内容不同页 = 新修订，进度键仍可区分
        revision_raw = hashlib.sha256(f"{url}:{page}".encode("utf-8")).hexdigest()[:12]

        if authority:
            entry_authority = authority
            source_key = authority
        else:
            entry_authority = f"rule:{rule_id}"
            source_key = f"rule:{rule_id}"
        source_label = rule.get("label") or rule_id

        base = {
            "entry_id": entry_id_raw,
            "title": title,
            "preview": content[:200],
            "source_key": source_key,
            "source_label": source_label,
            "char_count": len(content),
            "charCount": len(content),
            "fetched_at": datetime.now(timezone.utc).isoformat(),
            "category": "",
            "tags": rule.get("tags", []) if isinstance(rule.get("tags"), list) else [],
            "content_mode": "inline",
            "current_revision_id": revision_raw,
            "segment_count": 0,
            "segment_size_hint": 0,
            "authority": entry_authority,
        }
        # 复用 normalize_summary 保证字段形状一致，再补回 content（normalize 不保留）
        normalized = normalize_summary(base, entry_authority)
        normalized["content"] = content
        normalized["_rule_id"] = rule_id
        normalized["_page"] = page
        return normalized
