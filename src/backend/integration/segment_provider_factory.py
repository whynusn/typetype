"""分片提供器工厂实现（ADR-484）。

创建 FileSegmentProvider / InMemorySegmentProvider 的唯一生产装配点；
与 ports.segment_provider_factory.SegmentProviderFactory 同名、不同模块
（ADR-482/483 同款有意为之的结构化类型同名），各导入点均显式写模块。
"""

from __future__ import annotations

from ..ports.text_segment_provider import TextSegmentProvider
from .file_segment_provider import FileSegmentProvider
from .in_memory_segment_provider import InMemorySegmentProvider


class SegmentProviderFactory:
    """创建本地文件 / 内存分段提供器（无状态，由 container 装配一次复用）。"""

    def create_file(
        self, file_path: str, *, small_file_threshold: int = 100_000
    ) -> TextSegmentProvider:
        provider = FileSegmentProvider(
            file_path, small_file_threshold=small_file_threshold
        )
        # 索引缓存预热（原 text_adapter.buildFileTextSession 的序列，原样移入）：
        # 先读缓存；命中且只有索引、无正文（大文件）时回写同一份索引。
        provider.load_index_cache()
        if provider._index and not provider._text:
            provider.save_index_cache()
        return provider

    def create_in_memory(self, text: str) -> TextSegmentProvider:
        return InMemorySegmentProvider(text)
