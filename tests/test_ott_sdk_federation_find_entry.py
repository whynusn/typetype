"""OTT SDK 联邦按 entry_id 查找条目纯核心测试（Phase 3b-part40）。

只引 ott_sdk.federation，不引 integration、不做网络：覆盖
find_entry_by_id 的命中 / 未命中 / None 产出 / 空列表 /
缺失 entry_id / 重复 entry_id 首个胜出 / 入参不改动；原口径来自
_SourceClientBase.get_entry 的查找循环（rule / script / bridge
三类客户端共用同一基类方法）。
"""

from src.backend.ott_sdk.federation import find_entry_by_id


def test_hit_returns_entry():
    entries = [{"entry_id": "e1", "title": "一"}, {"entry_id": "e2", "title": "二"}]
    assert find_entry_by_id(entries, "e2") == {"entry_id": "e2", "title": "二"}


def test_miss_returns_none():
    entries = [{"entry_id": "e1"}, {"entry_id": "e2"}]
    assert find_entry_by_id(entries, "e9") is None


def test_none_entries_returns_none():
    assert find_entry_by_id(None, "e1") is None


def test_empty_entries_returns_none():
    assert find_entry_by_id([], "e1") is None


def test_missing_entry_id_never_matches():
    entries = [{"title": "无 id"}, {"entry_id": "e1"}]
    assert find_entry_by_id(entries, "e1") == {"entry_id": "e1"}
    assert find_entry_by_id(entries, "") is None


def test_duplicate_entry_id_first_wins():
    entries = [{"entry_id": "e1", "title": "先"}, {"entry_id": "e1", "title": "后"}]
    assert find_entry_by_id(entries, "e1") == {"entry_id": "e1", "title": "先"}


def test_entries_not_mutated():
    entries = [{"entry_id": "e1"}, {"entry_id": "e2"}]
    assert find_entry_by_id(entries, "e2") == {"entry_id": "e2"}
    assert entries == [{"entry_id": "e1"}, {"entry_id": "e2"}]
