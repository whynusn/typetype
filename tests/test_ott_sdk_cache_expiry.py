"""OTT SDK 缓存过期判定测试（Phase 3b-part48）。

本测试只引 ott_sdk.cache_expiry（不引解释器、不做磁盘/网络）：
TTL 与 manifest expires_at 的判定口径必须与原三处调用方
（ott_cached_fetcher / ott_repo_manifest / ott_script_client）
逐项一致，尤其两处边界口径的差异不得被统一。
"""

from datetime import datetime, timezone

from src.backend.ott_sdk.cache_expiry import is_cache_expired, manifest_expired

NOW = 1_000_000.0
NOW_DT = datetime(2026, 10, 29, tzinfo=timezone.utc)


def test_ttl_strict_boundary():
    # 默认口径（fetcher / repo manifest）：age > ttl 才过期，恰到期不过期。
    assert not is_cache_expired(NOW - 60, NOW, 60)
    assert is_cache_expired(NOW - 61, NOW, 60)
    assert not is_cache_expired(NOW - 30, NOW, 60)


def test_ttl_inclusive_boundary():
    # 脚本缓存口径：age >= ttl 即过期，ttl=0 时 age 恒 >= 0（总是刷新）。
    assert is_cache_expired(NOW - 60, NOW, 60, inclusive=True)
    assert is_cache_expired(NOW, NOW, 0, inclusive=True)
    assert not is_cache_expired(NOW, NOW, 0)
    assert not is_cache_expired(NOW - 30, NOW, 60, inclusive=True)


def test_ttl_clock_skew_not_expired():
    # 时钟回拨致 age 为负时，两种口径均不过期。
    assert not is_cache_expired(NOW + 10, NOW, 60)
    assert not is_cache_expired(NOW + 10, NOW, 60, inclusive=True)


def test_manifest_expired_missing_or_bad():
    assert not manifest_expired({}, NOW_DT)
    assert not manifest_expired({"expires_at": ""}, NOW_DT)
    assert not manifest_expired({"expires_at": "not-a-date"}, NOW_DT)
    assert not manifest_expired({"expires_at": None}, NOW_DT)


def test_manifest_expired_past_future_and_exact():
    assert manifest_expired({"expires_at": "2026-10-28T00:00:00+00:00"}, NOW_DT)
    assert not manifest_expired({"expires_at": "2026-10-30T00:00:00+00:00"}, NOW_DT)
    # 恰到期不算过期（> 才算）。
    assert not manifest_expired({"expires_at": "2026-10-29T00:00:00+00:00"}, NOW_DT)


def test_manifest_expired_naive_treated_as_utc():
    assert manifest_expired({"expires_at": "2026-10-28T00:00:00"}, NOW_DT)
    assert not manifest_expired({"expires_at": "2026-10-30T00:00:00"}, NOW_DT)
