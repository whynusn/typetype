"""获取的文本结果。

用于封装从服务器获取的文本数据，包含 id 和 content。
支持 OTT 多条目格式（entries 数组）。
"""

from dataclasses import dataclass, field
from typing import Any

from ...utils.safe_numbers import clean_text_id
from .._shape import content_text, dict_list, display, identity, qt_count


@dataclass
class FetchedText:
    """从服务器获取的文本结果。

    content/title 始终指向最新条目的内容（向后兼容）。
    entries 提供所有历史条目列表（OTT v1+ 格式）。
    """

    content: str
    text_id: int | None = None
    title: str = ""
    entries: list[dict[str, Any]] = field(default_factory=list)
    source_key: str = ""
    entry_id: str = ""
    revision_id: str = ""
    content_hash: str = ""
    content_mode: str = "inline"
    segment_count: int = 0
    segment_size_hint: int = 0

    def __post_init__(self) -> None:
        # ADR-723：直达构造收口——content 正文无上限只防非 str；
        # 身份整串拒绝、title 展示截断、entries 深拷贝断别名、
        # 计数钳 Qt 界（NaN/巨数/字符串数字不驻留）。text_id 是
        # 身份：非法回 None（无身份），不钳制冒充。
        self.content = content_text(self.content)
        cleaned_id = clean_text_id(self.text_id)
        self.text_id = cleaned_id if cleaned_id else None
        self.title = display(self.title)
        self.entries = dict_list(self.entries)
        self.source_key = identity(self.source_key)
        self.entry_id = identity(self.entry_id)
        self.revision_id = identity(self.revision_id)
        self.content_hash = identity(self.content_hash)
        self.content_mode = display(self.content_mode, 128) or "inline"
        self.segment_count = qt_count(self.segment_count)
        self.segment_size_hint = qt_count(self.segment_size_hint)
