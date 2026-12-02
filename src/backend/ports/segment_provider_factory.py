"""分片提供器工厂端口（ADR-484，治 Presentation/Application 直引 Integration 类）。

TextAdapter 不再直接持有 FileSegmentProvider 类、TextSessionUseCase
不再直接持有 InMemorySegmentProvider 类，也不再以懒加载兜底默认实现；
本地文件 / 内存分段提供器的创建收敛到本端口，调用方只调工厂。
实现类：integration.segment_provider_factory.SegmentProviderFactory
（与本协议同名、不同模块；结构化类型，不必继承本协议）。
"""

from __future__ import annotations

from typing import Protocol

from .text_segment_provider import TextSegmentProvider


class SegmentProviderFactory(Protocol):
    """创建本地文件 / 内存分段提供器的工厂协议（每次 create 新建一个实例）。"""

    def create_file(
        self, file_path: str, *, small_file_threshold: int = 100_000
    ) -> TextSegmentProvider:
        """建文件分段提供器（含索引缓存预热：读缓存，命中且无正文时回写）。"""
        ...

    def create_in_memory(self, text: str) -> TextSegmentProvider:
        """建内存分段提供器。"""
        ...
