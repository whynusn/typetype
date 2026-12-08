"""ADR-612：exception_handler.py 死分支修复 + text_load_worker.py 剩余单点盲区目标测试收口。

缺口来源：全量 coverage（ADR-611 轮，hidden_files/coverage_adr611_src.txt）：
- application/exception_handler.py 60%（11 句 / 3 缺失）：39-41 行
  NetworkHttpStatusError 状态码分支从未走过。
- workers/text_load_worker.py 57%（12 句 / 4 缺失）：19-22 行
  _load_text 方法体从未被驱动。

根因（实测，非推测）：39-41 行是死代码。NetworkHttpStatusError 不在
_EXCEPTION_MESSAGE_MAP 的键里，且与各映射键是平级兄弟类——exact-type
查表返回 None 时 isinstance 分支永远进不去，HTTP 状态错误实际走
str(exc) 原文（如 "not found"），与分支意图的"服务器状态异常(404)"
不符。本轮把 isinstance 检查提到查表之前修掉该死分支（其余映射类型
均非 NetworkHttpStatusError 子类，行为不变）；text_load_worker.py
生产代码一字未动。
"""

from __future__ import annotations

import pytest
from PySide6.QtCore import QCoreApplication

from src.backend.application.exception_handler import GlobalExceptionHandler
from src.backend.application.usecases.load_text_usecase import (
    LoadTextResult,
    TextLoadPlan,
)
from src.backend.config.text_source_config import TextSourceEntry
from src.backend.infrastructure.network_errors import (
    CatalogServiceError,
    NetworkDecodeError,
    NetworkError,
    NetworkHttpStatusError,
    NetworkRequestError,
    NetworkTimeoutError,
    SubmitScoreError,
)
from src.backend.workers.text_load_worker import TextLoadWorker


def _ensure_app() -> QCoreApplication:
    app = QCoreApplication.instance()
    if app is None:
        app = QCoreApplication(["test"])
    return app


def _plan() -> TextLoadPlan:
    return TextLoadPlan(source_entry=TextSourceEntry(key="local-1", label="本地文本"))


class _FakeLoadTextUseCase:
    """记录调用计划、返回固定结果的假用例。"""

    def __init__(self, result: LoadTextResult) -> None:
        self._result = result
        self.calls: list[TextLoadPlan] = []

    def load(self, plan: TextLoadPlan) -> LoadTextResult:
        self.calls.append(plan)
        return self._result


class TestGlobalExceptionHandler:
    def test_http_status_error_returns_status_message(self) -> None:
        assert (
            GlobalExceptionHandler.handle(NetworkHttpStatusError(404, "not found"))
            == "服务器状态异常(404)"
        )

    def test_http_status_error_other_status(self) -> None:
        assert (
            GlobalExceptionHandler.handle(NetworkHttpStatusError(500, "server error"))
            == "服务器状态异常(500)"
        )

    @pytest.mark.parametrize(
        ("exc", "expected"),
        [
            (
                NetworkTimeoutError("timeout"),
                "网络连接超时，请检查网络后重试",
            ),
            (
                NetworkRequestError("request failed"),
                "网络请求失败，请检查网络连接",
            ),
            (
                NetworkDecodeError("bad payload"),
                "服务器响应异常，请稍后重试",
            ),
            (
                SubmitScoreError("submit failed"),
                "提交成绩失败，请稍后重试",
            ),
            (
                CatalogServiceError("catalog down"),
                "文本库服务异常，请稍后重试",
            ),
            (
                OSError("no such file"),
                "文件读取失败，请检查文件是否存在",
            ),
        ],
    )
    def test_mapped_errors_return_mapped_message(
        self, exc: Exception, expected: str
    ) -> None:
        assert GlobalExceptionHandler.handle(exc) == expected

    def test_unmapped_english_error_returns_fallback(self) -> None:
        # ADR-638：纯英文原文不再直显，回退通用文案。
        assert (
            GlobalExceptionHandler.handle(ValueError("oops"))
            == "操作未完成，请稍后重试"
        )

    def test_unmapped_network_base_returns_network_message(self) -> None:
        # ADR-638：NetworkError 基类按 isinstance 映射，不再直显原文。
        assert (
            GlobalExceptionHandler.handle(NetworkError("base"))
            == "网络请求失败，请检查网络连接"
        )


class TestTextLoadWorker:
    def test_load_text_success_returns_same_result(self) -> None:
        plan = _plan()
        expected = LoadTextResult(success=True, text="你好世界")
        fake = _FakeLoadTextUseCase(expected)
        worker = TextLoadWorker(fake, plan)  # type: ignore[arg-type]

        assert worker._load_text() is expected
        assert fake.calls == [plan]

    def test_load_text_failure_raises_with_error_message(self) -> None:
        plan = _plan()
        fake = _FakeLoadTextUseCase(
            LoadTextResult(success=False, text="", error_message="源不可用")
        )
        worker = TextLoadWorker(fake, plan)  # type: ignore[arg-type]

        with pytest.raises(Exception, match="源不可用"):
            worker._load_text()
        assert fake.calls == [plan]

    def test_init_holds_usecase_plan_and_prefix(self) -> None:
        plan = _plan()
        fake = _FakeLoadTextUseCase(LoadTextResult(success=True, text="x"))
        worker = TextLoadWorker(fake, plan)  # type: ignore[arg-type]

        assert worker._load_text_usecase is fake
        assert worker._plan is plan
        assert worker._error_prefix == "加载文本失败"
        # 绑定方法每次访问新建对象，用 == 比函数与实例，不用 is。
        assert worker._task == worker._load_text

    def test_run_success_emits_succeeded_and_finished(self) -> None:
        _ensure_app()
        plan = _plan()
        expected = LoadTextResult(success=True, text="你好世界")
        fake = _FakeLoadTextUseCase(expected)
        worker = TextLoadWorker(fake, plan)  # type: ignore[arg-type]

        succeeded: list[object] = []
        finished = [False]
        worker.signals.succeeded.connect(succeeded.append)
        worker.signals.finished.connect(lambda: finished.__setitem__(0, True))

        worker.run()

        assert succeeded == [expected]
        assert finished[0] is True

    def test_run_failure_emits_failed_with_prefix_and_finished(self) -> None:
        _ensure_app()
        plan = _plan()
        fake = _FakeLoadTextUseCase(
            LoadTextResult(success=False, text="", error_message="源不可用")
        )
        worker = TextLoadWorker(fake, plan)  # type: ignore[arg-type]

        failed: list[str] = []
        finished = [False]
        worker.signals.failed.connect(failed.append)
        worker.signals.finished.connect(lambda: finished.__setitem__(0, True))

        worker.run()

        assert failed == ["加载文本失败：源不可用"]
        assert finished[0] is True
