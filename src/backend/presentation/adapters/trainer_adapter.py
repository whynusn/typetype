from collections import OrderedDict
from collections.abc import Callable

from PySide6.QtCore import QObject, QThreadPool, Signal, Slot

from ...application.gateways.trainer_gateway import TrainerGateway
from ...application.usecases.load_trainer_segment_usecase import (
    LoadTrainerSegmentUseCase,
)
from ...models.dto.trainer import TrainerCatalogItem, TrainerSegment
from ...utils.safe_numbers import (
    MAX_QT_INT,
    clean_bounded_text,
    clean_identity_text,
    finite_float,
    finite_int,
)
from ...workers.base_worker import BaseWorker, start_worker

# ADR-718：直达面有界口径。trainer_id 身份 ≤512（整串拒绝不
# 截断）；段号/组大小只认非 bool 正 int ≤Qt 界；full_shuffle
# 只认真 bool、seed 排除 bool 且 0–2^63-1（ADR-717 同款）；
# 派发 worker 前校验，非法发本方法失败信号、不占 loading。
# 回包目录/段 dict 清洗：身份拒绝、标题截断、计数钳 Qt 界、
# 时间戳有限钳制、items 只认 str 列表；预览 content 只认
# str，非 str 不进缓存。
_MAX_ID_CHARS = 512
_MAX_PATH_CHARS = 4096
_MAX_LABEL_CHARS = 512
_MAX_MESSAGE_CHARS = 512
_MAX_CATALOG = 1000
_MAX_ITEMS = 100_000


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
    return min(max(finite_int(value, 0), 0), MAX_QT_INT)


def _bounded_message(message: object, fallback: str) -> str:
    if not isinstance(message, str) or not message:
        return fallback
    return message[:_MAX_MESSAGE_CHARS]


def _clean_catalog_dict(item: object) -> dict | None:
    if not isinstance(item, dict):
        return None
    if not _valid_identity(item.get("trainerId"), _MAX_ID_CHARS) or not _valid_identity(
        item.get("path"), _MAX_PATH_CHARS
    ):
        return None
    return {
        "trainerId": item["trainerId"],
        "title": clean_bounded_text(item.get("title"), _MAX_LABEL_CHARS),
        "path": item["path"],
        "entryCount": _clamp_count(item.get("entryCount")),
        "modifiedTimestamp": min(
            max(finite_float(item.get("modifiedTimestamp"), 0.0), 0.0), 10.0**12
        ),
    }


def _clean_segment_dict(payload: object) -> dict | None:
    if not isinstance(payload, dict):
        return None
    if not _valid_identity(payload.get("trainerId"), _MAX_ID_CHARS) or not isinstance(
        payload.get("content"), str
    ):
        return None
    items = payload.get("items")
    return {
        "trainerId": payload["trainerId"],
        "title": clean_bounded_text(payload.get("title"), _MAX_LABEL_CHARS),
        "content": payload["content"],
        "items": (
            [item for item in items[:_MAX_ITEMS] if isinstance(item, str)]
            if isinstance(items, list)
            else []
        ),
        "index": _clamp_count(payload.get("index")),
        "total": _clamp_count(payload.get("total")),
        "mode": clean_bounded_text(payload.get("mode"), 64),
        "groupSize": _clamp_count(payload.get("groupSize")),
    }


