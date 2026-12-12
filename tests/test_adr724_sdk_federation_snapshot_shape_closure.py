"""ADR-724：ott_sdk federation/hub/snapshot 直达面形状收口测试。

口径承 ADR-719~723：bool 只认真 bool、身份整串拒绝不截断、
展示截断、计数钳界、NaN/inf/巨数不绕守卫、校验在派发/写
状态之前、失败不写状态、回包形状过滤不冒充、别名拷贝断开、
毒化不驻留、generator 只消费一遍。合法语义逐字保留。
"""

import hashlib
import math
from datetime import datetime

from src.backend.ott_sdk import cache_expiry as ce
from src.backend.ott_sdk import client as client_mod
from src.backend.ott_sdk import federation as fed
from src.backend.ott_sdk import hub_client as hub
from src.backend.ott_sdk import refresh_policy as rp
from src.backend.ott_sdk import snapshot as snap
from src.backend.ott_sdk import snapshot_materialize as mat
from src.backend.ott_sdk import snapshot_schedule as sched
from src.backend.ott_sdk import snapshot_store as store

BIG = "x" * 100_000


# ---- federation: 版本/声明 ----
def test_compare_versions_poison_no_crash():
    assert fed.compare_versions("1.10", "1.9") == 1
    assert fed.compare_versions("1.0", "1") == 1
    assert fed.compare_versions(None, "1") == -1
    assert fed.compare_versions("1..2", "1..2") == 0
    assert fed.compare_versions("9" * 6000, "1") == -1  # 超界非法按最小
    assert fed.compare_versions("2", "10") == -1


def test_satisfies_poison_false():
    assert fed.satisfies_ott_core(">=1.0", "1.0")
    assert not fed.satisfies_ott_core(None, "1.0")
    assert not fed.satisfies_ott_core(">=1.0", None)
    assert not fed.satisfies_ott_core(">=" + "9" * 6000, "1.0")


def test_repo_incompatibility_poison_bounded():
    assert fed.repo_incompatibility(None) is None
    assert fed.repo_incompatibility({"requires": "x"}) is None
    reason = fed.repo_incompatibility({"requires": {"ott_core": ">=" + BIG}})
    assert reason is not None and len(reason) < 200
    reason = fed.repo_incompatibility(
        {"requires": {"client_features": [BIG, ["x"], "warp_drive"]}}
    )
    assert reason is not None and "warp_drive" in reason and len(reason) < 400
    assert fed.repo_incompatibility({"requires": {"ott_core": ">=1.0"}}) is None


def test_declared_permissions_capped_identity():
    assert fed.declared_script_secrets(None) == []
    secrets = fed.declared_script_secrets(
        {"permissions": {"secrets": [BIG] * 300 + ["api_key", ["x"], ""]}}
    )
    assert secrets == []  # 前 256 条全毒化占满扫描界
    assert fed.declared_script_secrets({"permissions": {"secrets": ["api_key"]}}) == [
        "api_key"
    ]
    assert fed.declared_script_network(
        {"permissions": {"network": ["example.com", BIG]}}
    ) == ["example.com"]
    assert fed.declared_script_api_level({"rights": {"min_api_level": 10**30}}) == 10**6
    assert fed.declared_script_api_level({"rights": {"min_api_level": True}}) is None
    assert fed.declared_refresh_policy(None) is None
    assert fed.declared_refresh_policy({"refresh": {"mode": ["hourly"]}}) is None
    assert fed.declared_refresh_policy({"refresh": {"mode": "daily"}}) == {
        "mode": "interval",
        "interval_seconds": 86400,
    }


def test_bridge_poison():
    assert fed.normalize_bridge_response(None) == []
    assert (
        fed.normalize_bridge_response({"content": "hello"}, "false")[0]["content"]
        == "hello"
    )
    assert fed.normalize_bridge_response({"content": "hello"}, -1)[0]["char_count"] == 5
    result = fed.normalize_bridge_response({"content": "a\ud800b"})
    assert "\ud800" not in result[0]["content"]
    assert (
        len(fed.normalize_bridge_response({"entries": [{"content": "x"}] * 5000}))
        == 1000
    )


