from ...models.dto.local_article import LocalArticleCatalogItem
from ...ports.local_article_repository import LocalArticleRepository
from ...utils.safe_numbers import (
    MAX_QT_INT,
    clamp_count,
    clamp_integral,
    is_valid_identity_text,
)

# ADR-719：与 local_article adapter（ADR-718）同界限——身份整串
# 拒绝不截断，毒化入参不派发仓储（仓储未知 id 异常回显整串）；
# 段号/偏移是量不是身份，钳 Qt 界；回包 bool 只认真 True。
_MAX_ID_CHARS = 512
_MAX_PATH_CHARS = 4096
_MAX_LABEL_CHARS = 512


def _valid_id(article_id: object) -> bool:
    return is_valid_identity_text(article_id, _MAX_ID_CHARS)


def _clean_segment_index(value: object) -> int | None:
    result = clamp_integral(value, 0, MAX_QT_INT, -1)
    return result if result >= 0 else None


class LocalArticleGateway:
    """本地长文库应用层网关。"""

    def __init__(self, repository: LocalArticleRepository) -> None:
        self._repository = repository

    def list_articles(self) -> list[LocalArticleCatalogItem]:
        result = self._repository.list_articles()
        return result if isinstance(result, list) else []

    def get_article(self, article_id: str) -> LocalArticleCatalogItem:
        if not _valid_id(article_id):
            raise ValueError("invalid article id")
        return self._repository.get_article(article_id)

    def load_content(self, article_id: str) -> str:
        if not _valid_id(article_id):
            raise ValueError("invalid article id")
        result = self._repository.load_article_content(article_id)
        return result if isinstance(result, str) else ""

    def load_segment_content(self, article_id: str, start: int, length: int) -> str:
        if not _valid_id(article_id):
            raise ValueError("invalid article id")
        clean_start = clamp_integral(start, 0, MAX_QT_INT, -1)
        clean_length = clamp_integral(length, 0, MAX_QT_INT, -1)
        if clean_start < 0 or clean_length < 0:
            raise ValueError("invalid segment range")
        result = self._repository.load_article_segment(
            article_id, clean_start, clean_length
        )
        return result if isinstance(result, str) else ""

    def count_chars(self, article_id: str) -> int:
        if not _valid_id(article_id):
            raise ValueError("invalid article id")
        return clamp_count(self._repository.count_article_chars(article_id))

    def save_current_segment(self, article_id: str, segment_index: int) -> bool:
        index = _clean_segment_index(segment_index)
        if not _valid_id(article_id) or index is None:
            return False
        return self._repository.save_current_segment(article_id, index) is True

    def flush_pending(self) -> bool:
        flush = getattr(self._repository, "flush_pending", None)
        # ADR-683 口径：显式 False 才算失败，旧替身回 None 按成功。
        return flush() is not False if callable(flush) else True

    def load_current_segment(self, article_id: str) -> int | None:
        if not _valid_id(article_id):
            return None
        return _clean_segment_index(self._repository.load_current_segment(article_id))

    def resolve_article_path(self, article_id: str) -> str | None:
        if not _valid_id(article_id):
            return None
        result = self._repository.resolve_article_path(article_id)
        return result if is_valid_identity_text(result, _MAX_PATH_CHARS) else None

    def delete_article(self, article_id: str) -> bool:
        if not _valid_id(article_id):
            return False
        return self._repository.delete_article(article_id) is True

    def rename_article(self, article_id: str, new_title: str) -> bool:
        if not _valid_id(article_id) or not is_valid_identity_text(
            new_title, _MAX_LABEL_CHARS
        ):
            return False
        return self._repository.rename_article(article_id, new_title) is True
