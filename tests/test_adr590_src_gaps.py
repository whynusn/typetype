"""ADR-590: local_article_adapter.py 剩余单点盲区目标测试收口。

生产代码零改动；只锁 local_article_adapter.py 的剩余分支。
缺口来源：ADR-589 轮全量覆盖报告（local_article_adapter.py 58%，61 缺失 /
5 未走完弧）。分组：A _set_loading 无变化分支、B 直通方法、C 代际守卫、
D 加载中守卫、E deleteArticle、F renameArticle、G 预览缓存命中与驱逐、
H 预览断开旧 worker、I _on_preview_loaded、J _on_preview_failed。
"""

from types import SimpleNamespace
from unittest.mock import MagicMock

from src.backend.models.dto.local_article import (
    LocalArticleCatalogItem,
    LocalArticleSegment,
)
from src.backend.presentation.adapters.local_article_adapter import (
    LocalArticleAdapter,
)


class DummyThreadPool:
    def __init__(self) -> None:
        self.started_workers = []

    def start(self, worker) -> None:
        self.started_workers.append(worker)


def _build_adapter():
    gateway = MagicMock()
    usecase = MagicMock()
    adapter = LocalArticleAdapter(gateway=gateway, load_segment_usecase=usecase)
    pool = DummyThreadPool()
    adapter._thread_pool = pool
    return adapter, gateway, usecase, pool


def _catalog_item(article_id="a1", title="长文"):
    return LocalArticleCatalogItem(
        article_id=article_id,
        title=title,
        path=f"/tmp/{article_id}.txt",
        char_count=123,
        modified_timestamp=1710000000.0,
    )


def _segment(article_id="a1", content="片段内容"):
    return LocalArticleSegment(
        article_id=article_id,
        title="长文",
        content=content,
        index=2,
        total=5,
    )


def _run_preview(adapter, pool, article_id, content):
    """走一遍预览 worker：gateway 返回 content，运行 worker，返回发射内容。"""
    gateway = adapter._gateway
    gateway.load_content.return_value = content
    emitted: list[str] = []
    adapter.localArticlePreviewLoaded.connect(emitted.append)
    before = len(pool.started_workers)
    adapter.loadLocalArticlePreview(article_id)
    assert len(pool.started_workers) == before + 1
    pool.started_workers[-1].run()
    return emitted


# ---------------------------------------------------------------- A _set_loading


def test_set_loading_noop_when_unchanged_emits_nothing():
    adapter, _, _, _ = _build_adapter()
    states: list[bool] = []
    adapter.localArticleLoadingChanged.connect(
        lambda: states.append(adapter.local_article_loading)
    )

    adapter._set_loading(False)  # 已是 False：无变化分支（45->exit）
    assert states == []

    adapter._set_loading(True)
    assert states == [True]
    adapter._set_loading(True)  # 已是 True：再次无变化
    assert states == [True]

    adapter._set_loading(False)
    assert states == [True, False]


# ---------------------------------------------------------------- B 直通方法


def test_get_full_article_content_delegates_to_gateway():
    adapter, gateway, _, _ = _build_adapter()
    gateway.load_content.return_value = "全文内容"

    assert adapter.get_full_article_content("a1") == "全文内容"
    gateway.load_content.assert_called_once_with("a1")


def test_get_article_title_delegates_to_gateway():
    adapter, gateway, _, _ = _build_adapter()
    gateway.get_article.return_value = SimpleNamespace(title="标题")

    assert adapter.get_article_title("a1") == "标题"
    gateway.get_article.assert_called_once_with("a1")


def test_resolve_article_path_delegates_to_gateway():
    adapter, gateway, _, _ = _build_adapter()
    gateway.resolve_article_path.side_effect = ["/tmp/a1.txt", None]

    assert adapter.resolve_article_path("a1") == "/tmp/a1.txt"
    assert adapter.resolve_article_path("missing") is None
    assert gateway.resolve_article_path.call_count == 2


# ---------------------------------------------------------------- C 代际守卫


