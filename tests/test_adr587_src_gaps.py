"""ADR-587: global_key_listener.py 剩余单点盲区目标测试收口。

分类（ADR-586 轮全量报告：151 行缺失 / 8 未走完弧，42%）：
- 可测：全部 151 行均可用注入假 evdev / 假 QSettings / 假 QSocketNotifier
  驱动——本模块无平台残留。evdev 导入在 __init__ 内，可用 sys.modules
  注入假模块；QSocketNotifier 的 fd 监听是 Qt 层行为，假 notifier 只锁
  注册 / 注销逻辑；/dev/input/by-id 解析是 os.* 包装，monkeypatch 可驱。
- 本文件只加测试、不改生产代码与 QML。
"""

from __future__ import annotations

import errno as errno_constants
import logging
import os
import sys
from types import ModuleType, SimpleNamespace

import pytest

from src.backend.integration import global_key_listener as gkl
from src.backend.integration.global_key_listener import GlobalKeyListener
from src.backend.ports.key_codes import KeyCodes

EV_KEY, EV_REL, EV_ABS = 1, 2, 3
CTRL = KeyCodes.EVDEV_LEFT_CTRL  # 29
BACKSPACE = KeyCodes.EVDEV_BACKSPACE  # 14
KEY_A = 30
LOGGER = "src.backend.utils.logger"


class _FakeEvent:
    def __init__(self, event_type, code, value):
        self.type = event_type
        self.code = code
        self.value = value


class _FakeDevice:
    """模拟 evdev 输入设备。"""

    def __init__(
        self,
        path="/dev/input/event0",
        name="fake-keyboard",
        caps=None,
        events=None,
        fd=7,
        read_error=None,
    ):
        self.path = path
        self.name = name
        self._caps = caps if caps is not None else {EV_KEY: [1, KEY_A]}
        self._events = list(events or [])
        self.fd = fd
        self.read_error = read_error
        self.closed = False

    def capabilities(self):
        return self._caps

    def read(self):
        if self.read_error is not None:
            raise self.read_error
        return self._events

    def close(self):
        self.closed = True


def _make_fake_evdev(monkeypatch, devices_by_path=None, paths=None, raise_on=None):
    """往 sys.modules 注入假 evdev 模块。

    devices_by_path: path -> _FakeDevice；raise_on: path -> 异常实例
    （InputDevice(path) 抛它）。
    """
    devices_by_path = devices_by_path or {}
    paths = list(paths) if paths is not None else list(devices_by_path)
    raise_on = raise_on or {}

    class _FakeInputDevice:
        def __new__(cls, path):
            if path in raise_on:
                raise raise_on[path]
            return devices_by_path[path]

    fake = ModuleType("evdev")
    fake.InputDevice = _FakeInputDevice
    fake.ecodes = SimpleNamespace(EV_KEY=EV_KEY, EV_REL=EV_REL, EV_ABS=EV_ABS)
    fake.list_devices = lambda: list(paths)
    monkeypatch.setitem(sys.modules, "evdev", fake)
    return fake


class _FakeSettings:
    """内存版 QSettings：同 key 的多次构造共享同一份 store。"""

    store: dict[str, list[str]] = {}

    def __init__(self):
        self._key = ""
        self._index = 0

    def beginReadArray(self, key):
        self._key = key
        return len(self.store.get(key, []))

    def setArrayIndex(self, i):
        self._index = i

    def value(self, name, default=""):
        vals = self.store.get(self._key, [])
        return vals[self._index] if self._index < len(vals) else default

    def beginWriteArray(self, key):
        self._key = key
        self.store[key] = []

    def setValue(self, name, value):
        vals = self.store[self._key]
        while len(vals) <= self._index:
            vals.append("")
        vals[self._index] = value

    def endArray(self):
        return None

    def sync(self):
        return None

    def remove(self, name):
        self.store.pop(self._key, None)


class _FakeSignal:
    def __init__(self):
        self.handlers = []

    def connect(self, fn):
        self.handlers.append(fn)