def test_endpoints_poison_and_alias():
    endpoints = [
        {"url": "https://b", "priority": "2"},
        {"url": "https://a", "priority": 0},
        None,
    ]
    sorted_eps = fed.sort_endpoints_by_priority(endpoints)
    assert [e["url"] for e in sorted_eps] == ["https://a", "https://b"]
    endpoints[1]["url"] = "https://hack"
    assert sorted_eps[0]["url"] == "https://a"
    assert fed.sort_endpoints_by_priority("abc") == []
    assert fed.endpoint_profiles(
        [{"url": ["x"]}, {"url": BIG}, {"url": "https://a", "profile": "static"}]
    ) == {"https://a": "static"}
    merged, profiles = fed.merge_instance_endpoints(
        [{"url": ["x"], "priority": "2"}], [{"url": "https://b", "priority": 1}]
    )
    assert profiles == {"https://b": None}
    assert fed.order_endpoint_urls(
        [{"url": "https://a"}, {"url": "https://b"}],
        {"https://a": "false", "https://b": float("nan")},
    ) == ["https://a", "https://b"]
    assert fed.order_endpoint_urls([{"url": ["x"]}], None) == []


def test_decorate_entries_validation_before_write():
    entries = [{"x": 1}]
    fed.decorate_entries(entries, ["auth"], "false")
    assert entries == [{"x": 1}]
    entries = [{"authority": ["poison"], "_source_type": BIG}]
    fed.decorate_entries(entries, "auth", "ott-rule")
    assert entries[0]["authority"] == "auth"
    assert entries[0]["_source_type"] == "ott-rule"
    assert entries[0]["_authority"] == "auth"

    def bad_gen():
        yield {"x": 1}
        raise RuntimeError("boom")

    import pytest

    with pytest.raises(RuntimeError):
        fed.decorate_entries(bad_gen(), "auth", None)


def test_apply_repo_meta_poison_and_alias():
    entries = [{"source_label": BIG}]
    policy = {"mode": "interval", "interval_seconds": 10**30}
    fed.apply_repo_meta(
        entries,
        {
            "repo_id": ["x"],
            "repo_name": BIG,
            "repo_max_entries": 10**30,
            "refresh_policy": policy,
            "source_label": BIG,
        },
    )
    entry = entries[0]
    assert entry["_repo_id"] == ""
    assert len(entry["_repo_name"]) == 512
    assert entry["_repo_max_entries"] == 10**15
    assert entry["_refresh_policy"]["interval_seconds"] == 366 * 86400
    policy["mode"] = "HACK"
    assert entry["_refresh_policy"]["mode"] == "interval"
    fed.apply_repo_meta(entries, "meta")  # 非 dict 不崩不写


def test_decorate_source_entries_no_partial():
    entries = [{"x": 1}, "bad", {"y": 2}]
    fed.decorate_source_entries(entries, "auth", "label", "default")
    assert entries[0]["source_label"] == "label"
    assert entries[2]["authority"] == "auth"
    entries = [{}]
    fed.decorate_source_entries(entries, ["auth"], ["label"], "default")
    assert entries == [{}]


def test_authorities_poison():
    assert fed.rule_authority(["r"], {"i": 1}) == ""
    assert fed.rule_authority("repo", "rule1") == "rule:repo:rule1"
    assert fed.manifest_source_authorities({"sources": "abc"}) == []
    assert fed.manifest_source_authorities(
        {
            "repo_id": "r",
            "sources": [
                {"type": "ott-rule", "rule_id": ["x"]},
                {"type": "ott-script", "url": ["u"]},
                {"type": "ott-instance", "authority": BIG},
                {"type": "ott-instance", "authority": "auth"},
            ],
        }
    ) == ["script", "auth"]
    taken = fed.taken_down_sources(
        {
            "sources": [
                {
                    "type": "ott-instance",
                    "authority": "a",
                    "label": ["x"],
                    "rights": {"status": "taken-down"},
                }
            ]
        }
    )
    assert taken == [{"label": "a", "authority": "a"}]
    assert fed.authorities_of_repo({"a": None, "b": {"repo_id": "r"}}, "r") == ["b"]
    assert fed.authority_repo_urls({"a": {"repo_url": ["x"]}, "b": None}) == {"a": ""}
    assert fed.repo_id_of_url({"a": {"repo_url": "u", "repo_id": ["r"]}}, "u") == ""
    assert fed.blocked_content_hashes([BIG, "hash"]) == {"hash"}
    assert fed.blocked_content_hashes("hash") == set()


