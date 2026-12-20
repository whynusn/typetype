"""持久化原子写单点（ADR-656）。

此前各 store / 缓存 / 配置 / 导出各自手写「写临时文件再 replace」
或干脆直写目标文件，口径分叉且各有缺口：

- 临时文件名固定（``<name>.tmp`` / ``<name>.part``）：两个进程
  （或同进程两线程）同时保存同一文件时写同一个临时文件，内容
  交错后被 replace 进目标——JSON 损坏；先 replace 的一方还会把
  另一方的临时文件移走，使其 replace 抛 FileNotFoundError。
- 除 runtime_config 外都不 fsync：掉电时 replace 的目录项可能
  已落盘而数据未落盘，目标文件变零长/损坏。
- 进度文件、加密数据、导出文件、上传文本直写目标：写一半崩溃
  或磁盘满即截断原有完好文件（导出覆盖旧文件时连旧文件一起丢）。
- 失败残留临时文件不清理（部分调用方 ``except OSError: pass``
  后把 ``.tmp`` 留在数据目录里）。

收敛到本叶子模块，任何层可导入：

- ``atomic_write_text`` / ``atomic_write_bytes``：同目录唯一名
  临时文件（mkstemp）→ 写 → flush + fsync → 权限对齐 →
  os.replace → 目录 fsync（POSIX；失败静默降级，Windows 无
  目录 fsync 语义）。任一步失败清理临时文件并原样抛错，目标
  文件保持原内容。
- ``make_staged_path`` / ``commit_staged`` / ``discard_staged``：
  流式写（OTA 下载、文件复制）与「持锁期间备好、关句柄后
  replace」（runtime_config，Windows 不允许替换被打开的文件）
  的两段式入口；commit 前对 staged 文件 fsync，流式写同样
  享受掉电耐久。
- 权限：目标已存在时沿用其权限位；不存在时 0o644——这是
  导出面口径（用户选定路径的导出/备份文件，同机其他用户
  可读与旧直写一致）。应用私有数据（config/store/缓存/
  本地文章等）调用方必须显式传 ``mode=0o600``（ADR-748：
  此前无一处传，umask 022 下个人数据全员可读，umask 077
  下又被强制 0o644 覆盖用户的私有 umask；显式 mode 同时
  把存量文件在下次保存时收紧）。chmod 失败静默
  （Windows 权限位语义有限，文件本身已是属主可读写）。
- 不创建父目录：父目录缺失时与旧直写一样抛错（导出路径打错
  不应静默建目录）；需要建目录的调用方自己 mkdir。
- 目标是符号链接时写穿到链接指向的真实文件（ADR-678）：此前
  os.replace 把链接本身换成普通文件，用户把配置/数据链接到
  同步目录的布置被静默拆掉、真实文件停在旧内容。悬空链接按
  其指向路径落盘（父目录不存在仍按旧口径抛错）。
- 文本统一 UTF-8 + LF 写盘（旧 ``open("w")`` 在 Windows 把
  ``\\n`` 转 CRLF，同一数据文件跨平台字节不一致；读取侧
  两种行尾都认）。
"""

from __future__ import annotations

import os
import shutil
import stat
import tempfile
import time
from pathlib import Path

from .file_read import open_regular_file

# ADR-723：直达面形状收口。path 只认 str / Path（int 会被 open
# 当 fd、容器会在深处裸崩）；mode 只认 0..0o777 的真 int——
# bool / 负数 / 特殊位（setuid 等）/ 非 int 一律按未给处理
# （沿用已有权限或 0o644），毒化 mode 不得把文件放成全权限
# 或 0o1；data / text 类型在建临时文件之前校验，失败不落盘。
_MAX_PATH_LEN = 4096


def _clean_path(path: object) -> Path:
    if isinstance(path, Path):
        candidate = path
    elif isinstance(path, str) and path and len(path) <= _MAX_PATH_LEN:
        candidate = Path(path)
    else:
        raise ValueError(f"路径非法: {type(path).__name__}")
    if not str(candidate) or "\x00" in str(candidate):
        raise ValueError("路径非法: 空或含 NUL")
    return candidate


def _clean_mode(mode: object) -> int | None:
    if isinstance(mode, bool) or not isinstance(mode, int):
        return None
    return mode if 0 <= mode <= 0o777 else None


def _clean_data(data: object) -> bytes:
    if isinstance(data, (bytes, bytearray, memoryview)):
        return bytes(data)
    raise ValueError(f"数据非法: {type(data).__name__}，须为 bytes")


