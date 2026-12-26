from dataclasses import dataclass

from .._shape import display, identity, true_bool


@dataclass(frozen=True)
class FontEntry:
    name: str
    file_path: str
    file_name: str
    is_bundled: bool

    def __post_init__(self) -> None:
        # ADR-723：name 展示截断、路径/文件名身份整串拒绝、
        # is_bundled 只认真 bool（'false' 不为真）。
        object.__setattr__(self, "name", display(self.name))
        object.__setattr__(self, "file_path", identity(self.file_path))
        object.__setattr__(self, "file_name", identity(self.file_name))
        object.__setattr__(self, "is_bundled", true_bool(self.is_bundled))