class _FakeNotifier:
    """假 QSocketNotifier：只记录注册 / 使能 / 删除，不碰真实 fd。"""

    Read = 0
    instances: list["_FakeNotifier"] = []

    def __init__(self, fd, typ):
        self.fd = fd
        self.typ = typ
        self.enabled = True
        self.deleted = False
        self.activated = _FakeSignal()
        _FakeNotifier.instances.append(self)

    def setEnabled(self, flag):
        self.enabled = flag

    def deleteLater(self):
        self.deleted = True


@pytest.fixture
def listener(monkeypatch):
    GlobalKeyListener._resolve_cache.clear()
    _FakeSettings.store.clear()
    _FakeNotifier.instances.clear()
    _make_fake_evdev(monkeypatch)
    monkeypatch.setattr(gkl, "QSettings", _FakeSettings)
    monkeypatch.setattr(gkl, "QSocketNotifier", _FakeNotifier)
    return GlobalKeyListener()


def _listener_with_devices(monkeypatch, devices_by_path, paths=None):
    """构造一个 InputDevice/list_devices 已按表接线的 listener。"""
    GlobalKeyListener._resolve_cache.clear()
    _FakeSettings.store.clear()
    _FakeNotifier.instances.clear()
    _make_fake_evdev(monkeypatch, devices_by_path, paths)
    monkeypatch.setattr(gkl, "QSettings", _FakeSettings)
    monkeypatch.setattr(gkl, "QSocketNotifier", _FakeNotifier)
    return GlobalKeyListener()


def _dev_id(listener, device):
    return getattr(device, "fd", id(device))


# ============================================================
# A __init__：假 evdev 接线 / 缺 evdev 报错
# ============================================================


def test_init_wires_fake_evdev(monkeypatch):
    fake = _make_fake_evdev(monkeypatch)
    obj = GlobalKeyListener()
    assert obj.InputDevice is fake.InputDevice
    assert obj.ecodes is fake.ecodes
    assert obj.list_devices is fake.list_devices
    assert obj.devices == []
    assert obj.notifiers == []
    assert obj._pressed_shortcut_modifiers == {}


def test_init_without_evdev_raises_import_error(monkeypatch):
    monkeypatch.setitem(sys.modules, "evdev", None)
    with pytest.raises(ImportError):
        GlobalKeyListener()


# ============================================================
# B _classify_device 剩余分支
# ============================================================


class TestClassifyRemaining:
    def test_ambiguous_rel_abs_and_keys(self, listener):
        dev = _FakeDevice(caps={EV_KEY: [KEY_A], EV_REL: [0], EV_ABS: [0]})
        assert listener._classify_device(dev) == "ambiguous"

    def test_keyboard_with_touch_strip(self, listener):
        dev = _FakeDevice(caps={EV_KEY: [KEY_A], EV_ABS: [0]})
        assert listener._classify_device(dev) == "keyboard"

    def test_touchpad_gamepad(self, listener):
        dev = _FakeDevice(caps={EV_KEY: [300], EV_ABS: [0]})
        assert listener._classify_device(dev) == "touchpad/gamepad"

    def test_unknown_ev_key_only_high_codes(self, listener):
        dev = _FakeDevice(caps={EV_KEY: [300]})
        assert listener._classify_device(dev) == "unknown"


# ============================================================
# C get_all_devices：好设备 / 打不开的设备 / 鼠标 / 非 ASCII 名
# ============================================================


