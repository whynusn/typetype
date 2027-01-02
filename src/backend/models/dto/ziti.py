from dataclasses import dataclass

from .._shape import count, display, identity


@dataclass(frozen=True)
class ZitiScheme:
    name: str
    entry_count: int

    def __post_init__(self) -> None:
        # ADR-723：name 身份整串拒绝、计数钳界。
        object.__setattr__(self, "name", identity(self.name))
        object.__setattr__(self, "entry_count", count(self.entry_count))


@dataclass(frozen=True)
class ZitiSchemeData:
    scheme: ZitiScheme
    hints: dict[str, str]

    def __post_init__(self) -> None:
        # ADR-723：hints 拷贝断别名；键身份整串拒绝（超长键丢弃
        # 不截断冒充另一字）、值展示截断、非 str 条目丢弃。
        scheme = (
            self.scheme if isinstance(self.scheme, ZitiScheme) else ZitiScheme("", 0)
        )
        object.__setattr__(self, "scheme", scheme)
        hints: dict[str, str] = {}
        if isinstance(self.hints, dict):
            for key, value in self.hints.items():
                clean_key = identity(key)
                if clean_key and isinstance(value, str):
                    hints[clean_key] = display(value)
        object.__setattr__(self, "hints", hints)
