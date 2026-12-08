"""ADR-470（I14a）：键盘设备扫描走 worker。

- bridge.refreshInputDevices() 异步派发 evdev 扫描到 QThreadPool，
  GUI 线程只派发；完成后在主线程更新缓存并发 keyboardDevicesChanged，
  失败发 keyboardDevicesRefreshFailed；返回 bool（True=在飞/完成信号
  随后到，False=无 listener、无信号可等）。
- 在飞时第二发返回 True，不重扫；守卫在完成/失败两路清零。
- listAvailableInputDevices() 只读缓存，不再同步首扫；首扫由 QML
  首次填表时调 refreshInputDevices() 派发。
"""

import threading
import time
from pathlib import Path
from unittest.mock import MagicMock

from PySide6.QtCore import QThreadPool
from PySide6.QtGui import QGuiApplication

from src.backend.application.gateways.score_gateway import ScoreGateway
from src.backend.application.session_context import TypingSessionContext
from src.backend.application.usecases.load_text_usecase import LoadTextUseCase
from src.backend.config.runtime_config import RuntimeConfig
from src.backend.domain.services.char_stats_service import CharStatsService
from src.backend.domain.services.typing_service import TypingService
from src.backend.integration.noop_char_stats_repository import (
    NoopCharStatsRepository,
)
from src.backend.models.dto.fetched_text import FetchedText
from src.backend.presentation.adapters.char_stats_adapter import CharStatsAdapter
from src.backend.presentation.adapters.text_adapter import TextAdapter
from src.backend.presentation.adapters.typing_adapter import TypingAdapter
from src.backend.presentation.bridge import Bridge
from tests.sync_thread_pool import SyncThreadPool


def _ensure_app() -> QGuiApplication:
    # 必须是 QGuiApplication 而非 QCoreApplication：纯 QCoreApplication
    # 下 QGuiApplication.clipboard() 返回非空但 setText() 会段错误
    # （offscreen 平台无 core 应用的剪贴板集成），而本文件在全量中按
    # 字母序最先跑，会毒化后继测试的单例应用（ADR-459 同款，见 AGENTS.md）。
    app = QGuiApplication.instance()
    if app is None:
        app = QGuiApplication(["test"])
    return app


def _spin_event_loop(
    app: QGuiApplication,
    timeout_s: float = 5.0,
    done=None,
) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if done is not None and done():
            return
        app.processEvents()
        time.sleep(0.005)


class _FakeKeyListener:
    """可控键盘监听器：扫描可阻塞/可抛错，返回固定设备表。"""

    def __init__(self) -> None:
        self.keyPressed = MagicMock()
        self.scan_calls = 0
        self.scan_threads: list[int] = []
        self.entered = threading.Event()
        self.release = threading.Event()
        self.block = False
        self.raise_error: Exception | None = None
        self.devices = [
            {
                "path": "/dev/input/by-id/usb-Keyboard-event-kbd",
                "name": "Test Keyboard",
                "type": "keyboard",
                "is_keyboard": True,
            },
            {
                "path": "/dev/input/by-id/usb-Mouse-event-mouse",
                "name": "Test Mouse",
                "type": "mouse",
                "is_keyboard": False,
            },
        ]

    def get_all_devices(self) -> list[dict]:
        self.scan_calls += 1
        self.scan_threads.append(threading.get_ident())
        if self.raise_error is not None:
            raise self.raise_error
        if self.block:
            self.entered.set()
            assert self.release.wait(timeout=5.0), "worker 未在 5 秒内被放行"
        return [dict(d) for d in self.devices]

    def get_selected_device_paths(self) -> list[str]:
        return []

    def get_active_device_paths(self) -> list[str]:
        return []

    def has_selected_devices(self) -> bool:
        return False


def _make_bridge(tmp_path: Path, key_listener=None) -> Bridge:
    """最小真实 Bridge：打字 / 文本适配器真实，字符统计走同步池。"""
    runtime_config = RuntimeConfig(_config_path=str(tmp_path / "config.json"))
    char_stats_service = CharStatsService(repository=NoopCharStatsRepository())
    typing_service = TypingService(char_stats_service=char_stats_service)
    typing_adapter = TypingAdapter(
        typing_service=typing_service,
        score_gateway=MagicMock(spec=ScoreGateway),
        session_context=TypingSessionContext(),
    )
    text_gateway = MagicMock()
    text_gateway.plan_load.return_value = None
    text_gateway.load_from_plan.return_value = (
        True,
        FetchedText(content="", text_id=0, title=""),
        "",
    )
    text_adapter = TextAdapter(
        runtime_config=runtime_config,
        load_text_usecase=LoadTextUseCase(
            text_gateway=text_gateway,
            clipboard_reader=MagicMock(),
        ),
        local_text_loader=MagicMock(),
    )
    char_stats_adapter = CharStatsAdapter(char_stats_service=char_stats_service)
    char_stats_adapter._thread_pool = SyncThreadPool()
    return Bridge(
        typing_adapter=typing_adapter,
        text_adapter=text_adapter,
        char_stats_adapter=char_stats_adapter,
        key_listener=key_listener,
    )