def test_on_articles_loaded_stale_generation_is_ignored():
    adapter, _, _, _ = _build_adapter()
    loaded: list[list[dict]] = []
    adapter.localArticlesLoaded.connect(loaded.append)

    # ADR-718：目录回包清洗——身份字段不全的条目丢弃，计数钳界。
    item = {"articleId": "a1", "title": "标题", "path": "/tmp/a1.txt"}
    adapter._on_articles_loaded(999, [item])  # 陈旧代际
    assert loaded == []

    gen = adapter._next_request_generation()
    adapter._on_articles_loaded(gen, [item])
    assert loaded == [
        [
            {
                "articleId": "a1",
                "title": "标题",
                "path": "/tmp/a1.txt",
                "charCount": 0,
                "modifiedTimestamp": 0.0,
                "isBundled": False,
            }
        ]
    ]


def test_on_articles_load_failed_stale_generation_is_ignored():
    adapter, _, _, _ = _build_adapter()
    failures: list[str] = []
    adapter.localArticlesLoadFailed.connect(failures.append)

    adapter._on_articles_load_failed(999, "旧失败")
    assert failures == []

    gen = adapter._next_request_generation()
    adapter._on_articles_load_failed(gen, "新失败")
    assert failures == ["新失败"]


def test_on_segment_load_failed_stale_and_current_generation():
    adapter, _, _, _ = _build_adapter()
    failures: list[str] = []
    adapter.localArticleSegmentLoadFailed.connect(failures.append)

    adapter._on_segment_load_failed(999, "旧失败")
    assert failures == []

    gen = adapter._next_request_generation()
    adapter._on_segment_load_failed(gen, "新失败")
    assert failures == ["新失败"]


# ---------------------------------------------------------------- D 加载中守卫


def test_load_local_articles_ignored_while_loading():
    adapter, gateway, _, pool = _build_adapter()
    gateway.list_articles.return_value = [_catalog_item()]

    adapter.loadLocalArticles()
    adapter.loadLocalArticles()  # 加载中：直接返回，不再入队
    assert len(pool.started_workers) == 1

    pool.started_workers[0].run()
    assert adapter.local_article_loading is False

    adapter.loadLocalArticles()  # 空闲后可再次入队
    assert len(pool.started_workers) == 2


def test_load_local_article_segment_ignored_while_loading():
    adapter, _, usecase, pool = _build_adapter()
    usecase.load_segment.return_value = _segment()

    adapter.loadLocalArticleSegment("a1", 1, 500)
    adapter.loadLocalArticleSegment("a1", 2, 500)  # 加载中：直接返回
    assert len(pool.started_workers) == 1

    pool.started_workers[0].run()
    adapter.loadLocalArticleSegment("a1", 2, 500)
    assert len(pool.started_workers) == 2


# ---------------------------------------------------------------- E deleteArticle


def test_delete_article_success_emits_true():
    adapter, gateway, _, pool = _build_adapter()
    gateway.delete_article.return_value = True
    deleted: list[tuple[bool, str]] = []
    adapter.localArticleDeleted.connect(lambda ok, msg: deleted.append((ok, msg)))

    adapter.deleteArticle("a1")
    assert len(pool.started_workers) == 1
    assert adapter.local_article_loading is False  # 删除不占用加载态
    pool.started_workers[0].run()

    gateway.delete_article.assert_called_once_with("a1")
    assert deleted == [(True, "文章已删除")]


def test_delete_article_failure_emits_false_with_prefix():
    adapter, gateway, _, pool = _build_adapter()
    gateway.delete_article.side_effect = RuntimeError("boom")
    deleted: list[tuple[bool, str]] = []
    adapter.localArticleDeleted.connect(lambda ok, msg: deleted.append((ok, msg)))

    adapter.deleteArticle("a1")
    pool.started_workers[0].run()

    assert deleted == [(False, "删除文章失败：操作未完成，请稍后重试")]  # ADR-638


def test_delete_article_failure_when_gateway_returns_false():
    # ADR-634: gateway 返回 False 是删除未成功，发失败不再冒充成功。
    adapter, gateway, _, pool = _build_adapter()
    gateway.delete_article.return_value = False
    deleted: list[tuple[bool, str]] = []
    adapter.localArticleDeleted.connect(lambda ok, msg: deleted.append((ok, msg)))

    adapter.deleteArticle("a1")
    pool.started_workers[0].run()

    assert len(deleted) == 1
    assert deleted[0][0] is False and deleted[0][1] != ""


