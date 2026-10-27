"""OTT SDK 客户端路由纯核心测试（Phase 3b-part16）。

只引 ott_sdk.client，不引 integration、不做网络：覆盖 profile
试探顺序、候选 base URL 列表与静态分段拼装的容错口径。
"""

import hashlib

from src.backend.ott_sdk.client import (
    DEFAULT_STATIC_SEGMENT_SIZE,
    build_static_segment,
    profile_base_urls,
    profiles_to_try,
)


def test_profiles_to_try_declared_and_undeclared():
    assert profiles_to_try("service") == ("service",)
    assert profiles_to_try("static") == ("static",)
    assert profiles_to_try(None) == ("service", "static")
    # 非法声明与未声明等价：两者都试（构造层已归一为 None）。
    assert profiles_to_try("bogus") == ("service", "static")
    assert profiles_to_try("") == ("service", "static")


def test_profile_base_urls_order_and_dedup():
    assert profile_base_urls("https://a.example", "https://b.example") == [
        "https://a.example",
        "https://b.example",
    ]
    assert profile_base_urls("", "https://b.example") == ["https://b.example"]
    assert profile_base_urls("https://a.example", "") == ["https://a.example"]
    assert profile_base_urls("", "") == []
    # mirror 与 primary 重复时不追加。
    assert profile_base_urls("https://a.example", "https://a.example") == [
        "https://a.example"
    ]


def test_build_static_segment_offsets_and_hash():
    content = "hello world"
    segment = build_static_segment("e1", "r1", 2, 1000, content)
    assert segment["entry_id"] == "e1"
    assert segment["revision_id"] == "r1"
    assert segment["index"] == 2
    assert segment["start_char"] == 1000
    assert segment["end_char"] == 1000 + len(content)
    assert segment["char_count"] == len(content)
    assert segment["content_hash"] == (
        "sha256:" + hashlib.sha256(content.encode("utf-8")).hexdigest()
    )
    assert segment["content"] == content


def test_build_static_segment_first_and_hint_clamp():
    first = build_static_segment("e1", "r1", 1, DEFAULT_STATIC_SEGMENT_SIZE, "ab")
    assert first["start_char"] == 0
    assert first["end_char"] == 2
    # hint 小于 1 时按 1 计，不修正、不抛异常。
    clamped = build_static_segment("e1", "r1", 3, 0, "xyz")
    assert clamped["start_char"] == 2
    assert clamped["end_char"] == 5
    assert clamped["char_count"] == 3


def test_build_static_segment_counts_chars_not_bytes():
    content = "中文跟打"
    segment = build_static_segment("e1", "r1", 1, 1000, content)
    assert segment["char_count"] == 4
    assert segment["end_char"] == 4
    assert segment["content_hash"] == (
        "sha256:" + hashlib.sha256(content.encode("utf-8")).hexdigest()
    )
