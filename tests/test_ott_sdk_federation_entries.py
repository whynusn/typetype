"""OTT SDK 联邦条目装饰与终态过滤纯核心测试（Phase 3b-part27）。

只引 ott_sdk.federation，不引 integration、不做网络：覆盖
decorate_entries 的原地补写口径与 finalize_entries 的屏蔽过滤 /
首次胜出去重 / 顺序保持。
"""

from src.backend.ott_sdk.federation import decorate_entries, finalize_entries


def test_decorate_entries_fills_and_preserves():
    entries = [
        {"entry_id": "e1"},
        {"entry_id": "e2", "_source_type": "custom", "authority": "keep-me"},
        "not-a-dict",
    ]
    decorate_entries(entries, "auth-1", "ott-rule")
    assert entries[0] == {
        "entry_id": "e1",
        "_authority": "auth-1",
        "_source_type": "ott-rule",
        "authority": "auth-1",
    }
    # 已声明的 _source_type / authority 不被覆盖，但 _authority 恒覆盖。
    assert entries[1]["_source_type"] == "custom"
    assert entries[1]["authority"] == "keep-me"
    assert entries[1]["_authority"] == "auth-1"
    assert entries[2] == "not-a-dict"


def test_decorate_entries_none_source_type_leaves_blank():
    entries = [{"entry_id": "e1"}]
    decorate_entries(entries, "auth-1", None)
    assert "_source_type" not in entries[0]
    assert entries[0]["_authority"] == "auth-1"
    assert entries[0]["authority"] == "auth-1"


def test_finalize_entries_blocks_and_dedupes_first_wins():
    entries = [
        {"_authority": "a", "entry_id": "e1", "content_hash": "blocked-h"},
        {"_authority": "a", "entry_id": "e1", "title": "first"},
        {"_authority": "a", "entry_id": "e1", "title": "second"},
        {"_authority": "a", "entry_id": "e2", "title": "other-id"},
        {"_authority": "b", "entry_id": "e1", "title": "other-authority"},
        {"entry_id": "e3", "title": "no-authority"},
    ]
    result = finalize_entries(entries, {"blocked-h"})
    assert [e.get("title") for e in result] == [
        "first",
        "other-id",
        "other-authority",
        "no-authority",
    ]
    # 入参不被改动（返回新列表，条目对象本身不变）。
    assert entries[1]["title"] == "first"
    assert len(result) == 4


def test_finalize_entries_empty_and_no_block():
    assert finalize_entries([], set()) == []
    entries = [{"_authority": "a", "entry_id": "e1"}]
    assert finalize_entries(entries, set()) == entries
