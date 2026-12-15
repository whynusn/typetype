"""SSL 密钥日志环境预检单点（ADR-773）。

开发者为 Wireshark 抓包解密常在 shell profile 里全局
设置 ``SSLKEYLOGFILE``；目录被删、换机后路径失效、
指向目录或无写权限时，CPython 的
``ssl.create_default_context`` 在给 context 赋
``keylog_filename`` 时直接抛 ``FileNotFoundError`` /
``IsADirectoryError``。本应用全仓 httpx 客户端都带
``trust_env=False``（不读环境代理），但 httpx 内部建
SSL context 走 ``ssl.create_default_context``，该环境
变量不归 trust_env 管、照样被读——实测
``SSLKEYLOGFILE=/nonexistent-dir/key.log`` 时启动
播种约 30/114 文件后在 ``create_infra`` 建第一个
httpx 客户端处裸 traceback 退出 1，报错与「只是个
调试变量坏了」完全对不上。ADR-769 曾记「启动期不
复现」，本轮实测复现（客户端在 bootstrap 期即建）。

修法（main 入口、worker 分发之前，纯 stdlib）：变量
非空时以与 ssl 同口径的方式探一次可写性——
``O_WRONLY|O_CREAT|O_APPEND`` 打开即关（ssl 本来
就会建该文件并写头，探针不引入新副作用；新建文件
mode 0o600，密钥日志本就不该宽权限）。探不过就把
变量从环境里剔除、明说警告后照常启动：坏掉的调试
变量不该拖死整个应用，网络功能本身不受影响。
``O_NONBLOCK`` 防指向 FIFO 时探针挂死（无读者时
ENXIO、按坏值处理）。空串与未设置逐字不动（ssl
自行忽略空串）。显式设置
``TYPETYPE_KEEP_SSL_KEYLOG=1`` 时整段跳过（确需
保留原样调试的用户自担）。剔除发生在 worker 分发
之前，worker 与脚本子进程继承的都是净化后环境。
``bootstrap()`` 程序化调用不改宿主环境，同
ADR-756/757 口径；预检本身绝不成为新启动失败源。
"""

from __future__ import annotations

import os
from collections.abc import Callable, MutableMapping

__all__ = ["sanitize_ssl_keylog_env"]

_ESCAPE_HATCH = "TYPETYPE_KEEP_SSL_KEYLOG"
_KEYLOG_ENV = "SSLKEYLOGFILE"


def _clean(value: str) -> str:
    """回显清洗：剥控制字符、截断，防终端转义注入。"""
    cleaned = "".join(ch for ch in value if ch.isprintable())
    if len(cleaned) > 80:
        cleaned = cleaned[:80] + "…"
    return cleaned or "(空)"


def _probe_writable(path: str) -> None:
    """与 ssl 同口径探可写性：追加打开即关，失败抛 OSError。"""
    flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND
    flags |= getattr(os, "O_NONBLOCK", 0)
    fd = os.open(path, flags, 0o600)
    os.close(fd)


def sanitize_ssl_keylog_env(
    environ: MutableMapping[str, str] | None = None,
    *,
    probe_fn: Callable[[str], None] | None = None,
) -> tuple[str, ...]:
    """``SSLKEYLOGFILE`` 指向不可写路径时剔除并返回警告。

    未设置、空串、探得过或逃生开关在时返回空元组且
    环境逐字不动；探不过时剔除该变量并返回一条明说
    路径、原因与出路的警告。
    """
    env = os.environ if environ is None else environ
    if env.get(_ESCAPE_HATCH) == "1":
        return ()
    path = env.get(_KEYLOG_ENV)
    if not path:
        return ()
    probe = _probe_writable if probe_fn is None else probe_fn
    try:
        probe(path)
    except OSError as exc:
        del env[_KEYLOG_ENV]
        reason = exc.strerror or str(exc)
        return (
            f"警告: SSLKEYLOGFILE 指向不可写路径"
            f"（{_clean(path)}：{reason}），已忽略该变量"
            "继续启动；如需 TLS 密钥日志请改指可写文件，"
            f"或设置 {_ESCAPE_HATCH}=1 保留原样。\n",
        )
    except Exception:  # noqa: BLE001 - 预检绝不成为新启动失败源
        return ()
    return ()
