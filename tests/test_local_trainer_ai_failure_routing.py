"""ADR-634：本地长文/练单器/AI 失败信号收口。

删除/重命名网关返回 False（文章不存在、目标名已存在）此前被适配器
忽略，恒发成功；预览读盘失败被吞成空内容冒充空文章/空词库且写缓存；
无适配器时列表/预览/段/AI 请求静默返回，空态与失败同貌。
断言状态不断言文案（R5），兜底文案只断言非空。
"""

from pathlib import Path
from unittest.mock import MagicMock

from PySide6.QtCore import QObject

from src.backend.presentation.adapters.local_article_adapter import (
    LocalArticleAdapter,
)
from src.backend.presentation.adapters.trainer_adapter import TrainerAdapter
from src.backend.presentation.bridge import Bridge


class _DummyThreadPool:
    def __init__(self):
        self.started_workers = []

    def start(self, worker):
        self.started_workers.append(worker)


def _local_adapter():
    gateway = MagicMock()
    adapter = LocalArticleAdapter(gateway=gateway, load_segment_usecase=MagicMock())
    adapter._thread_pool = _DummyThreadPool()
    return adapter, gateway


def _trainer_adapter():
    gateway = MagicMock()
    adapter = TrainerAdapter(gateway=gateway, load_segment_usecase=MagicMock())
    adapter._thread_pool = _DummyThreadPool()
    return adapter, gateway


def test_delete_false_result_reports_failure_not_success():
    adapter, gateway = _local_adapter()
    gateway.delete_article.return_value = False
    received = []
    adapter.localArticleDeleted.connect(lambda ok, msg: received.append((ok, msg)))
    adapter.deleteArticle("missing")
    adapter._thread_pool.started_workers[0].run()
    assert len(received) == 1
    assert received[0][0] is False
    assert received[0][1] != ""


def test_rename_false_result_reports_failure_not_success():
    adapter, gateway = _local_adapter()
    gateway.rename_article.return_value = False
    received = []
    adapter.localArticleRenamed.connect(lambda ok, msg: received.append((ok, msg)))
    adapter.renameArticle("a1", "已存在的标题")
    adapter._thread_pool.started_workers[0].run()
    assert len(received) == 1
    assert received[0][0] is False
    assert received[0][1] != ""


def test_delete_rename_true_still_success():
    adapter, gateway = _local_adapter()
    gateway.delete_article.return_value = True
    gateway.rename_article.return_value = True
    deleted, renamed = [], []
    adapter.localArticleDeleted.connect(lambda ok, msg: deleted.append(ok))
    adapter.localArticleRenamed.connect(lambda ok, msg: renamed.append(ok))
    adapter.deleteArticle("a1")
    adapter.renameArticle("a2", "新标题")
    for worker in adapter._thread_pool.started_workers:
        worker.run()
    assert deleted == [True]
    assert renamed == [True]


def test_local_preview_failure_signal_not_empty_content_no_cache():
    adapter, gateway = _local_adapter()
    gateway.load_content.side_effect = RuntimeError("读盘失败")
    loaded, failed = [], []
    adapter.localArticlePreviewLoaded.connect(loaded.append)
    adapter.localArticlePreviewFailed.connect(failed.append)
    adapter.loadLocalArticlePreview("a1")
    adapter._thread_pool.started_workers[0].run()
    assert loaded == []
    assert len(failed) == 1 and failed[0] != ""
    assert adapter._preview_cache == {}  # 失败不写缓存，重试真读


def test_trainer_preview_failure_signal_not_empty_content_no_cache():
    adapter, gateway = _trainer_adapter()
    gateway.load_preview.side_effect = RuntimeError("词库损坏")  # ADR-677
    loaded, failed = [], []
    adapter.trainerPreviewLoaded.connect(loaded.append)
    adapter.trainerPreviewFailed.connect(failed.append)
    adapter.loadTrainerPreview("t1")
    adapter._thread_pool.started_workers[0].run()
    assert loaded == []
    assert len(failed) == 1 and failed[0] != ""
    assert adapter._preview_cache == {}


