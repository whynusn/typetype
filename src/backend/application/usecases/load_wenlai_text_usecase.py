from dataclasses import dataclass

from ...models.dto.wenlai_dto import WenlaiDirection, WenlaiText
from ...ports.wenlai_provider import WenlaiAuthRequiredError
from ..gateways.wenlai_gateway import WenlaiGateway


@dataclass(frozen=True)
class WenlaiLoadResult:
    text: WenlaiText


class LoadWenlaiTextUseCase:
    """晴发文载文用例。"""

    def __init__(self, gateway: WenlaiGateway):
        self._gateway = gateway

    def _ensure_logged_in(self) -> None:
        if not self._gateway.is_logged_in():
            raise WenlaiAuthRequiredError("请先在设置页登录晴发文")

    def load_random(self) -> WenlaiLoadResult:
        self._ensure_logged_in()
        config = self._gateway.config
        text = self._gateway.fetch_random_text(
            difficulty_level=getattr(config, "difficulty_level", 0),
            length=getattr(config, "length", 0),
            strict_length=getattr(config, "strict_length", False),
            category=getattr(config, "category", ""),
        )
        return WenlaiLoadResult(text=text)

    def load_adjacent(self, current: WenlaiText, direction: str) -> WenlaiLoadResult:
        self._ensure_logged_in()
        # ADR-719：unhashable direction 不在集合成员判定处裸崩；
        # current 非 WenlaiText 不先派发后崩。
        if not isinstance(direction, str) or direction not in {
            WenlaiDirection.NEXT.value,
            WenlaiDirection.PREV.value,
        }:
            raise ValueError("direction must be 'next' or 'prev'")
        if not isinstance(current, WenlaiText):
            raise ValueError("invalid current wenlai text")
        config = self._gateway.config
        is_next = direction == "next"
        text = self._gateway.fetch_adjacent_text(
            book_id=current.book_id,
            sort_num=current.sort_num,
            direction=direction,
            category=current.category or getattr(config, "category", ""),
            end_sort_num=current.end_sort_num if is_next else 0,
            end_chars=current.end_chars if is_next else "",
            start_chars=current.start_chars if not is_next else "",
            length=getattr(config, "length", 0),
            strict_length=getattr(config, "strict_length", False),
        )
        return WenlaiLoadResult(text=text)
