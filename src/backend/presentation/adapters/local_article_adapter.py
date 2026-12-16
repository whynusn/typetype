from PySide6.QtCore import QObject, QThreadPool, Signal, Slot

from collections import OrderedDict

from ...application.gateways.local_article_gateway import LocalArticleGateway
from ...application.usecases.load_local_article_segment_usecase import (
    LoadLocalArticleSegmentUseCase,
)
from ...models.dto.local_article import LocalArticleCatalogItem, LocalArticleSegment
from ...utils.safe_numbers import (
    MAX_QT_INT,
    clean_bounded_text,
    clean_identity_text,
    finite_float,
    finite_int,
)
from ...workers.base_worker import BaseWorker, start_worker

# ADR-718：直达面有界口径。article_id 身份 ≤512（整串拒绝不
# 截断）；段号/段大小只认非 bool 正 int ≤Qt 界；rename 标题
# 身份 ≤512；派发 worker 前校验，非法发本方法失败信号、不占
# loading、不碰预览缓存。回包目录/段 dict 清洗：身份拒绝、
# 标题截断、计数钳 Qt 界、isBundled 只认真 True；预览
# content 只认 str，非 str 不进缓存。
_MAX_ID_CHARS = 512
_MAX_PATH_CHARS = 4096
_MAX_LABEL_CHARS = 512
_MAX_MESSAGE_CHARS = 512
_MAX_CATALOG = 1000


def _valid_identity(value: object, max_len: int) -> bool:
    return (
        isinstance(value, str)
        and bool(value)
        and "\x00" not in value
        and clean_identity_text(value, max_len) == value
    )


def _valid_int(value: object, low: int, high: int) -> bool:
    return (
        isinstance(value, int) and not isinstance(value, bool) and low <= value <= high
    )


def _clamp_count(value: object) -> int:
    # ADR-722：bool 不算计数（True 不冒充 1）。
    if isinstance(value, bool):
        return 0
    return min(max(finite_int(value, 0), 0), MAX_QT_INT)


def _bounded_message(message: object, fallback: str) -> str:
    if not isinstance(message, str) or not message:
        return fallback
    return message[:_MAX_MESSAGE_CHARS]


def _clean_catalog_dict(item: object) -> dict | None:
    if not isinstance(item, dict):
        return None
    if not _valid_identity(item.get("articleId"), _MAX_ID_CHARS) or not _valid_identity(
        item.get("path"), _MAX_PATH_CHARS
    ):
        return None
    return {
        "articleId": item["articleId"],
        "title": clean_bounded_text(item.get("title"), _MAX_LABEL_CHARS),
        "path": item["path"],
        "charCount": _clamp_count(item.get("charCount")),
        "modifiedTimestamp": min(
            max(finite_float(item.get("modifiedTimestamp"), 0.0), 0.0), 10.0**12
        ),
        "isBundled": item.get("isBundled") is True,
    }


def _clean_segment_dict(payload: object) -> dict | None:
    if not isinstance(payload, dict):
        return None
    if not _valid_identity(payload.get("articleId"), _MAX_ID_CHARS) or not isinstance(
        payload.get("content"), str
    ):
        return None
    return {
        "articleId": payload["articleId"],
        "title": clean_bounded_text(payload.get("title"), _MAX_LABEL_CHARS),
        "content": payload["content"],
        "index": _clamp_count(payload.get("index")),
        "total": _clamp_count(payload.get("total")),
    }


