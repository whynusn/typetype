"""OTT SDK：统一执行门控纯核心（Phase 3b-part5）。

边界与 ott_sdk.pipeline 相同：仅标准库，无 Qt、无应用配置、
无网络（含 DNS 解析）、无日志、无 httpx、无 bs4、无子进程、
无 DSL 求值。

本机把 ``OttRuleInterpreter.list_entries`` 前置的纯门控串成
单一对象 ``RuleExecutionPlan``，调用方按原顺序逐段消费它，
而不是在多处重复拼“校验 → 权限 → Content-Type → 分页”
的判断；网络与执行段仍在调用方，顺序与语义均与原实现一致：

1. 形态校验（``check_rule_shape``）→ 拒绝则 ``[]``；
2. URL 校验（调用方 ``validate_url``，DNS 段）→ 拒绝则
   ``[]``，域名解析失败则 ``None``（本机不覆盖此段）；
3. permissions.network 白名单（本机 ``permissions_ok``）→
   拒绝则 ``[]``；
4. Content-Type 声明（本机 ``requires_content_type`` /
   ``content_type_ok``）→ 含请求体（``request.body`` 或
   ``steps``）却未声明则 ``[]``；
5. 请求体求值（调用方 DSL 段）→ 求值失败则 ``[]``
   （本机不覆盖此段）；
6. 分页规划（本机 ``pagination``）→ 规划失败则 ``[]``。

本机不做（仍在解释器）：
- ``validate_url`` / ``_resolve_host`` / ``_url_dns_failed`` /
  ``_pin_url``：DNS 与请求时重解析，属网络层（``_url_dns_failed``
  的纯分类段已抽至 ``ott_sdk.url.dns_failure_host``，Phase
  3b-part10）。
- ``_build_request_body`` 的 DSL 求值分支：``run_steps``
  属执行层。
- ``_fetch``：httpx 抓取与流式截断，属执行层。
- 抓取循环本身：分页 URL 模板替换后仍须逐页
  ``validate_url``（DNS），故循环留在解释器；本机只提供
  循环消费的 ``PaginationPlan``。
- TOFU 确认：manifest 级信任决策在 ott_sdk.trust，不在
  规则级执行门控内；规则执行的前提是订阅已通过信任门，
  调用方在构造解释器之前已完成该段，不在此重复判定。

不变式（自原实现逐条保留，改动任一条即改语义）：
- 形态校验顺序与原因码与 pipeline.check_rule_shape 一致；
  形态已拒绝的规则，其余字段均为回落默认值，调用方必须
  先停在形态段，不得继续读后面的字段（原实现同样在形态
  段直接返回，不会走到后面各段）。
- permissions 段口径与原实现一致：``rule.get("permissions")
  or {}``；未声明 network 列表 → 通过；声明后 URL host
  不在白名单内 → 不通过。URL 非字符串时本机按空 host
  计（原实现 URL 段已先拒绝非字符串 URL，权限段不可达，
  故该回落不改变任何可达语义）。
- Content-Type 段口径与原实现一致：``steps`` 非 None 或
  ``request`` 含 ``body`` 键时才要求声明；声明判定大小写
  不敏感；请求头非 dict 时按无声明计（原实现
  ``normalize_request_headers`` 同样回落为 ``{}``）。
- 分页段口径与 pipeline.plan_pagination 一致：非 dict
  的 pagination 取缺省；任一分页整数非法 → 规划失败；
  有效页数 = ``min(调用方 max_pages, 规则 max_pages, 20)``。
- ``rejection_reason`` 只汇总纯段（形态 → 权限 →
  Content-Type → 分页），不含 URL 与请求体段：调用方
  仍须在对应位置做 URL 与请求体判定，不得用本方法
  的返回值一次性替代整条 ``list_entries`` 前置链。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .pipeline import PaginationPlan, check_rule_shape, plan_pagination
from .rule import DEFAULT_MAX_PAGES, declares_content_type, url_allowed_by_permissions


@dataclass
class RuleExecutionPlan:
    """一条 L1 规则的纯执行门控（调用方按原顺序逐段消费）。

    字段均为快照值，调用方应视为只读：形态已拒绝时其余字段
    为回落默认值；权限/Content-Type/分页字段只有在前面各段
    均通过时才有执行意义。
    """

    shape_reason: str | None
    url_template: str
    permissions_ok: bool
    requires_content_type: bool
    content_type_ok: bool
    pagination: PaginationPlan | None

    def __post_init__(self) -> None:
        # ADR-724：直达构造清洗——bool 只认真 bool（"false"
        # 字符串不冒充通过），毒化形状原因 fail-closed。
        if self.shape_reason is not None and not isinstance(self.shape_reason, str):
            self.shape_reason = "invalid_plan"
        if isinstance(self.shape_reason, str) and len(self.shape_reason) > 128:
            self.shape_reason = self.shape_reason[:128]
        if not isinstance(self.url_template, str) or len(self.url_template) > 8192:
            self.url_template = ""
        self.permissions_ok = self.permissions_ok is True
        self.requires_content_type = self.requires_content_type is not False
        self.content_type_ok = self.content_type_ok is True
        if not isinstance(self.pagination, PaginationPlan):
            self.pagination = None

    def rejection_reason(self) -> str | None:
        """纯段的首个拒绝原因，未拒绝返回 None。

        顺序即调用方消费顺序：形态原因码（见
        ``check_rule_shape``）→ ``"permissions"`` →
        ``"content_type"`` → ``"pagination"``。URL 与请求体
        段不在此列，调用方不得以此代替整条前置链。
        """
        # ADR-724：读侧再验，防构造后直写毒化字段绕过门控。
        if self.shape_reason is not None:
            return (
                self.shape_reason
                if isinstance(self.shape_reason, str)
                else "invalid_plan"
            )
        if self.permissions_ok is not True:
            return "permissions"
        if self.requires_content_type is not False and self.content_type_ok is not True:
            return "content_type"
        if not isinstance(self.pagination, PaginationPlan):
            return "pagination"
        return None


def plan_rule_execution(
    rule: Any, api_level: int, max_pages: int = DEFAULT_MAX_PAGES
) -> RuleExecutionPlan:
    """由一条规则与调用方约束得出统一执行门控。

    对任何 JSON 形态的输入均不抛异常：形态已拒绝的规则
    直接返回回落默认值（调用方先停在形态段）；请求头/
    permissions 取值口径见模块文档不变式。
    """
    shape_reason = check_rule_shape(rule, api_level)
    if not isinstance(rule, dict):
        return RuleExecutionPlan(
            shape_reason=shape_reason,
            url_template="",
            permissions_ok=True,
            requires_content_type=False,
            content_type_ok=True,
            pagination=None,
        )

    request_spec = rule.get("request") if isinstance(rule.get("request"), dict) else {}
    raw_url = request_spec.get("url", "")
    url_template = raw_url if isinstance(raw_url, str) else ""
    headers = request_spec.get("headers") or {}
    if not isinstance(headers, dict):
        headers = {}

    # ADR-724：permissions 原样直达判定，畸形声明 fail-closed
    # （此前 or {} 把毒化值洗成未声明放行）。
    permissions_ok = url_allowed_by_permissions(url_template, rule.get("permissions"))

    steps = rule.get("steps")
    requires_content_type = steps is not None or "body" in request_spec
    content_type_ok = (not requires_content_type) or declares_content_type(headers)

    pagination_raw = rule.get("pagination") or {}
    pagination = plan_pagination(pagination_raw, max_pages)

    return RuleExecutionPlan(
        shape_reason=shape_reason,
        url_template=url_template,
        permissions_ok=permissions_ok,
        requires_content_type=requires_content_type,
        content_type_ok=content_type_ok,
        pagination=pagination,
    )
