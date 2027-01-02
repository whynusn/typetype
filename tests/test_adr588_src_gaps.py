"""ADR-588：ott_federation_provider.py 剩余单点盲区目标测试收口。

全量 ``coverage --branch --source=src``（ADR-587 轮）显示
``src/backend/integration/ott_federation_provider.py`` 79%
（466 句 / 84 缺失 / 24 未走完弧），为全仓缺失最多的模块。
本文件逐项收口（生产代码一字未动），分组与缺失行对应关系：

- A ``_InstanceClient`` 四路 failover（127-128、183-188、192-193、
  196-210、217-222、226-227、236-255）：异常 / None / 成功三态与
  失败计数、健康排序；``_make_fetch_text`` 闭包转发（149）。
- B ``_SourceClientBase.get_segment`` 条目缺失（289）：解释器产出
  None 时 ``get_entry`` 与 ``get_segment`` 均返 None。
- C ``_ScriptClient`` 沙箱执行异常（389-391）。
- D provider 构造 executor 非空弧（516->522）与
  ``last_list_ok`` / ``last_list_failed`` 属性（541、546）；
  ``refresh_source`` 记账正反两路。
- E ``_build_clients`` 分支：manifest 拉取失败跳过（588）、
  taken-down 空 key（654->656）、重复 rule 触发未知类型弧
  （686->692、692->603）、``close()``（710-712）。
- F ``_build_instance_client``：无 authority / 无端点（763）、
  同 authority 端点合并（766-775）、类型冲突（766-767）。
- G ``_taken_down_key`` 五类推导（813-823，含 instance / rule /
  script / bridge / 未知类型）。
- H ``_build_rule_client``（835、840）、``_build_script_client``
  （858、863）、``_build_bridge_client``（887、892）直接调用。
- I ``materialize`` 客户端抛错（947-949）。
- J ``authority_repo_urls``（1026-1027）。
- K provider ``get_entry`` 详情缺失（1053）、``get_segment``
  分段缺失（1071）与屏蔽命中（1074）。
- L ``preview_manifest`` 空地址（1090）与拉取抛错（1094-1096）。
- M ``list_repos`` 空 url 跳过（1115）。

变异探针见 ``hidden_files/probe_adr588_src_gaps.py``。
"""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock

import httpx

from src.backend.config import app_paths
from src.backend.config.runtime_config import (
    OttConfig,
    RuntimeConfig,
    SourceRepoEntry,
    SourceReposConfig,
)
from src.backend.integration.ott_federation_provider import (
    OttFederationProvider,
    _InstanceClient,
    _RuleClient,
    _ScriptClient,
)
from src.backend.integration.ott_normalization import (
    _bridge_authority,
    _script_authority,
)
from src.backend.integration.ott_repo_manifest import RepoManifestCache

URL_A = "https://a.example.com/"
URL_B = "https://b.example.com/"
REPO_URL = "https://x.example.org/ott-repo.json"


# ---------------------------------------------------------------------------
# 桩
# ---------------------------------------------------------------------------


def _mock_http(manifest: dict):
    client = MagicMock(spec=httpx.Client)
    text = json.dumps(manifest)
    response = MagicMock(spec=httpx.Response)
    response.status_code = 200
    response.text = text
    response.headers = {"content-length": str(len(text))}
    response.raise_for_status = MagicMock()
    response.json.return_value = manifest
    response.content = json.dumps(manifest).encode("utf-8")  # ADR-661: 生产改读 content
    client.get.return_value = response
    return client


def _manifest(sources: list[dict], repo_id: str = "gap-test") -> dict:
    return {
        "protocol": "ott-repo",
        "version": "1.0",
        "type": "repository",
        "repo_id": repo_id,
        "name": "Gap Test",
        "mirrors": [{"url": REPO_URL, "priority": 1}],
        "sources": sources,
    }


def _instance_source(authority: str, *urls: str) -> dict:
    return {
        "type": "ott-instance",
        "authority": authority,
        "label": authority,
        "endpoints": [
            {"url": url, "profile": "static", "priority": i + 1}
            for i, url in enumerate(urls)
        ],
    }


