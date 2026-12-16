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

from dataclasses import dataclass, field
from typing import Any

from ...utils.text_normalize import matches_search
from .._shape import deep_copy_json, display, identity, qt_count, str_tuple

ON_DEMAND_SOURCE_TYPES = frozenset({"ott-rule", "ott-script", "ott-bridge"})


@dataclass(frozen=True)
class RepoRef:
    """条目所属订阅（repo）。"""

    repo_id: str = ""
    name: str = ""
    url: str = ""
    trust_state: str = ""
    max_entries: int = 0

    def __post_init__(self) -> None:
        # ADR-723：直达构造同样收口（身份整串拒绝、展示截断、
        # max_entries 钳 Qt int 界）。
        object.__setattr__(self, "repo_id", identity(self.repo_id))
        object.__setattr__(self, "name", display(self.name))
        object.__setattr__(self, "url", identity(self.url))
        object.__setattr__(self, "trust_state", display(self.trust_state, 128))
        object.__setattr__(self, "max_entries", qt_count(self.max_entries))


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

    def __post_init__(self) -> None:
        # ADR-723：直达构造收口——身份整串拒绝、展示截断（preview
        # 是摘要/搜索面截 512，全文仍在 raw 载入协议里不截断）、
        # tags 只认 list/tuple 不逐字拆 str、raw 深拷贝断别名。
        object.__setattr__(self, "entry_id", identity(self.entry_id))
        object.__setattr__(self, "authority", identity(self.authority))
        object.__setattr__(self, "title", display(self.title))
        object.__setattr__(self, "source_label", display(self.source_label))
        object.__setattr__(self, "source_type", display(self.source_type, 128))
        object.__setattr__(self, "preview", display(self.preview))
        object.__setattr__(self, "category", display(self.category, 128))
        object.__setattr__(self, "tags", str_tuple(self.tags, 128)[:64])
        object.__setattr__(self, "char_count", qt_count(self.char_count))
        object.__setattr__(
            self, "rights_license", display(self.rights_license, 128) or "unknown"
        )
        object.__setattr__(self, "rights_provenance", display(self.rights_provenance))
        object.__setattr__(
            self, "rights_status", display(self.rights_status, 128) or "active"
        )
        object.__setattr__(self, "claimed_by", display(self.claimed_by, 128))
        object.__setattr__(
            self, "repo", self.repo if isinstance(self.repo, RepoRef) else RepoRef()
        )
        raw = deep_copy_json(self.raw) if isinstance(self.raw, dict) else {}
        object.__setattr__(self, "raw", raw)

    @property
    def on_demand(self) -> bool:
        """随机源（rule/script/bridge）：组内默认只显示最新一条。"""
        return (
            isinstance(self.source_type, str)
            and self.source_type in ON_DEMAND_SOURCE_TYPES
        )

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CatalogEntry:
        # ADR-723：非 dict 不裸崩，回空条目（调用方按无身份处理）。
        if not isinstance(data, dict):
            return cls(entry_id="", authority="")
        return cls(
            entry_id=identity(data.get("entry_id")),
            authority=identity(data.get("_authority"))
            or identity(data.get("authority")),
            title=display(data.get("title")),
            source_label=display(data.get("_source_label"))
            or display(data.get("source_label")),
            source_type=display(data.get("_source_type"), 128),
            # inline 全文优先作 preview 摘要源（post_init 截 512）；
            # 全文载入走 raw，不受摘要截断影响。
            preview=display(data.get("content")) or display(data.get("preview")),
            category=display(data.get("category"), 128),
            tags=str_tuple(data.get("tags"), 128)[:64],
            char_count=qt_count(data.get("char_count"))
            or qt_count(data.get("charCount")),
            rights_license=display(data.get("_rights_license"), 128) or "unknown",
            rights_provenance=display(data.get("_rights_provenance")),
            rights_status=display(data.get("_rights_status"), 128) or "active",
            claimed_by=display(data.get("_claimed_by"), 128),
            repo=RepoRef(
                repo_id=identity(data.get("_repo_id")),
                name=display(data.get("_repo_name")),
                url=identity(data.get("_repo_url")),
                trust_state=display(data.get("_repo_trust_state"), 128),
                max_entries=qt_count(data.get("_repo_max_entries")),
            ),
            raw=data,
        )

    def matches(self, needle: str) -> bool:
        """搜索命中：标题 / 源名 / 分类 / 标签 / 预览。

        ADR-691：走 ``matches_search`` 折叠单点（NFKC + casefold
        + 多词 AND），全角查询、NFD 标题、词序调换都命中；
        needle 传原文或已折叠形结果一致（折叠幂等）。
        """
        if not isinstance(needle, str):
            return False
        parts = [
            part
            for part in (self.title, self.source_label, self.category, self.preview)
            if isinstance(part, str)
        ]
        if isinstance(self.tags, (list, tuple)):
            parts.extend(tag for tag in self.tags if isinstance(tag, str))
        haystack = " ".join(parts)
        return matches_search(haystack, needle)
