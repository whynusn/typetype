"""OTT SDK 联邦详情屏蔽判定纯核心测试（Phase 3b-part39）。

只引 ott_sdk.federation，不引 integration、不做网络：覆盖
is_blocked_detail 的命中 / 未命中 / None 详情 / 缺失
content_hash / 空屏蔽集口径；原口径来自
OttFederationProvider.get_entry 与 get_segment 的屏蔽分支
（两处此前逐字重复）。
"""

from src.backend.ott_sdk.federation import is_blocked_detail


def test_blocked_hash_is_blocked():
    assert is_blocked_detail({"content_hash": "sha256:abc"}, {"sha256:abc"}) is True


def test_unblocked_hash_is_not_blocked():
    assert is_blocked_detail({"content_hash": "sha256:abc"}, {"sha256:xyz"}) is False


def test_none_detail_is_not_blocked():
    assert is_blocked_detail(None, {"sha256:abc"}) is False


def test_missing_content_hash_is_not_blocked():
    assert is_blocked_detail({"entry_id": "e1"}, {"sha256:abc"}) is False


def test_empty_blocked_set_never_blocks():
    assert is_blocked_detail({"content_hash": "sha256:abc"}, set()) is False


def test_detail_not_mutated():
    detail = {"content_hash": "sha256:abc", "entry_id": "e1"}
    assert is_blocked_detail(detail, {"sha256:abc"}) is True
    assert detail == {"content_hash": "sha256:abc", "entry_id": "e1"}
