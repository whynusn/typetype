from __future__ import annotations

import hashlib
import json
import codecs
from bisect import bisect_right
from pathlib import Path

from charset_normalizer import from_path

from ..config.app_paths import user_indexes_dir
from ..utils.atomic_write import atomic_write_text
from ..utils.file_read import MAX_LOCAL_JSON_BYTES, read_text_limited
from ..utils.safe_json import bounded_json_loads

_INDEX_INTERVAL = 10_000  # 每 10000 个字符记录一个索引点
_SMALL_FILE_MAX_CHARS = 8_000_000  # ADR-664：全量物化封顶
# ADR-604：索引缓存格式版本（v1 无 version 键，存的是估计式索引）
# ADR-605：升至 v3——v2 存的首块 BOM 文件索引点偏小 bom_len 字节
# （_build_index 首块跨度起点漏补 BOM，见 ADR-605）；旧版一律拒载重建。
_INDEX_CACHE_VERSION = 3
# ADR-605：中途 seek 解码用的 BOM 表。utf-16/utf-32 的流解码器要求流首有 BOM，
# 中途 seek 的流没有 BOM 会抛 UnicodeError；按文件首字节 BOM 定 endianness，
# 用显式端序变体解码。utf-16-le/be、utf-32-le/be 等显式端序编码不依赖 BOM，
# 原样直通（不在此表）。
_MIDSTREAM_BOM_CODECS: dict[str, tuple[tuple[bytes, str], ...]] = {
    "utf-16": ((b"\xff\xfe", "utf-16-le"), (b"\xfe\xff", "utf-16-be")),
    "utf-32": ((b"\xff\xfe\x00\x00", "utf-32-le"), (b"\x00\x00\xfe\xff", "utf-32-be")),
}


