"""OTT SDK entry 拼装纯核心测试（Phase 3b-part12，不引 integration、不做网络）。"""

from __future__ import annotations

from src.backend.ott_sdk.pipeline import build_entry

FETCHED_AT = "2026-10-28T00:00:00+00:00"
URL = "https://example.com/api?page=1"


def _entry(**overrides: object) -> dict:
    extracted = {"content": "hello world", "title": "Hello"}
    rule: dict = {"label": "Example", "tags": ["a", "b"]}
    kwargs: dict = {
        "extracted": extracted,
        "rule": rule,
        "rule_id": "r1",
        "page": 1,
        "url": URL,
        "authority": "",
        "fetched_at": FETCHED_AT,
    }
    kwargs.update(overrides)
    return build_entry(**kwargs)  # type: ignore[arg-type]


class TestBuildEntryShape:
    def test_fixed_shape_and_debug_fields(self) -> None:
        entry = _entry()
        assert entry["content"] == "hello world"
        assert entry["title"] == "Hello"
        assert entry["preview"] == "hello world"
        assert entry["char_count"] == 11
        assert entry["charCount"] == 11
        assert entry["fetched_at"] == FETCHED_AT
        assert entry["category"] == ""
        assert entry["tags"] == ["a", "b"]
        assert entry["content_mode"] == "inline"
        assert entry["segment_count"] == 0
        assert entry["segment_size_hint"] == 0
        assert entry["_rule_id"] == "r1"
        assert entry["_page"] == 1

    def test_authority_empty_falls_back_to_rule_id(self) -> None:
        entry = _entry()
        assert entry["authority"] == "rule:r1"
        assert entry["source_key"] == "rule:r1"
        assert entry["source_label"] == "Example"

    def test_authority_nonempty_used_for_both_fields(self) -> None:
        entry = _entry(authority="custom-auth")
        assert entry["authority"] == "custom-auth"
        assert entry["source_key"] == "custom-auth"

    def test_label_falls_back_to_rule_id(self) -> None:
        entry = _entry(rule={})
        assert entry["source_label"] == "r1"

    def test_non_list_tags_become_empty(self) -> None:
        entry = _entry(rule={"tags": "not-a-list"})
        assert entry["tags"] == []


class TestBuildEntryContentRules:
    def test_title_falls_back_to_content_prefix(self) -> None:
        content = "x" * 100
        entry = _entry(extracted={"content": content})
        assert entry["title"] == "x" * 60

    def test_title_empty_and_content_empty_stays_empty(self) -> None:
        entry = _entry(extracted={"content": ""})
        assert entry["title"] == ""
        assert entry["preview"] == ""

    def test_missing_content_defaults_empty(self) -> None:
        entry = _entry(extracted={"title": "Only title"})
        assert entry["content"] == ""
        assert entry["title"] == "Only title"

    def test_preview_truncated_to_200(self) -> None:
        content = "y" * 300
        entry = _entry(extracted={"content": content, "title": "T"})
        assert entry["preview"] == "y" * 200
        assert entry["char_count"] == 300

    def test_entry_id_page_independent_revision_page_dependent(self) -> None:
        first = _entry(page=1)
        second = _entry(page=2)
        assert first["entry_id"] == second["entry_id"]
        assert first["current_revision_id"] != second["current_revision_id"]

    def test_same_inputs_deterministic(self) -> None:
        assert _entry() == _entry()

    def test_fetched_at_passed_through_verbatim(self) -> None:
        entry = _entry(fetched_at="not-a-date")
        assert entry["fetched_at"] == "not-a-date"
