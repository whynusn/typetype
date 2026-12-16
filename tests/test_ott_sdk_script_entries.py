"""OTT SDK ott-script 执行结果整形纯核心测试（Phase 3b-part18）。

只引 ott_sdk.script_entries，不引 integration、不做网络：覆盖
字符串条目包 dict、非法条目丢弃、单条内容上限、entry_id 回退、
字段缺省值、条目数上限与 normalize_summary 定型后 content 贴回。
"""

import hashlib

from src.backend.ott_sdk.script_entries import (
    build_script_entry,
    normalize_script_entries,
)


def test_str_item_wrapped_and_id_falls_back_to_content_hash():
    entries = normalize_script_entries(["你好"], "script:abc")
    assert len(entries) == 1
    entry = entries[0]
    assert entry["content"] == "你好"
    assert entry["entry_id"] == hashlib.sha256("你好".encode()).hexdigest()[:16]
    assert entry["title"] == ""
    assert entry["current_revision_id"] == "v1"
    assert entry["source_key"] == "script"
    assert entry["source_label"] == "脚本源"
    assert entry["content_mode"] == "inline"
    assert entry["char_count"] == 2
    assert entry["charCount"] == 2
    assert entry["authority"] == "script:abc"
    # normalize_summary 定型字段齐全，content 由整形层贴回。
    assert entry["preview"] == ""
    assert entry["tags"] == []
    assert entry["segment_count"] == 0


def test_full_dict_keeps_reported_fields():
    entries = normalize_script_entries(
        [
            {
                "entry_id": "e1",
                "title": "标题",
                "content": "正文",
                "revision_id": "v3",
                "source_key": "mine",
                "source_label": "我的源",
                "tags": ["a", "b"],
                "fetched_at": "2026-10-28",
                "category": "散文",
            }
        ],
        "script:abc",
    )
    entry = entries[0]
    assert entry["entry_id"] == "e1"
    assert entry["title"] == "标题"
    assert entry["current_revision_id"] == "v3"
    assert entry["source_key"] == "mine"
    assert entry["source_label"] == "我的源"
    assert entry["tags"] == ["a", "b"]
    assert entry["fetched_at"] == "2026-10-28"
    assert entry["category"] == "散文"
    assert entry["content"] == "正文"


def test_non_dict_and_missing_content_items_are_dropped():
    entries = normalize_script_entries(
        [123, {"title": "无内容"}, None, {"content": "留"}, ["x"]],
        "script:abc",
    )
    assert [e["content"] for e in entries] == ["留"]


def test_falsy_entry_id_falls_back_and_non_list_tags_become_empty():
    entry = build_script_entry(
        {"entry_id": "", "content": "c", "tags": "not-a-list"},
        "script:abc",
    )
    assert entry is not None
    assert entry["entry_id"] == hashlib.sha256(b"c").hexdigest()[:16]
    assert entry["tags"] == []


def test_oversize_content_dropped_and_callback_fires_per_item():
    seen: list[str] = []
    entries = normalize_script_entries(
        [{"content": "a" * 11}, {"content": "ok"}],
        "script:abc",
        max_content_bytes=10,
        on_oversize=lambda: seen.append("oversize"),
    )
    assert [e["content"] for e in entries] == ["ok"]
    assert seen == ["oversize"]
    # 上限按 UTF-8 字节数计，不是字符数：3 个中文 = 9 字节可通过 10 字节上限。
    assert (
        build_script_entry({"content": "你好啊"}, "script:abc", max_content_bytes=10)
        is not None
    )
    assert (
        build_script_entry({"content": "你好啊"}, "script:abc", max_content_bytes=8)
        is None
    )


def test_max_entries_stops_and_dropped_items_do_not_count():
    entries = normalize_script_entries(
        [123, {"content": "a"}, {"content": "b"}, {"content": "c"}],
        "script:abc",
        max_entries=2,
    )
    assert [e["content"] for e in entries] == ["a", "b"]
