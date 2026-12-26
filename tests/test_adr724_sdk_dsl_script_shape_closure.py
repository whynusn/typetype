"""ADR-724：ott_sdk DSL/脚本/规则直达面形状收口测试。

口径承接 ADR-719~723：bool 只认真 bool、数字串不冒充身份/
计数、安全门 fail-closed、限额毒化不绕守卫、校验在派发
之前、回包形状过滤、别名拷贝断开、毒化不驻留/不裸崩。
合法语义逐字保留（DSL coerce_bool 的 bool(v)、checksum
未声明放行、permissions 未声明无约束等）。
"""

import math

import pytest

from src.backend.ott_sdk import (
    dsl_collection,
    dsl_crypto,
    dsl_effects,
    dsl_encode,
    dsl_engine,
    dsl_hash,
    dsl_value,
    execution,
    extract,
    normalize,
    pipeline,
    rule,
    script_download,
    script_entries,
    script_gate,
    script_output,
    script_safety,
)

NAN = float("nan")
INF = float("inf")
BIG = 10**30
HUGE = "x" * 100_000


# ── 脚本安全门 ──────────────────────────────────────────────


@pytest.mark.parametrize("min_level", [True, 1.9, "1", "false", -1, [1], NAN])
def test_script_gate_rejects_fake_levels(min_level):
    assert script_gate.classify_script_api_level(min_level, 2) == "invalid"


@pytest.mark.parametrize("client", [NAN, INF, "2", True, None, -1])
def test_script_gate_poisoned_client_never_passes(client):
    assert script_gate.classify_script_api_level(1, client) == "invalid"


def test_script_gate_legit_levels():
    assert script_gate.classify_script_api_level(None, 2) is None
    assert script_gate.classify_script_api_level(0, 2) is None
    assert script_gate.classify_script_api_level(2, 2) is None
    assert script_gate.classify_script_api_level(3, 2) == "too_high"
    assert script_gate.classify_script_api_level(BIG, 2) == "too_high"


@pytest.mark.parametrize(
    "url",
    [
        "https://2130706433/s.py",
        "https://0x7f000001/s.py",
        "https://0177.0.0.1/s.py",
        "https://127.1/s.py",
        "https://017700000001/s.py",
        "https://0/s.py",
        "https://foo.localhost/s.py",
        "https://host.local/s.py",
        "https://example.com:99999/s.py",
        "https://user:pass@example.com/s.py",
        "https://127..0.1/s.py",
    ],
)
def test_script_url_numeric_ip_and_shape_bypasses_rejected(url):
    assert script_download.validate_script_url(url) is False


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com/s.py",
        "https://8.8.8.8/s.py",
        "https://134744072/s.py",
        "https://[2606:4700:4700::1111]/s.py",
    ],
)
def test_script_url_legit_public_passes(url):
    assert script_download.validate_script_url(url) is True


def test_checksum_poisoned_expected_never_passes():
    assert script_download.checksum_matches("x", ["a"]) is False
    assert script_download.checksum_matches("x", 123) is False
    assert script_download.checksum_matches(["x"], "ab" * 32) is False
    # 未声明 checksum 放行是既有协议口径，保留。
    assert script_download.checksum_matches("x", "") is True
    assert script_download.checksum_matches("x", None) is True


def test_script_cache_key_poison():
    with pytest.raises(ValueError):
        script_download.script_cache_key(["a"])  # type: ignore[arg-type]
    assert script_download.script_cache_key("https://e/\ud800").startswith("script-")


@pytest.mark.parametrize("max_bytes", [NAN, INF, "5", True, -1])
def test_accumulate_script_text_poisoned_limit_rejected_before_consume(max_bytes):
    consumed = []

    def gen():
        consumed.append(1)
        yield "abc"

    with pytest.raises(script_download.ScriptTooLargeError):
        script_download.accumulate_script_text(gen(), max_bytes)
    assert consumed == []


def test_accumulate_script_text_shape():
    with pytest.raises(script_download.ScriptTooLargeError):
        script_download.accumulate_script_text("abc", 10)  # type: ignore[arg-type]
    with pytest.raises(script_download.ScriptTooLargeError):
        script_download.accumulate_script_text(iter([b"ab"]), 10)  # type: ignore[arg-type]
    assert script_download.accumulate_script_text(iter(["ab", "cd"]), 4) == "abcd"


