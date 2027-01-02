"""Qt 环境变量预检单点（ADR-758，续 ADR-762/763/765）。

启动预检链（ADR-753–757）判定了参数、显示、单实例、
继承状态与资源，唯独 Qt 自己读的环境变量没人判定，
而其中几个实证会咬人：

- ``QT_SCALE_FACTOR`` 越界：实测 ``0`` 与 ``nan`` 启动
  后进程 100% CPU 空转、SIGTERM 都退不掉（只能
  SIGKILL）；``0.01`` 同款空转；``100``/``150``（把
  百分比当倍数是常见手误）能拉起但 QPainter 全线
  失效、界面画不出来；``1e9`` 播种都拖不完。
  ``abc`` 这类解析不了的值 Qt 自己忽略、正常启动。
- ``QT_QUICK_BACKEND`` 未知值：Qt 6 已没有 Qt 5 的
  ``opengl`` 后端，照旧教程设 ``opengl`` 或拼错名字，
  应用播种 114 个文件后 abort（退出 134），报错误导
  到「插件没装对」。Qt 6 合法值只有 ``rhi`` /
  ``software`` / ``openvg`` / ``d3d12``。
- ``QT_QUICK_CONTROLS_STYLE`` 未知值（ADR-762）：
  ``setup_quick_controls_style`` 尊重用户显式设置，
  但名字不存在（拼错、大小写不对——实测
  ``material``/``FUSION`` 同样崩）时播种后 QML
  加载 ``module "..." is not installed``、退出 1
  只有 traceback。Qt 内置样式是固定集合
  ``Basic``/``Fusion``/``Imagine``/``Material``/
  ``Universal``/``Default``（大小写敏感），外加
  本平台原生名（Windows 的 ``Windows``、macOS
  的 ``macOS``）；自备样式模块的用户走逃生开关。
- ``QT_FONT_DPI`` 过大（ADR-762）：``10000`` 时
  QPainter 全线失效、警告洪泛（数秒 793KB
  stderr）；``6000`` 同款；``4000`` 内存涨到被
  OOM 强杀。真实显示最高约 400 DPI，``1000``
  实测正常，定上限 1000。
- ``QT_SCREEN_SCALE_FACTORS`` 逐屏缩放过大
  （ADR-763）：``QT_SCALE_FACTOR`` 的逐屏版
  （``2;1.5`` 或 ``HDMI-1=2;DP-1=1.5``），此前
  没判定。实测 ``100`` QPainter 全线失效警告
  洪泛（9 秒 577KB）、``20``/``50`` 拉起后
  SIGTERM 退不掉、``1e9`` 播种都拖不完
  （9 秒只落 73/114 文件）；``10`` 正常。与
  全局版不同，``0``/负数/``0.01``/``nan``/
  ``inf`` Qt 自己忽略、正常启动，只收有限
  且 >10 的条目（任一条目越界整串剔除——
  第二屏的坏值在单屏机上看不见、多屏即咬）。

- ``QT_FATAL_WARNINGS`` / ``QT_FATAL_CRITICALS``
  （ADR-765）：Qt 开发/CI 环境常全局设置，继承到
  本应用后第一条 Qt 警告/critical 即 abort 整个
  进程（退出 -6、播种只落约 30/114 文件、无
  说明）：实测未知 ``-style``（Qt 本会警告后忽略）、
  ``-qmljsdebugger`` 忽略警告、``minimal`` 平台
  插件警告均触发；自有消息处理器也救不了
  （警告照常进日志、随后照样 abort），真实桌面
  的良性警告（插件/字体/QML）同样咬。取值语义
  实测反直觉：空串、``0``、≥2 的整数不致命；
  ``1``、负数、解析不了的值（含 ``false``/
  ``bogus``/空白串/溢出 int32）全致命。
- Qt 代码加载路径的相对条目（ADR-782，续
  ADR-780 PATH / ADR-781 链接器路径的 cwd
  查找面）：``QT_PLUGIN_PATH`` /
  ``QT_QPA_PLATFORM_PLUGIN_PATH`` /
  ``QML2_IMPORT_PATH`` / ``QML_IMPORT_PATH``
  的相对条目按当前目录解析、且排在内置路径
  之前（实测 ``QT_PLUGIN_PATH=.`` 时
  ``libraryPaths()[0]`` 是 cwd，
  ``QML2_IMPORT_PATH=.`` 时 cwd 在内置
  ``Qt/qml`` 之前）。开发环境常全局带
  ``QML2_IMPORT_PATH=./qml`` 之类相对值，
  从不可信目录（下载目录、解压的压缩包）
  启动时，目录里的假 ``QtQuick/Controls``
  空模块顶替内置模块、QML 加载崩退出 1
  （实测播种 55/114）；假平台插件同面。
  空条目 Qt 自己忽略（不指 cwd，与 PATH/
  链接器不同，实测），逐字保留；绝对条目
  与 ``qrc:`` 资源条目逐字保留。
  ``QT_QML_IMPORT_PATH`` 实测不被 Qt 读取，
  不判定。
- 同轮探针排除（Qt 自己降级、不预检）：``abc`` 缩放、
``QT_FONT_DPI=0/-5``
与 ``abc``/``1``、失效 ``DBUS_SESSION_BUS_ADDRESS``、
未知 ``QT_STYLE_OVERRIDE`` 均正常启动。未知
``QT_QPA_PLATFORM`` 维持 ADR-754 放行口径——平台
插件是真扩展点，且 Qt 报错会点名插件；场景图后端
名在 Qt 6 是固定集合，无此顾虑。

口径（main 入口、Qt 导入与播种之前，纯 stdlib）：
越界/未知值从环境里剔除并明说警告后以 Qt 默认值
继续启动，不退出；合法值逐字不动。显式设置
``TYPETYPE_KEEP_QT_ENV=1`` 时整段跳过（自备场景图
后端插件、确需极端缩放的用户自担）。``bootstrap()``
程序化调用不改宿主环境，同 ADR-756/757 口径。
"""

