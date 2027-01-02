from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from ...utils.safe_numbers import clean_text_id
from .._shape import content_text, count, display, identity


class TextKind(StrEnum):
    """文本来源类型。"""

    MEMORY_TEXT = "memory_text"
    LOCAL_SOURCE = "local_source"
    LOCAL_ARTICLE = "local_article"
    TRAINER = "trainer"
    REMOTE_TEXT = "remote_text"
    CLIPBOARD = "clipboard"
    OTT = "ott"


@dataclass(frozen=True)
class TextHandle:
    kind: TextKind
    identifier: str
    title: str
    char_count: int
    version: str
    source_key: str = ""
    server_text_id: int | None = None

    def __post_init__(self) -> None:
        # ADR-723：kind 只认枚举（合法值字符串归一、其余回
        # MEMORY_TEXT）；identifier/source_key 身份整串拒绝、
        # version 身份整串拒绝（128，与 adapter 既有界一致）、
        # title 展示截断、计数钳界、server_text_id 身份非法
        # 回 None 不钳制冒充。
        kind = self.kind
        if not isinstance(kind, TextKind):
            try:
                kind = TextKind(kind) if isinstance(kind, str) else TextKind.MEMORY_TEXT
            except ValueError:
                kind = TextKind.MEMORY_TEXT
        object.__setattr__(self, "kind", kind)
        object.__setattr__(self, "identifier", identity(self.identifier))
        object.__setattr__(self, "title", display(self.title))
        object.__setattr__(self, "char_count", count(self.char_count))
        object.__setattr__(self, "version", identity(self.version, 128))
        object.__setattr__(self, "source_key", identity(self.source_key))
        cleaned_id = clean_text_id(self.server_text_id)
        object.__setattr__(self, "server_text_id", cleaned_id if cleaned_id else None)


@dataclass(frozen=True)
class SegmentResult:
    content: str
    index: int
    total: int

    def __post_init__(self) -> None:
        # ADR-723：content 正文无上限只防非 str；index/total 钳界。
        object.__setattr__(self, "content", content_text(self.content))
        object.__setattr__(self, "index", count(self.index))
        object.__setattr__(self, "total", count(self.total))