def _federation(
    tmp_path: Path,
    manifest: dict,
    monkeypatch,
    *,
    repos: list[SourceRepoEntry] | None = None,
    blocked: list[str] | None = None,
    executor=None,
) -> OttFederationProvider:
    """真实 RepoManifestCache + mock HTTP 的 provider（注册表缓存目录
    隔离到 tmp_path，不写真实用户数据目录）。"""
    config = MagicMock(spec=RuntimeConfig)
    config.ott = OttConfig(cache_ttl_seconds=3600, max_content_bytes=1_048_576)
    config.source_repos = SourceReposConfig(
        repos=repos
        if repos is not None
        else [SourceRepoEntry(url=REPO_URL, enabled=True)]
    )
    if blocked is not None:
        config.blocked_content_hashes = blocked
    cache_dir = tmp_path / "repo_manifest"
    cache_dir.mkdir(parents=True, exist_ok=True)
    manifest_cache = RepoManifestCache(
        cache_dir=cache_dir,
        http_client=_mock_http(manifest),
        async_executor=None,
    )
    monkeypatch.setattr(
        app_paths, "registry_cache_dir", lambda: tmp_path / "registry_cache"
    )
    return OttFederationProvider(
        runtime_config=config,
        manifest_cache=manifest_cache,
        async_executor=executor,
    )


class _FakeCache:
    """OttCachedFetcher 替身：只记录转发参数。"""

    def __init__(self) -> None:
        self.json_calls: list[tuple] = []
        self.text_calls: list[tuple] = []

    def fetch_json_with_cache(
        self, cache_key, fetch_url, mirror_url, max_bytes, force=False, ipfs_cid=None
    ):
        self.json_calls.append(
            (cache_key, fetch_url, mirror_url, max_bytes, force, ipfs_cid)
        )
        return {"ok": True}

    def fetch_text_with_cache(
        self, cache_key, fetch_url, mirror_url, max_bytes, force=False, ipfs_cid=None
    ):
        self.text_calls.append(
            (cache_key, fetch_url, mirror_url, max_bytes, force, ipfs_cid)
        )
        return "text"


class _StubOttClient:
    """OttClient 替身：按方法名返回固定值或抛错。"""

    def __init__(self, behavior: dict) -> None:
        self._behavior = behavior

    def _call(self, name: str):
        value = self._behavior.get(name)
        if isinstance(value, Exception):
            raise value
        return value

    def list_entries(self):
        return self._call("list_entries")

    def list_sources(self):
        return self._call("list_sources")

    def get_entry(self, entry_id: str):
        return self._call("get_entry")

    def get_segment(self, entry_id, revision_id, segment_index, segment_size):
        return self._call("get_segment")


def _instance_client(cache=None, ipfs_cid=None):
    client = _InstanceClient(
        "auth",
        [
            {"url": URL_A, "priority": 1, "profile": "static"},
            {"url": URL_B, "priority": 2, "profile": "static"},
        ],
        cache if cache is not None else _FakeCache(),
        1024,
        ipfs_cid=ipfs_cid,
    )
    return client


def _with_stubs(client: _InstanceClient, stubs: dict[str, _StubOttClient]):
    client._client_for = lambda url, force=False: stubs[url]
    return client


class _FakeInterpreter:
    def __init__(self, entries) -> None:
        self._entries = entries

    def list_entries(self, rule, rule_id, authority=""):
        return self._entries


class _FakeScriptCache:
    def __init__(self, source) -> None:
        self._source = source
        self.calls: list[tuple] = []

    def get_script(self, url, expected_checksum=None):
        self.calls.append((url, expected_checksum))
        return self._source


class _FakeSandbox:
    def __init__(self, entries=None, exc: Exception | None = None) -> None:
        self._entries = entries
        self._exc = exc

    def execute_strict(
        self, source, url, secret_names=None, network_allowlist=None, min_api_level=None
    ):
        if self._exc is not None:
            raise self._exc
        return self._entries


# ---------------------------------------------------------------------------
# A _InstanceClient 四路 failover
# ---------------------------------------------------------------------------


def test_list_entries_success_first_url_no_failure_recorded():
    client = _with_stubs(
        _instance_client(),
        {
            URL_A: _StubOttClient({"list_entries": [{"entry_id": "e1"}]}),
            URL_B: _StubOttClient({"list_entries": [{"entry_id": "e2"}]}),
        },
    )
    assert client.list_entries() == [{"entry_id": "e1"}]
    assert client._failure_counts == {}


