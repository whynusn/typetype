from ...models.dto.trainer import TrainerCatalogItem, TrainerLexicon
from ...ports.trainer_repository import TrainerRepository
from ...utils.safe_numbers import MAX_QT_INT, clamp_integral, is_valid_identity_text

# ADR-719：与 trainer adapter（ADR-718）同界限——身份整串拒绝
# 不截断，毒化入参不派发仓储；组大小/预览上限钳界。
_MAX_ID_CHARS = 512
_MAX_GROUP_SIZE = 100_000
_MAX_PREVIEW_CHARS = 1_000_000


def _valid_id(trainer_id: object) -> bool:
    return is_valid_identity_text(trainer_id, _MAX_ID_CHARS)


class TrainerGateway:
    """练单器应用层网关。"""

    def __init__(self, repository: TrainerRepository) -> None:
        self._repository = repository

    def list_trainers(self) -> list[TrainerCatalogItem]:
        result = self._repository.list_trainers()
        return result if isinstance(result, list) else []

    def load_lexicon(self, trainer_id: str, group_size: int) -> TrainerLexicon:
        if not _valid_id(trainer_id):
            raise ValueError("invalid trainer id")
        raw_size = clamp_integral(group_size, -(2**63), 2**63, -(10**30))
        if raw_size <= 0:
            raise ValueError("group_size must be greater than 0")
        size = min(raw_size, _MAX_GROUP_SIZE)
        return self._repository.load_lexicon(trainer_id, size)

    def load_preview(self, trainer_id: str, max_chars: int = 4000) -> str:
        if not _valid_id(trainer_id):
            raise ValueError("invalid trainer id")
        limit = clamp_integral(max_chars, 0, _MAX_PREVIEW_CHARS, 4000)
        result = self._repository.load_preview(trainer_id, limit)
        return result if isinstance(result, str) else ""

    def save_current_segment(self, trainer_id: str, segment_index: int) -> bool:
        index = clamp_integral(segment_index, 0, MAX_QT_INT, -1)
        if not _valid_id(trainer_id) or index < 0:
            return False
        return self._repository.save_current_segment(trainer_id, index) is True

    def flush_pending(self) -> bool:
        flush = getattr(self._repository, "flush_pending", None)
        # ADR-683 口径：显式 False 才算失败，旧替身回 None 按成功。
        return flush() is not False if callable(flush) else True

    def load_current_segment(self, trainer_id: str) -> int | None:
        if not _valid_id(trainer_id):
            return None
        index = clamp_integral(
            self._repository.load_current_segment(trainer_id), 0, MAX_QT_INT, -1
        )
        return index if index >= 0 else None
