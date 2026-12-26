"""OTT SDK 快照目录读取模型测试（Phase 3b-part6）。

本测试只引 ott_sdk.snapshot（不引目录服务与存储层，不做磁盘
IO 与网络）：排序、可见性、freshness 装饰、相对时间与孤儿判定
必须与原 snapshot_catalog_service / entry_snapshot_store 的
读路径逐项一致；磁盘遍历、物化与策略到期判定不在此列，
由原集成测试覆盖。
"""

from src.backend.ott_sdk.snapshot import (
    decorate_snapshot,
    is_snapshot_visible,
    relative_time,
    sort_snapshots,
    unsubscribed_authorities,
)

NOW = 10_000.0
REPO = "https://example.com/repo"


def _snap(**overrides):
    snap = {
        "entry_id": "e1",
        "captured_at": 9_000.0,
        "refresh_policy": {"mode": "interval", "interval_seconds": 3600},
    }
    snap.update(overrides)
    return snap


# ---------------------------------------------------------------------------
# 相对时间
# ---------------------------------------------------------------------------


def test_relative_time_boundaries():
    assert relative_time(-5) == "刚刚"
    assert relative_time(0) == "刚刚"
    assert relative_time(59) == "刚刚"
    assert relative_time(60) == "1 分钟前"
    assert relative_time(3599) == "59 分钟前"
    assert relative_time(3600) == "1 小时前"
    assert relative_time(86399) == "23 小时前"
    assert relative_time(86400) == "1 天前"
    assert relative_time(90000) == "1 天前"


# ---------------------------------------------------------------------------
# 排序
# ---------------------------------------------------------------------------


def test_sort_snapshots_captured_desc_then_entry_id_desc():
    missing = _snap(entry_id="x")
    del missing["captured_at"]  # captured 缺失 → 0.0，排最后
    entries = [
        _snap(entry_id="a", captured_at=100.0),
        _snap(entry_id="z", captured_at=100.0),
        _snap(entry_id="m", captured_at=200.0),
        missing,
    ]
    ordered = sort_snapshots(entries)
    assert [e["entry_id"] for e in ordered] == ["m", "z", "a", "x"]
    # 返回新列表，不改动入参顺序
    assert [e["entry_id"] for e in entries] == ["a", "z", "m", "x"]


def test_sort_snapshots_malformed_captured_counts_as_missing():
    entries = [
        _snap(entry_id="bad", captured_at="not-a-time"),
        _snap(entry_id="good", captured_at=50.0),
    ]
    assert [e["entry_id"] for e in sort_snapshots(entries)] == ["good", "bad"]


# ---------------------------------------------------------------------------
# 可见性
# ---------------------------------------------------------------------------


def test_visibility_blocked_hash_hidden_even_without_repo_state():
    snap = _snap(content_hash="deadbeef")
    assert is_snapshot_visible(snap, {"deadbeef"}, None) is False


def test_visibility_no_repo_state_shows_unblocked():
    assert is_snapshot_visible(_snap(), set(), None) is True
    # 旧快照缺归属 url：保守显示
    assert (
        is_snapshot_visible(_snap(_repo_url=""), set(), {REPO: (True, "verified")})
        is True
    )


def test_visibility_disabled_repo_hidden_and_unknown_repo_hidden():
    snap = _snap(_repo_url=REPO)
    assert is_snapshot_visible(snap, set(), {REPO: (False, "verified")}) is False
    assert (
        is_snapshot_visible(snap, set(), {"https://other.example/": (True, "verified")})
        is False
    )


def test_visibility_script_source_requires_verified_trust():
    snap = _snap(_repo_url=REPO + "/", _source_type="ott-script")
    assert is_snapshot_visible(snap, set(), {REPO: (True, "verified")}) is True
    assert is_snapshot_visible(snap, set(), {REPO: (True, "pending")}) is False
    # 非脚本源不受 trust 段约束
    rule_snap = _snap(_repo_url=REPO, _source_type="ott-rule")
    assert is_snapshot_visible(rule_snap, set(), {REPO: (True, "pending")}) is True


