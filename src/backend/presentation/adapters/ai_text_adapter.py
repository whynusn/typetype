"""AI 智能推荐 Qt 适配层（流式；LLM 与 token 存储依赖只走 Port 协议，ADR-489）。"""

from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, QThreadPool, Signal, Slot

from ...application.exception_handler import GlobalExceptionHandler
from ...utils.safe_numbers import clean_bounded_text, clean_identity_text
from ...workers.ai_text_worker import AiTextWorker
from ...workers.base_worker import start_worker

# ADR-718：直达面有界口径（与 ADR-715~717 同款）。base_url 是身份
# （≤4096 整串拒绝不截断，与 config _MAX_URL_CHARS 同界）；model
# ≤512（config _MAX_LABEL_CHARS）；api_format 只认枚举；max_chars
# 只认非 bool int 且在 config 值域 50–100000 内；api_key 身份
# ≤8192。非法整动作拒绝：不落盘、不驻留 LLM 配置，只发
# configChanged 让控件回滚到实际值。回包 success 只认真 True、
# text 只认 str、title 展示截断，非对象回包不冒充正文。
_MAX_URL_CHARS = 4096
_MAX_LABEL_CHARS = 512
_MAX_API_KEY_CHARS = 8192
_API_FORMATS = frozenset({"openai_chat", "openai_response", "anthropic"})


def _valid_identity(value: object, max_len: int) -> bool:
    return (
        isinstance(value, str)
        and bool(value)
        and "\x00" not in value
        and clean_identity_text(value, max_len) == value
    )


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
        return clean_bounded_text(self._runtime_config.ai.base_url, _MAX_URL_CHARS)

    @property
    def model(self) -> str:
        return clean_bounded_text(self._runtime_config.ai.model, _MAX_LABEL_CHARS)

    @property
    def api_format(self) -> str:
        fmt = self._runtime_config.ai.api_format
        return fmt if isinstance(fmt, str) and fmt in _API_FORMATS else "openai_chat"

    @property
    def max_chars(self) -> int:
        value = self._runtime_config.ai.max_chars
        if not isinstance(value, int) or isinstance(value, bool):
            return 300
        return min(max(value, 50), 100_000)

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
        if generation == self._generation and self._loading and isinstance(chunk, str):
            self.textChunk.emit(chunk)

    def _on_success(self, result: "AiTextResult", generation: int) -> None:
        if generation != self._generation:
            return
        self._set_loading(False)
        # ADR-718：回包只认 success is True 且 text 为 str；假 bool
        # 字符串/非对象回包不冒充正文，走失败信号。
        if getattr(result, "success", None) is True and isinstance(
            getattr(result, "text", None), str
        ):
            self.textGenerated.emit(
                result.text,
                clean_bounded_text(getattr(result, "title", ""), _MAX_LABEL_CHARS),
            )
        else:
            self.generationFailed.emit(
                GlobalExceptionHandler.sanitize_message(
                    getattr(result, "error_message", "")
                    if isinstance(getattr(result, "error_message", ""), str)
                    else ""
                )
            )

    def _on_failed(self, msg: str, generation: int) -> None:
        if generation != self._generation:
            return
        self._set_loading(False)
        # worker 失败文案已由 BaseWorker 净化；此处只做有界化。
        self.generationFailed.emit(
            msg[:512] if isinstance(msg, str) and msg else "AI 生成文本失败"
        )

    def _on_finished(self, generation: int) -> None:
        if generation != self._generation:
            return
        # 兜底：确保 loading 一定被清掉（success/failed 可能未触发）
        self._set_loading(False)

    @Slot(str, result=bool)
    def updateApiKey(self, api_key: str) -> bool:
        if not _valid_identity(api_key, _MAX_API_KEY_CHARS):
            return False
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
        if not _valid_identity(base_url, _MAX_URL_CHARS):
            self.configChanged.emit()  # 回滚控件到实际值
            return
        self._runtime_config.update_ai_config(base_url=base_url)
        self._llm.update_config(base_url=base_url)
        self.configChanged.emit()

    @Slot(str)
    def updateModel(self, model: str) -> None:
        if not _valid_identity(model, _MAX_LABEL_CHARS):
            self.configChanged.emit()
            return
        self._runtime_config.update_ai_config(model=model)
        self._llm.update_config(model=model)
        self.configChanged.emit()

    @Slot(str)
    def updateApiFormat(self, api_format: str) -> None:
        if not isinstance(api_format, str) or api_format not in _API_FORMATS:
            self.configChanged.emit()
            return
        self._runtime_config.update_ai_config(api_format=api_format)
        self._llm.update_config(api_format=api_format)
        self.configChanged.emit()

    @Slot(int)
    def updateMaxChars(self, max_chars: int) -> None:
        if (
            not isinstance(max_chars, int)
            or isinstance(max_chars, bool)
            or not 50 <= max_chars <= 100_000
        ):
            self.configChanged.emit()
            return
        self._runtime_config.update_ai_config(max_chars=max_chars)
        self._llm.update_config(max_chars=max_chars)
        self.configChanged.emit()