from __future__ import annotations

import math
import os
import re
import sys
from collections.abc import MutableMapping

__all__ = ["sanitize_qt_env"]

# 缩放倍数合法区间：实测 0.01 空转、0.1 正常；
# 真实显示缩放最高约 4，10 以上只可能是百分比手误
# （100/150 实测 QPainter 全线失效）。
_MIN_SCALE_FACTOR = 0.1
_MAX_SCALE_FACTOR = 10.0

# Qt 6 场景图后端合法值（QT_QUICK_BACKEND）；
# Qt 5 的 opengl 不在其中，设了即 abort。
_KNOWN_QUICK_BACKENDS = frozenset({"rhi", "software", "openvg", "d3d12"})

# Qt Quick Controls 内置样式（QT_QUICK_CONTROLS_STYLE，
# 大小写敏感：material/FUSION 实测同样 QML 加载崩）；
# 原生样式名只在本平台存在，异平台名设了即崩，一并剔除。
_KNOWN_QUICK_STYLES = frozenset(
    {"Basic", "Fusion", "Imagine", "Material", "Universal", "Default"}
) | (
    frozenset({"Windows"})
    if sys.platform == "win32"
    else frozenset({"macOS"})
    if sys.platform == "darwin"
    else frozenset()
)

# 字体 DPI 上限：真实显示最高约 400，1000 实测正常；
# 4000 内存涨到 OOM 强杀，6000/10000 QPainter 失效洪泛。
_MAX_FONT_DPI = 1000


def _clean(value: str) -> str:
    """回显清洗：剥控制字符、截断，防终端转义注入。"""
    cleaned = "".join(ch for ch in value if ch.isprintable())
    if len(cleaned) > 80:
        cleaned = cleaned[:80] + "…"
    return cleaned or "(空)"


def _scale_factor_problem(raw: str) -> bool:
    """缩放值是否越界：解析不了的 Qt 自己忽略，放行。"""
    if "_" in raw:  # Python float 认下划线，Qt 不认
        return False
    try:
        value = float(raw)
    except ValueError:
        return False
    return (
        not math.isfinite(value)
        or value < _MIN_SCALE_FACTOR
        or value > _MAX_SCALE_FACTOR
    )


