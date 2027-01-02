"""OTT SDK 统一执行门控测试（Phase 3b-part5）。

本测试只引 ott_sdk.execution（不引解释器，不做网络/DNS）：
形态、权限、Content-Type 与分页四段纯决策必须与原
integration/ott_rule_interpreter.py 的 list_entries 前置链
逐段一致；URL（DNS）与请求体（DSL 求值）段不在此列，
由解释器目标测试覆盖。
"""

from src.backend.ott_sdk.execution import RuleExecutionPlan, plan_rule_execution

API_LEVEL = 2


def _rule(**overrides):
    rule = {
        "request": {"url": "https://example.com/api", "method": "GET"},
        "extract": {"title": "$.title", "content": "$.content"},
    }
    rule.update(overrides)
    return rule


# ---------------------------------------------------------------------------
# 全通过基线
# ---------------------------------------------------------------------------


def test_valid_rule_plan_is_fully_open():
    plan = plan_rule_execution(_rule(), API_LEVEL)
    assert plan.shape_reason is None
    assert plan.url_template == "https://example.com/api"
    assert plan.permissions_ok is True
    assert plan.requires_content_type is False
    assert plan.content_type_ok is True
    assert plan.pagination is not None
    assert plan.pagination.page_param == "page"
    assert plan.pagination.page_start == 1
    assert plan.pagination.page_step == 1
    assert plan.rejection_reason() is None


def test_non_dict_rule_plan_only_carries_shape_rejection():
    plan = plan_rule_execution([], API_LEVEL)
    assert plan.shape_reason == "not_a_rule"
    assert plan.url_template == ""
    assert plan.pagination is None
    assert plan.rejection_reason() == "not_a_rule"


# ---------------------------------------------------------------------------
# 形态段
# ---------------------------------------------------------------------------


def test_shape_rejection_beats_later_stages():
    # 形态已拒绝时，后段字段为回落值且首个拒绝仍是形态原因；
    # 调用方必须先停在形态段（原实现同样直接返回）。
    rule = _rule(request=["x"], permissions={"network": ["other.com"]})
    plan = plan_rule_execution(rule, API_LEVEL)
    assert plan.shape_reason == "bad_request_or_extract"
    assert plan.rejection_reason() == "bad_request_or_extract"


def test_shape_api_level_rejection():
    rule = _rule(rights={"min_api_level": 99})
    assert plan_rule_execution(rule, API_LEVEL).shape_reason == "api_level"
    rule = _rule(rights={"min_api_level": API_LEVEL})
    assert plan_rule_execution(rule, API_LEVEL).shape_reason is None


def test_shape_steps_and_transform_rejection():
    rule = _rule(steps=[{"op": "trim"}], transform=["trim"])
    assert plan_rule_execution(rule, API_LEVEL).shape_reason == "steps_and_transform"


# ---------------------------------------------------------------------------
# 权限段
# ---------------------------------------------------------------------------


def test_permissions_mismatch_rejected():
    rule = _rule(permissions={"network": ["other.com"]})
    plan = plan_rule_execution(rule, API_LEVEL)
    assert plan.permissions_ok is False
    assert plan.rejection_reason() == "permissions"


def test_permissions_subdomain_and_undeclared_allowed():
    rule = _rule(permissions={"network": ["example.com"]})
    assert plan_rule_execution(rule, API_LEVEL).permissions_ok is True
    rule = _rule(permissions={"network": ["api.example.com"]})
    # URL host 为 example.com，不在 api.example.com 子域内
    assert plan_rule_execution(rule, API_LEVEL).permissions_ok is False
    assert plan_rule_execution(_rule(), API_LEVEL).permissions_ok is True


def test_permissions_rejection_beats_content_type_and_pagination():
    rule = _rule(
        permissions={"network": ["other.com"]},
        steps=[{"op": "trim"}],
        pagination={"start": "bad"},
    )
    plan = plan_rule_execution(rule, API_LEVEL)
    assert plan.rejection_reason() == "permissions"


# ---------------------------------------------------------------------------
# Content-Type 段
# ---------------------------------------------------------------------------


def test_content_type_required_by_steps_or_body():
    rule = _rule(steps=[{"op": "trim"}])
    plan = plan_rule_execution(rule, API_LEVEL)
    assert plan.requires_content_type is True
    assert plan.content_type_ok is False
    assert plan.rejection_reason() == "content_type"

    rule = _rule(request={"url": "https://example.com/api", "body": "{}"})
    plan = plan_rule_execution(rule, API_LEVEL)
    assert plan.requires_content_type is True
    assert plan.content_type_ok is False

    rule = _rule(
        steps=[{"op": "trim"}],
        request={
            "url": "https://example.com/api",
            "headers": {"content-type": "application/json"},
        },
    )
    plan = plan_rule_execution(rule, API_LEVEL)
    assert plan.requires_content_type is True
    assert plan.content_type_ok is True
    assert plan.rejection_reason() is None


def test_content_type_rejection_beats_pagination():
    rule = _rule(steps=[{"op": "trim"}], pagination={"start": "bad"})
    plan = plan_rule_execution(rule, API_LEVEL)
    assert plan.rejection_reason() == "content_type"


# ---------------------------------------------------------------------------
# 分页段
# ---------------------------------------------------------------------------


def test_pagination_custom_plan():
    rule = _rule(pagination={"param": "p", "start": 2, "step": 3, "max_pages": 4})
    plan = plan_rule_execution(rule, API_LEVEL, max_pages=5)
    assert plan.pagination is not None
    assert plan.pagination.page_param == "p"
    assert plan.pagination.page_start == 2
    assert plan.pagination.page_step == 3
    assert plan.pagination.effective_max_pages == 4
    assert plan.rejection_reason() is None


def test_pagination_illegal_is_last_stage_rejection():
    rule = _rule(pagination={"start": "bad"})
    plan = plan_rule_execution(rule, API_LEVEL)
    assert plan.pagination is None
    assert plan.rejection_reason() == "pagination"


def test_pagination_capped_at_twenty():
    rule = _rule(pagination={"max_pages": 99})
    plan = plan_rule_execution(rule, API_LEVEL, max_pages=99)
    assert plan.pagination is not None
    assert plan.pagination.effective_max_pages == 20


# ---------------------------------------------------------------------------
#  plan 对象的薄壳同一性：字段类型与默认值
# ---------------------------------------------------------------------------


def test_plan_is_a_plain_decision_record():
    plan = plan_rule_execution(_rule(), API_LEVEL)
    assert isinstance(plan, RuleExecutionPlan)
    assert plan.url_template == "https://example.com/api"
