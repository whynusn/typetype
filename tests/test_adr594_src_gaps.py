"""ADR-594: mac_key_listener.py 剩余单点盲区目标测试收口。

生产代码零改动；只锁 mac_key_listener.py 的剩余分支。
缺口来源：ADR-593 轮全量覆盖报告（mac_key_listener.py 45%，93 句 /
47 缺失 / 2 未走完弧），为全仓 src/ 缺失最多。分类结论（本轮实测）：
47 句全部可测，无平台残留——start/stop/_load_quartz/_run_event_loop/
_handle_event 的剩余分支与 7 个 protocol stub，全部可用 FakeQuartz +
sys.modules 注入 + 真实线程驱动（fake 的 CFRunLoopRun 为 no-op，线程
立即退出），无需真实 macOS / Quartz。
分组：A start()、B stop()、C protocol stubs、D _run_event_loop、
E _load_quartz、F _handle_event 剩余分支（无 quartz / tap 禁用重启用 /
快捷键 + 退格键仍发射）。
"""

from __future__ import annotations

import sys
import threading
from types import ModuleType
from unittest.mock import MagicMock

import pytest

from src.backend.integration.mac_key_listener import MacKeyListener
from src.backend.ports.key_codes import KeyCodes


class FakeQuartz:
    """记录调用的 Quartz 替身：常量为类属性，调用记入实例列表。"""

    kCGEventKeyDown = 10
    kCGEventFlagsChanged = 12
    kCGEventTapDisabledByTimeout = -1
    kCGEventTapDisabledByUserInput = -2
    kCGKeyboardEventKeycode = 99
    kCGEventFlagMaskShift = 1 << 17
    kCGEventFlagMaskControl = 1 << 18
    kCGEventFlagMaskAlternate = 1 << 19
    kCGEventFlagMaskCommand = 1 << 20
    kCGSessionEventTap = 0
    kCGHeadInsertEventTap = 1
    kCGEventTapOptionListenOnly = 2
    kCFRunLoopCommonModes = "common"

    def __init__(self, tap: object | None = "fake-tap") -> None:
        self.tap = tap
        self.mask_bit_calls: list[int] = []
        self.tap_create_calls: list[tuple] = []
        self.enable_calls: list[tuple] = []
        self.run_loop_source_calls: list[tuple] = []
        self.run_loop_add_calls: list[tuple] = []
        self.run_loop_run_calls: int = 0
        self.run_loop_stop_calls: list[object] = []
        self.loop = "fake-run-loop"
        self.source = "fake-run-loop-source"

    def CGEventMaskBit(self, event_type: int) -> int:
        self.mask_bit_calls.append(event_type)
        return 1 << event_type

    def CGEventTapCreate(
        self, tap: int, place: int, options: int, mask: int, callback, refcon
    ) -> object | None:
        self.tap_create_calls.append((tap, place, options, mask, callback, refcon))
        return self.tap

    def CGEventTapEnable(self, tap: object, enabled: bool) -> None:
        self.enable_calls.append((tap, enabled))

    def CFMachPortCreateRunLoopSource(self, allocator, port, order: int) -> object:
        self.run_loop_source_calls.append((allocator, port, order))
        return self.source

    def CFRunLoopGetCurrent(self) -> object:
        return self.loop

    def CFRunLoopAddSource(self, loop: object, source: object, mode: object) -> None:
        self.run_loop_add_calls.append((loop, source, mode))

    def CFRunLoopRun(self) -> None:
        self.run_loop_run_calls += 1

    def CFRunLoopStop(self, loop: object) -> None:
        self.run_loop_stop_calls.append(loop)

    @staticmethod
    def CGEventGetIntegerValueField(event, field: int) -> int:
        return int(getattr(event, "key_code", event))

    @staticmethod
    def CGEventGetFlags(event) -> int:
        return int(getattr(event, "flags", 0))


