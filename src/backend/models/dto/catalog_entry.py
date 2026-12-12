"""开源文库视图边界的类型化条目（ADR-016 B2）。

快照条目在 federation / catalog 内部仍是 dict（存储格式即 OTT 条目 +
物化时注入的 ``_repo_*`` / ``_source_*`` 归属字段）；跨到视图层时统一经
``CatalogEntry.from_dict`` 收口——下划线字段的回退规则（``_authority`` →
``authority``、``_source_label`` → ``source_label`` 等）只在这里写一次，
分组模型与后续 Python 侧逻辑不再各自猜字段名。

``raw`` 保留原始 dict：QML 载入路径（loadFederatedEntry 等）仍按原 dict
回传，DTO 不改变对外协议。
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from ...utils.text_normalize import matches_search

ON_DEMAND_SOURCE_TYPES = frozenset({"ott-rule", "ott-script", "ott-bridge"})


def _str(value: Any) -> str:
    return value if isinstance(value, str) else ""


def _int(value: Any) -> int:
    if isinstance(value, bool):
        return 0
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        # ADR-660：int(inf/nan) 抛 OverflowError/ValueError，非有限回 0。
        return int(value) if math.isfinite(value) else 0
    return 0


# ADR-716：视图边界有界化。身份字段超长整串拒绝（截断造碰撞，
# 与 ott_sdk.limits 展示截断/身份不截断口径一致）；展示字段截断；
# max_entries 经 maxEntries 角色进 QML，钳 Qt int 界防溢出。
_MAX_IDENTITY_CHARS = 4096
_MAX_DISPLAY_CHARS = 512
_MAX_QT_INT = 2**31 - 1


def _identity(value: Any) -> str:
    text = _str(value)
    return text if len(text) <= _MAX_IDENTITY_CHARS else ""


def _display(value: Any, max_chars: int = _MAX_DISPLAY_CHARS) -> str:
    return _str(value)[:max_chars]


def _bounded_count(value: Any) -> int:
    return min(max(_int(value), 0), _MAX_QT_INT)


@dataclass(frozen=True)
class RepoRef:
    """条目所属订阅（repo）。"""

    repo_id: str = ""
    name: str = ""
    url: str = ""
    trust_state: str = ""
    max_entries: int = 0


@dataclass(frozen=True)
class CatalogEntry:
    """开源文库列表中的一条快照（视图边界 DTO）。"""

    entry_id: str
    authority: str
    title: str = ""
    source_label: str = ""
    source_type: str = ""
    preview: str = ""
    category: str = ""
    tags: tuple[str, ...] = ()
    char_count: int = 0
    # D6 源级 rights（manifest 归一化后经 apply_repo_meta 注入）：
    # status 缺省 active（旧快照无该字段时按正常服务计）
    rights_license: str = "unknown"
    rights_provenance: str = ""
    rights_status: str = "active"
    # ADR-465：认领人（注册表 claims 经适配器注在条目 _claimed_by 上）；
    # 空串 = 未认领。只在 rights_status == unmaintained 时改变显示。
    claimed_by: str = ""
    repo: RepoRef = field(default_factory=RepoRef)
    raw: dict[str, Any] = field(default_factory=dict, compare=False, repr=False)

    @property
    def on_demand(self) -> bool:
        """随机源（rule/script/bridge）：组内默认只显示最新一条。"""
        return self.source_type in ON_DEMAND_SOURCE_TYPES

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CatalogEntry:
        tags = data.get("tags")
        return cls(
            entry_id=_identity(data.get("entry_id")),
            authority=_identity(data.get("_authority"))
            or _identity(data.get("authority")),
            title=_display(data.get("title")),
            source_label=_display(data.get("_source_label"))
            or _display(data.get("source_label")),
            source_type=_display(data.get("_source_type"), 128),
            # inline 全文（rule/script/bridge）优先，instance 用 preview 摘要；
            # 全文是载入/搜索所需不截断（raw 同样保留），只防非 str。
            preview=_str(data.get("content")) or _str(data.get("preview")),
            category=_display(data.get("category"), 128),
            tags=tuple(t[:128] for t in tags if isinstance(t, str))[:64]
            if isinstance(tags, list)
            else (),
            char_count=_bounded_count(data.get("char_count"))
            or _bounded_count(data.get("charCount")),
            rights_license=_display(data.get("_rights_license"), 128) or "unknown",
            rights_provenance=_display(data.get("_rights_provenance")),
            rights_status=_display(data.get("_rights_status"), 128) or "active",
            claimed_by=_display(data.get("_claimed_by"), 128),
            repo=RepoRef(
                repo_id=_identity(data.get("_repo_id")),
                name=_display(data.get("_repo_name")),
                url=_identity(data.get("_repo_url")),
                trust_state=_display(data.get("_repo_trust_state"), 128),
                max_entries=_bounded_count(data.get("_repo_max_entries")),
            ),
            raw=dict(data),
        )

    def matches(self, needle: str) -> bool:
        """搜索命中：标题 / 源名 / 分类 / 标签 / 预览。

        ADR-691：走 ``matches_search`` 折叠单点（NFKC + casefold
        + 多词 AND），全角查询、NFD 标题、词序调换都命中；
        needle 传原文或已折叠形结果一致（折叠幂等）。
        """
        haystack = " ".join(
            (self.title, self.source_label, self.category, " ".join(self.tags))
            + (self.preview,)
        )
        return matches_search(haystack, needle)
