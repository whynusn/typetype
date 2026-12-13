"""本地文件有界读取单点（ADR-664）。

ADR-663 收了远程响应体，但本地文件面仍全量读：配置 / 历史 /
状态 / 缓存 JSON、字统计导入文件、练单器 / 字提示目录列表、
脚本缓存、file:// 订阅。探针实证：40 MiB 练单器文件仅做
目录列表（数条目）峰值内存 574 MiB（read_bytes + decode +
splitlines + 分组物化放大）；file:// JSON 在调用方未给上限
（max_bytes=0）时 32 MiB 全量进内存，远程同口径却有 16 MiB
兜底；file:// 文本先全量读再截断，截断只省下游不省内存。
本地文件并不全是可信自有文件：导入文件可来自他人分享、
缓存文件源于远程内容、订阅可指向任意 file:// 路径、目录里
混入一个大文件即可拖死列表页。

收敛到本叶子模块，任何层可导入（``ott_sdk`` 零依赖纯核心
除外，其 file:// manifest 同口径内联，见 ADR-664）：

- ``read_bytes_limited`` / ``read_text_limited``：普通文件先
  fstat 快速拒绝，仍边读边累计（文件在读期间变大、特殊文件
  stat 尺寸为 0 都兜得住），超限抛 ``FileTooLargeError``。
  内存占用上限 ≈ 上限 + 一个 chunk。
- ``read_text_prefix``：保留既有「截断」语义的面（file://
  文本）增量解码、读够即停，不再先全量读再切片。
- ``read_stream_limited``：已打开流（文本 / 二进制）的有界
  读，供 ``safe_json.bounded_json_load`` 收口全部 JSON store。
- ``decode_local_text`` / ``sniff_bom_encoding``：本地用户文本
  编码口径单点（ADR-688，BOM 嗅探 → utf-8 → gb18030）。
- ``FileTooLargeError`` 同时是 ``OSError`` 与 ``ValueError``：
  各调用方既有的 ``except (OSError, JSONDecodeError)`` /
  ``except ValueError`` 损坏文件处理原样吸收，不新增失败
  形态。``max_bytes <= 0`` 回落默认上限，永不无上限。
"""

from __future__ import annotations

import codecs
import errno
import inspect
import os
import stat
from pathlib import Path
from typing import Any

__all__ = [
    "DEFAULT_MAX_FILE_BYTES",
    "MAX_LOCAL_JSON_BYTES",
    "MAX_LOCAL_TEXT_BYTES",
    "FileTooLargeError",
    "decode_local_text",
    "ensure_regular_file",
    "open_regular_file",
    "read_bytes_limited",
    "read_stream_limited",
    "read_text_limited",
    "read_text_prefix",
    "resolve_max_bytes",
    "sniff_bom_encoding",
]

# JSON 面（配置 / 历史 2000 条 / 快照条目内容上限 10 MiB /
# 字统计导入条目上限 10 万）正常体量在数 MiB 量级；64 MiB
# 给大导入包留足余量，同时把单文件内存钉死。
MAX_LOCAL_JSON_BYTES = 64 * 1024 * 1024
# 纯文本面（练单器词库 / 字提示 / 本地长文全文 / 本地文本
# 来源）物化后还要 splitlines / 分组 / 进预览缓存，放大倍数
# 高于 JSON；32 MiB ≈ 千万汉字量级，超限长文仍可走分段读。
MAX_LOCAL_TEXT_BYTES = 32 * 1024 * 1024
DEFAULT_MAX_FILE_BYTES = MAX_LOCAL_JSON_BYTES

_CHUNK_SIZE = 64 * 1024


class FileTooLargeError(OSError, ValueError):
    """本地文件超过上限。双继承使既有 OSError / ValueError
    损坏文件处理原样吸收（见模块 docstring）。"""

    def __init__(self, limit: int, observed: int) -> None:
        super().__init__(f"文件过大: {observed} > {limit} 字节")
        self.limit = limit
        self.observed = observed


