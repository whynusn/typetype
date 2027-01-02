import copy
import json
import math
import os
import platform
import sys
from enum import Enum
from pathlib import Path

try:
    import fcntl
except ImportError:
    fcntl = None


def _windows_build():
    """Windows build 号安全解析（ADR-714）。

    原实现 ``int(platform.version().split(".")[2])`` 在 version
    为空/少段/非数字时裸崩，且本模块 import 期 DEFAULT_CONFIG
    就调用 is_win10/is_win11——解析失败等于打崩启动。release
    字符串词典序比较（"8.1" >= "10" 为真）也不再参与判定，
    只认 build 号：Win10 首版 10240、Win11 首版 22000。
    解析不了回 None，调用方按不支持处理。
    """
    try:
        parts = str(platform.version()).split(".")
        return int(parts[2])
    except (IndexError, ValueError):
        return None


def is_win11():
    build = _windows_build()
    return bool(is_windows() and build is not None and build >= 22000)


def is_win10():
    build = _windows_build()
    return bool(is_windows() and build is not None and build >= 10240)


def is_windows():
    return platform.system() == "Windows"


def resource_path(relative_path):
    """兼容 PyInstaller 打包和开发环境的路径"""
    if hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / relative_path
    return Path(relative_path).resolve()


rinui_core_path = Path(__file__).resolve().parent  # RinUI/core 目录


def _app_config_file() -> Path:
    system = platform.system()
    if system == "Darwin":
        return (
            Path.home()
            / "Library"
            / "Application Support"
            / "TypeType"
            / "config.json"
        )
    if system == "Windows":
        appdata = os.environ.get("APPDATA")
        if appdata:
            return Path(appdata) / "TypeType" / "config.json"
        return Path.home() / "AppData" / "Roaming" / "TypeType" / "config.json"
    return Path.home() / ".config" / "typetype" / "config.json"


APP_CONFIG_FILE = _app_config_file()
APP_CONFIG_PATH = APP_CONFIG_FILE.parent
RINUI_PATH = resource_path(
    rinui_core_path.parent.parent
)  # 使用 resource_path 处理路径，等同 ../../

DEFAULT_CONFIG = {
    "theme": {
        "current_theme": "Auto",
    },
    "win10_feat": {
        "backdrop_light": 0xA6FFFFFF,
        "backdrop_dark": 0xA6000000,
    },
    "theme_color": "#605ed2",
    # ADR-803：减少动态效果（默认关；只认严格 bool，见
    # clean_ui_config）。此前 Utils.reducedMotion 是死代码：
    # 从未被赋值、无设置项、duration 只有 7 处路由。
    "reduced_motion": False,
    # ADR-815：界面文字大小（WCAG 1.4.4 文字缩放残差收口）。
    # 字阶集中在 themes/light|dark 的 typography，此前固定
    # 12–68px、无应用内缩放，界面文字放大只能靠 OS 显示缩放。
    "text_scale": 1.0,
    "backdrop_effect": "mica" if is_win11() else "acrylic" if is_win10() else "none",
}


# ADR-815：界面文字大小档位（100% / 125% / 150% / 200%，
# 200% 对齐 WCAG 1.4.4 上限口径）。手改配置的中间值吸附到
# 最近档位；毒化值（bool/字符串/容器/非有限）回 None 由
# 调用方回默认 1.0，不让手改配置把界面字号打到不可读。
TEXT_SCALE_STEPS = (1.0, 1.25, 1.5, 2.0)


def clean_text_scale(value):
    """界面文字大小清洗：合法数值吸附最近档位，毒化回 None。"""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not math.isfinite(value):
        return None
    return min(TEXT_SCALE_STEPS, key=lambda step: abs(step - value))


class Theme(Enum):
    Auto = "Auto"
    Dark = "Dark"
    Light = "Light"


class BackdropEffect(Enum):
    None_ = "none"
    Acrylic = "acrylic"
    Mica = "mica"
    Tabbed = "tabbed"


