"""OTT SDK：通用归一化 / 脱敏纯核心（Phase 3b-part11）。

边界与 ott_sdk 其余模块相同：仅标准库（hashlib / pathlib /
urllib.parse），无 Qt、无应用配置、无网络（含 DNS 解析）、无日志、
无 httpx、无 bs4、无子进程。

本机原先在 ``integration/ott_normalization.py``，语义现收敛于此，
原文件只剩薄转发；调用方（ott_cached_fetcher / ott_client /
ott_federation_provider / ott_repo_manifest / ott_rule_interpreter /
ott_script_client / smart_router / update_checker）行为零改动。

有意保留的边界口径（仅边缘输入，勿“修正”）：
- ``_script_authority`` / ``_bridge_authority``：指纹取 sha256 前 12 hex，
  命名空间前缀分别为 ``script:`` / ``bridge:``。
- ``local_path_from_file_uri``：仅处理 ``/C:...`` 形 Windows 盘符前缀，
  其余路径原样转 Path（含 ``file://host/path`` 时 host 被丢弃，与原实现一致）。
- ``to_jsdelivr_url``：仅当 URL 以 ``https://raw.githubusercontent.com/``
  开头且剩余段 ≥4 段（owner/repo/ref/path）时映射，否则返回 None。
- ``redact_url``：仅保留 scheme://hostname，端口、路径、查询、片段一律
  丢弃；无 scheme 或无 hostname 时返回 ``<invalid-url>``。
- ``safe_int``：bool 一律回 default（``int(True)==1`` 属于意外接受）；
  str 经 ``int()`` 直转，抛错回 default；其余类型回 default。
- ``normalize_summary`` / ``normalize_source``：字段形状固定，char_count
  与 charCount 双写同值，tags 非 list 时回 []，缺失字段回空串/0。
  摘要另透传 ``author`` / ``license`` / ``source``（D4-part2，ADR-421）：
  hub texts/ 的静态 profile 摘要自带三字段，旧源缺失时回空串，不影响
  既有形状；权利展示只读，不参与信任判定。
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from urllib.parse import urlparse


def _script_authority(url: str) -> str:
    """脚本 authority：``script:{sha256(url)[:12]}``。

    以脚本 URL 指纹做命名空间，防不同脚本产出同 entry_id 被 dedupe 吞掉。
    与 ott-instance / ott-rule 命名空间隔离。
    """
    return f"script:{hashlib.sha256(url.encode('utf-8')).hexdigest()[:12]}"


def _bridge_authority(endpoint: str) -> str:
    """桥接 authority：``bridge:{sha256(endpoint)[:12]}``。

    以 bridge endpoint 指纹做命名空间，防不同桥接源产出同 entry_id 被 dedupe
    吞掉。与 ott-instance / ott-rule / ott-script 命名空间隔离。
    """
    return f"bridge:{hashlib.sha256(endpoint.encode('utf-8')).hexdigest()[:12]}"


def local_path_from_file_uri(url: str) -> Path:
    """将 file:// URI 转为本地路径（兼容 Windows 盘符）。"""
    path = urlparse(url).path
    if len(path) >= 3 and path[0] == "/" and path[1].isalpha() and path[2] == ":":
        path = path[1:]
    return Path(path)


def to_jsdelivr_url(url: str) -> str | None:
    """raw.githubusercontent.com/{owner}/{repo}/{ref}/{path} → cdn.jsdelivr.net/gh/{owner}/{repo}@{ref}/{path}。

    用于主地址请求失败时的 CDN 降级：GitHub raw 直连在国内网络常超时
    （2026-08-13 实测 HTTP 000），jsDelivr 实测稳定可达。非 GitHub raw URL
    返回 None（不降级）。
    """
    prefix = "https://raw.githubusercontent.com/"
    if not url.startswith(prefix):
        return None
    parts = url[len(prefix) :].split("/", 3)
    if len(parts) < 4:
        return None
    owner, repo, ref, path = parts
    return f"https://cdn.jsdelivr.net/gh/{owner}/{repo}@{ref}/{path}"


def redact_url(url: str) -> str:
    """日志脱敏：仅保留 scheme://host，丢弃路径与查询参数。"""
    try:
        parsed = urlparse(url)
    except (ValueError, OSError):
        return "<invalid-url>"
    if not parsed.scheme or not parsed.hostname:
        return "<invalid-url>"
    return f"{parsed.scheme}://{parsed.hostname}"


def safe_int(value: str | int | bool | None, default: int = 0) -> int:
    if isinstance(value, bool):
        return default
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        try:
            return int(value)
        except ValueError:
            return default
    return default


def normalize_summary(entry: dict, authority: str) -> dict:
    char_count = safe_int(entry.get("char_count", entry.get("charCount", 0)))
    return {
        "entry_id": str(entry.get("entry_id", "") or ""),
        "title": str(entry.get("title", "") or ""),
        "preview": str(entry.get("preview", "") or ""),
        "source_key": str(entry.get("source_key", "") or ""),
        "source_label": str(entry.get("source_label", "") or ""),
        "charCount": char_count,
        "char_count": char_count,
        "fetched_at": str(entry.get("fetched_at", entry.get("updated_at", "")) or ""),
        "category": str(entry.get("category", "") or ""),
        "tags": entry.get("tags", [])
        if isinstance(entry.get("tags", []), list)
        else [],
        "content_mode": str(entry.get("content_mode", "inline") or "inline"),
        "current_revision_id": str(entry.get("current_revision_id", "") or ""),
        "segment_count": safe_int(entry.get("segment_count")),
        "segment_size_hint": safe_int(entry.get("segment_size_hint")),
        "authority": str(entry.get("authority", authority) or authority),
        # 权利字段透传（D4-part2，ADR-421）：hub texts/ 摘要自带，旧源缺失回空串。
        "author": str(entry.get("author", "") or ""),
        "license": str(entry.get("license", "") or ""),
        "source": str(entry.get("source", "") or ""),
    }


def normalize_source(source: dict) -> dict:
    char_count = safe_int(source.get("char_count", source.get("charCount", 0)))
    return {
        "id": safe_int(source.get("id")),
        "source_key": str(source.get("source_key", "") or ""),
        "label": str(source.get("label", source.get("source_key", "")) or ""),
        "description": str(source.get("description", "") or ""),
        "char_count": char_count,
        "charCount": char_count,
        "category": str(source.get("category", "") or ""),
        "entry_count": safe_int(source.get("entry_count")),
        "tags": source.get("tags", [])
        if isinstance(source.get("tags", []), list)
        else [],
        "rights_summary": str(source.get("rights_summary", "") or ""),
        "updated_at": str(source.get("updated_at", "") or ""),
    }
