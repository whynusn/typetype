"""OTT 快照物化判定纯核心（Phase 3b-part25）。

仅标准库的纯决策/纯变换：无 Qt、无网络、无磁盘 IO、无应用配置、
无日志。调用方（``application/services/snapshot_catalog_service.py``）
只剩联邦物化、快照读写、prune 与源状态记录，语义与原实现一致。

覆盖原实现中“联邦物化 → 逐条写快照”这一物化路径的全部纯部分：

- ``content_fingerprint``：物化条目的内容指纹（原
  ``snapshot_catalog_service._content_fingerprint``）：instance
  摘要（normalize_summary）与 rule/script/bridge 条目没有统一
  content_hash 字段，故按列表展示/载入相关的字段自算；与
  captured_at、freshness 等装饰/元数据字段无关（那些不进指纹）。
- ``snapshot_unchanged``：非 force 物化时的「内容未变」判定（原
  ``SnapshotCatalogService._snapshot_unchanged`` 的纯段，入参
  existing 已由调用方读盘，None 即无快照）：现有快照缺指纹
  （旧版本落盘）→ 视为已变（本次 save 补写指纹，一次性）；
  指纹相同 → 内容未变，但归属元数据（_repo_id/_repo_name/
  _repo_url/_repo_max_entries/_repo_trust_state/_source_label/
  _source_type/_refresh_policy，federation 按 manifest 注入）
  缺失或变化时仍视为已变（2026-08-15：旧构建物化的快照缺
  _repo_id，若只比指纹会被永远跳过，前端只能按 authority
  回退分组，同一订阅源的条目被拆成多个假源组；manifest
  调整 max_entries 后同样需要补写，否则卡片上限展示不更新）。
- ``next_captured_at``：本次物化的 captured_at（原
  ``SnapshotCatalogService._next_captured_at``）：内容真正变化
  才推进时间——内容与归属元数据都未变 → 保留旧 captured_at；
  仅归属元数据变化（旧快照补 _repo_*/_source_* 字段）→ 同样
  保留；内容指纹变化或全新条目 → now。判定顺序与原实现一致：
  先 ``snapshot_unchanged``，再比 ``existing["snap_fingerprint"]
  == fingerprint``（调用方传入的指纹与 ``content_fingerprint``
  同源），两段皆否才取 now。

不在本模块内：联邦物化、快照读写、prune、源状态记录、
刷新策略解析（用户覆盖 > 推断）与静态复查间隔的配置读取；
调度到期判定（``_is_due``，含 static 复查间隔与上次失败口径）
已抽至 ``ott_sdk.snapshot_schedule``（Phase 3b-part26），以及
``existing is None`` 时服务层从存储补读旧快照的分支（调用方
薄壳保留）。
"""

from __future__ import annotations

import hashlib
import json
import math
from typing import Any

# 归属元数据字段：与原 _snapshot_unchanged 的比对表逐项一致。
_ATTRIBUTION_FIELDS = (
    "_repo_id",
    "_repo_name",
    "_repo_url",
    "_repo_max_entries",
    "_repo_trust_state",
    "_source_label",
    "_source_type",
    "_refresh_policy",
)


# ADR-724：指纹/比对字段形状口径（身份整串拒绝、展示截断、
# 计数钳界、正文保全换孤立代理；容器不 str() 冒充进指纹）。
_MAX_IDENTITY_CHARS = 4096
_MAX_TIMESTAMP = 253402300799.0
_MAX_COUNT = 10**15


