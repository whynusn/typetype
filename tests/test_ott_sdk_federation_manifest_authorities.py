"""OTT SDK 联邦 manifest 源 authority 收集纯核心测试（Phase 3b-part29）。

只引 ott_sdk.federation，不引 integration、不做网络：覆盖
manifest_source_authorities 的四类源口径（instance 非空才收、
rule 经 repo 命名空间拼装、script / bridge 指纹与空值回退、
未知类型跳过、顺序不变）与 rule_authority 的 repo 回退。
"""

import hashlib

from src.backend.ott_sdk.federation import (
    manifest_source_authorities,
    rule_authority,
)


def test_rule_authority_with_and_without_repo():
    assert rule_authority("repo-1", "r1") == "rule:repo-1:r1"
    assert rule_authority("", "r1") == "rule:r1"


def test_manifest_source_authorities_empty_manifest():
    assert manifest_source_authorities(None) == []
    assert manifest_source_authorities({}) == []


def test_manifest_source_authorities_mixed_sources_in_order():
    script_url = "https://example.com/script.py"
    bridge_endpoint = "https://example.com/bridge"
    script_fp = hashlib.sha256(script_url.encode("utf-8")).hexdigest()[:12]
    bridge_fp = hashlib.sha256(bridge_endpoint.encode("utf-8")).hexdigest()[:12]
    manifest = {
        "repo_id": "repo-1",
        "sources": [
            {"type": "ott-instance", "authority": "inst-a"},
            {"type": "ott-instance", "authority": ""},
            {"type": "ott-rule", "rule_id": "r1"},
            {"type": "ott-rule", "rule_id": ""},
            {"type": "ott-script", "url": script_url},
            {"type": "ott-script", "url": ""},
            {"type": "ott-bridge", "endpoint": bridge_endpoint},
            {"type": "ott-bridge", "endpoint": ""},
            {"type": "ott-unknown", "authority": "nope"},
        ],
    }
    assert manifest_source_authorities(manifest) == [
        "inst-a",
        "rule:repo-1:r1",
        f"script:{script_fp}",
        "script",
        f"bridge:{bridge_fp}",
        "bridge",
    ]


def test_manifest_source_authorities_rule_without_repo_id():
    manifest = {
        "sources": [
            {"type": "ott-rule", "rule_id": "r9"},
        ],
    }
    assert manifest_source_authorities(manifest) == ["rule:r9"]
