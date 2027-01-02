from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, QRunnable, QThreadPool, QTimer, Signal, Slot

from ..application.exception_handler import GlobalExceptionHandler
from ..utils.safe_numbers import clean_bounded_text

# ADR-723：error_prefix 是展示文本（非身份）：非 str / 空回默认，
# 超长截断——容器 str() 不冒充前缀，十万字不进失败信号驻留。
_MAX_ERROR_PREFIX_CHARS = 512


def clean_error_prefix(value: Any, default: str) -> str:
    """清洗 worker 错误前缀：只认非空 str，展示截断（ADR-723）。"""
    cleaned = clean_bounded_text(value, _MAX_ERROR_PREFIX_CHARS)
    return cleaned if cleaned.strip() else default


class WorkerSignals(QObject):
    succeeded = Signal(object)
    failed = Signal(str)
    finished = Signal()


class BaseWorker(QRunnable):
    def __init__(self, task: Callable[[], Any], error_prefix: str = "任务执行失败"):
        super().__init__()
        # QThreadPool 的自动销毁可能早于 queued signal 的处理，导致
        # WorkerSignals 被删除后 succeeded/finished 信号随机丢失。
        # 提交方必须继续持有 worker；这里先关闭危险的默认行为。
        self.setAutoDelete(False)
        # ADR-723：task 非 callable 不在构造期裸崩，run 时走 failed；
        # error_prefix 清洗后驻留，毒化不进失败信号。
        self._task = task if callable(task) else None
        self._error_prefix = clean_error_prefix(error_prefix, "任务执行失败")
        self.signals = WorkerSignals()

    @Slot()
    def run(self) -> None:
        try:
            if self._task is None:
                raise TypeError("worker task is not callable")
            result = self._task()
            self.signals.succeeded.emit(result)
        except Exception as e:
            msg = GlobalExceptionHandler.handle(e)
            self.signals.failed.emit(f"{self._error_prefix}：{msg}")
        finally:
            self.signals.finished.emit()


class WorkerReleaseProxy(QObject):
    """在 Worker 完成后，以稳定的 QObject 接收者释放 owner 的引用。"""

    def __init__(
        self,
        owner: QObject,
        worker: QRunnable,
        release: Callable[[QRunnable], None],
    ) -> None:
        # ADR-723：owner 非 QObject 不裸崩（无 parent）；release
        # 非 callable 视为无动作，不在完成时才崩。
        super().__init__(owner if isinstance(owner, QObject) else None)
        self._worker = worker
        self._release = release if callable(release) else None
        self._released = False

    @Slot()
    def release(self) -> None:
        # ADR-723：幂等——双重 release 只回调一次；回调抛错不跳过
        # deleteLater，也不把异常抛回 Qt 信号派发。
        if self._released:
            return
        self._released = True
        try:
            if self._release is not None:
                self._release(self._worker)
        except Exception:
            pass
        finally:
            self.deleteLater()


class _WorkerReleaseProxy(QObject):
    """把无 owner worker 的释放动作绑定到一个稳定的 QObject 接收者。"""

    def __init__(self, manager: "_WorkerLifetimeManager", worker: QRunnable):
        super().__init__(manager)
        self._manager = manager
        self._worker = worker
        self._released = False

    @Slot()
    def release(self) -> None:
        if self._released:
            return
        self._released = True
        try:
            self._manager.defer_release(self._worker)
        except Exception:
            pass
        finally:
            self.deleteLater()


