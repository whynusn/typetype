import atexit
import ctypes
import platform
import sys
import time

import darkdetect
from PySide6.QtCore import QObject, QThread, Signal, Slot

from .config import (
    DEFAULT_CONFIG,
    AppUIConfig,
    BackdropEffect,
    clean_text_scale,
    is_valid_theme_color,
    is_win10,
    is_win11,
    is_windows,
)

# 【本地修改 11】ThemeManager 直达面形状收口（ADR-714）：
# QML 直达 Slot 与系统主题回调的入参/返回值此前不设防——
# 非法主题色落盘、未知 backdrop 先发信号后报错、set_window
# 对 None 裸崩且重复登记无界、darkdetect 抛异常/回怪值让
# get_theme 裸崩与监听线程静默死亡、平台版本字符串解析
# 裸崩。以下清洗单点与 config.clean_ui_config 同口径。
THEME_NAMES = ("Auto", "Light", "Dark")
BACKDROP_EFFECTS = ("none", "acrylic", "mica", "tabbed")
MAX_WINDOW_HANDLES = 64


def _system_theme():
    """系统主题安全读取：只认 Light/Dark，异常/怪值回 None。"""
    try:
        theme = darkdetect.theme()
    except Exception:
        return None
    return theme if theme in ("Light", "Dark") else None


def check_darkdetect_support():
    system = platform.system()
    if system == "Darwin":
        # mac_ver 为空/非数字时原实现 int() 裸崩（ADR-714）；
        # 解析不了按不支持处理，少段 minor 回 0。
        try:
            parts = str(platform.mac_ver()[0]).split(".")
            major = int(parts[0])
            minor = int(parts[1]) if len(parts) > 1 else 0
        except (IndexError, ValueError):
            return False
        return (major == 10 and minor >= 14) or major > 10

    if system == "Windows":
        # release 词典序比较让 "8.1" >= "10" 为真；只认数字大版本。
        try:
            return int(str(platform.release()).split(".")[0]) >= 10
        except ValueError:
            return False
    return False


ACCENT_STATES = {"acrylic": 3, "mica": 2, "tabbed": 4, "none": 0}

ACCENT_SUPPORT = {
    "acrylic": is_win10(),
    "mica": is_win11(),
    "tabbed": is_win10(),
    "none": True,
}


class ACCENT_POLICY(ctypes.Structure):
    _fields_ = [
        ("AccentState", ctypes.c_int),
        ("AccentFlags", ctypes.c_int),
        ("GradientColor", ctypes.c_int),
        ("AnimationId", ctypes.c_int),
    ]


class WINDOWCOMPOSITIONATTRIBDATA(ctypes.Structure):
    _fields_ = [
        ("Attrib", ctypes.c_int),
        ("pvData", ctypes.c_void_p),
        ("cbData", ctypes.c_size_t),
    ]


class ThemeListener(QThread):
    """
    监听系统颜色模式

    【本地修改 7】原实现是 ``while True`` 死循环 + ``stop()`` 用 ``terminate()``。
    只要没人显式调用 ``clean_up()``，退出时这个仍在运行的 QThread 会被销毁，
    Qt 直接 ``qFatal("QThread: Destroyed while thread is still running")``，
    进程 **SIGABRT**（实测：创建过 RinUIWindow 的进程每次正常退出必崩）。
    改为协作式退出：可中断的轮询 + ``quit()/wait()``，并在 ``start_listener``
    里注册 ``atexit`` 兜底。
    """

    themeChanged = Signal(str)

    def run(self):
        # darkdetect 抛异常（D-Bus 断开等）原实现让监听线程
        # 静默死亡、系统主题跟随永久失效；怪值还会经信号直达
        # QML load_qml 拼类型名。统一走 _system_theme（ADR-714）。
        last_theme = _system_theme()
        while not self.isInterruptionRequested():
            current_theme = _system_theme()
            if current_theme is not None and current_theme != last_theme:
                last_theme = current_theme
                self.themeChanged.emit(current_theme)
                print(f"Theme changed: {current_theme}")
            # 分段 sleep：退出请求能在 ~0.1s 内响应，不用干等满一轮
            for _ in range(10):
                if self.isInterruptionRequested():
                    break
                time.sleep(0.1)

    def stop(self):
        """请求线程退出并等待（幂等）。"""
        if not self.isRunning():
            return
        self.requestInterruption()
        self.quit()
        self.wait(3000)


