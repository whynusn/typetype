"""OTT SDK tag 钉扎纯核心测试（D2-part1，ADR-416）。"""

import pytest

from src.backend.ott_sdk.pinning import (
    effective_manifest_url,
    extract_repo_ref,
    is_valid_repo_ref,
    pinned_manifest_url,
)

RAW = "https://raw.githubusercontent.com/whynusn/ott-source-hub/main/manifest.json"
RAW_TAG = (
    "https://raw.githubusercontent.com/whynusn/ott-source-hub/v1.2.3/manifest.json"
)


@pytest.mark.parametrize(
    "ref",
    ["v1.2.3", "main", "2026-11-12", "a" * 128, "abc123", "release-1", "v1.2.3-rc.1"],
)
def test_valid_refs(ref):
    assert is_valid_repo_ref(ref) is True


@pytest.mark.parametrize(
    "ref",
    [
        "",
        "feature/x",  # 含斜杠：单段钉扎不支持
        "..",
        ".",
        ".hidden",
        "-v1",
        "v1.",
        "v1.lock",
        "a..b",
        "a~b",
        "a^b",
        "a:b",
        "a?b",
        "a*b",
        "a[b",
        "a\\b",
        "a@{b",
        "a b",
        "a\tb",
        "a" * 129,
        None,
        123,
    ],
)
def test_invalid_refs(ref):
    assert is_valid_repo_ref(ref) is False


def test_pinned_manifest_url_replaces_ref_segment():
    assert (
        pinned_manifest_url(RAW, "v1.2.3")
        == "https://raw.githubusercontent.com/whynusn/ott-source-hub/v1.2.3/manifest.json"
    )
    assert pinned_manifest_url(RAW_TAG, "v1.2.0") == (
        "https://raw.githubusercontent.com/whynusn/ott-source-hub/v1.2.0/manifest.json"
    )
    # 同一 ref：等值返回
    assert pinned_manifest_url(RAW_TAG, "v1.2.3") == RAW_TAG


def test_pinned_manifest_url_preserves_query_and_fragment():
    url = RAW + "?x=1#frag"
    assert pinned_manifest_url(url, "v1.2.3") == (
        "https://raw.githubusercontent.com/whynusn/ott-source-hub/v1.2.3/"
        "manifest.json?x=1#frag"
    )


def test_pinned_manifest_url_rejects_non_raw_urls():
    pages = "https://whynusn.github.io/ott-source-hub/manifest.json"
    assert pinned_manifest_url(pages, "v1.2.3") is None
    assert pinned_manifest_url("https://example.org/ott-repo.json", "v1.2.3") is None
    assert pinned_manifest_url("file:///tmp/manifest.json", "v1.2.3") is None
    # 路径段不足（无 ref 段可替换）
    assert (
        pinned_manifest_url("https://raw.githubusercontent.com/a/b/main", "v1")
        is None
    )


def test_pinned_manifest_url_rejects_invalid_ref():
    assert pinned_manifest_url(RAW, "feature/x") is None
    assert pinned_manifest_url(RAW, "") is None


def test_extract_repo_ref():
    assert extract_repo_ref(RAW) == "main"
    assert extract_repo_ref(RAW_TAG) == "v1.2.3"
    assert extract_repo_ref("https://example.org/ott-repo.json") == ""
    assert extract_repo_ref("file:///tmp/manifest.json") == ""


def test_effective_manifest_url():
    assert effective_manifest_url(RAW, "") == RAW
    assert effective_manifest_url(RAW, "v1.2.3") == RAW_TAG
    # 非法 ref / 不可钉扎 URL：原样返回，不改写
    assert effective_manifest_url(RAW, "feature/x") == RAW
    pages = "https://whynusn.github.io/ott-source-hub/manifest.json"
    assert effective_manifest_url(pages, "v1.2.3") == pages