def test_list_entries_exception_fails_over_and_orders_healthy_first():
    client = _with_stubs(
        _instance_client(),
        {
            URL_A: _StubOttClient({"list_entries": RuntimeError("boom")}),
            URL_B: _StubOttClient({"list_entries": [{"entry_id": "e2"}]}),
        },
    )
    assert client.list_entries() == [{"entry_id": "e2"}]
    assert client._failure_counts == {URL_A: 1}
    # 健康端点排在失败端点之前。
    assert client._ordered_urls() == [URL_B, URL_A]


def test_list_entries_success_clears_failure_count():
    stubs = {
        URL_A: _StubOttClient({"list_entries": RuntimeError("boom")}),
        URL_B: _StubOttClient({"list_entries": [{"entry_id": "e2"}]}),
    }
    client = _with_stubs(_instance_client(), stubs)
    client.list_entries()
    assert client._failure_counts == {URL_A: 1}
    # A 恢复、B 故障：先试 B（健康优先）失败，再试 A 成功，A 的失败计数被清除。
    stubs[URL_A] = _StubOttClient({"list_entries": [{"entry_id": "e1"}]})
    stubs[URL_B] = _StubOttClient({"list_entries": RuntimeError("b boom")})
    assert client.list_entries() == [{"entry_id": "e1"}]
    assert client._failure_counts == {URL_B: 1}


def test_list_entries_all_none_returns_none_and_records_failures():
    client = _with_stubs(
        _instance_client(),
        {
            URL_A: _StubOttClient({"list_entries": None}),
            URL_B: _StubOttClient({"list_entries": None}),
        },
    )
    assert client.list_entries() is None
    assert client._failure_counts == {URL_A: 1, URL_B: 1}


def test_list_entries_all_raise_returns_none():
    client = _with_stubs(
        _instance_client(),
        {
            URL_A: _StubOttClient({"list_entries": RuntimeError("a")}),
            URL_B: _StubOttClient({"list_entries": RuntimeError("b")}),
        },
    )
    assert client.list_entries() is None
    assert client._failure_counts == {URL_A: 1, URL_B: 1}


def test_list_sources_success_first_url():
    client = _with_stubs(
        _instance_client(),
        {
            URL_A: _StubOttClient({"list_sources": [{"source": "s1"}]}),
            URL_B: _StubOttClient({"list_sources": [{"source": "s2"}]}),
        },
    )
    assert client.list_sources() == [{"source": "s1"}]
    assert client._failure_counts == {}


def test_list_sources_exception_fails_over():
    client = _with_stubs(
        _instance_client(),
        {
            URL_A: _StubOttClient({"list_sources": RuntimeError("boom")}),
            URL_B: _StubOttClient({"list_sources": [{"source": "s2"}]}),
        },
    )
    assert client.list_sources() == [{"source": "s2"}]
    assert client._failure_counts == {URL_A: 1}


def test_list_sources_all_none_returns_none():
    client = _with_stubs(
        _instance_client(),
        {
            URL_A: _StubOttClient({"list_sources": None}),
            URL_B: _StubOttClient({"list_sources": None}),
        },
    )
    assert client.list_sources() is None
    assert client._failure_counts == {URL_A: 1, URL_B: 1}


def test_get_entry_success_first_url():
    client = _with_stubs(
        _instance_client(),
        {
            URL_A: _StubOttClient({"get_entry": {"entry_id": "e1"}}),
            URL_B: _StubOttClient({"get_entry": {"entry_id": "e2"}}),
        },
    )
    assert client.get_entry("e1") == {"entry_id": "e1"}
    assert client._failure_counts == {}


def test_get_entry_exception_fails_over():
    client = _with_stubs(
        _instance_client(),
        {
            URL_A: _StubOttClient({"get_entry": RuntimeError("boom")}),
            URL_B: _StubOttClient({"get_entry": {"entry_id": "e1"}}),
        },
    )
    assert client.get_entry("e1") == {"entry_id": "e1"}
    assert client._failure_counts == {URL_A: 1}


def test_get_entry_all_none_returns_none():
    client = _with_stubs(
        _instance_client(),
        {
            URL_A: _StubOttClient({"get_entry": None}),
            URL_B: _StubOttClient({"get_entry": None}),
        },
    )
    assert client.get_entry("e1") is None
    assert client._failure_counts == {URL_A: 1, URL_B: 1}


