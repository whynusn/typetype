"""OTT SDK 执行管线纯核心测试（Phase 3b-part4）。

本测试只引 ott_sdk.pipeline（末尾的薄壳同一性断言除外）：
校验、规划、解析与身份不得依赖 Qt、应用配置、网络（含
DNS）、日志、httpx、bs4、子进程与 DSL 求值。断言逐条对应
ott_sdk.pipeline 模块文档中的不变式，以及原
integration/ott_rule_interpreter.py 的行为。
"""

import hashlib
import json

from src.backend.ott_sdk.pipeline import (
    PaginationPlan,
    accumulate_response_text,
    check_rule_shape,
    entry_identity,
    entry_source_label,
    entry_tags,
    entry_title,
    normalize_request_body,
    normalize_request_headers,
    normalize_request_method,
    parse_response_items,
    plan_pagination,
    resolve_entry_authority,
)

API_LEVEL = 2


def _rule(**overrides):
    rule = {
        "request": {"url": "https://example.com/api", "method": "GET"},
        "extract": {"title": "$.title", "content": "$.content"},
    }
    rule.update(overrides)
    return rule


# ---------------------------------------------------------------------------
# 规则形态校验
# ---------------------------------------------------------------------------


def test_check_rule_shape_accepts_valid_rule():
    assert check_rule_shape(_rule(), API_LEVEL) is None


def test_check_rule_shape_rejects_non_dict():
    assert check_rule_shape([], API_LEVEL) == "not_a_rule"
    assert check_rule_shape(None, API_LEVEL) == "not_a_rule"


def test_check_rule_shape_rejects_bad_request_or_extract():
    assert check_rule_shape(_rule(request=["x"]), API_LEVEL) == "bad_request_or_extract"
    assert check_rule_shape(_rule(extract="$.x"), API_LEVEL) == "bad_request_or_extract"
    # 空 list 经 `or {}` 回落为 {}，与原实现一致，通过形态校验
    assert check_rule_shape(_rule(request=[]), API_LEVEL) is None


def test_check_rule_shape_rejects_steps_with_transform_or_replace():
    assert (
        check_rule_shape(_rule(steps=[{"op": "x"}], transform=["trim"]), API_LEVEL)
        == "steps_and_transform"
    )
    assert (
        check_rule_shape(_rule(steps=[{"op": "x"}], replace={"a": "b"}), API_LEVEL)
        == "steps_and_transform"
    )
    assert check_rule_shape(_rule(steps=[{"op": "x"}]), API_LEVEL) is None


def test_check_rule_shape_api_level():
    assert check_rule_shape(_rule(rights={"min_api_level": 2}), API_LEVEL) is None
    assert (
        check_rule_shape(_rule(rights={"min_api_level": 3}), API_LEVEL) == "api_level"
    )
    assert (
        check_rule_shape(_rule(rights={"min_api_level": "2"}), API_LEVEL) == "api_level"
    )
    # rights 非 dict 时跳过该项检查（原实现 isinstance 守卫）
    assert (
        check_rule_shape(_rule(rights=["x"]), API_LEVEL) == "api_level"
    )  # ADR-724 rights 畸形 fail-closed


# ---------------------------------------------------------------------------
# 请求归一化
# ---------------------------------------------------------------------------


def test_normalize_request_method():
    assert normalize_request_method({}) == "GET"
    assert normalize_request_method({"method": "post"}) == "POST"
    assert normalize_request_method({"method": "DELETE"}) == "GET"


def test_normalize_request_headers():
    assert normalize_request_headers({}) == {}
    assert normalize_request_headers({"headers": None}) == {}
    assert normalize_request_headers({"headers": ["x"]}) == {}
    assert normalize_request_headers({"headers": {"A": "b"}}) == {"A": "b"}


def test_normalize_request_body():
    assert normalize_request_body(None) is None
    assert normalize_request_body("raw") == "raw"
    assert normalize_request_body(b"raw") == b"raw"
    assert normalize_request_body({"a": 1}) == json.dumps({"a": 1}, ensure_ascii=False)
    assert normalize_request_body([1, 2]) == "[1, 2]"
    assert normalize_request_body(42) == "42"
    assert normalize_request_body(True) == "True"
    assert normalize_request_body({1, 2}) is None


# ---------------------------------------------------------------------------
# 分页规划
# ---------------------------------------------------------------------------


def test_plan_pagination_defaults():
    assert plan_pagination({}, 5) == PaginationPlan(
        page_param="page", page_start=1, page_step=1, effective_max_pages=5
    )


def test_plan_pagination_custom_and_caps():
    plan = plan_pagination({"param": "p", "start": 3, "step": 2, "max_pages": 100}, 5)
    assert plan == PaginationPlan(
        page_param="p", page_start=3, page_step=2, effective_max_pages=5
    )
    # 规则 max_pages 小于调用方值时取规则值；硬上限 20
    assert plan_pagination({"max_pages": 2}, 5).effective_max_pages == 2
    assert plan_pagination({"max_pages": 100}, 100).effective_max_pages == 20


