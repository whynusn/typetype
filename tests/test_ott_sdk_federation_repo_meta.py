"""OTT SDK 联邦订阅归属注入纯核心测试（Phase 3b-part28）。

只引 ott_sdk.federation，不引 integration、不做网络：覆盖
apply_repo_meta 的 _repo_* 覆盖、_source_label / _source_type 回退链、
_refresh_policy 条件写入、空 meta 不动与非 dict 条目跳过。
"""

from src.backend.ott_sdk.federation import apply_repo_meta


def _meta(**overrides):
    meta = {
        "repo_id": "repo-1",
        "repo_name": "Repo One",
        "repo_url": "https://example.com/repo",
        "repo_max_entries": 50,
        "repo_trust_state": "verified",
        "source_label": "源显示名",
        "source_type": "ott-instance",
        "refresh_policy": {"mode": "interval", "seconds": 3600},
    }
    meta.update(overrides)
    return meta


def test_apply_repo_meta_fills_and_overwrites():
    entries = [
        {"entry_id": "e1", "_repo_id": "old", "_source_type": "old-type"},
        "not-a-dict",
    ]
    apply_repo_meta(entries, _meta())
    assert entries[0] == {
        "entry_id": "e1",
        "_repo_id": "repo-1",
        "_repo_name": "Repo One",
        "_repo_url": "https://example.com/repo",
        "_repo_max_entries": 50,
        "_repo_trust_state": "verified",
        "_source_label": "源显示名",
        "_source_type": "ott-instance",
        "_source_id": "",  # ADR-465：meta 无 source_id 即 ""（无认领）
        "_refresh_policy": {"mode": "interval", "seconds": 3600},
    }
    assert entries[1] == "not-a-dict"


def test_apply_repo_meta_defaults_when_keys_missing():
    entries = [{"entry_id": "e1"}]
    apply_repo_meta(entries, {})
    assert entries[0] == {"entry_id": "e1"}
    apply_repo_meta(entries, {"repo_id": "r"})
    assert entries[0]["_repo_id"] == "r"
    assert entries[0]["_repo_name"] == ""
    assert entries[0]["_repo_url"] == ""
    assert entries[0]["_repo_max_entries"] == 0
    assert entries[0]["_repo_trust_state"] == ""
    assert entries[0]["_source_label"] == ""
    assert entries[0]["_source_type"] == ""


def test_apply_repo_meta_label_and_type_fallback_chain():
    entries = [
        {"entry_id": "e1", "source_label": "条目名"},
        {"entry_id": "e2", "source_key": "key-2"},
        {"entry_id": "e3", "_source_type": "kept-type"},
        {"entry_id": "e4"},
    ]
    meta = _meta(source_label="", source_type="")
    del meta["source_label"]
    del meta["source_type"]
    # meta 缺 source_label/source_type 时走条目回退链。
    apply_repo_meta(entries, meta)
    assert entries[0]["_source_label"] == "条目名"
    assert entries[1]["_source_label"] == "key-2"
    assert entries[2]["_source_label"] == ""
    assert entries[3]["_source_label"] == ""
    assert entries[2]["_source_type"] == "kept-type"
    assert entries[3]["_source_type"] == ""


def test_apply_repo_meta_none_refresh_policy_keeps_existing():
    entries = [{"entry_id": "e1", "_refresh_policy": {"mode": "on_demand"}}]
    apply_repo_meta(entries, _meta(refresh_policy=None))
    assert entries[0]["_refresh_policy"] == {"mode": "on_demand"}
    entries2 = [{"entry_id": "e2"}]
    apply_repo_meta(entries2, _meta(refresh_policy=None))
    assert "_refresh_policy" not in entries2[0]


def test_apply_repo_meta_empty_meta_is_noop():
    entries = [{"entry_id": "e1", "_repo_id": "keep"}]
    apply_repo_meta(entries, {})
    assert entries[0] == {"entry_id": "e1", "_repo_id": "keep"}


# ---------------------------------------------------------------------------
# D6 源级 rights 注入
# ---------------------------------------------------------------------------


def test_apply_repo_meta_injects_rights():
    entries = [{"entry_id": "e1"}]
    meta = _meta(
        rights={
            "license": "CC-BY",
            "provenance": "上游 API",
            "status": "disputed",
        }
    )
    apply_repo_meta(entries, meta)
    assert entries[0]["_rights_license"] == "CC-BY"
    assert entries[0]["_rights_provenance"] == "上游 API"
    assert entries[0]["_rights_status"] == "disputed"


def test_apply_repo_meta_rights_defaults_missing_keys():
    entries = [{"entry_id": "e1"}]
    apply_repo_meta(entries, _meta(rights={"status": "taken-down"}))
    assert entries[0]["_rights_license"] == "unknown"
    assert entries[0]["_rights_provenance"] == ""
    assert entries[0]["_rights_status"] == "taken-down"


def test_apply_repo_meta_without_rights_leaves_entries_untouched():
    entries = [{"entry_id": "e1", "_rights_status": "disputed"}]
    apply_repo_meta(entries, _meta())
    assert entries[0]["_rights_status"] == "disputed"
    assert "_rights_license" not in entries[0]
