"""OTT SDK ott-script 下载校验纯核心测试（Phase 3b-part17）。

只引 ott_sdk.script_download，不引 integration、不做网络：覆盖
缓存键、下载 URL 最小校验与 checksum 归一化/比对的容错口径。
"""

import hashlib

from src.backend.ott_sdk.script_download import (
    checksum_matches,
    normalize_expected_checksum,
    script_cache_key,
    validate_script_url,
)


def test_script_cache_key_shape_and_determinism():
    key = script_cache_key("https://example.com/s.py")
    assert key.startswith("script-")
    assert (
        key == "script-" + hashlib.sha256(b"https://example.com/s.py").hexdigest()[:16]
    )
    assert script_cache_key("https://example.com/s.py") == key
    assert script_cache_key("https://example.com/other.py") != key


def test_validate_script_url_accepts_public_domain_and_ip():
    assert validate_script_url("https://example.com/s.py") is True
    assert validate_script_url("http://example.com:8080/s.py") is True
    # 域名形式放行：公网性由 manifest 审核保证，不做 DNS。
    assert validate_script_url("https://EXAMPLE.COM./s.py") is True
    assert validate_script_url("https://8.8.8.8/s.py") is True
    assert validate_script_url("https://2606:4700:4700::1111/s.py") is True


def test_validate_script_url_rejects_scheme_and_host_shape():
    assert validate_script_url("") is False
    assert validate_script_url("   ") is False
    assert validate_script_url(None) is False  # type: ignore[arg-type]
    assert validate_script_url("file:///tmp/s.py") is False
    assert validate_script_url("ftp://example.com/s.py") is False
    assert validate_script_url("https://") is False
    assert validate_script_url("https://localhost/s.py") is False
    assert validate_script_url("https://localhost.localdomain/s.py") is False
    assert validate_script_url("https://localhost./s.py") is False


def test_validate_script_url_rejects_non_public_ip_literals():
    for url in (
        "https://127.0.0.1/s.py",
        "https://10.0.0.5/s.py",
        "https://192.168.1.1/s.py",
        "https://172.16.0.1/s.py",
        "https://169.254.1.1/s.py",
        "https://100.64.0.5/s.py",
        "https://100.127.255.255/s.py",
        "https://224.0.0.1/s.py",
        "https://0.0.0.0/s.py",
        "https://[::1]/s.py",
        # IPv4-mapped IPv6 先映射为 IPv4 再判定：环回仍拒绝。
        "https://[::ffff:127.0.0.1]/s.py",
    ):
        assert validate_script_url(url) is False, url


def test_normalize_expected_checksum_prefix_and_case():
    assert normalize_expected_checksum("ABCDEF") == "abcdef"
    assert normalize_expected_checksum("sha256:ABCDEF") == "abcdef"
    assert normalize_expected_checksum("  SHA256: AbCdEf  ") == "abcdef"
    assert normalize_expected_checksum("") == ""
    assert normalize_expected_checksum("sha256:") == ""


def test_checksum_matches_empty_means_allow():
    source = "print('hi')"
    digest = hashlib.sha256(source.encode("utf-8")).hexdigest()
    assert checksum_matches(source, "") is True
    assert checksum_matches(source, digest) is True
    assert checksum_matches(source, "sha256:" + digest.upper()) is True
    assert checksum_matches(source, "0" * 64) is False
    assert checksum_matches("other", digest) is False
