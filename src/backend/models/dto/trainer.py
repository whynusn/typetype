from dataclasses import dataclass

from .._shape import content_text, count, display, identity, metric, str_tuple


@dataclass(frozen=True)
class TrainerCatalogItem:
    trainer_id: str
    title: str
    path: str
    entry_count: int
    modified_timestamp: float

    def __post_init__(self) -> None:
        # ADR-723：id/path 身份整串拒绝、title 展示截断、计数/
        # 时间戳钳界。
        object.__setattr__(self, "trainer_id", identity(self.trainer_id))
        object.__setattr__(self, "title", display(self.title))
        object.__setattr__(self, "path", identity(self.path))
        object.__setattr__(self, "entry_count", count(self.entry_count))
        object.__setattr__(self, "modified_timestamp", metric(self.modified_timestamp))


@dataclass(frozen=True)
class TrainerLexicon:
    trainer_id: str
    title: str
    mode: str
    groups: tuple[tuple[str, ...], ...]
    group_size: int

    def __post_init__(self) -> None:
        # ADR-723：groups 深拷贝为 tuple-of-tuple（list 别名断开、
        # str 不逐字拆、非 str 条目丢弃）；mode 展示截断。
        object.__setattr__(self, "trainer_id", identity(self.trainer_id))
        object.__setattr__(self, "title", display(self.title))
        object.__setattr__(self, "mode", display(self.mode))
        groups: tuple[tuple[str, ...], ...] = ()
        if isinstance(self.groups, (list, tuple)):
            groups = tuple(str_tuple(group) for group in self.groups)
        object.__setattr__(self, "groups", groups)
        object.__setattr__(self, "group_size", count(self.group_size))


@dataclass(frozen=True)
class TrainerSegment:
    trainer_id: str
    title: str
    content: str
    items: tuple[str, ...]
    index: int
    total: int
    mode: str
    group_size: int

    def __post_init__(self) -> None:
        # ADR-723：content 正文无上限；items 拷贝为 tuple
        # （str 不逐字拆）；index/total/group_size 钳界。
        object.__setattr__(self, "trainer_id", identity(self.trainer_id))
        object.__setattr__(self, "title", display(self.title))
        object.__setattr__(self, "content", content_text(self.content))
        object.__setattr__(self, "items", str_tuple(self.items))
        object.__setattr__(self, "index", count(self.index))
        object.__setattr__(self, "total", count(self.total))
        object.__setattr__(self, "mode", display(self.mode))
        object.__setattr__(self, "group_size", count(self.group_size))
