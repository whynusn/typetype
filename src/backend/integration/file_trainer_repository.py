import json
import re
from pathlib import Path
from typing import Any

from ..models.dto.trainer import TrainerCatalogItem, TrainerLexicon
from ..ports.trainer_repository import TrainerRepository
from ..utils.atomic_write import atomic_write_text
from ..utils.file_lock import sidecar_lock
from ..utils.file_read import (
    MAX_LOCAL_JSON_BYTES,
    MAX_LOCAL_TEXT_BYTES,
    FileTooLargeError,
    decode_local_text,
    read_bytes_limited,
    read_text_limited,
)
from ..utils.file_scan import dedupe_by_stem, paths_with_suffixes
from ..utils.quarantine import quarantine_corrupt_file
from ..utils.safe_json import bounded_json_loads

# ADR-677：词库物化条目上限。32 MiB 字节上限（ADR-664）挡不住
# 放大：variable 模式逐字拆成单字 str 对象（GB18030 构造实测
# ~35x RSS，外推 32 MiB 文件 ~1.1 GiB），fixed 模式满屏单字行
# 同理（每行一个 str 对象）。条目 = fixed 的行数 / variable 的
# 总字数，统一封顶；真实词库（字表 / 词表）在万级量级，
# 100 万条目留足余量。超限抛 ValueError 走既有失败信号；
# 列表计数与预览不物化条目，不受此限（见 list_trainers /
# load_preview）。
MAX_TRAINER_ITEMS = 1_000_000

# 预览只供卡片展示（QML 截 1000 字），回程与缓存封顶 4000 字，
# 不再把整库拼回字符串进 50 条只限条数的缓存（ADR-677）。
MAX_TRAINER_PREVIEW_CHARS = 4000