def test_refresh_runs_on_worker_thread_and_signals_on_main(
    tmp_path: Path,
) -> None:
    """扫描在 worker 线程跑：调用返回时 worker 仍被挡住，信号未发、缓存未更新。"""
    app = _ensure_app()
    listener = _FakeKeyListener()
    listener.block = True
    bridge = _make_bridge(tmp_path, key_listener=listener)

    changed: list[bool] = []
    bridge.keyboardDevicesChanged.connect(lambda: changed.append(True))

    assert bridge.refreshInputDevices() is True
    assert listener.entered.wait(timeout=5.0), "worker 未在 5 秒内开始扫描"
    assert changed == []
    assert bridge._cached_devices is None
    assert bridge._refreshing_devices is True
    assert listener.scan_threads[0] != threading.get_ident()

    listener.release.set()
    _spin_event_loop(app, done=lambda: len(changed) == 1)
    QThreadPool.globalInstance().waitForDone(5000)
    app.processEvents()

    assert len(changed) == 1
    assert bridge._refreshing_devices is False
    assert bridge._cached_devices is not None
    assert [d["name"] for d in bridge._cached_devices] == [
        "Test Keyboard",
        "Test Mouse",
    ]


def test_second_call_while_inflight_returns_true_without_second_scan(
    tmp_path: Path,
) -> None:
    """在飞时第二发返回 True，不重扫；第一单完成后只发一次信号、守卫清零。"""
    app = _ensure_app()
    listener = _FakeKeyListener()
    listener.block = True
    bridge = _make_bridge(tmp_path, key_listener=listener)

    changed: list[bool] = []
    bridge.keyboardDevicesChanged.connect(lambda: changed.append(True))

    assert bridge.refreshInputDevices() is True
    assert listener.entered.wait(timeout=5.0), "worker 未在 5 秒内开始扫描"
    assert bridge.refreshInputDevices() is True
    assert listener.scan_calls == 1

    listener.release.set()
    _spin_event_loop(app, done=lambda: len(changed) == 1)
    QThreadPool.globalInstance().waitForDone(5000)
    app.processEvents()

    assert len(changed) == 1
    assert listener.scan_calls == 1
    assert bridge._refreshing_devices is False


def test_no_listener_returns_false_without_signal(tmp_path: Path) -> None:
    """无 key listener 时返回 False，不派发、不发信号（QML 应立即清标志）。"""
    app = _ensure_app()
    bridge = _make_bridge(tmp_path, key_listener=None)

    changed: list[bool] = []
    failed: list[str] = []
    bridge.keyboardDevicesChanged.connect(lambda: changed.append(True))
    bridge.keyboardDevicesRefreshFailed.connect(failed.append)

    assert bridge.refreshInputDevices() is False
    _spin_event_loop(app, timeout_s=0.5)
    QThreadPool.globalInstance().waitForDone(5000)
    app.processEvents()

    assert changed == []
    assert failed == []
    assert bridge._cached_devices is None
    assert bridge._refreshing_devices is False


def test_scan_failure_emits_refresh_failed_and_clears_guard(
    tmp_path: Path,
) -> None:
    """扫描抛错时发 keyboardDevicesRefreshFailed、不发 changed，守卫清零可再扫。"""
    app = _ensure_app()
    listener = _FakeKeyListener()
    listener.raise_error = OSError("cannot open /dev/input/event0")
    bridge = _make_bridge(tmp_path, key_listener=listener)

    changed: list[bool] = []
    failed: list[str] = []
    bridge.keyboardDevicesChanged.connect(lambda: changed.append(True))
    bridge.keyboardDevicesRefreshFailed.connect(failed.append)

    assert bridge.refreshInputDevices() is True
    _spin_event_loop(app, done=lambda: len(failed) == 1)
    QThreadPool.globalInstance().waitForDone(5000)
    app.processEvents()

    assert changed == []
    assert len(failed) == 1
    assert "操作失败" in failed[0]
    assert bridge._refreshing_devices is False
    assert bridge._cached_devices is None

    # 守卫已清：换成可用的扫描可再次派发并成功。
    listener.raise_error = None
    assert bridge.refreshInputDevices() is True
    _spin_event_loop(app, done=lambda: len(changed) == 1)
    QThreadPool.globalInstance().waitForDone(5000)
    app.processEvents()
    assert len(changed) == 1
    assert listener.scan_calls == 2


def test_list_available_input_devices_reads_cache_only(tmp_path: Path) -> None:
    """listAvailableInputDevices 只读缓存：缓存未建返回 [] 且不触发扫描。"""
    app = _ensure_app()
    listener = _FakeKeyListener()
    bridge = _make_bridge(tmp_path, key_listener=listener)

    assert bridge.listAvailableInputDevices() == []
    assert listener.scan_calls == 0

    changed: list[bool] = []
    bridge.keyboardDevicesChanged.connect(lambda: changed.append(True))
    assert bridge.refreshInputDevices() is True
    _spin_event_loop(app, done=lambda: len(changed) == 1)
    QThreadPool.globalInstance().waitForDone(5000)
    app.processEvents()

    assert listener.scan_calls == 1
    devices = bridge.listAvailableInputDevices()
    assert [d["name"] for d in devices] == ["Test Keyboard", "Test Mouse"]
    # 标记由 _apply_device_markers 打上（自动发现模式下活动设备即选中）；
    # 读缓存不触发新的扫描。
    assert all("selected" in d and "active" in d for d in devices)
    assert listener.scan_calls == 1