def test_validate_script_source_poison():
    for source in (123, None, ["import os"], b"import os", "x" * (1024 * 1024 + 1)):
        report = script_safety.validate_script_source(source)  # type: ignore[arg-type]
        assert report.valid is False
    report = script_safety.validate_script_source("import os\n" * 5000, HUGE)
    assert report.valid is False
    assert len(report.issues) <= 1000
    assert len(report.issues[0].path) <= 512
    assert script_safety.validate_script_source("x = 1\n").valid is True
    assert script_safety.validate_script_source("x = '\x00'\n").valid is False


def test_validation_report_poison_fails_closed():
    report = script_safety.ValidationReport(issues="abc")  # type: ignore[arg-type]
    assert report.valid is False
    assert report.to_dict()["valid"] is False
    issue = script_safety.ValidationIssue(["a"], HUGE, {"x": 1})  # type: ignore[arg-type]
    assert issue.code == "" and len(issue.path) == 512 and issue.message == ""


def test_script_entries_shape():
    assert script_entries.normalize_script_entries("ab", "auth") == []  # type: ignore[arg-type]
    assert script_entries.normalize_script_entries({"hello": 1}, "auth") == []  # type: ignore[arg-type]
    entries = [{"content": "hi"}]
    assert script_entries.normalize_script_entries(entries, "a", max_entries=0) == []
    assert script_entries.normalize_script_entries(entries, "a", max_entries=NAN) == []  # type: ignore[arg-type]
    built = script_entries.build_script_entry({"content": "hi"}, ["evil"])  # type: ignore[arg-type]
    assert built is not None and built["authority"] == "script:unknown"
    assert (
        script_entries.build_script_entry(
            {"content": "x" * 100},
            "a",
            max_content_bytes=NAN,  # type: ignore[arg-type]
        )
        is None
    )
    built = script_entries.build_script_entry({"content": "\ud800x"}, "a")
    assert built is not None and "\ud800" not in built["content"]


def test_script_output_shape():
    assert script_output.summarize_script_stderr(["a"]) == "stderr 空（0 字节）"  # type: ignore[arg-type]
    assert script_output.stdout_within_limit("x" * 100, INF) is False  # type: ignore[arg-type]
    assert script_output.stdout_within_limit(["x"], 10) is False  # type: ignore[arg-type]
    assert script_output.parse_script_stdout(123) == ("bad_json", None)  # type: ignore[arg-type]
    assert script_output.parse_script_stdout(b"[1]") == ("bad_json", None)  # type: ignore[arg-type]
    assert script_output.parse_script_stdout("[1]") == ("ok", [1])


# ── DSL 值/引擎 ─────────────────────────────────────────────


def test_dsl_value_poison():
    with pytest.raises(dsl_value.DslValueError):
        dsl_value.value_bytes([1], "x")  # type: ignore[arg-type]
    with pytest.raises(dsl_value.DslValueError):
        dsl_value.value_bytes([1], NAN)  # type: ignore[arg-type]
    with pytest.raises(dsl_value.DslValueError):
        dsl_value.coerce_str(10**10000)
    with pytest.raises(dsl_value.DslValueError):
        dsl_value.coerce_int("1_000")
    assert dsl_value.coerce_int(" +42 ") == 42
    # coerce_bool 是 DSL 既有语义 bool(v)，逐字保留。
    assert dsl_value.coerce_bool("false") is True
    with pytest.raises(dsl_value.DslValueError):
        dsl_value.bit_shift(1, 10**7, NAN)  # type: ignore[arg-type]
    with pytest.raises(dsl_value.DslValueError):
        dsl_value.bit_shift(1, 20, INF)  # type: ignore[arg-type]
    assert dsl_value.bit_shift(1, 20, 8388608) == 1 << 20
    with pytest.raises(dsl_value.DslValueError):
        dsl_value.int_binop(lambda a, b: ["x"])(1, 2)


def test_dsl_encode_collection_hash_crypto_poison():
    with pytest.raises(dsl_value.DslValueError):
        dsl_encode.utf8_encode("\ud800")
    with pytest.raises(dsl_value.DslValueError):
        dsl_encode.url_encode("\ud800")
    with pytest.raises(dsl_value.DslValueError):
        dsl_encode.concat(HUGE * 20, HUGE * 20)
    with pytest.raises(dsl_value.DslValueError):
        dsl_collection.url_query("https://e/?a=" + HUGE * 20, "a")
    with pytest.raises(dsl_value.DslValueError):
        dsl_hash.xor(b"x" * (1024 * 1024 + 1), b"y" * (1024 * 1024 + 1))
    with pytest.raises(dsl_value.DslValueError):
        dsl_crypto.aes_cbc_encrypt(b"0" * 16, b"0" * 16, b"x" * (1024 * 1024 + 1))
    assert dsl_encode.concat("a", "b") == "ab"


