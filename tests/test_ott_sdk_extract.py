"""OTT SDK extract_spec 分派判定测试（Phase 3b-part9）。

本测试只引 ott_sdk.extract（不引解释器，不做子进程/bs4/网络）：
classify_extract_spec / regex_pattern / first_group_value 的口径
必须与原 integration/ott_rule_interpreter.py 的 extract_field /
_first_group_value 逐项一致。
"""

from src.backend.ott_sdk.extract import (
    EXTRACT_CSS,
    EXTRACT_JSON,
    EXTRACT_REGEX,
    EXTRACT_STRINGIFY,
    classify_extract_spec,
    first_group_value,
    regex_pattern,
)


def test_classify_empty_and_dollar_stringify():
    assert classify_extract_spec("") == EXTRACT_STRINGIFY
    assert classify_extract_spec("$") == EXTRACT_STRINGIFY
    assert classify_extract_spec("  $  ") == EXTRACT_STRINGIFY


def test_classify_json_branches():
    assert classify_extract_spec("$.title") == EXTRACT_JSON
    assert classify_extract_spec("$[0]") == EXTRACT_JSON
    assert classify_extract_spec("$[*].title") == EXTRACT_JSON
    assert classify_extract_spec("  $.a.b  ") == EXTRACT_JSON
    # "$x" 既非 "$." / "$[" 亦非 "$"，落入 CSS 分支（原实现口径）
    assert classify_extract_spec("$x") == EXTRACT_CSS


def test_classify_regex_branches():
    assert classify_extract_spec("/Name: (?P<name>.*)/") == EXTRACT_REGEX
    assert classify_extract_spec("(?P<name>.*)") == EXTRACT_REGEX
    assert classify_extract_spec("Name: (?P<name>.*)") == EXTRACT_REGEX
    # 单字符 "/" 同时满足开头与结尾，属正则分支（原实现口径）
    assert classify_extract_spec("/") == EXTRACT_REGEX


def test_classify_css_and_whitespace_quirk():
    assert classify_extract_spec(".content p") == EXTRACT_CSS
    assert classify_extract_spec("div > span") == EXTRACT_CSS
    # 仅空白不是 falsy，strip 后为空串，落入 CSS 分支而非
    # stringify（原实现口径：调用方 CSS 提取对空选择器返回 ""）
    assert classify_extract_spec("   ") == EXTRACT_CSS


def test_regex_pattern_slash_and_named_group():
    assert regex_pattern("/Name: (?P<name>.*)/") == "Name: (?P<name>.*)"
    assert regex_pattern("(?P<name>.*)") == "(?P<name>.*)"
    assert regex_pattern("  /a/  ") == "a"
    assert regex_pattern("/") == ""


def test_first_group_value_priority_and_fallback():
    assert first_group_value(None) == ""
    assert first_group_value({}) == ""
    assert first_group_value({"content": "", "title": ""}) == ""
    # 优先 content/title/text/name 顺序
    assert first_group_value({"title": "T", "content": "C"}) == "C"
    assert first_group_value({"name": "N", "text": "T"}) == "T"
    assert first_group_value({"name": "N"}) == "N"
    # 无优先键时取第一个非空值
    assert first_group_value({"a": "", "b": "B", "c": "C"}) == "B"