# ---------------------------------------------------------------- F renameArticle


def test_rename_article_success_emits_true():
    adapter, gateway, _, pool = _build_adapter()
    gateway.rename_article.return_value = True
    renamed: list[tuple[bool, str]] = []
    adapter.localArticleRenamed.connect(lambda ok, msg: renamed.append((ok, msg)))

    adapter.renameArticle("a1", "新标题")
    assert len(pool.started_workers) == 1
    assert adapter.local_article_loading is False  # 重命名不占用加载态
    pool.started_workers[0].run()

    gateway.rename_article.assert_called_once_with("a1", "新标题")
    assert renamed == [(True, "重命名成功")]


def test_rename_article_failure_emits_false_with_prefix():
    adapter, gateway, _, pool = _build_adapter()
    gateway.rename_article.side_effect = RuntimeError("boom")
    renamed: list[tuple[bool, str]] = []
    adapter.localArticleRenamed.connect(lambda ok, msg: renamed.append((ok, msg)))

    adapter.renameArticle("a1", "新标题")
    pool.started_workers[0].run()

    assert renamed == [(False, "重命名失败：操作未完成，请稍后重试")]  # ADR-638


# ---------------------------------------------------------------- G 预览缓存


def test_preview_cache_hit_emits_synchronously_without_worker():
    adapter, gateway, _, pool = _build_adapter()
    gateway.load_content.return_value = "全文内容"

    assert _run_preview(adapter, pool, "a1", "全文内容") == ["全文内容"]
    assert adapter._preview_cache == {"a1": "全文内容"}

    emitted: list[str] = []
    adapter.localArticlePreviewLoaded.connect(emitted.append)
    before = len(pool.started_workers)
    adapter.loadLocalArticlePreview("a1")  # 缓存命中：同步发射，不入队
    assert emitted == ["全文内容"]
    assert len(pool.started_workers) == before


def test_preview_cache_hit_moves_entry_to_end_for_eviction():
    adapter, _, _, pool = _build_adapter()
    adapter._PREVIEW_CACHE_MAX = 2

    _run_preview(adapter, pool, "a1", "内容一")
    _run_preview(adapter, pool, "a2", "内容二")
    assert list(adapter._preview_cache) == ["a1", "a2"]

    # 命中 a1：移到队尾，最久未访问变为 a2。
    emitted: list[str] = []
    adapter.localArticlePreviewLoaded.connect(emitted.append)
    adapter.loadLocalArticlePreview("a1")
    assert emitted == ["内容一"]
    assert list(adapter._preview_cache) == ["a2", "a1"]

    # 再进 a3：驱逐最久未访问的 a2，而非刚访问过的 a1。
    _run_preview(adapter, pool, "a3", "内容三")
    assert list(adapter._preview_cache) == ["a1", "a3"]


def test_preview_load_exception_inside_task_emits_failure():  # ADR-634
    adapter, gateway, _, pool = _build_adapter()
    gateway.load_content.side_effect = RuntimeError("读盘失败")
    emitted: list[str] = []
    failed: list[str] = []
    adapter.localArticlePreviewLoaded.connect(emitted.append)
    adapter.localArticlePreviewFailed.connect(failed.append)

    adapter.loadLocalArticlePreview("a1")
    pool.started_workers[0].run()

    # ADR-634: 异常走 failed 信号，不再冒充空内容、不写缓存。
    assert emitted == []
    assert len(failed) == 1 and failed[0] != ""
    assert adapter._preview_cache == {}


# ---------------------------------------------------------------- H 预览断开旧 worker


def test_preview_second_request_disconnects_first_worker_signals():
    adapter, gateway, _, pool = _build_adapter()
    gateway.load_content.side_effect = ["内容一", "内容二"]
    emitted: list[str] = []
    adapter.localArticlePreviewLoaded.connect(emitted.append)

    calls: list[tuple[int, str]] = []
    orig = adapter._on_preview_loaded

    def spy(gen, content):
        calls.append((gen, content))
        return orig(gen, content)

    adapter._on_preview_loaded = spy

    adapter.loadLocalArticlePreview("a1")
    first_worker = pool.started_workers[0]
    adapter.loadLocalArticlePreview("a2")  # 断开旧 worker 的两个信号
    second_worker = pool.started_workers[1]

    first_worker.run()  # 旧 worker 已断开：不回调、不发射
    assert calls == []
    assert emitted == []

    second_worker.run()
    assert calls == [(2, "内容二")]
    assert emitted == ["内容二"]


