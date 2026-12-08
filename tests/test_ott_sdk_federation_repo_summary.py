"""OTT SDK 联邦订阅摘要组装纯核心测试（Phase 3b-part34）。

只引 ott_sdk.federation，不引 integration、不做网络：覆盖
repo_summary 的禁用分支、不兼容分支、正常分支（字段、
authority 收集、instance_count、unsupported_sources 口径）、
拉取失败分支与入参不被改动；原口径来自
OttFederationProvider.list_repos 的逐订阅组装。
"""

from src.backend.ott_sdk.federation import repo_summary, taken_down_sources


def test_repo_summary_disabled_branch_ignores_manifest():
    manifest = {"name": "ShouldBeIgnored", "repo_id": "r9"}
    assert repo_summary(
        "https://a.example/repo", False, "pending", "2026-10-01", manifest
    ) == {
        "url": "https://a.example/repo",
        "enabled": False,
        "trust_state": "pending",
        "added_at": "2026-10-01",
        "pinned_ref": "",
        "loaded": False,
        "name": "",
        "description": "",
        "maintainer": {},
        "license": "",
        "updated_at": "",
        "repo_id": "",
        "authorities": [],
        "taken_down_sources": [],
        "instance_count": 0,
        "error": None,
        "incompatible_reason": None,
        "unsupported_sources": [],
    }


def test_repo_summary_incompatible_branch_key_set():
    manifest = {
        "name": "N",
        "description": "d",
        "repo_id": "r1",
        "requires": {"client_features": ["some-missing-feature-xyz"]},
    }
    result = repo_summary(
        "https://a.example/repo", True, "verified", "2026-10-01", manifest
    )
    assert result == {
        "url": "https://a.example/repo",
        "enabled": True,
        "trust_state": "verified",
        "added_at": "2026-10-01",
        "pinned_ref": "",
        "loaded": True,
        "name": "N",
        "description": "d",
        "repo_id": "r1",
        "authorities": [],
        "taken_down_sources": [],
        "instance_count": 0,
        "error": None,
        "incompatible_reason": "缺少客户端能力: some-missing-feature-xyz",
    }
    # 不兼容分支不含 maintainer / license / updated_at /
    # unsupported_sources 键，与原分支键集一致；taken_down_sources
    # 恒在（空 list），与禁用 / 拉取失败分支同形（ADR-424）。
    assert "maintainer" not in result
    assert "unsupported_sources" not in result
    assert result["taken_down_sources"] == []


def test_repo_summary_normal_branch_fields_and_counts():
    manifest = {
        "name": "N",
        "description": "d",
        "maintainer": {"name": "m"},
        "license": "MIT",
        "updated_at": "2026-10-02",
        "repo_id": "repo1",
        "sources": [
            {"type": "ott-instance", "authority": "inst-a"},
            {"type": "ott-instance", "authority": "inst-b"},
            {"type": "ott-rule", "rule_id": "r1"},
            {"type": "ott-bridge", "bridge_kind": "generic-http"},
            {"type": "ott-bridge", "bridge_kind": "custom-kind", "label": "Custom"},
            {"type": "ott-bridge", "bridge_kind": "other-kind"},
            {"type": "ott-bridge"},
        ],
    }
    assert repo_summary(
        "https://a.example/repo", True, "verified", "2026-10-01", manifest
    ) == {
        "url": "https://a.example/repo",
        "enabled": True,
        "trust_state": "verified",
        "added_at": "2026-10-01",
        "pinned_ref": "",
        "loaded": True,
        "name": "N",
        "description": "d",
        "maintainer": {"name": "m"},
        "license": "MIT",
        "updated_at": "2026-10-02",
        "repo_id": "repo1",
        "authorities": [
            "inst-a",
            "inst-b",
            "rule:repo1:r1",
            "bridge",
            "bridge",
            "bridge",
            "bridge",
        ],
        "taken_down_sources": [],
        "instance_count": 2,
        "error": None,
        "incompatible_reason": None,
        "unsupported_sources": ["Custom", "other-kind", ""],
    }