class FileSegmentProvider:
    """基于磁盘文件的文本段提供者。

    小文件（< small_file_threshold）：首次访问时全量读入内存，后续等同于字符串切片。
    大文件（>= small_file_threshold）：构建稀疏字符索引，按需读取字符窗口。
    """

    def __init__(self, path: str | Path, small_file_threshold: int = 100_000) -> None:
        # NOTE: small_file_threshold 的默认值由 RuntimeConfig.text_session.small_file_threshold
        # 覆盖，text_adapter.startFileTextSession 显式传入。此处默认值仅作 fallback。
        self._path = Path(path)
        self._small_file_threshold = small_file_threshold
        self._encoding: str | None = None
        self._total_chars: int | None = None
        # 小文件：全量加载后的字符串
        self._text: str | None = None
        # 大文件：稀疏索引 [(char_offset, byte_offset), ...]
        self._index: list[tuple[int, int]] = []

    def get_total_chars(self) -> int:
        if self._total_chars is None:
            self._total_chars = self._count_chars()
        return self._total_chars

    def get_segment(self, start: int, length: int) -> str:
        if start < 0 or length <= 0:
            return ""
        self._ensure_loaded()
        if self._text is not None:
            if start >= len(self._text):
                return ""
            return self._text[start : start + length]
        return self._read_segment_from_file(start, length)

    def _ensure_loaded(self) -> None:
        if self._text is not None or self._index:
            return
        self._detect_encoding()
        total = self.get_total_chars()
        # ADR-664：阈值来自配置且无上界钳制，配置写成天文数字
        # 时小文件全量读即 OOM；全量物化封顶 800 万字符，
        # 以上一律走稀疏索引分段读（功能不变）。
        if total < min(self._small_file_threshold, _SMALL_FILE_MAX_CHARS):
            self._text = self._read_all()
        else:
            self._build_index()

    def _detect_encoding(self) -> str:
        if self._encoding is not None:
            return self._encoding
        result = from_path(self._path).best()
        self._encoding = result.encoding if result else "utf-8"
        return self._encoding

    def _count_chars(self) -> int:
        encoding = self._detect_encoding()
        total = 0
        with self._path.open("r", encoding=encoding) as f:
            while True:
                chunk = f.read(64 * 1024)
                if not chunk:
                    break
                total += len(chunk)
        return total

    def _read_all(self) -> str:
        # 调用方已保证字符数 < _SMALL_FILE_MAX_CHARS（ADR-664）。
        encoding = self._detect_encoding()
        with self._path.open("r", encoding=encoding) as f:
            return "".join(iter(lambda: f.read(64 * 1024), ""))

    def _build_index(self) -> None:
        """扫描全文件，建立稀疏字符索引。

        索引点字节偏移精确换算（ADR-604）：块内前缀重编码的字节长度即
        真实字节偏移（逐字编码长度求和的等价实现，C 层批量编码；合法
        文本下解码与编码互逆）。另修正两处系统性偏差：块首字符可能补
        全上一块末尾未完成的字符（待决字节起于 byte_pos 之前，须扣除），
        以及 utf-16/utf-32/utf-8-sig 编码器在流首写一个 BOM（逐块前缀
        重编码各含一个，须扣除）。ADR-605 补正：首块解码文本的字节跨度
        自流首 BOM 之后起（byte_pos - pending_len + bom_len），否则首块
        内的索引点偏小 bom_len 字节。
        """
        encoding = self._detect_encoding()
        self._index = [(0, 0)]
        char_count = 0
        bom_len = len("".encode(encoding, errors="replace"))
        with self._path.open("rb") as f:
            decoder = codecs.getincrementaldecoder(encoding)(errors="replace")
            while True:
                raw = f.read(64 * 1024)
                if not raw:
                    break
                pending_len = len(decoder.getstate()[0])
                byte_pos = f.tell() - len(raw)
                text = decoder.decode(raw)
                new_char_count = char_count + len(text)
                # 检查是否跨越了索引间隔边界
                prev_interval = char_count // _INDEX_INTERVAL
                new_interval = new_char_count // _INDEX_INTERVAL
                if new_interval > prev_interval:
                    # 为每个跨越的间隔记录索引
                    for i in range(prev_interval + 1, new_interval + 1):
                        # 精确换算该间隔对应的 byte offset
                        chars_at_interval = i * _INDEX_INTERVAL
                        prefix_chars = chars_at_interval - char_count
                        # ADR-605：解码文本的字节跨度起点。后续块自
                        # byte_pos - pending_len 起；首块解码器在流首吃掉 BOM
                        # （bom_len 字节，不产字符），跨度起点须再加 bom_len——
                        # 否则首块内的索引点一律偏小 bom_len 字节（utf-16 下
                        # 偏 2 字节 = 取片平移 1 字；ADR-604 的 U1 断言
                        # (10000, 20000) 锁的正是这个错值，正确值 20002）。
                        span_start = (
                            byte_pos - pending_len + (bom_len if byte_pos == 0 else 0)
                        )
                        exact_byte = (
                            span_start
                            + len(
                                text[:prefix_chars].encode(encoding, errors="replace")
                            )
                            - bom_len
                        )
                        self._index.append((chars_at_interval, exact_byte))
                char_count = new_char_count
            decoder.decode(b"", final=True)

    def _midstream_codec(self) -> tuple[str, int]:
        """返回 _read_segment_from_file 中途 seek 用的 (codec, bom_len)。

        utf-16/utf-32 的流解码器要求流首有 BOM，中途 seek 的流没有 BOM 会抛
        UnicodeError（ADR-604 已知局限）；按文件首字节 BOM 定 endianness，
        用显式端序变体解码。byte_offset == 0 时调用方须另跳过文件首 BOM，
        否则解出的首字符会是 U+FEFF。其余编码返回原编码与 0。
        """
        encoding = self._detect_encoding()
        normalized = encoding.lower().replace("_", "-")
        table = _MIDSTREAM_BOM_CODECS.get(normalized)
        if table is None:
            return encoding, 0
        with self._path.open("rb") as f:
            head = f.read(4)
        for bom, codec in table:
            if head.startswith(bom):
                return codec, len(bom)
        # 无 BOM：charset_normalizer 的 utf-16/32 判定通常带 BOM；无 BOM 时默认
        # 小端（Python 的 text.encode("utf-16") 写 LE BOM，LE 是常见默认），
        # bom_len 为 0。
        return table[0][1], 0

    def _read_segment_from_file(self, start: int, length: int) -> str:
        """通过稀疏索引从文件中读取指定字符范围。"""
        if not self._index:
            return ""

        # 二分查找最近的索引点
        idx = bisect_right(self._index, (start,)) - 1
        if idx < 0:
            idx = 0
        char_offset, byte_offset = self._index[idx]

        encoding, bom_len = self._midstream_codec()
        remaining_skip = start - char_offset
        remaining_take = length
        parts: list[str] = []

        with self._path.open("rb") as f:
            # byte_offset == 0 时从流首解码：显式端序解码器不吃 BOM，须手动跳过，
            # 否则首字符会多一个 U+FEFF；byte_offset > 0 的索引点已越过 BOM。
            f.seek(byte_offset + bom_len if byte_offset == 0 else byte_offset)
            decoder = codecs.getincrementaldecoder(encoding)(errors="replace")
            while remaining_take > 0:
                raw = f.read(64 * 1024)
                if not raw:
                    break
                text = decoder.decode(raw)
                if remaining_skip >= len(text):
                    remaining_skip -= len(text)
                    continue
                if remaining_skip:
                    text = text[remaining_skip:]
                    remaining_skip = 0
                parts.append(text[:remaining_take])
                remaining_take -= len(parts[-1])
            decoder.decode(b"", final=True)

        return "".join(parts)

    def _get_index_hash(self) -> str:
        """生成索引文件名用的 hash。"""
        stat = self._path.stat()
        key = f"{self._path}:{stat.st_size}:{stat.st_mtime}"
        return hashlib.sha256(key.encode()).hexdigest()[:16]

    def _index_path(self) -> Path:
        return user_indexes_dir() / f"{self._get_index_hash()}.json"

    def save_index_cache(self) -> None:
        """将索引缓存写入磁盘。"""
        if not self._index:
            return
        index_path = self._index_path()
        index_path.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "version": _INDEX_CACHE_VERSION,
            "path": str(self._path),
            "size": self._path.stat().st_size,
            "mtime": self._path.stat().st_mtime,
            "encoding": self._encoding,
            "total_chars": self._total_chars,
            "index": self._index,
        }
        atomic_write_text(index_path, json.dumps(data, ensure_ascii=False))

    def load_index_cache(self) -> bool:
        """尝试从磁盘加载索引缓存。返回是否成功。"""
        index_path = self._index_path()
        if not index_path.exists():
            return False
        try:
            data = bounded_json_loads(
                read_text_limited(index_path, MAX_LOCAL_JSON_BYTES)
            )
        except (OSError, json.JSONDecodeError):
            return False
        # ADR-604：旧格式缓存（无 version，存的是估计式索引）一律拒载重建；
        # 合法 JSON 但非 dict 同样拒载（不抛异常）。
        if not isinstance(data, dict) or data.get("version") != _INDEX_CACHE_VERSION:
            return False
        stat = self._path.stat()
        if data.get("size") != stat.st_size or data.get("mtime") != stat.st_mtime:
            return False
        self._encoding = data.get("encoding", "utf-8")
        self._total_chars = data.get("total_chars", 0)
        self._index = [tuple(pair) for pair in data.get("index", [])]
        return True