# 【本地修改 10】ui 段形状收口（ADR-713）：config.json 可被手改/
# 同步工具写坏。此前 ui 为 list/str 时 _deep_merge 对其 .items()
# 裸崩打崩启动；theme/theme_color/backdrop_effect 容器值与
# win10_feat 非 int 原样直达 ThemeManager（current_theme 容器
# 让 _actual_theme 回容器、Slot(result=str) 转换崩、ctypes
# GradientColor 赋值崩）；未知键十万字/五千键/深嵌套随每次
# save_config 写回驻留；save 时磁盘文件损坏/非 dict 被当 {}
# 覆盖，整份 config 其余段（订阅等）被 ui 一段抹掉。
# 清洗单点 clean_ui_config：已知键按值域校验回默认，未知键
# 有界保留（reader_font_path 等前向兼容键不丢，界与 backend
# utils.safe_json.clean_bounded_json_value 同值，vendored
# 不 import backend 故内联，改界两处同步）；读文件封顶
# 64 MiB（与 backend MAX_LOCAL_JSON_BYTES 同值）；save 时
# 既有文件非空且不可解析/非 dict/超限 → 放弃保存保文件，
# 不拿 ui 段覆盖整份配置（RuntimeConfig 隔离修复后自愈）。
_MAX_CONFIG_BYTES = 64 * 1024 * 1024
_BOUNDED_MAX_DEPTH = 8
_BOUNDED_MAX_NODES = 1024
_BOUNDED_MAX_ITEMS = 256
_BOUNDED_MAX_STR_CHARS = 4096
_BOUNDED_MAX_KEY_CHARS = 128
_BOUNDED_MAX_NUMBER = 10**15


def _clean_bounded_value(value):
    """有界 JSON 值清洗：合法回深拷贝，毒化/超界回 None。"""
    nodes = 0

    def clean(item, depth):
        nonlocal nodes
        nodes += 1
        if nodes > _BOUNDED_MAX_NODES or depth > _BOUNDED_MAX_DEPTH:
            raise ValueError
        if item is None or isinstance(item, bool):
            return item
        if isinstance(item, str):
            if len(item) > _BOUNDED_MAX_STR_CHARS:
                raise ValueError
            return item
        if isinstance(item, int):
            if abs(item) > _BOUNDED_MAX_NUMBER:
                raise ValueError
            return item
        if isinstance(item, float):
            if not math.isfinite(item) or abs(item) > _BOUNDED_MAX_NUMBER:
                raise ValueError
            return item
        if isinstance(item, list):
            if len(item) > _BOUNDED_MAX_ITEMS:
                raise ValueError
            return [clean(child, depth + 1) for child in item]
        if isinstance(item, dict):
            if len(item) > _BOUNDED_MAX_ITEMS:
                raise ValueError
            result = {}
            for key, child in item.items():
                if not isinstance(key, str) or len(key) > _BOUNDED_MAX_KEY_CHARS:
                    raise ValueError
                result[key] = clean(child, depth + 1)
            return result
        raise ValueError

    try:
        return clean(value, 0)
    except (ValueError, RecursionError):
        return None


_THEME_COLOR_HEX = None  # 懒编译的 hex 回退正则


def is_valid_theme_color(value) -> bool:
    """主题色值域单点（ADR-714）：只认 Qt 能解析的颜色字符串。

    ADR-713 只查非空 ≤64 字，"not-a-color"/"#12" 这类非法色
    照样落盘，QML ``Qt.color()`` 解析失败回透明、主色静默
    失效且无自愈。判定与 QML 同口径走 ``QColor.fromString``
    （hex #RGB/#RRGGBB/#AARRGGBB、命名色、transparent 均
    合法，逐字保留）；Qt 不可用时回退 hex/transparent 形状。
    """
    if not isinstance(value, str) or not value or len(value) > 64:
        return False
    try:
        from PySide6.QtGui import QColor

        return QColor.fromString(value).isValid()
    except Exception:
        global _THEME_COLOR_HEX
        if _THEME_COLOR_HEX is None:
            import re

            _THEME_COLOR_HEX = re.compile(
                r"#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})\Z"
            )
        return value == "transparent" or bool(_THEME_COLOR_HEX.match(value))


def clean_ui_config(raw, defaults):
    """ui 段清洗单点：已知键值域校验、未知键有界保留。

    合法配置逐字不变；毒化已知值回 defaults 对应值，毒化
    未知键整键丢弃不截断。
    """
    result = copy.deepcopy(defaults)
    if not isinstance(raw, dict):
        return result
    for key, value in raw.items():
        if not isinstance(key, str) or not key or len(key) > _BOUNDED_MAX_KEY_CHARS:
            continue
        if key == "theme":
            theme = dict(result.get("theme") or {})
            if isinstance(value, dict):
                for sub_key, sub_value in value.items():
                    if sub_key == "current_theme":
                        if sub_value in ("Auto", "Light", "Dark"):
                            theme["current_theme"] = sub_value
                    elif isinstance(sub_key, str) and len(sub_key) <= 128:
                        cleaned = _clean_bounded_value(sub_value)
                        if cleaned is not None:
                            theme[sub_key] = cleaned
            result["theme"] = theme
        elif key == "win10_feat":
            feat = dict(result.get("win10_feat") or {})
            if isinstance(value, dict):
                for sub_key, sub_value in value.items():
                    if sub_key in ("backdrop_light", "backdrop_dark"):
                        if (
                            isinstance(sub_value, int)
                            and not isinstance(sub_value, bool)
                            and 0 <= sub_value <= 0xFFFFFFFF
                        ):
                            feat[sub_key] = sub_value
                    elif isinstance(sub_key, str) and len(sub_key) <= 128:
                        cleaned = _clean_bounded_value(sub_value)
                        if cleaned is not None:
                            feat[sub_key] = cleaned
            result["win10_feat"] = feat
        elif key == "theme_color":
            if is_valid_theme_color(value):
                result["theme_color"] = value
        elif key == "backdrop_effect":
            if value in ("none", "acrylic", "mica", "tabbed"):
                result["backdrop_effect"] = value
        elif key == "text_scale":
            # ADR-815：合法数值吸附档位落盘，毒化值回默认。
            cleaned_scale = clean_text_scale(value)
            if cleaned_scale is not None:
                result["text_scale"] = cleaned_scale
        elif key == "reduced_motion":
            # ADR-803：只认严格 bool，1/"true" 等毒化值回默认关，
            # 不让手改配置把动画意外全关（或反之）。
            if isinstance(value, bool):
                result["reduced_motion"] = value
        else:
            if len(result) >= _BOUNDED_MAX_ITEMS:
                continue
            cleaned = _clean_bounded_value(value)
            if cleaned is not None:
                result[key] = cleaned
    return result


