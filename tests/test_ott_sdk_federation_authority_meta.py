"""OTT SDK 联邦 authority 元信息查询纯核心测试（Phase 3b-part30）。

只引 ott_sdk.federation，不引 integration、不做网络：覆盖
authorities_of_repo 的按 repo_id 过滤与顺序不变、
authority_repo_urls 的映射与缺省空串、repo_id_of_url 的
首个匹配胜出与无匹配回退。
"""

from src.backend.ott_sdk.federation import (
    authorities_of_repo,
    authority_repo_urls,
    repo_id_of_url,
)

_META = {
    "inst-a": {
        "repo_id": "repo-1",
        "repo_url": "https://repo-1.example.org/ott-repo.json",
    },
    "rule:repo-1:r1": {
        "repo_id": "repo-1",
        "repo_url": "https://repo-1.example.org/ott-repo.json",
    },
    "inst-b": {
        "repo_id": "repo-2",
        "repo_url": "https://repo-2.example.org/ott-repo.json",
    },
    "bare": {},
}


def test_authorities_of_repo_filters_and_preserves_order():
    assert authorities_of_repo(_META, "repo-1") == ["inst-a", "rule:repo-1:r1"]
    assert authorities_of_repo(_META, "repo-2") == ["inst-b"]
    assert authorities_of_repo(_META, "repo-missing") == []
    assert authorities_of_repo({}, "repo-1") == []


def test_authority_repo_urls_maps_and_defaults_missing_to_empty():
    assert authority_repo_urls(_META) == {
        "inst-a": "https://repo-1.example.org/ott-repo.json",
        "rule:repo-1:r1": "https://repo-1.example.org/ott-repo.json",
        "inst-b": "https://repo-2.example.org/ott-repo.json",
        "bare": "",
    }
    assert authority_repo_urls({}) == {}


def test_repo_id_of_url_first_match_wins_and_missing_returns_empty():
    assert repo_id_of_url(_META, "https://repo-1.example.org/ott-repo.json") == "repo-1"
    assert repo_id_of_url(_META, "https://repo-2.example.org/ott-repo.json") == "repo-2"
    assert repo_id_of_url(_META, "https://unknown.example.org/x.json") == ""
    assert repo_id_of_url({}, "https://repo-1.example.org/ott-repo.json") == ""
