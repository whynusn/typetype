"""单实例请求信箱单点（ADR-855）。

ADR-854 让命令行/文件管理器带文本文件启动进导入预览，
但 ADR-755 单实例守卫下，已有实例运行时第二次启动只能
明说退出 1——文件管理器里双击文本文件、终端
``typetype ~/text.txt``，只要窗口开着就打不开，还得
切回窗口拖一遍。本模块是两个进程之间的文件信箱：

- 第二个进程（锁被他人持有）在配置目录
  ``instance-inbox/`` 原子落一份请求 JSON（要打开的
  文本文件，或无文件 = 请窗口来到前台），说明后退出 0，
  不播种、不拉第二个 GUI。
- 运行中实例（真持锁者）由 bootstrap 的 QTimer 轮询
  drain：逐份校验后按拖放同路进导入预览并把窗口带到
  前台；消费即删，坏/过期/超限请求删掉不执行。

为什么不用 QLocalServer/socket：第二进程在 Qt 导入前
判定（ADR-753/755），为转发拉起 Qt 与事件循环得不偿失，
且 Windows 命名管道与 Unix socket 的残留清理口径不一；
文件信箱纯 stdlib、三平台同口径、天然可测。代价是
轮询延迟（500ms 级，用户无感）与「投递成功 ≠ 已
处理」的弱确认——请求带时间戳，超过新鲜窗口未被消费
即作废，不会在下次启动时突然打开一个早忘了的文件。

安全口径：信箱在配置目录内（目录 0o700、文件 0o600，
同 ADR-748 私有数据面）；drain 只认普通文件（符号
链接/特殊文件删掉不读）、大小封顶、JSON 形状与版本
严格校验、open_file 只认字符串或 None 且长度封顶。
最终打开仍走桥接 request_open_text_file 再认扩展名、
进导入预览由用户确认——信箱里塞什么都不会直接载入
跟打或执行。相对路径在投递方按其 cwd 绝对化（主
实例 cwd 与投递方无关）；file:// 地址原样传递。
"""

from __future__ import annotations

import json
import os
import secrets
import stat
import time
from pathlib import Path

from .file_read import read_bytes_limited
from .safe_json import bounded_json_loads

__all__ = [
    "INBOX_DIR_NAME",
    "drain_instance_requests",
    "post_instance_request",
]

INBOX_DIR_NAME = "instance-inbox"

# v2（ADR-856）：open_files 列表（多文件队列）；
# drain 仍认 v1 的 open_file 单文件（升级期间旧
# 第二进程投递不丢）。
_REQUEST_VERSION = 2
# ADR-859/860/864：上限随命令行口径放宽——文本 20+字体
# 100+快照 20+文件夹 20+仓库链接 20；形状不变仍是 v2 open_files，
# 旧实例 drain 认的上限小，升级期超 20 的转发会被
# 旧实例丢弃（同版本内无此问题）。
_MAX_OPEN_FILES = 180
# 请求文件大小上限：路径再长也远小于此，超限即毒化/误投。
_MAX_REQUEST_BYTES = 64 * 1024
# open_file 长度上限（字符）：主流文件系统路径上限
# 4096 字节级，留足余量；超限不投递/不执行。
_MAX_OPEN_FILE_CHARS = 8192
# 新鲜窗口：主实例启动慢（播种+QML 加载）时投递的请求
# 要等它轮询到；超过 120 秒还没被消费，多半是主实例
# 已退出或卡死，作废不留到下次启动突然打开。
_FRESH_WINDOW_SECONDS = 120.0
# 时钟回拨容忍：posted_at 略在未来仍认，远未来作废。
_FUTURE_TOLERANCE_SECONDS = 60.0


def _inbox_dir(config_dir: Path) -> Path:
    return config_dir / INBOX_DIR_NAME


