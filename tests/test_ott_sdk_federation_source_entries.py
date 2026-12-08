"""OTT SDK 联邦动态源条目装饰纯核心测试（Phase 3b-part36）。

只引 ott_sdk.federation，不引 integration、不做网络：覆盖
decorate_source_entries 的 authority / _authority 恒覆盖、
source_label 按 label → 条目已有值 → 缺省回退（脚本源 /
桥接源两处原先逐字重复的循环现共用同一纯函数），以及
空列表原地无操作、其余字段与顺序不变；原口径来自
_ScriptClient.list_entries 与 _BridgeClient.list_entries
的装饰循环。
"""

from src.backend.ott_sdk.federation import decorate_source_entries


def test_decorate_source_entries_script_label_overrides():
    entries = [
        {"entry_id": "e1", "authority": "old", "source_label": "旧名"},
        {"entry_id": "e2"},
    ]
    decorate_source_entries(entries, "script:abc", "我的脚本", "脚本源")
    assert entries[0]["authority"] == "script:abc"
    assert entries[0]["_authority"] == "script:abc"
    assert entries[0]["source_label"] == "我的脚本"
    assert entries[1] == {
        "entry_id": "e2",
        "authority": "script:abc",
        "_authority": "script:abc",
        "source_label": "我的脚本",
    }


def test_decorate_source_entries_empty_label_keeps_existing_or_default():
    entries = [
        {"entry_id": "e1", "source_label": "已有名"},
        {"entry_id": "e2"},
    ]
    decorate_source_entries(entries, "bridge:xyz", "", "桥接源")
    assert entries[0]["source_label"] == "已有名"
    assert entries[0]["authority"] == "bridge:xyz"
    assert entries[0]["_authority"] == "bridge:xyz"
    assert entries[1]["source_label"] == "桥接源"


def test_decorate_source_entries_script_default_label():
    entries = [{"entry_id": "e1"}]
    decorate_source_entries(entries, "script:abc", "", "脚本源")
    assert entries[0]["source_label"] == "脚本源"


def test_decorate_source_entries_empty_list_and_order_preserved():
    entries: list[dict] = []
    assert decorate_source_entries(entries, "script:abc", "名", "脚本源") is None
    assert entries == []
    entries = [
        {"entry_id": "e1", "title": "甲"},
        {"entry_id": "e2", "title": "乙"},
    ]
    decorate_source_entries(entries, "bridge:xyz", "", "桥接源")
    assert [e["entry_id"] for e in entries] == ["e1", "e2"]
    assert entries[0]["title"] == "甲"
    assert entries[1]["title"] == "乙"