class FakeEvent:
    def __init__(self, key_code: int, flags: int = 0) -> None:
        self.key_code = key_code
        self.flags = flags


def _listener_with_quartz(fake: FakeQuartz) -> MacKeyListener:
    listener = MacKeyListener()
    listener._quartz = fake
    return listener


def _emitted(listener: MacKeyListener) -> list[tuple[int, str]]:
    events: list[tuple[int, str]] = []
    listener.keyPressed.connect(
        lambda key_code, device: events.append((key_code, device))
    )
    return events


# A start()


def _raise_if_loaded() -> None:
    raise AssertionError("must not load quartz")


def test_adr594_a1_alive_thread_returns_early_without_loading_quartz(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    listener = MacKeyListener()
    listener._thread = MagicMock(spec=threading.Thread)
    listener._thread.is_alive.return_value = True
    monkeypatch.setattr(listener, "_load_quartz", _raise_if_loaded)
    listener.start()
    assert listener._quartz is None
    assert listener._event_tap is None


def test_adr594_a2_tap_creation_failure_raises_permission_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = FakeQuartz(tap=None)
    listener = MacKeyListener()
    monkeypatch.setattr(listener, "_load_quartz", lambda: fake)
    with pytest.raises(RuntimeError) as excinfo:
        listener.start()
    assert "macOS 键盘监听不可用" in str(excinfo.value)
    assert "输入监控" in str(excinfo.value)
    assert listener._quartz is None
    assert listener._thread is None
    assert len(fake.tap_create_calls) == 1
    tap, place, options, mask, callback, refcon = fake.tap_create_calls[0]
    assert tap == FakeQuartz.kCGSessionEventTap
    assert place == FakeQuartz.kCGHeadInsertEventTap
    assert options == FakeQuartz.kCGEventTapOptionListenOnly
    assert mask == 1 << FakeQuartz.kCGEventKeyDown
    assert callback == listener._handle_event
    assert refcon is None


def test_adr594_a3_happy_path_starts_named_daemon_thread_and_run_loop(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = FakeQuartz()
    listener = MacKeyListener()
    monkeypatch.setattr(listener, "_load_quartz", lambda: fake)
    listener.start()
    assert listener._quartz is fake
    assert listener._event_tap == "fake-tap"
    assert isinstance(listener._thread, threading.Thread)
    assert listener._thread.name == "typetype-macos-key-listener"
    assert listener._thread.daemon is True
    listener._thread.join(timeout=5)
    assert not listener._thread.is_alive()
    assert listener._run_loop == "fake-run-loop"
    assert fake.run_loop_source_calls == [(None, "fake-tap", 0)]
    assert fake.run_loop_add_calls == [
        ("fake-run-loop", "fake-run-loop-source", "common")
    ]
    assert fake.enable_calls == [("fake-tap", True)]
    assert fake.run_loop_run_calls == 1


def test_adr594_a4_dead_thread_does_not_block_start(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = FakeQuartz()
    listener = MacKeyListener()
    listener._thread = threading.Thread()
    assert listener._thread.is_alive() is False
    monkeypatch.setattr(listener, "_load_quartz", lambda: fake)
    listener.start()
    assert listener._quartz is fake
    assert listener._event_tap == "fake-tap"
    listener._thread.join(timeout=5)
    assert not listener._thread.is_alive()


def test_adr594_a5_blocked_quartz_import_raises_missing_dependency(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(sys.modules, "Quartz", None)
    listener = MacKeyListener()
    with pytest.raises(RuntimeError) as excinfo:
        listener.start()
    assert "缺少 macOS Quartz 监听依赖" in str(excinfo.value)
    assert isinstance(excinfo.value.__cause__, ImportError)


# B stop()


def test_adr594_b1_stop_fresh_listener_is_noop() -> None:
    listener = MacKeyListener()
    listener.stop()
    assert listener._thread is None
    assert listener._run_loop is None
    assert listener._event_tap is None


def test_adr594_b2_stop_full_state_disables_tap_stops_loop_joins_thread() -> None:
    fake = FakeQuartz()
    listener = MacKeyListener()
    listener._quartz = fake
    listener._event_tap = "fake-tap"
    listener._run_loop = "fake-run-loop"
    thread = MagicMock(spec=threading.Thread)
    thread.is_alive.return_value = True
    listener._thread = thread
    listener.stop()
    assert fake.enable_calls == [("fake-tap", False)]
    assert fake.run_loop_stop_calls == ["fake-run-loop"]
    thread.join.assert_called_once_with(timeout=1)
    assert listener._thread is None
    assert listener._run_loop is None
    assert listener._event_tap is None
    assert listener._quartz is fake


def test_adr594_b3_stop_without_tap_skips_enable_but_stops_loop() -> None:
    fake = FakeQuartz()
    listener = MacKeyListener()
    listener._quartz = fake
    listener._event_tap = None
    listener._run_loop = "fake-run-loop"
    listener.stop()
    assert fake.enable_calls == []
    assert fake.run_loop_stop_calls == ["fake-run-loop"]
    assert listener._run_loop is None


def test_adr594_b4_stop_without_run_loop_skips_stop_but_disables_tap() -> None:
    fake = FakeQuartz()
    listener = MacKeyListener()
    listener._quartz = fake
    listener._event_tap = "fake-tap"
    listener._run_loop = None
    listener.stop()
    assert fake.enable_calls == [("fake-tap", False)]
    assert fake.run_loop_stop_calls == []
    assert listener._event_tap is None


def test_adr594_b5_stop_dead_thread_does_not_join() -> None:
    listener = MacKeyListener()
    thread = MagicMock(spec=threading.Thread)
    thread.is_alive.return_value = False
    listener._thread = thread
    listener.stop()
    thread.join.assert_not_called()
    assert listener._thread is None


def test_adr594_b6_stop_without_quartz_joins_alive_thread_only() -> None:
    listener = MacKeyListener()
    thread = MagicMock(spec=threading.Thread)
    thread.is_alive.return_value = True
    listener._thread = thread
    listener.stop()
    thread.join.assert_called_once_with(timeout=1)
    assert listener._thread is None


# C protocol stubs（macOS 无设备枚举概念，不会调用）


def test_adr594_c1_get_all_devices_returns_empty() -> None:
    assert MacKeyListener().get_all_devices() == []


def test_adr594_c2_get_selected_device_paths_returns_empty() -> None:
    assert MacKeyListener().get_selected_device_paths() == []


def test_adr594_c3_set_selected_device_paths_is_noop() -> None:
    MacKeyListener().set_selected_device_paths(["/dev/input/event0"])
    assert MacKeyListener().get_selected_device_paths() == []


def test_adr594_c4_has_selected_devices_returns_false() -> None:
    assert MacKeyListener().has_selected_devices() is False


def test_adr594_c5_get_active_device_paths_returns_empty() -> None:
    assert MacKeyListener().get_active_device_paths() == []


def test_adr594_c6_restart_with_selection_is_noop() -> None:
    listener = MacKeyListener()
    listener.restart_with_selection(["/dev/input/event0"])
    assert listener._thread is None


def test_adr594_c7_restart_auto_detect_is_noop() -> None:
    listener = MacKeyListener()
    listener.restart_auto_detect()
    assert listener._thread is None


# D _run_event_loop()


def test_adr594_d1_run_event_loop_without_quartz_returns() -> None:
    listener = MacKeyListener()
    listener._run_event_loop()
    assert listener._run_loop is None


def test_adr594_d2_run_event_loop_without_tap_returns() -> None:
    fake = FakeQuartz()
    listener = _listener_with_quartz(fake)
    listener._event_tap = None
    listener._run_event_loop()
    assert listener._run_loop is None
    assert fake.run_loop_source_calls == []
    assert fake.run_loop_run_calls == 0


def test_adr594_d3_run_event_loop_full_path_wires_source_and_runs() -> None:
    fake = FakeQuartz()
    listener = _listener_with_quartz(fake)
    listener._event_tap = "fake-tap"
    listener._run_event_loop()
    assert listener._run_loop == "fake-run-loop"
    assert fake.run_loop_source_calls == [(None, "fake-tap", 0)]
    assert fake.run_loop_add_calls == [
        ("fake-run-loop", "fake-run-loop-source", "common")
    ]
    assert fake.enable_calls == [("fake-tap", True)]
    assert fake.run_loop_run_calls == 1


# E _load_quartz()


def test_adr594_e1_load_quartz_blocked_import_raises_with_cause(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(sys.modules, "Quartz", None)
    with pytest.raises(RuntimeError) as excinfo:
        MacKeyListener._load_quartz()
    assert "缺少 macOS Quartz 监听依赖" in str(excinfo.value)
    assert "pyobjc-framework-Quartz" in str(excinfo.value)
    assert isinstance(excinfo.value.__cause__, ImportError)


def test_adr594_e2_load_quartz_returns_imported_module(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    module = ModuleType("Quartz")
    module.marker = "fake-quartz-module"
    monkeypatch.setitem(sys.modules, "Quartz", module)
    assert MacKeyListener._load_quartz() is module


# F _handle_event() 剩余分支


def test_adr594_f1_handle_event_without_quartz_returns_event_unchanged() -> None:
    listener = MacKeyListener()
    event = FakeEvent(8)
    assert (
        listener._handle_event(None, FakeQuartz.kCGEventKeyDown, event, None) is event
    )


def test_adr594_f2_disabled_by_timeout_reenables_tap_and_returns_event() -> None:
    fake = FakeQuartz()
    listener = _listener_with_quartz(fake)
    listener._event_tap = "fake-tap"
    event = FakeEvent(8)
    result = listener._handle_event(
        None, FakeQuartz.kCGEventTapDisabledByTimeout, event, None
    )
    assert result is event
    assert fake.enable_calls == [("fake-tap", True)]


def test_adr594_f3_disabled_by_user_input_without_tap_skips_enable() -> None:
    fake = FakeQuartz()
    listener = _listener_with_quartz(fake)
    listener._event_tap = None
    event = FakeEvent(8)
    result = listener._handle_event(
        None, FakeQuartz.kCGEventTapDisabledByUserInput, event, None
    )
    assert result is event
    assert fake.enable_calls == []


def test_adr594_f4_control_backspace_still_emits() -> None:
    fake = FakeQuartz()
    listener = _listener_with_quartz(fake)
    events = _emitted(listener)
    result = listener._handle_event(
        None,
        FakeQuartz.kCGEventKeyDown,
        FakeEvent(51, FakeQuartz.kCGEventFlagMaskControl),
        None,
    )
    assert result is not None
    assert events == [(KeyCodes.macos_keycode(51), "macOS keyboard")]
    assert KeyCodes.is_backspace(events[0][0]) is True


def test_adr594_f5_control_regular_key_does_not_emit() -> None:
    fake = FakeQuartz()
    listener = _listener_with_quartz(fake)
    events = _emitted(listener)
    listener._handle_event(
        None,
        FakeQuartz.kCGEventKeyDown,
        FakeEvent(8, FakeQuartz.kCGEventFlagMaskControl),
        None,
    )
    assert events == []


def test_adr594_f6_command_forward_delete_still_emits() -> None:
    fake = FakeQuartz()
    listener = _listener_with_quartz(fake)
    events = _emitted(listener)
    listener._handle_event(
        None,
        FakeQuartz.kCGEventKeyDown,
        FakeEvent(117, FakeQuartz.kCGEventFlagMaskCommand),
        None,
    )
    assert events == [(KeyCodes.macos_keycode(117), "macOS keyboard")]
    assert KeyCodes.is_backspace(events[0][0]) is True
