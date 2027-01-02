"""OTT SDK 联邦物化结果聚合纯核心测试（Phase 3b-part38）。

只引 ott_sdk.federation，不引 integration、不做网络：覆盖
aggregate_materialized 的 None 计失败、空列表计成功、条目
按结果顺序拼接、成功/失败 authority 顺序不变，以及单源
refresh_source 口径（None → 失败 + 空列表）；原口径来自
OttFederationProvider.list_all_entries 的循环与 refresh_source
的单源分支。
"""

from src.backend.ott_sdk.federation import aggregate_materialized


def test_aggregate_mixed_results_preserves_order():
    a = {"entry_id": "a1"}
    b = {"entry_id": "b1"}
    c = {"entry_id": "c1"}
    ok, failed, entries = aggregate_materialized(
        [
            ("auth-a", [a]),
            ("auth-b", None),
            ("auth-c", []),
            ("auth-d", [b, c]),
        ]
    )
    assert ok == ["auth-a", "auth-c", "auth-d"]
    assert failed == ["auth-b"]
    assert entries == [a, b, c]
    # 入参条目对象共用，不复制。
    assert entries[0] is a


def test_aggregate_single_source_refresh_semantics():
    ok, failed, entries = aggregate_materialized([("auth-x", None)])
    assert (ok, failed, entries) == ([], ["auth-x"], [])
    ok, failed, entries = aggregate_materialized([("auth-x", [])])
    assert (ok, failed, entries) == (["auth-x"], [], [])
    item = {"entry_id": "x1"}
    ok, failed, entries = aggregate_materialized([("auth-x", [item])])
    assert (ok, failed, entries) == (["auth-x"], [], [item])


def test_aggregate_empty_input():
    assert aggregate_materialized([]) == ([], [], [])


def test_aggregate_accepts_generator():
    ok, failed, entries = aggregate_materialized(
        (authority, result)
        for authority, result in [("a", [{"entry_id": "1"}]), ("b", None)]
    )
    assert ok == ["a"]
    assert failed == ["b"]
    assert entries == [{"entry_id": "1"}]
