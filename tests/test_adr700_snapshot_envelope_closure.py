"""ADR-700: 条目快照读回信封值域收口。

探针：快照 JSON 单字段毒化（captured_at=10**400、mode 为 list、
content_hash 为 list、entry_id 为 list、NaN 时间戳）让
list_all/decorate/is_snapshot_visible/prune_stale/due_for_refresh
抛 OverflowError/TypeError，进文库先排序就崩、刷新自愈走不到，
毒化永久驻留。sanitize_snapshot_entry 读出口单点清洗 +
纯函数有限/类型防御，合法快照逐字不变。
"""

from __future__ import annotations

import json
import math
from pathlib import Path

from src.backend.integration.entry_snapshot_store import EntrySnapshotStore
from src.backend.ott_sdk.refresh_policy import RefreshPolicy
from src.backend.ott_sdk.snapshot import (
    decorate_snapshot,
    is_snapshot_visible,
    sanitize_snapshot_entry,
    sort_snapshots,
)
from src.backend.ott_sdk.snapshot_store import (
    build_snapshot_payload,
    is_snapshot_due,
    select_stale_prune_victims,
)


def _legit() -> dict:
    return {
        "entry_id": "e1",
        "_authority": "auth",
        "title": "标题",
        "content": "正文",
        "content_hash": "abc",
        "tags": ["a", "b"],
        "word_count": 120,
        "captured_at": 1000.0,
        "last_checked_at": 1100.0,
        "refresh_policy": {"mode": "interval", "interval_seconds": 3600},
        "next_refresh_at": 4600.0,
        "snap_fingerprint": "fp",
    }


def test_legit_snapshot_round_trips_unchanged() -> None:
    entry = _legit()
    clean = sanitize_snapshot_entry(entry)
    assert clean == entry
    assert list(clean) == list(entry)


def test_poisoned_envelope_becomes_safe_shape() -> None:
    clean = sanitize_snapshot_entry(
        {
            "entry_id": ["e1"],
            "_authority": {"x": 1},
            "title": {},
            "content": ["正文"],
            "content_hash": ["abc"],
            "captured_at": 10**400,
            "last_checked_at": float("nan"),
            "next_refresh_at": float("inf"),
            "refresh_policy": {"mode": ["interval"], "interval_seconds": 10**400},
            "nested": {"deep": [1]},
            "huge": 10**400,
        }
    )
    assert clean == {
        "refresh_policy": {"mode": "on_demand", "interval_seconds": 366 * 86400}
    }


def test_pure_functions_survive_poison() -> None:
    poison = {
        "entry_id": ["e1"],
        "_authority": ["auth"],
        "content_hash": ["abc"],
        "captured_at": 10**400,
        "last_checked_at": float("nan"),
        "refresh_policy": {"mode": ["interval"], "interval_seconds": 10**400},
    }
    decorated = decorate_snapshot(poison, 2000.0)
    assert "freshness" not in decorated
    assert is_snapshot_visible(poison, {"abc"}, None, {"auth"}) is True
    assert sort_snapshots([poison, _legit()])[0]["entry_id"] == "e1"
    assert is_snapshot_due(poison["refresh_policy"], 10**400, 2000.0) is False
    assert select_stale_prune_victims([poison], {"e1"}, 0) == [poison]


def test_refresh_policy_unhashable_mode_and_huge_interval() -> None:
    policy = RefreshPolicy.from_dict(
        {"mode": ["interval"], "interval_seconds": 10**400}  # type: ignore[dict-item]
    )
    assert policy.mode == "on_demand"
    assert policy.interval_seconds == 366 * 86400
    assert RefreshPolicy(mode="interval", interval_seconds=True).interval_seconds == 0  # type: ignore[arg-type]


def test_build_payload_drops_poisoned_checked_at() -> None:
    payload = build_snapshot_payload(
        {"entry_id": "e1", "last_checked_at": float("nan")},
        1000.0,
        {"mode": "static"},
        None,
    )
    assert "last_checked_at" not in payload or math.isfinite(payload["last_checked_at"])


def test_store_read_exit_sanitizes_poisoned_file(tmp_path: Path) -> None:
    store = EntrySnapshotStore(tmp_path)
    assert store.save(
        {"entry_id": "e1", "_authority": "auth", "title": "t", "content": "x"},
        1000.0,
        RefreshPolicy(mode="interval", interval_seconds=60),
    )
    path = next(tmp_path.rglob("e1.json"))
    data = json.loads(path.read_text(encoding="utf-8"))
    data.update(
        {
            "captured_at": 10**400,
            "content_hash": ["abc"],
            "refresh_policy": {"mode": ["interval"], "interval_seconds": 5},
        }
    )
    path.write_text(json.dumps(data), encoding="utf-8")
    listed = store.list_all()
    assert len(listed) == 1
    assert "captured_at" not in listed[0]
    assert "content_hash" not in listed[0]
    assert listed[0]["content"] == "x"
    assert store.due_for_refresh(2000.0) == []
    store.prune_stale("auth", {"e1"}, 0)
    assert store.get("auth", "e1") is not None
