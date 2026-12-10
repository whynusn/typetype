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


def resolve_max_bytes(max_bytes: int) -> int:
    """``max_bytes <= 0``（未给上限）回落默认上限，永不无上限。"""
    return max_bytes if max_bytes > 0 else DEFAULT_MAX_FILE_BYTES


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
    chunks: list[bytes] = []
    total = 0
    with open(path, "rb") as f:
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
    limit = max_chars if max_chars > 0 else MAX_LOCAL_TEXT_BYTES
    decoder = codecs.getincrementaldecoder(encoding)()
    parts: list[str] = []
    total = 0
    with open(path, "rb") as f:
        while total < limit:
            chunk = f.read(_CHUNK_SIZE)
            if not chunk:
                parts.append(decoder.decode(b"", final=True))
                break
            text = decoder.decode(chunk)
            parts.append(text)
            total += len(text)
    return "".join(parts)[:limit]


def read_stream_limited(fp: Any, max_bytes: int = 0) -> str | bytes:
    """有界读已打开流（文本 / 二进制均可），超限抛
    ``FileTooLargeError``。文本流按字符数计（UTF-8 字节数
    ≥ 字符数，字符上限即内存上限口径）。替身 ``read()``
    不接受参数时回落无参读后按同一上限校验。"""
    limit = resolve_max_bytes(max_bytes)
    chunks: list[Any] = []
    total = 0
    while True:
        try:
            chunk = fp.read(_CHUNK_SIZE)
        except TypeError:
            chunk = fp.read()
            if chunk is not None and len(chunk) > limit:
                raise FileTooLargeError(limit, len(chunk)) from None
            return chunk if chunk is not None else ""
        if not chunk:
            break
        total += len(chunk)
        if total > limit:
            raise FileTooLargeError(limit, total)
        chunks.append(chunk)
    if chunks and isinstance(chunks[0], (bytes, bytearray)):
        return b"".join(bytes(c) for c in chunks)
    return "".join(chunks)
