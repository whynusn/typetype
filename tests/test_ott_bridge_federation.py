"""OTT Repo 联邦聚合层桥接源（ott-bridge）集成测试。

覆盖：
- _BridgeClient 单条 / entries 列表响应归一化
- entry_id 缺省时 content hash 派生
- 非 http(s) endpoint / 非 object 响应 / 空 content 拒绝
- 未知 bridge_kind 跳过
- federation 全链路：bridge 源被构建为 _BridgeClient、authority 指纹命名、条目聚合
- list_repos 上报 bridge authority / unsupported bridge_kind
"""

from __future__ import annotations

import hashlib
import json
from unittest.mock import MagicMock

import httpx
from PySide6.QtCore import QObject, Signal

from src.backend.application.gateways.score_gateway import ScoreGateway
from src.backend.application.session_context import TypingSessionContext
from src.backend.application.usecases.load_text_usecase import LoadTextUseCase
from src.backend.config.runtime_config import (
    OttConfig,
    RuntimeConfig,
    SourceRepoEntry,
    SourceReposConfig,
)
from src.backend.domain.services.char_stats_service import CharStatsService
from src.backend.domain.services.typing_service import TypingService
from src.backend.integration.noop_char_stats_repository import NoopCharStatsRepository
from src.backend.integration.ott_federation_provider import (
    _BridgeClient,
    OttFederationProvider,
)
from src.backend.integration.ott_normalization import _bridge_authority
from src.backend.integration.ott_repo_manifest import RepoManifestCache
from src.backend.models.dto.fetched_text import FetchedText
from src.backend.presentation.adapters.char_stats_adapter import CharStatsAdapter
from tests.sync_thread_pool import SyncThreadPool
from src.backend.presentation.adapters.text_adapter import TextAdapter
from src.backend.presentation.adapters.typing_adapter import TypingAdapter
from src.backend.presentation.bridge import Bridge, _compute_progress_key


# ---------------------------------------------------------------------------
# fixtures
# ---------------------------------------------------------------------------


def _mock_http(json_data):
    client = MagicMock(spec=httpx.Client)
    text = json.dumps(json_data)
    response = MagicMock(spec=httpx.Response)
    response.status_code = 200
    response.text = text
    response.headers = {"content-length": str(len(text))}
    response.raise_for_status = MagicMock()
    response.json.return_value = json_data
    response.content = json.dumps(json_data).encode(
        "utf-8"
    )  # ADR-661: 生产改读 content
    client.get.return_value = response
    client.post.return_value = response
    return client


def _bridge_manifest(
    bridge_kind="generic-http", endpoint="https://bridge.example.com/api"
):
    return {
        "protocol": "ott-repo",
        "version": "1.1",
        "type": "repository",
        "repo_id": "bridge-test.example.org",
        "name": "Bridge Test Repo",
        "mirrors": [
            {"url": "https://bridge-test.example.org/ott-repo.json", "priority": 1}
        ],
        "sources": [
            {
                "type": "ott-bridge",
                "bridge_kind": bridge_kind,
                "endpoint": endpoint,
                "label": "Test Bridge",
                "requires_credentials": False,
                "tags": ["test"],
            }
        ],
    }


def _federation_with_bridge(
    tmp_path,
    bridge_kind="generic-http",
    endpoint="https://bridge.example.com/api",
    bridge_data=None,
):
    """创建一个带 bridge 订阅的 OttFederationProvider。"""
    config = MagicMock(spec=RuntimeConfig)
    config.ott = OttConfig(cache_ttl_seconds=3600, max_content_bytes=1_048_576)

    repo_entry = SourceRepoEntry(
        url="https://bridge-test.example.org/ott-repo.json",
        enabled=True,
    )
    config.source_repos = SourceReposConfig(repos=[repo_entry])

    manifest = _bridge_manifest(bridge_kind, endpoint)
    cache_dir = tmp_path / "repo_manifest"
    cache_dir.mkdir(parents=True, exist_ok=True)
    manifest_cache = RepoManifestCache(
        cache_dir=cache_dir,
        http_client=_mock_http(manifest),
        async_executor=None,
    )

    bridge_http = _mock_http(bridge_data if bridge_data is not None else {})
    provider = OttFederationProvider(
        runtime_config=config,
        manifest_cache=manifest_cache,
    )
    # 注入共享 http client（_mock_http 的 client）
    provider._shared_client = bridge_http
    return provider, bridge_http


