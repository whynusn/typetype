"""ADR-706：条目详情/分段远端形状收口 + 背书 problems 有界测试。"""

import copy

import pytest

from src.backend.integration.ott_client import OttClient
from src.backend.ott_sdk.endorsements import summarize_endorsements, verify_endorsement
from src.backend.ott_sdk.federation import finalize_entries, is_blocked_detail
from src.backend.ott_sdk.hub_client import InstanceClient
from src.backend.ott_sdk.normalize import (
    MAX_CONTENT_CHARS,
    normalize_detail,
    normalize_segment,
)

LEGAL_DETAIL = {
    "entry_id": "ent_1",
    "source_key": "poem",
    "title": "短文标题",
    "content_mode": "inline",
    "char_count": 420,
    "current_revision_id": "rev_1",
    "content_hash": "sha256:abc",
    "content": "完整正文",
    "author": "作者",
    "license": "CC0",
    "tags": ["诗句"],
}
LEGAL_SEGMENT = {
    "entry_id": "ent_1",
    "revision_id": "rev_1",
    "index": 1,
    "start_char": 0,
    "end_char": 1000,
    "char_count": 1000,
    "content_hash": "sha256:def",
    "content": "本段正文",
}


def test_legal_detail_unchanged_and_input_not_mutated():
    data = copy.deepcopy(LEGAL_DETAIL)
    result = normalize_detail(data, "auth")
    expected = dict(LEGAL_DETAIL, charCount=420)
    assert result == expected
    assert data == LEGAL_DETAIL


def test_legal_segment_unchanged():
    assert normalize_segment(dict(LEGAL_SEGMENT), "ent_1", "rev_1", 1) == LEGAL_SEGMENT


@pytest.mark.parametrize(
    "data",
    [
        None,
        [],
        "x",
        {"error": {"code": "entry_not_found", "message": "no"}},
        {"error": "boom"},
        {"entry_id": "e", "content": ["x"]},
        {"entry_id": "e", "content": {"a": 1}},
        {"entry_id": "e", "content": 123},
        {"entry_id": "e", "content": "x" * (MAX_CONTENT_CHARS + 1)},
    ],
)
def test_detail_invalid_candidate_returns_none(data):
    assert normalize_detail(data, "auth") is None


def test_segmented_detail_without_content_is_legal():
    data = {
        "entry_id": "ent_1",
        "content_mode": "segmented",
        "segment_count": 180,
        "segment_size_hint": 1000,
    }
    assert normalize_detail(data) == data


def test_detail_container_fields_cleaned_unknown_dropped():
    result = normalize_detail(
        {
            "entry_id": ["e"],
            "title": {"a": 1},
            "content_hash": ["sha256:x"],
            "char_count": 10**400,
            "segment_count": -3,
            "content_mode": ["inline"],
            "authority": {"a": 1},
            "tags": ["ok", 1, "x" * 500],
            "extra": "y" * 100000,
            "nested": {"deep": [1] * 1000},
            "content": "正文",
        },
        "auth-1",
    )
    assert result == {
        "entry_id": "",
        "content_hash": "",
        "title": "",
        "char_count": 10**15,
        "charCount": 10**15,
        "segment_count": 0,
        "tags": ["ok", "x" * 128],
        "content_mode": "inline",
        "authority": "auth-1",
        "content": "正文",
    }


def test_detail_identity_overlong_returns_empty_not_truncated():
    result = normalize_detail({"entry_id": "x" * 4097, "content": "c"})
    assert result["entry_id"] == ""


@pytest.mark.parametrize(
    "data",
    [
        None,
        {"error": {"code": "segment_not_found"}},
        {"entry_id": "e"},
        {"content": ["x"]},
        {"content": None},
        {"content": "x" * (MAX_CONTENT_CHARS + 1)},
    ],
)
def test_segment_invalid_candidate_returns_none(data):
    assert normalize_segment(data, "e", "r", 1) is None