class TestGetAllDevices:
    def test_good_and_unreadable_devices(self, monkeypatch, caplog):
        good = _FakeDevice(path="/dev/input/by-id/usb-good-kb", name="good-kb")
        devices = {"/dev/input/by-id/usb-good-kb": good}
        obj = _listener_with_devices(
            monkeypatch,
            devices,
            paths=["/dev/input/by-id/usb-good-kb", "/dev/input/by-id/usb-bad"],
        )
        obj.InputDevice = _FailingInputDevice(devices, OSError("no such device"))
        with caplog.at_level(logging.DEBUG, logger=LOGGER):
            result = obj.get_all_devices()
        assert result == [
            {
                "path": "/dev/input/by-id/usb-good-kb",
                "name": "good-kb",
                "type": "keyboard",
                "is_keyboard": True,
            }
        ]
        assert good.closed is True
        assert "无法读取设备 /dev/input/by-id/usb-bad" in caplog.text

    def test_mouse_device_not_keyboard(self, monkeypatch):
        mouse = _FakeDevice(
            path="/dev/input/by-id/usb-mouse",
            name="mouse",
            caps={EV_KEY: [272], EV_REL: [0, 1]},
        )
        obj = _listener_with_devices(monkeypatch, {"/dev/input/by-id/usb-mouse": mouse})
        result = obj.get_all_devices()
        assert result[0]["type"] == "mouse"
        assert result[0]["is_keyboard"] is False

    def test_non_ascii_name_round_trips(self, monkeypatch):
        dev = _FakeDevice(path="/dev/input/by-id/usb-kb", name="键盘⌨")
        obj = _listener_with_devices(monkeypatch, {"/dev/input/by-id/usb-kb": dev})
        assert obj.get_all_devices()[0]["name"] == "键盘⌨"


class _FailingInputDevice:
    """指定 path 抛错、其余按表返回的 InputDevice。"""

    def __init__(self, devices_by_path, error):
        self._devices = devices_by_path
        self._error = error

    def __call__(self, path):
        if path in self._devices:
            return self._devices[path]
        raise self._error


# ============================================================
# D _find_all_keyboards：严格命中 / 回退宽松 / 两空
# ============================================================


class TestFindAllKeyboards:
    def test_strict_hit_returns_without_permissive(self, monkeypatch):
        dev = _FakeDevice(caps={EV_KEY: [KEY_A]})
        obj = _listener_with_devices(monkeypatch, {"/dev/input/event0": dev})
        assert obj._find_all_keyboards() == [dev]

    def test_strict_miss_falls_back_to_permissive(self, monkeypatch):
        dev = _FakeDevice(caps={EV_KEY: [KEY_A], EV_ABS: [0]})
        obj = _listener_with_devices(monkeypatch, {"/dev/input/event0": dev})
        assert obj._find_all_keyboards() == [dev]

    def test_both_modes_miss_returns_empty(self, monkeypatch):
        dev = _FakeDevice(caps={EV_REL: [0]})
        obj = _listener_with_devices(monkeypatch, {"/dev/input/event0": dev})
        assert obj._find_all_keyboards() == []


# ============================================================
# E _scan_with：谓词假关闭设备 / 打开抛错跳过
# ============================================================


class TestScanWith:
    def test_predicate_false_closes_device(self, monkeypatch):
        dev = _FakeDevice(caps={EV_REL: [0]})
        obj = _listener_with_devices(monkeypatch, {"/dev/input/event0": dev})
        assert obj._scan_with(lambda d: False) == []
        assert dev.closed is True

    def test_input_device_error_skipped(self, monkeypatch, caplog):
        obj = _listener_with_devices(monkeypatch, {}, paths=["/dev/input/event9"])
        obj.InputDevice = _FailingInputDevice({}, OSError("boom"))
        with caplog.at_level(logging.DEBUG, logger=LOGGER):
            assert obj._scan_with(lambda d: True) == []
        assert "扫描设备 /dev/input/event9 时出错" in caplog.text


# ============================================================
# F get_selected_device_paths：空 / 无迁移 / 迁移写回
# ============================================================


class TestGetSelectedDevicePaths:
    def test_empty_store_returns_empty(self, listener):
        assert listener.get_selected_device_paths() == []

    def test_no_migration_store_unchanged(self, listener):
        _FakeSettings.store[GlobalKeyListener.SETTINGS_KEY] = [
            "/dev/input/by-id/usb-kb"
        ]
        assert listener.get_selected_device_paths() == ["/dev/input/by-id/usb-kb"]
        assert _FakeSettings.store[GlobalKeyListener.SETTINGS_KEY] == [
            "/dev/input/by-id/usb-kb"
        ]

    def test_migration_writes_back_by_id(self, listener, monkeypatch):
        _FakeSettings.store[GlobalKeyListener.SETTINGS_KEY] = ["/dev/input/event5"]
        monkeypatch.setattr(
            GlobalKeyListener,
            "_resolve_stable_path",
            staticmethod(
                lambda p: "/dev/input/by-id/usb-kb" if p == "/dev/input/event5" else p
            ),
        )
        assert listener.get_selected_device_paths() == ["/dev/input/by-id/usb-kb"]
        assert _FakeSettings.store[GlobalKeyListener.SETTINGS_KEY] == [
            "/dev/input/by-id/usb-kb"
        ]