# ---------------------------------------------------------------------------
# _BridgeClient
# ---------------------------------------------------------------------------


class TestBridgeClient:
    def test_single_entry_normalized(self) -> None:
        client = _BridgeClient(
            bridge_kind="generic-http",
            endpoint="https://bridge.example.com/api",
            label="Test Bridge",
            http_client=_mock_http({"title": "T1", "content": "正文内容"}),
        )
        entries = client.list_entries()
        assert entries is not None
        assert len(entries) == 1
        assert entries[0]["content"] == "正文内容"
        assert entries[0]["title"] == "T1"
        assert entries[0]["content_mode"] == "inline"
        assert entries[0]["authority"] == _bridge_authority(
            "https://bridge.example.com/api"
        )

    def test_content_truncated_by_utf8_bytes_not_chars(self) -> None:
        """字节上限必须按 UTF-8 字节数截断，且不落在多字节字符中间。"""
        # 4 个 3 字节汉字 = 12 字节；上限 8 字节应保留前 2 个汉字 + 可解码前缀
        client = _BridgeClient(
            bridge_kind="generic-http",
            endpoint="https://bridge.example.com/api",
            label="Test Bridge",
            http_client=_mock_http({"content": "甲乙丙丁"}),
            max_content_bytes=8,
        )
        entries = client.list_entries()
        assert entries is not None
        # 8 字节 = 2 个 3 字节汉字 + 2 字节截断尾部（errors="ignore" 丢弃半个字符）
        assert len(entries[0]["content"].encode("utf-8")) <= 8
        assert entries[0]["content"] == "甲乙"

    def test_entries_list_normalized(self) -> None:
        client = _BridgeClient(
            bridge_kind="generic-http",
            endpoint="https://bridge.example.com/api",
            label="Test Bridge",
            http_client=_mock_http(
                {"entries": [{"title": "A", "content": "aaa"}, {"content": "bbb"}]}
            ),
        )
        entries = client.list_entries()
        assert entries is not None
        assert len(entries) == 2
        assert entries[0]["title"] == "A"
        assert entries[1]["content"] == "bbb"

    def test_entry_id_derived_from_content_when_missing(self) -> None:
        client = _BridgeClient(
            bridge_kind="generic-http",
            endpoint="https://bridge.example.com/api",
            label="Test Bridge",
            http_client=_mock_http({"content": "同一内容"}),
        )
        entries = client.list_entries()
        assert entries is not None
        expected = (
            "bridge:" + hashlib.sha256("同一内容".encode("utf-8")).hexdigest()[:16]
        )
        assert entries[0]["entry_id"] == expected

    def test_empty_content_skipped(self) -> None:
        client = _BridgeClient(
            bridge_kind="generic-http",
            endpoint="https://bridge.example.com/api",
            label="Test Bridge",
            http_client=_mock_http({"content": ""}),
        )
        assert client.list_entries() == []

    def test_non_object_response_rejected(self) -> None:
        client = _BridgeClient(
            bridge_kind="generic-http",
            endpoint="https://bridge.example.com/api",
            label="Test Bridge",
            http_client=_mock_http([1, 2, 3]),
        )
        assert client.list_entries() is None

    def test_unknown_bridge_kind_skipped(self) -> None:
        client = _BridgeClient(
            bridge_kind="wenlai",
            endpoint="https://bridge.example.com/api",
            label="Test Bridge",
            http_client=_mock_http({"content": "x"}),
        )
        assert client.list_entries() is None

    def test_non_http_endpoint_rejected(self) -> None:
        client = _BridgeClient(
            bridge_kind="generic-http",
            endpoint="file:///etc/passwd",
            label="Test Bridge",
            http_client=_mock_http({"content": "x"}),
        )
        assert client.list_entries() is None


# ---------------------------------------------------------------------------
# federation 全链路
# ---------------------------------------------------------------------------