def test_get_segment_success_first_url():
    seg = {"entry_id": "e1", "content": "hello"}
    client = _with_stubs(
        _instance_client(),
        {
            URL_A: _StubOttClient({"get_segment": seg}),
            URL_B: _StubOttClient({"get_segment": {"entry_id": "e1"}}),
        },
    )
    assert client.get_segment("e1", "r1", 1) == seg
    assert client._failure_counts == {}


def test_get_segment_exception_fails_over():
    seg = {"entry_id": "e1", "content": "hello"}
    client = _with_stubs(
        _instance_client(),
        {
            URL_A: _StubOttClient({"get_segment": RuntimeError("boom")}),
            URL_B: _StubOttClient({"get_segment": seg}),
        },
    )
    assert client.get_segment("e1", "r1", 1) == seg
    assert client._failure_counts == {URL_A: 1}


def test_get_segment_all_none_returns_none():
    client = _with_stubs(
        _instance_client(),
        {
            URL_A: _StubOttClient({"get_segment": None}),
            URL_B: _StubOttClient({"get_segment": None}),
        },
    )
    assert client.get_segment("e1", "r1", 1) is None
    assert client._failure_counts == {URL_A: 1, URL_B: 1}


def test_make_fetch_closures_forward_force_and_ipfs_cid():
    cache = _FakeCache()
    client = _instance_client(cache=cache, ipfs_cid="bafytestcid")
    fetch_json = client._make_fetch_json(force=True)
    assert fetch_json("k", "https://u/", "https://m/", 10) == {"ok": True}
    assert cache.json_calls == [
        ("k", "https://u/", "https://m/", 10, True, "bafytestcid")
    ]
    fetch_text = client._make_fetch_text(force=True)
    assert fetch_text("k", "https://u/", None, 10) == "text"
    assert cache.text_calls == [("k", "https://u/", None, 10, True, "bafytestcid")]


# ---------------------------------------------------------------------------
# B _SourceClientBase.get_segment 条目缺失
# ---------------------------------------------------------------------------


def test_rule_client_source_unavailable_get_entry_and_segment_none():
    client = _RuleClient("r1", {"kind": "static"}, _FakeInterpreter(None))
    assert client.get_entry("e1") is None
    assert client.get_segment("e1", "r1", 1) is None


def test_rule_client_segment_from_entry_content():
    client = _RuleClient(
        "r1",
        {"kind": "static"},
        _FakeInterpreter([{"entry_id": "e1", "content": "hello world"}]),
    )
    assert client.get_entry("e1") == {"entry_id": "e1", "content": "hello world"}
    assert client.get_entry("missing") is None
    seg = client.get_segment("e1", "r1", 1)
    assert seg is not None
    assert seg["content"] == "hello world"
    assert client.get_segment("missing", "r1", 1) is None


# ---------------------------------------------------------------------------
# C _ScriptClient 沙箱执行异常
# ---------------------------------------------------------------------------


def test_script_client_execute_exception_returns_none():
    client = _ScriptClient(
        url="https://s.example.com/a.py",
        label="A",
        script_cache=_FakeScriptCache("print('x')"),
        sandbox=_FakeSandbox(exc=RuntimeError("sandbox boom")),
    )
    assert client.list_entries() is None


def test_script_client_success_decorates_entries_and_checks_checksum():
    cache = _FakeScriptCache("print('x')")
    client = _ScriptClient(
        url="https://s.example.com/a.py",
        label="A",
        script_cache=cache,
        sandbox=_FakeSandbox([{"entry_id": "e1", "content": "x"}]),
        checksum="abc123",
    )
    entries = client.list_entries()
    assert entries is not None
    assert entries[0]["entry_id"] == "e1"
    assert entries[0]["authority"] == _script_authority("https://s.example.com/a.py")
    assert cache.calls == [("https://s.example.com/a.py", "abc123")]


def test_script_client_download_failure_returns_none():
    client = _ScriptClient(
        url="https://s.example.com/a.py",
        label="A",
        script_cache=_FakeScriptCache(None),
        sandbox=_FakeSandbox([{"entry_id": "e1"}]),
    )
    assert client.list_entries() is None


# ---------------------------------------------------------------------------
# D provider 构造与 last_list_* 属性、refresh_source 记账
# ---------------------------------------------------------------------------


