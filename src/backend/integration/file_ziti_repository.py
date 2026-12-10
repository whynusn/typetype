from pathlib import Path

from ..models.dto.ziti import ZitiScheme, ZitiSchemeData
from ..ports.ziti_repository import ZitiRepository
from ..utils.atomic_write import atomic_write_bytes
from ..utils.file_read import MAX_LOCAL_TEXT_BYTES, read_bytes_limited


class FileZitiRepository(ZitiRepository):
    """基于目录内 txt 文件的字提示方案仓储。"""

    def __init__(self, scheme_dir: str | Path) -> None:
        self._scheme_dir = Path(scheme_dir).expanduser().resolve()

    def list_schemes(self) -> list[ZitiScheme]:
        schemes: list[ZitiScheme] = []
        for path in self._scheme_paths():
            try:
                hints = self._parse_hints(self._read_text(path))
            except (OSError, UnicodeDecodeError):
                # ADR-664：单个超限 / 不可读方案跳过，不拖死列表
                # （与练单器 list_trainers 同口径）。
                continue
            schemes.append(ZitiScheme(name=path.stem, entry_count=len(hints)))
        return schemes

    def import_scheme(self, source_path: str) -> str:
        """导入一个字提示方案到用户目录，并返回方案名称（ADR-149）。
        校验：文件存在、后缀 .txt、至少一条有效提示（汉字<Tab>提示）；
        同名已存在时覆盖；源文件已在方案目录时不重复复制。"""
        source = Path(source_path).expanduser().resolve()
        if not source.is_file():
            raise FileNotFoundError("字提示文件不存在")
        if source.suffix.lower() != ".txt":
            raise ValueError("字提示方案必须是 .txt 文件")
        # ADR-676：校验即落盘——写已读字节，不再重读源文件
        # （旧实现校验读与复制读两次，内容可不一致）。
        raw = read_bytes_limited(source, MAX_LOCAL_TEXT_BYTES)
        hints = self._parse_hints(self._decode(raw))
        if not hints:
            raise ValueError(
                "文件中没有找到有效的字提示数据（格式应为：汉字<Tab>提示）"
            )
        self._scheme_dir.mkdir(parents=True, exist_ok=True)
        target = self._scheme_dir / source.name
        if source != target:
            atomic_write_bytes(target, raw)
        return target.stem

    def load_scheme(self, name: str) -> ZitiSchemeData:
        path = self._path_for_scheme(name)
        if path is None:
            raise FileNotFoundError(f"unknown ziti scheme: {name}")
        hints = self._parse_hints(self._read_text(path))
        return ZitiSchemeData(
            scheme=ZitiScheme(name=path.stem, entry_count=len(hints)),
            hints=hints,
        )

    def _scheme_paths(self) -> list[Path]:
        if not self._scheme_dir.exists():
            return []
        return sorted(
            [
                path
                for path in self._scheme_dir.glob("*.txt")
                if path.is_file() and not path.is_symlink()
            ],
            key=lambda path: path.name,
        )

    def _path_for_scheme(self, name: str) -> Path | None:
        for path in self._scheme_paths():
            if path.stem == name:
                return path
        return None

    def _read_text(self, path: Path) -> str:
        return self._decode(read_bytes_limited(path, MAX_LOCAL_TEXT_BYTES))

    @staticmethod
    def _decode(content: bytes) -> str:
        try:
            return content.decode("utf-8-sig")
        except UnicodeDecodeError:
            return content.decode("gb18030")

    def _parse_hints(self, text: str) -> dict[str, str]:
        hints: dict[str, str] = {}
        for raw_line in text.splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "\t" not in line:
                continue
            char, hint = line.split("\t", 1)
            char = char.strip().lstrip("\ufeff")
            hint = hint.strip()
            # ADR-676：单字字典口径——多字键永远查不到（死
            # 数据）、超长 hint 是物化面；不合口径的行不入库，
            # 全不合则导入按「无有效提示」拒绝。重复键后覆盖
            # 前（既定语义，保留）。
            if len(char) == 1 and hint and len(hint) <= 64:
                hints[char] = hint
        return hints
