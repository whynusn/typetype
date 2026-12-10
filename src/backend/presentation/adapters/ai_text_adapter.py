"""AI 智能推荐 Qt 适配层（流式；LLM 与 token 存储依赖只走 Port 协议，ADR-489）。"""

from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, QThreadPool, Signal, Slot

from ...application.exception_handler import GlobalExceptionHandler
from ...workers.ai_text_worker import AiTextWorker
from ...workers.base_worker import start_worker

if TYPE_CHECKING:
    from ...application.usecases.generate_ai_text_usecase import (
        AiTextResult,
        GenerateAiTextUseCase,
    )
    from ...config.runtime_config import RuntimeConfig
    from ...ports.llm_text_provider import LlmTextProvider
    from ...ports.token_store import TokenStore


class AiTextAdapter(QObject):
    """AI 智能推荐 Qt 适配层。"""

    AI_API_KEY = "ai_api_key"

    textGenerated = Signal(str, str)  # (content, title)
    textChunk = Signal(str)  # 流式每块文本
    generationFailed = Signal(str)
    loadingChanged = Signal()
    configChanged = Signal()

    def __init__(
        self,
        usecase: "GenerateAiTextUseCase",
        llm_provider: "LlmTextProvider",
        runtime_config: "RuntimeConfig",
        token_store: "TokenStore",
    ) -> None:
        super().__init__()
        self._usecase = usecase
        self._llm = llm_provider
        self._runtime_config = runtime_config
        self._token_store = token_store
        self._loading = False
        self._generation = 0
        self._thread_pool = QThreadPool.globalInstance()

    @property
    def loading(self) -> bool:
        return self._loading

    @property
    def base_url(self) -> str:
        return self._runtime_config.ai.base_url

    @property
    def model(self) -> str:
        return self._runtime_config.ai.model

    @property
    def api_format(self) -> str:
        return self._runtime_config.ai.api_format

    @property
    def max_chars(self) -> int:
        return self._runtime_config.ai.max_chars

    @property
    def has_api_key(self) -> bool:
        return bool(self._token_store.get_token(self.AI_API_KEY))

    def _set_loading(self, loading: bool) -> None:
        if self._loading != loading:
            self._loading = loading
            self.loadingChanged.emit()

    @Slot()
    def requestAiText(self) -> None:
        """请求 AI 生成文本（流式）。"""
        if self._loading:
            return
        self._generation += 1
        generation = self._generation
        self._set_loading(True)
        worker = AiTextWorker(
            task=self._usecase.execute,
            error_prefix="AI 生成文本失败",
        )
        worker.signals.chunk.connect(
            lambda chunk, gen=generation: self._on_chunk(chunk, gen)
        )
        worker.signals.succeeded.connect(
            lambda result, gen=generation: self._on_success(result, gen)
        )
        worker.signals.failed.connect(
            lambda message, gen=generation: self._on_failed(message, gen)
        )
        worker.signals.finished.connect(lambda gen=generation: self._on_finished(gen))
        start_worker(self._thread_pool, worker)

    def _on_chunk(self, chunk: str, generation: int) -> None:
        if generation == self._generation and self._loading:
            self.textChunk.emit(chunk)

    def _on_success(self, result: "AiTextResult", generation: int) -> None:
        if generation != self._generation:
            return
        self._set_loading(False)
        if result.success:
            self.textGenerated.emit(result.text, result.title)
        else:
            self.generationFailed.emit(
                GlobalExceptionHandler.sanitize_message(result.error_message)
            )

    def _on_failed(self, msg: str, generation: int) -> None:
        if generation != self._generation:
            return
        self._set_loading(False)
        self.generationFailed.emit(msg)

    def _on_finished(self, generation: int) -> None:
        if generation != self._generation:
            return
        # 兜底：确保 loading 一定被清掉（success/failed 可能未触发）
        self._set_loading(False)

    @Slot(str, result=bool)
    def updateApiKey(self, api_key: str) -> bool:
        try:
            # ADR-674：返回持久化真相——密钥环写失败时 key 只在
            # 本次会话可用，界面走「保存失败」分支而非假报已保存。
            persisted = self._token_store.save_token(self.AI_API_KEY, api_key)
            self.configChanged.emit()
            return bool(persisted)
        except Exception:
            return False

    @Slot(str)
    def updateBaseUrl(self, base_url: str) -> None:
        self._runtime_config.update_ai_config(base_url=base_url)
        self._llm.update_config(base_url=base_url)
        self.configChanged.emit()

    @Slot(str)
    def updateModel(self, model: str) -> None:
        self._runtime_config.update_ai_config(model=model)
        self._llm.update_config(model=model)
        self.configChanged.emit()

    @Slot(str)
    def updateApiFormat(self, api_format: str) -> None:
        self._runtime_config.update_ai_config(api_format=api_format)
        self._llm.update_config(api_format=api_format)
        self.configChanged.emit()

    @Slot(int)
    def updateMaxChars(self, max_chars: int) -> None:
        self._runtime_config.update_ai_config(max_chars=max_chars)
        self._llm.update_config(max_chars=max_chars)
        self.configChanged.emit()