def _clean_identity(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        return ""
    if len(value) > _MAX_IDENTITY_CHARS or "\x00" in value:
        return ""
    if any(0xD800 <= ord(ch) <= 0xDFFF for ch in value):
        return ""
    return value


def _clean_text(value: Any, max_chars: int) -> str:
    if not isinstance(value, str):
        return ""
    return value.encode("utf-8", errors="replace").decode("utf-8")[:max_chars]


def _clean_count(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        return 0
    return min(max(value, 0), _MAX_COUNT)


def _fingerprint_count(value: Any) -> int | str:
    """指纹计数 canonical：合法 int 原样（钳界），缺失/毒化回
    旧口径空串——合法条目指纹与旧实现逐字一致不触发重写。"""
    if isinstance(value, bool) or not isinstance(value, int):
        return ""
    return min(max(value, 0), _MAX_COUNT)


def _clean_tags(value: Any) -> list[str]:
    if not isinstance(value, (list, tuple)):
        return []
    tags = [_clean_text(item, 128) for item in value[:64]]
    return sorted(tag for tag in tags if tag)


def _clean_policy(value: Any) -> dict[str, Any] | None:
    if not isinstance(value, dict):
        return None
    mode = value.get("mode")
    clean_mode = mode if mode in ("static", "interval", "on_demand") else "on_demand"
    policy: dict[str, Any] = {"mode": clean_mode}
    if "interval_seconds" in value:
        interval = value.get("interval_seconds")
        policy["interval_seconds"] = (
            min(max(interval, 0), 366 * 86400)
            if isinstance(interval, int) and not isinstance(interval, bool)
            else 0
        )
    return policy


def _attribution_value(field: str, value: Any) -> Any:
    if field == "_refresh_policy":
        return _clean_policy(value)
    if field == "_repo_max_entries":
        return _clean_count(value)
    if field in ("_repo_name", "_source_label"):
        return _clean_text(value, 512)
    return _clean_identity(value)


def content_fingerprint(entry: dict) -> str:
    """物化条目的内容指纹：展示/载入相关字段的规范化哈希。

    非 dict entry 按空条目计；字段毒化（容器/巨数/十万字展示
    字段）清洗后进指纹，不裸崩、不无界物化（ADR-724）。合法
    条目字段逐字进指纹，与旧口径一致。
    """
    if not isinstance(entry, dict):
        entry = {}
    content = entry.get("content", "")
    parts = {
        "title": _clean_text(entry.get("title", ""), 512),
        "preview": _clean_text(entry.get("preview", ""), 512),
        "content": content.encode("utf-8", errors="replace").decode("utf-8")
        if isinstance(content, str)
        else "",
        "char_count": _fingerprint_count(
            entry.get("char_count", entry.get("charCount", ""))
        ),
        "content_mode": _clean_identity(entry.get("content_mode", "")),
        "current_revision_id": _clean_identity(entry.get("current_revision_id", "")),
        "segment_count": _fingerprint_count(entry.get("segment_count", "")),
        "segment_size_hint": _fingerprint_count(entry.get("segment_size_hint", "")),
        "source_label": _clean_text(entry.get("source_label", ""), 512),
        "category": _clean_text(entry.get("category", ""), 128),
        # 权利字段进指纹（D4-part2，ADR-421）：展示相关，许可/作者一改
        # 快照即视为已变、重写；旧快照无此三字段，首次比对即触发一次补写。
        "author": _clean_text(entry.get("author", ""), 512),
        "license": _clean_text(entry.get("license", ""), 512),
        "source": _clean_text(entry.get("source", ""), 4096),
        "tags": _clean_tags(entry.get("tags", [])),
    }
    canonical = json.dumps(parts, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def snapshot_unchanged(entry: dict, existing: dict | None) -> bool:
    """内容与归属元数据是否都未变（existing 为 None 即无快照 → 已变）。"""
    if not isinstance(entry, dict) or not isinstance(existing, dict):
        return False
    old = _clean_identity(existing.get("snap_fingerprint"))
    if not old or old != content_fingerprint(entry):
        return False
    for field in _ATTRIBUTION_FIELDS:
        if _attribution_value(field, existing.get(field)) != _attribution_value(
            field, entry.get(field)
        ):
            return False
    return True


def _clean_timestamp(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    if not math.isfinite(number) or not 0.0 <= number <= _MAX_TIMESTAMP:
        return None
    return number


def next_captured_at(
    entry: dict,
    existing: dict | None,
    fingerprint: str,
    now: float,
) -> float:
    """本次物化的 captured_at：未变保留旧值，变化或全新取 now。

    now 毒化时回退旧 captured_at（合法时）或 0.0，不把 NaN/巨数
    时间戳续写进快照（ADR-724）。
    """
    clean_now = _clean_timestamp(now)
    if not isinstance(existing, dict):
        return clean_now if clean_now is not None else 0.0
    if snapshot_unchanged(entry, existing) or (
        _clean_identity(existing.get("snap_fingerprint"))
        and _clean_identity(existing.get("snap_fingerprint"))
        == _clean_identity(fingerprint)
    ):
        # 内容未变（或仅归属元数据变化补写字段）：保留旧 captured_at；
        # ADR-660：旧值非有限/非数值/超大 int 时回 now，不把毒时间戳续写。
        old = _clean_timestamp(existing.get("captured_at"))
        if old is not None:
            return old
        return clean_now if clean_now is not None else 0.0
    return clean_now if clean_now is not None else 0.0