def _screen_scale_problem(raw: str) -> bool:
    """逐屏缩放是否有有限且 >10 的条目（ADR-763）。

    条目形如 ``2`` 或 ``HDMI-1=2``、分号分隔；解析不了、
    非有限（nan/inf）与 ≤10（含 0/负数/极小值）Qt 自己
    忽略或无害，逐字放行——与全局版 0/nan 空转不同。
    """
    for entry in raw.split(";"):
        value_text = entry.partition("=")[2] if "=" in entry else entry
        value_text = value_text.strip()
        if not value_text or "_" in value_text:  # Qt 不认下划线
            continue
        try:
            value = float(value_text)
        except ValueError:
            continue
        if math.isfinite(value) and value > _MAX_SCALE_FACTOR:
            return True
    return False


# QT_FATAL_WARNINGS / QT_FATAL_CRITICALS 致命形态
# （ADR-765 实测）：空串、0、>=2 的 int32 整数不致命；
# 1、负数、解析不了（含 false/bogus/空白串/溢出）
# 全致命——第一条 Qt 警告/critical 即 abort。
_FATAL_INT_RE = re.compile(r"[+-]?[0-9]+")


def _fatal_problem(raw: str) -> bool:
    """致命开关值是否会让第一条警告/critical abort。"""
    if raw == "":
        return False
    text = raw.strip()
    if _FATAL_INT_RE.fullmatch(text) is None:
        return True
    value = int(text)
    if value < -(2**31) or value > 2**31 - 1:
        return True  # Qt toInt 溢出即解析失败，同致命
    return value == 1 or value < 0


# Qt 代码加载路径变量（ADR-782）：插件与 QML 模块
# 搜索路径，相对条目按当前目录解析且排在内置路径
# 之前，cwd 假模块/假插件顶替内置的。空条目 Qt
# 自己忽略（不指 cwd），与 PATH/链接器口径不同。
_QT_CODE_PATH_VARS = (
    "QT_PLUGIN_PATH",
    "QT_QPA_PLATFORM_PLUGIN_PATH",
    "QML2_IMPORT_PATH",
    "QML_IMPORT_PATH",
)


def _sanitize_qt_code_path(env: MutableMapping[str, str], name: str) -> tuple[str, ...]:
    """剔除单个 Qt 代码路径变量的相对条目，返回被剔条目。

    未设/整串为空逐字不动；空条目（Qt 忽略）、绝对
    条目与 ``qrc:`` 资源条目逐字保留；剔完只剩空
    条目时整变量删除，不留空串。
    """
    raw = env.get(name)
    if not raw:
        return ()
    entries = raw.split(os.pathsep)
    kept = [
        entry
        for entry in entries
        if not entry or os.path.isabs(entry) or entry.startswith("qrc:")
    ]
    removed = tuple(
        entry
        for entry in entries
        if entry and not os.path.isabs(entry) and not entry.startswith("qrc:")
    )
    if not removed:
        return ()
    try:
        if any(kept):
            env[name] = os.pathsep.join(kept)
        else:
            del env[name]
    except (KeyError, TypeError):
        return ()
    return removed