class ThemeManager(QObject):
    themeChanged = Signal(str)
    backdropChanged = Signal(str)
    # ADR-803：减少动态效果开关（持久化 ui.reduced_motion）。
    reducedMotionChanged = Signal(bool)
    # ADR-815：界面文字大小（持久化 ui.text_scale）。
    textScaleChanged = Signal(float)
    _instance = None

    # DWM 常量保持不变
    DWMWA_USE_IMMERSIVE_DARK_MODE = 20
    DWMWA_WINDOW_CORNER_PREFERENCE = 33
    DWMWA_NCRENDERING_POLICY = 2
    DWMNCRENDERINGPOLICY_ENABLED = 2
    DWMWA_SYSTEMBACKDROP_TYPE = 38
    WCA_ACCENT_POLICY = 19

    # 圆角
    DWMWCP_DEFAULT = 0
    DWMWCP_DONOTROUND = 1
    DWMWCP_ROUND = 2
    DWMWCP_ROUNDSMALL = 3

    def clean_up(self):
        """
        清理资源并停止主题监听。

        【本地修改 7】幂等（先摘下 listener 再停）：atexit 与调用方显式调用
        可能同时发生，重复 stop 无意义；且退出期必须真正把线程停下来，
        否则 Qt 在销毁仍在运行的 QThread 时直接 qFatal → SIGABRT。
        """
        listener = getattr(self, "listener", None)
        self.listener = None
        if listener is None:
            return
        AppUIConfig.save_config()
        listener.stop()

    def __new__(cls, *args, **kwargs):
        """
        单例管理，共享主题状态
        :param args:
        :param kwargs:
        """
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if hasattr(self, "_initialized") and self._initialized:
            return
        self._initialized = True
        super().__init__()
        self.theme_dict = {"Light": 0, "Dark": 1}

        self.listener = None  # 监听线程
        self.windows = []  # 窗口句柄（实例级，原类属性跨实例共享）
        self.current_theme = DEFAULT_CONFIG["theme"]["current_theme"]  # 当前主题
        self.is_darkdetect_supported = check_darkdetect_support()

        try:
            loaded = AppUIConfig["theme"]["current_theme"]
            if loaded in THEME_NAMES:
                self.current_theme = loaded
        except Exception as e:
            print(f"Failed to load config because of {e}, using default config")

        self.start_listener()

    def start_listener(self):
        if not self.is_darkdetect_supported:
            print("darkdetect not supported on this platform")
            return
        self.listener = ThemeListener()
        self.listener.themeChanged.connect(self._handle_system_theme)
        self.listener.start()
        # 【本地修改 7】兜底：进程退出前一定停掉监听线程。调用方（main.shutdown）
        # 也会显式调用 clean_up()，两条路都指向同一个幂等方法。
        atexit.register(self.clean_up)

    def set_window(self, window):  # 绑定窗口句柄
        # None/无 winId 原实现 AttributeError 裸崩；load() 重复
        # 调用同句柄无界重复登记（ADR-714）。只认正 int 句柄、
        # 去重、封顶，非法静默拒绝回 False。
        try:
            hwnd = int(window.winId())
        except Exception:
            return False
        if hwnd <= 0 or hwnd in self.windows:
            return False
        if len(self.windows) >= MAX_WINDOW_HANDLES:
            return False
        self.windows.append(hwnd)
        print(f"Window handle set: {hwnd}")
        return True

    def _handle_system_theme(self):
        if self.current_theme == "Auto":
            self._update_window_theme()
            self.themeChanged.emit(self._actual_theme())
        else:
            # 保持当前背景效果不变
            self._update_window_theme()

    @Slot(str, result=int)
    def apply_backdrop_effect(self, effect_type: str):
        """
        应用背景效果
        :param effect_type: str, 背景效果类型（acrylic, mica, tabbed, none）
        :return: 0 成功；-1 效果非法/平台不支持；-2 非 Windows 或未绑定窗口

        ADR-714：先校验后动作。原实现未知效果在 Windows 上先
        emit backdropChanged 再回 -1，QML 据信号把
        backdropEnabled 置真而效果并未应用；十万字入参还会
        整串 print 刷屏。非法/不支持一律不发信号、不写配置。
        """
        if effect_type not in BACKDROP_EFFECTS:
            return -1
        if not is_windows() or not self.windows:
            print(f'Cannot apply effect "{effect_type}" on this platform')
            return -2  # 非 windows或未绑定窗口
        if not ACCENT_SUPPORT.get(effect_type, False):
            print(f'Effect "{effect_type}" not supported on this platform')
            return -1  # 效果不支持

        self._update_window_theme()
        accent_state = ACCENT_STATES[effect_type]
        for hwnd in self.windows:
            if is_win11():
                ctypes.windll.dwmapi.DwmSetWindowAttribute(
                    hwnd,
                    self.DWMWA_SYSTEMBACKDROP_TYPE,
                    ctypes.byref(ctypes.c_int(accent_state)),
                    ctypes.sizeof(ctypes.c_int),
                )
            elif is_win10() and effect_type == BackdropEffect.Acrylic.value:
                self._apply_win10_effect(effect_type, hwnd)

        AppUIConfig["backdrop_effect"] = effect_type
        self.backdropChanged.emit(effect_type)
        return 0  # 成功

    def _apply_win10_effect(self, effect_type, hwnd):
        """
        应用 Windows 10 背景效果
        :param effect_type: str, 背景效果类型（acrylic, tabbed(actually blur)
        """
        if effect_type not in ACCENT_STATES:
            return
        backdrop_color = AppUIConfig["win10_feat"][
            "backdrop_dark" if self.is_dark_theme() else "backdrop_light"
        ]
        if (
            not isinstance(backdrop_color, int)
            or isinstance(backdrop_color, bool)
            or not 0 <= backdrop_color <= 0xFFFFFFFF
        ):
            backdrop_color = DEFAULT_CONFIG["win10_feat"][
                "backdrop_dark" if self.is_dark_theme() else "backdrop_light"
            ]

        accent = ACCENT_POLICY()
        accent.AccentState = ACCENT_STATES[effect_type]
        accent.AccentFlags = 2
        accent.GradientColor = backdrop_color
        data = WINDOWCOMPOSITIONATTRIBDATA()
        data.Attrib = self.WCA_ACCENT_POLICY
        data.pvData = ctypes.cast(ctypes.pointer(accent), ctypes.c_void_p)
        data.cbData = ctypes.sizeof(accent)

        try:
            set_window_composition = ctypes.windll.user32.SetWindowCompositionAttribute
            set_window_composition(hwnd, ctypes.byref(data))
        except Exception as e:
            print(f"Failed to apply acrylic on Win10: {e}")

    def apply_window_effects(self):  # 启用圆角阴影
        if sys.platform != "win32" or not self.windows:
            return

        dwm = ctypes.windll.dwmapi

        # 启用非客户端渲染策略（让窗口边框具备阴影）
        ncrp = ctypes.c_int(self.DWMNCRENDERINGPOLICY_ENABLED)
        for hwnd in self.windows:
            dwm.DwmSetWindowAttribute(
                hwnd,
                self.DWMWA_NCRENDERING_POLICY,
                ctypes.byref(ncrp),
                ctypes.sizeof(ncrp),
            )

            # 启用圆角效果
            corner_preference = ctypes.c_int(self.DWMWCP_ROUND)
            dwm.DwmSetWindowAttribute(
                hwnd,
                self.DWMWA_WINDOW_CORNER_PREFERENCE,
                ctypes.byref(corner_preference),
                ctypes.sizeof(corner_preference),
            )
        # print("Enabled Rounded and Shadows")

    def _update_window_theme(self):  # 更新窗口的颜色模式
        if sys.platform != "win32" or not self.windows:
            return
        actual_theme = self._actual_theme()
        for hwnd in self.windows:
            if is_win11():
                ctypes.windll.dwmapi.DwmSetWindowAttribute(
                    hwnd,
                    self.DWMWA_USE_IMMERSIVE_DARK_MODE,
                    ctypes.byref(ctypes.c_int(self.theme_dict[actual_theme])),
                    ctypes.sizeof(ctypes.c_int),
                )
            elif (
                is_win10()
                and AppUIConfig["backdrop_effect"] == BackdropEffect.Acrylic.value
            ):
                self._apply_win10_effect(AppUIConfig["backdrop_effect"], hwnd)
            else:
                print(f"Cannot apply backdrop on {platform.system()}")

        # print(f"Window theme updated to {actual_theme}")

    def is_dark_theme(self):
        """是否为暗黑主题"""
        return self._actual_theme() == "Dark"

    def _actual_theme(self):
        """实际应用的主题（恒回 Light/Dark，ADR-714）。

        原实现 Auto 时 darkdetect 回怪值（如 "Purple"）原样
        透传，_update_window_theme 查 theme_dict KeyError、
        QML load_qml 拿怪值拼类型名；darkdetect 抛异常则
        get_theme Slot 裸崩。current_theme 被直改成非法值
        同样回 Light，不透传。
        """
        if self.current_theme == "Auto":
            if self.is_darkdetect_supported:
                return _system_theme() or "Light"
            return "Light"
        return (
            self.current_theme if self.current_theme in ("Light", "Dark") else "Light"
        )

    @Slot(str, result=bool)
    def toggle_theme(self, theme: str):  # 切换主题
        if theme not in THEME_NAMES:  # 三状态
            return False
        if self.current_theme != theme:
            print(f"Switching to '{theme}' theme")
            self.current_theme = theme
            AppUIConfig["theme"]["current_theme"] = theme
            # 嵌套赋值不触发 __setitem__ 保存，原实现要等退出
            # clean_up 才落盘，崩溃/强杀即丢主题选择（ADR-714）。
            AppUIConfig.save_config()
            self._update_window_theme()
            self.themeChanged.emit(self._actual_theme())
        return True

    @Slot(result=str)
    def get_theme(self):
        return self._actual_theme()

    @Slot(result=str)
    def get_theme_name(self):
        """获取当前主题名称"""
        return (
            self.current_theme
            if self.current_theme in THEME_NAMES
            else DEFAULT_CONFIG["theme"]["current_theme"]
        )

    @Slot(result=str)
    def get_backdrop_effect(self):
        """获取当前背景效果"""
        effect = AppUIConfig["backdrop_effect"]
        return (
            effect if effect in BACKDROP_EFFECTS else DEFAULT_CONFIG["backdrop_effect"]
        )

    @Slot(str, result=bool)
    def set_theme_color(self, color):
        """设置当前主题颜色（非法色拒绝且不落盘，ADR-714）。"""
        if not is_valid_theme_color(color):
            return False
        AppUIConfig["theme_color"] = color  # __setitem__ 即保存
        return True

    @Slot(result=str)
    def get_theme_color(self):
        """获取当前主题颜色"""
        color = AppUIConfig["theme_color"]
        return color if is_valid_theme_color(color) else DEFAULT_CONFIG["theme_color"]

    @Slot(result=bool)
    def get_reduced_motion(self):
        """减少动态效果是否开启（ADR-803，只认严格 bool）。"""
        value = AppUIConfig["reduced_motion"]
        return value if isinstance(value, bool) else DEFAULT_CONFIG["reduced_motion"]

    @Slot(bool, result=bool)
    def set_reduced_motion(self, enabled):
        """设置减少动态效果并落盘（ADR-803）。

        直达面形状收口同 ADR-714：只认严格 bool（Slot(bool)
        会把 QML 侧真值强转，Python 直调的 1/"true" 在此拒绝），
        非法不落盘不发信号。等值不重复落盘/发信号。
        """
        if not isinstance(enabled, bool):
            return False
        if self.get_reduced_motion() != enabled:
            AppUIConfig["reduced_motion"] = enabled  # __setitem__ 即保存
            self.reducedMotionChanged.emit(enabled)
        return True

    @Slot(result=float)
    def get_text_scale(self):
        """界面文字大小档位（ADR-815，毒化值回默认 1.0）。"""
        cleaned = clean_text_scale(AppUIConfig["text_scale"])
        return cleaned if cleaned is not None else DEFAULT_CONFIG["text_scale"]

    @Slot(float, result=bool)
    def set_text_scale(self, scale):
        """设置界面文字大小并落盘（ADR-815）。

        直达面形状收口同 ADR-714：bool/字符串/容器/非有限
        拒绝不落盘不发信号（Slot(float) 会把 QML 侧真值
        强转，Python 直调的 True/"1.5" 在此拒绝）；合法
        数值吸附最近档位（1.0/1.25/1.5/2.0）。等值不重复
        落盘/发信号。
        """
        cleaned = clean_text_scale(scale)
        if cleaned is None:
            return False
        if self.get_text_scale() != cleaned:
            AppUIConfig["text_scale"] = cleaned  # __setitem__ 即保存
            self.textScaleChanged.emit(cleaned)
        return True