class FileTrainerRepository(TrainerRepository):
    """基于 TypeSunny 练单器 txt 目录的词库仓储。"""

    PROGRESS_FILENAME = ".typetype_trainer_progress.json"

    def __init__(
        self,
        trainer_dir: str | Path,
        progress_filename: str = PROGRESS_FILENAME,
    ) -> None:
        self._trainer_dir = Path(trainer_dir).expanduser().resolve()
        self._progress_file = self._trainer_dir / progress_filename
        # ADR-684：落盘失败暂存（trainer_id -> 段号）。只存本实例
        # 意图改动，重试时锁内读盘合并，他方进度不被覆盖。
        self._pending: dict[str, int] = {}

    def list_trainers(self) -> list[TrainerCatalogItem]:
        trainers: list[TrainerCatalogItem] = []
        for path in self._trainer_paths():
            try:
                # ADR-677：计数只扫描不物化行列表，超大词库仍
                # 出现在列表里（载入时才报超限），列表页不被
                # 单个大文件拖死。
                entry_count = self._count_non_empty_lines(self._read_text(path))
                stat = path.stat()
            except (OSError, UnicodeDecodeError):
                continue
            trainers.append(
                TrainerCatalogItem(
                    trainer_id=path.stem,
                    title=self._display_name(path.stem),
                    path=str(path.resolve()),
                    entry_count=entry_count,
                    modified_timestamp=stat.st_mtime,
                )
            )
        return trainers

    def load_lexicon(self, trainer_id: str, group_size: int) -> TrainerLexicon:
        if group_size <= 0:
            raise ValueError("group_size must be greater than 0")

        path = self._path_for_trainer(trainer_id)
        if path is None:
            raise FileNotFoundError(f"unknown trainer: {trainer_id}")

        lines = self._non_empty_lines(self._read_text(path))
        groups, mode = self._build_groups(lines, group_size)
        return TrainerLexicon(
            trainer_id=path.stem,
            title=self._display_name(path.stem),
            mode=mode,
            groups=groups,
            group_size=group_size,
        )

    def load_preview(
        self, trainer_id: str, max_chars: int = MAX_TRAINER_PREVIEW_CHARS
    ) -> str:
        """预览文本：与旧「全量载入再拼回」同口径，但只拼前
        max_chars 字且不物化条目（ADR-677）。variable 模式逐行
        strip、fixed 模式保留原行，均以换行连接非空行；超大
        词库预览照常可用，条目上限只管真正载入练习。"""
        path = self._path_for_trainer(trainer_id)
        if path is None:
            raise FileNotFoundError(f"unknown trainer: {trainer_id}")
        text = self._read_text(path)
        lines = self._iter_non_empty_lines(text)
        first = next(lines, None)
        if first is None:
            return ""
        # 模式判定需要全文件最长行（与 _build_groups 同口径）；
        # 扫描只产出瞬时行切片，不保留条目。
        max_line_len = len(first)
        rest: list[str] = []
        rest_chars = len(first)
        for line in lines:
            max_line_len = max(max_line_len, len(line))
            if rest_chars <= max_chars:
                rest.append(line)
                rest_chars += len(line) + 1
        first_stripped = first.lstrip()
        variable = bool(
            first_stripped
            and not re.match(r"[A-Za-z]", first_stripped[0])
            and max_line_len > 4
        )
        parts: list[str] = []
        total = 0
        for line in [first, *rest]:
            piece = line.strip() if variable else line
            if total >= max_chars:
                break
            if total + len(piece) > max_chars:
                parts.append(piece[: max_chars - total])
                break
            parts.append(piece)
            total += len(piece) + 1
        return "\n".join(parts)[:max_chars]

    def save_current_segment(self, trainer_id: str, segment_index: int) -> bool:
        # ADR-684：先记暂存再落盘，OSError 降级返回 False 不抛穿
        # 调用方（此前靠 service 吞错、腾出磁盘也补不回）。
        self._pending[trainer_id] = segment_index
        return self.flush_pending()

    def flush_pending(self) -> bool:
        """重试暂存段号落盘（ADR-684）；无暂存视为已落盘。"""
        if not self._pending:
            return True
        try:
            self._trainer_dir.mkdir(parents=True, exist_ok=True)
            # ADR-679：读-改-写全程持旁路锁，他方进度不被覆盖
            with sidecar_lock(self._progress_file):
                progress = self._read_progress()
                for trainer_id, segment_index in self._pending.items():
                    progress[trainer_id] = {"current_segment": segment_index}
                atomic_write_text(
                    self._progress_file,
                    json.dumps(progress, ensure_ascii=False, indent=2, sort_keys=True),
                )
        except OSError:
            return False
        self._pending = {}
        return True

    def load_current_segment(self, trainer_id: str) -> int | None:
        if trainer_id in self._pending:  # ADR-684：读含暂存
            return self._pending[trainer_id]
        trainer_progress = self._read_progress().get(trainer_id)
        if not isinstance(trainer_progress, dict):
            return None
        segment_index = trainer_progress.get("current_segment")
        if isinstance(segment_index, int):
            return segment_index
        return None

    def _trainer_paths(self) -> list[Path]:
        # ADR-686：大小写不敏感扫描（.TXT 词库不再隐形）+
        # 同主干去重（trainer_id 是主干，双份会同 id 撞车）。
        paths = dedupe_by_stem(
            [
                path
                for path in paths_with_suffixes(self._trainer_dir, {".txt"})
                if path.is_file() and not path.is_symlink()
            ]
        )
        return sorted(paths, key=lambda path: self._natural_key(path.name))

    def _path_for_trainer(self, trainer_id: str) -> Path | None:
        for path in self._trainer_paths():
            if path.stem == trainer_id:
                return path
        return None

    def _read_text(self, path: Path) -> str:
        # ADR-664：目录列表逐个全量读，单个大文件即可拖死列表。
        content = read_bytes_limited(path, MAX_LOCAL_TEXT_BYTES)
        # ADR-688：编码口径单点（BOM 嗅探 → utf-8 → gb18030），
        # UTF-16 词表不再列表隐形。
        return decode_local_text(content)

    def _iter_non_empty_lines(self, text: str):
        normalized = text.strip().replace("\r", "")
        for match in re.finditer(r"[^\n]+", normalized):
            line = match.group()
            if line.strip():
                yield line

    def _count_non_empty_lines(self, text: str) -> int:
        return sum(1 for _ in self._iter_non_empty_lines(text))

    def _non_empty_lines(self, text: str) -> list[str]:
        lines: list[str] = []
        for line in self._iter_non_empty_lines(text):
            lines.append(line)
            if len(lines) > MAX_TRAINER_ITEMS:
                raise ValueError(
                    f"trainer lexicon exceeds {MAX_TRAINER_ITEMS} entries (ADR-677)"
                )
        return lines

    def _build_groups(
        self,
        lines: list[str],
        group_size: int,
    ) -> tuple[tuple[tuple[str, ...], ...], str]:
        if not lines:
            return ((), "fixed")

        max_line_len = max(len(line) for line in lines)
        first_line = lines[0].lstrip()
        if first_line and not re.match(r"[A-Za-z]", first_line[0]) and max_line_len > 4:
            # ADR-677：逐字物化前先数总字数，超限拒绝而非先
            # 造出百万级单字对象再说。
            total_chars = sum(len(line.strip()) for line in lines)
            if total_chars > MAX_TRAINER_ITEMS:
                raise ValueError(
                    f"trainer lexicon exceeds {MAX_TRAINER_ITEMS} entries (ADR-677)"
                )
            return tuple(tuple(line.strip()) for line in lines), "variable"

        groups = [
            tuple(lines[index : index + group_size])
            for index in range(0, len(lines), group_size)
        ]
        return tuple(groups), "fixed"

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

    def _display_name(self, stem: str) -> str:
        return re.sub(r"^\d+\.\s*", "", stem)

    def _natural_key(self, name: str) -> tuple[tuple[int, int | str], ...]:
        parts = re.split(r"(\d+)", name.lower())
        key: list[tuple[int, int | str]] = []
        for part in parts:
            if part.isdigit():
                key.append((0, int(part)))
            else:
                key.append((1, part))
        return tuple(key)
