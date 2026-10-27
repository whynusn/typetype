"""OTT SDK 联邦层纯决策核心测试（Phase 3b-part15）。

只引 ott_sdk.federation，不引 integration、不做网络：覆盖版本约束、
requires 不兼容判定、脚本声明提取与刷新策略映射的容错口径。
"""

from src.backend.ott_sdk.federation import (
    CLIENT_FEATURES,
    CLIENT_OTT_CORE_VERSION,
    compare_versions,
    declared_refresh_policy,
    declared_script_api_level,
    declared_script_network,
    declared_script_secrets,
    repo_incompatibility,
    satisfies_ott_core,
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
