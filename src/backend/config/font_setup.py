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

    # ADR-785/786：QML 打字区回退字体族原写通用名 monospace——
    # fontconfig 会映射到真实等宽字体，macOS/Windows 的 Qt
    # 却找不到名为 Monospace 的字体，每次启动刷一条
    # "Populating font family aliases" 警告（CI macOS 实测；
    # insertSubstitution 替身登记压不掉该警告，ADR-786）。
    # 通用名替身仍登记（其它面偶发引用时解析到等宽字体），
    # QML 回退改走 system_fixed_font_family 上下文属性。
    fixed_family = system_fixed_font_family()
    if fixed_family.lower() != "monospace":
        QFont.insertSubstitution("monospace", fixed_family)
        QFont.insertSubstitution("Monospace", fixed_family)


# ADR-890：FixedFont 解析出的族名不在字体库时（macOS 实测
# 解析结果即通用名 Monospace 本身，CI 场景噪声警告逐字
# 点名它），按此序挑真实存在的等宽族；monospace 只在
# 字体库真有此族（Linux/fontconfig）时才算数。
_PREFERRED_FIXED_FAMILIES = (
    "Menlo",
    "SF Mono",
    "Monaco",
    "Consolas",
    "Cascadia Mono",
    "Courier New",
    "DejaVu Sans Mono",
    "Liberation Mono",
    "Noto Sans Mono",
    "monospace",
)


def system_fixed_font_family() -> str:
    """系统等宽字体族名（ADR-786/890），保证族名真实存在。

    QML 打字区字体未就绪时的回退族：必须用真实存在的族名，
    通用名 monospace 在 macOS/Windows 触发 Qt 字体别名
    警告。ADR-890：FixedFont 的解析结果本身也可能是
    通用名（macOS 返回 Monospace 而字体库无此族），
    故解析结果先与字体库核对，不在库则按偏好序挑
    真实等宽族，再不行取库中首个等宽族、系统通用族，
    全无才回退通用名。Linux 上 FixedFont 是 monospace
    且库中有此族，逐字不变。
    """
    from PySide6.QtGui import QFontDatabase

    family = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont).family()
    families = QFontDatabase.families()
    by_lower = {name.lower(): name for name in families}
    if family and family.lower() in by_lower:
        return family
    for preferred in _PREFERRED_FIXED_FAMILIES:
        actual = by_lower.get(preferred.lower())
        if actual is not None and QFontDatabase.isFixedPitch(actual):
            return actual
    for name in families:
        if QFontDatabase.isFixedPitch(name):
            return name
    general = QFontDatabase.systemFont(QFontDatabase.SystemFont.GeneralFont).family()
    if general and general.lower() in by_lower:
        return general
    return family or "monospace"


def ensure_utf8_stdio() -> None:
    """把 stdout/stderr 切到 UTF-8（errors="replace"）。

    Windows 控制台/管道默认 cp1252/GBK，RinUI 启动时 ``print("✨ ...")``
    会直接抛 UnicodeEncodeError 中断启动。无控制台（Nuitka GUI）时流为 None，跳过。

    政策单点在 ``utils.inherited_state``（ADR-760）：
    main 入口最前已切过一遍（CLI 判定输出在其之前），
    这里保留给 main 模块导入期/程序化路径幂等重切。
    """
    from ..utils.inherited_state import ensure_utf8_output_streams

    ensure_utf8_output_streams()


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
