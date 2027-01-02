from collections.abc import Callable
from typing import Any

from .base_worker import BaseWorker, clean_error_prefix


class ZitiWorker(BaseWorker):
    """字提示后台任务 Worker。"""

    def __init__(self, task: Callable[[], Any], error_prefix: str):
        # ADR-723：前缀毒化回字提示专属默认，不回通用默认。
        super().__init__(
            task=task,
            error_prefix=clean_error_prefix(error_prefix, "字提示任务失败"),
        )