# ADR-723：上限只认真 int / 整数值 float。bool / "5" / 2.5 /
# NaN / inf / 容器一律回落默认；巨数钳到默认上限（现有调用方
# 最大即 64 MiB）——inf 与 10**30 不得变无界读。
def _resolve_limit(value: object, default: int, ceiling: int) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return default
    if isinstance(value, float) and (
        value != value
        or value in (float("inf"), float("-inf"))
        or not value.is_integer()
    ):
        return default
    number = int(value)
    if number <= 0:
        return default
    return min(number, ceiling)


def resolve_max_bytes(max_bytes: int) -> int:
    """``max_bytes <= 0``（未给上限）回落默认上限，永不无上限。"""
    return _resolve_limit(max_bytes, DEFAULT_MAX_FILE_BYTES, DEFAULT_MAX_FILE_BYTES)


def _clean_path(path: object) -> Path:
    # int 会被 open 当 fd（0 = stdin），容器深处裸崩：先校验。
    if isinstance(path, Path):
        candidate = path
    elif isinstance(path, str) and path and len(path) <= 4096:
        candidate = Path(path)
    else:
        raise ValueError(f"路径非法: {type(path).__name__}")
    if "\x00" in str(candidate):
        raise ValueError("路径非法: 含 NUL")
    return candidate


# ADR-747：特殊文件预检。FIFO 打开即阻塞（无写入端时 open
# 永不返回），有界读救不了 open 本身——config / store / 缓存 /
# file:// 订阅 / 导入文本任一路径被换成 FIFO（同步工具残留、
# 误操作、恶意订阅指向），启动或加载即永久挂死，无超时无报错。
# 字符设备（/dev/stdin 等）同理可阻塞，/dev/zero 靠上限截断
# 才不挂。读面统一只认普通文件：O_NONBLOCK 打开（FIFO 不
# 阻塞）→ fstat 验 S_ISREG → 非普通文件抛 OSError(EINVAL)，
# 各调用方既有 except OSError 损坏/缺失处理原样吸收。符号
# 链接跟随到目标判定，链到普通文件照常读。
def _open_regular_fd(path: Path) -> int:
    flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0)
    flags |= getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_BINARY", 0)
    fd = os.open(path, flags)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise OSError(errno.EINVAL, "不是普通文件", str(path))
    except BaseException:
        os.close(fd)
        raise
    return fd


def open_regular_file(
    path: str | Path,
    mode: str = "r",
    *,
    encoding: str | None = None,
    errors: str | None = None,
    newline: str | None = None,
):
    """只读打开普通文件（ADR-747）；特殊文件抛 OSError 不挂死。

    mode 只认 r / rt / rb。文本模式 encoding 缺省 utf-8（与
    全仓显式编码口径一致，不吃 locale 默认编码）。
    """
    if mode not in ("r", "rt", "rb"):
        raise ValueError(f"open_regular_file 只支持只读模式: {mode!r}")
    cleaned = _clean_path(path)
    fd = _open_regular_fd(cleaned)
    try:
        if "b" in mode:
            return os.fdopen(fd, "rb")
        return os.fdopen(
            fd,
            "r",
            encoding=encoding or "utf-8",
            errors=errors,
            newline=newline,
        )
    except BaseException:
        os.close(fd)
        raise


def ensure_regular_file(path: str | Path) -> Path:
    """stat 预检普通文件（ADR-747），供第三方库自行打开的面。

    charset_normalizer.from_path / QFile / sqlite3.connect
    内部打开文件，调用方先 stat 判定（stat 不阻塞）：非普通
    文件抛 OSError(EINVAL)，缺失原样抛 FileNotFoundError。
    与 fd 判定之间有 TOCTOU 窗口，只防静态特殊文件，不防
    并发替换——能并发替换数据目录者已越过本威胁模型。
    """
    cleaned = _clean_path(path)
    if not stat.S_ISREG(cleaned.stat().st_mode):
        raise OSError(errno.EINVAL, "不是普通文件", str(cleaned))
    return cleaned


def _clean_encoding(encoding: object) -> str:
    if isinstance(encoding, str) and encoding and len(encoding) <= 64:
        try:
            codecs.lookup(encoding)
        except (LookupError, ValueError):
            return "utf-8"
        return encoding
    return "utf-8"