def test_plan_pagination_step_zero_or_negative_normalized():
    assert plan_pagination({"step": 0}, 5).page_step == 1
    assert plan_pagination({"step": -3}, 5).page_step == 1


def test_plan_pagination_illegal_returns_none():
    assert plan_pagination({"start": True}, 5) is None
    assert plan_pagination({"start": "abc"}, 5) is None
    assert plan_pagination({"max_pages": "abc"}, 5) is None
    assert plan_pagination({"step": None}, 5) is None


def test_plan_pagination_non_dict_and_bad_param():
    assert plan_pagination(["x"], 5) == PaginationPlan(
        page_param="page", page_start=1, page_step=1, effective_max_pages=5
    )
    assert plan_pagination({"param": ""}, 5).page_param == "page"
    assert plan_pagination({"param": 7}, 5).page_param == "page"
    # 字符串分页整数经 int() 直转，与原实现一致
    assert plan_pagination({"start": "2"}, 5).page_start == 2


# ---------------------------------------------------------------------------
# 响应解析
# ---------------------------------------------------------------------------


def test_parse_response_items():
    assert parse_response_items('[{"a": 1}]') == [{"a": 1}]
    assert parse_response_items('{"items": [1, 2]}') == [1, 2]
    assert parse_response_items('{"entries": [1]}') == [1]
    assert parse_response_items('{"data": [1]}') == [1]
    assert parse_response_items('{"results": [1]}') == [1]
    assert parse_response_items('{"list": [1]}') == [1]
    assert parse_response_items('{"title": "x"}') == [{"title": "x"}]
    assert parse_response_items("not json") == []
    assert parse_response_items("") == []
    # 深度炸弹：超限即空结果，不抛 RecursionError
    assert parse_response_items("[" * 300) == []


# ---------------------------------------------------------------------------
# entry 纯构件
# ---------------------------------------------------------------------------


def test_entry_title_fallback():
    assert entry_title({"title": "T", "content": "C"}) == "T"
    assert entry_title({"title": "", "content": "x" * 100}) == "x" * 60
    assert entry_title({"content": ""}) == ""


def test_entry_identity_content_only_and_revision_with_page():
    content = "hello"
    url = "https://example.com/api"
    entry_id_1, rev_1 = entry_identity(content, url, 1)
    entry_id_2, rev_2 = entry_identity(content, url, 2)
    assert entry_id_1 == entry_id_2
    assert entry_id_1 == hashlib.sha256(content.encode()).hexdigest()[:16]
    assert rev_1 != rev_2
    assert rev_1 == hashlib.sha256(f"{url}:1".encode()).hexdigest()[:12]
    assert len(entry_id_1) == 16 and len(rev_1) == 12


def test_resolve_entry_authority():
    assert resolve_entry_authority("auth", "r1") == ("auth", "auth")
    assert resolve_entry_authority("", "r1") == ("rule:r1", "rule:r1")


def test_entry_source_label_and_tags():
    assert entry_source_label({"label": "L"}, "r1") == "L"
    assert entry_source_label({}, "r1") == "r1"
    assert entry_tags({"tags": ["a"]}) == ["a"]
    assert entry_tags({"tags": "a"}) == []
    assert entry_tags({}) == []


# ---------------------------------------------------------------------------
# 薄壳同一性：解释器仍转发同一纯函数
# ---------------------------------------------------------------------------


def test_integration_reexports_sdk_pipeline_core():
    from src.backend.integration import ott_rule_interpreter as legacy

    assert legacy.OttRuleInterpreter._normalize_body is normalize_request_body
    client = legacy.OttRuleInterpreter.__new__(legacy.OttRuleInterpreter)
    assert client._parse_response('{"items": [1]}') == parse_response_items(
        '{"items": [1]}'
    )


# ---------------------------------------------------------------------------
# 流式响应截断（Phase 3b-part14：原 OttRuleInterpreter._fetch 内循环）
# ---------------------------------------------------------------------------


def test_accumulate_response_text_multi_chunk_and_exact_cap():
    assert accumulate_response_text(["ab", "cd", "ef"], 10) == "abcdef"
    assert accumulate_response_text(["ab", "cd", "ef"], 4) == "abcd"
    assert accumulate_response_text(["abcdef"], 6) == "abcdef"


def test_accumulate_response_text_truncates_mid_chunk_and_stops():
    seen = []

    def gen():
        for chunk in ["ab", "cdef", "gh"]:
            seen.append(chunk)
            yield chunk

    assert accumulate_response_text(gen(), 4) == "abcd"
    # 截断当块即停：后续块 "gh" 不应被消费
    assert seen == ["ab", "cdef"]


def test_accumulate_response_text_skips_empty_and_zero_cap():
    assert accumulate_response_text(["", "a", "", "b"], 10) == "ab"
    assert accumulate_response_text(["a", "b"], 0) == ""
    assert accumulate_response_text(["a", "b"], -5) == ""
    assert accumulate_response_text([], 10) == ""
