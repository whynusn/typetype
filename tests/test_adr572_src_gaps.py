"""ADR-572：registry_adapter.py 剩余单点盲区目标测试收口（82%→100%）。

收口范围：ADR-571 轮全量覆盖报告里 registry_adapter.py 的全部 87 个缺失句
与 36 条未走完弧（订阅入口空值/未就绪/异常、_registry_hub_ipfs_cid 的
continue/收尾、removeRepo 的三条分支、setRepoEnabled/信任确认/拒绝的
异常与未注入路径、refreshRepo 的循环两条弧、注册表索引的 fetcher=None
路径与 claims 非列表、_sync_subscribed_ipfs_cids 的三条守卫、条目加载
异常与 revalidate 的 catalog=None 路径、刷新序号守卫、refreshing
authority 集合的增/删/清、源级刷新失败回调、source_statuses 的三条路）。

生产代码零改动：本轮只加测试；若测试暴露生产 bug，另立 ADR 修。
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

from src.backend.presentation.adapters import registry_adapter as adapter_mod
from tests.test_registry_adapter import _build_adapter

URL = "https://raw.githubusercontent.com/a/b/main/m.json"
OTHER_URL = "https://raw.githubusercontent.com/a/c/main/m.json"
CID_V0 = "QmYwAPJzv5CZsnA625s3Xf2nemtYgPpHdWEz79ojWnPbdG"


def _config_with_repos(repos, **overrides):
    """runtime_config 假实现：source_repos.repos 为 SimpleNamespace 列表。"""
    config = MagicMock()
    config.source_repos.repos = list(repos)
    for key, value in overrides.items():
        setattr(config, key, value)
    return config


def _repo(url, pinned_ref=""):
    return SimpleNamespace(url=url, pinned_ref=pinned_ref)


# ----------------------------------------------------------------------
# A. 订阅入口：空值 / 未就绪 / 异常
# ----------------------------------------------------------------------


def test_preview_manifest_empty_url_emits_error_and_returns_not_pending():
    """previewRepoManifest("")：同步报“订阅地址不能为空”，不启动 worker。"""
    adapter, pool = _build_adapter()
    results: list[dict] = []
    adapter.repoManifestPreviewed.connect(results.append)

    result = adapter.previewRepoManifest("   ")

    assert result == {"url": "", "pending": False, "error": "订阅地址不能为空"}
    assert results == [{"url": "", "error": "订阅地址不能为空"}]
    assert pool.started_workers == []


def test_add_repo_empty_url_emits_failure():
    """addRepo("")：reposLoadFailed“订阅地址不能为空”，不碰配置。"""
    adapter, _ = _build_adapter()
    failed: list[str] = []
    adapter.reposLoadFailed.connect(failed.append)

    adapter.addRepo("")

    assert failed == ["订阅地址不能为空"]


def test_add_repo_without_runtime_config_emits_not_ready():
    """addRepo 未注入 runtime_config：显式失败，不静默 no-op。"""
    adapter, pool = _build_adapter()
    failed: list[str] = []
    adapter.reposLoadFailed.connect(failed.append)

    adapter.addRepo(URL)

    assert failed == ["配置系统未就绪，无法添加订阅"]
    assert pool.started_workers == []


def test_add_repo_config_error_emits_failure():
    """addRepo 配置写失败：reposLoadFailed“添加订阅失败”，不启动刷新。"""
    config = _config_with_repos([])
    config.add_source_repo.side_effect = RuntimeError("disk full")
    adapter, pool = _build_adapter()
    adapter._runtime_config = config
    failed: list[str] = []
    adapter.reposLoadFailed.connect(failed.append)

    adapter.addRepo(URL)

    assert len(failed) == 1
    assert failed[0].startswith("添加订阅失败：")
    assert pool.started_workers == []


# ----------------------------------------------------------------------
# B. _registry_hub_ipfs_cid：hub 形状守卫与收尾
# ----------------------------------------------------------------------


def test_registry_hub_ipfs_cid_hubs_not_list_returns_empty():
    """索引缓存 hubs 非列表：查 CID 返回空串。

    注：hubs 取不可迭代的 123（不用字符串：字符串可迭代、逐字符都会
    被“非 dict 跳过”，丢掉 isinstance 检查后行为不变，探针抓不到）。
    """
    adapter, _ = _build_adapter()
    adapter._registry_cache = {"hubs": 123}

    assert adapter._registry_hub_ipfs_cid(URL) == ""


def test_registry_hub_ipfs_cid_skips_non_dict_hub():
    """hub 非 dict：跳过，继续匹配后面的 hub。"""
    adapter, _ = _build_adapter()
    adapter._registry_cache = {
        "hubs": ["not-a-dict", {"manifest_url": URL, "ipfs_cid": CID_V0}]
    }

    assert adapter._registry_hub_ipfs_cid(URL) == CID_V0


def test_registry_hub_ipfs_cid_skips_non_str_manifest_url():
    """hub manifest_url 非字符串：跳过，继续匹配后面的 hub。"""
    adapter, _ = _build_adapter()
    adapter._registry_cache = {
        "hubs": [
            {"manifest_url": 123, "ipfs_cid": CID_V0},
            {"manifest_url": URL, "ipfs_cid": CID_V0},
        ]
    }

    assert adapter._registry_hub_ipfs_cid(URL) == CID_V0


def test_registry_hub_ipfs_cid_skips_mismatched_manifest_url():
    """hub manifest_url 不匹配：跳过，继续匹配后面的 hub。"""
    adapter, _ = _build_adapter()
    adapter._registry_cache = {
        "hubs": [
            {"manifest_url": OTHER_URL, "ipfs_cid": CID_V0},
            {"manifest_url": URL, "ipfs_cid": CID_V0},
        ]
    }

    assert adapter._registry_hub_ipfs_cid(URL) == CID_V0


def test_registry_hub_ipfs_cid_no_matching_hub_returns_empty():
    """没有任何 hub 匹配：循环走完返回空串（不抛异常）。"""
    adapter, _ = _build_adapter()
    adapter._registry_cache = {
        "hubs": [{"manifest_url": OTHER_URL, "ipfs_cid": CID_V0}]
    }

    assert adapter._registry_hub_ipfs_cid(URL) == ""


# ----------------------------------------------------------------------
# C. removeRepo：未注入 / 不匹配 / 未删 / 重发异常 / 取 repo_id 异常
# ----------------------------------------------------------------------


def test_remove_repo_without_runtime_config_skips_cleanup_but_refreshes():
    """removeRepo 未注入配置：ADR-636 改报失败，不清理、不刷新冒充成功。"""
    catalog = MagicMock()
    adapter, pool = _build_adapter(catalog=catalog)
    adapter._runtime_config = None
    failed: list[str] = []
    adapter.reposLoadFailed.connect(failed.append)

    adapter.removeRepo(URL)

    adapter._manifest_cache.clear_cache.assert_not_called()
    catalog.remove_repo.assert_not_called()
    assert len(failed) == 1 and failed[0] != ""
    assert pool.started_workers == []


def test_remove_repo_unmatched_repo_keeps_empty_pinned_ref():
    """removeRepo 配置里无此订阅：pinned_ref 保持空串，清主槽。"""
    cache = MagicMock()
    catalog = MagicMock()
    catalog.list_cached.return_value = []
    config = _config_with_repos(
        [_repo(OTHER_URL, "v9.9.9")], remove_source_repo=MagicMock(return_value=True)
    )
    adapter, pool = _build_adapter(catalog=catalog)
    adapter._runtime_config = config
    adapter._manifest_cache = cache

    adapter.removeRepo(URL)

    cache.clear_cache.assert_called_once_with(URL, pinned_ref="")
    catalog.remove_repo.assert_called_once()


def test_remove_repo_not_removed_skips_cleanup():
    """removeRepo 配置返回 False：ADR-636 报失败，不清理、不重发、不刷新。"""
    cache = MagicMock()
    catalog = MagicMock()
    config = _config_with_repos(
        [_repo(URL, "v1.0.0")], remove_source_repo=MagicMock(return_value=False)
    )
    adapter, pool = _build_adapter(catalog=catalog)
    adapter._runtime_config = config
    adapter._manifest_cache = cache
    loaded: list[list[dict]] = []
    adapter.entriesLoaded.connect(loaded.append)

    failed: list[str] = []
    adapter.reposLoadFailed.connect(failed.append)

    adapter.removeRepo(URL)

    cache.clear_cache.assert_not_called()
    catalog.remove_repo.assert_not_called()
    assert loaded == []
    assert len(failed) == 1 and failed[0] != ""
    assert pool.started_workers == []


def test_remove_repo_reemit_failure_is_swallowed():
    """removeRepo 删除后重发快照抛错：吞掉异常，仍刷新列表。"""
    catalog = MagicMock()
    catalog.list_cached.side_effect = RuntimeError("store gone")
    config = _config_with_repos(
        [_repo(URL, "v1.0.0")], remove_source_repo=MagicMock(return_value=True)
    )
    adapter, pool = _build_adapter(catalog=catalog)
    adapter._runtime_config = config

    adapter.removeRepo(URL)  # 不抛异常

    assert len(pool.started_workers) == 1  # refreshRepos 仍排队


def test_remove_repo_repo_id_lookup_error_emits_failure():
    """removeRepo 取 repo_id 抛错：reposLoadFailed“移除订阅失败”。"""
    catalog = MagicMock()
    adapter, pool = _build_adapter(catalog=catalog)
    adapter._federation.repo_id_of_url.side_effect = RuntimeError("lookup boom")
    adapter._runtime_config = _config_with_repos([])
    failed: list[str] = []
    adapter.reposLoadFailed.connect(failed.append)

    adapter.removeRepo(URL)

    assert len(failed) == 1
    assert failed[0].startswith("移除订阅失败：")
    assert pool.started_workers == []


# ----------------------------------------------------------------------
# D. setRepoEnabled / confirmRepoTrust / rejectRepoTrust
# ----------------------------------------------------------------------


def test_set_repo_enabled_without_runtime_config_still_refreshes():
    """setRepoEnabled 未注入配置：ADR-636 报失败，不刷新/物化冒充成功。"""
    catalog = MagicMock()
    adapter, pool = _build_adapter(catalog=catalog)
    adapter._runtime_config = None
    failed: list[str] = []
    adapter.reposLoadFailed.connect(failed.append)

    adapter.setRepoEnabled(URL, True)

    assert len(failed) == 1 and failed[0] != ""
    assert pool.started_workers == []


def test_set_repo_enabled_config_error_emits_failure():
    """setRepoEnabled 写配置抛错：reposLoadFailed“更新订阅失败”。"""
    config = MagicMock()
    config.set_source_repo_enabled.side_effect = RuntimeError("config boom")
    adapter, pool = _build_adapter()
    adapter._runtime_config = config
    failed: list[str] = []
    adapter.reposLoadFailed.connect(failed.append)

    adapter.setRepoEnabled(URL, True)

    assert len(failed) == 1
    assert failed[0].startswith("更新订阅失败：")
    assert pool.started_workers == []


def test_confirm_repo_trust_success_refreshes_and_materializes():
    """confirmRepoTrust 成功：确认信任 + 刷新列表 + 后台物化。"""
    catalog = MagicMock()
    config = MagicMock()
    adapter, pool = _build_adapter(catalog=catalog)
    adapter._runtime_config = config

    adapter.confirmRepoTrust(URL)

    config.confirm_source_repo_trust.assert_called_once_with(URL)
    assert len(pool.started_workers) == 2  # refreshRepos + 物化


def test_confirm_repo_trust_without_runtime_config_still_refreshes():
    """confirmRepoTrust 未注入配置：ADR-636 报失败，不刷新冒充成功。"""
    adapter, pool = _build_adapter()
    adapter._runtime_config = None
    failed: list[str] = []
    adapter.reposLoadFailed.connect(failed.append)

    adapter.confirmRepoTrust(URL)  # 不抛异常

    assert len(failed) == 1 and failed[0] != ""
    assert pool.started_workers == []


def test_confirm_repo_trust_config_error_emits_failure():
    """confirmRepoTrust 确认抛错：reposLoadFailed“确认信任失败”。"""
    config = MagicMock()
    config.confirm_source_repo_trust.side_effect = RuntimeError("trust boom")
    adapter, pool = _build_adapter()
    adapter._runtime_config = config
    failed: list[str] = []
    adapter.reposLoadFailed.connect(failed.append)

    adapter.confirmRepoTrust(URL)

    assert len(failed) == 1
    assert failed[0].startswith("确认信任失败：")
    assert pool.started_workers == []


def test_reject_repo_trust_success_refreshes_and_reemits_cached():
    """rejectRepoTrust 成功：拒绝信任 + 刷新列表 + 重发当前快照。"""
    catalog = MagicMock()
    catalog.list_cached.return_value = [{"entry_id": "e1"}]
    config = MagicMock()
    adapter, pool = _build_adapter(catalog=catalog)
    adapter._runtime_config = config
    loaded: list[list[dict]] = []
    adapter.entriesLoaded.connect(loaded.append)

    adapter.rejectRepoTrust(URL)

    config.reject_source_repo_trust.assert_called_once_with(URL)
    assert len(pool.started_workers) == 1  # refreshRepos
    assert loaded == [[{"entry_id": "e1"}]]


def test_reject_repo_trust_without_runtime_config_still_refreshes():
    """rejectRepoTrust 未注入配置：ADR-636 报失败，不刷新冒充成功。"""
    adapter, pool = _build_adapter()
    adapter._runtime_config = None
    failed: list[str] = []
    adapter.reposLoadFailed.connect(failed.append)

    adapter.rejectRepoTrust(URL)  # 不抛异常

    assert len(failed) == 1 and failed[0] != ""
    assert pool.started_workers == []


def test_reject_repo_trust_config_error_emits_failure():
    """rejectRepoTrust 拒绝抛错：reposLoadFailed“拒绝信任失败”。"""
    config = MagicMock()
    config.reject_source_repo_trust.side_effect = RuntimeError("reject boom")
    adapter, pool = _build_adapter()
    adapter._runtime_config = config
    failed: list[str] = []
    adapter.reposLoadFailed.connect(failed.append)

    adapter.rejectRepoTrust(URL)

    assert len(failed) == 1
    assert failed[0].startswith("拒绝信任失败：")
    assert pool.started_workers == []


# ----------------------------------------------------------------------
# E. _emit_cached_entries：读快照异常
# ----------------------------------------------------------------------


def test_emit_cached_entries_read_error_is_swallowed():
    """_emit_cached_entries 读快照抛错：只记日志，不发信号、不抛异常。"""
    catalog = MagicMock()
    catalog.list_cached.side_effect = RuntimeError("store boom")
    adapter, _ = _build_adapter(catalog=catalog)
    loaded: list[list[dict]] = []
    adapter.entriesLoaded.connect(loaded.append)

    adapter._emit_cached_entries()  # 不抛异常

    assert loaded == []


# ----------------------------------------------------------------------
# F. refreshRepo / repos 加载回调 / loading 标记
# ----------------------------------------------------------------------


def test_refresh_repo_empty_url_returns_without_worker():
    """refreshRepo("")：ADR-636 报失败，不置 loading、不启动 worker。"""
    adapter, pool = _build_adapter()
    failed: list[str] = []
    adapter.reposLoadFailed.connect(failed.append)

    adapter.refreshRepo("   ")

    assert adapter.repos_loading is False
    assert len(failed) == 1 and failed[0] != ""
    assert pool.started_workers == []


def test_refresh_repo_empty_config_repos_skips_manifest_refresh():
    """refreshRepo 配置里无订阅：循环零次，直接返回联邦列表。"""
    config = _config_with_repos([])
    federation = MagicMock()
    federation.list_repos.return_value = [{"url": URL}]
    adapter, pool = _build_adapter()
    adapter._runtime_config = config
    adapter._federation = federation
    changed: list[list[dict]] = []
    adapter.reposChanged.connect(changed.append)

    adapter.refreshRepo(URL)
    assert adapter.repos_loading is True
    pool.started_workers[0].run()

    adapter._manifest_cache.refresh_manifest.assert_not_called()
    assert changed == [[{"url": URL}]]
    assert adapter.repos_loading is False


def test_refresh_repo_unmatched_repo_skips_manifest_refresh():
    """refreshRepo 配置里只有不匹配的订阅：不刷新任何 manifest。"""
    config = _config_with_repos([_repo(OTHER_URL)])
    federation = MagicMock()
    federation.list_repos.return_value = []
    adapter, pool = _build_adapter()
    adapter._runtime_config = config
    adapter._federation = federation

    adapter.refreshRepo(URL)
    pool.started_workers[0].run()

    adapter._manifest_cache.refresh_manifest.assert_not_called()


def test_on_repos_load_failed_emits_and_clears_loading():
    """_on_repos_load_failed：清 loading 并发失败信号。"""
    adapter, _ = _build_adapter()
    adapter._set_repos_loading(True)
    failed: list[str] = []
    adapter.reposLoadFailed.connect(failed.append)

    adapter._on_repos_load_failed("list boom")

    assert adapter.repos_loading is False
    assert failed == ["list boom"]


def test_set_repos_loading_same_value_emits_nothing():
    """_set_repos_loading 设为当前值：不发 reposLoadingChanged。"""
    adapter, _ = _build_adapter()
    changed: list[None] = []
    adapter.reposLoadingChanged.connect(lambda: changed.append(None))

    adapter._set_repos_loading(False)
    assert changed == []
    adapter._set_repos_loading(True)
    assert len(changed) == 1
    adapter._set_repos_loading(True)
    assert len(changed) == 1


def test_repos_loading_property_reflects_state():
    """repos_loading 属性：如实反映当前加载态。"""
    adapter, _ = _build_adapter()
    assert adapter.repos_loading is False
    adapter._set_repos_loading(True)
    assert adapter.repos_loading is True


# ----------------------------------------------------------------------
# G. 注册表索引：已加载守卫 / fetcher=None / claims 形状 / 注认领
# ----------------------------------------------------------------------


def test_refresh_registry_index_while_loading_returns():
    """refreshRegistryIndex 加载中再次调用：直接返回，不叠加 worker。"""
    adapter, pool = _build_adapter()
    adapter._set_registry_loading(True)

    adapter.refreshRegistryIndex()

    assert pool.started_workers == []


def test_refresh_registry_index_without_fetcher_uses_stdlib_fetch(monkeypatch):
    """refreshRegistryIndex 未注入 fetcher：_load 走 fetch_json=None 分支。"""
    from src.backend.ott_sdk.registry import RegistryIndex

    index = RegistryIndex(
        registry_id="test",
        name="test-registry",
        updated_at="2026-12-02T00:00:00Z",
        hubs=(),
        trust_required=False,
        signature_status="unsigned",
        claims=(),
    )
    seen: dict = {}

    def _fake_fetch_index(url, fetch_json=None):
        seen["fetch_json"] = fetch_json
        return index

    monkeypatch.setattr(adapter_mod, "fetch_registry_index", _fake_fetch_index)
    adapter, pool = _build_adapter()  # registry_fetcher=None
    loaded: list[dict] = []
    adapter.registryIndexLoaded.connect(loaded.append)

    adapter.refreshRegistryIndex()
    pool.started_workers[0].run()

    assert seen["fetch_json"] is None
    assert len(loaded) == 1
    assert loaded[0]["registry_id"] == "test"


def test_claims_lookup_claims_not_list_returns_empty():
    """_claims_lookup：缓存 claims 非列表 → 空查找，条目原样返回。"""
    adapter, _ = _build_adapter()
    adapter._registry_cache = {"claims": "not-a-list"}
    entries = [{"_repo_id": "r1", "_source_id": "s1"}]

    assert adapter._annotate_claims(entries) is entries


def test_annotate_claims_keeps_non_dict_entry_and_annotates_match():
    """_annotate_claims：非 dict 条目原样保留，匹配条目注上认领人。"""
    adapter, _ = _build_adapter()
    adapter._registry_cache = {
        "claims": [{"repo_id": "r1", "source_id": "s1", "claimed_by": "alice"}]
    }
    original = {"_repo_id": "r1", "_source_id": "s1"}
    entries = ["raw-string", original]

    annotated = adapter._annotate_claims(entries)

    assert annotated[0] == "raw-string"
    assert annotated[1] == {
        "_repo_id": "r1",
        "_source_id": "s1",
        "_claimed_by": "alice",
    }
    assert original == {"_repo_id": "r1", "_source_id": "s1"}  # 原 dict 不被污染


def test_registry_loading_property_reflects_state():
    """registry_loading 属性：如实反映当前加载态。"""
    adapter, _ = _build_adapter()
    assert adapter.registry_loading is False
    adapter._set_registry_loading(True)
    assert adapter.registry_loading is True


# ----------------------------------------------------------------------
# H. _sync_subscribed_ipfs_cids：未注入 / hub 形状守卫
# ----------------------------------------------------------------------


def test_sync_subscribed_ipfs_cids_without_runtime_config_returns():
    """_sync_subscribed_ipfs_cids 未注入配置：直接返回，不碰 payload。"""
    adapter, _ = _build_adapter()
    adapter._runtime_config = None

    adapter._sync_subscribed_ipfs_cids(
        {"hubs": [{"manifest_url": URL, "ipfs_cid": CID_V0}]}
    )  # 不抛异常


def test_sync_subscribed_ipfs_cids_skips_non_dict_hub():
    """_sync_subscribed_ipfs_cids：hub 非 dict 跳过，只同步合法 hub。"""
    config = MagicMock()
    adapter, _ = _build_adapter()
    adapter._runtime_config = config

    adapter._sync_subscribed_ipfs_cids(
        {"hubs": ["not-a-dict", {"manifest_url": URL, "ipfs_cid": CID_V0}]}
    )

    config.set_source_repo_ipfs_cid.assert_called_once_with(URL, CID_V0)


def test_sync_subscribed_ipfs_cids_skips_bad_manifest_url():
    """_sync_subscribed_ipfs_cids：manifest_url 非字符串/空串跳过。"""
    config = MagicMock()
    adapter, _ = _build_adapter()
    adapter._runtime_config = config

    adapter._sync_subscribed_ipfs_cids(
        {
            "hubs": [
                {"manifest_url": 123, "ipfs_cid": CID_V0},
                {"manifest_url": "   ", "ipfs_cid": CID_V0},
                {"manifest_url": URL, "ipfs_cid": CID_V0},
            ]
        }
    )

    config.set_source_repo_ipfs_cid.assert_called_once_with(URL, CID_V0)


# ----------------------------------------------------------------------
# I. loadFederatedEntries / _revalidate_entries：异常与 catalog=None
# ----------------------------------------------------------------------


def test_load_federated_entries_read_error_emits_failure():
    """loadFederatedEntries 读快照抛错：发“读取缓存条目失败”，不排 revalidate。"""
    catalog = MagicMock()
    catalog.list_cached.side_effect = RuntimeError("store boom")
    adapter, pool = _build_adapter(catalog=catalog)
    failed: list[str] = []
    adapter.entriesLoadFailed.connect(failed.append)

    adapter.loadFederatedEntries()

    assert failed == ["读取缓存条目失败"]
    assert pool.started_workers == []


def test_revalidate_entries_without_catalog_falls_back_to_federation():
    """_revalidate_entries 未装配 catalog：走 federation 全量列表。"""
    federation = MagicMock()
    federation.list_all_entries.return_value = [{"entry_id": "x"}]
    adapter, pool = _build_adapter(catalog=None)
    adapter._federation = federation
    loaded: list[list[dict]] = []
    adapter.entriesLoaded.connect(loaded.append)

    adapter._revalidate_entries()
    assert adapter._entries_revalidating is True
    pool.started_workers[0].run()

    assert loaded == [[{"entry_id": "x"}]]
    assert adapter._entries_revalidating is False


# ----------------------------------------------------------------------
# J. 刷新序号守卫 / revalidate 超时表守卫
# ----------------------------------------------------------------------


def test_clear_refreshing_repo_if_seq_mismatch_keeps_marker():
    """_clear_refreshing_repo_if 序号不匹配：旧 worker 不清新一轮标记。"""
    adapter, _ = _build_adapter()
    adapter._refreshing_repo_seq = 5
    adapter._set_refreshing_repo("repo-1")

    adapter._clear_refreshing_repo_if(4)
    assert adapter.refreshing_repo == "repo-1"

    adapter._clear_refreshing_repo_if(5)
    assert adapter.refreshing_repo == ""


def test_stop_revalidate_timeout_if_idle_keeps_timer_while_running(monkeypatch):
    """_stop_revalidate_timeout_if_idle：revalidate 进行中不停车。

    注：无事件循环的测试线程里 QTimer.start() 不真正激活（Qt 警告
    "Timers can only be used with threads started with QThread"），
    故不断言 isActive()，改记 stop() 调用：进行中不停、结束后停。
    """
    catalog = MagicMock()
    adapter, pool = _build_adapter(catalog=catalog)
    stops: list[None] = []
    monkeypatch.setattr(adapter._revalidate_timer, "stop", lambda: stops.append(None))

    adapter._revalidate_entries()
    adapter._stop_revalidate_timeout_if_idle()
    assert stops == []  # 进行中不停车

    adapter._on_entries_revalidate_failed("boom")
    assert len(stops) == 1  # 失败后停表


# ----------------------------------------------------------------------
# K. refreshing authority 集合：增 / 删 / 清 / 属性
# ----------------------------------------------------------------------


def test_set_refreshing_authority_non_empty_begins_and_empty_clears_all():
    """_set_refreshing_authority：非空进集合，空串清空全部。"""
    adapter, _ = _build_adapter()
    authority_changed: list[str] = []
    authorities_changed: list[None] = []
    adapter.refreshingAuthorityChanged.connect(
        lambda: authority_changed.append(adapter.refreshing_authority)
    )
    adapter.refreshingAuthoritiesChanged.connect(
        lambda: authorities_changed.append(None)
    )

    adapter._set_refreshing_authority("a1")
    assert adapter.refreshing_authority == "a1"
    assert adapter.refreshing_authorities == ["a1"]
    assert authority_changed == ["a1"]
    assert len(authorities_changed) == 1

    adapter._set_refreshing_authority("")
    assert adapter.refreshing_authority == ""
    assert adapter.refreshing_authorities == []
    assert authority_changed == ["a1", ""]
    assert len(authorities_changed) == 2


def test_begin_refreshing_authority_empty_returns():
    """_begin_refreshing_authority("")：直接返回，集合不变。"""
    adapter, _ = _build_adapter()

    adapter._begin_refreshing_authority("", 1)

    assert adapter.refreshing_authorities == []
    assert adapter.refreshing_authority == ""


def test_begin_refreshing_authority_twice_updates_seq_without_reemit():
    """同一 authority 再次 begin：不重复发集合信号，只更新序号。"""
    adapter, _ = _build_adapter()
    authority_changed: list[str] = []
    authorities_changed: list[None] = []
    adapter.refreshingAuthorityChanged.connect(
        lambda: authority_changed.append(adapter.refreshing_authority)
    )
    adapter.refreshingAuthoritiesChanged.connect(
        lambda: authorities_changed.append(None)
    )

    adapter._begin_refreshing_authority("a1", 1)
    adapter._begin_refreshing_authority("a1", 2)

    assert len(authorities_changed) == 1  # 第二次 changed=False，不重发
    assert len(authority_changed) == 1  # singular 已是 a1，不重发
    # 序号已更新为 2：旧序号清不掉，新序号清得掉
    adapter._end_refreshing_authority("a1", 1)
    assert adapter.refreshing_authorities == ["a1"]
    adapter._end_refreshing_authority("a1", 2)
    assert adapter.refreshing_authorities == []


def test_end_refreshing_authority_unknown_returns():
    """_end_refreshing_authority 未在集合中：直接返回，不发信号。"""
    adapter, _ = _build_adapter()
    changed: list[None] = []
    adapter.refreshingAuthoritiesChanged.connect(lambda: changed.append(None))

    adapter._end_refreshing_authority("ghost", 1)

    assert changed == []
    assert adapter.refreshing_authorities == []


def test_end_refreshing_authority_seq_mismatch_keeps_marker():
    """_end_refreshing_authority 序号不匹配：旧 worker 不清新一轮标记。"""
    adapter, _ = _build_adapter()
    adapter._begin_refreshing_authority("a1", 7)

    adapter._end_refreshing_authority("a1", 6)

    assert adapter.refreshing_authorities == ["a1"]
    assert adapter.refreshing_authority == "a1"


def test_clear_all_refreshing_authorities_emits_both_signals():
    """_clear_all_refreshing_authorities：清空集合与 singular，各发一信号。"""
    adapter, _ = _build_adapter()
    authority_changed: list[str] = []
    authorities_changed: list[None] = []
    adapter.refreshingAuthorityChanged.connect(
        lambda: authority_changed.append(adapter.refreshing_authority)
    )
    adapter.refreshingAuthoritiesChanged.connect(
        lambda: authorities_changed.append(None)
    )
    adapter._begin_refreshing_authority("a1", 1)
    adapter._begin_refreshing_authority("a2", 2)
    assert adapter.refreshing_authorities == ["a1", "a2"]

    adapter._clear_all_refreshing_authorities()

    assert adapter.refreshing_authorities == []
    assert adapter.refreshing_authority == ""
    assert authority_changed[-1] == ""
    assert len(authorities_changed) == 3  # a1、a2 各一次 + 清空一次


def test_refreshing_authorities_property_returns_copy():
    """refreshing_authorities 属性：返回副本，改动不影响内部集合。"""
    adapter, _ = _build_adapter()
    adapter._begin_refreshing_authority("a1", 1)

    snapshot = adapter.refreshing_authorities
    snapshot.append("forged")

    assert adapter.refreshing_authorities == ["a1"]


# ----------------------------------------------------------------------
# L. 源/repo 级刷新失败回调与空值守卫
# ----------------------------------------------------------------------


def test_on_source_entries_refresh_failed_emits_source_status_only():
    """源级刷新失败：只发源状态，不盖整列表；按序号清动画标记。"""
    adapter, _ = _build_adapter()
    adapter._begin_refreshing_authority("a1", 3)
    statuses: list[tuple] = []
    adapter.sourceStatusChanged.connect(
        lambda authority, status: statuses.append((authority, status))
    )
    failed: list[str] = []
    adapter.entriesLoadFailed.connect(failed.append)

    adapter._on_source_entries_refresh_failed(3, "a1", "net down")

    assert len(statuses) == 1
    assert statuses[0][0] == "a1"
    assert statuses[0][1]["state"] == "failed"
    assert statuses[0][1]["message"] == "net down"
    assert isinstance(statuses[0][1]["checked_at"], float)
    assert failed == []  # 不发射全局失败
    assert adapter.refreshing_authorities == []


def test_refresh_source_entries_empty_authority_returns():
    """refreshSourceEntries("")：直接返回，不启动 worker。"""
    adapter, pool = _build_adapter()

    adapter.refreshSourceEntries("")

    assert pool.started_workers == []


def test_refresh_repo_entries_empty_repo_id_returns():
    """refreshRepoEntries("")：直接返回，不启动 worker。"""
    adapter, pool = _build_adapter()

    adapter.refreshRepoEntries("")

    assert pool.started_workers == []


def test_refresh_all_sources_while_loading_returns():
    """refreshAllSources 列表加载中再次调用：直接返回，不叠加 worker。"""
    adapter, pool = _build_adapter()
    adapter._set_entries_loading(True)

    adapter.refreshAllSources()

    assert pool.started_workers == []


# ----------------------------------------------------------------------
# M. source_statuses：未装配 / 读失败
# ----------------------------------------------------------------------


def test_source_statuses_without_catalog_returns_empty(monkeypatch):
    """source_statuses 未装配 catalog：返回空 dict，且不记读失败日志。

    注：显式守卫的可观测点就是这条日志——try/except 本身已兜底
    （None 调方法抛 AttributeError 也会返回 {}），丢掉守卫后行为
    上只多一条“读取源状态失败”警告；故此处断言日志未被调用。
    """
    adapter, _ = _build_adapter(catalog=None)
    warnings: list[str] = []
    monkeypatch.setattr(adapter_mod, "log_warning", warnings.append)

    assert adapter.source_statuses == {}
    assert warnings == []


def test_source_statuses_read_error_returns_empty():
    """source_statuses 读快照抛错：只记日志，返回空 dict。"""
    catalog = MagicMock()
    catalog.list_source_statuses.side_effect = RuntimeError("status boom")
    adapter, _ = _build_adapter(catalog=catalog)

    assert adapter.source_statuses == {}


# ----------------------------------------------------------------------
# N. 全量复核补遗：setRepoPinnedRef 异常 / _sync hubs 形状 /
#    _revalidate catalog 路径 / 非字符串 CID 短路弧
# ----------------------------------------------------------------------


def test_set_repo_pinned_ref_config_error_emits_failure():
    """setRepoPinnedRef 写配置抛错：reposLoadFailed“设置钉扎失败”。"""
    config = MagicMock()
    config.set_source_repo_pinned_ref.side_effect = RuntimeError("pin boom")
    adapter, pool = _build_adapter()
    adapter._runtime_config = config
    failed: list[str] = []
    adapter.reposLoadFailed.connect(failed.append)

    adapter.setRepoPinnedRef(URL, "v1.2.3")

    assert len(failed) == 1
    assert failed[0].startswith("设置钉扎失败：")
    assert pool.started_workers == []


def test_sync_subscribed_ipfs_cids_hubs_not_list_returns():
    """_sync_subscribed_ipfs_cids：payload hubs 非列表 → 直接返回。

    注：hubs 取不可迭代的 123（不用字符串：字符串可迭代、逐字符都会
    被“非 dict 跳过”，丢掉 isinstance 检查后行为不变，探针抓不到）。
    """
    config = MagicMock()
    adapter, _ = _build_adapter()
    adapter._runtime_config = config

    adapter._sync_subscribed_ipfs_cids({"hubs": 123})

    config.set_source_repo_ipfs_cid.assert_not_called()


def test_revalidate_entries_with_catalog_refreshes_and_lists():
    """_revalidate_entries 已装配 catalog：走 refresh_and_list_all。"""
    catalog = MagicMock()
    catalog.refresh_and_list_all.return_value = [{"entry_id": "x"}]
    adapter, pool = _build_adapter(catalog=catalog)
    loaded: list[list[dict]] = []
    adapter.entriesLoaded.connect(loaded.append)

    adapter._revalidate_entries()
    assert adapter._entries_revalidating is True
    pool.started_workers[0].run()

    catalog.refresh_and_list_all.assert_called_once_with()
    assert loaded == [[{"entry_id": "x"}]]
    assert adapter._entries_revalidating is False


def test_registry_hub_ipfs_cid_non_str_cid_returns_empty():
    """_registry_hub_ipfs_cid：匹配 hub 的 CID 非字符串 → 空串。

    锁死 `isinstance(cid, str) and ...` 的短路弧（非字符串不进校验）。
    """
    adapter, _ = _build_adapter()
    adapter._registry_cache = {"hubs": [{"manifest_url": URL, "ipfs_cid": 123}]}

    assert adapter._registry_hub_ipfs_cid(URL) == ""


def test_sync_subscribed_ipfs_cids_non_str_cid_skipped():
    """_sync_subscribed_ipfs_cids：hub 的 CID 非字符串 → 跳过不写配置。

    锁死 `not isinstance(cid, str) or ...` 的短路弧。
    """
    config = MagicMock()
    adapter, _ = _build_adapter()
    adapter._runtime_config = config

    adapter._sync_subscribed_ipfs_cids(
        {"hubs": [{"manifest_url": URL, "ipfs_cid": 123}]}
    )

    config.set_source_repo_ipfs_cid.assert_not_called()
