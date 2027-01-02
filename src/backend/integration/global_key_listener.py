"""全局键盘监听器（evdev 实现）。

职责：
- 自动发现键盘输入设备（严格/宽松两阶段扫描）
- 支持手动设备选择（QSettings 持久化）
- 将 evdev 按键事件转为 Qt 信号
"""

from __future__ import annotations

import errno as errno_constants
import os
import threading
from typing import Any

from PySide6.QtCore import QObject, QSettings, QSocketNotifier, Signal

from ..ports.key_codes import KeyCodes
from ..utils.logger import log_debug, log_error, log_info, log_warning

# computer use 自动化测试的虚拟键盘白名单（按设备名）。
# ydotoold virtual device 是键鼠合一的 uinput 设备（带 EV_REL），会被两阶段扫描当鼠标
# 过滤掉，导致自动化注入的键事件不可见；白名单内的设备只要求 EV_KEY + 标准键码，
# 让注入的键盘事件与物理键盘走同一条 evdev 链路。
VIRTUAL_KEYBOARD_WHITELIST = {
    "ydotoold virtual device",
    "cu-virtual-keyboard",
}

# ADR-712：手动设备路径身份封顶（防毒化口径，非业务配额）。
# QSettings 可被手改/同步工具写坏：非 str 条目此前让
# _resolve_stable_path 裸崩（in 判定/unhashable/bytes），
# 十万字路径与海量条目原样驻留并逐个尝试打开。路径超界
# 拒绝不截断（截断指向另一设备）；合法键盘数远在此界内。
MAX_DEVICE_PATH_CHARS = 4096
MAX_SELECTED_DEVICES = 64
_MAX_SETTINGS_SCAN = 1024
_MAX_RESOLVE_CACHE = 256


def clean_device_paths(values: Any) -> list[str]:
    """设备路径清洗单点：只认非空 ≤4096 字 str，去重保序封顶。"""
    if not isinstance(values, (list, tuple)):
        return []
    cleaned: list[str] = []
    seen: set[str] = set()
    for value in values:
        if not isinstance(value, str):
            continue
        if not value or len(value) > MAX_DEVICE_PATH_CHARS:
            continue
        if value in seen:
            continue
        seen.add(value)
        cleaned.append(value)
        if len(cleaned) >= MAX_SELECTED_DEVICES:
            break
    return cleaned


