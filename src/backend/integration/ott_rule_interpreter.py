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

import socket
from datetime import datetime, timezone
from typing import Any

import httpx

from ..ott_sdk.execution import plan_rule_execution
from ..ott_sdk.extract import (
    EXTRACT_CSS,
    EXTRACT_JSON,
    EXTRACT_REGEX,
    EXTRACT_STRINGIFY,
    classify_extract_spec,
    first_group_value,
    regex_pattern,
)
from ..ott_sdk.limits import (
    MAX_CSS_SELECTOR_CHARS,
    MAX_RULE_CSS_CALLS,
    MAX_RULE_EXTRACT_FIELDS,
    MAX_RULE_REGEX_CALLS,
)
from ..ott_sdk.pipeline import (
    accumulate_response_text,
    build_entry,
    normalize_request_body,
    normalize_request_headers,
    normalize_request_method,
    parse_response_items,
)
from ..ott_sdk.rule import (
    CLIENT_API_LEVEL,
    DEFAULT_MAX_BYTES,
    DEFAULT_MAX_PAGES,
    MAX_JSON_DEPTH,  # noqa: F401 - 从本模块重导出，供测试导入
    MAX_TOTAL_ENTRIES,
    TOTAL_FETCH_TIMEOUT_S,
    apply_transform,  # noqa: F401 - 从本模块重导出，供测试导入
    apply_transforms_to_entry,
    extract_json_path,
    json_depth_exceeds,
    stringify_value,
)
from ..ott_sdk.url import (
    build_pinned_url,
    classify_url,
    dns_failure_host,
    dns_results_allowed,
    prepare_pin,
)
from ..utils.http_body import (
    MAX_REDIRECTS,
    FetchDeadline,
    deadline_chunks,
    REDIRECT_STATUS_CODES,
    RedirectPolicyError,
    resolve_redirect,
    strip_sensitive_headers,
)
from ..utils.logger import log_warning
from .ott_dsl import DslError, _run_regex, run_steps
from .regex_worker import (
    REGEX_WORKER_MAX_INPUT_CHARS as REGEX_MAX_INPUT_CHARS,
    _has_nested_quantifier,
)

# 兼容别名：tests/test_ott_rule_interpreter.py 仍从本模块导入
# _json_depth_exceeds；其余私有实现已改用 ott_sdk.rule 公共名。
_json_depth_exceeds = json_depth_exceeds