class TrainerAdapter(QObject):
    """练单器 Qt 适配层。"""

    trainersLoaded = Signal(list)
    trainersLoadFailed = Signal(str)
    trainerSegmentLoaded = Signal(dict)
    trainerSegmentLoadFailed = Signal(str)
    trainerLoadingChanged = Signal()
    trainerPreviewLoaded = Signal(str)  # content text
    trainerPreviewFailed = Signal(str)  # ADR-634

    def __init__(
        self,
        gateway: TrainerGateway,
        load_segment_usecase: LoadTrainerSegmentUseCase,
    ) -> None:
        super().__init__()
        self._gateway = gateway
        self._load_segment_usecase = load_segment_usecase
        self._thread_pool = QThreadPool.globalInstance()
        self._trainer_loading = False
        self._request_generation = 0
        self._preview_request_generation = 0
        self._preview_active_worker = None
        self._current_preview_trainer_id: str = ""
        # 预览内容缓存：keyed by trainer_id，上限 50 条，避免重复读取词库
        self._preview_cache: OrderedDict[str, str] = OrderedDict()
        self._PREVIEW_CACHE_MAX = 50
        self._active_worker = None

    @property
    def trainer_loading(self) -> bool:
        return self._trainer_loading

    def flush_pending_progress(self) -> bool:
        return self._gateway.flush_pending()  # ADR-684 退出重试

    def clear_active(self) -> None:
        """失效当前仍在后台运行的练单器请求。"""
        self._next_request_generation()
        self._active_worker = None
        self._set_loading(False)

    def _set_loading(self, loading: bool) -> None:
        if self._trainer_loading != loading:
            self._trainer_loading = loading
            self.trainerLoadingChanged.emit()

    def _next_request_generation(self) -> int:
        self._request_generation += 1
        return self._request_generation

    @staticmethod
    def _catalog_item_to_dict(item: TrainerCatalogItem) -> dict | None:
        return _clean_catalog_dict(
            {
                "trainerId": getattr(item, "trainer_id", None),
                "title": getattr(item, "title", None),
                "path": getattr(item, "path", None),
                "entryCount": getattr(item, "entry_count", None),
                "modifiedTimestamp": getattr(item, "modified_timestamp", None),
            }
        )

    @staticmethod
    def _segment_to_dict(segment: TrainerSegment) -> dict:
        items = getattr(segment, "items", None)
        cleaned = _clean_segment_dict(
            {
                "trainerId": getattr(segment, "trainer_id", None),
                "title": getattr(segment, "title", None),
                "content": getattr(segment, "content", None),
                "items": list(items) if isinstance(items, (list, tuple)) else None,
                "index": getattr(segment, "index", None),
                "total": getattr(segment, "total", None),
                "mode": getattr(segment, "mode", None),
                "groupSize": getattr(segment, "group_size", None),
            }
        )
        if cleaned is None:
            raise ValueError("练单器段落回包无效")
        return cleaned

    def _list_trainers(self) -> list[dict]:
        items = self._gateway.list_trainers()
        if not isinstance(items, list):
            raise ValueError("练单器词库列表无效")
        cleaned = [self._catalog_item_to_dict(item) for item in items[:_MAX_CATALOG]]
        return [item for item in cleaned if item is not None]

    def _load_segment(
        self,
        trainer_id: str,
        segment_index: int,
        group_size: int,
        full_shuffle: bool = False,
        seed: int | None = None,
    ) -> dict:
        segment = self._load_segment_usecase.load_segment(
            trainer_id,
            segment_index=segment_index,
            group_size=group_size,
            full_shuffle=full_shuffle,
            seed=seed,
        )
        return self._segment_to_dict(segment)

    def _run_catalog_worker(self) -> None:
        if self._trainer_loading:
            return
        self._set_loading(True)
        request_generation = self._next_request_generation()
        worker = BaseWorker(
            task=self._list_trainers,
            error_prefix="加载练单器词库列表失败",
        )
        worker.signals.succeeded.connect(
            lambda trainers, gen=request_generation: self._on_trainers_loaded(
                gen,
                trainers,
            )
        )
        worker.signals.failed.connect(
            lambda message, gen=request_generation: self._on_trainers_load_failed(
                gen,
                message,
            )
        )
        worker.signals.finished.connect(
            lambda gen=request_generation: self._on_worker_finished(gen)
        )
        self._active_worker = worker
        start_worker(self._thread_pool, worker)

    def _run_segment_worker(
        self,
        task: Callable[[], dict],
        error_prefix: str,
    ) -> None:
        if self._trainer_loading:
            return
        self._set_loading(True)
        request_generation = self._next_request_generation()
        worker = BaseWorker(task=task, error_prefix=error_prefix)
        worker.signals.succeeded.connect(
            lambda payload, gen=request_generation: self._on_segment_loaded(
                gen,
                payload,
            )
        )
        worker.signals.failed.connect(
            lambda message, gen=request_generation: self._on_segment_load_failed(
                gen,
                message,
            )
        )
        worker.signals.finished.connect(
            lambda gen=request_generation: self._on_worker_finished(gen)
        )
        self._active_worker = worker
        start_worker(self._thread_pool, worker)

    def _on_trainers_loaded(
        self,
        request_generation: int,
        trainers: list[dict],
    ) -> None:
        if request_generation != self._request_generation:
            return
        if not isinstance(trainers, list):
            self.trainersLoadFailed.emit("加载练单器词库列表失败：回包无效")
            return
        cleaned = [_clean_catalog_dict(item) for item in trainers[:_MAX_CATALOG]]
        self.trainersLoaded.emit([item for item in cleaned if item is not None])

    def _on_trainers_load_failed(self, request_generation: int, message: str) -> None:
        if request_generation != self._request_generation:
            return
        self.trainersLoadFailed.emit(
            _bounded_message(message, "加载练单器词库列表失败")
        )

    def _on_segment_loaded(self, request_generation: int, payload: dict) -> None:
        if request_generation != self._request_generation:
            return
        cleaned = _clean_segment_dict(payload)
        if cleaned is None:
            self.trainerSegmentLoadFailed.emit("加载练单器段落失败：回包无效")
            return
        self.trainerSegmentLoaded.emit(cleaned)

    def _on_segment_load_failed(self, request_generation: int, message: str) -> None:
        if request_generation != self._request_generation:
            return
        self.trainerSegmentLoadFailed.emit(
            _bounded_message(message, "加载练单器段落失败")
        )

    def _on_worker_finished(self, request_generation: int) -> None:
        if request_generation != self._request_generation:
            return
        self._active_worker = None
        self._set_loading(False)

    @Slot()
    def loadTrainers(self) -> None:
        self._run_catalog_worker()

    @Slot(str, int, int)
    def loadTrainerSegment(
        self,
        trainer_id: str,
        segment_index: int,
        group_size: int,
        full_shuffle: bool = False,
        seed: int | None = None,
    ) -> None:
        if (
            not _valid_identity(trainer_id, _MAX_ID_CHARS)
            or not _valid_int(segment_index, 1, MAX_QT_INT)
            or not _valid_int(group_size, 1, MAX_QT_INT)
            or not isinstance(full_shuffle, bool)
            or not (seed is None or _valid_int(seed, 0, 2**63 - 1))
        ):
            self.trainerSegmentLoadFailed.emit("加载练单器段落失败：参数无效")
            return
        self._run_segment_worker(
            task=lambda: self._load_segment(
                trainer_id, segment_index, group_size, full_shuffle, seed
            ),
            error_prefix="加载练单器段落失败",
        )

    @Slot()
    def loadCurrentTrainerSegment(self) -> None:
        self._run_segment_worker(
            task=lambda: self._segment_to_dict(
                self._load_segment_usecase.current_segment()
            ),
            error_prefix="加载练单器当前段落失败",
        )

    @Slot()
    def loadNextTrainerSegment(self) -> None:
        self._run_segment_worker(
            task=lambda: self._segment_to_dict(
                self._load_segment_usecase.next_segment()
            ),
            error_prefix="加载练单器下一段失败",
        )

    @Slot()
    def loadPreviousTrainerSegment(self) -> None:
        self._run_segment_worker(
            task=lambda: self._segment_to_dict(
                self._load_segment_usecase.previous_segment()
            ),
            error_prefix="加载练单器上一段失败",
        )

    @Slot(str)
    def loadTrainerPreview(self, trainer_id: str) -> None:
        """异步加载练单器词库原始文本供预览卡片展示。

        优先使用内存缓存，减少重复读取词库文件。
        缓存上限 50 条，超出时驱逐最久未访问的条目。
        """
        if not _valid_identity(trainer_id, _MAX_ID_CHARS):
            self.trainerPreviewFailed.emit("加载词库预览失败：参数无效")
            return
        # 缓存命中
        if trainer_id in self._preview_cache:
            self._preview_cache.move_to_end(trainer_id)
            self.trainerPreviewLoaded.emit(self._preview_cache[trainer_id])
            return

        self._preview_request_generation += 1
        request_generation = self._preview_request_generation
        self._current_preview_trainer_id = trainer_id

        # 断开上一个 worker 的所有信号连接
        if self._preview_active_worker is not None:
            try:
                self._preview_active_worker.signals.succeeded.disconnect()
            except TypeError:
                pass
            try:
                self._preview_active_worker.signals.failed.disconnect()
            except TypeError:
                pass
            self._preview_active_worker = None

        def _do_load() -> str:
            # ADR-634: 失败不再吞成空内容冒充空词库，走 failed 信号。
            # ADR-677: 预览走 load_preview 前缀拼装，不再全量
            # 物化词库再拼回整库字符串进缓存。
            return self._gateway.load_preview(trainer_id)

        worker = BaseWorker(task=_do_load, error_prefix="加载词库预览失败")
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
            self.trainerPreviewFailed.emit("加载词库预览失败：回包无效")
            return
        # 写入缓存
        trainer_id = self._current_preview_trainer_id
        if trainer_id:
            self._preview_cache[trainer_id] = content
            self._preview_cache.move_to_end(trainer_id)
            if len(self._preview_cache) > self._PREVIEW_CACHE_MAX:
                self._preview_cache.popitem(last=False)
        self.trainerPreviewLoaded.emit(content)

    def _on_preview_failed(self, request_generation: int, message: str) -> None:
        if request_generation != self._preview_request_generation:
            return
        self.trainerPreviewFailed.emit(_bounded_message(message, "加载词库预览失败"))

    @Slot(int)
    def setTrainerSegment(self, index: int) -> None:
        """设置指定段落的 index，不重新加载词库。"""
        if not _valid_int(index, 1, MAX_QT_INT):
            self.trainerSegmentLoadFailed.emit("设置练单器段落失败：参数无效")
            return
        self._run_segment_worker(
            task=lambda: self._segment_to_dict(
                self._load_segment_usecase.set_segment(index)
            ),
            error_prefix="设置练单器段落失败",
        )

    @Slot()
    def shuffleCurrentTrainerGroup(self) -> None:
        self._run_segment_worker(
            task=lambda: self._segment_to_dict(
                self._load_segment_usecase.shuffle_current_group()
            ),
            error_prefix="练单器当前组乱序失败",
        )