def test_visibility_taken_down_hidden_but_kept():
    """D6：taken-down 源的快照不在目录视图出现（本地保留，不删除）。"""
    snap = _snap(_repo_url=REPO, _authority="rule:hub:gone")
    assert (
        is_snapshot_visible(snap, set(), {REPO: (True, "verified")}, {"rule:hub:gone"})
        is False
    )
    # 其他源不受影响；空集 / None = 不过滤
    other = _snap(_repo_url=REPO, _authority="rule:hub:live")
    assert (
        is_snapshot_visible(other, set(), {REPO: (True, "verified")}, {"rule:hub:gone"})
        is True
    )
    assert is_snapshot_visible(snap, set(), {REPO: (True, "verified")}, set()) is True
    assert is_snapshot_visible(snap, set(), {REPO: (True, "verified")}) is True


# ---------------------------------------------------------------------------
# freshness 装饰
# ---------------------------------------------------------------------------


def test_decorate_interval_fresh_and_stale_boundary():
    fresh = decorate_snapshot(_snap(captured_at=9_000.0), NOW)
    assert fresh["freshness"] == "fresh"
    assert fresh["next_refresh_at"] == 12_600.0
    assert fresh["last_fetched_relative"] == "16 分钟前"
    # next_refresh_at == now 即 stale（原实现 nra > now 才 fresh）
    stale = decorate_snapshot(_snap(captured_at=6_400.0), NOW)
    assert stale["next_refresh_at"] == 10_000.0
    assert stale["freshness"] == "stale"


def test_decorate_on_demand_and_static_modes():
    on_demand = decorate_snapshot(
        _snap(captured_at=9_000.0, refresh_policy={"mode": "on_demand"}), NOW
    )
    assert on_demand["freshness"] == "on_demand"
    assert on_demand["next_refresh_at"] == 9_000.0
    static = decorate_snapshot(
        _snap(captured_at=9_000.0, refresh_policy={"mode": "static"}), NOW
    )
    assert static["freshness"] == "fresh"
    assert static["next_refresh_at"] is None
    # 非法模式按 on_demand 计（RefreshPolicy.from_dict 口径）
    illegal = decorate_snapshot(
        _snap(captured_at=9_000.0, refresh_policy={"mode": "bogus"}), NOW
    )
    assert illegal["freshness"] == "on_demand"


def test_decorate_checked_without_change_threshold():
    snap = _snap(captured_at=9_000.0, last_checked_at=9_001.0)
    decorated = decorate_snapshot(snap, NOW)
    assert decorated["checked_without_change"] is True
    assert decorated["last_checked_relative"] == "16 分钟前"
    snap2 = _snap(captured_at=9_000.0, last_checked_at=9_000.5)
    assert decorate_snapshot(snap2, NOW)["checked_without_change"] is False
    # 无 captured 时 checked 段仍装饰，但 checked_without_change 为 False
    snap3 = {"entry_id": "e9", "last_checked_at": 9_500.0}
    decorated3 = decorate_snapshot(snap3, NOW)
    assert "freshness" not in decorated3
    assert decorated3["checked_without_change"] is False


def test_decorate_does_not_mutate_input():
    snap = _snap()
    decorate_snapshot(snap, NOW)
    assert "freshness" not in snap


# ---------------------------------------------------------------------------
# 孤儿判定
# ---------------------------------------------------------------------------


def test_unsubscribed_authorities():
    snaps = [
        _snap(_authority="a1", _repo_url=REPO),
        _snap(_authority="a2", _repo_url=REPO + "/"),
        _snap(_authority="a3", _repo_url="https://gone.example/"),
        _snap(_authority="a4"),  # 无归属 url，不算孤儿
    ]
    assert unsubscribed_authorities(snaps, None) == set()
    assert unsubscribed_authorities(snaps, {REPO: (True, "verified")}) == {"a3"}


def test_unsubscribed_authorities_keeps_empty_authority_in_set():
    # 原实现 doomed 集包含缺 authority 的快照（调用方清目录时再排除 ""）；
    # 本函数保留该口径，调用方行为不变。
    snaps = [_snap(_repo_url="https://gone.example/")]
    snaps[0].pop("_authority", None)
    assert unsubscribed_authorities(snaps, {REPO: (True, "verified")}) == {""}