class GlobalKeyListener(QObject):
    keyPressed = Signal(int, str)  # (按键码, 设备名)

    SETTINGS_KEY = "key_listener/device_paths"

    def __init__(self):
        super().__init__()
        try:
            from evdev import InputDevice, ecodes, list_devices

            self.InputDevice = InputDevice
            self.ecodes = ecodes
            self.list_devices = list_devices
        except ImportError:
            log_error(
                "Error: evdev library not found. This module only works on Linux."
            )
            raise

        self.devices: list[Any] = []
        self.notifiers: list[QSocketNotifier] = []
        self._pressed_shortcut_modifiers: dict[int, set[int]] = {}

    # ==========================================
    # 设备识别
    # ==========================================

    def _is_keyboard_strict(self, device) -> bool:
        """严格模式：标准键盘识别。

        排除条件（可能误杀蓝牙键盘）：
        - EV_REL (鼠标) → 排除
        - EV_ABS (触摸板/手柄/带触摸条的键盘) → 排除
        """
        caps = device.capabilities()

        if self.ecodes.EV_KEY not in caps:
            return False
        if device.name in VIRTUAL_KEYBOARD_WHITELIST:
            # 白名单虚拟键盘：只要求 EV_KEY + 标准键码，跳过 EV_REL/EV_ABS 排除
            return any(k < 256 for k in caps[self.ecodes.EV_KEY])
        if self.ecodes.EV_REL in caps:
            return False
        if self.ecodes.EV_ABS in caps:
            return False

        keys = caps[self.ecodes.EV_KEY]
        return any(k < 256 for k in keys)

    def _is_keyboard_permissive(self, device) -> bool:
        """宽松模式：放宽条件以适应蓝牙键盘、带触摸条的键盘等。

        仅排除：
        - EV_REL (鼠标) — 有鼠标功能的设备不可能是纯键盘
        - 没有任何标准键盘键码的设备
        """
        caps = device.capabilities()

        if self.ecodes.EV_KEY not in caps:
            return False
        if device.name in VIRTUAL_KEYBOARD_WHITELIST:
            return any(k < 256 for k in caps[self.ecodes.EV_KEY])
        # 排除鼠标：有相对位移的设备
        if self.ecodes.EV_REL in caps:
            return False

        keys = caps[self.ecodes.EV_KEY]
        return any(k < 256 for k in keys)

    def _classify_device(self, device) -> str:
        """分类设备类型（用于诊断日志和 UI 展示）。"""
        caps = device.capabilities()

        if self.ecodes.EV_KEY not in caps:
            return "non-keyboard"

        has_rel = self.ecodes.EV_REL in caps
        has_abs = self.ecodes.EV_ABS in caps
        keys = caps.get(self.ecodes.EV_KEY, [])
        has_keyboard_keys = any(k < 256 for k in keys)

        if has_rel and has_keyboard_keys:
            # 部分键盘带鼠标功能（罕见）
            return "keyboard" if not has_abs else "ambiguous"
        if has_rel:
            return "mouse"
        if has_abs and not has_keyboard_keys:
            return "touchpad/gamepad"
        if has_abs and has_keyboard_keys:
            # 带触摸条的键盘（如某些蓝牙键盘）
            return "keyboard"
        if has_keyboard_keys:
            return "keyboard"
        return "unknown"

    def get_all_devices(self) -> list[dict[str, Any]]:
        """获取所有可用输入设备（用于 UI 展示）。

        Returns:
            [{"path": str, "name": str, "type": str, "is_keyboard": bool}, ...]
        """
        devices = []
        for path in self.list_devices():
            try:
                device = self.InputDevice(path)
                device_type = self._classify_device(device)
                display_path = self._resolve_stable_path(path)
                devices.append(
                    {
                        "path": display_path,
                        "name": device.name.encode("utf-8", "replace").decode("utf-8"),
                        "type": device_type,
                        "is_keyboard": device_type == "keyboard",
                    }
                )
                device.close()
            except Exception as exc:
                log_debug(f"无法读取设备 {path}: {exc}")
        return devices

    # ==========================================
    # 自动发现
    # ==========================================

    def _find_all_keyboards(self) -> list[Any]:
        """自动发现键盘设备（两阶段扫描）。

        1. 严格模式：标准键盘（排除 EV_ABS）
        2. 宽松模式：放宽条件（蓝牙键盘、带触摸条的键盘）
        """
        # 阶段一：严格扫描
        strict_keyboards = self._scan_with(self._is_keyboard_strict)
        if strict_keyboards:
            log_info(f"严格模式发现 {len(strict_keyboards)} 个键盘")
            return strict_keyboards

        # 阶段二：宽松扫描（严格模式未找到时回退）
        log_info("严格模式未发现键盘，切换到宽松模式...")
        permissive_keyboards = self._scan_with(self._is_keyboard_permissive)
        if permissive_keyboards:
            log_info(f"宽松模式发现 {len(permissive_keyboards)} 个键盘")
            return permissive_keyboards

        return []

    def _scan_with(self, predicate) -> list[Any]:
        """用指定谓词扫描所有输入设备。"""
        found = []
        for path in self.list_devices():
            try:
                device = self.InputDevice(path)
                if predicate(device):
                    found.append(device)
                    log_info(f"发现键盘: {device.name} ({path})")
                else:
                    device.close()
            except Exception as exc:
                log_debug(f"扫描设备 {path} 时出错: {exc}")
        return found

    # ==========================================
    # 手动设备选择
    # ==========================================

    def get_selected_device_paths(self) -> list[str]:
        """从 QSettings 读取手动选择的设备路径。
        ponytail: 读取时解析为 by-id，迁移旧 eventN 值。
        """
        settings = QSettings()
        count = settings.beginReadArray(self.SETTINGS_KEY)
        raw: list[Any] = []
        # ADR-712：count 本身可毒化成海量值，扫描封顶；
        # 条目类型/长度/条数由 clean_device_paths 单点清洗。
        for i in range(min(max(count, 0), _MAX_SETTINGS_SCAN)):
            settings.setArrayIndex(i)
            raw.append(settings.value("path", ""))
        settings.endArray()
        paths = []
        migrated = False
        for path in clean_device_paths(raw):
            resolved = self._resolve_stable_path(path)
            if resolved != path:
                migrated = True
            if resolved:
                paths.append(resolved)
        paths = clean_device_paths(paths)
        if len(raw) != len(paths):
            migrated = True  # ADR-712：毒化/重复条目读回自愈写回
        # ponytail: one-time write-back of migrated eventN → by-id
        if migrated:
            self.set_selected_device_paths(paths)
        return paths

    _resolve_cache: dict[str, str] = {}
    # ADR-471：类级解析缓存跨线程共享——worker 扫描（get_all_devices 经
    # _resolve_stable_path 解析活动设备路径）与 GUI 线程
    # get_selected_device_paths 同时读写该 dict；整段解析持同一把锁，
    # get-then-set 原子化。锁只护缓存与解析本身，不护调用方的 QSettings。
    _resolve_cache_lock = threading.Lock()

    @staticmethod
    def _resolve_stable_path(path: str) -> str:
        """将 /dev/input/eventN 解析为稳定的 /dev/input/by-id/... 路径。
        ponytail: 回退到原始路径，by-id 不可用时静默降级。
        """
        # ADR-712：非 str/空/超长路径回空串，不再裸崩或驻留缓存。
        if not isinstance(path, str) or not path or len(path) > MAX_DEVICE_PATH_CHARS:
            return ""
        with GlobalKeyListener._resolve_cache_lock:
            # ADR-712：缓存封顶，满则整表清（解析可重算，不丢状态）。
            if (
                len(GlobalKeyListener._resolve_cache) >= _MAX_RESOLVE_CACHE
                and path not in GlobalKeyListener._resolve_cache
            ):
                GlobalKeyListener._resolve_cache.clear()
            cached = GlobalKeyListener._resolve_cache.get(path)
            if cached is not None:
                return cached
            # ponytail: already by-id = already stable
            if "/by-id/" in path:
                GlobalKeyListener._resolve_cache[path] = path
                return path
            try:
                by_id = "/dev/input/by-id"
                if not os.path.isdir(by_id):
                    return path
                real = os.path.realpath(path)
                for name in os.listdir(by_id):
                    # by-id 是 Linux 路径，恒用 / 拼接（Windows
                    # os.path.join 会拼反斜杠，ADR-893）
                    target = f"{by_id}/{name}"
                    if os.path.islink(target) and os.path.realpath(target) == real:
                        GlobalKeyListener._resolve_cache[path] = target
                        return target
            except OSError:
                pass  # ponytail: by-id unavailable, fallback to original path
            GlobalKeyListener._resolve_cache[path] = path
            return path

    def set_selected_device_paths(self, paths: list[str]) -> None:
        """保存手动选择的设备路径到 QSettings。
        ponytail: 保存时自动将 eventN 解析为 by-id 稳定路径。
        """
        settings = QSettings()
        settings.beginWriteArray(self.SETTINGS_KEY)
        # ADR-712：写入侧同口径清洗，毒化条目不落盘驻留。
        for i, path in enumerate(clean_device_paths(paths)):
            settings.setArrayIndex(i)
            settings.setValue("path", self._resolve_stable_path(path))
        settings.endArray()
        settings.sync()

    def clear_selected_device_paths(self) -> None:
        """清除手动设备选择（恢复到自动发现）。"""
        settings = QSettings()
        settings.beginWriteArray(self.SETTINGS_KEY)
        settings.remove("")  # 清空整个数组
        settings.endArray()

    def has_selected_devices(self) -> bool:
        """是否已配置手动设备选择。"""
        return bool(self.get_selected_device_paths())

    def get_active_device_paths(self) -> list[str]:
        """返回当前正在监听的设备路径（按 by-id 稳定路径）。"""
        return clean_device_paths(
            [
                self._resolve_stable_path(d.path)
                for d in self.devices
                if hasattr(d, "path") and d.path
            ]
        )

    def _open_selected_devices(self, paths: list[str]) -> list[Any]:
        """打开指定路径的 evdev 设备。

        打开失败是**可恢复**的常规情况（设备已拔出 / 换 USB 口后 by-id 路径
        变化 / 容器里没有 /dev/input / 权限不足），随后会回落到自动发现——
        按 errno 分级：不存在/不可访问降为 WARNING 并给出可操作提示，
        其余才是 ERROR。
        """
        devices = []
        for path in clean_device_paths(paths):
            try:
                device = self.InputDevice(path)
                devices.append(device)
                log_info(f"手动选择设备: {device.name} ({path})")
            except Exception as exc:
                errno = getattr(exc, "errno", None)
                if errno in (errno_constants.ENOENT, errno_constants.EACCES):
                    hint = (
                        "设备路径不存在（可能已拔出或换过 USB 口）"
                        if errno == errno_constants.ENOENT
                        else "权限不足（需加入 input 用户组或以 root 运行）"
                    )
                    log_warning(f"跳过设备 {path}：{hint}（{exc}）")
                else:
                    log_error(f"无法打开设备 {path}: {exc}")
        return devices

    # ==========================================
    # 生命周期
    # ==========================================

    def start(self) -> None:
        """启动监听。优先使用手动选择的设备，否则自动发现。"""
        # 1. 尝试手动选择
        selected_paths = self.get_selected_device_paths()
        if selected_paths:
            log_info("检测到手动设备配置，尝试打开...")
            self.devices = self._open_selected_devices(selected_paths)

        # 2. 手动设备打开失败或未配置 → 自动发现
        if not self.devices:
            log_info("自动发现键盘设备...")
            self.devices = self._find_all_keyboards()

        # 3. 仍未找到 → 诊断信息并报错
        if not self.devices:
            all_devices = self.get_all_devices()
            log_info("系统输入设备列表:")
            for d in all_devices:
                log_info(f"  {d['path']}: {d['name']} ({d['type']})")
            raise RuntimeError(
                "未找到可访问的键盘输入设备。\n"
                "可能的原因：\n"
                "1. 当前用户不在 input 组，无法读取 /dev/input/event* — "
                "尝试: sudo usermod -a -G input $USER && 重新登录\n"
                "2. 蓝牙键盘未配对或未连接\n"
                "3. 在设置页中手动选择设备"
            )

        # 4. 注册 socket notifier
        for device in self.devices:
            notifier = QSocketNotifier(device.fd, QSocketNotifier.Read)
            notifier.activated.connect(self.make_handler(device))
            self.notifiers.append(notifier)

    def make_handler(self, dev):
        return lambda: self._handle_events(dev)

    def stop(self) -> None:
        """停止监听。"""
        log_info("正在停止监听器...")
        for notifier in self.notifiers:
            if notifier:
                notifier.setEnabled(False)
                notifier.deleteLater()

        for device in self.devices:
            if device:
                device.close()

        self.notifiers.clear()
        self.devices.clear()
        self._pressed_shortcut_modifiers.clear()
        log_info("监听器已停止")

    def restart_with_selection(self, paths: list[str]) -> None:
        """停止当前监听并使用指定设备重新启动。"""
        self.stop()
        self.set_selected_device_paths(paths)
        self.start()

    def restart_auto_detect(self) -> None:
        """停止当前监听并恢复自动发现。"""
        self.stop()
        self.clear_selected_device_paths()
        self.start()

    # ==========================================
    # 事件处理
    # ==========================================

    def _handle_events(self, device):
        try:
            for event in device.read():
                if event.type != self.ecodes.EV_KEY:
                    continue

                self._update_shortcut_modifier_state(device, event.code, event.value)
                # 只计数主动按键（value=1），排除自动连发（value=2）
                # 自动连发在中文输入中应视为一次按键的延伸而非独立键次
                if event.value != 1:
                    continue

                if self._should_ignore_shortcut_key(device, event.code):
                    continue

                self.keyPressed.emit(event.code, device.name)
        except BlockingIOError:
            pass
        except OSError:
            log_error(
                f"键盘设备已断开: {device.path if hasattr(device, 'path') else device.fd}"
            )
            self._remove_device(device)

    def _remove_device(self, device) -> None:
        """移除已断开的设备及其 notifier。"""
        for i, dev in enumerate(self.devices):
            if dev is device:
                if i < len(self.notifiers):
                    self.notifiers[i].setEnabled(False)
                    self.notifiers[i].deleteLater()
                    self.notifiers.pop(i)
                device.close()
                self.devices.pop(i)
                break
        self._pressed_shortcut_modifiers.pop(self._device_id(device), None)

    @staticmethod
    def _device_id(device: Any) -> int:
        return getattr(device, "fd", id(device))

    def _update_shortcut_modifier_state(
        self,
        device: Any,
        key_code: int,
        value: int,
    ) -> None:
        if not KeyCodes.is_shortcut_modifier(key_code):
            return

        device_id = self._device_id(device)
        pressed_modifiers = self._pressed_shortcut_modifiers.setdefault(
            device_id,
            set(),
        )
        if value in (1, 2):
            pressed_modifiers.add(key_code)
        elif value == 0:
            pressed_modifiers.discard(key_code)
            if not pressed_modifiers:
                self._pressed_shortcut_modifiers.pop(device_id, None)

    def _should_ignore_shortcut_key(self, device: Any, key_code: int) -> bool:
        if KeyCodes.is_shortcut_modifier(key_code) or KeyCodes.is_backspace(key_code):
            return False

        return bool(self._pressed_shortcut_modifiers.get(self._device_id(device)))