def test_provider_with_executor_skips_no_executor_warning(
    tmp_path, monkeypatch, caplog
):
    import logging

    executor = object()
    with caplog.at_level(logging.WARNING):
        provider = _federation(tmp_path, _manifest([]), monkeypatch, executor=executor)
    assert provider._async_executor is executor
    assert provider.last_list_ok == []
    assert provider.last_list_failed == []
    assert "未注入 async_executor" not in caplog.text


def test_provider_without_executor_logs_warning(tmp_path, monkeypatch, caplog):
    import logging

    with caplog.at_level(logging.WARNING):
        _federation(tmp_path, _manifest([]), monkeypatch)
    assert "未注入 async_executor" in caplog.text


def test_last_list_properties_return_copies(tmp_path, monkeypatch):
    provider = _federation(tmp_path, _manifest([]), monkeypatch)
    ok = provider.last_list_ok
    ok.append("x")
    failed = provider.last_list_failed
    failed.append("y")
    assert provider.last_list_ok == []
    assert provider.last_list_failed == []


def test_refresh_source_records_ok_and_failed(tmp_path, monkeypatch):
    provider = _federation(tmp_path, _manifest([]), monkeypatch)

    class _StubClient:
        def __init__(self, entries):
            self._entries = entries

        def list_entries(self):
            return self._entries

    monkeypatch.setattr(
        provider,
        "_build_clients",
        lambda: {"auth": _StubClient([{"entry_id": "e1", "content": "hi"}])},
    )
    entries = provider.refresh_source("auth")
    assert [e["entry_id"] for e in entries] == ["e1"]
    assert provider.last_list_ok == ["auth"]
    assert provider.last_list_failed == []

    monkeypatch.setattr(provider, "_build_clients", lambda: {"auth": _StubClient(None)})
    assert provider.refresh_source("auth") == []
    assert provider.last_list_ok == []
    assert provider.last_list_failed == ["auth"]


# ---------------------------------------------------------------------------
# E _build_clients 分支
# ---------------------------------------------------------------------------


def test_build_clients_manifest_fetch_failure_skips_repo(tmp_path, monkeypatch):
    provider = _federation(tmp_path, {}, monkeypatch)
    assert provider._build_clients() == {}
    assert provider.list_authorities() == []


def test_build_clients_taken_down_ref_with_empty_key_not_recorded(
    tmp_path, monkeypatch
):
    provider = _federation(
        tmp_path,
        _manifest(
            [
                {
                    "type": "repository-ref",
                    "url": "https://x.example.org/other.json",
                    "label": "Other",
                    "rights": {"status": "taken-down"},
                }
            ]
        ),
        monkeypatch,
    )
    assert provider._build_clients() == {}
    assert provider.taken_down_authorities() == set()


def test_build_clients_unknown_source_type_falls_through(tmp_path, monkeypatch):
    """未知类型源沿 elif 链落回循环（686->692 弧）。

    归一化层（validate_repo_manifest）会先行剔除未知类型源，故真实
    manifest 路径到不了这段防御性 fall-through；此处经 _manifest_for
    接缝直接喂原始 manifest，只锁 provider 本身“不认识的类型不建
    客户端、不报错、继续处理下一条源”的口径。
    """
    provider = _federation(tmp_path, _manifest([]), monkeypatch)
    raw_manifest = _manifest(
        [
            {
                "type": "ott-custom-kind",
                "label": "Custom",
                "url": "https://x.example.org/",
            },
            _instance_source("inst", URL_A),
        ]
    )
    monkeypatch.setattr(provider, "_manifest_for", lambda repo: raw_manifest)
    clients = provider._build_clients()
    assert list(clients) == ["inst"]
    assert list(provider._authority_meta) == ["inst"]
    provider.close()


def test_build_clients_duplicate_rule_falls_through_to_loop(tmp_path, monkeypatch):
    rule1 = {
        "type": "ott-rule",
        "rule_id": "dup",
        "rule": {"kind": "static", "marker": 1},
    }
    rule2 = {
        "type": "ott-rule",
        "rule_id": "dup",
        "rule": {"kind": "static", "marker": 2},
        "label": "R2",
    }
    provider = _federation(tmp_path, _manifest([rule1, rule2]), monkeypatch)
    clients = provider._build_clients()
    assert list(clients) == ["rule:gap-test:dup"]
    assert isinstance(clients["rule:gap-test:dup"], _RuleClient)
    # 同名 rule 已存在时跳过：先构建者胜出，第二个不覆盖。
    assert clients["rule:gap-test:dup"]._rule["marker"] == 1


