"""缓存磁盘配额单点（ADR-667）。

此前各缓存面只有单文件上限与 TTL：TTL 到期只触发后台刷新，
从不删除；退订、换源、条目轮换留下的旧键永久占盘。探针实测
300 个键 × 100 KiB 写入 OttCachedFetcher 后 300 个文件
30,009,190 字节无一淘汰，快照 200 源 × 5 条 50,234,646 字节
同样只增不减——单文件上限（ADR-663/664）管不住总量。

本模块是全部缓存面的总量收口：写后按目录配额（总字节 +
文件数双上限）淘汰最旧文件。淘汰口径：

- 只删普通文件（lstat 判定，符号链接永不跟随、永不删除），
  后缀必须在调用方声明的集合内，隐藏文件（原子写临时文件
  ``.*.tmp``）不在集合内天然豁免；递归时不进入符号链接目录，
  删空的子目录顺手 rmdir（根目录保留）。
- 最旧优先：按 mtime 升序（缓存的 mtime 即抓取/写入时刻，
  读不 touch 的面以写入时刻近似 LRU），同刻按路径序稳定。
- 刚写入的文件（protect）永不淘汰，哪怕它单独超配额——
  写后立刻删掉等于白抓；其余 mtime 在宽限期（默认 120s）
  内的文件也不淘汰，防并发写者刚落盘就被另一线程清掉
  （快照是物化内容的磁盘事实源，误删要等下轮刷新）。
  宽限期内超配额是暂态，下一次配额检查自然收敛。
- 配额检查节流：同一根目录 60s 内至多扫一次（刷新突发
  连续写几百个键时避免 O(n²) stat）；``prune_cache`` 本身
  不节流，供测试与显式清理直调。
- 扫描有界：单次至多收集 ``_MAX_SCAN_ENTRIES`` 个候选，
  超出部分本轮不计入（下轮继续），防病态目录把写路径
  拖成全盘遍历。
- 全部失败静默：缓存淘汰绝不阻塞、绝不抛进主流程；
  删不掉的文件继续计入总量，下一轮再试。
"""

from __future__ import annotations

import math
import os
import stat as stat_module
import threading
import time
from dataclasses import dataclass
from pathlib import Path

# 各缓存面配额（ADR-667）。单文件上限见 ADR-663/664：
# manifest 8 MiB、通用响应 16 MiB、脚本 256 KiB、条目内容
# 默认 1 MiB——配额给足正常订阅规模（几十个源 × 若干条目），
# 只截断无界累积。
FETCHER_CACHE_MAX_BYTES = 256 * 1024 * 1024
FETCHER_CACHE_MAX_FILES = 4096
SCRIPT_CACHE_MAX_BYTES = 64 * 1024 * 1024
SCRIPT_CACHE_MAX_FILES = 2048
SNAPSHOT_CACHE_MAX_BYTES = 128 * 1024 * 1024
SNAPSHOT_CACHE_MAX_FILES = 4096
SOURCE_STATUS_MAX_BYTES = 16 * 1024 * 1024
SOURCE_STATUS_MAX_FILES = 4096

DEFAULT_GRACE_SECONDS = 120.0
_PRUNE_INTERVAL_SECONDS = 60.0
_MAX_SCAN_ENTRIES = 20000


@dataclass(frozen=True)
class PruneResult:
    """一次配额淘汰的结果（供测试与日志断言状态，不断言文案）。"""

    deleted_files: int = 0
    freed_bytes: int = 0
    remaining_files: int = 0
    remaining_bytes: int = 0


def _valid_cap(value: object, fallback: int) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return fallback
    if not math.isfinite(value) or value <= 0:
        return fallback
    return int(value)


