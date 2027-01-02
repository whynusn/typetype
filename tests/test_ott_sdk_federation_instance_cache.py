"""OTT SDK 联邦实例缓存目录后缀纯核心测试（Phase 3b-part41）。

只引 ott_sdk.federation，不引 integration、不做网络与磁盘 IO：
覆盖 instance_cache_suffix 的已知指纹值（硬编码期望，避免
测试与实现共用同一行代码而失去断言力）/ 12 位 hex 形状 /
不同 authority 指纹不同 / 空 authority 指纹；原口径来自
OttFederationProvider._instance_cache_dir 的指纹段。
"""

from src.backend.ott_sdk.federation import instance_cache_suffix


def test_known_authority_fingerprint():
    assert instance_cache_suffix("example-authority") == "6bdec0dfae1a"


def test_another_known_authority_fingerprint():
    assert instance_cache_suffix("ott-instance-a") == "919836f2c237"


def test_empty_authority_is_sha256_empty_prefix():
    assert instance_cache_suffix("") == "e3b0c44298fc"


def test_suffix_is_12_hex_chars():
    suffix = instance_cache_suffix("some-authority")
    assert len(suffix) == 12
    assert all(c in "0123456789abcdef" for c in suffix)


def test_different_authorities_give_different_suffixes():
    assert instance_cache_suffix("auth-a") != instance_cache_suffix("auth-b")


def test_same_authority_is_deterministic():
    assert instance_cache_suffix("auth-a") == instance_cache_suffix("auth-a")