def test_close_closes_shared_client_once(tmp_path, monkeypatch):
    provider = _federation(tmp_path, _manifest([]), monkeypatch)
    shared = MagicMock()
    provider._shared_client = shared
    provider.close()
    shared.close.assert_called_once_with()
    assert provider._shared_client is None
    # 第二次关闭是无操作，不再调用。
    provider.close()
    shared.close.assert_called_once_with()


def test_close_without_shared_client_is_noop(tmp_path, monkeypatch):
    provider = _federation(tmp_path, _manifest([]), monkeypatch)
    assert provider._shared_client is None
    provider.close()
    assert provider._shared_client is None


# ---------------------------------------------------------------------------
# F _build_instance_client 直接调用
# ---------------------------------------------------------------------------


def test_build_instance_client_missing_authority_or_endpoints(tmp_path, monkeypatch):
    provider = _federation(tmp_path, _manifest([]), monkeypatch)
    clients: dict = {}
    assert (
        provider._build_instance_client(clients, {"type": "ott-instance"}, None) is None
    )
    assert (
        provider._build_instance_client(
            clients,
            {"type": "ott-instance", "authority": "a1", "endpoints": []},
            None,
        )
        is None
    )
    assert clients == {}


def test_build_instance_client_merges_same_authority_endpoints(tmp_path, monkeypatch):
    provider = _federation(tmp_path, _manifest([]), monkeypatch)
    clients: dict = {}
    first = provider._build_instance_client(
        clients,
        _instance_source("dup", URL_A),
        None,
    )
    assert first == "dup"
    second = provider._build_instance_client(
        clients,
        _instance_source("dup", URL_B),
        None,
    )
    assert second == "dup"
    assert list(clients) == ["dup"]
    merged = clients["dup"]
    assert isinstance(merged, _InstanceClient)
    assert [e["url"] for e in merged._endpoints] == [URL_A, URL_B]
    assert merged._profiles.get(URL_B) == "static"
    provider.close()


def test_build_instance_client_type_conflict_returns_none(tmp_path, monkeypatch):
    provider = _federation(tmp_path, _manifest([]), monkeypatch)
    clients: dict = {}
    OttFederationProvider._build_rule_client(
        clients, {"rule_id": "r1", "rule": {}}, _FakeInterpreter(None), "repo1"
    )
    assert (
        provider._build_instance_client(
            clients,
            {
                "type": "ott-instance",
                "authority": "rule:repo1:r1",
                "endpoints": [{"url": URL_A, "priority": 1}],
            },
            None,
        )
        is None
    )
    assert isinstance(clients["rule:repo1:r1"], _RuleClient)


# ---------------------------------------------------------------------------
# G _taken_down_key 五类推导
# ---------------------------------------------------------------------------


def test_taken_down_key_all_source_types():
    key = OttFederationProvider._taken_down_key
    assert key({"type": "ott-instance", "authority": "a1"}, "repo") == "a1"
    assert key({"type": "ott-instance", "authority": 123}, "repo") == ""
    assert key({"type": "ott-instance"}, "repo") == ""
    assert key({"type": "ott-rule", "rule_id": "r1"}, "repo1") == "rule:repo1:r1"
    assert key({"type": "ott-rule", "rule_id": ""}, "repo1") == ""
    assert key({"type": "ott-rule"}, "repo1") == ""
    assert key({"type": "ott-rule", "rule_id": 7}, "repo1") == ""
    url = "https://s.example.com/a.py"
    assert key({"type": "ott-script", "url": url}, "repo") == _script_authority(url)
    assert key({"type": "ott-script", "url": ""}, "repo") == ""
    assert key({"type": "ott-script"}, "repo") == ""
    assert key({"type": "ott-script", "url": 7}, "repo") == ""
    endpoint = "https://b.example.com/api"
    assert key(
        {"type": "ott-bridge", "endpoint": endpoint}, "repo"
    ) == _bridge_authority(endpoint)
    assert key({"type": "ott-bridge", "endpoint": ""}, "repo") == ""
    assert key({"type": "ott-bridge"}, "repo") == ""
    assert key({"type": "ott-bridge", "endpoint": 7}, "repo") == ""
    assert key({"type": "repository-ref", "url": "https://x/"}, "repo") == ""
    assert key({"type": "unknown-kind"}, "repo") == ""


