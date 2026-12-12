"""ADR-611: qt_async_executor.py / noop_char_stats_repository.py /
load_trainer_segment_usecase.py 剩余单点盲区目标测试收口。

缺口来源：ADR-610 轮全量覆盖报告（coverage --branch --source=src）：
三文件并列全仓 src/ 缺失最多（各 6 行）：
src/backend/integration/qt_async_executor.py 60%（15 句 / 6 缺失）：
  16-17 submit 方法体；24-26 _TaskRunnable.__init__；29 run 方法体。
src/backend/integration/noop_char_stats_repository.py 79%（29 句 / 6 缺失）：
  16 get_batch；24 get_chars_by_sort；27 get_weakest_chars；
  39 get_dirty；42 mark_synced；45 replace_all。
src/backend/application/usecases/load_trainer_segment_usecase.py 65%
（17 句 / 6 缺失）：20 load_segment；29 current_segment；
  32 next_segment；35 previous_segment；39 set_segment；
  42 shuffle_current_group。
分类结论：全部可测，无平台/网络残留——执行器走真实 QThreadPool
（test_worker_signal_delivery.py 同款 QCoreApplication + waitForDone）；
占位仓储是纯返回；用例是纯转发（假 service 记录调用）。
生产代码零改动；QML 一字未动。
"""

import threading

from PySide6.QtCore import QCoreApplication, QThreadPool

from src.backend.application.usecases.load_trainer_segment_usecase import (
    LoadTrainerSegmentUseCase,
)
from src.backend.integration.noop_char_stats_repository import (
    NoopCharStatsRepository,
)
from src.backend.integration.qt_async_executor import (
    QtAsyncExecutor,
    _TaskRunnable,
)
from src.backend.models.dto.trainer import TrainerSegment
from src.backend.models.entity.char_daily_stat import DailyCharStat
from src.backend.models.entity.char_stat import CharStat


def _ensure_app() -> QCoreApplication:
    app = QCoreApplication.instance()
    if app is None:
        app = QCoreApplication(["test"])
    return app


def _segment() -> TrainerSegment:
    return TrainerSegment(
        trainer_id="t1",
        title="T",
        content="abc",
        items=("a", "b", "c"),
        index=0,
        total=1,
        mode="m",
        group_size=3,
    )


class _FakeTrainerService:
    """记录每次调用并返回固定段落的 TrainerService 替身。"""

    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple[object, ...], dict[str, object]]] = []
        self.segment = _segment()

    def load_trainer(self, *args: object, **kwargs: object) -> TrainerSegment:
        self.calls.append(("load_trainer", args, kwargs))
        return self.segment

    def current_segment(self, *args: object, **kwargs: object) -> TrainerSegment:
        self.calls.append(("current_segment", args, kwargs))
        return self.segment

    def next_segment(self, *args: object, **kwargs: object) -> TrainerSegment:
        self.calls.append(("next_segment", args, kwargs))
        return self.segment

    def previous_segment(self, *args: object, **kwargs: object) -> TrainerSegment:
        self.calls.append(("previous_segment", args, kwargs))
        return self.segment

    def set_segment(self, *args: object, **kwargs: object) -> TrainerSegment:
        self.calls.append(("set_segment", args, kwargs))
        return self.segment

    def shuffle_current_group(self, *args: object, **kwargs: object) -> TrainerSegment:
        self.calls.append(("shuffle_current_group", args, kwargs))
        return self.segment


# ---------------------------------------------------------------- A: QtAsyncExecutor
def test_a1_task_runnable_run_executes_task() -> None:
    """_TaskRunnable 直调 run：任务执行、autoDelete 为 True（24-26、29）。"""
    ran: list[str] = []
    runnable = _TaskRunnable(lambda: ran.append("done"))
    assert runnable.autoDelete() is True
    runnable.run()
    assert ran == ["done"]


def test_a2_submit_runs_task_on_real_pool() -> None:
    """submit 经真实全局池执行任务（16-17）。"""
    _ensure_app()
    executor = QtAsyncExecutor()
    done = threading.Event()
    ran: list[str] = []
    executor.submit(lambda: (ran.append("done"), done.set()))
    assert done.wait(timeout=5.0), "任务 5 秒内未在线程池执行"
    assert QThreadPool.globalInstance().waitForDone(5000)
    assert ran == ["done"]


def test_a3_submit_runs_task_off_main_thread() -> None:
    """submit 的任务不在主线程执行（16-17 的异步语义）。"""
    _ensure_app()
    executor = QtAsyncExecutor()
    done = threading.Event()
    thread_ids: list[int] = []
    executor.submit(lambda: (thread_ids.append(threading.get_ident()), done.set()))
    assert done.wait(timeout=5.0)
    assert QThreadPool.globalInstance().waitForDone(5000)
    assert len(thread_ids) == 1
    assert thread_ids[0] != threading.get_ident()


def test_a4_submit_runs_each_task_once() -> None:
    """多次 submit 各执行一次（16-17）。"""
    _ensure_app()
    executor = QtAsyncExecutor()
    done = threading.Event()
    ran: list[int] = []
    remaining = [3]

    def _task(n: int) -> None:
        ran.append(n)
        remaining[0] -= 1
        if remaining[0] == 0:
            done.set()

    for n in (1, 2, 3):
        executor.submit(lambda n=n: _task(n))
    assert done.wait(timeout=5.0)
    assert QThreadPool.globalInstance().waitForDone(5000)
    assert sorted(ran) == [1, 2, 3]


