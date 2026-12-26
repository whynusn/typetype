"""显示环境预检单点（ADR-754）。

此前无显示环境（SSH 无转发、tty、DISPLAY 失效、
Wayland socket 已消失）启动时，main 先播种一批
文件，再由 QApplication 在平台插件初始化失败时
直接 abort：退出码 134（SIGABRT，可能带 core
dump），报错还是误导性的「重装应用可能修复」。
用户无从知道真正原因是没有可用显示，脚本也只
看到一个崩溃。

口径（Qt 导入与任何播种之前判定，纯 stdlib）：

- 只在 Linux 判定；Windows/macOS 原生窗口系统
  不靠环境变量寻址，原样放行。
- 有效平台规格：``-platform`` 参数优先于
  ``QT_QPA_PLATFORM``，都缺省时按 Qt 默认
  （wayland/xcb 互为回退，任一可用即放行）。
  规格支持 ``;`` 回退列表与 ``name:options`` 形；
  列表中任一平台可用即放行。
- xcb 可用性：``-display`` 参数或 ``DISPLAY``
  非空；本地形（``:N`` / ``unix/:N``）再探
  ``/tmp/.X11-unix/XN`` socket（文件系统形与
  Linux 抽象形都试）连得上才算可用，远程形
  （``host:N``）无法本地核实、放行给 Qt。
- wayland 系可用性：``WAYLAND_DISPLAY``
  （缺省 ``wayland-0``）解析出的 socket 连得上；
  相对名靠 ``XDG_RUNTIME_DIR`` 定位，缺失即
  不可用；绝对路径直接探。
- offscreen/minimal/linuxfb/eglfs/vnc 等不依赖
  显示服务器的平台、以及未知平台名（可能是
  自定义插件）一律放行——本预检只拦「确定
  起不来」的形态，不替 Qt 做插件清单判定。
- socket 探活只连不发数据、立即关闭；连接被
  拒/不存在判不可用，其余错误（权限等）放行
  给 Qt 自己报错，不误拦真机。
- 判定不可用时给出中文说明与出路（桌面会话
  里运行、SSH 转发、或 ``-platform offscreen``
  无窗口运行），main 打 stderr 退出 1，
  bootstrap 程序化调用抛 RuntimeError，
  都不再播种、不再 abort。
"""

from __future__ import annotations

import os
import socket
import sys
from collections.abc import Callable, Mapping

from .cli_args import _QT_VALUE_OPTIONS

__all__ = ["evaluate_display"]

# 不依赖显示服务器的已知平台：直接放行。
_HEADLESS_PLATFORMS = frozenset(
    {"offscreen", "minimal", "minimalegl", "linuxfb", "eglfs", "vnc", "vkkhrdisplay"}
)
_WAYLAND_PLATFORMS = frozenset({"wayland", "wayland-egl", "wayland-brcm"})

# socket 探活：True 连得上，False 确定不存在/被拒，
# None 无法判定（权限等）——放行给 Qt。
SocketProbe = Callable[[str], "bool | None"]


def _probe_socket(path: str) -> bool | None:
    """试连 Unix socket（X11 另试 Linux 抽象形）。"""
    candidates = [path]
    if path.startswith("/tmp/.X11-unix/"):
        candidates.append("\0" + path)
    saw_definite_failure = False
    for candidate in candidates:
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            sock.settimeout(0.5)
            sock.connect(candidate)
            return True
        except (FileNotFoundError, ConnectionRefusedError):
            saw_definite_failure = True
        except OSError:
            return None
        finally:
            sock.close()
    return False if saw_definite_failure else None


def _clean(value: str) -> str:
    """回显清洗：剥控制字符、截断，防终端转义注入。"""
    cleaned = "".join(ch for ch in value if ch.isprintable())
    if len(cleaned) > 80:
        cleaned = cleaned[:80] + "…"
    return cleaned or "(空)"


