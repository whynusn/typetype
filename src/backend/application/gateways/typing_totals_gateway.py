from collections.abc import Callable
from datetime import date
from typing import Any

from ...ports.typing_totals_store import TypingTotalsStore
from ...utils.safe_numbers import MAX_SAFE_COUNT, clamp_count

_MAX_DAILY_KEYS = 3660


def _is_iso_date_key(key: Any) -> bool:
    """daily 键规范形 YYYY-MM-DD 且为真实日期（周日期等变体拒绝）。"""
    if not isinstance(key, str) or len(key) != 10:
        return False
    try:
        return date.fromisoformat(key).isoformat() == key
    except ValueError:
        return False


class TypingTotalsGateway:
    """维护已完成跟打的今日字数和总字数。"""

    def __init__(
        self,
        store: TypingTotalsStore,
        today_provider: Callable[[], date] = date.today,
    ) -> None:
        self._store = store
        self._today_provider = today_provider

    @property
    def today_chars(self) -> int:
        data = self._load_normalized()
        return data["daily"].get(self._today_key(), 0)

    @property
    def total_chars(self) -> int:
        return self._load_normalized()["total_chars"]

    def record_session(self, char_count: int) -> None:
        # ADR-681：增量与落盘值同过值域封顶，毒化大数不再永驻。
        increment = clamp_count(char_count)
        if increment <= 0:
            return
        data = self._load_normalized()
        today_key = self._today_key()
        data["total_chars"] = min(data["total_chars"] + increment, MAX_SAFE_COUNT)
        data["daily"][today_key] = min(
            data["daily"].get(today_key, 0) + increment, MAX_SAFE_COUNT
        )
        self._store.save(data)

    def _today_key(self) -> str:
        return self._today_provider().isoformat()

    def _load_normalized(self) -> dict[str, Any]:
        # ADR-681：daily 键只认规范 ISO 日期，垃圾键（同步冲突/
        # 手改毒化曾实测 5 万个）读回即剔除，下一次保存落盘自愈；
        # 条数上限与日历史展开上限同口径（ADR-677 的 3660 天），
        # 超限保留最近日期。
        raw = self._store.load()
        daily_raw = raw.get("daily", {})
        daily = daily_raw if isinstance(daily_raw, dict) else {}
        cleaned = {
            key: self._safe_int(value)
            for key, value in daily.items()
            if _is_iso_date_key(key)
        }
        if len(cleaned) > _MAX_DAILY_KEYS:
            cleaned = dict(sorted(cleaned.items())[-_MAX_DAILY_KEYS:])
        return {
            "total_chars": self._safe_int(raw.get("total_chars")),
            "daily": cleaned,
        }

    @staticmethod
    def _safe_int(value: Any) -> int:
        return clamp_count(value)