class _WorkerLifetimeManager(QObject):
    """在主线程延迟释放无 owner worker 的 Python wrapper。

    ``finished`` 的裸 Python 回调会在发射线程直接执行。若它释放了
    worker 的最后一个引用，仍排队在主线程的 ``succeeded``/``failed``
    回调会看到已销毁的 ``WorkerSignals``。使用 QObject proxy 作为接收者，
    让 Qt 的 AutoConnection 在真实线程间排队、在同步测试中直接执行。
    """

    def __init__(self) -> None:
        super().__init__()
        self._workers_by_id: dict[int, QRunnable] = {}
        self._proxies_by_id: dict[int, _WorkerReleaseProxy] = {}
        self._pending_releases: dict[int, QRunnable] = {}

    def retain(self, worker: QRunnable) -> bool:
        # ADR-723：校验在登记前——worker 无 finished 信号（None /
        # 容器 / 属性抛错）整动作拒绝，不先登记后崩泄漏驻留；
        # 重复 retain 同一 worker 不重复建 proxy / 连信号。
        worker_id = id(worker)
        if worker_id in self._workers_by_id:
            return True
        try:
            connect = worker.signals.finished.connect
        except Exception:
            return False
        if not callable(connect):
            return False
        proxy = _WorkerReleaseProxy(self, worker)
        self._workers_by_id[worker_id] = worker
        self._proxies_by_id[worker_id] = proxy
        try:
            connect(proxy.release)
        except Exception:
            self._workers_by_id.pop(worker_id, None)
            self._proxies_by_id.pop(worker_id, None)
            proxy.deleteLater()
            return False
        return True

    @Slot(object)
    def defer_release(self, worker: QRunnable) -> None:
        """等当前事件队列清空后再释放最后一个 Worker 引用。

        ``succeeded``/``failed`` 与 ``finished`` 都可能以 queued event
        进入主线程。即使连接顺序通常稳定，也不能让 finished 的释放动作
        抢在其他业务信号之前销毁 ``WorkerSignals``。
        """
        # ADR-723：未登记者不进 pending 驻留；重复 defer 不重复排 timer。
        worker_id = id(worker)
        if worker_id not in self._workers_by_id:
            return
        if worker_id in self._pending_releases:
            return
        self._pending_releases[worker_id] = worker
        QTimer.singleShot(
            0,
            lambda worker_id=worker_id: self.release_pending(worker_id),
        )

    @Slot(int)
    def release_pending(self, worker_id: int) -> None:
        # ADR-723：id 只认真 int（bool / 容器不查表裸崩）。
        if not isinstance(worker_id, int) or isinstance(worker_id, bool):
            return
        worker = self._pending_releases.pop(worker_id, None)
        if worker is not None:
            self.release_from_main_thread(worker)

    @Slot(object)
    def release_from_main_thread(self, worker: QRunnable) -> None:
        self._workers_by_id.pop(id(worker), None)
        self._proxies_by_id.pop(id(worker), None)
        self._pending_releases.pop(id(worker), None)


_LIFETIME_MANAGER: _WorkerLifetimeManager | None = None


def _worker_lifetime_manager() -> _WorkerLifetimeManager:
    global _LIFETIME_MANAGER
    if _LIFETIME_MANAGER is None:
        _LIFETIME_MANAGER = _WorkerLifetimeManager()
    return _LIFETIME_MANAGER


def retain_worker(worker: QRunnable) -> bool:
    """独立于 Adapter 生命周期保活 worker，直到完成信号处理完毕。

    Adapter 自身仍可持有 worker 以维护业务状态，但 QObject owner 可能在
    worker 完成前销毁。全局 manager 是最后一道 Python 引用，避免
    ``WorkerSignals`` 在 queued signal 交付前被回收。

    ADR-723：worker 形状非法（无 finished 信号）返回 False 且不登记。
    """
    return _worker_lifetime_manager().retain(worker)


def start_worker(thread_pool: QThreadPool, worker: QRunnable) -> bool:
    """提交带 Qt 信号的 worker，并保活至主线程处理完 ``finished``。

    Adapter 通常会把 worker 放入自己的活动集合；对没有自然 owner 的
    一次性后台操作（例如 Bridge 的通用提交器）使用此函数，避免 Python
    wrapper 在 QThreadPool 排队期间被回收。真正的释放槽使用 queued
    connection，避免早于业务 queued 信号释放 wrapper。

    ADR-723：pool / worker 形状校验在登记前——pool 无 start 或
    worker 无 finished 信号整动作拒绝（不先 retain 后崩泄漏）；
    pool.start 抛错回滚登记。成功返回 True，拒绝 / 失败返回 False。
    """
    try:
        start = thread_pool.start
        set_auto_delete = worker.setAutoDelete
    except Exception:
        return False
    if not callable(start) or not callable(set_auto_delete):
        return False
    try:
        set_auto_delete(False)
    except Exception:
        return False
    if not retain_worker(worker):
        return False
    try:
        start(worker)
    except Exception:
        _worker_lifetime_manager().release_from_main_thread(worker)
        return False
    return True