def test_dsl_effects_poison():
    with pytest.raises(dsl_value.DslValueError):
        dsl_effects.unix_from_epoch(NAN)
    with pytest.raises(dsl_value.DslValueError):
        dsl_effects.unix_from_epoch("123")  # type: ignore[arg-type]
    with pytest.raises(dsl_value.DslValueError):
        dsl_effects.iso_from_datetime("2026")  # type: ignore[arg-type]
    with pytest.raises(dsl_value.DslValueError):
        dsl_effects.random_int(1, 5, lambda a, b: ["x"])  # type: ignore[arg-type]
    with pytest.raises(dsl_value.DslValueError):
        dsl_effects.random_int(1, 5, lambda a, b: 999)
    guard = {"max_input_chars": NAN, "has_nested_quantifier": lambda p: False}
    assert dsl_effects.regex_input_allowed("a", "b", **guard) is False  # type: ignore[arg-type]
    fold = {"max_input_chars": 10, "has_nested_quantifier": lambda p: False}

    def boom(*args):
        raise RuntimeError

    assert dsl_effects.regex_extract("t", "p", boom, **fold) == ""
    assert dsl_effects.regex_replace("t", "p", "r", boom, **fold) == "t"


def test_engine_limits_poison_cleaned():
    limits = dsl_engine.EngineLimits(max_value_bytes=NAN, max_depth=INF, max_steps="x")  # type: ignore[arg-type]
    assert limits.max_value_bytes == 1_048_576
    assert limits.max_depth == 32
    assert limits.max_steps == 8
    with pytest.raises(dsl_engine.DslEngineError):
        dsl_engine.evaluate_expression(HUGE * 20, {}, limits)
    with pytest.raises(dsl_engine.DslEngineError):
        dsl_engine.evaluate_expression(1, {}, None)  # type: ignore[arg-type]
    with pytest.raises(dsl_engine.DslEngineError):
        dsl_engine.evaluate_expression({"fn": "f", "args": []}, None)  # type: ignore[arg-type]


def test_engine_value_shape_and_alias():
    cyclic: list = []
    cyclic.append(cyclic)
    for value in (NAN, INF, cyclic, {1, 2}, object(), (1, 2)):
        with pytest.raises(dsl_engine.DslEngineError):
            dsl_engine.evaluate_expression(value, {})
    with pytest.raises(dsl_engine.DslEngineError):
        dsl_engine.evaluate_expression({"fn": "f", "args": []}, {"f": lambda: NAN})
    literal = {"a": [1]}
    result = dsl_engine.evaluate_expression(literal, {})
    assert result == literal and result is not literal
    assert result["a"] is not literal["a"]
    assert dsl_engine.evaluate_expression(1.5, {}) == 1.5


def test_engine_budget_and_depth_poison():
    with pytest.raises(dsl_engine.DslEngineError):
        dsl_engine.CallBudget(NAN).spend()  # type: ignore[arg-type]
    budget = dsl_engine.CallBudget(10)
    budget.calls = NAN  # type: ignore[assignment]
    with pytest.raises(dsl_engine.DslEngineError):
        budget.spend()
    with pytest.raises(dsl_engine.DslEngineError):
        dsl_engine.evaluate_with_budget(1, {}, dsl_engine.CallBudget(), depth=-1)
    with pytest.raises(dsl_engine.DslEngineError):
        dsl_engine.evaluate_with_budget(1, {}, dsl_engine.CallBudget(), depth=NAN)  # type: ignore[arg-type]


def test_engine_pipeline_validates_before_dispatch():
    calls = []
    prims = {"f": lambda: calls.append(1) or "x"}
    with pytest.raises(dsl_engine.DslEngineError):
        dsl_engine.run_pipeline([{"fn": "f", "args": []}, {"fn": 123}], prims)
    assert calls == []
    with pytest.raises(dsl_engine.DslEngineError):
        dsl_engine.run_pipeline([{"fn": "f", "args": []}], prims, initial=NAN)
    assert calls == []
    with pytest.raises(dsl_engine.DslEngineError):
        dsl_engine.resolve_refs("ab", "R")  # type: ignore[arg-type]


