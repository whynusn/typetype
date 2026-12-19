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

压缩包展开（ADR-865）：.zip 与文件夹同口径——包内
可认文件（文本/字体/快照）展开进同一分组封顶，下游
预览/入库/干跑零改动。成员不是本地文件，分类时把
收下的成员解压到系统临时目录的缓存子目录（按包的
绝对路径+修改时间+大小作键，拖放 entered/dropped
与重复拖入复用同一份，不重复解压），回包是解压后
文件的 file: URL。entered 是同步判定，解压预算有
界：成员扫描共用 4096 目录项预算、深度同文件夹
（至多 4 层子目录）、隐藏项/符号链接成员/加密成员
跳过、嵌套 .zip 不递归；单成员与单包解压总量各封
顶 64MiB（声明大小先筛、流式解压再数实际字节，
防 zip 炸弹），超限成员跳过、角标只报实际收下。
成员路径逐段校验（绝对路径/``..``/空段拒绝），解压
目标恒在缓存目录内。缓存子目录 7 天未用在下次解压
时顺手清掉。坏包/空包（无可认成员）回无组，拖放
拒绝、命令行明说，不弹空预览。
"""

import hashlib
import os
import shutil
import stat
import tempfile
import time
import zipfile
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
# 压缩包后缀（ADR-865）：只认 .zip（stdlib zipfile
# 零依赖；.7z/.rar 无 stdlib 解码，不引入新依赖）。
ARCHIVE_SUFFIXES = (".zip",)
_MAX_ZIP_MEMBER_BYTES = 64 * 1024 * 1024
_MAX_ZIP_TOTAL_BYTES = 64 * 1024 * 1024
_ZIP_CACHE_MAX_AGE = 7 * 24 * 3600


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


def _zip_member_name(info: zipfile.ZipInfo) -> str:
    """成员名还原：无 UTF-8 标记的旧包按 GBK 试解。

    zipfile 对无标记成员按 cp437 解码，中文 Windows
    打包工具写的 GBK 文件名会变乱码；能按 GBK 还原
    就用还原名（预览里看到的才是原名），还原失败
    保留 zipfile 的解码结果。
    """
    name = info.filename
    if info.flag_bits & 0x800:
        return name
    try:
        return name.encode("cp437").decode("gbk")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return name


def _zip_member_rel(name: str) -> tuple[str, ...] | None:
    """成员名 → 安全相对路径段，不合口径回 None。

    绝对路径、``..``、空段、隐藏段（含 __MACOSX 的
    ``._`` 资源叉）一律拒绝；深度与文件夹同口径
    （至多 4 层子目录）。
    """
    normalized = name.replace("\\", "/")
    if normalized.startswith("/") or normalized.endswith("/"):
        return None
    parts = tuple(normalized.split("/"))
    if len(parts) - 1 > _MAX_DEPTH:
        return None
    for part in parts:
        if not part or part in (".", "..") or part.startswith("."):
            return None
    return parts


def _zip_cache_dir(archive: Path) -> Path | None:
    """压缩包解压缓存目录（路径+mtime+大小作键）。"""
    try:
        info = archive.stat()
    except OSError:
        return None
    key_source = f"{archive.resolve()}|{info.st_mtime_ns}|{info.st_size}"
    key = hashlib.sha256(key_source.encode("utf-8")).hexdigest()[:32]
    return Path(tempfile.gettempdir()) / "typetype-import-zip" / key


def _prune_zip_cache(root: Path) -> None:
    """顺手清 7 天未用的解压缓存（有界、失败静默）。"""
    try:
        entries = list(root.iterdir())[:256]
    except OSError:
        return
    cutoff = time.time() - _ZIP_CACHE_MAX_AGE
    for entry in entries:
        try:
            if entry.is_dir() and entry.stat().st_mtime < cutoff:
                shutil.rmtree(entry, ignore_errors=True)
        except OSError:
            continue


def _expand_zip(archive: Path, budget: list[int]) -> list[tuple[str, str]]:
    """展开一个 .zip → [(kind, file_url)]（排序后、未封顶）。

    收下的成员解压到缓存目录（同包复用）；坏包、加密
    成员、超限成员静默跳过，与文件夹展开同口径。
    """
    cache = _zip_cache_dir(archive)
    if cache is None:
        return []
    marker = cache / ".complete"
    if marker.is_file():
        try:
            os.utime(cache)
        except OSError:
            pass
        found = []
        for path in cache.rglob("*"):
            if path.is_file() and path != marker:
                kind = _kind_for_name(path.name)
                if kind:
                    rel = path.relative_to(cache)
                    found.append(
                        (
                            len(rel.parts) - 1,
                            natural_sort_key(rel.as_posix()),
                            kind,
                            path,
                        )
                    )
        found.sort(key=lambda item: (item[0], item[1]))
        return [(kind, path.as_uri()) for _d, _k, kind, path in found]
    try:
        bundle = zipfile.ZipFile(archive)
    except (OSError, zipfile.BadZipFile):
        return []
    members: dict[tuple[str, ...], tuple[str, zipfile.ZipInfo]] = {}
    with bundle:
        for info in bundle.infolist():
            if budget[0] <= 0:
                break
            budget[0] -= 1
            if info.is_dir() or info.flag_bits & 0x1:
                continue
            mode = (info.external_attr >> 16) & 0o170000
            if mode == 0o120000:  # 符号链接成员不跟随
                continue
            parts = _zip_member_rel(_zip_member_name(info))
            if parts is None:
                continue
            kind = _kind_for_name(parts[-1])
            if not kind or info.file_size > _MAX_ZIP_MEMBER_BYTES:
                continue
            members[parts] = (kind, info)  # 同名成员后者覆盖
        ordered = sorted(
            members.items(),
            key=lambda item: (
                len(item[0]) - 1,
                natural_sort_key("/".join(item[0])),
            ),
        )
        staging = cache.with_name(f"{cache.name}.tmp-{os.getpid()}")
        shutil.rmtree(staging, ignore_errors=True)
        extracted: list[tuple[str, str]] = []
        total = 0
        try:
            for parts, (kind, info) in ordered:
                if total + info.file_size > _MAX_ZIP_TOTAL_BYTES:
                    continue
                target = staging.joinpath(*parts)
                target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
                written = 0
                try:
                    with bundle.open(info) as source, open(target, "wb") as sink:
                        while chunk := source.read(1024 * 1024):
                            written += len(chunk)
                            if written > _MAX_ZIP_MEMBER_BYTES:
                                break
                            sink.write(chunk)
                except (OSError, RuntimeError, zipfile.BadZipFile):
                    target.unlink(missing_ok=True)
                    continue
                if written > _MAX_ZIP_MEMBER_BYTES:
                    target.unlink(missing_ok=True)
                    continue
                total += written
                extracted.append((kind, parts))
            if not extracted:
                shutil.rmtree(staging, ignore_errors=True)
                return []
            os.close(os.open(staging / ".complete", os.O_CREAT | os.O_WRONLY, 0o600))
            cache.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            _prune_zip_cache(cache.parent)
            try:
                os.replace(staging, cache)
            except OSError:
                # 并发分类已先落同一缓存：用已有的那份。
                shutil.rmtree(staging, ignore_errors=True)
                if not marker.is_file():
                    return []
        except OSError:
            shutil.rmtree(staging, ignore_errors=True)
            return []
    return [(kind, cache.joinpath(*parts).as_uri()) for kind, parts in extracted]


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
        if mode is not None and path.lower().endswith(ARCHIVE_SUFFIXES):
            # ADR-865：压缩包与文件夹同口径展开（解压
            # 缓存文件占压缩包在队列中的位置）；不存在
            # 的 .zip 无从展开、不按后缀照收。
            if not os.path.isabs(path):
                continue
            for kind, expanded_url in _expand_zip(Path(path), budget):
                accept(kind, expanded_url, expanded=True)
                if all_full():
                    break
            continue
        kind = _kind_for_name(path)
        if kind:
            accept(kind, url, expanded=False)
    return [(kind, bucket) for kind, bucket in groups.items() if bucket]