# ============================================================
# G _resolve_stable_path：缓存命中 / OSError 兜底并缓存
# ============================================================


class TestResolveStablePathCache:
    def test_cache_hit_skips_filesystem(self, monkeypatch):
        event = "/dev/input/event5"
        byid = "/dev/input/by-id/usb-keyboard"
        real = "/sys/devices/input5"
        monkeypatch.setattr(os.path, "isdir", lambda p: p == "/dev/input/by-id")
        monkeypatch.setattr(os, "listdir", lambda d: ["usb-keyboard"])
        monkeypatch.setattr(os.path, "islink", lambda p: p == byid)
        monkeypatch.setattr(
            os.path,
            "realpath",
            lambda p: {event: real, byid: real}.get(p, p),
        )
        assert GlobalKeyListener._resolve_stable_path(event) == byid
        # 第二次：文件系统已“消失”，仍命中缓存
        monkeypatch.setattr(os.path, "isdir", lambda p: False)
        assert GlobalKeyListener._resolve_stable_path(event) == byid

    def test_oserror_falls_back_and_caches(self, monkeypatch):
        def _raise_oserror(_d):
            raise OSError("boom")

        monkeypatch.setattr(os.path, "isdir", lambda p: p == "/dev/input/by-id")
        monkeypatch.setattr(os, "listdir", _raise_oserror)
        assert (
            GlobalKeyListener._resolve_stable_path("/dev/input/event9")
            == "/dev/input/event9"
        )
        monkeypatch.setattr(os.path, "isdir", lambda p: False)
        assert (
            GlobalKeyListener._resolve_stable_path("/dev/input/event9")
            == "/dev/input/event9"
        )


# ============================================================
# H set / clear / has / get_active
# ============================================================


class TestSelectionPersistence:
    def test_set_then_get_round_trip(self, listener):
        listener.set_selected_device_paths(
            ["/dev/input/by-id/usb-a", "/dev/input/by-id/usb-b"]
        )
        assert listener.get_selected_device_paths() == [
            "/dev/input/by-id/usb-a",
            "/dev/input/by-id/usb-b",
        ]

    def test_set_resolves_eventN_to_by_id(self, listener, monkeypatch):
        monkeypatch.setattr(
            GlobalKeyListener,
            "_resolve_stable_path",
            staticmethod(
                lambda p: "/dev/input/by-id/usb-kb" if p == "/dev/input/event5" else p
            ),
        )
        listener.set_selected_device_paths(["/dev/input/event5"])
        assert _FakeSettings.store[GlobalKeyListener.SETTINGS_KEY] == [
            "/dev/input/by-id/usb-kb"
        ]

    def test_clear_empties_selection(self, listener):
        listener.set_selected_device_paths(["/dev/input/by-id/usb-a"])
        listener.clear_selected_device_paths()
        assert listener.get_selected_device_paths() == []

    def test_has_selected_devices(self, listener):
        assert listener.has_selected_devices() is False
        listener.set_selected_device_paths(["/dev/input/by-id/usb-a"])
        assert listener.has_selected_devices() is True

    def test_get_active_device_paths_skips_pathless(self, listener):
        with_path = _FakeDevice(path="/dev/input/by-id/usb-a")
        no_path_attr = SimpleNamespace(fd=3, name="x")
        empty_path = _FakeDevice(path="")
        listener.devices = [with_path, no_path_attr, empty_path]
        assert listener.get_active_device_paths() == ["/dev/input/by-id/usb-a"]


# ============================================================
# I _open_selected_devices：成功 / ENOENT / EACCES / 其他 / 无 errno
# ============================================================