# ── rule / pipeline / execution / extract ───────────────────


def test_rule_permissions_malformed_declaration_denied():
    url = "https://evil.com/"
    assert rule.url_allowed_by_permissions(url, {"network": "example.com"}) is False
    assert rule.url_allowed_by_permissions(url, ["example.com"]) is False  # type: ignore[arg-type]
    assert rule.url_allowed_by_permissions(url, {"network": ("example.com",)}) is False
    # 未声明仍无约束（既有口径）。
    assert rule.url_allowed_by_permissions(url, None) is True  # type: ignore[arg-type]
    assert rule.url_allowed_by_permissions(url, {}) is True
    assert rule.url_allowed_by_permissions(url, {"network": []}) is True
    assert (
        rule.url_allowed_by_permissions(
            "https://api.example.com/", {"network": ["example.com"]}
        )
        is True
    )


def test_rule_misc_poison():
    assert rule.parse_numeric_ip_literal(["127"]) is None  # type: ignore[arg-type]
    assert rule.parse_numeric_ip_literal("0x" + "f" * 100000) is None
    assert rule.is_blocked_address("127.0.0.1") is True  # type: ignore[arg-type]
    assert rule.parse_page_int(1.9) is None
    assert rule.parse_page_int(b"5") is None  # type: ignore[arg-type]
    assert rule.parse_page_int(BIG) is None
    assert rule.parse_page_int("5") == 5
    assert rule.declares_content_type(["content-type"]) is False  # type: ignore[arg-type]
    assert rule.declares_content_type(None) is False  # type: ignore[arg-type]


def test_stringify_and_json_path_poison():
    cyclic: list = []
    cyclic.append(cyclic)
    assert rule.stringify_value(cyclic) == ""
    assert rule.stringify_value(NAN) == ""
    assert rule.stringify_value(object()) == ""
    assert rule.stringify_value({"title": "", "name": "N"}) == "N"
    assert rule.stringify_value([[], ["x"]]) == "x"
    assert rule.extract_json_path({"a": ["x", "y"]}, "a.-1") == ""
    assert rule.extract_json_path({"a": 1}, ["a"]) == ""  # type: ignore[arg-type]
    assert rule.extract_json_path({"a": {"b": "v"}}, "$.a.b") == "v"


def test_transform_poison():
    assert rule.apply_transform(["a"], ["trim"]) == ""  # type: ignore[arg-type]
    assert rule.apply_transform(" x ", "trim") == " x "  # type: ignore[arg-type]
    entry = {"title": "  hi  "}
    result = rule.apply_transforms_to_entry(entry, None)
    assert result == entry and result is not entry
    assert rule.apply_transforms_to_entry([("a", "x")], ["trim"]) == {}  # type: ignore[arg-type]


def test_check_rule_shape_fail_closed():
    assert (
        pipeline.check_rule_shape({"rights": {"min_api_level": 999}}, NAN)
        == "api_level"
    )  # type: ignore[arg-type]
    assert (
        pipeline.check_rule_shape({"rights": {"min_api_level": True}}, 2) == "api_level"
    )
    assert pipeline.check_rule_shape({"rights": ["x"]}, 2) == "api_level"
    assert pipeline.check_rule_shape({"steps": "abc"}, 2) == "bad_request_or_extract"
    assert pipeline.check_rule_shape({"permissions": {"network": "x"}}, 2) is not None
    assert pipeline.check_rule_shape({"request": {"url": "https://e.com"}}, 2) is None


def test_pipeline_request_normalization_poison():
    assert pipeline.normalize_request_method({"method": 123}) == "GET"  # type: ignore[arg-type]
    assert pipeline.normalize_request_method(["x"]) == "GET"  # type: ignore[arg-type]
    headers = {"X": "a"}
    out = pipeline.normalize_request_headers({"headers": headers})
    out["X"] = "b"
    assert headers == {"X": "a"}
    poisoned = pipeline.normalize_request_headers(
        {"headers": {"X": ["a"], "Y": "b\r\nInject: 1", "Z": "ok"}}
    )
    assert poisoned == {"Z": "ok"}
    assert pipeline.normalize_request_body(10**10000) is None


