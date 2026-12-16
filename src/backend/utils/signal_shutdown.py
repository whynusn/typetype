"""信号优雅退出单点（ADR-752）。

此前应用不装任何信号处理：

- SIGTERM（注销、systemd stop、任务管理器结束任务、
  ``kill`` 默认信号）由操作系统直接杀进程，
  ``main.shutdown()`` 永不执行——退出前 flush 的
  暂存落盘（ADR-682/683/684 的待落盘重试）与字统计
  flush 全部丢失，用户刚打的成绩/刚改的设置凭空消失。
- SIGINT（终端 Ctrl+C）更隐蔽：Python 默认 handler 只在
  解释器执行字节码时跑，而 ``QApplication.exec()`` 是
  C++ 事件循环、长期不回 Python，Ctrl+C 被无限期吞掉，
  终端里启动的应用按 Ctrl+C 毫无反应，只能另开终端 kill。

修法是 Qt + CPython 的标准 self-pipe 组合：

- ``signal.set_wakeup_fd`` 把信号号写进 socketpair，
  ``QSocketNotifier`` 在 Qt 事件循环里收到后调
  ``app.quit()``——exec 正常返回，``main`` 随即走既有
  ``shutdown()`` flush 全链，与点窗口关闭按钮同一条路。
- Python 侧 handler 只做占位（抑制默认动作）；真正的
  退出决定在 notifier 回调里做，不在信号上下文里碰 Qt。
- 收到第一个信号即恢复默认 handler 并摘掉 wakeup fd：
  退出流程若卡死，第二个 SIGTERM/SIGINT 立即强杀，
  不把用户锁在「杀不掉」里。
- ``received_signal`` 记录信号号，main 据此以
  ``128 + 信号号`` 退出（shell/systemd 约定），
  flush 完成不等于「成功退出」的假象。
- 装不上就降级为旧行为、绝不成为新的启动失败源：
  非主线程、已有他人 wakeup fd（不抢）、平台不支持
  set_wakeup_fd 时回落 QTimer 心跳让 Python handler
  有机会执行（handler 里直接 quit）；全失败返回 None。
- Windows：SIGTERM 不由控制台产生，装了无害；
  SIGINT/SIGBREAK（Ctrl+C/Ctrl+Break）同路生效。
  SIGHUP（POSIX 关终端）一并纳入——终端关掉时同样
  先 flush 再走。
- 继承的信号阻塞掩码（ADR-761）：父进程若在
  exec 前阻塞了 SIGTERM/SIGINT/SIGHUP（部分
  进程管理器、守护化工具与测试驱动会这么做），
  掩码跨 exec 继承——handler 装得再对也永远
  收不到投递，SIGTERM/Ctrl+C 全无反应，只能
  SIGKILL，flush 与 ADR-752 之前一样全丢。
  安装收尾时解除本模块所管信号的阻塞（handler
  与 wakeup fd 都就绪之后才解除，启动期挂起的
  信号随即按优雅退出投递）；close() 恢复继承
  的掩码，不改宿主。未管信号（SIGQUIT 等）
  不动。
"""

from __future__ import annotations

import signal
import socket
from typing import TYPE_CHECKING

from PySide6.QtCore import QSocketNotifier, QTimer

if TYPE_CHECKING:
    from PySide6.QtCore import QCoreApplication


def _default_signals() -> tuple[int, ...]:
    names = ("SIGINT", "SIGTERM", "SIGHUP", "SIGBREAK")
    found = []
    for name in names:
        value = getattr(signal, name, None)
        if isinstance(value, int) and value not in found:
            found.append(value)
    return tuple(found)