def _fsync_dir(dir_path: Path) -> None:
    """目录项落盘（replace 的耐久性）；不支持的平台静默降级。"""
    try:
        fd = os.open(dir_path, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def resolve_write_target(path: Path) -> Path:
    """符号链接目标解析（ADR-678）：链接写穿，非链接原样。

    realpath 对悬空链接给出其指向的词法路径、链式链接一并
    解到底；普通路径不解析（父目录中的链接组件不改变
    replace 的落点语义，无需动）。
    """
    path = _clean_path(path)
    if path.is_symlink():
        return Path(os.path.realpath(path))
    return path


def make_staged_path(path: Path) -> Path:
    """在目标同目录建唯一名空临时文件，返回其路径。

    同目录保证 os.replace 是同文件系统内的原子改名。临时名带
    目标名前缀便于排查残留，但截断到 64 字符——目标名接近
    255 字节上限时（导出文件名由用户定）完整前缀会让 mkstemp
    因 ENAMETOOLONG 失败，而直写本可成功。
    """
    path = _clean_path(path)
    fd, name = tempfile.mkstemp(
        dir=path.parent, prefix=f".{path.name[:64]}.", suffix=".tmp"
    )
    os.close(fd)
    return Path(name)


def discard_staged(staged: Path) -> None:
    """删除 staged 临时文件；已不存在/删不掉都静默。

    非路径入参（None / 容器 / int fd）同样静默——清理面
    绝不因毒化入参裸崩，更不按 fd 误删。
    """
    try:
        os.unlink(_clean_path(staged))
    except (OSError, ValueError):
        pass


def _apply_mode(staged: Path, path: Path, mode: int | None) -> None:
    mode = _clean_mode(mode)
    if mode is None:
        try:
            mode = stat.S_IMODE(path.stat().st_mode)
        except OSError:
            mode = 0o644
    try:
        os.chmod(staged, mode)
    except OSError:
        pass


def stage_bytes(path: Path, data: bytes, mode: int | None = None) -> Path:
    """把 data 写进 staged 临时文件并 fsync，返回 staged 路径。

    失败时清理临时文件并原样抛错，目标文件未被触碰。
    """
    data = _clean_data(data)
    mode = _clean_mode(mode)
    path = resolve_write_target(path)
    staged = make_staged_path(path)
    try:
        with staged.open("wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        _apply_mode(staged, path, mode)
    except BaseException:
        discard_staged(staged)
        raise
    return staged


def _replace_with_retry(staged: Path, path: Path) -> None:
    """os.replace，Windows sharing violation 时有界重试（ADR-894）。

    Windows 上目标文件被另一写者/读者打开、或两个 replace
    并发时，replace 抛 PermissionError（Access is denied）——
    POSIX 同场景原子成功。并发保存同一文件（多线程写同一
    store）不该因此丢一次保存：短暂退避重试，总预算约
    1 秒；真权限错误（目录只读等）重试耗尽后原样抛错。
    """
    delay = 0.005
    for attempt in range(60):
        try:
            os.replace(staged, path)
            return
        except PermissionError:
            if attempt == 59:
                raise
            time.sleep(delay)
            delay = min(delay * 1.5, 0.05)


def commit_staged(staged: Path, path: Path, mode: int | None = None) -> None:
    """fsync staged 内容后原子 replace 到目标，再 fsync 目录。

    流式写调用方（下载/复制）在 staged 上写完后走这里，fsync
    在此统一做。失败时清理临时文件并原样抛错。
    """
    staged = _clean_path(staged)
    mode = _clean_mode(mode)
    path = resolve_write_target(path)
    try:
        if staged.parent != path.parent:
            # staged 建在链接所在目录、真实目标在别处（流式写
            # 调用方先 make_staged_path 再 commit）：跨目录
            # replace 可能跨文件系统，先在目标目录重 staged。
            restaged = make_staged_path(path)
            try:
                shutil.copyfile(staged, restaged)
            except BaseException:
                discard_staged(restaged)
                raise
            discard_staged(staged)
            staged = restaged
        with staged.open("r+b") as f:
            os.fsync(f.fileno())
        _apply_mode(staged, path, mode)
        _replace_with_retry(staged, path)
    except BaseException:
        discard_staged(staged)
        raise
    _fsync_dir(path.parent)


def atomic_write_bytes(path: Path, data: bytes, mode: int | None = None) -> None:
    """原子写字节：唯一临时文件 + fsync + replace + 目录 fsync。"""
    commit_staged(stage_bytes(path, data, mode), path, mode)


def atomic_write_text(path: Path, text: str, mode: int | None = None) -> None:
    """原子写文本（UTF-8、LF 行尾）。"""
    if not isinstance(text, str):
        raise ValueError(f"文本非法: {type(text).__name__}，须为 str")
    atomic_write_bytes(path, text.encode("utf-8"), mode)


def atomic_copy_file(source: Path, dest: Path, mode: int | None = None) -> None:
    """原子复制文件：流式拷进 staged 临时文件再 commit。

    ``shutil.copy2`` 直写目标：播种/导入复制一半崩溃会留下半截
    文件，而播种逻辑见目标存在即跳过——半截字体/文本永久残留。
    不保留源文件时间戳（copy2 的 copystat），目标权限按
    ``_apply_mode`` 口径（已存在沿用、否则 0o644）。
    """
    source = _clean_path(source)
    mode = _clean_mode(mode)
    dest = resolve_write_target(dest)
    staged = make_staged_path(dest)
    try:
        # ADR-747：源只认普通文件，FIFO 源 copyfile 打开即挂死。
        with open_regular_file(source, "rb") as src_f, staged.open("wb") as dst_f:
            shutil.copyfileobj(src_f, dst_f)
    except BaseException:
        discard_staged(staged)
        raise
    commit_staged(staged, dest, mode)
