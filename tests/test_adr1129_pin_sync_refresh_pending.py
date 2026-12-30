"""钉扎同步回写与刷新补刷（ADR-1129）。

ADR-1127 的 PR #55 一组事件 Linux/macOS 红：
ui_probe 场景钉扎 v1.2.3 后等清除按钮可见
15 秒超时，同 head 另一组事件全绿。根因两
处竞态：钉扎写盘后只靠 refreshRepos 联网
摘要回包更新弹窗状态；且 refreshRepos 在
加载中直接 return——在飞摘要可能读的是变
更前配置，请求被吞后无人补刷，清除按钮
永不出现。修复：钉扎成功同步回写缓存摘
要并 emit；加载中到达的刷新记 pending，
回包（成败）后补刷一次。
"""

from unittest.mock import MagicMock

from src.backend.presentation.adapters.registry_adapter import RegistryAdapter

_URL = "https://raw.githubusercontent.com/a/b/main/m.json"


class _DummyThreadPool:
    def __init__(self):
        self.started_workers = []

    def start(self, worker):
        self.started_workers.append(worker)


def _build_adapter():
    adapter = RegistryAdapter(MagicMock(), MagicMock(), catalog=MagicMock())
    pool = _DummyThreadPool()
    adapter._thread_pool = pool
    return adapter, pool


def test_pin_success_emits_patched_cache_synchronously():
    adapter, _ = _build_adapter()
    adapter._runtime_config = MagicMock()
    adapter._runtime_config.set_source_repo_pinned_ref.return_value = True
    adapter._materialize_repo_async = lambda url: None
    adapter.refreshRepos = lambda: None
    adapter._repos_cache = [{"url": _URL, "pinned_ref": ""}]
    emitted = []
    adapter.reposChanged.connect(emitted.append)

    adapter.setRepoPinnedRef(_URL, "v1.2.3")

    assert emitted == [[{"url": _URL, "pinned_ref": "v1.2.3"}]]
    # emit 深拷贝：改接收方不污染缓存
    emitted[0][0]["pinned_ref"] = "mutated"
    assert adapter._repos_cache[0]["pinned_ref"] == "v1.2.3"


def test_pin_clear_emits_empty_ref():
    adapter, _ = _build_adapter()
    adapter._runtime_config = MagicMock()
    adapter._runtime_config.set_source_repo_pinned_ref.return_value = True
    adapter._materialize_repo_async = lambda url: None
    adapter.refreshRepos = lambda: None
    adapter._repos_cache = [{"url": _URL, "pinned_ref": "v1.2.3"}]
    emitted = []
    adapter.reposChanged.connect(emitted.append)

    adapter.setRepoPinnedRef(_URL, "")

    assert emitted == [[{"url": _URL, "pinned_ref": ""}]]


def test_pin_without_cached_entry_does_not_emit():
    adapter, _ = _build_adapter()
    adapter._runtime_config = MagicMock()
    adapter._runtime_config.set_source_repo_pinned_ref.return_value = True
    adapter._materialize_repo_async = lambda url: None
    refreshed = []
    adapter.refreshRepos = lambda: refreshed.append(True)
    adapter._repos_cache = [{"url": "https://example.com/other.json"}]
    emitted = []
    adapter.reposChanged.connect(emitted.append)

    adapter.setRepoPinnedRef(_URL, "v1.2.3")

    assert emitted == []
    assert refreshed == [True]


def test_refresh_while_loading_is_pending_not_swallowed():
    adapter, pool = _build_adapter()
    adapter.refreshRepos()
    assert len(pool.started_workers) == 1
    # 加载中再请求：不叠 worker，但记 pending
    adapter.refreshRepos()
    adapter.refreshRepos()
    assert len(pool.started_workers) == 1
    assert adapter._repos_refresh_pending is True
    # 回包后补刷一次，pending 清掉
    adapter._on_repos_loaded([{"url": _URL, "pinned_ref": "v1.2.3"}])
    assert adapter._repos_refresh_pending is False
    assert len(pool.started_workers) == 2
    assert adapter._repos_loading is True


def test_pending_drained_after_failure_too():
    adapter, pool = _build_adapter()
    adapter.refreshRepos()
    adapter.refreshRepos()
    assert adapter._repos_refresh_pending is True
    adapter._on_repos_load_failed("网络超时")
    assert adapter._repos_refresh_pending is False
    assert len(pool.started_workers) == 2


def test_no_pending_no_extra_refresh():
    adapter, pool = _build_adapter()
    adapter.refreshRepos()
    adapter._on_repos_loaded([])
    assert len(pool.started_workers) == 1
    assert adapter._repos_loading is False
