"""ADR-592: hub_client.py 剩余单点盲区目标测试收口。

生产代码零改动；只锁 hub_client.py 的剩余分支。
缺口来源：ADR-591 轮全量覆盖报告（hub_client.py 70%，60 缺失 /
7 未走完弧）。分组：A default_fetch_json、B default_fetch_text、
C name 属性、D sources()/instances() 跳过分支、E list_sources、
F get_entry 抓取异常、G _list_service_entries 分页与非法 entries、
H _list_static_entries 非法 entries、I _list_service_sources、
J _list_static_sources、K _get_service_entry、L _get_service_segment、
M _get_static_segment 空内容、N _load_raw_manifest 抓取异常。
"""

from __future__ import annotations

import json
import urllib.error

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from src.backend.ott_sdk.hub_client import (
    HubSubscription,
    InstanceClient,
    default_fetch_json,
    default_fetch_text,
    subscribe,
)
from src.backend.ott_sdk.trust import TrustDecision


def _canonical(manifest: dict) -> bytes:
    stripped = {k: v for k, v in manifest.items() if k != "trust"}
    return json.dumps(
        stripped, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")


def _signed_manifest(tmp_path, sources, requires=None):
    key = Ed25519PrivateKey.generate()
    pubkey = key.public_key().public_bytes_raw().hex()
    manifest = {
        "protocol": "ott-repo",
        "version": "1.1",
        "type": "repository",
        "repo_id": "test.hub",
        "name": "Test Hub",
        "mirrors": [{"url": "https://example.com/ott-repo.json", "priority": 1}],
        "sources": sources,
        "trust": {"pubkey": pubkey, "signature": ""},
    }
    if requires is not None:
        manifest["requires"] = requires
    signature = key.sign(_canonical(manifest)).hex()
    manifest["trust"]["signature"] = signature
    path = tmp_path / "ott-repo.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    return f"file://{path}", pubkey


def _instance_source():
    return {
        "type": "ott-instance",
        "authority": "demo",
        "label": "Demo",
        "endpoints": [
            {"url": "https://demo.example", "profile": "static", "priority": 1}
        ],
        "default_enabled": True,
    }


class _FakeResponse:
    """urlopen 替身：只提供 read() 与上下文协议，不碰真实网络。"""

    def __init__(self, raw: bytes) -> None:
        self._raw = raw

    def read(self) -> bytes:
        return self._raw

    def __enter__(self) -> "_FakeResponse":
        return self

    def __exit__(self, *exc: object) -> bool:
        return False


def _patch_urlopen(monkeypatch, raw_or_exc):
    def fake_urlopen(url, timeout=10):
        if isinstance(raw_or_exc, Exception):
            raise raw_or_exc
        return _FakeResponse(raw_or_exc)

    monkeypatch.setattr(
        "src.backend.ott_sdk.hub_client.urlopen_with_redirect_policy",
        fake_urlopen,
    )


def _subscription(sources):
    return HubSubscription(
        url="https://example.com/ott-repo.json",
        manifest={"repo_id": "test.hub", "name": "Test Hub", "sources": sources},
        trust_decision=TrustDecision(
            verdict="unverified",
            next_state="unverified",
            next_pinned_pubkey="",
            changed=False,
        ),
        signature_valid=False,
        fetch_json=lambda url: None,
        fetch_text=lambda url: None,
    )


def _service_client(fetch_json, fetch_text=lambda url: None):
    return InstanceClient(
        "demo",
        [{"url": "https://demo.example", "profile": "service", "priority": 1}],
        fetch_json,
        fetch_text,
    )


def _static_client(fetch_json, fetch_text=lambda url: None):
    return InstanceClient(
        "demo",
        [{"url": "https://demo.example", "profile": "static", "priority": 1}],
        fetch_json,
        fetch_text,
    )


def _unprofiled_client(fetch_json, fetch_text=lambda url: None):
    return InstanceClient(
        "demo",
        [{"url": "https://demo.example", "profile": None, "priority": 1}],
        fetch_json,
        fetch_text,
    )


# ---- A. default_fetch_json ----


def test_adr592_a1_fetch_json_success(monkeypatch):
    _patch_urlopen(monkeypatch, b'{"a": 1}')
    assert default_fetch_json()("https://example.com/x.json") == {"a": 1}


def test_adr592_a2_fetch_json_oserror(monkeypatch):
    _patch_urlopen(monkeypatch, OSError("down"))
    assert default_fetch_json()("https://example.com/x.json") is None


def test_adr592_a3_fetch_json_urlerror(monkeypatch):
    _patch_urlopen(monkeypatch, urllib.error.URLError("boom"))
    assert default_fetch_json()("https://example.com/x.json") is None


def test_adr592_a4_fetch_json_value_error(monkeypatch):
    _patch_urlopen(monkeypatch, ValueError("bad url"))
    assert default_fetch_json()("https://example.com/x.json") is None


def test_adr592_a5_fetch_json_over_limit(monkeypatch):
    _patch_urlopen(monkeypatch, b'{"a": 1}')
    assert default_fetch_json(max_content_bytes=4)("https://example.com/x.json") is None
    # 限额内仍可取：限额判断两侧（限额内 / 超限）都要走到。
    assert default_fetch_json(max_content_bytes=100)("https://example.com/x.json") == {
        "a": 1
    }


def test_adr592_a6_fetch_json_bad_json(monkeypatch):
    _patch_urlopen(monkeypatch, b"not json")
    assert default_fetch_json()("https://example.com/x.json") is None


def test_adr592_a7_fetch_json_non_dict(monkeypatch):
    _patch_urlopen(monkeypatch, b"[1, 2]")
    assert default_fetch_json()("https://example.com/x.json") is None


def test_adr592_a8_fetch_json_non_utf8(monkeypatch):
    _patch_urlopen(monkeypatch, b"\xff\xfe")
    assert default_fetch_json()("https://example.com/x.json") is None


# ---- B. default_fetch_text ----


def test_adr592_b1_fetch_text_success(monkeypatch):
    _patch_urlopen(monkeypatch, "hello".encode("utf-8"))
    assert default_fetch_text()("https://example.com/x.txt") == "hello"


def test_adr592_b2_fetch_text_oserror(monkeypatch):
    _patch_urlopen(monkeypatch, OSError("down"))
    assert default_fetch_text()("https://example.com/x.txt") is None


def test_adr592_b3_fetch_text_over_limit(monkeypatch):
    _patch_urlopen(monkeypatch, b"hello world")
    assert default_fetch_text(max_content_bytes=5)("https://example.com/x.txt") is None


def test_adr592_b4_fetch_text_non_utf8(monkeypatch):
    _patch_urlopen(monkeypatch, b"\xff\xfe")
    assert default_fetch_text()("https://example.com/x.txt") is None


# ---- C. name 属性 ----


def test_adr592_c1_subscription_name(tmp_path):
    url, _ = _signed_manifest(tmp_path, [_instance_source()])
    sub = subscribe(url)
    assert sub is not None
    assert sub.name == "Test Hub"


# ---- D. sources() / instances() 跳过分支 ----


def test_adr592_d0_sources_non_list_is_empty():
    sub = _subscription({"not": "a list"})
    assert sub.sources() == []
    assert sub.instances() == []


def test_adr592_d1_instances_skips_non_instance_source():
    sub = _subscription(
        [
            {
                "type": "ott-script",
                "authority": "x",
                "endpoints": [{"url": "https://x"}],
            },
            _instance_source(),
        ]
    )
    assert [c.authority for c in sub.instances()] == ["demo"]


def test_adr592_d2_instances_skips_disabled_source():
    source = _instance_source()
    source["default_enabled"] = False
    sub = _subscription([source])
    assert sub.instances() == []


def test_adr592_d3_instances_skips_empty_authority():
    source = _instance_source()
    source["authority"] = ""
    sub = _subscription([source])
    assert sub.instances() == []


def test_adr592_d4_instances_skips_empty_endpoints():
    source = _instance_source()
    source["endpoints"] = []
    sub = _subscription([source])
    assert sub.instances() == []


# ---- E. list_sources ----


def test_adr592_e1_list_sources_service_success():
    def fetch_json(url: str):
        if url.endswith("/ott/v1/sources"):
            return {"sources": [{"source_key": "s1", "label": "S1"}, "junk"]}
        return None

    assert _service_client(fetch_json).list_sources() == [
        {
            "id": 0,
            "source_key": "s1",
            "label": "S1",
            "description": "",
            "char_count": 0,
            "charCount": 0,
            "category": "",
            "entry_count": 0,
            "tags": [],
            "rights_summary": "",
            "updated_at": "",
        }
    ]


def test_adr592_e2_list_sources_service_none_falls_back_to_static():
    def fetch_json(url: str):
        if url.endswith("/sources.json"):
            return {"sources": [{"source_key": "s2"}]}
        return None

    assert [s["source_key"] for s in _unprofiled_client(fetch_json).list_sources()] == [
        "s2"
    ]


def test_adr592_e3_list_sources_all_fail_is_none():
    assert _unprofiled_client(lambda url: None).list_sources() is None


def test_adr592_e4_list_sources_fetcher_exception_falls_back_to_static():
    def fetch_json(url: str):
        if "/ott/v1/sources" in url:
            raise RuntimeError("network down")
        if url.endswith("/sources.json"):
            return {"sources": [{"source_key": "s3"}]}
        return None

    assert [s["source_key"] for s in _unprofiled_client(fetch_json).list_sources()] == [
        "s3"
    ]


def test_adr592_e5_list_sources_service_non_list_falls_back_to_static():
    def fetch_json(url: str):
        if "/ott/v1/sources" in url:
            return {"sources": "nope"}
        if url.endswith("/sources.json"):
            return {"sources": [{"source_key": "s4"}]}
        return None

    assert [s["source_key"] for s in _unprofiled_client(fetch_json).list_sources()] == [
        "s4"
    ]


def test_adr592_e6_list_sources_static_non_list_is_none():
    def fetch_json(url: str):
        if url.endswith("/sources.json"):
            return {"sources": "nope"}
        return None

    assert _static_client(fetch_json).list_sources() is None


# ---- F. get_entry 抓取异常 ----


def test_adr592_f1_get_entry_fetcher_exception_is_none():
    def boom(url: str):
        raise RuntimeError("network down")

    assert _service_client(boom).get_entry("e1") is None


# ---- G. _list_service_entries ----


def test_adr592_g1_service_entries_non_list_is_none():
    assert _service_client(lambda url: {"entries": "nope"}).list_entries() is None


def test_adr592_g2_service_entries_single_page():
    def fetch_json(url: str):
        return {"entries": [{"entry_id": "e1", "title": "T1"}], "pages": 1}

    entries = _service_client(fetch_json).list_entries()
    assert entries is not None
    assert [e["entry_id"] for e in entries] == ["e1"]


def test_adr592_g3_service_entries_multi_page():
    def fetch_json(url: str):
        if "page=1" in url:
            return {"entries": [{"entry_id": "e1"}], "pages": 2}
        if "page=2" in url:
            return {"entries": [{"entry_id": "e2"}], "pages": 2}
        return None

    entries = _service_client(fetch_json).list_entries()
    assert entries is not None
    assert [e["entry_id"] for e in entries] == ["e1", "e2"]


def test_adr592_g4_service_entries_empty_page_breaks():
    def fetch_json(url: str):
        return {"entries": [], "pages": 3}

    assert _service_client(fetch_json).list_entries() == []


def test_adr592_g5_service_entries_max_pages_exits_by_condition():
    def fetch_json(url: str):
        page = int(url.split("page=")[1].split("&")[0])
        return {"entries": [{"entry_id": f"e{page}"}], "pages": 25}

    entries = _service_client(fetch_json).list_entries()
    assert entries is not None
    assert [e["entry_id"] for e in entries] == [f"e{p}" for p in range(1, 21)]


# ---- H. _list_static_entries ----


def test_adr592_h1_static_entries_non_list_is_none():
    assert _static_client(lambda url: {"entries": "nope"}).list_entries() is None


def test_adr592_h2_static_entries_fetch_none_is_none():
    assert _static_client(lambda url: None).list_entries() is None


# ---- I. _list_service_sources ----


def test_adr592_i1_service_sources_fetch_none_is_none():
    assert _service_client(lambda url: None).list_sources() is None


def test_adr592_i2_service_sources_non_list_is_none():
    assert _service_client(lambda url: {"sources": "nope"}).list_sources() is None


def test_adr592_i3_service_sources_mixed_entries():
    def fetch_json(url: str):
        return {
            "sources": [{"source_key": "a"}, "junk", {"source_key": "b"}],
        }

    sources = _service_client(fetch_json).list_sources()
    assert sources is not None
    assert [s["source_key"] for s in sources] == ["a", "b"]


# ---- J. _list_static_sources ----


def test_adr592_j1_static_sources_fetch_none_is_none():
    assert _static_client(lambda url: None).list_sources() is None


def test_adr592_j2_static_sources_non_list_is_none():
    assert _static_client(lambda url: {"sources": "nope"}).list_sources() is None


def test_adr592_j3_static_sources_success():
    def fetch_json(url: str):
        return {"sources": [{"source_key": "s9", "label": "S9"}]}

    sources = _static_client(fetch_json).list_sources()
    assert sources is not None
    assert [s["source_key"] for s in sources] == ["s9"]


# ---- K. _get_service_entry ----


def test_adr592_k1_service_entry():
    def fetch_json(url: str):
        if url.endswith("/ott/v1/entries/e1"):
            return {"entry_id": "e1", "title": "T1"}
        return None

    assert _service_client(fetch_json).get_entry("e1") == {
        "entry_id": "e1",
        "title": "T1",
    }


# ---- L. _get_service_segment ----


def test_adr592_l1_service_segment():
    def fetch_json(url: str):
        if "/ott/v1/entries/e1/revisions/v1/segments/1" in url:
            return {"content": "seg"}
        return None

    # ADR-706：service 分段归一后返回固定形状（身份/index 回请求值）。
    assert _service_client(fetch_json).get_segment("e1", "v1", 1) == {
        "entry_id": "e1",
        "revision_id": "v1",
        "index": 1,
        "start_char": 0,
        "end_char": 3,
        "char_count": 3,
        "content_hash": "",
        "content": "seg",
    }


# ---- M. _get_static_segment ----


def test_adr592_m1_static_segment_missing_content_is_none():
    assert (
        _static_client(lambda url: None, lambda url: None).get_segment("e1", "v1", 1)
        is None
    )


# ---- N. _load_raw_manifest ----


def test_adr592_n1_subscribe_fetch_exception_is_none():
    def boom(url: str):
        raise RuntimeError("network down")

    assert subscribe("https://example.com/ott-repo.json", fetch_json=boom) is None
