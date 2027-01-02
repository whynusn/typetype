"""Python 交互模式预检单点（ADR-768）。

继承的 ``PYTHONINSPECT``（开发者的 shell profile 全局
设置）或 ``-i`` 开关让解释器在脚本结束时进入交互
REPL：``sys.exit`` 不再退出，而是抛 ``SystemExit``
traceback 后停在 ``>>>`` 提示符。实测（ADR-768）：
``--help``/``--version`` 打印后 traceback、退出码
0 变 1，stdin 是终端时无限挂在 REPL；未知开关退出码
2 变 1；worker 分发（``--typetype-worker=``）同样
traceback 退出 1，父进程把正常完成的 worker 判失败；
GUI 本体走 ``os._exit`` 不受影响，但启动期任何
``sys.exit`` 判定（CLI/内存/显示/单实例）与未捕获
异常都会挂住进程、占着单实例锁，用户关掉窗口也
退不干净。取值语义：空串与 ``0`` 不开启，
``false``/``yes`` 等任意其他非空值都开启（以
``sys.flags.inspect`` 为准，不自己解析）。

修法（main 入口、worker 分发与 CLI 判定之前，纯
stdlib）：``sys.flags.inspect`` 开启时剔除环境里的
``PYTHONINSPECT``、带防环标记自动重启自身一次
（重构命令不带 ``-i``，两种来源一并收掉），明说
警告后照常启动；重启后的环境不再含该变量，worker
子进程天然干净。显式设置
``TYPETYPE_KEEP_PYTHON_INSPECT=1`` 时整段跳过（确需
交互调试的用户自担）。已重启过仍开启、启动形态
无法重构（``-c``/``-m``/stdin）或 exec 失败时明说
降级、按现状继续，并同样剔除环境变量护住子进程；
预检本身绝不成为新的启动失败源。正常环境（未开启）
逐字不动、零警告。``bootstrap()`` 程序化调用不改
宿主进程，同 ADR-756/757 口径。
"""

from __future__ import annotations

import os
import sys
from collections.abc import Callable, MutableMapping, Sequence

__all__ = ["sanitize_python_inspect"]

_ESCAPE_HATCH = "TYPETYPE_KEEP_PYTHON_INSPECT"
_REEXEC_MARKER = "TYPETYPE_PYTHON_INSPECT_REEXEC"


def _write_warnings(warnings: tuple[str, ...]) -> None:
    """把警告写到 stderr；流缺失/破裂时静默（退出码不由读者决定）。"""
    stream = sys.stderr
    if stream is None:
        return
    for warning in warnings:
        try:
            stream.write(warning)
        except Exception:  # noqa: BLE001 - 同 safe_write 口径
            return
    try:
        stream.flush()
    except Exception:  # noqa: BLE001
        pass


def sanitize_python_inspect(
    environ: MutableMapping[str, str] | None = None,
    *,
    inspect_flag: bool | None = None,
    argv: Sequence[str] | None = None,
    executable: str | None = None,
    exec_fn: Callable[[str, list[str], dict[str, str]], None] | None = None,
) -> tuple[str, ...]:
    """交互模式开启时剔除 ``PYTHONINSPECT`` 并自动重启一次。

    返回警告清单（真 exec 成功时不返回，警告已先写
    stderr；注入 ``exec_fn`` 时只返回清单供门禁断言）。
    未开启或逃生开关在时返回空元组且环境逐字不动。
    """
    enabled = bool(sys.flags.inspect) if inspect_flag is None else inspect_flag
    if not enabled:
        return ()
    env = os.environ if environ is None else environ
    if env.get(_ESCAPE_HATCH) == "1":
        return ()
    # 无论重启成败都剔除：子进程（worker）不再继承，
    # 本进程的 sys.flags 改不了，只能靠重启收掉。
    env.pop("PYTHONINSPECT", None)
    if env.get(_REEXEC_MARKER) == "1":
        return (
            "警告: Python 交互模式（PYTHONINSPECT/-i）重启过仍在，"
            "本次按现状继续，退出时可能停在交互提示符；"
            "请从环境中移除 PYTHONINSPECT 后重新启动。\n",
        )
    args = list(sys.argv if argv is None else argv)
    exe = sys.executable if executable is None else executable
    if not exe or not args or args[0] in ("-c", "-m", "-"):
        return (
            "警告: Python 交互模式（PYTHONINSPECT/-i）已开启，"
            "且当前启动形态无法自动重启，本次按现状继续，"
            "退出时可能停在交互提示符；"
            "请从环境中移除 PYTHONINSPECT 后重新启动。\n",
        )
    if os.path.abspath(args[0]) == os.path.abspath(exe):
        command = args  # 打包形态：argv[0] 即二进制本身
    else:
        command = [exe, *args]
    exec_env = dict(env)
    exec_env[_REEXEC_MARKER] = "1"
    warnings = (
        "警告: Python 交互模式（PYTHONINSPECT/-i）已开启，"
        "退出时进程会停在交互提示符而不是退出；"
        "已剔除该设置并自动重启一次。\n",
    )
    # 真 exec 成功即替换进程镜像，警告必须先落盘；
    # 注入 exec_fn（门禁）时不写 stderr，只返回清单。
    if exec_fn is None:
        _write_warnings(warnings)
    run = exec_fn if exec_fn is not None else os.execvpe
    try:
        run(command[0], command, exec_env)
    except OSError:
        failure = (
            "警告: 自动重启失败，本次按现状继续，"
            "退出时可能停在交互提示符；"
            "请从环境中移除 PYTHONINSPECT 后重新启动。\n"
        )
        if exec_fn is None:
            return (failure,)  # 前面的警告已写过，不重复
        return (*warnings, failure)
    return warnings
