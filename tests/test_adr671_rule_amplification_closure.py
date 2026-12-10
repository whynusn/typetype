"""ADR-671：L1 规则执行放大收口。

ADR-670 收了外部元数据集合，rule 内嵌对象是其明示局限：
extract 字段数 × 条目数决定正则子进程/CSS 解析次数，
transform replace 可指数膨胀（a->aa 连做 20 次，1000 字
变 10 亿字实测 17.6s），CSS 逐字段重解析整页 HTML
（50 字段 × 66KB 实测 2.5s/条目），非 str spec / 非 dict
replace 在执行中途抛 AttributeError 穿透刷新。
"""

from __future__ import annotations

from src.backend.integration.ott_rule_interpreter import (
    extract_field,
    extract_fields,
)
from src.backend.ott_sdk.limits import (
    MAX_CSS_SELECTOR_CHARS,
    MAX_RULE_CSS_CALLS,
    MAX_RULE_EXTRACT_FIELDS,
    MAX_RULE_HEADERS,
    MAX_RULE_REGEX_CALLS,
    MAX_RULE_REPLACE_ENTRIES,
    MAX_RULE_TRANSFORMS,
    MAX_TRANSFORM_VALUE_CHARS,
    replace_bounded,
)
from src.backend.ott_sdk.pipeline import check_rule_shape
from src.backend.ott_sdk.rule import apply_transforms_to_entry, extract_json_path


def _rule(**overrides) -> dict:
    base = {
        "request": {"url": "https://x.example/list"},
        "extract": {"title": "$.title", "content": "$.content"},
    }
    base.update(overrides)
    return base


def test_replace_bounded_growth_guard() -> None:
    # 恰达上限放行，超限跳过且不物化
    assert replace_bounded("a" * 10, "a", "aa", 20) == "a" * 20
    assert replace_bounded("a" * 11, "a", "aa", 20) == "a" * 11
    # 空 old 在每个间隙插入，同样预估
    assert replace_bounded("ab", "", "xyz", 5) == "ab"
    assert replace_bounded("ab", "", "-", 5) == "-a-b-"
    # 无出现原样返回；已超上限允许缩短型替换
    assert replace_bounded("abc", "z", "zz", 3) == "abc"
    assert replace_bounded("a" * 100, "aa", "b", 10) == "b" * 50


def test_transform_replace_exponential_growth_capped() -> None:
    out = apply_transforms_to_entry(
        {"content": "a" * 1000}, ["replace"] * 20, {"a": "aa"}
    )
    assert len(out["content"]) <= MAX_TRANSFORM_VALUE_CHARS
    # 合法扩写不受影响
    out = apply_transforms_to_entry({"content": "甲乙"}, ["replace"], {"甲": "甲甲"})
    assert out["content"] == "甲甲乙"


def test_transform_and_replace_counts_capped_on_direct_call() -> None:
    # 纵深防御：直调方超限部分不执行（第 33 个 trim 无可见
    # 效果，用 replace 计数验证截断点）
    transforms = ["trim"] * MAX_RULE_TRANSFORMS + ["truncate"]
    out = apply_transforms_to_entry({"c": "x" * 3000}, transforms, {})
    assert len(out["c"]) == 3000
    replace_map = {f"z{i}": "y" for i in range(MAX_RULE_REPLACE_ENTRIES + 1)}
    replace_map["a"] = "b"  # 超限尾部，不应执行
    out = apply_transforms_to_entry({"c": "a"}, ["replace"], replace_map)
    assert out["c"] == "a"


def test_check_rule_shape_rejects_oversized_rule() -> None:
    extract = {f"f{i}": "$.x" for i in range(MAX_RULE_EXTRACT_FIELDS + 1)}
    assert check_rule_shape(_rule(extract=extract), 1) == "rule_too_large"
    extract = {f"f{i}": "$.x" for i in range(MAX_RULE_EXTRACT_FIELDS)}
    assert check_rule_shape(_rule(extract=extract), 1) is None
    assert (
        check_rule_shape(_rule(transform=["trim"] * (MAX_RULE_TRANSFORMS + 1)), 1)
        == "rule_too_large"
    )
    replace = {f"z{i}": "y" for i in range(MAX_RULE_REPLACE_ENTRIES + 1)}
    assert check_rule_shape(_rule(replace=replace), 1) == "rule_too_large"
    headers = {f"X-{i}": "v" for i in range(MAX_RULE_HEADERS + 1)}
    rule = _rule(request={"url": "https://x.example", "headers": headers})
    assert check_rule_shape(rule, 1) == "rule_too_large"
    rule = _rule(extract={"t": "$." + "x" * 10_001})
    assert check_rule_shape(rule, 1) == "rule_too_large"


def test_check_rule_shape_rejects_bad_nested_types() -> None:
    # 此前这些形态执行中途抛 AttributeError 穿透刷新
    assert check_rule_shape(_rule(extract={"t": 123}), 1) == "bad_request_or_extract"
    assert check_rule_shape(_rule(transform="trim"), 1) == "bad_request_or_extract"
    assert check_rule_shape(_rule(transform=[1]), 1) == "bad_request_or_extract"
    assert check_rule_shape(_rule(replace=["a"]), 1) == "bad_request_or_extract"
    assert check_rule_shape(_rule(replace={"a": 1}), 1) == "bad_request_or_extract"
    rule = _rule(request={"url": "https://x.example", "headers": {"X-A": 1}})
    assert check_rule_shape(rule, 1) == "bad_request_or_extract"
    assert check_rule_shape(_rule(), 1) is None


def test_extract_fields_oversized_and_bad_spec() -> None:
    extract = {f"f{i}": "$.x" for i in range(MAX_RULE_EXTRACT_FIELDS + 1)}
    assert extract_fields({"x": "v"}, extract) == {}
    assert extract_field({"x": "v"}, 123) == ""  # type: ignore[arg-type]
    assert extract_fields({"x": "v"}, {"t": "$.x", 1: "$.x"}) == {"t": "v"}  # type: ignore[dict-item]


def test_css_selector_length_cap_and_shared_parse() -> None:
    html = "<div>" + "<p class='x'>hello</p>" * 50 + "</div>"
    assert extract_field(html, "." + "x" * MAX_CSS_SELECTOR_CHARS) == ""
    spec = {f"f{i}": ".x" for i in range(10)}
    result = extract_fields(html, spec)
    assert result == {f"f{i}": "hello" for i in range(10)}


def test_extract_budget_regex_and_css() -> None:
    budget = {"regex": MAX_RULE_REGEX_CALLS, "css": MAX_RULE_CSS_CALLS}
    assert extract_field("abc123", r"/(?P<content>\d+)/", budget=budget) == ""
    assert extract_field("<p class='x'>hi</p>", ".x", budget=budget) == ""
    budget = {}
    assert extract_field("<p class='x'>hi</p>", ".x", budget=budget) == "hi"
    assert budget == {"css": 1}


def test_json_path_parts_and_wildcards_capped() -> None:
    data = {"a": {"b": "v"}}
    assert extract_json_path(data, "$.a.b") == "v"
    deep = "$." + ".".join(["a"] * 65)
    assert extract_json_path(data, deep) == ""
    wild = "$.a" + "[*]" * 9
    assert extract_json_path({"a": [[[[[[[[["v"]]]]]]]]]}, wild) == ""
    assert extract_json_path({"a": [{"t": "v"}]}, "$.a[*].t") == "v"
    index_deep = "$" + "[0]" * 65
    assert extract_json_path([["v"]], index_deep) == ""
