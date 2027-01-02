"""OTT 分段提供器工厂端口（ADR-483，治 Bridge 直引 Integration 类）。

Bridge 不再直接持有 OttSegmentProvider 类，也不再以懒加载兜底默认实现；
联邦分段提供器的创建收敛到本端口，Bridge 只调工厂。
实现类：integration.ott_segment_provider_factory.OttSegmentProviderFactory
（与本协议同名、不同模块；结构化类型，不必继承本协议）。
"""

from __future__ import annotations

from typing import Protocol

from .text_segment_provider import TextSegmentProvider


class OttSegmentSource(Protocol):
    """按 entry/revision 取服务端分段的只读源（OttSegmentProvider 的构造依赖）。"""

    def fetch_ott_segment(
        self,
        entry_id: str,
        revision_id: str,
        segment_index: int,
        source_segment_size: int = 1000,
    ) -> dict | None: ...


class OttSegmentProviderFactory(Protocol):
    """创建 OTT 分段提供器的工厂协议（每次 create 新建一个提供器实例）。"""

    def create(
        self,
        source: OttSegmentSource,
        entry_id: str,
        revision_id: str,
        total_chars: int,
        source_segment_size: int = 1000,
    ) -> TextSegmentProvider: ...
