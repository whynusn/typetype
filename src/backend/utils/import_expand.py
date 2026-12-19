"""拖放/粘贴导入分类与文件夹展开单点（ADR-858）。

ADR-841–857 的导入线全程只看扩展名：拖入/复制一个装满
文本的文件夹会被 entered 拒绝或静默忽略，用户只能先在
文件管理器里全选文件再拖。本模块是分类口径的单一事实
源（此前 QML 正则、剪贴板用例后缀表、桥接封顶各一份）：
file: URL 列表 → [(kind, urls)] 分组，目录判定先于后缀
（名为 x.txt 的文件夹展开而不是误收成文本预览报错），
文件夹递归展开收集可认文件，与直拖文件合并后统一封顶。

展开口径（entered 是同步判定，预算必须有界）：
- 封顶与既有分类一致：文本至多 20 个进导入队列
  （ADR-856）、字体单次入库至多 100 个（ADR-844）、
  快照批量干跑预览至多 20 个（ADR-860，此前只取
  第一个、其余静默丢弃）。
- 扫描预算：全部文件夹合计至多看 4096 个目录项、
  向下至多 4 层子目录；三组封顶全满即早停。拖一个
  巨型目录不会冻结 UI，角标只报实际收下的个数。
- 夹内排序：深度优先 + 相对路径自然序（本地长文库
  ADR-692 同口径），第 2 章排在第 10 章前、浅层在前；
  顶层保持用户拖放/复制的排列序，展开内容占文件夹
  在队列中的位置。
- 夹内跳过隐藏项（.git 之类不是用户要导入的文本，
  cache_quota 同口径）与符号链接（不跟随链接目录防
  环与越界，长文库同口径）；不可读子目录静默跳过。
  顶层是用户明确拖入/复制的：符号链接跟随判定、
  隐藏文件夹照常展开（只跳它里面的隐藏项）。
- 去重：展开收下的文件与已收下的同路径只收一份
  （文件夹 + 夹内文件一起拖不重复预览）；直拖文件
  本身不去重——同文件给两次是两个队列项（ADR-856
  既有口径不变）。
- 不存在的路径按后缀照收（拖放源与松手之间文件被
  移走时预览报错推进，与 ADR-857 之前一致）；存在
  但既非普通文件也非目录（FIFO/设备）不收。
"""

import os
import stat
from pathlib import Path
from urllib.parse import unquote, urlparse

from .text_normalize import natural_sort_key

# kind → 后缀表（与导入对话框过滤器同口径，ADR-847/848）。
IMPORT_KIND_SUFFIXES = {
    "text": (".txt", ".md", ".markdown"),
    "font": (".ttf", ".otf", ".ttc"),
    "snapshot": (".json",),
}
# kind → 单次收下上限（ADR-844/845/856）。
IMPORT_KIND_CAPS = {"text": 20, "font": 100, "snapshot": 20}
# 输入条数上限（ADR-859 由 64 抬到 192）：字体单次
# 封顶 100，直拖/命令行给 100 个字体时输入面不能先
# 截到 64；192 覆盖三类封顶和（140，ADR-860 快照
# 封顶 20）加文件夹余量，
# entered 同步 stat 有界、扫盘预算另有封顶。
_MAX_INPUT_URLS = 192
_MAX_SCAN_ENTRIES = 4096
_MAX_DEPTH = 4


def file_url_to_path(url: object) -> str:
    """file:// URL → 本地路径；不认回空串。

    unquote 还原、Windows 盘符/UNC 口径与桥接拖放
    _dropped_file_path、剪贴板 _clipboard_file_path 一致。
    """
    if not isinstance(url, str) or not url:
        return ""
    parsed = urlparse(url)
    if parsed.scheme.lower() != "file":
        return ""
    file_path = unquote(parsed.path)
    if parsed.netloc and parsed.netloc.lower() != "localhost":
        file_path = f"//{parsed.netloc}{file_path}"
    elif len(file_path) >= 3 and file_path[0] == "/" and file_path[2] == ":":
        file_path = file_path[1:]
    return file_path


def _kind_for_name(name: str) -> str:
    lowered = name.lower()
    for kind, suffixes in IMPORT_KIND_SUFFIXES.items():
        if lowered.endswith(suffixes):
            return kind
    return ""


def _expand_folder(root: Path, budget: list[int]) -> list[tuple[str, str]]:
    """展开一个文件夹 → [(kind, file_url)]（排序后、未封顶）。

    budget 是单元素列表作可变计数器：全部文件夹共享
    4096 个目录项预算，看完即停、回已收集部分。
    """
    found: list[tuple[int, tuple, str, str]] = []
    stack: list[tuple[Path, int]] = [(root, 0)]
    while stack and budget[0] > 0:
        directory, depth = stack.pop()
        try:
            entries = list(os.scandir(directory))
        except OSError:
            continue
        for entry in entries:
            if budget[0] <= 0:
                break
            budget[0] -= 1
            if entry.name.startswith("."):
                continue
            try:
                if entry.is_symlink():
                    continue
                if entry.is_dir(follow_symlinks=False):
                    if depth < _MAX_DEPTH:
                        stack.append((Path(entry.path), depth + 1))
                    continue
                if not entry.is_file(follow_symlinks=False):
                    continue
            except OSError:
                continue
            kind = _kind_for_name(entry.name)
            if not kind:
                continue
            path = Path(entry.path)
            try:
                rel = path.relative_to(root).as_posix()
            except ValueError:
                rel = entry.name
            found.append((depth, natural_sort_key(rel), kind, path.as_uri()))
    found.sort(key=lambda item: (item[0], item[1]))
    return [(kind, url) for _depth, _key, kind, url in found]


def classify_import_urls(urls: object) -> list[tuple[str, list[str]]]:
    """file: URL 列表 → [(kind, urls)] 分组（文件夹展开）。

    组序按各类型首次出现序、组内保持用户排列序（展开
    内容占文件夹的位置、夹内深度+自然序）。无可认文件
    回 []。只分类与扫目录、不读文件内容——路由与成败
    承接在 QML/桥接既有拖放路上。
    """
    if not isinstance(urls, (list, tuple)):
        return []
    groups: dict[str, list[str]] = {}
    accepted_paths: set[str] = set()
    budget = [_MAX_SCAN_ENTRIES]

    def accept(kind: str, url: str, *, expanded: bool) -> None:
        bucket = groups.setdefault(kind, [])
        if len(bucket) >= IMPORT_KIND_CAPS[kind]:
            return
        path_key = os.path.normcase(os.path.abspath(file_url_to_path(url) or url))
        if expanded and path_key in accepted_paths:
            return
        accepted_paths.add(path_key)
        bucket.append(url)

    def all_full() -> bool:
        return all(
            len(groups.get(kind, [])) >= cap for kind, cap in IMPORT_KIND_CAPS.items()
        )

    for url in urls[:_MAX_INPUT_URLS]:
        if all_full():
            break
        if not isinstance(url, str) or not url:
            continue
        path = file_url_to_path(url)
        if not path:
            continue
        try:
            mode = os.stat(path).st_mode
        except OSError:
            mode = None
        if mode is not None and stat.S_ISDIR(mode):
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_folder(Path(path), budget):
                accept(kind, expanded_url, expanded=True)
                if all_full():
                    break
            continue
        if mode is not None and not stat.S_ISREG(mode):
            continue
        kind = _kind_for_name(path)
        if kind:
            accept(kind, url, expanded=False)
    return [(kind, bucket) for kind, bucket in groups.items() if bucket]
