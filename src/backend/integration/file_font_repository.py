from pathlib import Path

from ..models.dto.font_entry import FontEntry
from ..ports.font_repository import FontRepository
from ..utils.atomic_write import atomic_write_bytes
from ..utils.file_read import read_bytes_limited
from ..utils.logger import log_info


class FileFontRepository(FontRepository):
    """基于用户目录的字体资源仓储。

    字体文件统一存放在用户目录（含首次运行时种子复制的内置字体）。
    此仓储不调用 QFontDatabase（非线程安全），
    字体注册与 family name 解析由上层（Adapter）在主线程完成。

    删除由 Bridge.removeFont 在主线程同步执行，调用前已将
    FontLoader 切换到其它字体，旧文件不再被 Qt 引用，可安全 unlink。
    """

    _FONT_EXTENSIONS = {".ttf", ".otf"}
    # ADR-676：导入校验与落盘同口径——大小上限 + sfnt magic。
    # 旧实现只看后缀，假字体/空文件/64MiB 任意文件都报「添加
    # 成功」，选中后 FontLoader 静默回落，成功是假的。
    _MAX_FONT_BYTES = 64 * 1024 * 1024
    _FONT_MAGICS = {b"\x00\x01\x00\x00", b"true", b"typ1", b"OTTO", b"ttcf"}

    def __init__(
        self,
        user_dir: str | Path,
        bundled_dir: str | Path | None = None,
    ) -> None:
        self._user_dir = Path(user_dir).expanduser().resolve()
        self._bundled_names: set[str] = set()
        if bundled_dir:
            bd = Path(bundled_dir).expanduser().resolve()
            if bd.exists():
                self._bundled_names = {
                    p.name
                    for p in bd.iterdir()
                    if p.is_file() and p.suffix.lower() in self._FONT_EXTENSIONS
                }

    def list_fonts(self) -> list[FontEntry]:
        return self._scan_dir(self._user_dir)

    def get_font_path(self, name: str) -> str | None:
        for entry in self._scan_dir(self._user_dir):
            if entry.name == name:
                return entry.file_path
        return None

    def add_font(self, source_path: str) -> FontEntry:
        src = Path(source_path).expanduser().resolve()
        if not src.is_file():
            raise FileNotFoundError(f"字体文件不存在: {src}")
        if src.suffix.lower() not in self._FONT_EXTENSIONS:
            raise ValueError(f"不支持的字体格式: {src.suffix}")

        self._user_dir.mkdir(parents=True, exist_ok=True)
        dest = self._user_dir / src.name
        if dest.exists():
            raise FileExistsError(f"字体文件已存在: {dest.name}")

        data = read_bytes_limited(src, self._MAX_FONT_BYTES)
        if data[:4] not in self._FONT_MAGICS:
            raise ValueError("不是有效的字体文件（sfnt 头校验失败）")
        atomic_write_bytes(dest, data)
        log_info(f"[FileFontRepository] 字体文件已复制: {dest.name}")
        return FontEntry(
            name=dest.stem,
            file_path=str(dest),
            file_name=dest.name,
            is_bundled=False,
        )

    def remove_font(self, name: str) -> bool:
        """同步删除字体文件。调用前 Bridge 已将 FontLoader 切换到其它字体，
        旧文件不再被 Qt 引用，可安全 unlink。"""
        for entry in self._scan_dir(self._user_dir):
            if entry.name == name:
                path = Path(entry.file_path)
                if path.exists():
                    path.unlink()
                    log_info(f"[FileFontRepository] 字体已删除: {name}")
                    return True
        return False

    def _scan_dir(self, directory: Path) -> list[FontEntry]:
        if not directory.exists():
            return []
        entries: list[FontEntry] = []
        for path in sorted(directory.iterdir()):
            if path.is_file() and path.suffix.lower() in self._FONT_EXTENSIONS:
                entries.append(
                    FontEntry(
                        name=path.stem,
                        file_path=str(path),
                        file_name=path.name,
                        is_bundled=path.name in self._bundled_names,
                    )
                )
        return entries
