"""命令行参数预检单点（ADR-753）。

此前 main 不解析任何参数：``--help`` / ``--version`` /
拼错的开关 / 文件路径一律被 QApplication 当未知参数
吞掉，照常播种 114 个文件、拉起 GUI 进事件循环——
终端里查版本的人等到的是一个窗口，脚本里拼错参数
的调用方等到的是一个永不退出的进程，且退出码永远
是「成功启动」，自动化无从察觉。

口径（Qt 导入与任何文件 IO 之前判定）：

- ``-h`` / ``--help``：用法打 stdout，退出 0。
- ``-V`` / ``-v`` / ``--version``：``typetype <版本>``
  打 stdout，退出 0。版本由调用方传入（main 传
  ``APP_VERSION``），本模块不依赖版本源、纯 stdlib。
- Qt 自有开关原样放行给 QApplication（单/双横线、
  ``=`` 形、带值开关消费下一参数）：平台/样式/会话
  等既有启动方式逐字不变，ui_probe 的
  ``-platform offscreen`` 同路。
- 其余未知开关与位置参数：错误 + 用法打 stderr，
  退出 2（argparse 约定），不播种、不拉 GUI。
  打开文本文件走应用内入口，命令行不收文件参数，
  明说拒绝好过静默忽略让用户以为已打开。
- 错误回显的参数先清洗：控制字符（含 ESC 终端
  转义）剥掉、截断 80 字，参数不能借错误信息
  往终端注入转义序列。
- ``-qwindowgeometry`` 巨值窗口剔除（ADR-764）：
  Qt 自有开关此前原样透传，实测
  ``100000x100000`` QPainter 全线失效警告洪泛
  （9 秒约 1.5MB stderr）、``20000x20000`` 与
  ``1000000x10`` 拉起后 SIGTERM 退不掉只能
  SIGKILL（退出 flush 全丢）、``16384x16384``
  退出拖慢数秒；``15360x8640``（4 台 8K 拼接
  跨度）、``16384x8192``、``32768x4096``、
  ``30000x1000`` 均正常。单边 >32768 或面积
  >16384×8192 的一对开关整对剔除并明说警告、
  按默认窗口尺寸继续启动；合法几何、Qt 自己
  忽略的形态（``=`` 形、大写 ``X``、负尺寸、
  只有偏移、解析不了）逐字不动。显式设置
  ``TYPETYPE_KEEP_QT_ARGS=1`` 时整段跳过；
  ``bootstrap()`` 程序化调用不改宿主 argv。
"""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass

__all__ = [
    "CliDecision",
    "evaluate_cli_args",
    "sanitize_qt_args",
    "usage_text",
]

_HELP_FLAGS = frozenset({"-h", "--help"})
_VERSION_FLAGS = frozenset({"-V", "-v", "--version"})

# Qt 自有带值开关（QGuiApplication / QApplication 文档
# 口径，单横线形；双横线与 = 形同认）。消费下一参数。
_QT_VALUE_OPTIONS = frozenset(
    {
        "platform",
        "platformpluginpath",
        "platformtheme",
        "plugin",
        "qwindowgeometry",
        "qwindowicon",
        "qwindowtitle",
        "style",
        "stylesheet",
        "session",
        "display",
        "geometry",
        "font",
        "fn",
        "background",
        "bg",
        "foreground",
        "fg",
        "button",
        "btn",
        "name",
        "title",
        "visual",
        "ncols",
        "im",
        "inputstyle",
        "qmljsdebugger",
    }
)
# Qt 自有无值开关。
_QT_FLAG_OPTIONS = frozenset({"reverse", "cmap", "sync", "nograb", "dograb"})

_MAX_ECHO = 80

# -qwindowgeometry 窗口尺寸上限（ADR-764）：单边
# 32768 覆盖多屏拼接跨度（实测 32768x4096 正常、
# 1000000x10 抗 SIGTERM）；面积 16384x8192 约
# 1.34 亿像素（实测同尺寸与 15360x8640 正常，
# 16384x16384 退出拖慢、20000x20000 抗 SIGTERM、
# 50000x50000 以上 QPainter 失效洪泛）。
_MAX_WINDOW_DIMENSION = 32768
_MAX_WINDOW_AREA = 16384 * 8192

# Qt 认的几何形：WxH 或 WxH±X±Y（小写 x；= 形与
# 大写 X 实测 Qt 忽略，不判定）。
_GEOMETRY_RE = re.compile(r"([0-9]+)x([0-9]+)(?:[+-][0-9]+[+-][0-9]+)?")


