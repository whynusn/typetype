"""ott-script 执行结果整形纯核心（Phase 3b-part18）。

原属 ``integration/ott_script_client.py`` 的
``ScriptSandbox._normalize_entries``，原样迁移，判定逻辑、
容错口径与返回形状零改动：

- 字符串条目先包成 ``{"content": ...}`` 再整形；
- 非 dict 条目、无 ``content`` 键的条目直接丢弃；
- 单条 ``content`` 按 UTF-8 字节数计，超上限的条目丢弃（原
  实现逐条记一条 WARNING 日志；纯核心不写日志，改为可选
  的 ``on_oversize`` 回调，调用方据此记日志，日志口径不变）；
- ``entry_id`` 缺省时回退为内容 UTF-8 sha256 前 16 位 hex；
- 字段缺省值：标题 ``""``、``revision_id`` 缺省 ``"v1"``、
  ``source_key`` 缺省 ``"script"``、``source_label`` 缺省
  ``"脚本源"``、非 list 的 ``tags`` 归 ``[]``、``content_mode``
  固定 ``"inline"``；``char_count`` / ``charCount`` 均为字符数；
- 最终形状由 ``ott_sdk.normalize.normalize_summary`` 定型后
  再把 ``content`` 贴回（``normalize_summary`` 不保留 content）；
- 条目数达到 ``max_entries`` 即停（不计入被丢弃的条目）。

不含子进程执行、凭据注入、网络与缓存：沙箱执行、临时脚本
文件落盘与 stdout JSON 解析仍在调用方。
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable

from .normalize import normalize_summary


def build_script_entry(
    item: object,
    authority: str,
    *,
    max_content_bytes: int = 10 * 1024 * 1024,
    on_oversize: Callable[[], None] | None = None,
) -> dict | None:
    """把单条脚本返回整形为 entry，无法整形的条目返回 None。"""
    if isinstance(item, str):
        item = {"content": item}
    if not isinstance(item, dict):
        return None
    if "content" not in item:
        return None
    content = str(item.get("content", ""))
    if len(content.encode("utf-8")) > max_content_bytes:
        if on_oversize is not None:
            on_oversize()
        return None
    entry = {
        "entry_id": item.get("entry_id")
        or hashlib.sha256(content.encode("utf-8")).hexdigest()[:16],
        "title": str(item.get("title", "")),
        "content": content,
        "char_count": len(content),
        "charCount": len(content),
        "content_mode": "inline",
        "current_revision_id": item.get("revision_id", "v1"),
        "source_key": item.get("source_key", "script"),
        "source_label": item.get("source_label", "脚本源"),
        "tags": item.get("tags", []) if isinstance(item.get("tags"), list) else [],
        "fetched_at": item.get("fetched_at", ""),
        "category": str(item.get("category", "")),
        "authority": authority,
    }
    normalized = normalize_summary(entry, authority)
    normalized["content"] = entry["content"]  # normalize 不保留 content
    return normalized


def normalize_script_entries(
    raw_entries: list,
    authority: str,
    *,
    max_entries: int = 1000,
    max_content_bytes: int = 10 * 1024 * 1024,
    on_oversize: Callable[[], None] | None = None,
) -> list[dict]:
    """把脚本返回的原始列表标准化为 entry 列表（保持原顺序）。"""
    result: list[dict] = []
    for item in raw_entries:
        built = build_script_entry(
            item,
            authority,
            max_content_bytes=max_content_bytes,
            on_oversize=on_oversize,
        )
        if built is None:
            continue
        result.append(built)
        if len(result) >= max_entries:
            break
    return result
