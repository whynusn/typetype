"""OTT SDK 联邦预览 repository-ref 提取纯核心测试（Phase 3b-part32）。

只引 ott_sdk.federation，不引 integration、不做网络：覆盖
preview_repository_refs 的类型过滤、label 回退、tags 口径
与空 manifest / 非 list sources 容错；原口径来自
OttFederationProvider.preview_manifest 的 refs 推导。
"""

from src.backend.ott_sdk.federation import preview_repository_refs


def test_preview_refs_filters_non_repository_ref_and_non_dict():
    manifest = {
        "sources": [
            {
                "type": "repository-ref",
                "url": "https://a.example/r1",
                "label": "R1",
                "tags": ["x"],
            },
            {"type": "ott-instance", "url": "https://b.example"},
            "not-a-dict",
            {"type": "repository-ref", "url": "https://a.example/r2"},
        ]
    }
    assert preview_repository_refs(manifest) == [
        {"url": "https://a.example/r1", "label": "R1", "tags": ["x"]},
        {"url": "https://a.example/r2", "label": "https://a.example/r2", "tags": []},
    ]


def test_preview_refs_label_falls_back_to_url_and_tags_none_is_empty():
    manifest = {
        "sources": [
            {
                "type": "repository-ref",
                "url": "https://a.example/r",
                "label": "",
                "tags": None,
            },
            {"type": "repository-ref", "tags": ["t"]},
        ]
    }
    assert preview_repository_refs(manifest) == [
        {"url": "https://a.example/r", "label": "https://a.example/r", "tags": []},
        {"url": "", "label": "", "tags": ["t"]},
    ]


def test_preview_refs_empty_manifest_or_non_list_sources():
    assert preview_repository_refs(None) == []
    assert preview_repository_refs({}) == []
    assert preview_repository_refs({"sources": "not-a-list"}) == []
    assert preview_repository_refs({"sources": None}) == []


def test_preview_refs_does_not_mutate_input():
    sources = [{"type": "repository-ref", "url": "https://a.example/r", "tags": ["x"]}]
    manifest = {"sources": sources}
    assert preview_repository_refs(manifest) == [
        {"url": "https://a.example/r", "label": "https://a.example/r", "tags": ["x"]}
    ]
    assert manifest["sources"] == sources
