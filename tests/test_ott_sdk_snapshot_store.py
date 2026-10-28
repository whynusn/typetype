"""OTT SDK 快照存储写路径纯核心测试（Phase 3b-part24）。

本测试只引 ott_sdk.snapshot_store（不引存储层，不做磁盘 IO 与
网络）：目录名/文件名、保留条数钳制、payload 组装与
last_checked_at 解析、prune 删除集与 interval 到期判定必须与原
integration/entry_snapshot_store 的写/调度路径逐项一致；磁盘
遍历、原子写与目录清理不在此列，由原集成测试覆盖。
"""

import hashlib

from src.backend.ott_sdk.snapshot_store import (
    authority_dir_name,
    build_snapshot_payload,
    is_snapshot_due,
    normalize_prune_limit,
    select_prune_victims,
    select_stale_prune_victims,
    snapshot_file_name,
)


def test_authority_dir_name_is_sha256_prefix():
    assert authority_dir_name("auth") == hashlib.sha256(b"auth").hexdigest()[:12]
    assert authority_dir_name("auth") != authority_dir_name("other")
    assert len(authority_dir_name("auth")) == 12


def test_snapshot_file_name():
    assert snapshot_file_name("e1") == "e1.json"


def test_normalize_prune_limit():
    assert normalize_prune_limit(None, 5) == 5
    assert normalize_prune_limit(0, 5) == 5
    assert normalize_prune_limit(3, 5) == 3
    assert normalize_prune_limit(-2, 5) == 1
    assert normalize_prune_limit(None, 0) == 1


def _entry(**overrides):
    entry = {"entry_id": "e1", "_authority": "auth", "content": "x"}
    entry.update(overrides)
    return entry


def test_build_payload_basic_and_fingerprint():
    payload = build_snapshot_payload(
        _entry(),
        1000.0,
        {"mode": "interval", "interval_seconds": 60},
        1060.0,
    )
    assert payload["captured_at"] == 1000.0
    assert payload["refresh_policy"] == {"mode": "interval", "interval_seconds": 60}
    assert payload["next_refresh_at"] == 1060.0
    assert payload["last_checked_at"] == 1000.0
    assert "snap_fingerprint" not in payload
    assert payload is not _entry()

    payload = build_snapshot_payload(
        _entry(), 1000.0, {"mode": "static"}, None, fingerprint="abc"
    )
    assert payload["snap_fingerprint"] == "abc"
    assert payload["next_refresh_at"] is None


def test_build_payload_checked_at_resolution_order():
    # 显式传入优先于一切。
    payload = build_snapshot_payload(
        _entry(last_checked_at=900.0),
        1000.0,
        {"mode": "interval"},
        1060.0,
        last_checked_at=950.0,
        previous={"last_checked_at": 800.0, "captured_at": 700.0},
    )
    assert payload["last_checked_at"] == 950.0
    # entry 自带次之（不读旧快照）。
    payload = build_snapshot_payload(
        _entry(last_checked_at=900.0),
        1000.0,
        {"mode": "interval"},
        1060.0,
        previous={"last_checked_at": 800.0, "captured_at": 700.0},
    )
    assert payload["last_checked_at"] == 900.0
    # 旧快照检查时间再次之。
    payload = build_snapshot_payload(
        _entry(),
        1000.0,
        {"mode": "interval"},
        1060.0,
        previous={"last_checked_at": 800.0, "captured_at": 700.0},
    )
    assert payload["last_checked_at"] == 800.0
    # 旧快照无检查时间时回退其捕获时间。
    payload = build_snapshot_payload(
        _entry(),
        1000.0,
        {"mode": "interval"},
        1060.0,
        previous={"captured_at": 700.0},
    )
    assert payload["last_checked_at"] == 700.0
    # 无旧快照时用本次捕获时间。
    payload = build_snapshot_payload(_entry(), 1000.0, {"mode": "interval"}, 1060.0)
    assert payload["last_checked_at"] == 1000.0
    # 旧快照既无检查时间又无捕获时间 → 不写该字段。
    payload = build_snapshot_payload(
        _entry(), 1000.0, {"mode": "interval"}, 1060.0, previous={}
    )
    assert "last_checked_at" not in payload
    # 非数值检查时间 → 不覆盖、不回退旧快照：payload 保留 entry
    # 展开带来的原值（原 save 的 {**entry, ...} 展开所致）。
    payload = build_snapshot_payload(
        _entry(last_checked_at="bad"),
        1000.0,
        {"mode": "interval"},
        1060.0,
        previous={"last_checked_at": 800.0},
    )
    assert payload["last_checked_at"] == "bad"


def _sorted_entries():
    # 已按 captured_at 倒序（sort_snapshots 口径）。
    return [
        {"entry_id": "e3", "captured_at": 300.0},
        {"entry_id": "e2", "captured_at": 200.0},
        {"entry_id": "e1", "captured_at": 100.0},
    ]


def test_select_prune_victims():
    entries = _sorted_entries()
    assert select_prune_victims(entries, 2) == [entries[2]]
    assert select_prune_victims(entries, 5) == []
    assert select_prune_victims(entries, 0) == entries


def test_select_stale_prune_victims_keeps_live():
    entries = _sorted_entries()
    # live 的 e3 永不删除：滤后 [e2, e1]，limit=1 → 只删 e1。
    assert select_stale_prune_victims(entries, {"e3"}, 1) == [entries[2]]
    # 全部 live → 无删除。
    assert select_stale_prune_victims(entries, {"e1", "e2", "e3"}, 1) == []
    # 无 live → 与普通 prune 一致。
    assert select_stale_prune_victims(entries, set(), 1) == entries[1:]


def test_is_snapshot_due():
    interval = {"mode": "interval", "interval_seconds": 60}
    assert is_snapshot_due(interval, 1000.0, 1000.0)
    assert is_snapshot_due(interval, 1000.0, 1001.0)
    assert not is_snapshot_due(interval, 1000.0, 999.0)
    assert not is_snapshot_due(interval, None, 2000.0)
    assert not is_snapshot_due(interval, "1000", 2000.0)
    assert not is_snapshot_due({"mode": "static"}, None, 2000.0)
    assert not is_snapshot_due({"mode": "on_demand"}, 1000.0, 2000.0)
    assert not is_snapshot_due({"mode": "bogus"}, 1000.0, 2000.0)
    assert not is_snapshot_due(None, 1000.0, 2000.0)
    assert not is_snapshot_due("interval", 1000.0, 2000.0)
