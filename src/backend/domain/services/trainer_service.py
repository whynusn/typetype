from dataclasses import dataclass
from random import Random

from ...models.dto.trainer import TrainerSegment
from ...ports.trainer_repository import TrainerRepository


@dataclass
class _TrainerSession:
    # ADR-677：只留元数据，不再与 groups 双持整库条目
    # （lexicon.groups 元组与 groups 列表各一份引用表）。
    trainer_id: str
    title: str
    mode: str
    group_size: int
    groups: list[list[str]]
    index: int


class TrainerService:
    """练单器当前词库与段落状态。"""

    def __init__(
        self,
        repository: TrainerRepository,
        randomizer: Random | None = None,
    ) -> None:
        self._repository = repository
        self._randomizer = randomizer or Random()
        self._session: _TrainerSession | None = None

    def load_trainer(
        self,
        trainer_id: str,
        *,
        group_size: int,
        segment_index: int | None = None,
        full_shuffle: bool = False,
        seed: int | None = None,
    ) -> TrainerSegment:
        if group_size <= 0:
            raise ValueError("group_size must be greater than 0")

        lexicon = self._repository.load_lexicon(trainer_id, group_size)
        groups = [list(group) for group in lexicon.groups]
        if full_shuffle and groups:
            all_entries = [e for group in groups for e in group]
            rng = Random(seed) if seed is not None else self._randomizer
            rng.shuffle(all_entries)
            groups = [
                all_entries[i : i + group_size]
                for i in range(0, len(all_entries), group_size)
            ]
        desired_index = segment_index
        if desired_index is None:
            desired_index = self._repository.load_current_segment(trainer_id)
        index = self._clamp_index(desired_index or 1, len(groups))
        self._session = _TrainerSession(
            trainer_id=lexicon.trainer_id,
            title=lexicon.title,
            mode=lexicon.mode,
            group_size=lexicon.group_size,
            groups=groups,
            index=index,
        )
        self._save_progress()
        return self.current_segment()

    def current_segment(self) -> TrainerSegment:
        session = self._require_session()
        group = session.groups[session.index - 1] if session.groups else []
        return TrainerSegment(
            trainer_id=session.trainer_id,
            title=session.title,
            content="".join(group),
            items=tuple(group),
            index=session.index,
            total=max(1, len(session.groups)),
            mode=session.mode,
            group_size=session.group_size,
        )

    def next_segment(self) -> TrainerSegment:
        session = self._require_session()
        session.index = self._clamp_index(session.index + 1, len(session.groups))
        self._save_progress()
        return self.current_segment()

    def previous_segment(self) -> TrainerSegment:
        session = self._require_session()
        session.index = self._clamp_index(session.index - 1, len(session.groups))
        self._save_progress()
        return self.current_segment()

    def set_segment(self, index: int) -> TrainerSegment:
        """设置指定段落的 index，不重新加载词库。

        用于随机模式或恢复进度时，直接跳转到指定段落。
        """
        session = self._require_session()
        session.index = self._clamp_index(index, len(session.groups))
        self._save_progress()
        return self.current_segment()

    def shuffle_current_group(self) -> TrainerSegment:
        session = self._require_session()
        if session.groups:
            self._randomizer.shuffle(session.groups[session.index - 1])
        return self.current_segment()

    def _require_session(self) -> _TrainerSession:
        if self._session is None:
            raise RuntimeError("trainer not loaded")
        return self._session

    def _save_progress(self) -> None:
        # ADR-684：仓储内暂存降级（返回 False 不抛），不再吞错
        # 丢状态；下次保存 / 退出 flush 重试。
        session = self._require_session()
        self._repository.save_current_segment(
            session.trainer_id,
            session.index,
        )

    def _clamp_index(self, index: int, group_count: int) -> int:
        total = max(1, group_count)
        return min(max(index, 1), total)
