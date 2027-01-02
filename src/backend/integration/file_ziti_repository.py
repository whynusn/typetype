from pathlib import Path

from ..models.dto.ziti import ZitiScheme, ZitiSchemeData
from ..ports.ziti_repository import ZitiRepository
from ..utils.atomic_write import atomic_write_bytes
from ..utils.file_read import (
    MAX_LOCAL_TEXT_BYTES,
    decode_local_text,
    read_bytes_limited,
)
from ..utils.file_scan import (
    dedupe_by_stem,
    paths_with_suffixes,
    same_file,
    stem_identity_key,
)
from ..utils.text_normalize import normalize_text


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
        self._scheme_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        # ADR-686：落盘名规范化为小写 .txt——旧实现保留源名，
        # Scheme.TXT 导入报成功却被 *.txt 扫描漏掉、列表与载入
        # 都找不到；同主干的大小写变体一并清理，覆盖语义唯一。
        # ADR-695：落盘主干规范化 NFC（NFD 源名不再制造
        # 视觉同名双份），同身份变体（大小写/NFD）一并清理，
        # 覆盖语义唯一。
        target = self._scheme_dir / f"{normalize_text(source.stem)}.txt"
        if source != target:
            atomic_write_bytes(target, raw, mode=0o600)
        for variant in paths_with_suffixes(self._scheme_dir, {".txt"}):
            if stem_identity_key(variant.stem) != stem_identity_key(source.stem):
                continue
            if variant == target:
                continue
            if same_file(variant, target):
                # ADR-785：大小写不敏感文件系统上变体与目标是
                # 同一目录项的两个拼写——旧口径只比字符串，
                # 清理把刚写入的方案自己删掉，导入报成功却
                # 载入 FileNotFound。只把目录项大小写订正为
                # 规范名，不删文件。
                try:
                    variant.replace(target)
                except OSError:
                    pass
                continue
            try:
                variant.unlink()
            except OSError:
                pass  # 去重偏好 .txt，残留变体不遮蔽新方案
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
        # ADR-686：大小写不敏感扫描（.TXT 同样可见）+ 同主干去重。
        return dedupe_by_stem(
            [
                path
                for path in paths_with_suffixes(self._scheme_dir, {".txt"})
                if path.is_file() and not path.is_symlink()
            ]
        )

    def _path_for_scheme(self, name: str) -> Path | None:
        # ADR-695：按主干身份键查（大小写/NFC-NFD 不敏感）。
        key = stem_identity_key(name)
        for path in self._scheme_paths():
            if stem_identity_key(path.stem) == key:
                return path
        return None

    def _read_text(self, path: Path) -> str:
        return self._decode(read_bytes_limited(path, MAX_LOCAL_TEXT_BYTES))

    @staticmethod
    def _decode(content: bytes) -> str:
        # ADR-688：编码口径单点，UTF-16 方案可导入/可见。
        return decode_local_text(content)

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
