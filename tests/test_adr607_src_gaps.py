"""OttClient 剩余单点盲区目标测试（ADR-607）。

缺口来源：ADR-606 轮全量覆盖报告，ott_client.py 85%（122 句 / 10 缺失 /
17 未走完弧）。list_entries 已全覆盖；缺口集中在 list_sources /
get_entry / get_segment 的多 base 兜底弧、Service 分页上限与非法响应、
三处静态/服务列表的 None 与非列表返回、静态分段无内容返回。

夹具：fetch_json / fetch_text 均为按 URL 路由的纯函数替身，无真实网络、
无写盘、无平台分支；双 base 用 mirror_url 造出。
"""

from __future__ import annotations

from src.backend.integration import ott_client as ott_client_module
from src.backend.integration.ott_client import OttClient

PRIMARY = "https://example.com"
MIRROR = "https://mirror.example.com"


def _make_client(
    fetch_json,
    fetch_text=None,
    authority: str = "auth",
    endpoint_profile: str | None = None,
    mirror_url: str = "",
) -> OttClient:
    return OttClient(
        primary_url=PRIMARY,
        mirror_url=mirror_url,
        authority=authority,
        fetch_json=fetch_json,
        fetch_text=fetch_text or (lambda *args: None),
        max_content_bytes=1_048_576,
        endpoint_profile=endpoint_profile,
    )


# A 组：list_sources 多 base 兜底弧（74->78、78->73、80->73、82）。


def test_a1_static_profile_list_sources_skips_service() -> None:
    """static-only 时 list_sources 只走 Static Profile（74->78）。"""
    urls = []

    def fetch_json(cache_key, url, mirror_url, max_bytes):
        urls.append(url)
        if url.endswith("/sources.json"):
            return {"sources": [{"source_key": "s1", "label": "S1"}]}
        return None

    client = _make_client(fetch_json, endpoint_profile="static")
    sources = client.list_sources()
    assert sources is not None
    assert [s["source_key"] for s in sources] == ["s1"]
    assert urls == ["https://example.com/sources.json"]
    assert not any("/ott/v1/sources" in u for u in urls)


def test_a2_service_profile_list_sources_tries_next_base() -> None:
    """service-only 且首 base 无结果时走到下一 base（78->73）。"""
    urls = []

    def fetch_json(cache_key, url, mirror_url, max_bytes):
        urls.append(url)
        if url.startswith(MIRROR):
            return {"sources": [{"source_key": "m1"}]}
        return None

    client = _make_client(fetch_json, endpoint_profile="service", mirror_url=MIRROR)
    sources = client.list_sources()
    assert sources is not None
    assert [s["source_key"] for s in sources] == ["m1"]
    assert urls == [
        "https://example.com/ott/v1/sources",
        "https://mirror.example.com/ott/v1/sources",
    ]


def test_a3_static_none_on_primary_falls_through_to_mirror() -> None:
    """首 base service 与 static 均无结果时走到下一 base（80->73）。"""
    urls = []

    def fetch_json(cache_key, url, mirror_url, max_bytes):
        urls.append(url)
        if url.startswith(MIRROR) and url.endswith("/sources.json"):
            return {"sources": [{"source_key": "m2"}]}
        return None

    client = _make_client(fetch_json, mirror_url=MIRROR)
    sources = client.list_sources()
    assert sources is not None
    assert [s["source_key"] for s in sources] == ["m2"]
    assert urls == [
        "https://example.com/ott/v1/sources",
        "https://example.com/sources.json",
        "https://mirror.example.com/ott/v1/sources",
        "https://mirror.example.com/sources.json",
    ]


def test_a4_list_sources_all_bases_fail_returns_none() -> None:
    """全部 base 的 service 与 static 均无结果 → 返回 None（82）。"""
    calls = {"n": 0}

    def fetch_json(cache_key, url, mirror_url, max_bytes):
        calls["n"] += 1
        return None

    client = _make_client(fetch_json, mirror_url=MIRROR)
    assert client.list_sources() is None
    assert calls["n"] == 4  # 2 base ×（service + static）


# B 组：get_entry 多 base 兜底弧（90->85、92->85、94）。


def test_b1_service_profile_get_entry_tries_next_base() -> None:
    """service-only 且首 base 无结果时走到下一 base（90->85）。"""
    urls = []

    def fetch_json(cache_key, url, mirror_url, max_bytes):
        urls.append(url)
        if url.startswith(MIRROR):
            return {"entry_id": "e9", "title": "M"}
        return None

    client = _make_client(fetch_json, endpoint_profile="service", mirror_url=MIRROR)
    entry = client.get_entry("e9")
    assert entry is not None and entry["entry_id"] == "e9"
    assert urls == [
        "https://example.com/ott/v1/entries/e9",
        "https://mirror.example.com/ott/v1/entries/e9",
    ]