def test_preview_empty_success_still_loaded():
    adapter, gateway = _local_adapter()
    gateway.load_content.return_value = ""
    loaded, failed = [], []
    adapter.localArticlePreviewLoaded.connect(loaded.append)
    adapter.localArticlePreviewFailed.connect(failed.append)
    adapter.loadLocalArticlePreview("empty")
    adapter._thread_pool.started_workers[0].run()
    assert loaded == [""]  # 真空文章仍是成功空内容
    assert failed == []


def _bridge():
    bridge = Bridge.__new__(Bridge)
    QObject.__init__(bridge)
    bridge._local_article_adapter = None
    bridge._trainer_adapter = None
    bridge._ai_text_adapter = None
    return bridge


def test_bridge_local_without_adapter_reports_failures():
    bridge = _bridge()
    lists, previews, segments, deleted, renamed = [], [], [], [], []
    bridge.localArticlesLoadFailed.connect(lists.append)
    bridge.localArticlePreviewFailed.connect(previews.append)
    bridge.localArticleSegmentLoadFailed.connect(segments.append)
    bridge.localArticleDeleted.connect(lambda ok, m: deleted.append((ok, m)))
    bridge.localArticleRenamed.connect(lambda ok, m: renamed.append((ok, m)))
    bridge.loadLocalArticles()
    bridge.loadLocalArticlePreview("a1")
    bridge.loadLocalArticleSegment("a1", 1, 500)
    bridge.deleteLocalArticle("a1")
    bridge.renameLocalArticle("a1", "新标题")
    assert len(lists) == len(previews) == len(segments) == 1
    assert all(m != "" for m in lists + previews + segments)
    assert deleted[0][0] is False and deleted[0][1] != ""
    assert renamed[0][0] is False and renamed[0][1] != ""


def test_bridge_trainer_without_adapter_reports_failures():
    bridge = _bridge()
    lists, previews, segments = [], [], []
    bridge.trainersLoadFailed.connect(lists.append)
    bridge.trainerPreviewFailed.connect(previews.append)
    bridge.trainerSegmentLoadFailed.connect(segments.append)
    bridge.loadTrainers()
    bridge.loadTrainerPreview("t1")
    bridge.loadTrainerSegment("t1", 1, 100)
    bridge.loadCurrentTrainerSegment()
    bridge.loadNextTrainerSegment()
    bridge.loadPreviousTrainerSegment()
    bridge.shuffleCurrentTrainerGroup()
    assert len(lists) == len(previews) == 1
    assert len(segments) == 5
    assert all(m != "" for m in lists + previews + segments)


def test_bridge_ai_without_adapter_and_empty_failure_fallback():
    bridge = _bridge()
    received = []
    bridge.aiTextFailed.connect(received.append)
    bridge.requestAiText()
    bridge._on_ai_text_failed("")
    assert len(received) == 2
    assert all(m != "" for m in received)


def test_qml_preview_failure_wiring():
    root = Path(__file__).resolve().parents[1] / "src" / "qml"
    sync = (root / "hub" / "HubBridgeSync.qml").read_text(encoding="utf-8")
    page = (root / "pages" / "TextLoadHubPage.qml").read_text(encoding="utf-8")
    assert "signal previewFailedRequested(string message)" in sync
    assert "function onLocalArticlePreviewFailed(message)" in sync
    assert "function onTrainerPreviewFailed(message)" in sync
    assert "onPreviewFailedRequested: function(message)" in page
    assert "root.errorMessage = message" in page


def test_bridge_trainer_nav_in_flight_still_silent():
    bridge = _bridge()
    adapter = MagicMock()
    adapter.trainer_loading = True
    bridge._trainer_adapter = adapter
    segments = []
    bridge.trainerSegmentLoadFailed.connect(segments.append)
    bridge.loadCurrentTrainerSegment()
    bridge.loadNextTrainerSegment()
    bridge.loadPreviousTrainerSegment()
    bridge.shuffleCurrentTrainerGroup()
    assert segments == []  # 在飞已有回包在路上，不重复报失败
