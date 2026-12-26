"""练单器 / 本地文章当前段进度文件读回形状单点（ADR-709）。

两仓储的进度文件同形 ``{id: {"current_segment": int}}``，此前
各自 ``_read_progress`` 只验顶层 dict：bool/负数/巨数段号原样
返回消费端，条目内未知字段（嵌套容器、十万字填充）、超长键、
海量幽灵条目在每次 flush 读-改-写时原样写回驻留——毒化条目
把文件撑到读上限后整份进度被隔离丢失。清洗收敛此处：只留
合法条目，未知字段丢弃，段号钳制，条目数与键长有界；合法
数据逐字不变，毒化在下一次保存时自愈。
"""

import json
import os
from pathlib import Path
from typing import Any

from .file_read import MAX_LOCAL_JSON_BYTES, FileTooLargeError, read_text_limited
from .quarantine import quarantine_corrupt_file
from .safe_json import bounded_json_loads

# 段号上限：本地文章段数 ≤ 正文字符数（物化上限 32 MiB、
# segment_size ≥ 1），练单器组数 ≤ 词库条目上限 100 万；
# 10^8 留数倍余量，消费端仍按实际总段数钳制。
MAX_SEGMENT_INDEX = 100_000_000
# 条目上限：真实词库/文章在百级量级，万条留足余量。
MAX_PROGRESS_ENTRIES = 10_000
# 键上限：trainer_id 是文件主干（≤255 字节），article_id 是
# 相对路径 slug + 摘要；4096 字与身份类上限同口径（ADR-708）。
MAX_PROGRESS_ID_CHARS = 4096


def clean_segment_index(value: Any) -> int | None:
    """段号清洗：只认非 bool int，钳 [1, MAX_SEGMENT_INDEX]。

    bool 是 int 子类，True/False 冒充段号 1/0 一律拒绝；
    float/str/容器回 None（与旧读回口径一致）；负数钳 1
    与消费端 clamp 同义（回到第一段）。
    """
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return min(max(value, 1), MAX_SEGMENT_INDEX)


# ADR-723：扫描条目上限，毒化海量无效条目不无界遍历。
_MAX_PROGRESS_SCAN = MAX_PROGRESS_ENTRIES * 10


def clean_segment_progress(data: Any) -> dict[str, dict[str, int]]:
    """进度 dict 清洗：只留 {合法 id: {"current_segment": 段号}}。

    ADR-723：含 NUL / 孤立代理的 id 整条拒绝（落盘编码必
    崩，不驻留）；扫描条目有界。
    """
    if not isinstance(data, dict):
        return {}
    cleaned: dict[str, dict[str, int]] = {}
    for scanned, (entry_id, entry) in enumerate(data.items()):
        if len(cleaned) >= MAX_PROGRESS_ENTRIES or scanned >= _MAX_PROGRESS_SCAN:
            break
        if not isinstance(entry_id, str) or not entry_id:
            continue
        if len(entry_id) > MAX_PROGRESS_ID_CHARS:
            continue
        if "\x00" in entry_id or any(0xD800 <= ord(ch) <= 0xDFFF for ch in entry_id):
            continue
        if not isinstance(entry, dict):
            continue
        segment = clean_segment_index(entry.get("current_segment"))
        if segment is None:
            continue
        cleaned[entry_id] = {"current_segment": segment}
    return cleaned


def read_segment_progress(progress_file: Path) -> dict[str, dict[str, int]]:
    """读进度文件并清洗；损坏/形状非法隔离原件回空（ADR-673）。

    ADR-723：str / PathLike 路径同样接受（旧口径 str 裸崩
    AttributeError）；其他毒化类型回空不裸崩；含 NUL 路径
    的 ValueError 同 OSError 口径回空。
    """
    if not isinstance(progress_file, (str, os.PathLike)):
        return {}
    progress_file = Path(progress_file)
    try:
        if not progress_file.exists():
            return {}
    except (OSError, ValueError):
        return {}
    try:
        data = bounded_json_loads(
            read_text_limited(progress_file, MAX_LOCAL_JSON_BYTES)
        )
    except (json.JSONDecodeError, FileTooLargeError, UnicodeDecodeError):
        quarantine_corrupt_file(progress_file)
        return {}
    except (OSError, ValueError):
        return {}
    if isinstance(data, dict):
        return clean_segment_progress(data)
    quarantine_corrupt_file(progress_file)
    return {}
