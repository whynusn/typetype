from ...models.dto.local_article import LocalArticleSegment
from ...utils.safe_numbers import (
    MAX_QT_INT,
    clamp_count,
    clamp_integral,
    clean_bounded_text,
    is_valid_identity_text,
)
from ..gateways.local_article_gateway import LocalArticleGateway

# ADR-719：段参数校验在派发网关之前（毒化不占 loading/不写
# 进度），回包计数钳 Qt 界、标题展示截断、内容只认 str。
_MAX_ID_CHARS = 512
_MAX_LABEL_CHARS = 512
_MAX_SEGMENT_SIZE = 1_000_000


class LoadLocalArticleSegmentUseCase:
    """加载本地长文的指定分段。"""

    def __init__(self, gateway: LocalArticleGateway) -> None:
        self._gateway = gateway

    def load_segment(
        self,
        article_id: str,
        *,
        segment_index: int,
        segment_size: int,
    ) -> LocalArticleSegment:
        if not is_valid_identity_text(article_id, _MAX_ID_CHARS):
            raise ValueError("invalid article id")
        raw_size = clamp_integral(segment_size, -(2**63), 2**63, -(10**30))
        if raw_size <= 0:
            raise ValueError("segment_size must be greater than 0")
        clean_size = min(raw_size, _MAX_SEGMENT_SIZE)
        clean_index = clamp_integral(segment_index, 1, MAX_QT_INT, 1)

        article = self._gateway.get_article(article_id)
        char_count = clamp_count(self._gateway.count_chars(article_id))
        total = max(1, (char_count + clean_size - 1) // clean_size)
        total = min(total, MAX_QT_INT)
        index = min(clean_index, total)
        start = (index - 1) * clean_size
        content = self._gateway.load_segment_content(article_id, start, clean_size)
        # ADR-684：仓储内暂存降级（返回 False 不抛），不再吞错
        # 丢状态；下次保存 / 退出 flush 重试。
        self._gateway.save_current_segment(article_id, index)

        return LocalArticleSegment(
            article_id=article_id,
            title=clean_bounded_text(getattr(article, "title", ""), _MAX_LABEL_CHARS),
            content=content if isinstance(content, str) else "",
            index=index,
            total=total,
        )