class TestOpenSelectedDevices:
    def test_success(self, listener, monkeypatch):
        dev = _FakeDevice(path="/dev/input/by-id/usb-a")
        obj = _listener_with_devices(monkeypatch, {"/dev/input/by-id/usb-a": dev})
        assert obj._open_selected_devices(["/dev/input/by-id/usb-a"]) == [dev]

    def test_enoent_warns_not_found(self, listener, monkeypatch, caplog):
        obj = _listener_with_devices(monkeypatch, {}, paths=[])
        obj.InputDevice = _FailingInputDevice(
            {}, OSError(errno_constants.ENOENT, "no such file")
        )
        with caplog.at_level(logging.DEBUG, logger=LOGGER):
            assert obj._open_selected_devices(["/dev/input/event9"]) == []
        assert "设备路径不存在" in caplog.text

    def test_eacces_warns_permission(self, listener, monkeypatch, caplog):
        obj = _listener_with_devices(monkeypatch, {}, paths=[])
        obj.InputDevice = _FailingInputDevice(
            {}, OSError(errno_constants.EACCES, "permission denied")
        )
        with caplog.at_level(logging.DEBUG, logger=LOGGER):
            assert obj._open_selected_devices(["/dev/input/event9"]) == []
        assert "权限不足" in caplog.text

    def test_other_errno_logs_error(self, listener, monkeypatch, caplog):
        obj = _listener_with_devices(monkeypatch, {}, paths=[])
        obj.InputDevice = _FailingInputDevice(
            {}, OSError(errno_constants.EIO, "i/o error")
        )
        with caplog.at_level(logging.DEBUG, logger=LOGGER):
            assert obj._open_selected_devices(["/dev/input/event9"]) == []
        assert "无法打开设备 /dev/input/event9" in caplog.text

    def test_exception_without_errno_logs_error(self, listener, monkeypatch, caplog):
        obj = _listener_with_devices(monkeypatch, {}, paths=[])
        obj.InputDevice = _FailingInputDevice({}, ValueError("bad path"))
        with caplog.at_level(logging.DEBUG, logger=LOGGER):
            assert obj._open_selected_devices(["/dev/input/event9"]) == []
        assert "无法打开设备 /dev/input/event9" in caplog.text


# ============================================================
# J start：手动选择成功 / 无设备报错 / 手动失败回退自动发现
# ============================================================


class TestStart:
    def test_selected_success_registers_notifier_and_handler(self, monkeypatch):
        dev = _FakeDevice(
            path="/dev/input/by-id/usb-a",
            fd=11,
            events=[_FakeEvent(EV_KEY, KEY_A, 1)],
        )
        obj = _listener_with_devices(monkeypatch, {"/dev/input/by-id/usb-a": dev})
        _FakeSettings.store[GlobalKeyListener.SETTINGS_KEY] = ["/dev/input/by-id/usb-a"]
        emitted: list[int] = []
        obj.keyPressed.connect(lambda code, _name: emitted.append(code))

        obj.start()

        assert obj.devices == [dev]
        assert len(obj.notifiers) == 1
        notifier = obj.notifiers[0]
        assert isinstance(notifier, _FakeNotifier)
        assert notifier.fd == 11
        assert len(notifier.activated.handlers) == 1
        notifier.activated.handlers[0]()
        assert emitted == [KEY_A]

    def test_no_devices_raises_runtime_error(self, monkeypatch):
        obj = _listener_with_devices(monkeypatch, {}, paths=[])
        with pytest.raises(RuntimeError, match="未找到可访问的键盘输入设备"):
            obj.start()

    def test_selected_open_fails_falls_back_to_auto_discover(self, monkeypatch):
        dev = _FakeDevice(path="/dev/input/event0")
        obj = _listener_with_devices(
            monkeypatch,
            {"/dev/input/event0": dev},
            paths=["/dev/input/event0"],
        )
        obj.InputDevice = _FailingInputDevice(
            {"/dev/input/event0": dev},
            OSError(errno_constants.ENOENT, "gone"),
        )
        _FakeSettings.store[GlobalKeyListener.SETTINGS_KEY] = ["/dev/input/event9"]
        obj.start()
        assert obj.devices == [dev]

    def test_no_selection_auto_discovers(self, monkeypatch):
        dev = _FakeDevice(path="/dev/input/event0")
        obj = _listener_with_devices(monkeypatch, {"/dev/input/event0": dev})
        obj.start()
        assert obj.devices == [dev]
        assert len(obj.notifiers) == 1


