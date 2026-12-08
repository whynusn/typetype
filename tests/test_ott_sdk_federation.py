"""OTT SDK 联邦层纯决策核心测试（Phase 3b-part15）。

只引 ott_sdk.federation，不引 integration、不做网络：覆盖版本约束、
requires 不兼容判定、脚本声明提取与刷新策略映射的容错口径。
"""

import hashlib

from src.backend.ott_sdk.federation import (
    CLIENT_FEATURES,
    CLIENT_OTT_CORE_VERSION,
    compare_versions,
    declared_refresh_policy,
    declared_script_api_level,
    declared_script_network,
    declared_script_secrets,
    endpoint_profiles,
    normalize_bridge_response,
    normalize_endpoint_profile,
    order_endpoint_urls,
    repo_incompatibility,
    satisfies_ott_core,
    sort_endpoints_by_priority,
)


def test_compare_versions_edges():
    assert compare_versions("1.0", "1.0") == 0
    assert compare_versions("1.10", "1.9") == 1
    assert compare_versions("1.0", "1.0.1") == -1
    assert compare_versions("2", "1.9.9") == 1


def test_satisfies_ott_core_operators():
    assert satisfies_ott_core(">=1.0", CLIENT_OTT_CORE_VERSION)
    assert satisfies_ott_core("1.0", CLIENT_OTT_CORE_VERSION)
    assert satisfies_ott_core("=1.0", CLIENT_OTT_CORE_VERSION)
    assert satisfies_ott_core("==1.0", CLIENT_OTT_CORE_VERSION)
    assert satisfies_ott_core("<=1.0", CLIENT_OTT_CORE_VERSION)
    assert satisfies_ott_core("<2.0", CLIENT_OTT_CORE_VERSION)
    assert not satisfies_ott_core(">1.0", CLIENT_OTT_CORE_VERSION)
    assert not satisfies_ott_core("<=0.9", CLIENT_OTT_CORE_VERSION)
    assert not satisfies_ott_core("garbage", CLIENT_OTT_CORE_VERSION)
    assert not satisfies_ott_core("", CLIENT_OTT_CORE_VERSION)
    assert satisfies_ott_core("  >= 1.0  ", CLIENT_OTT_CORE_VERSION)


def test_repo_incompatibility_cases():
    assert repo_incompatibility({}) is None
    assert repo_incompatibility({"requires": "not-a-dict"}) is None
    assert repo_incompatibility({"requires": {"ott_core": ">=1.0"}}) is None
    assert repo_incompatibility({"requires": {"ott_core": ""}}) is None
    assert repo_incompatibility({"requires": {"ott_core": ">1.0"}}) == (
        f"需要 OTT Core >1.0，客户端为 {CLIENT_OTT_CORE_VERSION}"
    )
    assert (
        repo_incompatibility(
            {"requires": {"client_features": ["entry_summary", "nope", ""]}}
        )
        == "缺少客户端能力: nope"
    )
    assert (
        repo_incompatibility({"requires": {"client_features": sorted(CLIENT_FEATURES)}})
        is None
    )
    # 非 str 能力项被忽略，不计入缺失。
    assert repo_incompatibility({"requires": {"client_features": [42, None]}}) is None


def test_declared_script_fields_tolerance():
    assert declared_script_secrets({}) == []
    assert declared_script_secrets({"permissions": "nope"}) == []
    assert declared_script_secrets({"permissions": {"secrets": "tok"}}) == []
    assert declared_script_secrets(
        {"permissions": {"secrets": ["tok_a", "", 42, None, "tok_b"]}}
    ) == ["tok_a", "tok_b"]

    assert declared_script_network({}) == []
    assert declared_script_network(
        {"permissions": {"network": ["a.example", "  ", 7]}}
    ) == ["a.example"]

    assert declared_script_api_level({}) is None
    assert declared_script_api_level({"rights": {"min_api_level": True}}) is None
    assert declared_script_api_level({"rights": {"min_api_level": 0}}) is None
    assert declared_script_api_level({"rights": {"min_api_level": -3}}) is None
    assert declared_script_api_level({"rights": {"min_api_level": "3"}}) is None
    assert declared_script_api_level({"rights": {"min_api_level": 3}}) == 3


def test_declared_refresh_policy_mapping():
    assert declared_refresh_policy({}) is None
    assert declared_refresh_policy({"refresh": {"mode": "manual"}}) == {
        "mode": "on_demand",
        "interval_seconds": 0,
    }
    assert declared_refresh_policy({"refresh": {"mode": "hourly"}}) == {
        "mode": "interval",
        "interval_seconds": 3600,
    }
    assert declared_refresh_policy({"refresh": {"mode": "daily"}}) == {
        "mode": "interval",
        "interval_seconds": 86400,
    }
    assert declared_refresh_policy({"refresh": {"mode": "weekly"}}) == {
        "mode": "interval",
        "interval_seconds": 604800,
    }
    assert declared_refresh_policy({"refresh": {"mode": "nope"}}) is None
    # 公共 refresh 优先于 rule.schedule：refresh 为合法 dict 时不回退。
    assert (
        declared_refresh_policy(
            {"refresh": {"mode": "nope"}, "rule": {"schedule": {"mode": "daily"}}}
        )
        is None
    )
    # refresh 非 dict 时回退 rule.schedule。
    assert declared_refresh_policy(
        {"refresh": "nope", "rule": {"schedule": {"mode": "daily"}}}
    ) == {"mode": "interval", "interval_seconds": 86400}
    assert declared_refresh_policy({"rule": {"schedule": {"mode": "weekly"}}}) == {
        "mode": "interval",
        "interval_seconds": 604800,
    }
    # cache_ttl_seconds 不映射进 RefreshPolicy。
    assert declared_refresh_policy({"refresh": {"cache_ttl_seconds": 60}}) is None