def test_preview_poison_and_alias():
    refs = fed.preview_repository_refs(
        {"sources": [{"type": "repository-ref", "url": ["u"], "tags": "abc"}]}
    )
    assert refs == [{"url": "", "label": "", "tags": []}]
    repos = [{"url": "https://a"}]
    summary = fed.preview_manifest_summary(
        {"name": BIG, "maintainer": {"x": [1]}, "sources": "abc"}, ["u"], repos
    )
    repos.append({"url": "hack"})
    assert summary["url"] == ""
    assert len(summary["name"]) == 512
    assert summary["repositories"] == [{"url": "https://a"}]
    assert fed.preview_manifest_summary(None, "https://a", [])["type"] == "repository"


def test_repo_summary_enabled_only_true():
    assert fed.repo_summary("u", "false", "t", "a", None)["enabled"] is False
    summary = fed.repo_summary(
        "https://a",
        True,
        "verified",
        "2026-01-01",
        {"name": BIG, "sources": ["x", {"type": "ott-instance", "authority": "a"}]},
    )
    assert summary["enabled"] is True
    assert summary["instance_count"] == 1
    assert len(summary["name"]) == 512


def test_slice_poison():
    assert fed.slice_local_segment(["abc"], "e", "r", 1, 2) is None
    assert fed.slice_local_segment("abcdef", "e", "r", "1", 2) is None
    assert fed.slice_local_segment("abcdef", "e", "r", True, 2) is None
    seg = fed.slice_local_segment("abcdef", ["e"], "r", 1, "2")
    assert seg["entry_id"] == "" and seg["content"] == "abcdef"
    seg = fed.slice_local_segment("abcdef", "e", "r", 2, 2, lambda c, p, cap: "x")
    assert seg["content"] == "cd"
    seg = fed.slice_local_segment("abcdef", "e", "r", 2, 2, lambda c, p, cap: 1 / 0)
    assert seg["content"] == "cd"
    seg = fed.slice_local_segment("a\ud800b", "e", "r", 1, 10)
    assert "\ud800" not in seg["content"]
    assert fed.slice_local_segment("ABC", "e", "r", 2, 0)["content"] == "B"


def test_aggregate_blocked_finalize_find():
    ok, failed, entries = fed.aggregate_materialized(
        [("a", "abc"), ("b", None), ("c", [{"x": 1}, "bad"]), "junk", (["d"], [])]
    )
    assert ok == ["c"] and failed == ["a", "b"] and entries == [{"x": 1}]
    assert not fed.is_blocked_detail({"content_hash": "h"}, "h")
    assert fed.is_blocked_detail({"content_hash": "h"}, {"h"})
    assert not fed.is_blocked_detail("bad", {"h"})
    result = fed.finalize_entries(
        [{"entry_id": "1", "content_hash": "h"}, "bad", {"entry_id": ["x"]}], "h"
    )
    assert len(result) == 2
    assert fed.find_entry_by_id(["bad", {"entry_id": "1"}], ["1"]) is None
    assert fed.find_entry_by_id([{"entry_id": "1"}], "1") == {"entry_id": "1"}
    assert fed.instance_cache_suffix("") == "e3b0c44298fc"
    assert fed.instance_cache_suffix(["a"]) == "e3b0c44298fc"
    assert fed.instance_cache_suffix(BIG) == "e3b0c44298fc"


# ---- client / cache_expiry / refresh_policy ----
def test_client_poison():
    assert client_mod.profiles_to_try(["service"]) == ("service", "static")
    assert client_mod.profile_base_urls(["u"], {"m": 1}) == []
    assert client_mod.profile_base_urls("https://a", "https://a") == ["https://a"]
    seg = client_mod.build_static_segment(["e"], "r", "1", "10", ["abc"])
    assert seg["entry_id"] == "" and seg["index"] == 1 and seg["content"] == ""
    seg = client_mod.build_static_segment("e", "r", 0, 0, "abc")
    assert seg["index"] == 1 and seg["start_char"] == 0
    seg = client_mod.build_static_segment("e", "r", 2, 2, "abcdef")
    assert seg["start_char"] == 2 and seg["char_count"] == 6


