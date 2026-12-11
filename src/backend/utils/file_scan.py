"""本地文件目录扫描单点（ADR-686）。

扩展名匹配大小写不敏感：``Path.glob("*.txt")`` 在 Linux 上
区分大小写，用户从 Windows / 网盘带来的 ``.TXT`` / ``.TTF``
文件会被整目录扫描漏掉——导入报成功、列表里却不存在。
Windows / macOS 的 glob 又不区分大小写，同一目录在不同
平台可见集不同。统一改走 iterdir / rglob 后按
``suffix.lower()`` 过滤，三平台同口径。

同名身份去重：字体 / 字提示 / 练单器的身份键都是文件主干
（stem），``A.ttf`` 与 ``A.otf``、``Dup.txt`` 与 ``Dup.TXT``
是同一身份的两个文件。列表若都展示，选中 / 删除只作用于
其中一个，另一个会「复活」成同名条目。去重保留规范小写
扩展名优先，其次文件名序，保证确定性。
"""

from pathlib import Path

from .text_normalize import natural_sort_key


def paths_with_suffixes(
    directory: Path,
    suffixes: set[str] | frozenset[str],
    *,
    recursive: bool = False,
) -> list[Path]:
    """目录内扩展名（大小写不敏感）命中的全部路径。

    只做扩展名过滤，不判 is_file / 符号链接——各仓储的既有
    口径不同（字体跟随链接、文本仓储排除链接），由调用方
    继续过滤。目录不存在回空列表。
    """
    if not directory.exists():
        return []
    candidates = directory.rglob("*") if recursive else directory.iterdir()
    return [p for p in candidates if p.suffix.lower() in suffixes]


def dedupe_by_stem(paths: list[Path]) -> list[Path]:
    """按文件主干去重：规范小写扩展名优先，其次文件名序。

    返回按文件名自然序（ADR-692）排序的胜出路径列表——
    字体/字提示列表即此序；胜出规则本身（同主干谁留）仍
    是文件名码点序，保证身份确定性不随展示序漂移。
    """
    winners: dict[str, Path] = {}
    for path in sorted(
        paths, key=lambda p: (p.stem, p.suffix != p.suffix.lower(), p.name)
    ):
        winners.setdefault(path.stem, path)
    return sorted(winners.values(), key=lambda p: natural_sort_key(p.name))
