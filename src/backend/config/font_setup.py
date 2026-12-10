"""Qt 字体初始化与 RinUI darkdetect 补丁。"""

from __future__ import annotations

import os
import sys
from typing import TYPE_CHECKING

import darkdetect

import RinUI.core.theme as _rinui_theme

from ..utils.packaging import resource_path
from ..utils.subprocess_output import run_bounded

if TYPE_CHECKING:
    from PySide6.QtWidgets import QApplication


def _check_darkdetect_support() -> bool:
    """RinUI 原始实现不支持 Linux，但 darkdetect 在 Linux (D-Bus/gsettings) 上可用。"""
    try:
        return darkdetect.theme() is not None
    except Exception:
        return False


def install_rinui_darkdetect_patch() -> None:
    """修补 RinUI ThemeManager 的 darkdetect 检测，必须在 RinUIWindow 实例化前调用。"""
    _rinui_theme.check_darkdetect_support = _check_darkdetect_support


def find_system_cjk_font() -> str | None:
    """用 fontconfig 找一个支持中文的系统字体。"""
    if sys.platform == "win32" or sys.platform == "darwin":
        return None  # Windows/macOS 直接走 subset 回退
    preferred = [
        "HarmonyOS Sans SC",
        "LXGW WenKai",
        "Noto Sans CJK SC",
        "Source Han Sans CN",
        "WenQuanYi Zen Hei",
    ]
    try:
        # fc-list 输出有界读取（ADR-669）：字体再多也远小于 8 MiB，
        # 超限/超时按无可用字体回退 subset。
        result = run_bounded(
            ["fc-list", ":lang=zh", "family"],
            timeout=5,
            stdout_limit=8 * 1024 * 1024,
            stderr_limit=64 * 1024,
        )
        stdout = result.stdout.decode("utf-8", errors="replace")
        available = (
            set(stdout.strip().split("\n"))
            if result.returncode == 0
            and not result.timed_out
            and not result.stdout_overflow
            else set()
        )
    except OSError:
        available = set()
    for name in preferred:
        if any(name in f for f in available):
            return name
    # 兜底：任意一个系统 CJK 字体（优于 subset 回退导致乱码）
    return next(iter(available), None)


def setup_app_font(app: QApplication) -> None:
    """注册 UI 字体并设为应用默认字体。

    RinUI 内部组件在 Linux 上读取 Qt.application.font.family，
    设置后所有 RinUI 控件自动使用该字体，无需逐个覆盖。

    subset 字体仅通过 addApplicationFont 加载到 Qt 内部数据库，
    fontconfig 不感知它。当 Qt 偶尔走 fontconfig 路径解析时，
    subset 的 family name 无法被解析，导致中文全部乱码。
    因此 app 字体必须选用 fontconfig 也能识别的系统 CJK 字体。
    """
    from PySide6.QtGui import QFont, QFontDatabase

    ui_font_path = str(
        resource_path("resources", "fonts", "HarmonyOS_Sans_SC_Regular-subset.ttf")
    )
    # subset 字体仍注册到 Qt 数据库，供字体 Dialog 的 FontLoader 使用
    font_id = QFontDatabase.addApplicationFont(ui_font_path)

    cjk_family = find_system_cjk_font()
    if cjk_family:
        app.setFont(QFont(cjk_family))
    elif font_id != -1:
        # 系统无 CJK 字体时才回退到 subset
        families = QFontDatabase.applicationFontFamilies(font_id)
        if families:
            app.setFont(QFont(families[0]))


def ensure_utf8_stdio() -> None:
    """把 stdout/stderr 切到 UTF-8（errors="replace"）。

    Windows 控制台/管道默认 cp1252/GBK，RinUI 启动时 ``print("✨ ...")``
    会直接抛 UnicodeEncodeError 中断启动。无控制台（Nuitka GUI）时流为 None，跳过。
    """
    import sys

    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (ValueError, OSError):
            pass


def setup_quick_controls_style() -> None:
    """统一 Qt Quick Controls 样式为 Fusion（须在 QML 引擎创建前调用）。

    Qt 6 默认在 macOS/Windows 用原生样式，原生样式不支持自定义
    ``background`` 等属性（QML 里大量覆盖，会刷警告且外观失效）；Linux 默认即 Fusion。
    用户显式设置 ``QT_QUICK_CONTROLS_STYLE`` 时尊重之。
    """
    if os.environ.get("QT_QUICK_CONTROLS_STYLE"):
        return
    from PySide6.QtQuickControls2 import QQuickStyle

    QQuickStyle.setStyle("Fusion")
