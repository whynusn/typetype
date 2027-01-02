from ...domain.services.trainer_service import TrainerService
from ...models.dto.trainer import TrainerSegment
from ...utils.safe_numbers import MAX_QT_INT, clamp_integral, is_valid_identity_text

# ADR-719：段参数校验在派发 service 之前——full_shuffle 只认
# 真 bool（"false" 不触发全量乱序），seed 只认生成口径整数。
_MAX_ID_CHARS = 512
_MAX_GROUP_SIZE = 100_000


class LoadTrainerSegmentUseCase:
    """练单器段落加载与导航用例。"""

    def __init__(self, service: TrainerService) -> None:
        self._service = service

    def load_segment(
        self,
        trainer_id: str,
        *,
        segment_index: int,
        group_size: int,
        full_shuffle: bool = False,
        seed: int | None = None,
    ) -> TrainerSegment:
        if not is_valid_identity_text(trainer_id, _MAX_ID_CHARS):
            raise ValueError("invalid trainer id")
        raw_group = clamp_integral(group_size, -(2**63), 2**63, -(10**30))
        if raw_group <= 0:
            raise ValueError("group_size must be greater than 0")
        clean_group = min(raw_group, _MAX_GROUP_SIZE)
        clean_seed = None if seed is None else clamp_integral(seed, 0, 2**63 - 1, -1)
        return self._service.load_trainer(
            trainer_id,
            group_size=clean_group,
            segment_index=(
                None
                if segment_index is None
                else clamp_integral(segment_index, 1, MAX_QT_INT, 1)
            ),
            full_shuffle=full_shuffle is True,
            seed=clean_seed if clean_seed is not None and clean_seed >= 0 else None,
        )

    def current_segment(self) -> TrainerSegment:
        return self._service.current_segment()

    def next_segment(self) -> TrainerSegment:
        return self._service.next_segment()

    def previous_segment(self) -> TrainerSegment:
        return self._service.previous_segment()

    def set_segment(self, index: int) -> TrainerSegment:
        """设置指定段落的 index，不重新加载词库。"""
        return self._service.set_segment(clamp_integral(index, 1, MAX_QT_INT, 1))

    def shuffle_current_group(self) -> TrainerSegment:
        return self._service.shuffle_current_group()