def test_normalize_bridge_response_single_and_defaults():
    # Phase 3b-part22：单条响应、缺省文案与 content hash 派生 entry_id。
    content = "  来自桥的内容  "
    entries = normalize_bridge_response({"content": content})
    assert len(entries) == 1
    entry = entries[0]
    assert entry["content"] == "来自桥的内容"
    assert entry["entry_id"] == (
        "bridge:" + hashlib.sha256("来自桥的内容".encode()).hexdigest()[:16]
    )
    assert entry["title"] == "桥接文本"
    assert entry["preview"] == "来自桥的内容"
    assert entry["source_key"] == "bridge"
    assert entry["char_count"] == len("来自桥的内容")
    assert entry["content_mode"] == "inline"
    assert entry["current_revision_id"] == "v1"
    assert entry["tags"] == []
    assert entry["category"] == ""


def test_normalize_bridge_response_entries_list_skips_invalid():
    # entries 列表：非 dict 与空/空白 content 条目丢弃，显式字段保留。
    entries = normalize_bridge_response(
        {
            "entries": [
                "not-a-dict",
                {"content": "   "},
                {"content": 42},
                {
                    "entry_id": "e1",
                    "title": "T",
                    "content": "ok",
                    "preview": "P",
                    "source_key": "k",
                    "tags": ["a"],
                    "category": "c",
                },
                {"content": "second", "tags": "not-a-list"},
            ]
        }
    )
    assert [e["entry_id"] for e in entries] == [
        "e1",
        "bridge:" + hashlib.sha256(b"second").hexdigest()[:16],
    ]
    assert entries[0]["title"] == "T"
    assert entries[0]["tags"] == ["a"]
    assert entries[1]["tags"] == []


def test_normalize_bridge_response_utf8_byte_truncation():
    # UTF-8 字节截断：a(1) + 中(3) = 4 字节，上限 4 时 b 被截掉且不切半字符；
    # hash 与 char_count 按截断后 content 算，preview 回退取截断后内容。
    entries = normalize_bridge_response({"content": "a中b"}, max_content_bytes=4)
    assert entries[0]["content"] == "a中"
    assert entries[0]["char_count"] == 2
    assert entries[0]["entry_id"] == (
        "bridge:" + hashlib.sha256("a中".encode()).hexdigest()[:16]
    )
    # max_content_bytes=0 表示不限。
    assert normalize_bridge_response({"content": "a中b"})[0]["content"] == "a中b"


def test_sort_endpoints_by_priority_and_profiles():
    # Phase 3b-part23：priority 升序（缺省 1）、不改动入参顺序。
    endpoints = [
        {"url": "b.example", "priority": 2, "profile": "static"},
        {"url": "a.example", "profile": "service"},
        {"url": "c.example", "priority": 0, "profile": "bogus"},
    ]
    ordered = sort_endpoints_by_priority(endpoints)
    assert [e["url"] for e in ordered] == ["c.example", "a.example", "b.example"]
    assert [e["url"] for e in endpoints] == ["b.example", "a.example", "c.example"]
    # profile：首现胜出、非法声明归 None、空 url 跳过。
    assert endpoint_profiles(
        [
            {"url": "", "profile": "service"},
            {"url": "a.example", "profile": "service"},
            {"url": "a.example", "profile": "static"},
            {"url": "b.example", "profile": "bogus"},
            {"url": "c.example"},
        ]
    ) == {"a.example": "service", "b.example": None, "c.example": None}
    assert normalize_endpoint_profile("static") == "static"
    assert normalize_endpoint_profile("bogus") is None
    assert normalize_endpoint_profile(None) is None
    assert normalize_endpoint_profile(42) is None


def test_order_endpoint_urls_health_failover():
    # Phase 3b-part23：失败次数优先、同次数按 priority、空 url 跳过、
    # 未记录失败按 0 次计、重复 url 按原样保留。
    endpoints = [
        {"url": "healthy.example", "priority": 2},
        {"url": "flaky.example", "priority": 1},
        {"url": "", "priority": 0},
        {"url": "down.example", "priority": 0},
        {"url": "flaky.example", "priority": 1},
    ]
    assert order_endpoint_urls(endpoints, {"flaky.example": 3, "down.example": 1}) == [
        "healthy.example",
        "down.example",
        "flaky.example",
        "flaky.example",
    ]
    assert order_endpoint_urls(endpoints, {}) == [
        "down.example",
        "flaky.example",
        "flaky.example",
        "healthy.example",
    ]