def test_cache_expiry_poison_fail_safe():
    assert ce.is_cache_expired(0, 10, 5)
    assert not ce.is_cache_expired(0, 5, 5, inclusive="false")
    assert ce.is_cache_expired(0, 5, 5, inclusive=True)
    assert ce.is_cache_expired(float("nan"), 10, 5)
    assert ce.is_cache_expired(0, float("inf"), 5)
    assert ce.is_cache_expired("0", 10, 5)
    assert ce.is_cache_expired(0, 0, 0, inclusive=True)
    assert not ce.is_cache_expired(100, 90, 5)  # 时钟回拨
    assert ce.manifest_expired(None) is False
    assert ce.manifest_expired({"expires_at": ["2020-01-01"]}) is False
    past = {"expires_at": "2020-01-01T00:00:00+00:00"}
    assert ce.manifest_expired(past, "now") is True
    assert ce.manifest_expired(past, datetime(2019, 1, 1)) is False
    assert ce.manifest_expired({"expires_at": BIG}) is False


def test_refresh_policy_direct_write_poison():
    policy = rp.RefreshPolicy("interval", 60)
    policy.mode = ["x"]
    policy.interval_seconds = "false"
    assert policy.next_refresh_at(100.0) == 100.0
    assert policy.mode == "on_demand" and policy.interval_seconds == 0
    policy = rp.RefreshPolicy("interval", 60)
    assert policy.next_refresh_at(float("nan")) is None
    assert policy.next_refresh_at("100") is None
    assert policy.next_refresh_at(1000.0) == 1060.0
    assert rp.RefreshPolicy("static").next_refresh_at(1000.0) is None
    assert rp.source_type_of(None) is None
    assert rp.source_type_of({"_source_type": BIG}) is None
    assert rp.infer_policy(["ott-instance"]).mode == "on_demand"


# ---- snapshot family ----
def test_sanitize_snapshot_poison():
    clean = snap.sanitize_snapshot_entry(
        {
            "title": BIG,
            "content": "正文",
            "entry_id": BIG,
            "tags": [BIG] * 5,
            "x": list(range(5000)),
            "captured_at": float("nan"),
        }
    )
    assert len(clean["title"]) == 512
    assert clean["content"] == "正文"
    assert "entry_id" not in clean
    assert len(clean["x"]) == 1000
    assert "captured_at" not in clean
    assert snap.sanitize_snapshot_entry("bad") is None


def test_snapshot_decorate_alias_and_now_poison():
    entry = {"captured_at": 100.0, "tags": ["a"], "content": "正文"}
    decorated = snap.decorate_snapshot(entry, float("nan"))
    decorated["tags"].append("hack")
    assert entry["tags"] == ["a"]
    assert decorated["freshness"] == "on_demand"
    assert snap.decorate_snapshot(None, 100.0) == {}
    assert snap.snapshot_next_refresh_at("interval", "60", 100.0) == 100.0
    assert snap.snapshot_next_refresh_at("interval", 60, float("nan")) is None
    assert snap.relative_time(10**30).endswith("天前")
    assert len(snap.relative_time(10**30)) < 20


def test_snapshot_visible_sort_unsubscribed_poison():
    assert snap.is_snapshot_visible({"content_hash": "h"}, "h", None) is True
    assert snap.is_snapshot_visible({"content_hash": "h"}, {"h"}, None) is False
    assert snap.is_snapshot_visible(None, set(), None) is False
    assert (
        snap.is_snapshot_visible(
            {"_repo_url": "https://a"}, set(), {"https://a": "false"}
        )
        is False
    )
    assert (
        snap.is_snapshot_visible(
            {"_repo_url": "https://a"}, set(), {"https://a": (True, "verified")}
        )
        is True
    )
    assert snap.sort_snapshots("abc") == []
    ordered = snap.sort_snapshots(
        [
            {"captured_at": 1, "entry_id": "a"},
            "bad",
            {"captured_at": 2, "entry_id": "b"},
        ]
    )
    assert [e["entry_id"] for e in ordered] == ["b", "a"]
    assert (
        snap.unsubscribed_authorities(
            [{"_repo_url": "https://gone", "_authority": ["a"]}], "bad"
        )
        == set()
    )
    assert snap.unsubscribed_authorities(
        [{"_repo_url": "https://gone", "_authority": "a1"}],
        {"https://a": (True, "verified")},
    ) == {"a1"}


