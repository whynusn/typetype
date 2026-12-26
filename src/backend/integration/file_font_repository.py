from pathlib import Path

from ..models.dto.font_entry import FontEntry
from ..ports.font_repository import FontRepository
from ..utils.atomic_write import atomic_write_bytes
from ..utils.file_read import read_bytes_limited
from ..utils.file_scan import dedupe_by_stem, paths_with_suffixes, stem_identity_key
from ..utils.logger import log_info


class FileFontRepository(FontRepository):
    """基于用户目录的字体资源仓储。

    字体文件统一存放在用户目录（含首次运行时种子复制的内置字体）。
    此仓储不调用 QFontDatabase（非线程安全），
    字体注册与 family name 解析由上层（Adapter）在主线程完成。

    删除由 Bridge.removeFont 在主线程同步执行，调用前已将
    FontLoader 切换到其它字体，旧文件不再被 Qt 引用，可安全 unlink。
    """

    _FONT_EXTENSIONS = {
        ".ttf",
        ".otf",
        ".ttc",
    }  # ADR-848：.ttc 集合字体（魔数 ttcf 本就在白名单）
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
        # ADR-695：内置判定按主干身份键——手工拷回的大小写/
        # NFD 变体仍是那份内置字体，不因改名变可删的自有字体。
        self._bundled_keys: set[str] = set()
        if bundled_dir:
            bd = Path(bundled_dir).expanduser().resolve()
            self._bundled_keys = {
                stem_identity_key(p.stem)
                for p in paths_with_suffixes(bd, self._FONT_EXTENSIONS)
                if p.is_file()
            }

    def list_fonts(self) -> list[FontEntry]:
        return self._scan_dir(self._user_dir)

    def get_font_path(self, name: str) -> str | None:
        # ADR-695：按主干身份键查——配置里存的名字与盘上
        # 文件只差大小写/NFC-NFD 时仍找得到。
        key = stem_identity_key(name)
        for entry in self._scan_dir(self._user_dir):
            if stem_identity_key(entry.name) == key:
                return entry.file_path
        return None

    def add_font(self, source_path: str) -> FontEntry:
        src = Path(source_path).expanduser().resolve()
        if not src.is_file():
            raise FileNotFoundError(f"字体文件不存在: {src}")
        if src.suffix.lower() not in self._FONT_EXTENSIONS:
            raise ValueError(f"不支持的字体格式: {src.suffix}")

        self._user_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        dest = self._user_dir / src.name
        # ADR-686：字体身份键是主干名，A.otf 与既有 A.ttf 是同一
        # 身份——只查同名文件会放行双份同名条目，删一个另一个复活。
        if dest.exists() or any(
            stem_identity_key(p.stem) == stem_identity_key(src.stem)
            for p in paths_with_suffixes(self._user_dir, self._FONT_EXTENSIONS)
            if p.is_file()
        ):
            raise FileExistsError(f"字体文件已存在: {dest.name}")

        data = read_bytes_limited(src, self._MAX_FONT_BYTES)
        if data[:4] not in self._FONT_MAGICS:
            raise ValueError("不是有效的字体文件（sfnt 头校验失败）")
        atomic_write_bytes(dest, data, mode=0o600)
        log_info(f"[FileFontRepository] 字体文件已复制: {dest.name}")
        return FontEntry(
            name=dest.stem,
            file_path=str(dest),
            file_name=dest.name,
            is_bundled=False,
        )

    def remove_font(self, name: str) -> bool:
        """同步删除字体文件。调用前 Bridge 已将 FontLoader 切换到其它字体，
        旧文件不再被 Qt 引用，可安全 unlink。

        ADR-686：同主干的全部文件（A.ttf + A.otf 等手工拷入的
        双份）一并删除，只删列表胜出的一份会让另一份以同名复活。
        """
        paths = [
            p
            for p in paths_with_suffixes(self._user_dir, self._FONT_EXTENSIONS)
            if stem_identity_key(p.stem) == stem_identity_key(name) and p.is_file()
        ]
        deleted = 0
        for path in paths:
            if not path.exists():
                continue
            try:
                path.unlink()
            except FileNotFoundError:
                continue  # 扫描与删除之间已消失，不算本次删除
            deleted += 1
        if not deleted:
            return False
        log_info(f"[FileFontRepository] 字体已删除: {name}")
        return True

    def _scan_dir(self, directory: Path) -> list[FontEntry]:
        # ADR-686：同主干双份只展示一份（身份键唯一），胜出规则
        # 见 utils.file_scan.dedupe_by_stem。
        paths = dedupe_by_stem(
            [
                p
                for p in paths_with_suffixes(directory, self._FONT_EXTENSIONS)
                if p.is_file()
            ]
        )
        return [
            FontEntry(
                name=path.stem,
                file_path=str(path),
                file_name=path.name,
                is_bundled=stem_identity_key(path.stem) in self._bundled_keys,
            )
            for path in paths
        ]
