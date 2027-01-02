from dataclasses import dataclass
from random import Random

from ...models.dto.trainer import TrainerLexicon, TrainerSegment
from ...ports.trainer_repository import TrainerRepository
from ...utils.safe_numbers import (
    MAX_QT_INT,
    clamp_integral,
    clean_bounded_text,
    is_valid_identity_text,
)

# ADR-720：domain 直达面与 usecase（ADR-719）同口径——身份
# 整串拒绝、段参数钳界、bool 只认真 bool、seed 只认生成口径
# 整数；仓储回包形状校验在写 session / 落盘进度之前，毒化
# 回包不驻留、不冒充（groups=str 此前逐字拆成段、dict 取键
# 成段、条目非 str 在 join 时先写 session 后裸崩）。
_MAX_ID_CHARS = 512
_MAX_GROUP_SIZE = 100_000
# 与仓储 ADR-677 条目上限同口径：回包条目总数封顶。
_MAX_ITEMS = 1_000_000


def _clean_seed(seed: object) -> int | None:
    if seed is None:
        return None
    cleaned = clamp_integral(seed, 0, 2**63 - 1, -1)
    return cleaned if cleaned >= 0 else None


def _clean_groups(lexicon: object) -> list[list[str]]:
    if not isinstance(lexicon, TrainerLexicon):
        raise ValueError("invalid trainer lexicon")
    raw = lexicon.groups
    if not isinstance(raw, (list, tuple)):
        raise ValueError("invalid trainer lexicon")
    groups: list[list[str]] = []
    total = 0
    for group in raw:
        if not isinstance(group, (list, tuple)):
            raise ValueError("invalid trainer lexicon")
        total += len(group)
        if total > _MAX_ITEMS:
            raise ValueError("trainer lexicon too large")
        entries: list[str] = []
        for entry in group:
            if not isinstance(entry, str):
                raise ValueError("invalid trainer lexicon")
            entries.append(entry)
        groups.append(entries)
    return groups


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
        self._randomizer = (
            randomizer
            if randomizer is not None and callable(getattr(randomizer, "shuffle", None))
            else Random()
        )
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
        if not is_valid_identity_text(trainer_id, _MAX_ID_CHARS):
            raise ValueError("invalid trainer id")
        raw_group = clamp_integral(group_size, -(2**63), 2**63, -(10**30))
        if raw_group <= 0:
            raise ValueError("group_size must be greater than 0")
        clean_group = min(raw_group, _MAX_GROUP_SIZE)

        lexicon = self._repository.load_lexicon(trainer_id, clean_group)
        groups = _clean_groups(lexicon)
        if not is_valid_identity_text(lexicon.trainer_id, _MAX_ID_CHARS):
            raise ValueError("invalid trainer lexicon")
        if full_shuffle is True and groups:
            all_entries = [e for group in groups for e in group]
            clean_seed = _clean_seed(seed)
            rng = Random(clean_seed) if clean_seed is not None else self._randomizer
            rng.shuffle(all_entries)
            groups = [
                all_entries[i : i + clean_group]
                for i in range(0, len(all_entries), clean_group)
            ]
        if segment_index is None:
            desired_index = self._repository.load_current_segment(trainer_id)
        else:
            desired_index = segment_index
        index = self._clamp_index(desired_index, len(groups))
        self._session = _TrainerSession(
            trainer_id=lexicon.trainer_id,
            title=clean_bounded_text(lexicon.title, _MAX_ID_CHARS),
            mode=clean_bounded_text(lexicon.mode, _MAX_ID_CHARS),
            group_size=clamp_integral(
                lexicon.group_size, 1, _MAX_GROUP_SIZE, clean_group
            ),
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

    def _clamp_index(self, index: object, group_count: int) -> int:
        total = max(1, group_count)
        return min(clamp_integral(index, 1, MAX_QT_INT, 1), total)