def sanitize_qt_env(
    environ: MutableMapping[str, str] | None = None,
) -> tuple[str, ...]:
    """剔除越界/未知的 Qt 环境变量，返回警告清单。

    只动 ``QT_SCALE_FACTOR``、``QT_SCREEN_SCALE_FACTORS``、
    ``QT_QUICK_BACKEND``、``QT_QUICK_CONTROLS_STYLE``、
    ``QT_FONT_DPI``、``QT_FATAL_WARNINGS``、
    ``QT_FATAL_CRITICALS`` 与四个 Qt 代码加载路径
    变量（ADR-782 相对条目）这些实证咬人的变量；
    合法值、Qt 自己忽略的值与无关变量逐字不动。
    """
    env: MutableMapping[str, str] = os.environ if environ is None else environ
    if env.get("TYPETYPE_KEEP_QT_ENV") == "1":
        return ()
    warnings: list[str] = []
    raw_scale = env.get("QT_SCALE_FACTOR")
    if raw_scale is not None and _scale_factor_problem(raw_scale):
        del env["QT_SCALE_FACTOR"]
        warnings.append(
            f"警告: QT_SCALE_FACTOR={_clean(raw_scale)} 不是可用的"
            "缩放倍数（须为 0.1–10 的有限数，如 1.25 表示 125%），"
            "已忽略并按默认缩放启动；确需原样保留可设置 "
            "TYPETYPE_KEEP_QT_ENV=1。\n"
        )
    raw_screen_scale = env.get("QT_SCREEN_SCALE_FACTORS")
    if raw_screen_scale is not None and _screen_scale_problem(raw_screen_scale):
        del env["QT_SCREEN_SCALE_FACTORS"]
        warnings.append(
            f"警告: QT_SCREEN_SCALE_FACTORS={_clean(raw_screen_scale)} "
            "含有超过 10 的逐屏缩放倍数（每屏须为不超过 10 的数，"
            "如 1.25 或 HDMI-1=1.25;DP-1=1），已忽略并按默认缩放"
            "启动；确需原样保留可设置 TYPETYPE_KEEP_QT_ENV=1。\n"
        )
    raw_backend = env.get("QT_QUICK_BACKEND")
    if (
        raw_backend is not None
        and raw_backend.strip()
        and raw_backend.strip().lower() not in _KNOWN_QUICK_BACKENDS
    ):
        del env["QT_QUICK_BACKEND"]
        warnings.append(
            f"警告: QT_QUICK_BACKEND={_clean(raw_backend)} 不是 Qt 6 "
            "认识的渲染后端（rhi/software/openvg/d3d12），已忽略并按"
            "默认后端启动；确需原样保留可设置 "
            "TYPETYPE_KEEP_QT_ENV=1。\n"
        )
    raw_style = env.get("QT_QUICK_CONTROLS_STYLE")
    if raw_style and raw_style not in _KNOWN_QUICK_STYLES:
        del env["QT_QUICK_CONTROLS_STYLE"]
        warnings.append(
            f"警告: QT_QUICK_CONTROLS_STYLE={_clean(raw_style)} 不是 "
            "Qt 内置的 Quick Controls 样式（Basic/Fusion/Imagine/"
            "Material/Universal/Default，大小写敏感），已忽略并按"
            "默认样式启动；自备样式模块或确需原样保留可设置 "
            "TYPETYPE_KEEP_QT_ENV=1。\n"
        )
    for fatal_name, fatal_kind in (
        ("QT_FATAL_WARNINGS", "警告"),
        ("QT_FATAL_CRITICALS", "critical"),
    ):
        raw_fatal = env.get(fatal_name)
        if raw_fatal is not None and _fatal_problem(raw_fatal):
            del env[fatal_name]
            warnings.append(
                f"警告: {fatal_name}={_clean(raw_fatal)} 会让 Qt 的"
                f"第一条{fatal_kind}（如未知样式、插件提示等良性"
                "提示）直接 abort 整个进程，已忽略并按默认启动；"
                "确需原样保留可设置 TYPETYPE_KEEP_QT_ENV=1。\n"
            )
    raw_dpi = env.get("QT_FONT_DPI")
    if raw_dpi is not None and "_" not in raw_dpi:
        try:
            dpi = int(raw_dpi)
        except ValueError:
            dpi = None
        if dpi is not None and dpi > _MAX_FONT_DPI:
            del env["QT_FONT_DPI"]
            warnings.append(
                f"警告: QT_FONT_DPI={_clean(raw_dpi)} 超过可用的字体 "
                "DPI 上限 1000（真实显示最高约 400，过大时界面画不"
                "出来甚至内存涨满被强杀），已忽略并按默认 DPI 启动；"
                "确需原样保留可设置 TYPETYPE_KEEP_QT_ENV=1。\n"
            )
    for code_path_name in _QT_CODE_PATH_VARS:
        removed_entries = _sanitize_qt_code_path(env, code_path_name)
        if removed_entries:
            warnings.append(
                f"警告: {code_path_name} 含当前目录相对条目（"
                + "、".join(repr(_clean(entry)) for entry in removed_entries)
                + "），已剔除：当前目录里的同名 Qt 插件/QML 模块"
                "不再顶替内置模块加载，绝对条目保留；确需原样"
                "保留可设置 TYPETYPE_KEEP_QT_ENV=1。\n"
            )
    return tuple(warnings)