def test_pagination_poison():
    assert pipeline.plan_pagination({}, NAN) is None  # type: ignore[arg-type]
    assert pipeline.plan_pagination({}, "5") is None  # type: ignore[arg-type]
    plan = pipeline.PaginationPlan(HUGE, -5, BIG, NAN)  # type: ignore[arg-type]
    assert plan.page_param == "page"
    assert plan.page_start == 0
    assert plan.page_step == 10_000
    assert plan.effective_max_pages == 0
    assert pipeline.plan_pagination({"start": 0, "step": 2}, 5) is not None


def test_accumulate_response_poison():
    consumed = []

    def gen():
        consumed.append(1)
        yield "abc"

    assert pipeline.accumulate_response_text(gen(), NAN) == ""  # type: ignore[arg-type]
    assert consumed == []
    assert pipeline.accumulate_response_text("abc", 2) == ""  # type: ignore[arg-type]
    assert pipeline.accumulate_response_text(iter([b"ab", "cd"]), 10) == "cd"  # type: ignore[arg-type]
    assert pipeline.parse_response_items(b"[1]") == []  # type: ignore[arg-type]


def test_entry_builders_poison():
    assert len(pipeline.entry_title({"title": HUGE})) == 512
    assert pipeline.resolve_entry_authority(["a"], "r") == ("rule:r", "rule:r")  # type: ignore[arg-type]
    assert pipeline.entry_tags({"tags": [["x"], "ok"]}) == ["ok"]
    entry = pipeline.build_entry(
        {"content": "hi"},
        {},
        "r",
        ["p"],
        "u",
        ["evil"],
        "t",  # type: ignore[arg-type]
    )
    assert entry["authority"] == "rule:r"
    assert entry["_page"] == 0
    assert entry["content"] == "hi"


def test_execution_plan_poison():
    plan = execution.RuleExecutionPlan(None, "u", "false", True, 0, object())  # type: ignore[arg-type]
    assert plan.rejection_reason() == "permissions"
    plan2 = execution.plan_rule_execution({"rights": {"min_api_level": 999}}, NAN)  # type: ignore[arg-type]
    assert plan2.shape_reason == "api_level"
    plan3 = execution.plan_rule_execution(
        {"request": {"url": "https://evil.com/"}},
        2,
        NAN,  # type: ignore[arg-type]
    )
    assert plan3.rejection_reason() == "pagination"


def test_extract_poison():
    assert extract.classify_extract_spec(123) == extract.EXTRACT_STRINGIFY  # type: ignore[arg-type]
    assert extract.regex_pattern(["/x/"]) == ""  # type: ignore[arg-type]
    assert extract.first_group_value({"content": ["a"]}) == ""  # type: ignore[arg-type]
    assert extract.first_group_value("abc") == ""  # type: ignore[arg-type]
    assert extract.first_group_value({"content": "C"}) == "C"


# ── normalize ───────────────────────────────────────────────


def test_normalize_poison():
    assert normalize.to_jsdelivr_url(["a"]) is None  # type: ignore[arg-type]
    assert normalize.is_valid_ipfs_cid("baf" + "a" * 200000) is False
    assert normalize.redact_url(["a"]) == "<invalid-url>"  # type: ignore[arg-type]
    assert len(normalize.redact_url("https://" + HUGE + ".com/x")) < 20
    assert normalize.safe_int(None, default=["x"]) == 0  # type: ignore[arg-type]
    assert normalize.safe_int("0" * 100) == 0
    assert normalize.safe_int("1_000") == 0
    assert normalize.safe_int("42") == 42
    assert normalize.clean_identity(None, ["x"]) == ""  # type: ignore[arg-type]
    assert normalize.clean_text("hello", NAN) == ""  # type: ignore[arg-type]
    assert normalize.local_path_from_file_uri(["a"]).as_posix() == "."  # type: ignore[arg-type]


def test_normalize_containers_poison():
    summary = normalize.normalize_summary("abc", ["evil"])  # type: ignore[arg-type]
    assert summary["authority"] == ""
    detail = normalize.normalize_detail({"content": "x", "authority": 123}, ["evil"])  # type: ignore[arg-type]
    assert detail is not None and detail["authority"] == ""
    segment = normalize.normalize_segment(
        {"content": "x", "index": 0},
        entry_id=["e"],
        segment_index=BIG,  # type: ignore[arg-type]
    )
    assert segment is not None
    assert segment["entry_id"] == ""
    assert segment["index"] == 10**15
    assert math.isfinite(segment["index"])