def test_b2_static_entry_none_on_primary_falls_through_to_mirror() -> None:
    """首 base service 与 static 均无结果时走到下一 base（92->85）。"""
    urls = []

    def fetch_json(cache_key, url, mirror_url, max_bytes):
        urls.append(url)
        if url.startswith(MIRROR) and url.endswith("/entries/e9.json"):
            return {"entry_id": "e9"}
        return None

    client = _make_client(fetch_json, mirror_url=MIRROR)
    entry = client.get_entry("e9")
    assert entry is not None and entry["entry_id"] == "e9"
    assert urls == [
        "https://example.com/ott/v1/entries/e9",
        "https://example.com/entries/e9.json",
        "https://mirror.example.com/ott/v1/entries/e9",
        "https://mirror.example.com/entries/e9.json",
    ]


def test_b3_get_entry_all_bases_fail_returns_none() -> None:
    """全部 base 均无结果 → 返回 None（94）。"""
    calls = {"n": 0}

    def fetch_json(cache_key, url, mirror_url, max_bytes):
        calls["n"] += 1
        return None

    client = _make_client(fetch_json, mirror_url=MIRROR)
    assert client.get_entry("e9") is None
    assert calls["n"] == 4  # 2 base ×（service + static）


# C 组：get_segment 多 base 兜底弧（110->103、118->103、120）。


def test_c1_service_profile_get_segment_tries_next_base() -> None:
    """service-only 且首 base 无结果时走到下一 base（110->103）。"""
    urls = []

    def fetch_json(cache_key, url, mirror_url, max_bytes):
        urls.append(url)
        if url.startswith(MIRROR):
            return {"entry_id": "e9", "content": "seg"}
        return None

    client = _make_client(fetch_json, endpoint_profile="service", mirror_url=MIRROR)
    seg = client.get_segment("e9", "r1", 3)
    assert seg is not None and seg["content"] == "seg"
    assert urls == [
        "https://example.com/ott/v1/entries/e9/revisions/r1/segments/3",
        "https://mirror.example.com/ott/v1/entries/e9/revisions/r1/segments/3",
    ]


def test_c2_static_segment_none_on_primary_falls_through_to_mirror() -> None:
    """首 base service 与 static 均无结果时走到下一 base（118->103）。"""
    text_urls = []

    def fetch_text(cache_key, url, mirror_url, max_bytes):
        text_urls.append(url)
        if url.startswith(MIRROR):
            return "mirror-seg"
        return None

    client = _make_client(lambda *args: None, fetch_text=fetch_text, mirror_url=MIRROR)
    seg = client.get_segment("e9", "r1", 2)
    assert seg is not None and seg["content"] == "mirror-seg"
    assert text_urls == [
        "https://example.com/segments/r1/2.txt",
        "https://mirror.example.com/segments/r1/2.txt",
    ]


def test_c3_get_segment_all_bases_fail_returns_none() -> None:
    """全部 base 均无结果 → 返回 None（120）。"""
    json_calls = {"n": 0}
    text_calls = {"n": 0}

    def fetch_json(cache_key, url, mirror_url, max_bytes):
        json_calls["n"] += 1
        return None

    def fetch_text(cache_key, url, mirror_url, max_bytes):
        text_calls["n"] += 1
        return None

    client = _make_client(fetch_json, fetch_text=fetch_text, mirror_url=MIRROR)
    assert client.get_segment("e9", "r1", 1) is None
    assert json_calls["n"] == 2  # 每 base 一次 service 分段
    assert text_calls["n"] == 2  # 每 base 一次 static 分段


# D 组：Service 分页循环（130->159、146-149，及未走完弧 `not raw`、首
# 页中断）。


def test_d1_pagination_stops_at_max_pages() -> None:
    """页数始终未尽时 20 页即停，不无限循环（130->159）。"""
    calls = {"n": 0}

    def fetch_json(cache_key, url, mirror_url, max_bytes):
        calls["n"] += 1
        return {"entries": [{"entry_id": f"e{calls['n']}"}], "pages": 99}

    client = _make_client(fetch_json)
    entries = client.list_entries()
    assert entries is not None
    assert [e["entry_id"] for e in entries] == [f"e{i}" for i in range(1, 21)]
    assert calls["n"] == 20


def test_d2_pagination_non_list_entries_returns_none(monkeypatch) -> None:
    """某页 entries 非列表 → 告警并返回 None（146-149）。"""
    warnings = []
    monkeypatch.setattr(ott_client_module, "log_warning", warnings.append)

    def fetch_json(cache_key, url, mirror_url, max_bytes):
        if "/ott/v1/entries?" in url:
            return {"entries": "not-a-list", "pages": 1}
        return None

    client = _make_client(fetch_json)
    assert client.list_entries() is None
    assert len(warnings) == 1
    assert "分页响应非法" in warnings[0]