def test_taken_down_script_and_bridge_keys_recorded(tmp_path, monkeypatch):
    script_url = "https://s.example.com/a.py"
    bridge_endpoint = "https://b.example.com/api"
    provider = _federation(
        tmp_path,
        _manifest(
            [
                {
                    "type": "ott-script",
                    "url": script_url,
                    "label": "S",
                    "rights": {"status": "taken-down"},
                },
                {
                    "type": "ott-bridge",
                    "bridge_kind": "generic-http",
                    "endpoint": bridge_endpoint,
                    "label": "B",
                    "rights": {"status": "taken-down"},
                },
            ]
        ),
        monkeypatch,
    )
    assert provider._build_clients() == {}
    assert provider.taken_down_authorities() == {
        _script_authority(script_url),
        _bridge_authority(bridge_endpoint),
    }


# ---------------------------------------------------------------------------
# H _build_*_client 直接调用
# ---------------------------------------------------------------------------


def test_build_rule_client_missing_rule_or_duplicate():
    interp = _FakeInterpreter(None)
    assert (
        OttFederationProvider._build_rule_client(
            {}, {"type": "ott-rule"}, interp, "repo"
        )
        is None
    )
    assert (
        OttFederationProvider._build_rule_client(
            {},
            {"type": "ott-rule", "rule_id": "r", "rule": "not-a-dict"},
            interp,
            "repo",
        )
        is None
    )
    clients: dict = {}
    assert (
        OttFederationProvider._build_rule_client(
            clients, {"rule_id": "r1", "rule": {}}, interp, "repo1"
        )
        == "rule:repo1:r1"
    )
    assert (
        OttFederationProvider._build_rule_client(
            clients, {"rule_id": "r1", "rule": {}}, interp, "repo1"
        )
        is None
    )


def test_build_script_client_missing_url_or_duplicate():
    cache = _FakeScriptCache("print('x')")
    sandbox = _FakeSandbox([])
    assert (
        OttFederationProvider._build_script_client(
            {}, {"type": "ott-script"}, cache, sandbox
        )
        is None
    )
    clients: dict = {}
    key = OttFederationProvider._build_script_client(
        clients,
        {"url": "https://s.example.com/a.py", "label": "A"},
        cache,
        sandbox,
    )
    assert key == _script_authority("https://s.example.com/a.py")
    assert (
        OttFederationProvider._build_script_client(
            clients, {"url": "https://s.example.com/a.py"}, cache, sandbox
        )
        is None
    )


def test_build_bridge_client_missing_kind_or_endpoint_or_duplicate():
    http_client = MagicMock(spec=httpx.Client)
    assert (
        OttFederationProvider._build_bridge_client(
            {}, {"type": "ott-bridge"}, http_client
        )
        is None
    )
    assert (
        OttFederationProvider._build_bridge_client(
            {}, {"bridge_kind": "generic-http"}, http_client
        )
        is None
    )
    clients: dict = {}
    key = OttFederationProvider._build_bridge_client(
        clients,
        {
            "bridge_kind": "generic-http",
            "endpoint": "https://b.example.com/api",
            "label": "B",
        },
        http_client,
    )
    assert key == _bridge_authority("https://b.example.com/api")
    assert (
        OttFederationProvider._build_bridge_client(
            clients,
            {
                "bridge_kind": "generic-http",
                "endpoint": "https://b.example.com/api",
            },
            http_client,
        )
        is None
    )


# ---------------------------------------------------------------------------
# I materialize 客户端抛错
# ---------------------------------------------------------------------------


def test_materialize_client_raises_returns_none(tmp_path, monkeypatch):
    provider = _federation(tmp_path, _manifest([]), monkeypatch)

    class _RaisingClient:
        def list_entries(self):
            raise RuntimeError("boom")

    monkeypatch.setattr(provider, "_build_clients", lambda: {"auth": _RaisingClient()})
    assert provider.materialize("auth") is None


def test_materialize_unknown_authority_returns_none(tmp_path, monkeypatch):
    provider = _federation(tmp_path, _manifest([]), monkeypatch)
    assert provider.materialize("no-such") is None


# ---------------------------------------------------------------------------
# J authority_repo_urls
# ---------------------------------------------------------------------------


