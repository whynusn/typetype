"""OTT SDK 联邦预览摘要组装纯核心测试（Phase 3b-part33）。

只引 ott_sdk.federation，不引 integration、不做网络：覆盖
preview_manifest_summary 的字段缺省、source_count 的 dict
源计数口径、repositories 原样贴回与入参不被改动；原口径来自
OttFederationProvider.preview_manifest 的返回组装。
"""

from src.backend.ott_sdk.federation import preview_manifest_summary


def test_preview_summary_full_manifest_fields_and_source_count():
    manifest = {
        "type": "directory",
        "name": "Dir",
        "description": "d",
        "license": "MIT",
        "maintainer": {"name": "m"},
        "repo_id": "r1",
        "sources": [
            {"type": "repository-ref", "url": "https://a.example/r"},
            {"type": "ott-instance", "authority": "a"},
            "not-a-dict",
        ],
    }
    refs = [{"url": "https://a.example/r", "label": "R", "tags": []}]
    assert preview_manifest_summary(manifest, "https://a.example/dir", refs) == {
        "url": "https://a.example/dir",
        "error": "",
        "type": "directory",
        "name": "Dir",
        "description": "d",
        "license": "MIT",
        "maintainer": {"name": "m"},
        "repo_id": "r1",
        "source_count": 2,
        "repositories": refs,
    }


def test_preview_summary_defaults_when_fields_missing():
    assert preview_manifest_summary({}, "https://a.example/dir", []) == {
        "url": "https://a.example/dir",
        "error": "",
        "type": "repository",
        "name": "",
        "description": "",
        "license": "",
        "maintainer": {},
        "repo_id": "",
        "source_count": 0,
        "repositories": [],
    }


def test_preview_summary_does_not_mutate_input():
    sources = [{"type": "ott-instance", "authority": "a"}]
    manifest = {"name": "N", "sources": sources}
    refs = [{"url": "https://a.example/r", "label": "R", "tags": []}]
    result = preview_manifest_summary(manifest, "https://a.example/dir", refs)
    assert result["repositories"] == refs
    assert manifest == {"name": "N", "sources": sources}
    assert refs == [{"url": "https://a.example/r", "label": "R", "tags": []}]