def _parse_options(args: list[str]) -> dict[str, str]:
    """取 -platform / -display 的有效值（后出现者胜）。

    其余 Qt 带值开关的值跳过，避免把值误认成开关；
    单/双横线与 ``=`` 形同认（与 cli_args 同口径）。
    """
    found: dict[str, str] = {}
    index = 0
    while index < len(args):
        arg = args[index]
        if arg.startswith("-") and arg != "-":
            name, eq, value = arg.lstrip("-").partition("=")
            if name in _QT_VALUE_OPTIONS:
                if not eq:
                    value = args[index + 1] if index + 1 < len(args) else ""
                    index += 1
                if name in ("platform", "display"):
                    found[name] = value
        index += 1
    return found


def _xcb_problem(display: str, probe: SocketProbe) -> str | None:
    """xcb 不可用原因；None 表示可用/无法判定放行。"""
    if not display:
        return "DISPLAY 未设置（也没有 -display 参数）"
    host, sep, rest = display.partition(":")
    if not sep:
        return None  # 形状异常交给 Qt 自己报错
    number = rest.split(".", 1)[0]
    if host in ("", "unix") and number.isdigit():
        path = f"/tmp/.X11-unix/X{number}"
        if probe(path) is False:
            return f"DISPLAY={_clean(display)} 指向的 X 服务器 socket 不存在"
    return None


def _wayland_problem(environ: Mapping[str, str], probe: SocketProbe) -> str | None:
    """wayland 不可用原因；None 表示可用/无法判定放行。"""
    name = environ.get("WAYLAND_DISPLAY") or "wayland-0"
    if os.path.isabs(name):
        path = name
    else:
        runtime_dir = environ.get("XDG_RUNTIME_DIR") or ""
        if not runtime_dir:
            return "XDG_RUNTIME_DIR 未设置，找不到 Wayland socket"
        # Wayland socket 是 Linux 路径，恒用 / 拼接
        path = f"{runtime_dir}/{name}"
    if probe(path) is False:
        return f"Wayland socket {_clean(path)} 不存在"
    return None


def evaluate_display(
    args: list[str],
    environ: Mapping[str, str] | None = None,
    platform_name: str | None = None,
    probe: SocketProbe | None = None,
) -> str | None:
    """判定显示环境：None 放行，否则返回中文问题说明。

    ``args`` 为不含程序名的参数列表（main 传
    ``sys.argv[1:]``，bootstrap 剥掉 argv[0] 后传）。
    """
    if platform_name is None:
        platform_name = sys.platform
    if not platform_name.startswith("linux"):
        return None
    if environ is None:
        environ = os.environ
    if probe is None:
        probe = _probe_socket

    options = _parse_options(args)
    spec = options.get("platform")
    if spec is None:
        spec = environ.get("QT_QPA_PLATFORM") or ""
    names = [
        entry.split(":", 1)[0].strip().lower()
        for entry in spec.split(";")
        if entry.strip()
    ]
    if not names:
        # Qt 默认：wayland 与 xcb 互为回退，任一可用即放行。
        names = ["wayland", "xcb"]

    display = options.get("display")
    if display is None:
        display = environ.get("DISPLAY") or ""

    problems: list[str] = []
    for name in names:
        if name in _HEADLESS_PLATFORMS:
            return None
        if name == "xcb":
            problem = _xcb_problem(display, probe)
        elif name in _WAYLAND_PLATFORMS:
            problem = _wayland_problem(environ, probe)
        else:
            return None  # 未知平台名可能是自定义插件，放行
        if problem is None:
            return None
        problems.append(problem)

    detail = "；".join(dict.fromkeys(problems))
    return (
        f"没有可用的显示环境，typetype 无法打开窗口（{detail}）。\n"
        "请在桌面会话中运行；经 SSH 时启用 X 转发（ssh -X）"
        "或设置正确的 DISPLAY / WAYLAND_DISPLAY；"
        "只需无窗口运行时可用 -platform offscreen。"
    )