def test_authority_repo_urls_maps_authority_to_repo_url(tmp_path, monkeypatch):
    provider = _federation(
        tmp_path, _manifest([_instance_source("inst", URL_A)]), monkeypatch
    )
    assert provider.authority_repo_urls() == {"inst": REPO_URL}
    assert provider.authorities_of_repo("gap-test") == ["inst"]
    assert provider.repo_id_of_url(REPO_URL) == "gap-test"
    provider.close()


# ---------------------------------------------------------------------------
# K provider get_entry / get_segment 缺失与屏蔽
# ---------------------------------------------------------------------------


def test_provider_get_entry_detail_none_returns_none(tmp_path, monkeypatch):
    provider = _federation(tmp_path, _manifest([]), monkeypatch)

    class _StubClient:
        def get_entry(self, entry_id):
            return None

        def get_segment(self, *args):
            return None

    monkeypatch.setattr(provider, "_build_clients", lambda: {"auth": _StubClient()})
    assert provider.get_entry("auth", "missing") is None
    assert provider.get_entry("no-such", "e1") is None
    assert provider.get_segment("auth", "missing", "r1", 1) is None
    assert provider.get_segment("no-such", "e1", "r1", 1) is None


def test_provider_get_segment_blocked_hash_returns_none(tmp_path, monkeypatch):
    provider = _federation(tmp_path, _manifest([]), monkeypatch, blocked=["deadbeef"])

    class _StubClient:
        def get_entry(self, entry_id):
            return {"entry_id": entry_id, "content_hash": "deadbeef"}

        def get_segment(self, entry_id, revision_id, segment_index, segment_size):
            return {
                "entry_id": entry_id,
                "content": "x",
                "content_hash": "deadbeef",
            }

    monkeypatch.setattr(provider, "_build_clients", lambda: {"auth": _StubClient()})
    assert provider.get_segment("auth", "e1", "r1", 1) is None
    # 对照：get_entry 的屏蔽分支此前已覆盖，此处只确认未屏蔽分段正常返回。
    provider2 = _federation(tmp_path, _manifest([]), monkeypatch, blocked=["other"])
    monkeypatch.setattr(provider2, "_build_clients", lambda: {"auth": _StubClient()})
    seg = provider2.get_segment("auth", "e1", "r1", 1)
    assert seg is not None
    assert seg["content_hash"] == "deadbeef"


# ---------------------------------------------------------------------------
# L preview_manifest
# ---------------------------------------------------------------------------


def test_preview_manifest_empty_url(tmp_path, monkeypatch):
    provider = _federation(tmp_path, _manifest([]), monkeypatch)
    assert provider.preview_manifest("   ") == {"url": "", "error": "地址不能为空"}
    assert provider.preview_manifest("") == {"url": "", "error": "地址不能为空"}


def test_preview_manifest_fetch_raises_returns_error(tmp_path, monkeypatch):
    provider = _federation(tmp_path, _manifest([]), monkeypatch)
    monkeypatch.setattr(
        provider,
        "_manifest_for",
        lambda repo: (_ for _ in ()).throw(RuntimeError("boom")),
    )
    result = provider.preview_manifest("https://x.example.org/ott-repo.json")
    assert result == {
        "url": "https://x.example.org/ott-repo.json",
        "error": "加载失败（网络不可达、校验失败或 URL 非法）",
    }


def test_preview_manifest_invalid_manifest_returns_error(tmp_path, monkeypatch):
    provider = _federation(tmp_path, {}, monkeypatch)
    result = provider.preview_manifest(REPO_URL)
    assert result == {
        "url": REPO_URL,
        "error": "加载失败（网络不可达、校验失败或 URL 非法）",
    }


# ---------------------------------------------------------------------------
# M list_repos 空 url 跳过
# ---------------------------------------------------------------------------


def test_list_repos_skips_empty_url(tmp_path, monkeypatch):
    provider = _federation(
        tmp_path,
        _manifest([_instance_source("inst", URL_A)]),
        monkeypatch,
        repos=[
            SourceRepoEntry(url="", enabled=True),
            SourceRepoEntry(url=REPO_URL, enabled=True),
            SourceRepoEntry(
                url="https://disabled.example.org/ott-repo.json", enabled=False
            ),
        ],
    )
    repos = provider.list_repos()
    assert [r["url"] for r in repos] == [
        REPO_URL,
        "https://disabled.example.org/ott-repo.json",
    ]
    assert repos[0]["enabled"] is True
    assert repos[1]["enabled"] is False
    provider.close()