def _collect(
    root: Path, suffixes: frozenset[str], recursive: bool
) -> tuple[list[tuple[float, str, Path, int]], list[Path]]:
    """收集候选文件 (mtime, 路径序, 路径, 字节) 与子目录清单。"""
    candidates: list[tuple[float, str, Path, int]] = []
    subdirs: list[Path] = []
    stack = [root]
    while stack and len(candidates) < _MAX_SCAN_ENTRIES:
        current = stack.pop()
        try:
            entries = list(os.scandir(current))
        except OSError:
            continue
        for entry in entries:
            if len(candidates) >= _MAX_SCAN_ENTRIES:
                break
            try:
                info = entry.stat(follow_symlinks=False)
            except OSError:
                continue
            mode = info.st_mode
            if stat_module.S_ISDIR(mode):
                if recursive:
                    subdirs.append(Path(entry.path))
                    stack.append(Path(entry.path))
                continue
            if not stat_module.S_ISREG(mode):
                continue  # 符号链接 / 设备 / FIFO 一律不碰
            name = entry.name
            if name.startswith("."):
                continue
            if Path(name).suffix not in suffixes:
                continue
            candidates.append(
                (info.st_mtime, entry.path, Path(entry.path), info.st_size)
            )
    return candidates, subdirs


def prune_cache(
    root: Path,
    *,
    suffixes: frozenset[str] | set[str],
    max_bytes: int,
    max_files: int,
    protect: Path | None = None,
    recursive: bool = False,
    grace_seconds: float = DEFAULT_GRACE_SECONDS,
    now: float | None = None,
) -> PruneResult:
    """把 root 下声明后缀的缓存文件淘汰到配额内（最旧优先）。

    protect（刚写入的文件）与宽限期内的文件不淘汰；两者使
    总量暂时超配额时如实返回 remaining，不强删。
    """
    root = Path(root)
    byte_cap = _valid_cap(max_bytes, FETCHER_CACHE_MAX_BYTES)
    file_cap = _valid_cap(max_files, FETCHER_CACHE_MAX_FILES)
    grace = grace_seconds if math.isfinite(grace_seconds) and grace_seconds > 0 else 0.0
    moment = time.time() if now is None else now
    protected = os.path.abspath(protect) if protect is not None else None
    try:
        if not root.is_dir():
            return PruneResult()
    except OSError:
        return PruneResult()
    candidates, subdirs = _collect(root, frozenset(suffixes), recursive)
    total_bytes = sum(item[3] for item in candidates)
    total_files = len(candidates)
    if total_bytes <= byte_cap and total_files <= file_cap:
        return PruneResult(remaining_files=total_files, remaining_bytes=total_bytes)
    candidates.sort(key=lambda item: (item[0], item[1]))
    deleted = 0
    freed = 0
    for mtime, path_str, path, size in candidates:
        if total_bytes <= byte_cap and total_files <= file_cap:
            break
        if protected is not None and os.path.abspath(path_str) == protected:
            continue
        if grace and mtime > moment - grace:
            continue
        try:
            path.unlink()
        except OSError:
            continue
        deleted += 1
        freed += size
        total_bytes -= size
        total_files -= 1
    if deleted and recursive:
        # 删空的子目录顺手回收（深层优先），根目录与非空目录保留。
        for subdir in sorted(subdirs, key=lambda p: len(p.parts), reverse=True):
            try:
                subdir.rmdir()
            except OSError:
                pass
    return PruneResult(
        deleted_files=deleted,
        freed_bytes=freed,
        remaining_files=total_files,
        remaining_bytes=total_bytes,
    )


_last_prune: dict[str, float] = {}
_last_prune_lock = threading.Lock()


def maybe_prune_cache(
    root: Path,
    *,
    suffixes: frozenset[str] | set[str],
    max_bytes: int,
    max_files: int,
    protect: Path | None = None,
    recursive: bool = False,
) -> PruneResult:
    """节流版 prune_cache：同一根目录 60s 内至多真正扫一次。

    写路径专用——刷新突发连续写几百个键时，配额检查只在
    首写时跑，后续写靠下一次节流窗收敛；总量短暂超配额
    无害（宽限期口径同理）。
    """
    key = os.path.abspath(root)
    moment = time.monotonic()
    with _last_prune_lock:
        last = _last_prune.get(key)
        if last is not None and moment - last < _PRUNE_INTERVAL_SECONDS:
            return PruneResult()
        _last_prune[key] = moment
    return prune_cache(
        root,
        suffixes=suffixes,
        max_bytes=max_bytes,
        max_files=max_files,
        protect=protect,
        recursive=recursive,
    )