def test_preview_disconnect_without_connections_is_swallowed():
    # PySide6 的 Signal.disconnect() 无连接时只发 RuntimeWarning、不抛错；
    # 两个 except TypeError 是防御分支：用替身把 disconnect 钉成抛
    # TypeError，锁定“吞掉、继续建新 worker”。
    adapter, gateway, _, pool = _build_adapter()
    gateway.load_content.return_value = "全文内容"

    class _BoomSignal:
        def disconnect(self):
            raise TypeError("no connections")

    class _BoomWorker:
        def __init__(self):
            self.signals = SimpleNamespace(
                succeeded=_BoomSignal(), failed=_BoomSignal()
            )

    adapter._preview_active_worker = _BoomWorker()
    adapter.loadLocalArticlePreview("a1")  # 不应抛错

    assert len(pool.started_workers) == 1
    pool.started_workers[0].run()
    assert adapter._preview_cache == {"a1": "全文内容"}


# ---------------------------------------------------------------- I _on_preview_loaded


def test_on_preview_loaded_stale_generation_is_ignored():
    adapter, _, _, _ = _build_adapter()
    emitted: list[str] = []
    adapter.localArticlePreviewLoaded.connect(emitted.append)

    adapter.loadLocalArticlePreview("a1")  # 代际变为 1
    adapter._on_preview_loaded(999, "旧内容")
    assert emitted == []
    assert adapter._preview_cache == {}

    adapter._on_preview_loaded(1, "新内容")
    assert emitted == ["新内容"]
    assert adapter._preview_cache == {"a1": "新内容"}


def test_on_preview_loaded_with_empty_current_article_skips_cache_write():
    adapter, _, _, _ = _build_adapter()
    emitted: list[str] = []
    adapter.localArticlePreviewLoaded.connect(emitted.append)

    adapter._preview_request_generation = 1
    adapter._current_preview_article_id = ""  # 无当前文章：不写缓存
    adapter._on_preview_loaded(1, "内容")
    assert emitted == ["内容"]
    assert adapter._preview_cache == {}


def test_on_preview_loaded_evicts_oldest_when_over_max():
    adapter, _, _, _ = _build_adapter()
    adapter._PREVIEW_CACHE_MAX = 2
    adapter._preview_cache["a1"] = "内容一"
    adapter._preview_cache["a2"] = "内容二"
    adapter._preview_request_generation = 1
    adapter._current_preview_article_id = "a3"

    adapter._on_preview_loaded(1, "内容三")
    assert list(adapter._preview_cache) == ["a2", "a3"]
    assert len(adapter._preview_cache) == 2


# ---------------------------------------------------------------- J _on_preview_failed


def test_on_preview_failed_stale_generation_is_ignored():
    adapter, _, _, _ = _build_adapter()
    emitted: list[str] = []
    adapter.localArticlePreviewLoaded.connect(emitted.append)

    failed: list[str] = []
    adapter.localArticlePreviewFailed.connect(failed.append)
    adapter.loadLocalArticlePreview("a1")  # 代际变为 1
    adapter._on_preview_failed(999, "旧失败")
    assert emitted == [] and failed == []

    adapter._on_preview_failed(1, "新失败")
    assert emitted == []
    assert failed == ["新失败"]  # ADR-634


def test_preview_worker_failed_signal_emits_failure():  # ADR-634
    adapter, _, _, pool = _build_adapter()
    emitted: list[str] = []
    failed: list[str] = []
    adapter.localArticlePreviewLoaded.connect(emitted.append)
    adapter.localArticlePreviewFailed.connect(failed.append)

    adapter.loadLocalArticlePreview("a1")
    worker = pool.started_workers[0]
    worker.signals.failed.emit("加载文章预览失败：boom")
    assert emitted == []
    assert failed == ["加载文章预览失败：boom"]
