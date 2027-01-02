from typing import Any, Protocol


class ClipboardReader(Protocol):
    """剪贴板读取协议。"""

    def text(self) -> str: ...

    def urls(self) -> list[str]:
        """剪贴板中的 URL 列表（文件管理器复制文件时为
        file:// 列表，ADR-849）；无 URL 时回空列表。"""
        ...


class ClipboardWriter(Protocol):
    """剪贴板写入协议。"""

    def setText(self, text: str, /, mode: Any = ...) -> None: ...