class GracefulSignalShutdown:
    """已安装的信号优雅退出句柄；main 持有至进程结束。"""

    def __init__(self, app: QCoreApplication) -> None:
        self._app = app
        self.received_signal: int | None = None
        self._installed: list[int] = []
        self._previous: dict[int, object] = {}
        self._reader: socket.socket | None = None
        self._writer: socket.socket | None = None
        self._notifier: QSocketNotifier | None = None
        self._timer: QTimer | None = None
        self._wakeup_owned = False
        self._closed = False
        # ADR-761：继承掩码里被阻塞的所管信号，close 时恢复。
        self._previously_blocked: list[int] = []

    def _on_python_signal(self, signum: int, _frame: object) -> None:
        # wakeup fd 路径下本函数只占位（退出由 notifier 做）；
        # QTimer 回落路径下信号在此真正处理。
        if self._notifier is None:
            self._begin_quit(signum)

    def _on_wakeup_readable(self, _fd: int) -> None:
        signum: int | None = None
        if self._reader is not None:
            try:
                data = self._reader.recv(64)
            except OSError:
                data = b""
            if data:
                signum = data[0]
        self._begin_quit(signum)

    def _begin_quit(self, signum: int | None) -> None:
        if self.received_signal is not None:
            return
        self.received_signal = signum if signum is not None else signal.SIGTERM
        # 先恢复默认动作：退出卡死时第二个信号可强杀。
        self._restore_handlers()
        self._app.quit()

    def _restore_handlers(self) -> None:
        for signum in self._installed:
            try:
                signal.signal(signum, signal.SIG_DFL)
            except (OSError, ValueError):
                pass
        self._installed = []
        if self._wakeup_owned:
            try:
                signal.set_wakeup_fd(-1)
            except (OSError, ValueError):
                pass
            self._wakeup_owned = False
        if self._notifier is not None:
            self._notifier.setEnabled(False)
        if self._timer is not None:
            self._timer.stop()

    def _unblock_inherited_mask(self) -> None:
        """解除继承掩码对所管信号的阻塞（ADR-761）。

        必须在 handler 与 wakeup fd/心跳都就绪之后调用：
        启动期已挂起的信号解除瞬间即投递，走优雅退出
        而不是默认动作。平台无 pthread_sigmask（Windows）
        或调用失败一律降级为旧行为。
        """
        pthread_sigmask = getattr(signal, "pthread_sigmask", None)
        if pthread_sigmask is None or not self._installed:
            return
        try:
            current = pthread_sigmask(signal.SIG_BLOCK, [])
            self._previously_blocked = [
                signum for signum in self._installed if signum in current
            ]
            if self._previously_blocked:
                pthread_sigmask(signal.SIG_UNBLOCK, self._previously_blocked)
        except (OSError, ValueError):
            self._previously_blocked = []

    def close(self) -> None:
        """摘除全部安装（测试/重复安装前用）；幂等。"""
        if self._closed:
            return
        self._closed = True
        self._restore_handlers()
        # ADR-761：恢复继承的阻塞掩码，宿主状态原样。
        # _restore_handlers（首个信号后）不走这里，
        # 第二个信号强杀的口径不受影响。
        pthread_sigmask = getattr(signal, "pthread_sigmask", None)
        if pthread_sigmask is not None and self._previously_blocked:
            try:
                pthread_sigmask(signal.SIG_BLOCK, self._previously_blocked)
            except (OSError, ValueError):
                pass
            self._previously_blocked = []
        for signum, handler in self._previous.items():
            try:
                signal.signal(signum, handler)  # type: ignore[arg-type]
            except (OSError, ValueError):
                pass
        self._previous = {}
        for sock in (self._reader, self._writer):
            if sock is not None:
                try:
                    sock.close()
                except OSError:
                    pass
        self._reader = self._writer = None


def install_graceful_signal_shutdown(
    app: QCoreApplication,
) -> GracefulSignalShutdown | None:
    """给 Qt 应用装信号优雅退出；装不上返回 None（旧行为）。"""
    handle = GracefulSignalShutdown(app)
    signals = _default_signals()
    try:
        for signum in signals:
            handle._previous[signum] = signal.getsignal(signum)
    except (OSError, ValueError):
        return None
    installed_any = False
    for signum in signals:
        try:
            signal.signal(signum, handle._on_python_signal)
        except (OSError, ValueError):
            continue
        handle._installed.append(signum)
        installed_any = True
    if not installed_any:
        return None
    # self-pipe：已有他人 wakeup fd 时不抢，回落心跳。
    try:
        existing = signal.set_wakeup_fd(-1)
    except (OSError, ValueError):
        existing = -2  # 平台不支持，同样回落心跳
    if existing == -1:
        try:
            reader, writer = socket.socketpair()
            reader.setblocking(False)
            writer.setblocking(False)
            signal.set_wakeup_fd(writer.fileno())
        except (OSError, ValueError):
            existing = -2
        else:
            handle._reader, handle._writer = reader, writer
            handle._wakeup_owned = True
            notifier = QSocketNotifier(reader.fileno(), QSocketNotifier.Type.Read, app)
            notifier.activated.connect(handle._on_wakeup_readable)
            handle._notifier = notifier
    if existing != -1:
        if existing >= 0:  # 恢复他人的 wakeup fd，原样不动
            try:
                signal.set_wakeup_fd(existing)
            except (OSError, ValueError):
                pass
        # 心跳回落：周期性回 Python 执行字节码，
        # 让占位 handler 有机会真正处理信号。
        timer = QTimer(app)
        timer.setInterval(200)
        timer.timeout.connect(lambda: None)
        timer.start()
        handle._timer = timer
    # ADR-761：handler 与投递通道就绪后才解除继承的
    # 阻塞掩码，挂起信号随即走优雅退出。
    handle._unblock_inherited_mask()
    return handle
