"""OTT SDK 快照物化判定纯核心测试（Phase 3b-part25）。

本测试只引 ott_sdk.snapshot_materialize（不引服务层，不做磁盘
IO 与网络）：内容指纹、内容未变判定与 captured_at 推进必须与原
application/services/snapshot_catalog_service 的物化路径逐项一致；
联邦物化、快照读写、prune 与调度到期判定不在此列，由原集成测试
覆盖。
"""

import hashlib
import json

from src.backend.ott_sdk.snapshot_materialize import (
    content_fingerprint,
    next_captured_at,
    snapshot_unchanged,
)


def _entry(**overrides):
    entry = {
        "entry_id": "e1",
        "_authority": "auth",
        "title": "t",
        "content": "hello",
        "tags": ["b", "a"],
    }
    entry.update(overrides)
    return entry


def _existing(entry, captured_at=1000.0):
    snap = dict(entry)
    snap["captured_at"] = captured_at
    snap["snap_fingerprint"] = content_fingerprint(entry)
    return snap


def test_content_fingerprint_ignores_decoration_and_sorts_tags():
    a = _entry()
    b = _entry(captured_at=9999.0, freshness="stale", tags=["a", "b"])
    assert content_fingerprint(a) == content_fingerprint(b)
    assert content_fingerprint(_entry(title="other")) != content_fingerprint(a)
    # 权利字段进指纹（D4-part2）：作者/许可一改即视为内容已变。
    assert content_fingerprint(_entry(author="李白")) != content_fingerprint(a)
    assert content_fingerprint(_entry(license="CC-BY")) != content_fingerprint(a)
    assert content_fingerprint(_entry(source="某集")) != content_fingerprint(a)
    # charCount 回退口径与原实现一致。
    assert content_fingerprint(_entry(charCount=5)) == content_fingerprint(
        _entry(char_count=5)
    )
    # 手算 canonical 校验哈希口径（tags 已排序、sort_keys）。
    parts = {
        "title": "t",
        "preview": "",
        "content": "hello",
        "char_count": "",
        "content_mode": "",
        "current_revision_id": "",
        "segment_count": "",
        "segment_size_hint": "",
        "source_label": "",
        "category": "",
        "author": "",
        "license": "",
        "source": "",
        "tags": ["a", "b"],
    }
    expected = hashlib.sha256(
        json.dumps(parts, ensure_ascii=False, sort_keys=True, default=str).encode(
            "utf-8"
        )
    ).hexdigest()
    assert content_fingerprint(a) == expected


def test_snapshot_unchanged():
    entry = _entry(_repo_id="r1", _source_type="ott")
    assert snapshot_unchanged(entry, _existing(entry))
    assert not snapshot_unchanged(entry, None)
    # 旧快照缺指纹 → 已变（一次性补写）。
    old = _existing(entry)
    del old["snap_fingerprint"]
    assert not snapshot_unchanged(entry, old)
    # 内容变化 → 已变。
    assert not snapshot_unchanged(_entry(content="changed"), _existing(entry))
    # 归属元数据变化 → 已变（即使指纹相同）。
    assert not snapshot_unchanged(
        _entry(_repo_id="r2", _source_type="ott"), _existing(entry)
    )
    # 归属元数据缺失（旧快照无该字段、条目有）→ 已变。
    assert not snapshot_unchanged(entry, _existing(_entry(_source_type="ott")))


def test_next_captured_at():
    entry = _entry(_repo_id="r1")
    existing = _existing(entry, captured_at=1000.0)
    fp = content_fingerprint(entry)
    # 未变 → 保留旧 captured_at。
    assert next_captured_at(entry, existing, fp, 2000.0) == 1000.0
    # 全新条目 → now。
    assert next_captured_at(entry, None, fp, 2000.0) == 2000.0
    # 内容变化（调用方传入新条目标指纹，与旧指纹不同）→ now。
    changed = _entry(content="changed")
    assert (
        next_captured_at(changed, existing, content_fingerprint(changed), 2000.0)
        == 2000.0
    )
    # 仅归属元数据变化（指纹相同但 _snapshot_unchanged 为假）→ 保留旧值。
    changed_meta = _entry(_repo_id="r2")
    assert (
        next_captured_at(
            changed_meta, existing, content_fingerprint(changed_meta), 2000.0
        )
        == 1000.0
    )
    # 顺序口径（勿“修正”）：内容变化但调用方误传旧指纹时，原实现
    # 走第二段保留旧值——本函数保留该顺序，调用方始终传新条目指纹。
    assert next_captured_at(changed, existing, fp, 2000.0) == 1000.0