# ============================================================
# K make_handler：返回的闭包调 _handle_events
# ============================================================


def test_make_handler_invokes_handle_events(listener, monkeypatch):
    dev = _FakeDevice()
    calls = []
    monkeypatch.setattr(listener, "_handle_events", lambda d: calls.append(d))
    handler = listener.make_handler(dev)
    handler()
    assert calls == [dev]


# ============================================================
# L stop：注销 / 关闭 / 清空；容忍 None 条目
# ============================================================


class TestStop:
    def test_stop_disables_closes_and_clears(self, listener):
        dev1, dev2 = _FakeDevice(), _FakeDevice()
        n1, n2 = _FakeNotifier(7, 0), _FakeNotifier(8, 0)
        listener.devices = [dev1, dev2]
        listener.notifiers = [n1, n2]
        listener._pressed_shortcut_modifiers = {7: {CTRL}}
        listener.stop()
        assert n1.enabled is False and n1.deleted is True
        assert n2.enabled is False and n2.deleted is True
        assert dev1.closed is True and dev2.closed is True
        assert listener.devices == []
        assert listener.notifiers == []
        assert listener._pressed_shortcut_modifiers == {}

    def test_stop_tolerates_none_entries(self, listener):
        listener.devices = [None]
        listener.notifiers = [None]
        listener.stop()
        assert listener.devices == []
        assert listener.notifiers == []


# ============================================================
# M restart：stop → 写选择 → start 的顺序
# ============================================================


class TestRestart:
    def test_restart_with_selection_order(self, listener, monkeypatch):
        calls: list[str] = []
        monkeypatch.setattr(listener, "stop", lambda: calls.append("stop"))
        monkeypatch.setattr(
            listener,
            "set_selected_device_paths",
            lambda paths: calls.append(f"set:{paths}"),
        )
        monkeypatch.setattr(listener, "start", lambda: calls.append("start"))
        listener.restart_with_selection(["/dev/input/by-id/usb-a"])
        assert calls == ["stop", "set:['/dev/input/by-id/usb-a']", "start"]

    def test_restart_auto_detect_order(self, listener, monkeypatch):
        calls: list[str] = []
        monkeypatch.setattr(listener, "stop", lambda: calls.append("stop"))
        monkeypatch.setattr(
            listener, "clear_selected_device_paths", lambda: calls.append("clear")
        )
        monkeypatch.setattr(listener, "start", lambda: calls.append("start"))
        listener.restart_auto_detect()
        assert calls == ["stop", "clear", "start"]


# ============================================================
# N _handle_events：非 EV_KEY / 连发 / 释放 / 阻塞 / 断开
# ============================================================


class TestHandleEvents:
    def _wired(self, listener, events, **dev_kwargs):
        dev = _FakeDevice(events=events, **dev_kwargs)
        emitted: list[int] = []
        listener.keyPressed.connect(lambda code, _name: emitted.append(code))
        return dev, emitted

    def test_non_ev_key_event_skipped(self, listener):
        dev, emitted = self._wired(listener, [_FakeEvent(EV_REL, 0, 1)])
        listener._handle_events(dev)
        assert emitted == []

    def test_repeat_value_updates_modifier_but_not_emitted(self, listener):
        dev, emitted = self._wired(
            listener,
            [
                _FakeEvent(EV_KEY, CTRL, 2),
                _FakeEvent(EV_KEY, KEY_A, 1),
            ],
        )
        listener._handle_events(dev)
        assert emitted == []
        assert listener._pressed_shortcut_modifiers == {_dev_id(listener, dev): {CTRL}}

    def test_release_clears_modifier_then_letter_emitted(self, listener):
        dev, emitted = self._wired(
            listener,
            [
                _FakeEvent(EV_KEY, CTRL, 1),
                _FakeEvent(EV_KEY, CTRL, 0),
                _FakeEvent(EV_KEY, KEY_A, 1),
            ],
        )
        listener._handle_events(dev)
        # 修饰键本身照常发出；释放后字母不再被拦截
        assert emitted == [CTRL, KEY_A]
        assert listener._pressed_shortcut_modifiers == {}

    def test_blocking_io_error_swallowed(self, listener):
        dev, emitted = self._wired(listener, [], read_error=BlockingIOError())
        listener._handle_events(dev)
        assert emitted == []

    def test_oserror_removes_device(self, listener, caplog):
        dev, emitted = self._wired(listener, [], read_error=OSError("gone"))
        notifier = _FakeNotifier(dev.fd, 0)
        listener.devices = [dev]
        listener.notifiers = [notifier]
        listener._pressed_shortcut_modifiers = {_dev_id(listener, dev): {CTRL}}
        with caplog.at_level(logging.DEBUG, logger=LOGGER):
            listener._handle_events(dev)
        assert emitted == []
        assert listener.devices == []
        assert listener.notifiers == []
        assert notifier.enabled is False and notifier.deleted is True
        assert dev.closed is True
        assert listener._pressed_shortcut_modifiers == {}
        assert "键盘设备已断开" in caplog.text