def test_materialize_poison():
    assert mat.content_fingerprint(None) == mat.content_fingerprint({})
    fp = mat.content_fingerprint({"title": "t", "content": "正文", "tags": "abc"})
    assert fp == mat.content_fingerprint({"title": "t", "content": "正文", "tags": []})
    assert mat.snapshot_unchanged({}, "bad") is False
    assert mat.next_captured_at({}, None, "fp", float("nan")) == 0.0
    assert (
        mat.next_captured_at(
            {}, {"snap_fingerprint": "fp", "captured_at": 10**30}, "fp", 100.0
        )
        == 100.0
    )
    entry = {"title": "t", "content": "x", "_repo_id": "r"}
    existing = {
        "snap_fingerprint": mat.content_fingerprint(entry),
        "_repo_id": "r",
    }
    assert mat.snapshot_unchanged(entry, existing) is True


def test_schedule_poison():
    assert sched.is_catalog_due("abc", {}, "interval", 60, 60, 1000.0) is True
    assert (
        sched.is_catalog_due(
            [{"captured_at": 0.0}], "bad", "interval", "60", 60, 1000.0
        )
        is True
    )
    assert (
        sched.is_catalog_due(
            [{"captured_at": 1000.0}], {}, "interval", 60, 60, float("nan")
        )
        is True
    )
    assert (
        sched.is_catalog_due([{"captured_at": 1000.0}], {}, "interval", 60, 60, 1030.0)
        is False
    )
    assert sched.dropped_source_authorities(
        {"a": [{"_repo_url": "https://u"}]}, "a", {"https://u"}
    ) == {"a"}
    assert (
        sched.dropped_source_authorities(
            {"a": [{"_repo_url": "https://u"}]}, ["b"], "https://u"
        )
        == set()
    )
    assert sched.dropped_source_authorities("bad", [], set()) == set()


def test_store_path_escape_and_limits():
    assert store.snapshot_file_name("e1") == "e1.json"
    assert store.snapshot_file_name("bridge:abc") == "bridge:abc.json"
    for evil in ("../evil", "/abs", "a/b", "", "..", "a\\b", "a\x00b", BIG):
        name = store.snapshot_file_name(evil)
        assert "/" not in name and "\\" not in name and name.endswith(".json")
    assert store.snapshot_file_name(["x"]).startswith("id-")
    assert store.authority_dir_name("auth") == hashlib.sha256(b"auth").hexdigest()[:12]
    assert store.authority_dir_name(["a"]) == hashlib.sha256(b"").hexdigest()[:12]
    assert store.normalize_prune_limit("5", 10) == 10
    assert store.normalize_prune_limit("false", 10) == 10
    assert store.normalize_prune_limit(-2, 5) == 1
    assert store.normalize_prune_limit(None, 0) == 1
    assert store.normalize_prune_limit(10**30, 5) == 1_000_000


def test_store_payload_alias_and_poison():
    entry = {"entry_id": "e1", "tags": ["a"], "content": "正文"}
    payload = store.build_snapshot_payload(
        entry,
        float("nan"),
        {"mode": ["x"]},
        float("inf"),
        fingerprint=["fp"],
        previous="bad",
    )
    payload["tags"].append("hack")
    assert entry["tags"] == ["a"]
    assert payload["captured_at"] == 0.0
    assert payload["refresh_policy"] == {"mode": "on_demand"}
    assert payload["next_refresh_at"] is None
    assert "snap_fingerprint" not in payload
    payload = store.build_snapshot_payload(
        entry, 1000.0, {"mode": "interval", "interval_seconds": 60}, 1060.0
    )
    assert payload["refresh_policy"] == {"mode": "interval", "interval_seconds": 60}
    assert payload["last_checked_at"] == 1000.0


def test_store_prune_delete_fail_safe():
    entries = [{"entry_id": str(i)} for i in range(3)]
    assert store.select_prune_victims(entries, -1) == []
    assert store.select_prune_victims(entries, "2") == []
    assert store.select_prune_victims(entries, 0) == entries
    assert store.select_stale_prune_victims(entries, "0", 0) == []
    assert store.select_stale_prune_victims(entries, {"0"}, 1) == entries[2:]
    assert store.is_snapshot_due({"mode": "interval"}, 100.0, "1000") is False
    assert store.is_snapshot_due({"mode": "interval"}, 100.0, 1000.0) is True


