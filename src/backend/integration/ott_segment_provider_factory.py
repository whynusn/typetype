"""OttSegmentProviderFactory 端口的默认实现（ADR-483）。

每次 create 新建一个 OttSegmentProvider；无状态，由 container 装配一次复用。
"""

from __future__ import annotations

from ..ports.ott_segment_provider_factory import OttSegmentSource
from ..ports.text_segment_provider import TextSegmentProvider
from .ott_segment_provider import OttSegmentProvider


class OttSegmentProviderFactory:
    """创建 OttSegmentProvider 的工厂（端口的默认实现）。"""

    def create(
        self,
        source: OttSegmentSource,
        entry_id: str,
        revision_id: str,
        total_chars: int,
        source_segment_size: int = 1000,
    ) -> TextSegmentProvider:
        return OttSegmentProvider(
            source, entry_id, revision_id, total_chars, source_segment_size
        )
