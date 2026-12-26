"""OTT SDK 联邦实例端点合并纯核心测试（Phase 3b-part37）。

只引 ott_sdk.federation，不引 integration、不做网络：覆盖
merge_instance_endpoints 的已有 url 跳过、新 url 追加并补
profile 声明、合并后按 priority 升序（缺省 1）重排，以及
incoming 内重复新 url 两次追加、profile 以后一次为准的原
分支口径；原口径来自 OttFederationProvider
._build_instance_client 的同 authority 合并分支。
"""

from src.backend.ott_sdk.federation import merge_instance_endpoints


def test_merge_instance_endpoints_appends_new_and_sorts_by_priority():
    existing = [
        {"url": "https://b.example", "priority": 2, "profile": "service"},
        {"url": "https://a.example", "priority": 1},
    ]
    incoming = [
        {"url": "https://a.example", "priority": 0, "profile": "static"},
        {"url": "https://c.example", "profile": "bogus"},
        {"url": "https://d.example", "priority": 0, "profile": "static"},
    ]
    merged, new_profiles = merge_instance_endpoints(existing, incoming)
    assert [e["url"] for e in merged] == [
        "https://d.example",
        "https://a.example",
        "https://c.example",
        "https://b.example",
    ]
    # 已有 url 跳过：其 priority 与 profile 均不被 incoming 覆盖，
    # 新 profile 映射里也不含已有 url。
    assert new_profiles == {"https://c.example": None, "https://d.example": "static"}
    # 入参不改动：原有列表顺序与对象均保持原样。
    assert [e["url"] for e in existing] == [
        "https://b.example",
        "https://a.example",
    ]
    assert (
        merged[1] == existing[1] and merged[1] is not existing[1]
    )  # ADR-724 拷贝断别名
    assert merged[3] == existing[0] and merged[3] is not existing[0]


def test_merge_instance_endpoints_duplicate_incoming_url_appended_twice():
    existing = [{"url": "https://a.example", "priority": 1}]
    first = {"url": "https://b.example", "priority": 2, "profile": "service"}
    second = {"url": "https://b.example", "priority": 3, "profile": "static"}
    merged, new_profiles = merge_instance_endpoints(existing, [first, second])
    # 原分支 seen 在循环内不补：重复的新 url 两次追加，
    # profile 映射以后一次为准。
    assert merged == [existing[0], first, second]
    assert new_profiles == {"https://b.example": "static"}


def test_merge_instance_endpoints_empty_incoming_returns_sorted_copy():
    existing = [
        {"url": "https://b.example", "priority": 2},
        {"url": "https://a.example"},
    ]
    merged, new_profiles = merge_instance_endpoints(existing, [])
    assert [e["url"] for e in merged] == ["https://a.example", "https://b.example"]
    assert new_profiles == {}
    assert merged is not existing
    # priority 相等时稳定排序：原有相对顺序不变。
    _m = merge_instance_endpoints(existing, [])[0][0]
    assert _m == existing[1] and _m is not existing[1]
