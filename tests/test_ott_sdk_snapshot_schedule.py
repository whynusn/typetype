"""OTT SDK 快照调度纯核心测试（Phase 3b-part26）。

本测试只引 ott_sdk.snapshot_schedule（不引服务层，不做磁盘
IO 与网络）：后台 revalidate 到期判定与掉线源清理判定必须与原
application/services/snapshot_catalog_service 的 _is_due /
_purge_dropped_sources 逐项一致；联邦物化、快照读写、状态存储
读写与策略解析不在此列，由原集成测试覆盖。
"""

from src.backend.ott_sdk.snapshot_schedule import (
    MODE_INTERVAL,
    MODE_ON_DEMAND,
    MODE_STATIC,
    dropped_source_authorities,
    is_catalog_due,
)


def _snap(**overrides):
    snap = {"entry_id": "e1", "_authority": "auth", "captured_at": 100.0}
    snap.update(overrides)
    return snap


def test_due_without_snapshots() -> None:
    assert is_catalog_due([], {}, MODE_ON_DEMAND, 0, 3600, 9999.0) is True


def test_due_when_last_state_failed_even_on_demand() -> None:
    assert (
        is_catalog_due([_snap()], {"state": "failed"}, MODE_ON_DEMAND, 0, 3600, 9999.0)
        is True
    )


def test_not_due_on_demand_with_snapshot() -> None:
    assert (
        is_catalog_due([_snap()], {"state": "ok"}, MODE_ON_DEMAND, 0, 3600, 9999.0)
        is False
    )


def test_interval_due_uses_status_checked_at() -> None:
    snaps = [_snap(captured_at=0.0)]
    assert (
        is_catalog_due(
            snaps, {"last_checked_at": 100.0}, MODE_INTERVAL, 10, 3600, 109.0
        )
        is False
    )
    assert (
        is_catalog_due(
            snaps, {"last_checked_at": 100.0}, MODE_INTERVAL, 10, 3600, 110.0
        )
        is True
    )


def test_interval_due_falls_back_to_snapshot_times() -> None:
    snaps = [
        _snap(captured_at=50.0, last_checked_at=80.0),
        _snap(entry_id="e2", captured_at=90.0),
    ]
    # 状态存储无数值 last_checked_at → 取快照最大值 90.0
    assert is_catalog_due(snaps, {}, MODE_INTERVAL, 10, 3600, 99.0) is False
    assert is_catalog_due(snaps, {}, MODE_INTERVAL, 10, 3600, 100.0) is True


def test_interval_due_clamps_negative_interval() -> None:
    snaps = [_snap(last_checked_at=100.0)]
    assert is_catalog_due(snaps, {}, MODE_INTERVAL, -5, 3600, 100.0) is True


def test_static_due_uses_static_recheck_seconds() -> None:
    snaps = [_snap(last_checked_at=1000.0)]
    assert is_catalog_due(snaps, {}, MODE_STATIC, 0, 100, 1099.0) is False
    assert is_catalog_due(snaps, {}, MODE_STATIC, 0, 100, 1100.0) is True


def test_unknown_mode_not_due() -> None:
    assert is_catalog_due([_snap()], {}, "bogus", 0, 3600, 9999.0) is False


def test_dropped_sources_only_when_repo_still_live() -> None:
    grouped = {
        "live": [_snap(_authority="live", _repo_url="https://example.com/repo")],
        "gone": [_snap(_authority="gone", _repo_url="https://example.com/repo/")],
        "dead-repo": [
            _snap(_authority="dead-repo", _repo_url="https://example.com/other")
        ],
        "": [_snap(_authority="")],
    }
    assert dropped_source_authorities(
        grouped,
        {"live"},
        {"https://example.com/repo"},
    ) == {"gone"}


def test_dropped_sources_empty_when_manifest_failed() -> None:
    # 订阅本次一个源都没解析出 → 其 url 不在存活集内，不误删快照。
    grouped = {"gone": [_snap(_authority="gone", _repo_url="https://example.com/repo")]}
    assert dropped_source_authorities(grouped, set(), set()) == set()
