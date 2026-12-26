"""文件系统编码守卫（ADR-746）：非 UTF-8 locale 下入口自重启。

产品的文件面全是中文名：内置种子文本、用户文章/字提/练单器
文件名、上传落盘名。CPython 的文件系统编码在解释器启动时
按 locale 定死、运行期改不了（没有 setfilesystemencoding）：
Linux 上 ``LC_ALL=C`` 本会被 PEP 538 强制转换成 C.UTF-8，
但用户或发行版显式设 ``PYTHONUTF8=0`` 即关掉这层保护，
文件系统编码落回 ASCII——此后任何用 str 路径新建/打开
中文名文件都抛 UnicodeEncodeError。实测（ADR-746）该环境
下全量 44 红 3 error，且真实客户端首启播种即崩在
ensure_user_texts_seeded，是最不该崩的位置。

Windows（PEP 529）与 macOS 的文件系统编码恒为 UTF-8，
不受影响；本守卫在那些平台恒为 no-op。

修法：入口（main.py / ui_probe.app_run / tests conftest）
在做任何文件 IO 之前调用 ``ensure_utf8_filesystem``——
编码已是 UTF-8 直接返回；否则带 ``PYTHONUTF8=1`` 与防环
标记 ``TYPETYPE_UTF8_REEXEC=1`` 用 os.execvpe 原地重启
自身（同进程镜像替换，argv/cwd/打开的 fd 不变）。标记
已在环境里说明重启过仍非 UTF-8（如打包形态忽略
PYTHONUTF8），不再重试、按现状继续，守卫本身绝不成为
新的启动失败源：exec 抛 OSError 同样降级放行。

本模块只依赖标准库，任何层与入口脚本可导入；worker 子
进程由已守卫的父进程拉起时继承 PYTHONUTF8=1，天然
UTF-8。开发形态直跑的 worker 脚本不经本守卫：regex
通道两端 ensure_ascii、script-runner stdio 已强制
UTF-8（ADR-746 门禁锁死）。
"""

from __future__ import annotations

import os
import sys
from collections.abc import Callable, Mapping, Sequence

REEXEC_MARKER = "TYPETYPE_UTF8_REEXEC"

_UTF8_NAMES = frozenset({"utf-8", "utf8", "utf_8"})


def _is_utf8(encoding: str) -> bool:
    return encoding.strip().lower() in _UTF8_NAMES


def filesystem_is_utf8(encoding: str | None = None) -> bool:
    """当前（或给定）文件系统编码是否为 UTF-8。"""
    return _is_utf8(sys.getfilesystemencoding() if encoding is None else encoding)


def ensure_utf8_filesystem(
    argv: Sequence[str] | None = None,
    *,
    reexec_argv: Sequence[str] | None = None,
    environ: Mapping[str, str] | None = None,
    executable: str | None = None,
    fs_encoding: str | None = None,
    exec_fn: Callable[[str, list[str], dict[str, str]], None] | None = None,
) -> bool:
    """文件系统编码非 UTF-8 时带 PYTHONUTF8=1 重启自身。

    返回 True 表示已发起 exec（成功时不返回，注入的假
    exec_fn 返回后亦报 True）；编码已是 UTF-8、防环标记
    已在、或 exec 失败降级时返回 False，调用方照常继续。

    ``reexec_argv`` 给 ``python -m pkg.mod`` 形态的入口
    显式重构命令（argv[0] 是模块文件路径、直跑会丢包
    上下文）；缺省按 argv 推导：argv[0] 与解释器同一
    文件（打包二进制）时原样重跑，否则
    ``[executable, *argv]``（``python main.py`` 形态）。
    """
    encoding = fs_encoding if fs_encoding is not None else sys.getfilesystemencoding()
    if _is_utf8(encoding):
        return False
    env = dict(os.environ if environ is None else environ)
    if env.get(REEXEC_MARKER) == "1":
        return False
    exe = executable if executable is not None else sys.executable
    if not exe:
        return False
    if reexec_argv is not None:
        command = list(reexec_argv)
    else:
        args = list(sys.argv if argv is None else argv)
        if args and args[0] in ("-c", "-m", "-"):
            # -c/-m/ stdin 形态的原始命令不在 argv 里，重构
            # 不出来；这类调用方须传 reexec_argv，否则放行。
            return False
        if args and os.path.abspath(args[0]) == os.path.abspath(exe):
            command = args
        else:
            command = [exe, *args]
    if not command:
        return False
    env["PYTHONUTF8"] = "1"
    env[REEXEC_MARKER] = "1"
    run = exec_fn if exec_fn is not None else os.execvpe
    try:
        run(command[0], command, env)
    except OSError:
        return False
    return True
