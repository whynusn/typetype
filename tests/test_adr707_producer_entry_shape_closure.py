"""ADR-707：脚本/桥接/规则三路条目生产者远端形状收口测试。"""

import hashlib

from src.backend.ott_sdk.federation import normalize_bridge_response
from src.backend.ott_sdk.normalize import clean_identity, clean_text
from src.backend.ott_sdk.pipeline import build_entry, entry_source_label, entry_title
from src.backend.ott_sdk.script_entries import (
    build_script_entry,
    normalize_script_entries,
)

BIG = "x" * 100_000


def test_clean_helpers():
    assert clean_identity("id") == "id"
    assert clean_identity(["id"], "fb") == "fb"
    assert clean_identity(BIG, "fb") == "fb"
    assert clean_identity(123, "fb") == "fb"
    assert clean_text("标题", 512) == "标题"
    assert clean_text({"t": 1}, 512, "缺省") == "缺省"
    assert len(clean_text(BIG, 512)) <= 513


def test_script_non_str_content_dropped_not_garbage():
    for bad in (["a", "b"], {"c": 1}, 12345, None, True, "", "   "):
        assert build_script_entry({"content": bad}, "script:abc") is None
    entries = normalize_script_entries(
        [{"content": ["x"]}, {"content": "留"}], "script:abc"
    )
    assert [e["content"] for e in entries] == ["留"]


def test_script_poisoned_fields_fall_back_not_empty():
    entry = build_script_entry(
        {
            "content": "正文",
            "title": ["t"],
            "category": {"c": 1},
            "entry_id": ["id"],
            "revision_id": {"r": 1},
            "source_key": ["k"],
            "source_label": ["l"],
            "fetched_at": ["now"],
        },
        "script:abc",
    )
    assert entry is not None
    assert entry["entry_id"] == hashlib.sha256("正文".encode()).hexdigest()[:16]
    assert entry["title"] == ""
    assert entry["category"] == ""
    assert entry["current_revision_id"] == "v1"
    assert entry["source_key"] == "script"
    assert entry["source_label"] == "脚本源"
    assert entry["fetched_at"] == ""


def test_script_oversize_entry_id_falls_back_to_hash():
    entry = build_script_entry({"content": "正文", "entry_id": BIG}, "script:abc")
    assert entry is not None
    assert entry["entry_id"] == hashlib.sha256("正文".encode()).hexdigest()[:16]


def test_script_legit_entry_unchanged():
    entry = build_script_entry(
        {
            "content": "正文",
            "entry_id": "e1",
            "title": "标题",
            "revision_id": "v3",
            "source_key": "mine",
            "source_label": "我的源",
            "category": "散文",
            "fetched_at": "2026-12-12",
        },
        "script:abc",
    )
    assert entry is not None
    assert (entry["entry_id"], entry["title"], entry["current_revision_id"]) == (
        "e1",
        "标题",
        "v3",
    )
    assert (entry["source_key"], entry["source_label"], entry["category"]) == (
        "mine",
        "我的源",
        "散文",
    )
    assert entry["fetched_at"] == "2026-12-12"


def test_bridge_poisoned_fields_fall_back():
    (entry,) = normalize_bridge_response(
        {
            "content": "正文",
            "title": ["t"],
            "entry_id": {"i": 1},
            "preview": ["p"],
            "source_key": {"k": 1},
            "category": ["c"],
        }
    )
    assert (
        entry["entry_id"]
        == "bridge:" + hashlib.sha256("正文".encode()).hexdigest()[:16]
    )
    assert entry["title"] == "桥接文本"
    assert entry["preview"] == "正文"
    assert entry["source_key"] == "bridge"
    assert entry["category"] == ""


def test_bridge_unbounded_identity_not_passed_through():
    (entry,) = normalize_bridge_response(
        {"content": "正文", "entry_id": BIG, "source_key": BIG, "title": BIG}
    )
    assert len(entry["entry_id"]) < 100
    assert entry["source_key"] == "bridge"
    assert len(entry["title"]) <= 513


def test_bridge_numeric_fields_not_coerced():
    (entry,) = normalize_bridge_response(
        {"content": "正文", "entry_id": 123, "title": 456}
    )
    assert entry["entry_id"].startswith("bridge:")
    assert entry["title"] == "桥接文本"


def test_bridge_legit_entry_unchanged():
    (entry,) = normalize_bridge_response(
        {
            "content": "正文",
            "entry_id": "e1",
            "title": "T",
            "preview": "P",
            "source_key": "k",
            "category": "c",
        }
    )
    assert (entry["entry_id"], entry["title"], entry["preview"]) == ("e1", "T", "P")
    assert (entry["source_key"], entry["category"]) == ("k", "c")


def test_rule_build_entry_poisoned_extracted_no_crash():
    entry = build_entry(
        {"content": ["x"], "title": {"t": 1}},  # type: ignore[dict-item]
        {"label": ["l"]},
        "r1",
        1,
        "https://example.com",
        "rule:r1",
        "2026-12-12",
    )
    assert entry["content"] == ""
    assert entry["title"] == ""
    assert entry["source_label"] == "r1"


def test_rule_entry_title_and_label_guards():
    assert entry_title({"title": ["t"], "content": "正文"}) == "正文"  # type: ignore[dict-item]
    assert entry_title({"title": "T", "content": ["x"]}) == "T"  # type: ignore[dict-item]
    assert entry_source_label({"label": 123}, "r1") == "r1"
    assert entry_source_label({"label": "L"}, "r1") == "L"