def test_repo_summary_failed_load_branch():
    assert repo_summary(
        "https://a.example/repo", True, "pending", "2026-10-01", None
    ) == {
        "url": "https://a.example/repo",
        "enabled": True,
        "trust_state": "pending",
        "added_at": "2026-10-01",
        "pinned_ref": "",
        "loaded": False,
        "name": "",
        "description": "",
        "maintainer": {},
        "license": "",
        "updated_at": "",
        "repo_id": "",
        "authorities": [],
        "taken_down_sources": [],
        "instance_count": 0,
        "error": "加载失败",
        "incompatible_reason": None,
        "unsupported_sources": [],
    }


def test_repo_summary_defaults_and_does_not_mutate_input():
    sources = [{"type": "ott-instance", "authority": "a"}]
    manifest = {"sources": sources}
    result = repo_summary("https://a.example/repo", True, "verified", "", manifest)
    assert result["name"] == ""
    assert result["loaded"] is True
    assert result["authorities"] == ["a"]
    assert result["instance_count"] == 1
    assert manifest == {"sources": sources}


def test_repo_summary_carries_pinned_ref():
    """D2 钉扎（ADR-416）：摘要透传 pinned_ref，供订阅管理 UI 展示。"""
    manifest = {"name": "N", "repo_id": "r1"}
    result = repo_summary(
        "https://a.example/repo",
        True,
        "verified",
        "",
        manifest,
        pinned_ref="v1.2.3",
    )
    assert result["pinned_ref"] == "v1.2.3"
    disabled = repo_summary(
        "https://a.example/repo",
        False,
        "verified",
        "",
        manifest,
        pinned_ref="v1.2.3",
    )
    assert disabled["pinned_ref"] == "v1.2.3"


def test_taken_down_sources_mixed_manifest():
    """D6 后续（ADR-424）：正常分支只列 taken-down 源，label 回退
    label → authority → type；缺 rights / 非 dict rights / 非法
    status 一律按 active 计，不列入。"""
    manifest = {
        "repo_id": "repo1",
        "sources": [
            {
                "type": "ott-instance",
                "authority": "inst-down",
                "label": "下架实例",
                "rights": {"status": "taken-down"},
            },
            {
                "type": "ott-rule",
                "rule_id": "r-down",
                "rights": {"status": "taken-down"},
            },
            {
                "type": "ott-instance",
                "authority": "inst-ok",
                "rights": {"status": "active"},
            },
            {
                "type": "ott-rule",
                "rule_id": "r-disputed",
                "rights": {"status": "disputed"},
            },
            {"type": "ott-instance", "authority": "inst-norights"},
            {
                "type": "ott-instance",
                "authority": "inst-badrights",
                "rights": "taken-down",
            },
            {
                "type": "ott-instance",
                "authority": "inst-badstatus",
                "rights": {"status": "bogus"},
            },
            {
                "type": "repository-ref",
                "label": "下架引用",
                "rights": {"status": "taken-down"},
            },
            {"type": "mystery-kind", "rights": {"status": "taken-down"}},
        ],
    }
    result = repo_summary(
        "https://a.example/repo", True, "verified", "2026-10-01", manifest
    )
    assert result["taken_down_sources"] == [
        {"label": "下架实例", "authority": "inst-down"},
        {"label": "rule:repo1:r-down", "authority": "rule:repo1:r-down"},
        {"label": "下架引用", "authority": ""},
        {"label": "mystery-kind", "authority": ""},
    ]
    # authorities 仍按 manifest 全量计数（已下架源也在其中，见 ADR-424）；
    # 入参 manifest 不被改动。
    assert "inst-down" in result["authorities"]
    assert "rule:repo1:r-down" in result["authorities"]
    assert manifest["sources"][0]["rights"] == {"status": "taken-down"}


def test_taken_down_sources_empty_manifest_and_none():
    assert taken_down_sources(None) == []
    assert taken_down_sources({}) == []
    assert taken_down_sources({"sources": []}) == []
    assert taken_down_sources({"sources": [{"type": "ott-instance"}]}) == []
    # 非 dict 源跳过，不抛错。
    assert taken_down_sources({"sources": ["oops", None]}) == []
