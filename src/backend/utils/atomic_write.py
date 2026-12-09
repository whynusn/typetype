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
- 权限：目标已存在时沿用其权限位；不存在时 0o644（mkstemp
  的 0600 会让新文件对同机其他用户不可读，与旧直写行为
  不同）；敏感文件显式传 ``mode=0o600``。chmod 失败静默
  （Windows 权限位语义有限，文件本身已是属主可读写）。
- 不创建父目录：父目录缺失时与旧直写一样抛错（导出路径打错
  不应静默建目录）；需要建目录的调用方自己 mkdir。
- 文本统一 UTF-8 + LF 写盘（旧 ``open("w")`` 在 Windows 把
  ``\\n`` 转 CRLF，同一数据文件跨平台字节不一致；读取侧
  两种行尾都认）。
"""

from __future__ import annotations

import os
import shutil
import stat
import tempfile
from pathlib import Path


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


def make_staged_path(path: Path) -> Path:
    """在目标同目录建唯一名空临时文件，返回其路径。

    同目录保证 os.replace 是同文件系统内的原子改名。临时名带
    目标名前缀便于排查残留，但截断到 64 字符——目标名接近
    255 字节上限时（导出文件名由用户定）完整前缀会让 mkstemp
    因 ENAMETOOLONG 失败，而直写本可成功。
    """
    fd, name = tempfile.mkstemp(
        dir=path.parent, prefix=f".{path.name[:64]}.", suffix=".tmp"
    )
    os.close(fd)
    return Path(name)


def discard_staged(staged: Path) -> None:
    """删除 staged 临时文件；已不存在/删不掉都静默。"""
    try:
        os.unlink(staged)
    except OSError:
        pass


def _apply_mode(staged: Path, path: Path, mode: int | None) -> None:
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


def commit_staged(staged: Path, path: Path, mode: int | None = None) -> None:
    """fsync staged 内容后原子 replace 到目标，再 fsync 目录。

    流式写调用方（下载/复制）在 staged 上写完后走这里，fsync
    在此统一做。失败时清理临时文件并原样抛错。
    """
    try:
        with staged.open("r+b") as f:
            os.fsync(f.fileno())
        _apply_mode(staged, path, mode)
        os.replace(staged, path)
    except BaseException:
        discard_staged(staged)
        raise
    _fsync_dir(path.parent)


def atomic_write_bytes(path: Path, data: bytes, mode: int | None = None) -> None:
    """原子写字节：唯一临时文件 + fsync + replace + 目录 fsync。"""
    commit_staged(stage_bytes(path, data, mode), path, mode)


def atomic_write_text(path: Path, text: str, mode: int | None = None) -> None:
    """原子写文本（UTF-8、LF 行尾）。"""
    atomic_write_bytes(path, text.encode("utf-8"), mode)


def atomic_copy_file(source: Path, dest: Path, mode: int | None = None) -> None:
    """原子复制文件：流式拷进 staged 临时文件再 commit。

    ``shutil.copy2`` 直写目标：播种/导入复制一半崩溃会留下半截
    文件，而播种逻辑见目标存在即跳过——半截字体/文本永久残留。
    不保留源文件时间戳（copy2 的 copystat），目标权限按
    ``_apply_mode`` 口径（已存在沿用、否则 0o644）。
    """
    staged = make_staged_path(dest)
    try:
        shutil.copyfile(source, staged)
    except BaseException:
        discard_staged(staged)
        raise
    commit_staged(staged, dest, mode)