@dataclass(frozen=True)
class CliDecision:
    """参数判定：exit_code 为 None 表示照常启动 GUI。"""

    exit_code: int | None
    stdout: str = ""
    stderr: str = ""


def usage_text(version: str) -> str:
    """用法文本（help 与错误共用，单一事实源）。"""
    return (
        f"typetype {version} — 中文跟打练习\n"
        "用法: typetype [选项]\n"
        "  -h, --help       显示本用法并退出\n"
        "  -V, --version    显示版本并退出\n"
        "Qt 平台/样式等开关（如 -platform offscreen）原样透传。\n"
        "打开文本文件请在应用内操作，命令行不收文件参数。\n"
    )


def _echo(arg: str) -> str:
    """错误回显清洗：剥控制字符、截断，防终端转义注入。"""
    cleaned = "".join(ch for ch in arg if ch.isprintable())
    if len(cleaned) > _MAX_ECHO:
        cleaned = cleaned[:_MAX_ECHO] + "…"
    return cleaned or "(不可打印参数)"


def _error(version: str, message: str) -> CliDecision:
    return CliDecision(exit_code=2, stderr=f"错误: {message}\n" + usage_text(version))


def evaluate_cli_args(args: list[str], version: str) -> CliDecision:
    """判定 argv[1:]：放行 GUI，或给出退出码与输出。"""
    index = 0
    while index < len(args):
        arg = args[index]
        if arg in _HELP_FLAGS:
            return CliDecision(exit_code=0, stdout=usage_text(version))
        if arg in _VERSION_FLAGS:
            return CliDecision(exit_code=0, stdout=f"typetype {version}\n")
        if arg == "--":
            index += 1
            if index < len(args):
                return _error(version, f"不支持的位置参数: {_echo(args[index])}")
            break
        if arg.startswith("-") and arg != "-":
            name, eq, _value = arg.lstrip("-").partition("=")
            if name in _QT_FLAG_OPTIONS and not eq:
                index += 1
                continue
            if name in _QT_VALUE_OPTIONS:
                if eq:
                    index += 1
                    continue
                if index + 1 >= len(args):
                    return _error(version, f"选项 {_echo(arg)} 缺少参数值")
                index += 2
                continue
            return _error(version, f"未知选项: {_echo(arg)}")
        return _error(version, f"不支持的位置参数: {_echo(arg)}")
    return CliDecision(exit_code=None)


def _oversized_geometry(value: str) -> bool:
    """几何值是否超限：Qt 忽略的形态（解析不了）放行。"""
    match = _GEOMETRY_RE.fullmatch(value)
    if match is None:
        return False
    width = int(match.group(1))
    height = int(match.group(2))
    return (
        width > _MAX_WINDOW_DIMENSION
        or height > _MAX_WINDOW_DIMENSION
        or width * height > _MAX_WINDOW_AREA
    )


def sanitize_qt_args(
    args: list[str],
    environ: Mapping[str, str] | None = None,
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """剔除超限的 -qwindowgeometry，返回（参数, 警告）。

    只动实证咬人的巨值窗口几何（ADR-764）；其余参数
    （含其他 Qt 开关与其值）逐字不动、顺序不变。
    多次出现时 Qt 取最后一次，超限的每一对都剔除，
    合法的前一次自然生效。
    """
    env: Mapping[str, str] = os.environ if environ is None else environ
    if env.get("TYPETYPE_KEEP_QT_ARGS") == "1":
        return tuple(args), ()
    cleaned: list[str] = []
    warnings: list[str] = []
    index = 0
    while index < len(args):
        arg = args[index]
        if arg == "--":
            cleaned.extend(args[index:])
            break
        if arg.startswith("-") and arg != "-":
            name, eq, _value = arg.lstrip("-").partition("=")
            if name in _QT_VALUE_OPTIONS and not eq and index + 1 < len(args):
                value = args[index + 1]
                if name == "qwindowgeometry" and _oversized_geometry(value):
                    warnings.append(
                        f"警告: -qwindowgeometry {_echo(value)} 的窗口尺寸"
                        "过大（单边须不超过 32768、面积须不超过 "
                        "16384x8192，过大时界面画不出来甚至退出信号"
                        "无反应），已忽略并按默认窗口尺寸启动；"
                        "确需原样保留可设置 TYPETYPE_KEEP_QT_ARGS=1。\n"
                    )
                else:
                    cleaned.extend((arg, value))
                index += 2
                continue
        cleaned.append(arg)
        index += 1
    return tuple(cleaned), tuple(warnings)