class LocalArticleAdapter(QObject):
    """本地长文 Qt 适配层。"""

    localArticlesLoaded = Signal(list)
    localArticlesLoadFailed = Signal(str)
    localArticleSegmentLoaded = Signal(dict)
    localArticleSegmentLoadFailed = Signal(str)
    localArticleLoadingChanged = Signal()
    localArticleDeleted = Signal(bool, str)  # (success, message)
    localArticleRenamed = Signal(bool, str)  # (success, message)
    localArticlePreviewLoaded = Signal(str)  # content text
    localArticlePreviewFailed = Signal(str)  # ADR-634

    def __init__(
        self,
        gateway: LocalArticleGateway,
        load_segment_usecase: LoadLocalArticleSegmentUseCase,
    ):
        super().__init__()
        self._gateway = gateway
        self._load_segment_usecase = load_segment_usecase
        self._thread_pool = QThreadPool.globalInstance()
        self._local_article_loading = False
        self._request_generation = 0
        self._preview_request_generation = 0
        self._preview_active_worker = None
        self._current_preview_article_id: str = ""
        self._active_worker = None
        # 预览内容缓存：keyed by article_id，上限 50 条，避免重复读文件
        self._preview_cache: OrderedDict[str, str] = OrderedDict()
        self._PREVIEW_CACHE_MAX = 50

    def _set_loading(self, loading: bool) -> None:
        if self._local_article_loading != loading:
            self._local_article_loading = loading
            self.localArticleLoadingChanged.emit()

    def _next_request_generation(self) -> int:
        self._request_generation += 1
        return self._request_generation

    def flush_pending_progress(self) -> bool:
        """退出前重试暂存进度落盘（ADR-684）。

        ADR-722：只认真 True（网关回 "false" 等假 bool 不假装
        已落盘）；网关缺方法/抛错按未落盘计，不裸崩退出路径。
        """
        flush = getattr(self._gateway, "flush_pending", None)
        if not callable(flush):
            return False
        try:
            return flush() is True
        except Exception:
            return False

    def clear_active(self) -> None:
        """失效当前仍在后台运行的本地长文请求。"""
        self._next_request_generation()
        self._active_worker = None
        self._set_loading(False)

    @staticmethod
    def _catalog_item_to_dict(item: LocalArticleCatalogItem) -> dict | None:
        return _clean_catalog_dict(
            {
                "articleId": getattr(item, "article_id", None),
                "title": getattr(item, "title", None),
                "path": getattr(item, "path", None),
                "charCount": getattr(item, "char_count", None),
                "modifiedTimestamp": getattr(item, "modified_timestamp", None),
                "isBundled": getattr(item, "is_bundled", None),
            }
        )

    @staticmethod
    def _segment_to_dict(segment: LocalArticleSegment) -> dict:
        cleaned = _clean_segment_dict(
            {
                "articleId": getattr(segment, "article_id", None),
                "title": getattr(segment, "title", None),
                "content": getattr(segment, "content", None),
                "index": getattr(segment, "index", None),
                "total": getattr(segment, "total", None),
            }
        )
        if cleaned is None:
            raise ValueError("本地长文片段回包无效")
        return cleaned

    def _list_articles(self) -> list[dict]:
        items = self._gateway.list_articles()
        if not isinstance(items, list):
            raise ValueError("本地长文列表无效")
        cleaned = [self._catalog_item_to_dict(item) for item in items[:_MAX_CATALOG]]
        return [item for item in cleaned if item is not None]

    def get_full_article_content(self, article_id: str) -> str:
        """返回指定文章的完整文本内容。"""
        if not _valid_identity(article_id, _MAX_ID_CHARS):
            return ""
        content = self._gateway.load_content(article_id)
        return content if isinstance(content, str) else ""

    def get_article_title(self, article_id: str) -> str:
        """返回指定文章的标题。"""
        if not _valid_identity(article_id, _MAX_ID_CHARS):
            return ""
        article = self._gateway.get_article(article_id)
        return clean_bounded_text(getattr(article, "title", ""), _MAX_LABEL_CHARS)

    def resolve_article_path(self, article_id: str) -> str | None:
        """返回指定文章的文件绝对路径。"""
        if not _valid_identity(article_id, _MAX_ID_CHARS):
            return None
        path = self._gateway.resolve_article_path(article_id)
        return path if _valid_identity(path, _MAX_PATH_CHARS) else None

    def _load_segment(
        self,
        article_id: str,
        segment_index: int,
        segment_size: int,
    ) -> dict:
        segment = self._load_segment_usecase.load_segment(
            article_id,
            segment_index=segment_index,
            segment_size=segment_size,
        )
        return self._segment_to_dict(segment)

    def _on_articles_loaded(
        self, request_generation: int, articles: list[dict]
    ) -> None:
        if request_generation != self._request_generation:
            return
        if not isinstance(articles, list):
            self.localArticlesLoadFailed.emit("加载本地长文列表失败：回包无效")
            return
        cleaned = [_clean_catalog_dict(item) for item in articles[:_MAX_CATALOG]]
        self.localArticlesLoaded.emit([item for item in cleaned if item is not None])

    def _on_articles_load_failed(self, request_generation: int, message: str) -> None:
        if request_generation != self._request_generation:
            return
        self.localArticlesLoadFailed.emit(
            _bounded_message(message, "加载本地长文列表失败")
        )

    def _on_segment_loaded(self, request_generation: int, payload: dict) -> None:
        if request_generation != self._request_generation:
            return
        cleaned = _clean_segment_dict(payload)
        if cleaned is None:
            self.localArticleSegmentLoadFailed.emit("加载本地长文片段失败：回包无效")
            return
        self.localArticleSegmentLoaded.emit(cleaned)

    def _on_segment_load_failed(self, request_generation: int, message: str) -> None:
        if request_generation != self._request_generation:
            return
        self.localArticleSegmentLoadFailed.emit(
            _bounded_message(message, "加载本地长文片段失败")
        )

    def _on_worker_finished(self, request_generation: int) -> None:
        if request_generation != self._request_generation:
            return
        self._active_worker = None
        self._set_loading(False)

    @Slot()
    def loadLocalArticles(self) -> None:
        if self._local_article_loading:
            return
        self._set_loading(True)
        request_generation = self._next_request_generation()
        worker = BaseWorker(
            task=self._list_articles,
            error_prefix="加载本地长文列表失败",
        )
        worker.signals.succeeded.connect(
            lambda articles, gen=request_generation: self._on_articles_loaded(
                gen, articles
            )
        )
        worker.signals.failed.connect(
            lambda message, gen=request_generation: self._on_articles_load_failed(
                gen, message
            )
        )
        worker.signals.finished.connect(
            lambda gen=request_generation: self._on_worker_finished(gen)
        )
        self._active_worker = worker
        start_worker(self._thread_pool, worker)

    @Slot(str, int, int)
    def loadLocalArticleSegment(
        self,
        article_id: str,
        segment_index: int,
        segment_size: int,
    ) -> None:
        if (
            not _valid_identity(article_id, _MAX_ID_CHARS)
            or not _valid_int(segment_index, 1, MAX_QT_INT)
            or not _valid_int(segment_size, 1, MAX_QT_INT)
        ):
            self.localArticleSegmentLoadFailed.emit("加载本地长文片段失败：参数无效")
            return
        if self._local_article_loading:
            return
        self._set_loading(True)
        request_generation = self._next_request_generation()
        worker = BaseWorker(
            task=lambda: self._load_segment(article_id, segment_index, segment_size),
            error_prefix="加载本地长文片段失败",
        )
        worker.signals.succeeded.connect(
            lambda payload, gen=request_generation: self._on_segment_loaded(
                gen, payload
            )
        )
        worker.signals.failed.connect(
            lambda message, gen=request_generation: self._on_segment_load_failed(
                gen, message
            )
        )
        worker.signals.finished.connect(
            lambda gen=request_generation: self._on_worker_finished(gen)
        )
        self._active_worker = worker
        start_worker(self._thread_pool, worker)

    @property
    def local_article_loading(self) -> bool:
        return getattr(self, "_local_article_loading", False) is True

    @Slot(str)
    def deleteArticle(self, article_id: str) -> None:
        if not _valid_identity(article_id, _MAX_ID_CHARS):
            self.localArticleDeleted.emit(False, "删除文章失败：参数无效")
            return

        def _do_delete() -> bool:
            return self._gateway.delete_article(article_id)

        worker = BaseWorker(task=_do_delete, error_prefix="删除文章失败")
        worker.signals.succeeded.connect(
            lambda ok: self.localArticleDeleted.emit(
                ok is True,
                "文章已删除" if ok is True else "删除失败：文章不存在或已被移除",
            )
        )
        worker.signals.failed.connect(
            lambda msg: self.localArticleDeleted.emit(
                False, _bounded_message(msg, "删除文章失败")
            )
        )
        start_worker(self._thread_pool, worker)

    @Slot(str)
    def loadLocalArticlePreview(self, article_id: str) -> None:
        """异步加载本地文章全文供预览卡片展示。

        优先使用内存缓存，减少重复读文件。
        缓存上限 50 条，超出时驱逐最久未访问的条目。

        安全设计：
        - 使用 _preview_request_generation 代际守卫丢弃过期回调
        - 跟踪当前 active worker，新请求到来时断开旧 worker 的信号连接
          （防止 thread pool 中堆积的 worker 完成后密集发射信号击穿 Qt 事件循环）
        - worker 保活到 finished 信号排队处理完成，避免跨线程信号丢失
        """
        if not _valid_identity(article_id, _MAX_ID_CHARS):
            self.localArticlePreviewFailed.emit("加载文章预览失败：参数无效")
            return
        # 缓存命中（ADR-722：驻留非 str 毒化条目驱逐后走正常加载，
        # 不把容器冒充正文 emit）
        cached = self._preview_cache.get(article_id)
        if isinstance(cached, str):
            self._preview_cache.move_to_end(article_id)
            self.localArticlePreviewLoaded.emit(cached)
            return
        self._preview_cache.pop(article_id, None)

        self._preview_request_generation += 1
        request_generation = self._preview_request_generation
        self._current_preview_article_id = article_id

        # 断开上一个 worker 的所有信号连接
        if self._preview_active_worker is not None:
            try:
                self._preview_active_worker.signals.succeeded.disconnect()
            except TypeError:
                pass  # 没有连接时忽略
            try:
                self._preview_active_worker.signals.failed.disconnect()
            except TypeError:
                pass
            self._preview_active_worker = None

        def _do_load() -> str:
            # ADR-634: 失败不再吞成空内容冒充空文章，走 failed 信号。
            return self.get_full_article_content(article_id)

        worker = BaseWorker(task=_do_load, error_prefix="加载文章预览失败")
        worker.signals.succeeded.connect(
            lambda content, gen=request_generation: self._on_preview_loaded(
                gen, content
            )
        )
        worker.signals.failed.connect(
            lambda msg, gen=request_generation: self._on_preview_failed(gen, msg)
        )
        self._preview_active_worker = worker
        start_worker(self._thread_pool, worker)

    def _on_preview_loaded(self, request_generation: int, content: str) -> None:
        if request_generation != self._preview_request_generation:
            return
        if not isinstance(content, str):
            self.localArticlePreviewFailed.emit("加载文章预览失败：回包无效")
            return
        # 写入缓存（ADR-722：驻留 id 形状再校验，unhashable
        # 毒化不裸崩、不进缓存；正文照常 emit）
        article_id = self._current_preview_article_id
        if _valid_identity(article_id, _MAX_ID_CHARS):
            self._preview_cache[article_id] = content
            self._preview_cache.move_to_end(article_id)
            if len(self._preview_cache) > self._PREVIEW_CACHE_MAX:
                self._preview_cache.popitem(last=False)
        self.localArticlePreviewLoaded.emit(content)

    def _on_preview_failed(self, request_generation: int, message: str) -> None:
        if request_generation != self._preview_request_generation:
            return
        self.localArticlePreviewFailed.emit(
            _bounded_message(message, "加载文章预览失败")
        )

    @Slot(str, str)
    def renameArticle(self, article_id: str, new_title: str) -> None:
        if not _valid_identity(article_id, _MAX_ID_CHARS) or not _valid_identity(
            new_title, _MAX_LABEL_CHARS
        ):
            self.localArticleRenamed.emit(False, "重命名失败：参数无效")
            return

        def _do_rename() -> bool:
            return self._gateway.rename_article(article_id, new_title)

        worker = BaseWorker(task=_do_rename, error_prefix="重命名失败")
        worker.signals.succeeded.connect(
            lambda ok: self.localArticleRenamed.emit(
                ok is True,
                "重命名成功"
                if ok is True
                else "重命名失败：目标名称已存在或文章不存在",
            )
        )
        worker.signals.failed.connect(
            lambda msg: self.localArticleRenamed.emit(
                False, _bounded_message(msg, "重命名失败")
            )
        )
        start_worker(self._thread_pool, worker)
