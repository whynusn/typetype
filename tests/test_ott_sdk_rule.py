"""OTT SDK L1 规则纯核心测试（Phase 3b-part3）。

本测试只引 ott_sdk.rule（末尾的重导出断言除外）：判定与变换
不得依赖 Qt、应用配置、网络（含 DNS）、日志、httpx、bs4
与子进程——正则/CSS 提取与 validate_url 的 DNS 分支仍留在
integration/ott_rule_interpreter.py，不属于本机。
断言逐条对应 ott_sdk.rule 模块文档中的不变式，以及原
integration/ott_rule_interpreter.py 的行为。
"""

import ipaddress

from src.backend.ott_sdk.rule import (
    CLIENT_API_LEVEL,
    DEFAULT_MAX_BYTES,
    DEFAULT_MAX_PAGES,
    MAX_JSON_DEPTH,
    MAX_TOTAL_ENTRIES,
    TOTAL_FETCH_TIMEOUT_S,
    apply_transform,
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


def test_constants_match_original_interpreter():
    assert MAX_TOTAL_ENTRIES == 1000
    assert DEFAULT_MAX_BYTES == 1_048_576
    assert DEFAULT_MAX_PAGES == 5
    assert TOTAL_FETCH_TIMEOUT_S == 10.0
    assert CLIENT_API_LEVEL == 2
    assert MAX_JSON_DEPTH == 256


def test_blocked_address_covers_loopback_private_link_local():
    assert is_blocked_address(ipaddress.ip_address("127.0.0.1")) is True
    assert is_blocked_address(ipaddress.ip_address("10.0.0.1")) is True
    assert is_blocked_address(ipaddress.ip_address("192.168.1.1")) is True
    assert is_blocked_address(ipaddress.ip_address("169.254.169.254")) is True
    assert is_blocked_address(ipaddress.ip_address("::1")) is True
    assert is_blocked_address(ipaddress.ip_address("fe80::1")) is True


def test_blocked_address_covers_cgnat_multicast_and_mapped():
    assert is_blocked_address(ipaddress.ip_address("100.64.0.1")) is True
    assert is_blocked_address(ipaddress.ip_address("224.0.0.1")) is True
    # IPv4 映射 IPv6：is_loopback 不识别，须显式检查 ipv4_mapped。
    assert is_blocked_address(ipaddress.ip_address("::ffff:127.0.0.1")) is True
    assert is_blocked_address(ipaddress.ip_address("::ffff:10.0.0.1")) is True
    assert is_blocked_address(ipaddress.ip_address("::ffff:100.64.0.1")) is True


def test_public_address_is_not_blocked():
    assert is_blocked_address(ipaddress.ip_address("93.184.216.34")) is False
    assert is_blocked_address(ipaddress.ip_address("2606:4700:4700::1111")) is False


def test_numeric_ip_literal_forms_all_map_to_loopback():
    for literal in ("2130706433", "0x7f000001", "017700000001"):
        value = parse_numeric_ip_literal(literal)
        assert value == 2130706433
        assert is_blocked_address(ipaddress.ip_address(value)) is True


def test_parse_numeric_ip_literal_rejects_non_literals():
    assert parse_numeric_ip_literal("example.com") is None
    assert parse_numeric_ip_literal("127.0.0.1") is None
    assert parse_numeric_ip_literal("") is None
    assert parse_numeric_ip_literal("99999999999") is None


def test_url_allowed_by_permissions_no_whitelist_is_open():
    assert url_allowed_by_permissions("https://example.com/api", {}) is True
    assert url_allowed_by_permissions("https://example.com/api", None) is True
    assert (
        url_allowed_by_permissions("https://example.com/api", {"network": []}) is True
    )
    assert (
        url_allowed_by_permissions(
            "https://example.com/api", {"network": "example.com"}
        )
        is False  # ADR-724 network 畸形声明 fail-closed
    )


def test_url_allowed_by_permissions_exact_subdomain_and_url_entry():
    perms = {"network": ["example.com"]}
    assert url_allowed_by_permissions("https://example.com/api", perms) is True
    assert url_allowed_by_permissions("https://api.example.com/api", perms) is True
    assert url_allowed_by_permissions("https://notexample.com/api", perms) is False
    assert (
        url_allowed_by_permissions(
            "https://example.com/api", {"network": ["https://example.com/x"]}
        )
        is True
    )
    assert (
        url_allowed_by_permissions(
            "https://other.com/api", {"network": ["example.com", ""]}
        )
        is False
    )


def test_parse_page_int():
    assert parse_page_int(3) == 3
    assert parse_page_int("3") == 3
    assert parse_page_int(True) is None
    assert parse_page_int(False) is None
    assert parse_page_int("abc") is None
    assert parse_page_int(None) is None
    assert parse_page_int(1.9) is None  # ADR-724 浮点不截断


def test_declares_content_type_is_case_insensitive():
    assert declares_content_type({"Content-Type": "application/json"}) is True
    assert declares_content_type({"content-type": "text/plain"}) is True
    assert declares_content_type({"X-Other": "1"}) is False
    assert declares_content_type({}) is False


def test_extract_json_path_simple_and_nested():
    data = {"title": "Hello", "a": {"b": {"c": "deep"}}}
    assert extract_json_path(data, "$.title") == "Hello"
    assert extract_json_path(data, "$.a.b.c") == "deep"
    assert extract_json_path(data, "$.missing") == ""
    # 空 path 直接返回 ""（原实现口径；extract_field 的空 spec 分支在外层）。
    assert extract_json_path(data, "") == ""


def test_extract_json_path_wildcard_and_index():
    data = {"items": [{"title": ""}, {"title": "second"}]}
    assert extract_json_path(data, "$.items[*].title") == "second"
    assert extract_json_path(["a", "b", "c"], "$[1]") == "b"
    assert extract_json_path(["a", "b"], "$[5]") == ""
    assert extract_json_path({"title": "t"}, "$") == "t"


def test_stringify_value():
    assert stringify_value(None) == ""
    assert stringify_value(42) == "42"
    assert stringify_value(["", "second"]) == "second"
    assert stringify_value([]) == ""
    assert stringify_value({"name": "n", "title": "t"}) == "t"
    assert stringify_value({"other": 1}) == ""


def test_json_depth_exceeds():
    assert json_depth_exceeds("[" * 256, 256) is False
    assert json_depth_exceeds("[" * 257, 256) is True
    assert json_depth_exceeds('"[{[{"', 256) is False
    assert json_depth_exceeds('"' + "[" * 300 + '"', 256) is False


def test_apply_transform():
    assert apply_transform("  hello  ", ["trim"]) == "hello"
    assert len(apply_transform("x" * 3000, ["truncate"])) == 2000
    assert apply_transform("hello", []) == "hello"
    assert apply_transform("hello", None) == "hello"
    # replace 在单值函数中无参数位，不生效（生产路径用 entry 版）。
    assert apply_transform("hello", ["replace"]) == "hello"


def test_apply_transforms_to_entry():
    entry = {"title": "  hi  ", "count": 3}
    result = apply_transforms_to_entry(entry, ["trim"])
    assert result["title"] == "hi"
    assert result["count"] == 3
    result = apply_transforms_to_entry({"title": "hello"}, ["replace"], {"hello": "hi"})
    assert result["title"] == "hi"
    _r = apply_transforms_to_entry(entry, None)
    assert _r == entry and _r is not entry  # ADR-724 拷贝断别名


def test_integration_reexports_sdk_pure_core():
    """薄壳断言：integration 仍从本模块导出纯函数，语义同一对象。"""
    from src.backend.integration import ott_rule_interpreter as legacy

    assert legacy.apply_transform is apply_transform
    assert legacy.apply_transforms_to_entry is apply_transforms_to_entry
    assert legacy.MAX_TOTAL_ENTRIES == MAX_TOTAL_ENTRIES
    assert legacy.CLIENT_API_LEVEL == CLIENT_API_LEVEL
    assert legacy._json_depth_exceeds is json_depth_exceeds