# ============================================================
# O _remove_device：对齐移除 / 不在列表只清修饰键
# ============================================================


class TestRemoveDevice:
    def test_removes_aligned_notifier_and_closes(self, listener):
        d1, d2 = _FakeDevice(fd=7), _FakeDevice(fd=8)
        n1, n2 = _FakeNotifier(7, 0), _FakeNotifier(8, 0)
        listener.devices = [d1, d2]
        listener.notifiers = [n1, n2]
        listener._pressed_shortcut_modifiers = {_dev_id(listener, d2): {CTRL}}
        listener._remove_device(d2)
        assert listener.devices == [d1]
        assert listener.notifiers == [n1]
        assert n2.enabled is False and n2.deleted is True
        assert d2.closed is True
        assert listener._pressed_shortcut_modifiers == {}

    def test_device_not_listed_only_clears_modifiers(self, listener):
        d1 = _FakeDevice(fd=7)
        outsider = _FakeDevice(fd=99)
        listener.devices = [d1]
        listener.notifiers = []
        listener._pressed_shortcut_modifiers = {_dev_id(listener, outsider): {CTRL}}
        listener._remove_device(outsider)
        assert listener.devices == [d1]
        assert listener._pressed_shortcut_modifiers == {}


# ============================================================
# P _device_id：有 fd 用 fd / 无 fd 用 id
# ============================================================


def test_device_id_uses_fd(listener):
    assert GlobalKeyListener._device_id(_FakeDevice(fd=42)) == 42


def test_device_id_falls_back_to_id(listener):
    dev = SimpleNamespace(name="no-fd")
    assert GlobalKeyListener._device_id(dev) == id(dev)


# ============================================================
# Q _update_shortcut_modifier_state：非修饰键 / 连发计入 / 释放逐个清
# ============================================================


class TestUpdateShortcutModifierState:
    def test_non_modifier_ignored(self, listener):
        dev = _FakeDevice()
        listener._update_shortcut_modifier_state(dev, KEY_A, 1)
        assert listener._pressed_shortcut_modifiers == {}

    def test_repeat_value_counts_as_pressed(self, listener):
        dev = _FakeDevice()
        listener._update_shortcut_modifier_state(dev, CTRL, 2)
        assert listener._pressed_shortcut_modifiers == {_dev_id(listener, dev): {CTRL}}

    def test_release_discards_one_keeps_other(self, listener):
        # 快捷修饰键只有 Ctrl/Meta（Shift/Alt 不算）：用 Meta 作第二个
        dev = _FakeDevice()
        listener._update_shortcut_modifier_state(dev, CTRL, 1)
        listener._update_shortcut_modifier_state(dev, KeyCodes.EVDEV_LEFT_META, 1)
        listener._update_shortcut_modifier_state(dev, CTRL, 0)
        assert listener._pressed_shortcut_modifiers == {
            _dev_id(listener, dev): {KeyCodes.EVDEV_LEFT_META}
        }

    def test_release_last_modifier_pops_entry(self, listener):
        dev = _FakeDevice()
        listener._update_shortcut_modifier_state(dev, CTRL, 1)
        listener._update_shortcut_modifier_state(dev, CTRL, 0)
        assert listener._pressed_shortcut_modifiers == {}


