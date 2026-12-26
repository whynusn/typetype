"""SSL 环境预检单点（ADR-773/774）。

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

ADR-774 同单点扩 ``sanitize_ssl_cert_env``：
``SSL_CERT_FILE``/``SSL_CERT_DIR`` 把默认信任库
压到零张 CA 时剔除恢复系统默认，判定细节见该
函数 docstring。
"""

from __future__ import annotations

import os
import re
import ssl
import stat
from collections.abc import Callable, MutableMapping
from typing import Protocol

__all__ = ["sanitize_ssl_cert_env", "sanitize_ssl_keylog_env"]

_ESCAPE_HATCH = "TYPETYPE_KEEP_SSL_KEYLOG"
_KEYLOG_ENV = "SSLKEYLOGFILE"
_CERT_ESCAPE_HATCH = "TYPETYPE_KEEP_SSL_CERT"
_CERT_FILE_ENV = "SSL_CERT_FILE"
_CERT_DIR_ENV = "SSL_CERT_DIR"
_PEM_MARKER = b"-----BEGIN CERTIFICATE-----"
# OpenSSL 哈希目录条目名：8 位十六进制 subject hash + .N
_HASHED_ENTRY = re.compile(r"^[0-9a-fA-F]{8}\.[0-9]+$")
_MAX_CERT_FILE_SCAN = 16 * 1024 * 1024
_MAX_CAPATH_SCAN = 4096


class _VerifyPaths(Protocol):
    cafile: str | None
    capath: str | None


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


def _cafile_usable(cafile: str | None) -> bool:
    """cafile 是否真能供出证书：普通文件且含 PEM 证书块。

    OpenSSL 对不存在/无证书块的 cafile 静默加载 0 张
    证书不报错；FIFO/设备以 O_NONBLOCK+fstat 拒绝，
    探针不挂死（同 ADR-747 口径）。
    """
    if not cafile:
        return False
    flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0)
    try:
        fd = os.open(cafile, flags)
    except OSError:
        return False
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return False
        remaining = _MAX_CERT_FILE_SCAN
        tail = b""
        while remaining > 0:
            chunk = os.read(fd, min(65536, remaining))
            if not chunk:
                break
            remaining -= len(chunk)
            if _PEM_MARKER in tail + chunk:
                return True
            tail = chunk[-(len(_PEM_MARKER) - 1) :]
        return False
    except OSError:
        return False
    finally:
        os.close(fd)


def _capath_usable(capath: str | None) -> bool:
    """capath 是否真能按需供出证书：目录含哈希条目。

    OpenSSL 哈希目录是惰性查找（cert_store_stats
    恒为 0 也能验证），但指向空目录/未 rehash 的
    .pem 堆放目录时查找永远落空，等于零信任。
    """
    if not capath:
        return False
    try:
        with os.scandir(capath) as entries:
            for index, entry in enumerate(entries):
                if index >= _MAX_CAPATH_SCAN:
                    break
                if _HASHED_ENTRY.match(entry.name):
                    return True
    except OSError:
        return False
    return False


def sanitize_ssl_cert_env(
    environ: MutableMapping[str, str] | None = None,
    *,
    verify_paths: _VerifyPaths | None = None,
) -> tuple[str, ...]:
    """SSL_CERT_FILE/DIR 把默认信任库压到零时剔除并警告。

    ADR-774：全局设了失效的 ``SSL_CERT_FILE``（目录
    被删/换机/指向无证书文件）且 ``SSL_CERT_DIR``
    同样失效或平台无默认哈希目录时，
    ``ssl.create_default_context`` 静默得到零张 CA
    证书——urllib 路径（OTT 注册表/hub 抓取）一切
    HTTPS 验证必败，而 httpx 走 certifi 照常工作，
    故障面自相矛盾、无从下手。判定以
    ``ssl.get_default_verify_paths`` 的解析结果为
    准：cafile 供不出证书且 capath 无哈希条目、且
    两个变量至少一个在场（系统本无默认 CA 时不
    动手，如 Windows 证书存储口径）才剔除两者恢复
    系统默认并明说。任一来源可用（含 capath 惰性
    查找）逐字不动；逃生开关
    ``TYPETYPE_KEEP_SSL_CERT=1`` 整段跳过。
    """
    env = os.environ if environ is None else environ
    if env.get(_CERT_ESCAPE_HATCH) == "1":
        return ()
    if _CERT_FILE_ENV not in env and _CERT_DIR_ENV not in env:
        return ()
    try:
        paths = ssl.get_default_verify_paths() if verify_paths is None else verify_paths
        if _cafile_usable(paths.cafile) or _capath_usable(paths.capath):
            return ()
    except Exception:  # noqa: BLE001 - 预检绝不成为新启动失败源
        return ()
    shown = "、".join(
        f"{name}={_clean(env[name])}"
        for name in (_CERT_FILE_ENV, _CERT_DIR_ENV)
        if name in env
    )
    env.pop(_CERT_FILE_ENV, None)
    env.pop(_CERT_DIR_ENV, None)
    return (
        f"警告: {shown} 指向无可用 CA 证书的位置，"
        "默认 TLS 信任库为空、HTTPS 验证将全部失败；"
        "已忽略这两个变量恢复系统默认 CA 继续启动；"
        "如需自备 CA 请改指含证书的 PEM 文件或已 "
        f"rehash 的目录，或设置 {_CERT_ESCAPE_HATCH}=1 保留原样。\n",
    )