class AppUIConfigManager:
    """应用层 UI 配置管理器，读写用户 config.json 的 ui 字段。

    所有运行时修改（主题切换等）都写入用户可写配置文件的 ui 字段。
    """

    def __init__(self, config_path: Path, defaults: dict):
        self._config_path = Path(config_path)
        self._defaults = defaults
        self.config: dict = {}
        self._full_app_config: dict = {}
        self.load()

    def load(self) -> None:
        """加载配置：优先从用户配置的 ui 字段读取，回退到默认值。"""
        raw_ui = None
        if self._config_path.exists():
            try:
                with self._config_path.open("rb") as f:
                    raw = f.read(_MAX_CONFIG_BYTES + 1)
                if len(raw) <= _MAX_CONFIG_BYTES:
                    full = json.loads(raw.decode("utf-8"))
                    if isinstance(full, dict):
                        raw_ui = full.get("ui")
            except Exception:
                raw_ui = None
        # 只保留清洗后的 ui 段，不驻留整份配置（其余段归
        # RuntimeConfig，save 时重新读盘合并）。
        self.config = clean_ui_config(raw_ui, self._defaults)

    def save_config(self) -> None:
        """将 UI 配置写回用户配置的 ui 字段。"""
        # 落盘前同口径清洗：直接嵌套赋值
        # （AppUIConfig["theme"]["current_theme"] = …）也收口。
        self.config = clean_ui_config(self.config, self._defaults)
        try:
            self._config_path.parent.mkdir(parents=True, exist_ok=True)

            # 与 RuntimeConfig 使用同一份 config.json。必须先加锁再读写，
            # 避免 open("w") 先截断文件后被另一端读取到空配置。
            with self._config_path.open("a+b") as f:
                try:
                    if fcntl is not None:
                        fcntl.lockf(f.fileno(), fcntl.LOCK_EX)
                except (OSError, AttributeError):
                    pass

                f.seek(0)
                raw = f.read(_MAX_CONFIG_BYTES + 1)
                if raw.strip():
                    if len(raw) > _MAX_CONFIG_BYTES:
                        print("Error saving UI config: config file too large")
                        return
                    try:
                        full_app_config = json.loads(raw.decode("utf-8"))
                    except (ValueError, RecursionError, UnicodeDecodeError):
                        # 既有文件损坏：放弃保存保文件，不拿 ui
                        # 段覆盖整份配置（订阅等其余段）。
                        print("Error saving UI config: existing config unreadable")
                        return
                    if not isinstance(full_app_config, dict):
                        print("Error saving UI config: existing config not a dict")
                        return
                else:
                    full_app_config = {}

                full_app_config["ui"] = self.config
                self._full_app_config = full_app_config

                f.seek(0)
                f.truncate()
                f.write(
                    json.dumps(full_app_config, ensure_ascii=False, indent=4).encode(
                        "utf-8"
                    )
                )
                f.write(b"\n")
        except Exception as e:
            print(f"Error saving UI config: {e}")

    def __getitem__(self, key: str):
        return self.config.get(key)

    def __setitem__(self, key: str, value) -> None:
        self.config[key] = value
        self.save_config()

    def __repr__(self) -> str:
        return json.dumps(self.config, ensure_ascii=False, indent=4)


# 应用层 UI 配置（读写用户 config.json 的 ui 字段）
AppUIConfig = AppUIConfigManager(
    config_path=APP_CONFIG_FILE,
    defaults=DEFAULT_CONFIG,
)