# ============================================================
# R _should_ignore_shortcut_key：修饰键 / 退格放行 / 按住修饰键拦截
# ============================================================


class TestShouldIgnoreShortcutKey:
    def test_modifier_key_itself_not_ignored(self, listener):
        dev = _FakeDevice()
        assert listener._should_ignore_shortcut_key(dev, CTRL) is False

    def test_backspace_not_ignored(self, listener):
        dev = _FakeDevice()
        assert listener._should_ignore_shortcut_key(dev, BACKSPACE) is False

    def test_letter_ignored_while_modifier_held(self, listener):
        dev = _FakeDevice()
        listener._update_shortcut_modifier_state(dev, CTRL, 1)
        assert listener._should_ignore_shortcut_key(dev, KEY_A) is True

    def test_letter_not_ignored_without_modifier(self, listener):
        dev = _FakeDevice()
        assert listener._should_ignore_shortcut_key(dev, KEY_A) is False


# ============================================================
# 首轮覆盖补漏（5 处未走完弧 / 1 行）
# ============================================================


def test_selected_empty_string_value_skipped(listener):
    """206->203：QSettings 里存了空 path 时跳过、不进列表。"""
    _FakeSettings.store[GlobalKeyListener.SETTINGS_KEY] = [""]
    assert listener.get_selected_device_paths() == []


def test_resolve_empty_by_id_dir_falls_through(monkeypatch):
    """242->249：by-id 目录存在但为空，循环零次后走兜底缓存。"""
    monkeypatch.setattr(os.path, "isdir", lambda p: p == "/dev/input/by-id")
    monkeypatch.setattr(os, "listdir", lambda d: [])
    assert (
        GlobalKeyListener._resolve_stable_path("/dev/input/event9")
        == "/dev/input/event9"
    )


def test_start_no_keyboard_logs_discovered_devices(monkeypatch, caplog):
    """332：无键盘可监听时，诊断循环逐条打印已发现的设备。"""
    mouse = _FakeDevice(path="/dev/input/event0", name="mouse", caps={EV_REL: [0, 1]})
    obj = _listener_with_devices(monkeypatch, {"/dev/input/event0": mouse})
    with caplog.at_level(logging.DEBUG, logger=LOGGER):
        with pytest.raises(RuntimeError, match="未找到可访问的键盘输入设备"):
            obj.start()
    assert "  /dev/input/event0: mouse (non-keyboard)" in caplog.text


def test_remove_device_without_aligned_notifier(listener):
    """412->416：设备在列表里、但对应下标没有 notifier 时只关设备。"""
    d1, d2 = _FakeDevice(fd=7), _FakeDevice(fd=8)
    n1 = _FakeNotifier(7, 0)
    listener.devices = [d1, d2]
    listener.notifiers = [n1]
    listener._remove_device(d2)
    assert listener.devices == [d1]
    assert listener.notifiers == [n1]
    assert n1.enabled is True and n1.deleted is False
    assert d2.closed is True


def test_update_modifier_ignores_other_values(listener):
    """441->exit：value 既不是按/连发也不是释放时，修饰键状态不动。

    附带行为：setdefault 在值无效时也会建一个空集合条目（无害——
    _should_ignore_shortcut_key 只读 .get()，空集判假），此处只断言
    该设备名下无按下的修饰键，不锁死条目是否存在。
    """
    dev = _FakeDevice()
    listener._update_shortcut_modifier_state(dev, CTRL, 1)
    listener._update_shortcut_modifier_state(dev, CTRL, 3)
    assert listener._pressed_shortcut_modifiers == {_dev_id(listener, dev): {CTRL}}
    listener._update_shortcut_modifier_state(dev, CTRL, 0)
    listener._update_shortcut_modifier_state(dev, CTRL, 3)
    assert not listener._pressed_shortcut_modifiers.get(_dev_id(listener, dev))
    assert listener._should_ignore_shortcut_key(dev, KEY_A) is False
