"""OTT SDK manifest 纯核心测试（Phase 3b-part1）：

SDK 面必须可独立引用（不依赖 Qt、应用配置与网络），且与旧
integration.ott_repo_manifest 的转发语义一致。
"""

import json

from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
)

from src.backend.ott_sdk.manifest import (
    manifest_hash,
    repo_cache_key,
    validate_repo_manifest,
    verify_manifest_signature,
)


def _sample_manifest() -> dict:
    return {
        "protocol": "ott-repo",
        "version": "1.0",
        "type": "repository",
        "repo_id": "texts.example.org",
        "name": "Demo",
        "mirrors": [{"url": "https://texts.example.org/ott-repo.json", "priority": 1}],
        "title": "Demo",
        "maintainer": {"name": "Someone"},
        "sources": [
            {
                "type": "ott-instance",
                "authority": "texts.example.org",
                "endpoints": [
                    {
                        "url": "https://texts.example.org/ott/",
                        "profile": "static",
                        "priority": 1,
                    }
                ],
            }
        ],
    }


def test_manifest_hash_is_canonical_and_stable():
    m = _sample_manifest()
    h1 = manifest_hash(m)
    h2 = manifest_hash(dict(reversed(list(m.items()))))
    assert h1 == h2
    assert h1.startswith("sha256:")
    canonical = json.dumps(
        m, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")
    import hashlib

    assert h1 == "sha256:" + hashlib.sha256(canonical).hexdigest()


def test_repo_cache_key_is_url_sha_prefix():
    import hashlib

    url = "https://example.com/ott-repo.json"
    assert (
        repo_cache_key(url) == "repo-" + hashlib.sha256(url.encode()).hexdigest()[:16]
    )


def test_validate_accepts_minimal_manifest():
    out = validate_repo_manifest(_sample_manifest())
    assert out is not None
    assert out["protocol"] == "ott-repo"
    assert out["sources"][0]["authority"] == "texts.example.org"
    assert out["sources"][0]["endpoints"][0]["profile"] == "static"


def test_validate_rejects_non_dict_and_missing_sources():
    assert validate_repo_manifest("nope") is None
    assert validate_repo_manifest({"id": "x"}) is None


def _sign_manifest(manifest: dict, key: Ed25519PrivateKey) -> str:
    canonical = {k: v for k, v in manifest.items() if k != "trust"}
    payload = json.dumps(
        canonical, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")
    return "ed25519:" + key.sign(payload).hex()


def test_verify_signature_roundtrip_and_tamper():
    key = Ed25519PrivateKey.generate()
    pub = "ed25519:" + key.public_key().public_bytes_raw().hex()
    m = _sample_manifest()
    m["trust"] = {"pubkey": pub, "signature": _sign_manifest(m, key)}
    assert verify_manifest_signature(m, pub, m["trust"]["signature"]) is True
    # 篡改正文 → 验签失败（trust 字段本身不入签）
    m2 = dict(m)
    m2["title"] = "Tampered"
    assert verify_manifest_signature(m2, pub, m["trust"]["signature"]) is False
    # 格式错误 → False 而非抛异常
    assert verify_manifest_signature(m, "not-hex", "00") is False
    assert verify_manifest_signature(m, pub, "zz") is False


def test_old_module_still_reexports_sdk_surface():
    """旧 integration 模块的转发名必须与 SDK 同值（绞杀期兼容）。"""
    from src.backend.integration import ott_repo_manifest as old

    assert old.validate_repo_manifest is validate_repo_manifest
    assert old.manifest_hash is manifest_hash
    assert old.repo_cache_key is repo_cache_key
    assert old.verify_manifest_signature is verify_manifest_signature