# ---- hub_client ----
def _subscription(**overrides):
    kwargs = {
        "url": "https://example.com/repo",
        "manifest": {
            "repo_id": "repo",
            "name": "名称",
            "sources": [
                {
                    "type": "ott-instance",
                    "authority": "auth",
                    "endpoints": [{"url": "https://instance.example"}],
                }
            ],
        },
        "trust_decision": None,
        "signature_valid": True,
        "fetch_json": lambda url: {"entries": []},
        "fetch_text": lambda url: "text",
    }
    kwargs.update(overrides)
    return hub.HubSubscription(**kwargs)


def test_hub_subscription_poison_and_alias():
    manifest = {
        "repo_id": ["r"],
        "name": BIG,
        "sources": [
            {
                "type": "ott-instance",
                "authority": "a",
                "default_enabled": "false",
                "endpoints": [{"url": "https://x"}],
            },
            {
                "type": "ott-instance",
                "authority": "b",
                "endpoints": [{"url": "https://y"}],
            },
            "bad",
        ],
    }
    sub = _subscription(manifest=manifest, signature_valid="false")
    assert sub.repo_id == ""
    assert len(sub.name) == 512
    assert sub.signature_valid is False
    assert [c.authority for c in sub.instances()] == ["b"]
    manifest["sources"][1]["authority"] = "HACK"
    assert [c.authority for c in sub.instances()] == ["b"]
    sources = sub.sources()
    sources[1]["authority"] = "HACK2"
    assert [c.authority for c in sub.instances()] == ["b"]
    sub.manifest = "bad"
    assert sub.repo_id == "" and sub.sources() == [] and sub.instances() == []


def test_instance_client_poison_no_dispatch():
    calls = []

    def fetch_json(url):
        calls.append(url)
        return {"entry_id": "e1", "content": "hi"}

    client = hub.InstanceClient(
        "auth", [{"url": "https://x"}], fetch_json, lambda url: "text"
    )
    assert client.get_entry(["id"]) is None
    assert client.get_segment("e", "r", "1") is None
    assert client.get_segment("e", "r", True) is None
    assert client.get_segment("e", "r", 0) is None
    assert calls == []
    detail = client.get_entry("../evil?x=1")
    assert detail is not None
    assert calls == ["https://x/ott/v1/entries/..%2Fevil%3Fx%3D1"]


def test_instance_client_alias_and_direct_write():
    endpoints = [{"url": "https://x", "priority": 1}]
    client = hub.InstanceClient(
        "auth", endpoints, lambda url: {"entries": []}, lambda url: ""
    )
    endpoints[0]["url"] = "https://hack"
    assert client._ordered_urls() == ["https://x"]
    client._endpoints = "bad"
    assert client.list_entries() is None
    client2 = hub.InstanceClient(
        ["auth"], [{"url": "https://x"}], lambda url: {"entries": []}, lambda url: ""
    )
    assert client2.list_entries() is None


def test_instance_fetch_return_shapes():
    for payload in ("str", ["x"], 5, {"entries": "abc"}):
        client = hub.InstanceClient(
            "auth",
            [{"url": "https://x", "profile": "service"}],
            lambda url, p=payload: p,
            lambda url: "",
        )
        assert client.list_entries() is None
    calls = []

    def paged(url):
        calls.append(url)
        if len(calls) >= 25:
            return {"entries": [], "pages": 1}
        return {"entries": [{"entry_id": "e1"}], "pages": 10**30}

    client = hub.InstanceClient(
        "auth", [{"url": "https://x", "profile": "service"}], paged, lambda url: ""
    )
    entries = client.list_entries()
    assert entries is not None and len(calls) <= 20


def test_subscribe_validation_before_dispatch():
    calls = []

    def fetch_json(url):
        calls.append(url)
        return {"repo_id": "r", "sources": []}

    assert hub.subscribe(None, fetch_json=fetch_json) is None
    assert hub.subscribe(["u"], fetch_json=fetch_json) is None
    assert hub.subscribe("", fetch_json=fetch_json) is None
    assert hub.subscribe("https://x", fetch_json="not-callable") is None
    assert calls == []
    assert hub.subscribe("https://x", fetch_json=lambda url: ["x"]) is None
    assert hub.default_fetch_json("false") is not None
    assert hub.default_fetch_text(10**30) is not None


def test_math_poison_not_resident():
    assert not math.isnan(
        store.build_snapshot_payload({}, float("nan"), {}, None)["captured_at"]
    )
