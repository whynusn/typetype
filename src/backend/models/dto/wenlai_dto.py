from dataclasses import dataclass
from enum import Enum

from ...utils.safe_numbers import clamp_integral
from .._shape import content_text, count, display, identity, metric

_MAX_TOKEN_CHARS = 16_384  # 与 provider 既有界一致
_MAX_USER_ID = 10**15


class WenlaiDirection(str, Enum):
    NEXT = "next"
    PREV = "prev"


@dataclass(frozen=True)
class WenlaiLoginResult:
    token: str
    user_id: int
    username: str
    display_name: str = ""

    def __post_init__(self) -> None:
        # ADR-723：token 身份整串拒绝（16384，与 provider 同界）、
        # user_id 钳界（bool/字符串不冒充）、名字展示截断。
        object.__setattr__(self, "token", identity(self.token, _MAX_TOKEN_CHARS))
        object.__setattr__(
            self,
            "user_id",
            clamp_integral(self.user_id, -_MAX_USER_ID, _MAX_USER_ID, 0),
        )
        object.__setattr__(self, "username", display(self.username))
        object.__setattr__(self, "display_name", display(self.display_name))


@dataclass(frozen=True)
class WenlaiDifficulty:
    id: int
    name: str
    count: int = 0

    def __post_init__(self) -> None:
        object.__setattr__(self, "id", count(self.id))
        object.__setattr__(self, "name", display(self.name))
        object.__setattr__(self, "count", count(self.count))


@dataclass(frozen=True)
class WenlaiCategory:
    code: str
    name: str

    def __post_init__(self) -> None:
        # code 是身份（换段回退键）：整串拒绝不截断。
        object.__setattr__(self, "code", identity(self.code, 512))
        object.__setattr__(self, "name", display(self.name))


@dataclass(frozen=True)
class WenlaiText:
    title: str
    content: str
    mark: str = ""
    book_id: int = 0
    sort_num: int = 0
    end_sort_num: int = 0
    end_chars: str = ""
    start_chars: str = ""
    category: str = ""
    difficulty_level: int = 0
    difficulty_label: str = ""
    difficulty_score: float = 0.0

    def __post_init__(self) -> None:
        # ADR-723：content 正文无上限只防非 str；title/mark/
        # label 展示截断（4096 与 provider 字段界一致）；category 身份整串拒绝；计数钳界
        # （sort_num=True 不再展示 True）；difficulty_score
        # 有限钳制（NaN/字符串不再裸崩/展示 nan）；
        # start/end_chars 是续段锚点文本，只认 str 不截断。
        object.__setattr__(self, "title", display(self.title, 4096))
        object.__setattr__(self, "content", content_text(self.content))
        object.__setattr__(self, "mark", display(self.mark, 4096))
        object.__setattr__(self, "book_id", count(self.book_id))
        object.__setattr__(self, "sort_num", count(self.sort_num))
        object.__setattr__(self, "end_sort_num", count(self.end_sort_num))
        object.__setattr__(self, "end_chars", content_text(self.end_chars))
        object.__setattr__(self, "start_chars", content_text(self.start_chars))
        object.__setattr__(self, "category", identity(self.category, 4096))
        object.__setattr__(self, "difficulty_level", count(self.difficulty_level))
        object.__setattr__(
            self, "difficulty_label", display(self.difficulty_label, 4096)
        )
        object.__setattr__(self, "difficulty_score", metric(self.difficulty_score))

    @property
    def display_title(self) -> str:
        label = self.difficulty_label if isinstance(self.difficulty_label, str) else ""
        title = self.title if isinstance(self.title, str) else ""
        if label:
            return f"[{label}({metric(self.difficulty_score):.2f})]{title}"
        return title

    @property
    def difficulty_text(self) -> str:
        label = self.difficulty_label if isinstance(self.difficulty_label, str) else ""
        if label:
            return f"{label}({metric(self.difficulty_score):.2f})"
        return ""

    @property
    def progress_text(self) -> str:
        mark = self.mark if isinstance(self.mark, str) else ""
        sort_num = count(self.sort_num)
        if not mark:
            return str(sort_num) if sort_num > 0 else ""
        if "-" not in mark:
            return mark
        current, total = mark.split("-", 1)
        current = str(sort_num) if sort_num > 0 else current
        return f"{current}/{total}" if total else current

    @property
    def sender_content(self) -> str:
        """渲染为 TypeSunny 晴发文发文格式。"""
        content = self.content if isinstance(self.content, str) else ""
        mark = self.mark if isinstance(self.mark, str) else ""
        lines = [
            f"{self.display_title} [字数{len(content)}]",
            content,
        ]
        if mark:
            lines.append(f"-----第{mark}段-晴发文")
        else:
            lines.append("-----晴发文")
        return "\n".join(lines)