def _clean_errors(errors: object) -> str | None:
    if errors is None:
        return None
    if isinstance(errors, str) and errors in (
        "strict",
        "ignore",
        "replace",
        "backslashreplace",
        "surrogateescape",
        "xmlcharrefreplace",
        "namereplace",
    ):
        return errors
    return "strict"


# ADR-688：本地用户文本编码口径单点。Windows 记事本另存的
# 「Unicode」（UTF-16LE+BOM）/「Unicode big endian」/ UTF-8 BOM
# 是用户文本文件的常见形态；旧口径各面自写 utf-8(-sig)→gb18030，
# UTF-16/32 文件在练单器/字提示/本地文章列表里直接隐形、导入抛
# 原始 UnicodeDecodeError，本地文章 UTF-8 BOM 还把 U+FEFF 计进
# 正文与字数（首字是打不出来的不可见字）。BOM 是无歧义信号，
# 先嗅探；无 BOM 时维持既有确定性回落 utf-8→gb18030（短样本
# 统计探测会把 GBK 词表误判 Big5，实测 charset_normalizer，
# 故不引入统计探测；分段 provider 的全文探测口径不变）。
# UTF-32 BOM 必须先于 UTF-16 判定（FF FE 00 00 前缀重叠）。
_BOM_ENCODINGS: tuple[tuple[bytes, str], ...] = (
    (b"\xff\xfe\x00\x00", "utf-32"),
    (b"\x00\x00\xfe\xff", "utf-32"),
    (b"\xff\xfe", "utf-16"),
    (b"\xfe\xff", "utf-16"),
    (b"\xef\xbb\xbf", "utf-8-sig"),
)


def sniff_bom_encoding(prefix: bytes) -> str | None:
    """按文件头 BOM 返回流解码编码名（解码时 BOM 被消费）。

    供流式读取面（本地文章分块解码）先定编码；无 BOM 返回 None，
    调用方走自己的 utf-8 试探 / gb18030 回落。``prefix`` 只需
    文件头若干字节（≥4 字节可判全部形态）。
    """
    if not isinstance(prefix, (bytes, bytearray, memoryview)):
        return None
    prefix = bytes(prefix)
    for bom, encoding in _BOM_ENCODINGS:
        if prefix.startswith(bom):
            return encoding
    return None


def decode_local_text(raw: bytes) -> str:
    """解码本地用户文本字节：BOM 嗅探 → utf-8 → gb18030。

    BOM 形态（UTF-32/16/8）按 BOM 解码且 BOM 不进正文；无 BOM
    与旧口径逐字一致（utf-8-sig 对无 BOM 输入即 utf-8）。三者
    都失败时抛 gb18030 的 ``UnicodeDecodeError``，与旧回落同
    形态，调用方既有损坏处理原样吸收。
    """
    if not isinstance(raw, (bytes, bytearray, memoryview)):
        raise ValueError(f"待解码数据非法: {type(raw).__name__}，须为 bytes")
    raw = bytes(raw)
    encoding = sniff_bom_encoding(raw)
    if encoding is not None:
        return raw.decode(encoding)
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("gb18030")


def read_bytes_limited(path: str | Path, max_bytes: int = 0) -> bytes:
    """有界读文件字节；超限抛 ``FileTooLargeError``。"""
    limit = resolve_max_bytes(max_bytes)
    path = _clean_path(path)
    chunks: list[bytes] = []
    total = 0
    with open_regular_file(path, "rb") as f:
        info = os.fstat(f.fileno())
        if stat.S_ISREG(info.st_mode) and info.st_size > limit:
            raise FileTooLargeError(limit, info.st_size)
        while True:
            chunk = f.read(_CHUNK_SIZE)
            if not chunk:
                break
            total += len(chunk)
            if total > limit:
                raise FileTooLargeError(limit, total)
            chunks.append(chunk)
    return b"".join(chunks)


def read_text_limited(
    path: str | Path,
    max_bytes: int = 0,
    *,
    encoding: str = "utf-8",
    errors: str | None = None,
) -> str:
    """有界读文件文本；口径同 ``Path.read_text``，多一层上限。"""
    encoding = _clean_encoding(encoding)
    errors = _clean_errors(errors)
    raw = read_bytes_limited(path, max_bytes)
    if errors is None:
        return raw.decode(encoding)
    return raw.decode(encoding, errors=errors)


