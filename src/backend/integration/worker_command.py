"""子进程 worker 启动命令单点（ADR-652 打包面收口）。

开发环境里 ``sys.executable`` 是 Python 解释器，worker 以脚本文件
路径启动；Nuitka standalone 打包后 ``sys.executable`` 是应用二进制
本身、worker .py 已编译进二进制不再以文件存在，照旧拼
``[sys.executable, worker.py]`` 会拉起第二个 GUI 实例（正则提取
1s 超时恒失败、L3 脚本恒失败、seccomp 探测恒假）。打包形态改走
``--typetype-worker=<kind>`` 标志，由 main.py 在导入 Qt 之前分发
到对应 worker 入口。

ott_script_runner 作为独立脚本运行、不 import 包内模块，其 seccomp
探测命令在 runner 内自带一份同口径构造（改标志名须两处同步）。
"""

from __future__ import annotations

import sys
from pathlib import Path

WORKER_FLAG_PREFIX = "--typetype-worker="

# worker kind → 开发环境脚本文件名（同目录）
_WORKER_SCRIPTS = {
    "regex": "regex_worker.py",
    "script-runner": "ott_script_runner.py",
}


def is_compiled() -> bool:
    """是否运行在打包二进制中（Nuitka 注入 __compiled__，冻结类同理）。"""
    return "__compiled__" in globals() or bool(getattr(sys, "frozen", False))


def worker_command(kind: str, *args: str) -> list[str]:
    """构造 worker 子进程命令：打包形态走标志分发，开发形态走脚本路径。"""
    if is_compiled():
        return [sys.executable, f"{WORKER_FLAG_PREFIX}{kind}", *args]
    script = Path(__file__).with_name(_WORKER_SCRIPTS[kind])
    return [sys.executable, str(script), *args]