class TestBridgeFederation:
    def test_bridge_source_built_into_clients(self, tmp_path) -> None:
        provider, _ = _federation_with_bridge(
            tmp_path,
            bridge_data={"title": "T", "content": "来自桥的内容"},
        )
        clients = provider._build_clients()
        authority = _bridge_authority("https://bridge.example.com/api")
        assert authority in clients
        assert isinstance(clients[authority], _BridgeClient)

    def test_list_all_entries_includes_bridge(self, tmp_path) -> None:
        provider, _ = _federation_with_bridge(
            tmp_path,
            bridge_data={"title": "T", "content": "来自桥的内容"},
        )
        entries = provider.list_all_entries()
        assert len(entries) == 1
        assert entries[0]["content"] == "来自桥的内容"
        assert entries[0]["_authority"] == _bridge_authority(
            "https://bridge.example.com/api"
        )

    def test_list_all_entries_sets_bridge_source_type(self, tmp_path) -> None:
        """联邦聚合必须为 bridge 源条目注入 _source_type=ott-bridge（refresh 策略读它）。"""
        provider, _ = _federation_with_bridge(
            tmp_path,
            bridge_data={"title": "T", "content": "来自桥的内容"},
        )
        entries = provider.list_all_entries()
        assert len(entries) == 1
        assert entries[0]["_source_type"] == "ott-bridge"

    def test_refresh_source_force_refetches_bridge(self, tmp_path) -> None:
        """单源刷新：bridge 源 force 换新（绕过 _EntryCache 缓存）。"""
        provider, bridge_http = _federation_with_bridge(
            tmp_path,
            bridge_data={"title": "T1", "content": "旧内容"},
        )
        authority = _bridge_authority("https://bridge.example.com/api")
        first = provider.list_all_entries()
        assert first[0]["content"] == "旧内容"
        # 服务端内容已更新
        bridge_http.get.return_value.json.return_value = {
            "title": "T2",
            "content": "新内容",
        }
        bridge_http.get.return_value.content = json.dumps(
            {"title": "T2", "content": "新内容"}
        ).encode("utf-8")  # ADR-661: 生产改读 content
        refreshed = provider.refresh_source(authority)
        assert len(refreshed) == 1
        assert refreshed[0]["content"] == "新内容"
        assert refreshed[0]["_authority"] == authority
        # 未知 authority：零请求、空结果
        get_before = bridge_http.get.call_count
        assert provider.refresh_source("bridge:unknown") == []
        assert bridge_http.get.call_count == get_before

    def test_list_repos_reports_supported_bridge_authority(self, tmp_path) -> None:
        """支持的 ott-bridge（generic-http）必须在 list_repos authorities 中上报。"""
        provider, _ = _federation_with_bridge(
            tmp_path,
            bridge_data={"title": "T", "content": "来自桥的内容"},
        )
        repos = provider.list_repos()
        assert repos[0]["authorities"] == [
            _bridge_authority("https://bridge.example.com/api")
        ]
        assert repos[0]["unsupported_sources"] == []

    def test_list_repos_unsupported_bridge_kind(self, tmp_path) -> None:
        """未实现的 bridge_kind 进 unsupported_sources；generic-http 不进。"""
        provider, _ = _federation_with_bridge(
            tmp_path,
            bridge_kind="wenlai",
            bridge_data={"title": "T", "content": "x"},
        )
        repos = provider.list_repos()
        assert repos[0]["unsupported_sources"] == ["Test Bridge"]
        assert repos[0]["authorities"] == [
            _bridge_authority("https://bridge.example.com/api")
        ]

    def test_bridge_entry_inline_typing_path(self, tmp_path) -> None:
        """桥条目 content_mode=inline → 走 loadFederatedInlineEntry 打字路径。"""
        provider, _ = _federation_with_bridge(
            tmp_path,
            bridge_data={"title": "T", "content": "桥接文本"},
        )
        entries = provider.list_all_entries()
        assert entries[0]["content_mode"] == "inline"
        # inline 条目按契约通过 get_entry(authority, entry_id) 取正文
        entry = provider.get_entry(entries[0]["_authority"], entries[0]["entry_id"])
        assert entry is not None
        assert entry["content"] == "桥接文本"