def read_text_prefix(
    path: str | Path, max_chars: int, *, encoding: str = "utf-8"
) -> str:
    """增量解码只读前 ``max_chars`` 字符，读够即停。

    保留 file:// 文本既有的截断语义（不拒绝、截断），但不再
    先把整份文件读进内存再切片。``max_chars <= 0`` 回落
    ``MAX_LOCAL_TEXT_BYTES`` 字符。截断点落在多字节字符中间
    时增量解码器不产出半个字符，与旧「先解码再切片」一致；
    文件本身非法编码仍抛 ``UnicodeDecodeError``。
    """
    limit = _resolve_limit(max_chars, MAX_LOCAL_TEXT_BYTES, MAX_LOCAL_TEXT_BYTES)
    path = _clean_path(path)
    decoder = codecs.getincrementaldecoder(_clean_encoding(encoding))()
    parts: list[str] = []
    total = 0
    with open_regular_file(path, "rb") as f:
        while total < limit:
            chunk = f.read(_CHUNK_SIZE)
            if not chunk:
                parts.append(decoder.decode(b"", final=True))
                break
            text = decoder.decode(chunk)
            parts.append(text)
            total += len(text)
    return "".join(parts)[:limit]


def _read_accepts_size(read: object) -> bool:
    """替身 read 是否接受位置参数（签名判定，不靠试错）。

    旧口径靠捕获 TypeError 回落无参读：read 内部的 TypeError
    （真 bug）也被误当签名不符，整流重读一遍掩盖错误。签名
    可判时按签名走，内部 TypeError 原样抛；签名不可判
    （C 实现无签名等）默认按接受参数走。
    """
    try:
        signature = inspect.signature(read)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return True
    for parameter in signature.parameters.values():
        if parameter.kind in (
            inspect.Parameter.POSITIONAL_ONLY,
            inspect.Parameter.POSITIONAL_OR_KEYWORD,
            inspect.Parameter.VAR_POSITIONAL,
        ):
            return True
    return False


def read_stream_limited(fp: Any, max_bytes: int = 0) -> str | bytes:
    """有界读已打开流（文本 / 二进制均可），超限抛
    ``FileTooLargeError``。文本流按字符数计（UTF-8 字节数
    ≥ 字符数，字符上限即内存上限口径）。替身 ``read()``
    不接受参数时回落无参读后按同一上限校验。

    ADR-723：chunk 只认 str / bytes-like 且全程同类，int /
    混合类型干净 ValueError；read 内部 TypeError 不再误当
    签名不符重读。
    """
    limit = resolve_max_bytes(max_bytes)
    read = getattr(fp, "read", None)
    if not callable(read):
        raise ValueError(f"流非法: {type(fp).__name__} 无可调用 read")
    if not _read_accepts_size(read):
        chunk = read()
        if chunk is None:
            return ""
        if not isinstance(chunk, (str, bytes, bytearray, memoryview)):
            raise ValueError(f"流 chunk 非法: {type(chunk).__name__}")
        if len(chunk) > limit:
            raise FileTooLargeError(limit, len(chunk))
        return bytes(chunk) if isinstance(chunk, (bytearray, memoryview)) else chunk
    chunks: list[Any] = []
    total = 0
    kind: type | None = None
    while True:
        chunk = read(_CHUNK_SIZE)
        if chunk is None or chunk == b"" or chunk == "":
            break
        if isinstance(chunk, (bytes, bytearray, memoryview)):
            chunk_kind: type = bytes
            chunk = bytes(chunk)
        elif isinstance(chunk, str):
            chunk_kind = str
        else:
            raise ValueError(f"流 chunk 非法: {type(chunk).__name__}")
        if kind is None:
            kind = chunk_kind
        elif kind is not chunk_kind:
            raise ValueError("流 chunk 类型混合: str 与 bytes 交替")
        total += len(chunk)
        if total > limit:
            raise FileTooLargeError(limit, total)
        chunks.append(chunk)
    if kind is bytes:
        return b"".join(chunks)
    return "".join(chunks)