def test_d3_pagination_empty_page_breaks_loop() -> None:
    """某页 entries 为空 → 按 `not raw` 提前结束分页，不再取下一页。"""
    calls = {"n": 0}

    def fetch_json(cache_key, url, mirror_url, max_bytes):
        calls["n"] += 1
        if calls["n"] == 1:
            return {"entries": [{"entry_id": "e1"}], "pages": 5}
        if calls["n"] == 2:
            return {"entries": [], "pages": 5}
        return None

    client = _make_client(fetch_json)
    entries = client.list_entries()
    assert entries is not None
    assert [e["entry_id"] for e in entries] == ["e1"]
    assert calls["n"] == 2


def test_d4_pagination_first_page_failure_returns_none(monkeypatch) -> None:
    """首页面请求失败 → 告警并返回 None（138-143 的首页面弧）。"""
    warnings = []
    monkeypatch.setattr(ott_client_module, "log_warning", warnings.append)

    def fetch_json(cache_key, url, mirror_url, max_bytes):
        return None

    client = _make_client(fetch_json)
    assert client.list_entries() is None
    assert len(warnings) == 1
    assert "分页中断" in warnings[0]


# E 组：静态条目列表非法响应（172）与成功返回（69、173）。


def test_e1_static_entries_non_list_returns_none() -> None:
    """static entries 非列表 → 返回 None（172）。"""
    urls = []

    def fetch_json(cache_key, url, mirror_url, max_bytes):
        urls.append(url)
        if "/ott/v1/entries?" in url:
            return None  # service 首页面失败，落到 static
        if url.endswith("/entries.json"):
            return {"entries": 42}
        return None

    client = _make_client(fetch_json)
    assert client.list_entries() is None
    assert urls == [
        "https://example.com/ott/v1/entries?page=1&limit=200",
        "https://example.com/entries.json",
    ]


def test_e2_static_entries_success_returns_list() -> None:
    """service 失败后 static 条目成功 → 返回 static 列表（69、173）。"""
    urls = []

    def fetch_json(cache_key, url, mirror_url, max_bytes):
        urls.append(url)
        if "/ott/v1/entries?" in url:
            return None  # service 首页面失败，落到 static
        if url.endswith("/entries.json"):
            return {"entries": [{"entry_id": "s1", "title": "S1"}]}
        return None

    client = _make_client(fetch_json)
    entries = client.list_entries()
    assert entries is not None
    assert [e["entry_id"] for e in entries] == ["s1"]
    assert urls == [
        "https://example.com/ott/v1/entries?page=1&limit=200",
        "https://example.com/entries.json",
    ]


# F 组：服务源列表非法响应（188）。


def test_f1_service_sources_non_list_returns_none() -> None:
    """service sources 非列表 → 返回 None（188）。"""
    urls = []

    def fetch_json(cache_key, url, mirror_url, max_bytes):
        urls.append(url)
        if url.endswith("/ott/v1/sources"):
            return {"sources": {"a": 1}}
        return None

    client = _make_client(fetch_json)
    assert client.list_sources() is None
    assert urls == [
        "https://example.com/ott/v1/sources",
        "https://example.com/sources.json",
    ]


# G 组：静态源列表的 None 与非列表返回（199、202）。


def test_g1_static_sources_none_returns_none() -> None:
    """static sources 请求失败 → 返回 None（199）。"""
    urls = []

    def fetch_json(cache_key, url, mirror_url, max_bytes):
        urls.append(url)
        return None

    client = _make_client(fetch_json)
    assert client.list_sources() is None
    assert urls == [
        "https://example.com/ott/v1/sources",
        "https://example.com/sources.json",
    ]


def test_g2_static_sources_non_list_returns_none() -> None:
    """static sources 非列表 → 返回 None（202）。"""
    urls = []

    def fetch_json(cache_key, url, mirror_url, max_bytes):
        urls.append(url)
        if url.endswith("/ott/v1/sources"):
            return None
        if url.endswith("/sources.json"):
            return {"sources": "bad"}
        return None

    client = _make_client(fetch_json)
    assert client.list_sources() is None
    assert urls == [
        "https://example.com/ott/v1/sources",
        "https://example.com/sources.json",
    ]


# H 组：静态分段无内容返回（249）。


def test_h1_static_segment_no_content_returns_none() -> None:
    """static 分段文本为 None → 返回 None（249）。"""
    text_calls = []

    def fetch_text(cache_key, url, mirror_url, max_bytes):
        text_calls.append(cache_key)
        return None

    client = _make_client(
        lambda *args: None, fetch_text=fetch_text, endpoint_profile="static"
    )
    assert client.get_segment("e9", "r1", 0) is None
    assert text_calls == ["ott/static/segments/e9/r1/0"]