def test_a5_executor_holds_global_pool() -> None:
    """执行器持有 QThreadPool 全局实例（__init__ 12 行直锁）。"""
    assert QtAsyncExecutor()._thread_pool is QThreadPool.globalInstance()


# ---------------------------------------------------------------- B: NoopCharStatsRepository
def test_b1_get_batch_returns_empty() -> None:
    """get_batch 返回空列表（16）。"""
    assert NoopCharStatsRepository().get_batch(["a", "b"]) == []


def test_b2_get_chars_by_sort_returns_empty_defaults() -> None:
    """get_chars_by_sort 默认参数返回空列表（24）。"""
    assert NoopCharStatsRepository().get_chars_by_sort() == []


def test_b3_get_chars_by_sort_returns_empty_explicit() -> None:
    """get_chars_by_sort 显式参数返回空列表（24）。"""
    repo = NoopCharStatsRepository()
    assert (
        repo.get_chars_by_sort(
            sort_mode="weighted",
            weights={"error_rate": 1.0, "total_count": 0.5, "error_count": 0.5},
            n=5,
        )
        == []
    )


def test_b4_get_weakest_chars_returns_empty() -> None:
    """get_weakest_chars 返回空列表（27）。"""
    assert NoopCharStatsRepository().get_weakest_chars(10) == []


def test_b5_get_dirty_returns_empty() -> None:
    """get_dirty 返回空列表（39）。"""
    assert NoopCharStatsRepository().get_dirty() == []


def test_b6_mark_synced_is_noop() -> None:
    """mark_synced 无操作、返回 None（42）。"""
    assert NoopCharStatsRepository().mark_synced(["a"], "2026-12-07T00:00:00") is None


def test_b7_replace_all_is_noop() -> None:
    """replace_all 无操作、返回 None（45）。"""
    assert NoopCharStatsRepository().replace_all([CharStat(char="a")]) is None


def test_b8_already_covered_surface_locked() -> None:
    """其余已覆盖表面直锁：子集自闭合，不依赖全量带到。"""
    repo = NoopCharStatsRepository()
    assert repo.init_db() is None
    assert repo.get("a") is None
    assert repo.save(CharStat(char="a")) is None
    assert repo.save_batch([CharStat(char="a")]) is None
    assert repo.get_all() == []
    assert repo.add_daily_batch([DailyCharStat(day="2026-12-07", char="a")]) is None
    assert repo.get_daily_range("2026-12-01", "2026-12-07") == []


# ---------------------------------------------------------------- C: LoadTrainerSegmentUseCase
def test_c1_load_segment_forwards_all_kwargs() -> None:
    """load_segment 全量转发位置参数与关键字参数并原样返回（20）。"""
    service = _FakeTrainerService()
    use_case = LoadTrainerSegmentUseCase(service)  # type: ignore[arg-type]
    result = use_case.load_segment(
        "t1", segment_index=2, group_size=3, full_shuffle=True, seed=42
    )
    assert result is service.segment
    assert service.calls == [
        (
            "load_trainer",
            ("t1",),
            {
                "group_size": 3,
                "segment_index": 2,
                "full_shuffle": True,
                "seed": 42,
            },
        )
    ]


def test_c2_load_segment_defaults() -> None:
    """load_segment 默认 full_shuffle=False、seed=None（20）。"""
    service = _FakeTrainerService()
    use_case = LoadTrainerSegmentUseCase(service)  # type: ignore[arg-type]
    assert use_case.load_segment("t1", segment_index=0, group_size=3) is service.segment
    assert service.calls == [
        (
            "load_trainer",
            ("t1",),
            {
                "group_size": 3,
                # ADR-719：段号钳 [1, Qt 界]，0 归一为 1。
                "segment_index": 1,
                "full_shuffle": False,
                "seed": None,
            },
        )
    ]


def test_c3_current_segment_delegates() -> None:
    """current_segment 转发并原样返回（29）。"""
    service = _FakeTrainerService()
    use_case = LoadTrainerSegmentUseCase(service)  # type: ignore[arg-type]
    assert use_case.current_segment() is service.segment
    assert service.calls == [("current_segment", (), {})]


def test_c4_next_segment_delegates() -> None:
    """next_segment 转发并原样返回（32）。"""
    service = _FakeTrainerService()
    use_case = LoadTrainerSegmentUseCase(service)  # type: ignore[arg-type]
    assert use_case.next_segment() is service.segment
    assert service.calls == [("next_segment", (), {})]


def test_c5_previous_segment_delegates() -> None:
    """previous_segment 转发并原样返回（35）。"""
    service = _FakeTrainerService()
    use_case = LoadTrainerSegmentUseCase(service)  # type: ignore[arg-type]
    assert use_case.previous_segment() is service.segment
    assert service.calls == [("previous_segment", (), {})]


def test_c6_set_segment_forwards_index() -> None:
    """set_segment 转发 index 并原样返回（39）。"""
    service = _FakeTrainerService()
    use_case = LoadTrainerSegmentUseCase(service)  # type: ignore[arg-type]
    assert use_case.set_segment(4) is service.segment
    assert service.calls == [("set_segment", (4,), {})]


def test_c7_shuffle_current_group_delegates() -> None:
    """shuffle_current_group 转发并原样返回（42）。"""
    service = _FakeTrainerService()
    use_case = LoadTrainerSegmentUseCase(service)  # type: ignore[arg-type]
    assert use_case.shuffle_current_group() is service.segment
    assert service.calls == [("shuffle_current_group", (), {})]
