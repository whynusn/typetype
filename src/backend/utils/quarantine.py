"""损坏用户数据文件隔离单点（ADR-673）。

此前各 JSON store / 配置的损坏处理都是「解析失败 → 返回空 /
默认值 → 下一次保存原子覆盖原文件」：一个坏字节（尾随逗号、
同步截断、超 64 MiB 上限）就把整份可手工修复的历史 / 配置 /
进度永久销毁，原子写（ADR-656）只防写一半崩溃，防不住读失败
后的覆盖。SQLite 字统计库同理更糟：文件不是数据库时
``init_db`` 抛 ``DatabaseError`` 无人承接，启动即崩、次次崩。

收敛到本叶子模块，任何层可导入：

- ``quarantine_corrupt_file``：把损坏文件改名隔离为同目录
  ``<name>.corrupt-<YYYYmmdd-HHMMSS>``（重名加序号），原路径
  随即空出，调用方按「文件不存在」走既有空 / 默认语义并写
  新文件；旧数据留在隔离文件里可手工修复找回。
- 每份文件最多保留 ``MAX_QUARANTINE_KEPT`` 份隔离副本，更旧
  的删除——反复损坏不无界堆积（超限历史单份可达 64 MiB+）。
- 空文件不隔离（无数据可保）；文件不存在 / 是目录 / 改名
  失败一律静默返回 ``None``，绝不让隔离本身打崩调用方——
  隔离失败时退化为旧行为（覆盖），不比现状更差。
- 只隔离调用方已判定损坏的文件：解析失败 / 超限 / 形状非法。
  权限错误、磁盘错误等 ``OSError`` 不在此列，调用方不要把
  读不到误判成损坏去搬走完好文件。
"""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

__all__ = ["MAX_QUARANTINE_KEPT", "quarantine_corrupt_file"]

MAX_QUARANTINE_KEPT = 3


def quarantine_corrupt_file(path: str | Path) -> Path | None:
    """把损坏文件改名隔离，返回隔离路径；无可隔离时返回 None。

    ADR-723：非路径入参（int fd / 容器 / 空串 / NUL）静默
    返回 None，隔离面绝不裸崩、绝不按 fd 搬文件。
    """
    if isinstance(path, Path):
        target = path
    elif isinstance(path, str) and path and len(path) <= 4096:
        target = Path(path)
    else:
        return None
    if "\x00" in str(target):
        return None
    try:
        if not target.is_file() or target.stat().st_size == 0:
            return None
    except OSError:
        return None
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    dest = target.with_name(f"{target.name}.corrupt-{stamp}")
    counter = 2
    while dest.exists() and counter <= 10000:
        dest = target.with_name(f"{target.name}.corrupt-{stamp}-{counter}")
        counter += 1
    if dest.exists():
        return None
    try:
        target.rename(dest)
    except OSError:
        return None
    try:
        # 隔离时刻即 mtime：其余副本修剪按 mtime 判新旧。不能
        # 按文件名——同秒重名序号在旧副本被修剪后会被复用，
        # 最新一份反而顶着最旧的名字被先删（探针实测）；mtime
        # 同刻时同理，最新一份由修剪的 keep 参数保底（ADR-997）。
        os.utime(dest)
    except OSError:
        pass
    # ADR-748：隔离副本是整份个人数据，收紧到 0o600（存量
    # 文件可能是旧口径的 0o644）；符号链接不跟随收紧。
    if not dest.is_symlink():
        try:
            os.chmod(dest, 0o600)
        except OSError:
            pass
    _prune_old_quarantines(target, keep=dest)
    return dest


def _prune_old_quarantines(target: Path, keep: Path) -> None:
    """同名隔离副本只留最新 MAX_QUARANTINE_KEPT 份。

    ADR-997：刚隔离的 ``keep`` 按构造即最新一份，永不参与
    修剪候选——只按 mtime 判新旧在 Windows 上会翻车：时钟
    粒度粗，快速连续隔离的多份 mtime 相同、只能按文件名
    决胜，而被修剪腾出的无后缀名会被最新一份复用，最新
    一份顶着排序最靠前的名字被先删（PR #55 Windows CI
    实测，返回路径随即不存在）。其余副本按 mtime 留
    MAX_QUARANTINE_KEPT - 1 份。
    """
    prefix = f"{target.name}.corrupt-"
    try:
        siblings = [
            p
            for p in target.parent.iterdir()
            if p.name.startswith(prefix) and p.is_file() and p != keep
        ]
    except OSError:
        return

    def _age(p: Path) -> tuple[int, str]:
        try:
            return (p.stat().st_mtime_ns, p.name)
        except OSError:
            return (0, p.name)

    siblings.sort(key=_age)
    excess = len(siblings) - (MAX_QUARANTINE_KEPT - 1)
    for stale in siblings[:excess] if excess > 0 else []:
        try:
            stale.unlink()
        except OSError:
            pass