def post_instance_request(
    config_dir: Path | None,
    open_file: str | list[str] | tuple[str, ...] | None,
    now: float | None = None,
) -> bool:
    """把请求投进运行中实例的信箱；成功返回 True。

    任何 IO 失败返回 False，调用方回落旧口径（明说
    已在运行、退出 1），转发失败不装成功。open_file
    为 None/空表示只请窗口来到前台；单个字符串或
    至多 180 个的列表（ADR-856 队列、ADR-859 扩类、
    ADR-860 快照封顶 20、ADR-864 仓库链接 20）同路。
    """
    if config_dir is None:
        return False
    if isinstance(open_file, str):
        open_files: list[str] = [open_file]
    elif isinstance(open_file, (list, tuple)):
        open_files = list(open_file)
    elif open_file is None:
        open_files = []
    else:
        return False
    if len(open_files) > _MAX_OPEN_FILES:
        return False
    normalized: list[str] = []
    for item in open_files:
        if not isinstance(item, str) or not item:
            return False
        if len(item) > _MAX_OPEN_FILE_CHARS:
            return False
        if "://" not in item and not item.startswith("git@github.com:"):
            # 仓库订阅链接原样传递（ADR-863）：https/manifest
            # 与 git@ clone 形不是本地路径，按路径绝对化会把
            # 地址拼进 cwd 毁掉；最终仍由桥接再分类，只认
            # 可订阅形进预填预览，其余丢弃。
            # 相对路径按投递方 cwd 绝对化：主实例的 cwd
            # 与文件管理器/终端的 cwd 无关（ADR-854 桥接
            # 按当前目录解析，转发时必须先钉死）。
            try:
                item = str(Path(item).resolve())
            except (OSError, RuntimeError, ValueError):
                return False
            if len(item) > _MAX_OPEN_FILE_CHARS:
                return False
        normalized.append(item)
    payload = json.dumps(
        {
            "version": _REQUEST_VERSION,
            "open_files": normalized,
            "posted_at": time.time() if now is None else now,
            "pid": os.getpid(),
        },
        ensure_ascii=False,
    ).encode("utf-8")
    if len(payload) > _MAX_REQUEST_BYTES:
        return False
    inbox = _inbox_dir(config_dir)
    # 文件名带毫秒时间戳+随机后缀：drain 按名排序即
    # 投递序（同毫秒随机序无妨）；O_EXCL 防撞名覆盖。
    stamp = int((time.time() if now is None else now) * 1000)
    name = f"request-{stamp:013d}-{os.getpid()}-{secrets.token_hex(4)}.json"
    tmp_name = f".{name}.tmp"
    try:
        inbox.mkdir(parents=True, exist_ok=True, mode=0o700)
        fd = os.open(inbox / tmp_name, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        try:
            os.write(fd, payload)
            os.fsync(fd)
        finally:
            os.close(fd)
        # 原子改名：drain 永远看不到写一半的请求。
        os.replace(inbox / tmp_name, inbox / name)
    except OSError:
        try:
            os.unlink(inbox / tmp_name)
        except OSError:
            pass
        return False
    return True


def _read_request(path: Path, now: float) -> tuple[bool, tuple[str, ...] | None]:
    """读一份请求：(是否有效, open_files)。无效一律 False。

    None = 只请窗口来到前台。v1 的 open_file 单文件
    与 v2 的 open_files 列表都认（ADR-856）。"""
    try:
        info = os.lstat(path)
    except OSError:
        return False, None
    if not stat.S_ISREG(info.st_mode) or info.st_size > _MAX_REQUEST_BYTES:
        return False, None
    try:
        # 有界读取单点（ADR-664）；符号链接已由上面
        # lstat 拒绝，这里读到的必是普通文件本身。
        raw = read_bytes_limited(path, _MAX_REQUEST_BYTES)
    except (OSError, ValueError):
        return False, None
    try:
        data = bounded_json_loads(raw)
    except ValueError:
        return False, None
    if not isinstance(data, dict) or data.get("version") not in (1, 2):
        return False, None
    posted_at = data.get("posted_at")
    if not isinstance(posted_at, (int, float)) or isinstance(posted_at, bool):
        return False, None
    age = now - float(posted_at)
    if age > _FRESH_WINDOW_SECONDS or age < -_FUTURE_TOLERANCE_SECONDS:
        return False, None
    if data.get("version") == 1:
        open_file = data.get("open_file")
        if open_file is None:
            return True, None
        if (
            not isinstance(open_file, str)
            or not open_file
            or len(open_file) > _MAX_OPEN_FILE_CHARS
        ):
            return False, None
        return True, (open_file,)
    open_files = data.get("open_files")
    if open_files is None or open_files == []:
        return True, None
    if not isinstance(open_files, list) or len(open_files) > _MAX_OPEN_FILES:
        return False, None
    for item in open_files:
        if not isinstance(item, str) or not item or len(item) > _MAX_OPEN_FILE_CHARS:
            return False, None
    return True, tuple(open_files)


def drain_instance_requests(
    config_dir: Path | None,
    now: float | None = None,
) -> list[tuple[str, ...] | None]:
    """消费信箱里全部请求，按投递序返回 open_files 列表。

    None 条目 = 请窗口来到前台。读到的每份文件无论
    有效与否都删除（坏/过期请求不留着反复判定）；
    信箱不存在/不可读返回空列表，轮询方无感。
    """
    if config_dir is None:
        return []
    inbox = _inbox_dir(config_dir)
    try:
        names = sorted(os.listdir(inbox))
    except OSError:
        return []
    moment = time.time() if now is None else now
    requests: list[tuple[str, ...] | None] = []
    for name in names:
        if not (name.startswith("request-") and name.endswith(".json")):
            continue
        path = inbox / name
        valid, open_files = _read_request(path, moment)
        try:
            os.unlink(path)
        except OSError:
            pass
        if valid:
            requests.append(open_files)
    return requests
