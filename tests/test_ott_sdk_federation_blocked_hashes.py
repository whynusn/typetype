"""OTT SDK 联邦屏蔽 content_hash 集纯核心测试（Phase 3b-part31）。

只引 ott_sdk.federation，不引 integration、不做网络：覆盖
blocked_content_hashes 的非 list 回空集、非空字符串过滤与
重复去重；原口径来自 OttFederationProvider._blocked_content_hashes，
供 _finalize / get_entry / get_segment 共用。
"""

from src.backend.ott_sdk.federation import blocked_content_hashes


def test_blocked_hashes_non_list_returns_empty():
    assert blocked_content_hashes(None) == set()
    assert blocked_content_hashes("abc") == set()
    assert blocked_content_hashes({"abc"}) == set()
    assert blocked_content_hashes(123) == set()
    assert blocked_content_hashes([]) == set()


def test_blocked_hashes_keeps_only_nonempty_strings_and_dedupes():
    assert blocked_content_hashes(["a1", "", "b2", "a1", 42, None, True, "b2"]) == {
        "a1",
        "b2",
    }


def test_blocked_hashes_does_not_mutate_input():
    raw = ["a1", "", "b2"]
    assert blocked_content_hashes(raw) == {"a1", "b2"}
    assert raw == ["a1", "", "b2"]