class _InlineRegistryAdapter(QObject):
    """最小 Registry stub：只提供 Bridge 载入 inline 所需的 catalog。"""

    reposChanged = Signal(list)
    reposLoadFailed = Signal(str)
    entriesLoaded = Signal(list)
    entriesLoadFailed = Signal(str)
    entriesLoadingChanged = Signal()
    refreshingAuthorityChanged = Signal()

    def __init__(self, detail: dict) -> None:
        super().__init__()
        self.catalog = MagicMock()
        self.catalog.load_entry.return_value = detail
        self._federation = MagicMock()


def _make_inline_bridge(tmp_path, detail: dict) -> Bridge:
    """创建真实 Bridge/TypingAdapter，隔离 Registry 网络实现。"""
    runtime_config = RuntimeConfig(_config_path=str(tmp_path / "config.json"))
    char_stats_service = CharStatsService(repository=NoopCharStatsRepository())
    typing_service = TypingService(char_stats_service=char_stats_service)
    typing_adapter = TypingAdapter(
        typing_service=typing_service,
        score_gateway=MagicMock(spec=ScoreGateway),
        session_context=TypingSessionContext(),
    )
    text_gateway = MagicMock()
    text_gateway.plan_load.return_value = None
    text_gateway.load_from_plan.return_value = (
        True,
        FetchedText(content="", text_id=0, title=""),
        "",
    )
    text_adapter = TextAdapter(
        runtime_config=runtime_config,
        load_text_usecase=LoadTextUseCase(
            text_gateway=text_gateway,
            clipboard_reader=MagicMock(),
        ),
    )
    char_stats_adapter = CharStatsAdapter(char_stats_service=char_stats_service)
    char_stats_adapter._thread_pool = SyncThreadPool()
    return Bridge(
        typing_adapter=typing_adapter,
        text_adapter=text_adapter,
        char_stats_adapter=char_stats_adapter,
        registry_adapter=_InlineRegistryAdapter(detail),
        key_listener=None,
    )


def test_bridge_loads_inline_entry_with_local_slices(tmp_path) -> None:
    """inline 条目开启分片时加载指定片，并使用 OTT 协议进度 key。"""
    content = "春眠不觉晓，处处闻啼鸟。夜来风雨声，花落知多少。" * 30
    bridge = _make_inline_bridge(
        tmp_path,
        {
            "entry_id": "fake_entry",
            "title": "测试长文",
            "content": content,
            "content_mode": "inline",
        },
    )
    bridge.setSliceCriteria(0, 0, 0, 1, "retype")

    loaded: list[tuple[str, int, str]] = []
    bridge.textLoaded.connect(
        lambda text, text_id, title: loaded.append((text, text_id, title))
    )
    bridge.loadFederatedInlineEntry(
        "fake_auth",
        "fake_entry",
        "v1",
        "测试长文",
        {"slice_size": 100, "start_slice": 2},
    )

    session = bridge._typing_adapter._session_context
    assert loaded == [(content[100:200], -1, "测试长文 2/8")]
    assert session.slice_index == 2
    assert session.slice_total == 8
    assert session.current_slice_content == content[100:200]
    assert bridge._progress_key_override == _compute_progress_key(
        "ott", "fake_auth:fake_entry@v1"
    )


def test_bridge_restores_inline_slice_progress(tmp_path) -> None:
    """inline 分片路径按 restored_progress 从保存片号恢复。"""
    content = "甲乙丙丁戊己庚辛壬癸" * 80
    bridge = _make_inline_bridge(
        tmp_path,
        {"entry_id": "fake_entry", "content": content},
    )
    bridge.setSliceCriteria(0, 0, 0, 1, "retype")
    restored = {
        "current_slice": 3,
        "total_slices": 8,
        "slice_size": 100,
        "slice_pass_counts": [0] * 8,
        "slice_stats": [],
        "slice_metrics": [],
        "metrics": {},
    }

    loaded: list[tuple[str, int, str]] = []
    bridge.textLoaded.connect(
        lambda text, text_id, title: loaded.append((text, text_id, title))
    )
    bridge.loadFederatedInlineEntry(
        "fake_auth",
        "fake_entry",
        "v2",
        "恢复长文",
        {
            "slice_size": 100,
            "start_slice": 1,
            "restored_progress": json.dumps(restored),
        },
    )

    session = bridge._typing_adapter._session_context
    assert loaded == [(content[200:300], -1, "恢复长文 3/8")]
    assert session.slice_index == 3
    assert session.slice_total == 8
