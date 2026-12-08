"""全局键盘监听器协议。

定义全局键盘事件的抽象接口，供集成层实现。
主要用于 Wayland 平台下 evdev 监听退格/击键事件。

实现类：
- integration.global_key_listener.GlobalKeyListener: Wayland evdev 实现
- integration.mac_key_listener.MacKeyListener: macOS 实现

平台分工（见 ADR-019）：全局监听器只在 QML 按键路径不可靠的平台启用
（Wayland / macOS）；Windows 与 Linux X11 上 QML Keys 可用，故工厂返回
None 走 QML 路径——此时再挂全局钩子会使同一物理键经两条路重复计数。
无论哪条路，最终都汇入 TypingAdapter 同一组方法（handlePressed /
handleBackspace / recordPunctKey），计量口径天然统一。
"""

from __future__ import annotations

from typing import Any, Protocol


class KeyListener(Protocol):
    """全局键盘监听器协议。

    实现类：
    - integration.global_key_listener.GlobalKeyListener: Wayland evdev 实现
    """

    def start(self) -> None:
        """启动监听。"""
        ...

    def stop(self) -> None:
        """停止监听。"""
        ...

    def get_all_devices(self) -> list[dict[str, Any]]:
        """获取所有可用输入设备（用于 UI 展示）。

        Returns:
            [{"path": str, "name": str, "type": str, "is_keyboard": bool}, ...]
        """
        ...

    def get_selected_device_paths(self) -> list[str]:
        """读取手动选择的设备路径。"""
        ...

    def set_selected_device_paths(self, paths: list[str]) -> None:
        """保存手动选择的设备路径。"""
        ...

    def has_selected_devices(self) -> bool:
        """是否已配置手动设备选择。"""
        ...

    def get_active_device_paths(self) -> list[str]:
        """返回当前正在监听的设备路径列表。"""
        ...

    def restart_with_selection(self, paths: list[str]) -> None:
        """停止当前监听并使用指定设备重新启动。"""
        ...

    def restart_auto_detect(self) -> None:
        """停止当前监听并恢复自动发现。"""
        ...