# ---------------------------------------------------------------------------
# URL 校验
# ---------------------------------------------------------------------------
# 纯判定与常量已抽至 ott_sdk.rule（Phase 3b-part3）：字面量 IP
# 拦截、permissions 白名单、分页整数、Content-Type 声明、JSON path
# 提取、变换管道与 JSON 深度守卫；URL 纯语法校验已抽至
# ott_sdk.url（Phase 3b-part7），DNS 结果校验与 HTTP pin 纯核心
# 已抽至 ott_sdk.url（Phase 3b-part8），DNS 失败归因纯分类段
# 已抽至 ott_sdk.url（Phase 3b-part10）；本模块只剩 DNS 解析
# 本身、网络/子进程/bs4 集成与执行管线，并直接使用 ott_sdk
# 的公共名。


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

    纯语法段已抽至 ott_sdk.url.classify_url（Phase 3b-part7），
    解析结果校验已抽至 ott_sdk.url.dns_results_allowed
    （Phase 3b-part8）：本函数只剩域名分支的 DNS 解析本身。
    """
    syntax = classify_url(url)
    if syntax.kind == "rejected":
        return False
    if syntax.kind == "literal":
        return bool(syntax.allowed)

    # 域名：DNS 解析全部结果逐一校验；解析失败一律拒绝。
    # 解析结果校验已抽至 ott_sdk.url.dns_results_allowed
    # （Phase 3b-part8），与 _pin_url 共用同一循环。
    addrs = _resolve_host(syntax.hostname)
    if not addrs:
        return False
    return dns_results_allowed(addrs)


# ---------------------------------------------------------------------------
# 提取
# ---------------------------------------------------------------------------
# JSON path 提取已抽至 ott_sdk.rule；extract_spec 分派判定
# 与正则首值选取已抽至 ott_sdk.extract（Phase 3b-part9）；
# 本模块的 extract_field 直接调用 ott_sdk 的 JSON 分支，
# 正则/CSS 执行分支仍在此（子进程 / bs4，非纯函数）。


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


# 兼容别名：正则首值选取已抽至 ott_sdk.extract（Phase 3b-part9）。
_first_group_value = first_group_value


def _extract_css_selector(
    html: str, selector: str, soup_cache: dict[str, Any] | None = None
) -> str:
    """用 CSS 选择器从 HTML 中提取第一个匹配元素的文本。

    ADR-671：选择器长度封顶（soupsieve 在宿主进程执行，
    无子进程超时兜底，长选择器即长解析）；同一条目的
    多个 CSS 字段经 ``soup_cache`` 只解析一次 HTML——
    此前逐字段重解析，50 字段 × 66KB HTML 实测 2.5s/条目。
    缓存只活在单次 ``extract_fields`` 调用内，不跨条目
    保留（防大 HTML 常驻）。
    """
    if not selector or not html or len(selector) > MAX_CSS_SELECTOR_CHARS:
        return ""
    try:
        from bs4 import BeautifulSoup
    except ImportError:
        return ""
    try:
        if soup_cache is not None and html in soup_cache:
            soup = soup_cache[html]
        else:
            soup = BeautifulSoup(html, "html.parser")
            if soup_cache is not None:
                soup_cache[html] = soup
        elem = soup.select_one(selector)
    except Exception:
        return ""
    if elem is None:
        return ""
    return elem.get_text(strip=True)


def extract_field(
    data: Any,
    extract_spec: str,
    soup_cache: dict[str, Any] | None = None,
    budget: dict[str, int] | None = None,
) -> str:
    """根据 extract_spec 格式自动分派提取器。

    分派判定已抽至 ott_sdk.extract.classify_extract_spec
    （Phase 3b-part9）；正则子进程 / bs4 执行仍在此。
    ADR-671：非 str spec 回空串（生产路径已在
    check_rule_shape 拒绝，此为纵深防御，不再抛
    AttributeError）；``budget`` 为单次 list_entries 的
    正则子进程/CSS 调用计数，超预算字段回空串。
    """
    if not isinstance(extract_spec, str):
        return ""
    kind = classify_extract_spec(extract_spec)
    if kind == EXTRACT_STRINGIFY:
        return stringify_value(data)

    spec = extract_spec.strip()

    # JSON path（$.xxx 或 $[idx] 或 $[*]）
    if kind == EXTRACT_JSON:
        return extract_json_path(data, spec)

    # 正则：显式 /.../ 或命名组
    if kind == EXTRACT_REGEX:
        if budget is not None:
            if budget.get("regex", 0) >= MAX_RULE_REGEX_CALLS:
                return ""
            budget["regex"] = budget.get("regex", 0) + 1
        text = stringify_value(data) if not isinstance(data, str) else data
        result = _extract_regex(text, regex_pattern(spec))
        return first_group_value(result)

    # CSS 选择器
    assert kind == EXTRACT_CSS
    if budget is not None:
        if budget.get("css", 0) >= MAX_RULE_CSS_CALLS:
            return ""
        budget["css"] = budget.get("css", 0) + 1
    html = stringify_value(data) if not isinstance(data, str) else data
    return _extract_css_selector(html, spec, soup_cache)


def extract_fields(
    data: Any,
    extract_spec: dict[str, str],
    budget: dict[str, int] | None = None,
) -> dict[str, str]:
    """按 extract_spec 字典逐字段提取。

    ADR-671：字段数超限整份回 ``{}``（与 check_rule_shape
    整条拒绝同口径，纵深防御）；同条目 CSS 字段共享一次
    HTML 解析。
    """
    if not isinstance(extract_spec, dict):
        return {}
    if len(extract_spec) > MAX_RULE_EXTRACT_FIELDS:
        return {}
    soup_cache: dict[str, Any] = {}
    return {
        key: extract_field(data, pattern, soup_cache, budget)
        for key, pattern in extract_spec.items()
        if isinstance(key, str)
    }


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

    纯分类段已抽至 ott_sdk.url.dns_failure_host（Phase 3b-part10）：
    非候选（配置非法、字面量等）返回 None，调用方不再解析；
    本函数只剩对候选 host 的 DNS 解析本身。
    """
    hostname = dns_failure_host(url)
    if hostname is None:
        return False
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
        # 统一执行门控已抽至 ott_sdk.execution（Phase 3b-part5）：
        # 单一 RuleExecutionPlan 持有形态、权限、Content-Type 与分页
        # 四段纯决策；本方法仍按原顺序逐段消费——形态 → URL
        # （DNS）→ 权限 → Content-Type → 请求体求值 → 分页，
        # 各段返回值（[] / None）与原实现逐段一致。
        plan = plan_rule_execution(rule, self._api_level, max_pages)
        if plan.shape_reason is not None:
            return []

        request_spec = rule.get("request") or {}
        extract_spec = rule.get("extract") or {}
        transforms = rule.get("transform") or []
        replace_map = rule.get("replace") or {}
        steps = rule.get("steps")

        url_template = plan.url_template
        if not url_template or not validate_url(url_template):
            # 域名暂时解析失败 → 源不可用（None），与「规则配置非法（[]）」
            # 区分开，federation 才能把断网源计入刷新失败。
            if url_template and _url_dns_failed(url_template):
                return None
            return []
        # permissions.network 白名单（声明时生效）：URL 必须落在白名单内
        if not plan.permissions_ok:
            return []

        method = normalize_request_method(request_spec)
        headers = normalize_request_headers(request_spec)
        # Content-Type 强制：含请求体（request.body 或 steps）的规则必须显式
        # 声明 Content-Type（大小写不敏感），否则校验拒绝
        if plan.requires_content_type and not plan.content_type_ok:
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
        pagination_plan = plan.pagination
        if pagination_plan is None:
            log_warning(
                f"[OttRuleInterpreter] 规则 {rule_id} 分页参数非法，整条规则拒绝"
            )
            return []
        page_param = pagination_plan.page_param
        page_start = pagination_plan.page_start
        page_step = pagination_plan.page_step
        effective_max_pages = pagination_plan.effective_max_pages

        all_entries: list[dict] = []
        page = page_start
        # ADR-671：单次执行提取预算（正则子进程/CSS 调用），
        # 跨页累计，条目上限 1000 内合法规则不受影响。
        extract_budget: dict[str, int] = {}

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
                extracted = extract_fields(item, extract_spec, extract_budget)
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
        # pin 前置判定与 pin 构造已抽至 ott_sdk.url（Phase
        # 3b-part8）：prepare_pin 判定是否需要解析（HTTPS/无
        # host/字面量 IP 直传），build_pinned_url 按解析结果
        # 构造 pin 后的 URL 与 Host 头；本方法只剩 DNS 解析
        # 本身与请求头的 setdefault 组装。
        plan = prepare_pin(url)
        if plan.kind == "unchanged":
            return url, headers
        if plan.kind == "rejected":
            return None, {}

        addrs = _resolve_host(plan.hostname)
        outcome = build_pinned_url(url, addrs)
        if outcome.kind == "rejected":
            return None, {}
        if outcome.kind != "pinned":  # pragma: no cover - ADR-548 已证不可达
            return url, headers
        pin_headers = dict(headers)
        pin_headers.setdefault("Host", outcome.host_header)
        return outcome.pinned_url, pin_headers

    def _build_request_body(self, body_template: Any, steps: Any) -> str | bytes | None:
        """构造 POST 请求体。

        无 ``steps`` 时返回 ``body_template`` 字面量；有 ``steps`` 时执行
        DSL 管道，末步输出作为请求体。body 类型规范化：str/bytes 直传，
        dict/list → JSON 序列化，int/bool → 字符串化，其余返回 None。
        求值失败（超限/未知原语/不支持类型）返回 None。
        """
        if steps is None:
            return normalize_request_body(body_template)
        try:
            output = run_steps(steps, initial=body_template)
        except DslError:
            return None
        return normalize_request_body(output)

    # 请求体归一化已抽至 ott_sdk.pipeline；保留本名供旧调用方使用。
    _normalize_body = staticmethod(normalize_request_body)

    def _fetch(
        self, url: str, method: str, headers: dict, body: str | bytes | None = None
    ) -> str | None:
        # ADR-665：受控跟随重定向。此前 follow_redirects=False
        # 使 3xx 一律失败（规则源站迁址/CDN 跳转即断）；现在每跳
        # 重新 _pin_url（DNS 校验 + HTTP pin 与首跳同口径，跳转
        # 不能绕过 SSRF 守卫），策略判定同 fetch_limited，
        # 跨 origin 剥离敏感头。POST 在 301/302/303 转 GET 并
        # 丢请求体（浏览器/httpx 口径），307/308 保留。
        # ADR-666：TOTAL_FETCH_TIMEOUT_S 此前只是每阶段空闲
        # 超时（名实不符），滴流/多跳可无限占用；现在是跨跳
        # 总时长预算，每跳空闲收紧到剩余内、逐块检查。
        deadline = FetchDeadline(TOTAL_FETCH_TIMEOUT_S)
        current_url = url
        current_method = method
        current_headers = dict(headers)
        current_body = body
        visited = {url}
        try:
            for hop in range(MAX_REDIRECTS + 1):
                request_url, pin_headers = self._pin_url(current_url, current_headers)
                if request_url is None:
                    return None
                # 流式截断已抽至 ott_sdk.pipeline.accumulate_response_text
                # （Phase 3b-part14）；ADR-663 起真实 Client 走 stream()
                # 边读边截断——旧 get()/post() 先全量下载，截断只省解析
                # 不省内存。测试替身保持旧调用形态。
                if type(self._client) is httpx.Client:
                    with self._client.stream(
                        current_method,
                        request_url,
                        headers=pin_headers,
                        content=current_body if current_method == "POST" else None,
                        timeout=deadline.capped_timeout(TOTAL_FETCH_TIMEOUT_S),
                        follow_redirects=False,
                    ) as response:
                        status = response.status_code
                        location = str(response.headers.get("location", "") or "")
                        if status in REDIRECT_STATUS_CODES and location:
                            target = self._redirect_target(
                                current_url, location, url, visited, hop
                            )
                            if target is None:
                                return None
                            current_headers = strip_sensitive_headers(
                                current_headers, current_url, target
                            )
                            if status in (301, 302, 303) and (current_method == "POST"):
                                current_method = "GET"
                                current_body = None
                            current_url = target
                            continue
                        response.raise_for_status()
                        return accumulate_response_text(
                            deadline_chunks(response.iter_text(), deadline),
                            self._max_bytes,
                        )
                if current_method == "POST":
                    response = self._client.post(
                        request_url,
                        headers=pin_headers,
                        content=current_body,
                        timeout=TOTAL_FETCH_TIMEOUT_S,
                    )
                    deadline.check()
                else:
                    response = self._client.get(
                        request_url,
                        headers=pin_headers,
                        timeout=TOTAL_FETCH_TIMEOUT_S,
                    )
                    deadline.check()
                status = int(getattr(response, "status_code", 200))
                location = ""
                resp_headers = getattr(response, "headers", None)
                if resp_headers is not None:
                    try:
                        location = str(resp_headers.get("location", "") or "")
                    except AttributeError:
                        location = ""
                if status in REDIRECT_STATUS_CODES and location:
                    target = self._redirect_target(
                        current_url, location, url, visited, hop
                    )
                    if target is None:
                        return None
                    current_headers = strip_sensitive_headers(
                        current_headers, current_url, target
                    )
                    if status in (301, 302, 303) and current_method == "POST":
                        current_method = "GET"
                        current_body = None
                    current_url = target
                    continue
                response.raise_for_status()
                return accumulate_response_text(
                    deadline_chunks(response.iter_text(), deadline), self._max_bytes
                )
            return None
        except (httpx.HTTPError, httpx.InvalidURL, OSError, ValueError):
            return None

    @staticmethod
    def _redirect_target(
        current_url: str,
        location: str,
        initial_url: str,
        visited: set[str],
        hop: int,
    ) -> str | None:
        """一跳重定向目标；超跳数/环路/策略违规返回 None（失败计）。"""
        if hop >= MAX_REDIRECTS:
            return None
        try:
            target = resolve_redirect(current_url, location, initial_url)
        except RedirectPolicyError:
            return None
        if target in visited:
            return None
        visited.add(target)
        return target

    def _parse_response(self, text: str) -> list[Any]:
        """解析响应为条目列表。JSON 数组或含 entries/items 键的对象优先。

        实现已抽至 ott_sdk.pipeline.parse_response_items，本方法仅为薄壳。
        """
        return parse_response_items(text)

    def _build_entry(
        self,
        extracted: dict[str, str],
        rule: dict,
        rule_id: str,
        page: int,
        url: str,
        authority: str,
    ) -> dict:
        """构建标准化 entry dict（薄壳，拼装已抽至 ott_sdk.pipeline）。

        ``authority`` 非空时作为 entry 的 authority/source_key（federation
        多 authority 命名空间隔离）；为空回退 ``rule:{rule_id}``。
        时间戳仍在此生成并注入：纯函数 ``build_entry`` 不自己取时间。
        """
        return build_entry(
            extracted,
            rule,
            rule_id,
            page,
            url,
            authority,
            datetime.now(timezone.utc).isoformat(),
        )
