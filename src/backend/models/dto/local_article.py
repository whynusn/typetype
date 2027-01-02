from dataclasses import dataclass

from .._shape import content_text, count, display, identity, metric, true_bool


@dataclass(frozen=True)
class LocalArticleCatalogItem:
    article_id: str
    title: str
    path: str
    char_count: int
    modified_timestamp: float
    is_bundled: bool = False

    def __post_init__(self) -> None:
        # ADR-723：id/path 身份整串拒绝、title 展示截断、计数/
        # 时间戳钳界、is_bundled 只认真 bool。
        object.__setattr__(self, "article_id", identity(self.article_id))
        object.__setattr__(self, "title", display(self.title))
        object.__setattr__(self, "path", identity(self.path))
        object.__setattr__(self, "char_count", count(self.char_count))
        object.__setattr__(self, "modified_timestamp", metric(self.modified_timestamp))
        object.__setattr__(self, "is_bundled", true_bool(self.is_bundled))


@dataclass(frozen=True)
class LocalArticleSegment:
    article_id: str
    title: str
    content: str
    index: int
    total: int

    def __post_init__(self) -> None:
        # ADR-723：content 正文无上限只防非 str；index/total
        # 计数钳界（段号既有语义保留，不强抬下限）。
        object.__setattr__(self, "article_id", identity(self.article_id))
        object.__setattr__(self, "title", display(self.title))
        object.__setattr__(self, "content", content_text(self.content))
        object.__setattr__(self, "index", count(self.index))
        object.__setattr__(self, "total", count(self.total))