def test_segment_poisoned_fields_cleaned_identity_falls_back():
    result = normalize_segment(
        {
            "entry_id": ["e"],
            "index": 10**400,
            "start_char": -5,
            "end_char": "²",
            "char_count": None,
            "content_hash": {"h": 1},
            "total_chars": "5000位" + "9" * 5000,
            "extra": [1] * 1000,
            "content": "abc",
        },
        "ent_9",
        "rev_9",
        2,
    )
    assert result["entry_id"] == "ent_9"
    assert result["revision_id"] == "rev_9"
    assert result["index"] == 10**15
    assert result["start_char"] == 0
    assert result["end_char"] == 3  # end<start 修正为 start+len
    assert result["char_count"] == 0
    assert result["content_hash"] == ""
    assert result["total_chars"] == 0
    assert "extra" not in result


def test_segment_index_nonpositive_falls_back_to_request():
    result = normalize_segment({"index": 0, "content": "a"}, "e", "r", 3)
    assert result["index"] == 3
    assert result["char_count"] == 1


def _ott_client(fetch_json, fetch_text=lambda *a: None, profile=None):
    return OttClient(
        "https://x.example",
        "",
        "auth",
        fetch_json,
        fetch_text,
        1048576,
        endpoint_profile=profile,
    )


def test_ott_client_error_envelope_falls_back_to_static():
    urls = []

    def fetch_json(_k, url, _m, _mb):
        urls.append(url)
        if "/ott/v1/" in url:
            return {"error": {"code": "entry_not_found", "message": "no"}}
        return {"entry_id": "e1", "title": "T", "content": "good"}

    detail = _ott_client(fetch_json).get_entry("e1")
    assert detail == {"entry_id": "e1", "title": "T", "content": "good"}
    assert len(urls) == 2


def test_ott_client_static_segment_non_str_content_returns_none():
    client = _ott_client(
        lambda *a: None, fetch_text=lambda *a: ["seg"], profile="static"
    )
    assert client.get_segment("e1", "r1", 1) is None


def test_hub_client_detail_and_segment_normalized():
    def fetch_json(url):
        if "/segments/" in url:
            return {"content": "seg", "index": "²", "content_hash": ["h"]}
        return {"error": {"code": "entry_not_found"}}

    client = InstanceClient(
        "auth",
        [{"url": "https://x.example", "priority": 1, "profile": "service"}],
        fetch_json,
        lambda _u: None,
    )
    assert client.get_entry("e1") is None
    segment = client.get_segment("e1", "r1", 2)
    assert segment["content"] == "seg"
    assert segment["index"] == 2
    assert segment["content_hash"] == ""


def test_hub_client_static_segment_non_str_content_returns_none():
    client = InstanceClient(
        "auth",
        [{"url": "https://x.example", "priority": 1, "profile": "static"}],
        lambda _u: None,
        lambda _u: {"content": "x"},
    )
    assert client.get_segment("e1", "r1", 1) is None


def test_blocked_detail_container_hash_not_typeerror():
    assert is_blocked_detail({"content_hash": ["x"]}, {"sha256:a"}) is False
    assert is_blocked_detail({"content_hash": "sha256:a"}, {"sha256:a"}) is True
    assert is_blocked_detail(None, {"sha256:a"}) is False
    entries = [{"content_hash": ["x"], "entry_id": "e", "_authority": "a"}]
    assert finalize_entries(entries, {"sha256:a"}) == entries


def test_endorsement_problems_bounded():
    summary = summarize_endorsements(
        [{"endorser_repo_id": "x" * 100000, "signature": "z"}],
        target_repo_id="t",
        target_pubkey_fingerprint="a" * 64,
        fingerprints_by_repo_id={},
    )
    assert summary.invalid == 1
    assert len(summary.problems[0]) < 300


def test_endorsement_long_endorser_label_bounded_in_all_paths():
    error = verify_endorsement(
        {"endorser_repo_id": "hub-" + "x" * 500, "signature": "0" * 128},
        target_repo_id="t",
        target_pubkey_fingerprint="a" * 64,
        fingerprints_by_repo_id={},
    )
    assert error is not None and len(error) < 300 and "…" in error
