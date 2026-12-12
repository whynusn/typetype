from ..application.usecases.load_text_usecase import (
    LoadTextResult,
    LoadTextUseCase,
    TextLoadPlan,
)
from ..utils.safe_numbers import clean_bounded_text
from .base_worker import BaseWorker

_MAX_ERROR_CHARS = 512


class TextLoadWorker(BaseWorker):
    """文本加载 Worker - 在后台线程执行网络请求。"""

    def __init__(self, load_text_usecase: LoadTextUseCase, plan: TextLoadPlan):
        self._load_text_usecase = load_text_usecase
        self._plan = plan
        super().__init__(task=self._load_text, error_prefix="加载文本失败")

    def _load_text(self) -> LoadTextResult:
        """在后台线程中加载文本，返回完整的 LoadTextResult。"""
        # ADR-723：回包 success 只认真 True——"false" / 1 / 容器
        # 不冒充成功；非对象回包走失败；error_message 只认 str
        # 且展示截断，十万字 / 容器不进异常与失败信号。
        result = self._load_text_usecase.load(self._plan)
        if getattr(result, "success", None) is True:
            return result
        message = clean_bounded_text(
            getattr(result, "error_message", ""), _MAX_ERROR_CHARS
        )
        raise Exception(message or "加载文本失败")
