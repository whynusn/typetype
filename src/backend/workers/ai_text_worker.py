"""AI 文本生成流式 Worker。"""

from collections.abc import Callable

from PySide6.QtCore import QObject, QRunnable, Signal, Slot

from ..application.exception_handler import GlobalExceptionHandler
from ..application.usecases.generate_ai_text_usecase import AiTextResult
from .base_worker import clean_error_prefix

# ADR-723：单块 chunk 上限与 ai max_chars 上限（100000）同界，
# 超长截断不整块丢弃；非 str chunk 不进 str 信号。
_MAX_CHUNK_CHARS = 100_000


class AiTextWorkerSignals(QObject):
    chunk = Signal(str)
    succeeded = Signal(object)
    failed = Signal(str)
    finished = Signal()


class AiTextWorker(QRunnable):
    """流式 AI 文本生成 Worker。

    与 BaseWorker 的区别：增加了 chunk 信号，每收到一块文本时发射。
    """

    def __init__(
        self,
        task: Callable[[Callable[[str], None]], AiTextResult],
        error_prefix: str = "AI 生成文本失败",
    ):
        super().__init__()
        # 与 BaseWorker 保持一致：queued chunk/result/finished 信号处理完前
        # 不允许 QThreadPool 自动销毁 runnable。
        self.setAutoDelete(False)
        self._task = task if callable(task) else None
        self._error_prefix = clean_error_prefix(error_prefix, "AI 生成文本失败")
        self.signals = AiTextWorkerSignals()

    def _on_chunk(self, chunk: str) -> None:
        # ADR-723：chunk 只认 str——容器 / None / 数字不 str() 冒充
        # 正文进信号（此前 Qt 转换失败只打警告、静默丢块）。
        if isinstance(chunk, str) and chunk:
            self.signals.chunk.emit(chunk[:_MAX_CHUNK_CHARS])

    @Slot()
    def run(self) -> None:
        try:
            if self._task is None:
                raise TypeError("worker task is not callable")
            result = self._task(on_chunk=self._on_chunk)
            self.signals.succeeded.emit(result)
        except Exception as e:
            msg = GlobalExceptionHandler.handle(e)
            self.signals.failed.emit(f"{self._error_prefix}：{msg}")
        finally:
            self.signals.finished.emit()
