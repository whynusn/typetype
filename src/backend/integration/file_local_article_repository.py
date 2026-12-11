import codecs
import hashlib
import json
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from ..models.dto.local_article import LocalArticleCatalogItem
from ..ports.local_article_repository import LocalArticleRepository
from ..utils.atomic_write import atomic_write_text
from ..utils.file_lock import sidecar_lock
from ..utils.file_read import (
    MAX_LOCAL_JSON_BYTES,
    MAX_LOCAL_TEXT_BYTES,
    FileTooLargeError,
    read_text_limited,
    sniff_bom_encoding,
)
from ..utils.file_scan import paths_with_suffixes, stem_identity_key
from ..utils.quarantine import quarantine_corrupt_file
from ..utils.safe_json import bounded_json_loads
from ..utils.text_normalize import natural_sort_key, normalize_text


class FileLocalArticleRepository(LocalArticleRepository):
    """基于文件目录的本地长文库仓储。"""

    PROGRESS_FILENAME = ".typetype_progress.json"

    def __init__(
        self,
        article_dir: str | Path,
        progress_filename: str = PROGRESS_FILENAME,
        bundled_source_dir: str | Path | None = None,
    ) -> None:
        self._article_dir = Path(article_dir).expanduser().resolve()
        self._progress_file = self._article_dir / progress_filename
        # ADR-684：落盘失败暂存（article_id -> 段号），同练单器仓储。
        self._pending: dict[str, int] = {}
        self._bundled_names: set[str] = set()
        if bundled_source_dir is not None:
            src = Path(bundled_source_dir)
            self._bundled_names = {
                p.name for p in paths_with_suffixes(src, {".txt"}) if p.is_file()
            }

    def list_articles(self) -> list[LocalArticleCatalogItem]:
        articles: list[LocalArticleCatalogItem] = []
        for path in self._article_paths():
            try:
                articles.append(self._build_catalog_item(path))
            except (OSError, UnicodeDecodeError):
                continue
        return articles

    def get_article(self, article_id: str) -> LocalArticleCatalogItem:
        path = self._path_for_article_id(article_id)
        if path is None:
            raise FileNotFoundError(f"unknown article_id: {article_id}")
        return self._build_catalog_item(path)

    def load_article_content(self, article_id: str) -> str:
        path = self._path_for_article_id(article_id)
        if path is None:
            raise FileNotFoundError(f"unknown article_id: {article_id}")
        return self._read_article(path)

    def load_article_segment(self, article_id: str, start: int, length: int) -> str:
        path = self._path_for_article_id(article_id)
        if path is None:
            raise FileNotFoundError(f"unknown article_id: {article_id}")
        if start < 0 or length <= 0:
            return ""
        return self._read_article_segment(path, start, length)

    def count_article_chars(self, article_id: str) -> int:
        path = self._path_for_article_id(article_id)
        if path is None:
            raise FileNotFoundError(f"unknown article_id: {article_id}")
        return self._count_article_chars(path)

    def save_current_segment(self, article_id: str, segment_index: int) -> bool:
        # ADR-684：先记暂存再落盘，OSError 降级返回 False 不抛穿
        # 调用方（此前靠用例吞错、腾出磁盘也补不回）。
        self._pending[article_id] = segment_index
        return self.flush_pending()

    def flush_pending(self) -> bool:
        """重试暂存段号落盘（ADR-684）；无暂存视为已落盘。"""
        if not self._pending:
            return True
        try:
            self._article_dir.mkdir(parents=True, exist_ok=True)
            # ADR-679：读-改-写全程持旁路锁，他方进度不被覆盖
            with sidecar_lock(self._progress_file):
                progress = self._read_progress()
                for article_id, segment_index in self._pending.items():
                    progress[article_id] = {"current_segment": segment_index}
                atomic_write_text(
                    self._progress_file,
                    json.dumps(progress, ensure_ascii=False, indent=2, sort_keys=True),
                )
        except OSError:
            return False
        self._pending = {}
        return True

    def load_current_segment(self, article_id: str) -> int | None:
        if article_id in self._pending:  # ADR-684：读含暂存
            return self._pending[article_id]
        article_progress = self._read_progress().get(article_id)
        if not isinstance(article_progress, dict):
            return None
        segment_index = article_progress.get("current_segment")
        if isinstance(segment_index, int):
            return segment_index
        return None

    def make_article_id(self, relative_path: str | Path) -> str:
        rel_posix = Path(relative_path).as_posix()
        stem = Path(rel_posix).with_suffix("").as_posix()
        slug = re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]+", "-", stem).strip("-").lower()
        digest = hashlib.sha1(rel_posix.encode("utf-8")).hexdigest()[:12]
        if not slug:
            slug = "article"
        return f"{slug}-{digest}"

    def _article_paths(self) -> list[Path]:
        # ADR-686：大小写不敏感扫描，.TXT 长文不再隐形。文章 id
        # 含相对路径摘要，A.txt 与 A.TXT 是两个 id，不去重。
        paths = [
            path
            for path in paths_with_suffixes(self._article_dir, {".txt"}, recursive=True)
            if path.is_file() and not path.is_symlink()
        ]
        # ADR-692：同层按相对路径自然序——第 2 章在第 10 章前、
        # 大小写/全角不沉底（旧码点序三者全反）；层级优先不变。
        return sorted(
            paths,
            key=lambda path: (
                len(path.relative_to(self._article_dir).parts),
                natural_sort_key(path.relative_to(self._article_dir).as_posix()),
            ),
        )

    def _build_catalog_item(self, path: Path) -> LocalArticleCatalogItem:
        stat = path.stat()
        return LocalArticleCatalogItem(
            article_id=self.make_article_id(path.relative_to(self._article_dir)),
            title=path.stem,
            path=str(path.resolve()),
            char_count=self._count_article_chars(path),
            modified_timestamp=stat.st_mtime,
            is_bundled=path.name in self._bundled_names,
        )

    def _path_for_article_id(self, article_id: str) -> Path | None:
        for path in self._article_paths():
            if self.make_article_id(path.relative_to(self._article_dir)) == article_id:
                return path
        return None

    def resolve_article_path(self, article_id: str) -> str | None:
        path = self._path_for_article_id(article_id)
        if path is None or not path.exists():
            return None
        return str(path.resolve())

    def _read_article(self, path: Path) -> str:
        # ADR-664：全文物化有界（预览缓存最多 50 份全文）；
        # 超限长文走 load_article_segment 分段读，不在此 OOM。
        parts: list[str] = []
        total = 0
        for chunk in self._iter_decoded_chunks(path):
            total += len(chunk)
            if total > MAX_LOCAL_TEXT_BYTES:
                raise FileTooLargeError(MAX_LOCAL_TEXT_BYTES, total)
            parts.append(chunk)
        return "".join(parts)

    def _count_article_chars(self, path: Path) -> int:
        return sum(len(chunk) for chunk in self._iter_decoded_chunks(path))

    def _read_article_segment(self, path: Path, start: int, length: int) -> str:
        remaining_skip = start
        remaining_take = length
        parts: list[str] = []
        for chunk in self._iter_decoded_chunks(path):
            if remaining_skip >= len(chunk):
                remaining_skip -= len(chunk)
                continue
            if remaining_skip:
                chunk = chunk[remaining_skip:]
                remaining_skip = 0
            if remaining_take <= 0:
                break
            parts.append(chunk[:remaining_take])
            remaining_take -= len(parts[-1])
            if remaining_take <= 0:
                break
        return "".join(parts)

    def _iter_decoded_chunks(self, path: Path) -> Iterator[str]:
        encoding = self._detect_encoding(path)
        yield from self._iter_text_file(path, encoding)

    def _detect_encoding(self, path: Path) -> str:
        # ADR-688：先嗅探 BOM（UTF-32/16/8，流解码消费 BOM，
        # 不进正文与字数）；无 BOM 维持 utf-8 全文试探 →
        # gb18030 回落。旧口径 UTF-16 文章列表隐形、UTF-8 BOM
        # 把 U+FEFF 计进正文首字。
        with path.open("rb") as f:
            bom_encoding = sniff_bom_encoding(f.read(4))
        if bom_encoding is not None:
            return bom_encoding
        decoder = codecs.getincrementaldecoder("utf-8")()
        try:
            with path.open("rb") as f:
                while True:
                    chunk = f.read(64 * 1024)
                    if not chunk:
                        break
                    decoder.decode(chunk)
                decoder.decode(b"", final=True)
        except UnicodeDecodeError:
            return "gb18030"
        return "utf-8"

    def _iter_text_file(self, path: Path, encoding: str) -> Iterator[str]:
        with path.open("r", encoding=encoding) as f:
            while True:
                chunk = f.read(64 * 1024)
                if not chunk:
                    break
                yield chunk

    def delete_article(self, article_id: str) -> bool:
        path = self._path_for_article_id(article_id)
        if path is None or not path.exists():
            return False
        path.unlink()
        # ADR-684：暂存段号随文章删除一并丢弃，flush 不得复活；
        # 进度清理写失败不抛（文件已删，报错与事实相反），残留
        # 进度条目无文章对应、后续同 id 文章会覆盖。
        self._pending.pop(article_id, None)
        try:
            with sidecar_lock(self._progress_file):  # ADR-679
                progress = self._read_progress()
                if article_id in progress:
                    del progress[article_id]
                    atomic_write_text(
                        self._progress_file,
                        json.dumps(
                            progress, ensure_ascii=False, indent=2, sort_keys=True
                        ),
                    )
        except OSError:
            pass
        return True

    # Windows 保留设备名（ADR-676）：标题作文件名主干时拒绝，
    # 含 `CON.txt` 形（主干第一段判定）。
    _WINDOWS_RESERVED = frozenset(
        {"CON", "PRN", "AUX", "NUL"}
        | {f"COM{i}" for i in range(1, 10)}
        | {f"LPT{i}" for i in range(1, 10)}
    )
    _TITLE_FORBIDDEN = frozenset('/\\<>:"|?*')

    @classmethod
    def _is_safe_title(cls, new_title: str, suffix: str) -> bool:
        """重命名标题校验（ADR-676）：拒绝而非清洗——用户显式
        命名，报错比悄悄改名诚实。旧实现零校验，`../x` /
        绝对路径可把文章移出文库（绝对路径 + 有进度时文件已
        移走才抛 ValueError，失败信号与事实相反）。"""
        if not new_title or new_title != new_title.strip():
            return False
        if new_title in {".", ".."} or new_title.endswith((".", " ")):
            return False
        if any(char in cls._TITLE_FORBIDDEN or ord(char) < 0x20 for char in new_title):
            return False
        if new_title.split(".")[0].upper() in cls._WINDOWS_RESERVED:
            return False
        # 单分量 255 字节上限（ext4/NTFS/APFS 同口径）
        return len(f"{new_title}{suffix}".encode()) <= 255

    def rename_article(self, article_id: str, new_title: str) -> bool:
        path = self._path_for_article_id(article_id)
        if path is None or not path.exists():
            return False
        # ADR-695：标题落盘规范化 NFC；同目录已有同身份
        # （大小写/NFC-NFD 变体）文章时拒绝——旧口径只查
        # 精确路径，Other 改名 book 与既有 Book.txt 在
        # Linux 上双份共存、同步到 Windows/macOS 互相覆盖。
        # 只改自己大小写/NFC 形态（同身份且就是自己）放行。
        new_title = normalize_text(new_title)
        if not self._is_safe_title(new_title, path.suffix):
            return False
        new_path = path.parent / f"{new_title}{path.suffix}"
        if new_path.parent != path.parent:
            return False
        if new_path.exists() and new_path != path:
            return False
        new_key = stem_identity_key(new_title)
        for sibling in paths_with_suffixes(path.parent, {".txt"}):
            if sibling != path and stem_identity_key(sibling.stem) == new_key:
                return False
        path.rename(new_path)
        new_article_id = self.make_article_id(new_path.relative_to(self._article_dir))
        # ADR-684：暂存段号随重命名迁移到新 id；进度迁移写失败
        # 时把段号记入暂存待 flush（文件已改名，抛错与事实相反、
        # 且旧 id 进度留在盘上新 id 读不到）。
        pending_segment = self._pending.pop(article_id, None)
        try:
            with sidecar_lock(self._progress_file):  # ADR-679
                progress = self._read_progress()
                if article_id in progress:
                    # ADR-676：先 pop 取值再迁移，旧实现先 del 后 get
                    # 使新 id 进度恒为 {}，段落号每次重命名必丢。
                    saved = progress.pop(article_id)
                    progress[new_article_id] = saved
                    atomic_write_text(
                        self._progress_file,
                        json.dumps(
                            progress, ensure_ascii=False, indent=2, sort_keys=True
                        ),
                    )
        except OSError:
            if pending_segment is None:
                current = self._read_progress().get(article_id)
                if isinstance(current, dict) and isinstance(
                    current.get("current_segment"), int
                ):
                    pending_segment = current["current_segment"]
            if pending_segment is not None:
                self._pending[new_article_id] = pending_segment
            return True
        if pending_segment is not None:
            self._pending[new_article_id] = pending_segment
            self.flush_pending()
        return True

    def _read_progress(self) -> dict[str, Any]:
        if not self._progress_file.exists():
            return {}
        try:
            data = bounded_json_loads(
                read_text_limited(self._progress_file, MAX_LOCAL_JSON_BYTES)
            )
        except (json.JSONDecodeError, FileTooLargeError, UnicodeDecodeError):
            quarantine_corrupt_file(self._progress_file)  # ADR-673
            return {}
        except OSError:
            return {}
        if isinstance(data, dict):
            return data
        quarantine_corrupt_file(self._progress_file)
        return {}
