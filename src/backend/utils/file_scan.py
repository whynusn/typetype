"""本地文件目录扫描单点（ADR-686/695）。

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

ADR-695：主干身份再归一层——NFC + casefold。``Font.ttf``
与 ``font.otf``、NFC ``Café`` 与 NFD ``Cafe\u0301`` 在
Windows / macOS 文件系统上根本不能共存（大小写与规范化
不敏感），Linux 上手工拷入 / 同步来的双份旧口径却双双
入列：删 ``Font`` 后 ``font`` 以同名复活、导入 ``scheme``
覆盖不了 ``Scheme``、配置里存的名字改个大小写就查不到。
身份键统一走 ``stem_identity_key``，展示名保留胜出文件
的原主干。全角字母不折（``Ｆont`` 与 ``Font`` 在任何
文件系统上都是两个文件），与搜索折叠的 NFKC 刻意不同。
"""

import os
import unicodedata
from pathlib import Path

from .text_normalize import natural_sort_key


def _clean_suffixes(suffixes: object) -> frozenset[str] | None:
    if suffixes is None or isinstance(suffixes, (str, bytes)):
        return None
    try:
        items = list(suffixes)  # type: ignore[arg-type]
    except TypeError:
        return None
    cleaned = {
        item.lower()
        for item in items[:1024]
        if isinstance(item, str)
        and 1 < len(item) <= 32
        and item.startswith(".")
        and "/" not in item
        and "\\" not in item
        and "\x00" not in item
    }
    return frozenset(cleaned) or None


def stem_identity_key(stem: str) -> str:
    """文件主干身份键单点（ADR-695）：NFC + casefold。

    casefold 而非 lower：词尾 ``ς`` 与 ``σ``、``ß`` 与
    ``ss`` 同身份——比 NTFS/APFS 的简单大小写映射略宽，
    宁可把极罕见的同目录双份并成一份，也不让删除/覆盖
    后另一份以视觉同名复活。孤立代理（非法 UTF-8 文件名
    的 surrogateescape）NFC 原样保留、互不合并。
    """
    # ADR-723：非 str / 超长主干回空身份，不裸崩、不截断冒充。
    if not isinstance(stem, str) or len(stem) > 1024:
        return ""
    return unicodedata.normalize("NFC", stem).casefold()


def same_file(first: Path, second: Path) -> bool:
    """两路径是否指向同一文件（ADR-785）。

    大小写不敏感文件系统（APFS/NTFS）上 ``Scheme.TXT`` 与
    ``Scheme.txt`` 是同一目录项的两个拼写：字符串不等、
    ``resolve()`` 也不归一大小写。变体清理 / 重命名碰撞
    判定只比字符串会把刚写入的目标自己删掉、或把只改
    自己大小写的重命名误判为与他人碰撞。任一路径不存在
    回 False（不存在即不是同一文件）。
    """
    try:
        return os.path.samefile(first, second)
    except OSError:
        return False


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

    ADR-723：directory 只认 str / Path；suffixes 整串拒绝
    （".txt" 逐字匹配会误命中 b.t / noext），generator 只
    消费一遍物化，条目须带点有界；recursive 只认真 True。
    """
    if isinstance(directory, str) and directory and len(directory) <= 4096:
        directory = Path(directory)
    if not isinstance(directory, Path) or "\x00" in str(directory):
        return []
    cleaned = _clean_suffixes(suffixes)
    if cleaned is None:
        return []
    try:
        if not directory.exists():
            return []
    except OSError:
        return []
    candidates = directory.rglob("*") if recursive is True else directory.iterdir()
    result: list[Path] = []
    try:
        for index, candidate in enumerate(candidates):
            if index >= 200_000:
                break
            if candidate.suffix.lower() in cleaned:
                result.append(candidate)
    except OSError:
        return result
    return result


def dedupe_by_stem(paths: list[Path]) -> list[Path]:
    """按文件主干去重：规范小写扩展名优先，其次文件名序。

    返回按文件名自然序（ADR-692）排序的胜出路径列表——
    字体/字提示列表即此序；胜出规则本身（同主干谁留）仍
    是文件名码点序，保证身份确定性不随展示序漂移。
    """
    # ADR-723：paths 整串 / 容器毒化不逐字迭代、不裸崩；
    # 条目只认 str / Path，非法条目丢弃，generator 消费一遍。
    if paths is None or isinstance(paths, (str, bytes, dict)):
        return []
    try:
        raw_items = list(paths)  # type: ignore[arg-type]
    except TypeError:
        return []
    cleaned_paths = [
        item if isinstance(item, Path) else Path(item)
        for item in raw_items[:200_000]
        if isinstance(item, Path)
        or (isinstance(item, str) and item and len(item) <= 4096 and "\x00" not in item)
    ]
    winners: dict[str, Path] = {}
    for path in sorted(
        cleaned_paths,
        key=lambda p: (
            stem_identity_key(p.stem),
            p.suffix != p.suffix.lower(),
            unicodedata.normalize("NFC", p.stem) != p.stem,
            p.name,
        ),
    ):
        winners.setdefault(stem_identity_key(path.stem), path)
    return sorted(winners.values(), key=lambda p: natural_sort_key(p.name))
