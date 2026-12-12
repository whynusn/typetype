from collections.abc import Callable
from datetime import date
from typing import Any

from ...ports.typing_totals_store import TypingTotalsStore
from ...utils.logger import log_warning
from ...utils.safe_numbers import MAX_SAFE_COUNT, clamp_count, clamp_integral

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
        # ADR-682：落盘失败的增量暂存内存，读路径照常计入，
        # 下一次 record_session/flush 重试；原子写失败目标文件
        # 保持原样（ADR-656），重试不会重复计数。
        self._pending_total = 0
        self._pending_daily: dict[str, int] = {}

    @property
    def today_chars(self) -> int:
        data = self._load_normalized()
        return data["daily"].get(self._today_key(), 0)

    @property
    def total_chars(self) -> int:
        return self._load_normalized()["total_chars"]

    def record_session(self, char_count: int) -> bool:
        """记一笔字数；落盘失败暂存待重试并返回 False。"""
        # ADR-681：增量与落盘值同过值域封顶，毒化大数不再永驻。
        # ADR-719：只认整数增量，True/"5"/3.7 不冒充字数。
        increment = clamp_integral(char_count, 0, MAX_SAFE_COUNT, 0)
        if increment > 0:
            today_key = self._today_key()
            self._pending_total = min(self._pending_total + increment, MAX_SAFE_COUNT)
            self._pending_daily[today_key] = min(
                self._pending_daily.get(today_key, 0) + increment,
                MAX_SAFE_COUNT,
            )
            if len(self._pending_daily) > _MAX_DAILY_KEYS:
                self._pending_daily = dict(
                    sorted(self._pending_daily.items())[-_MAX_DAILY_KEYS:]
                )
        return self.flush_pending()

    def flush_pending(self) -> bool:
        """重试暂存增量落盘；无暂存或落盘成功返回 True。"""
        if not self._pending_total and not self._pending_daily:
            return True
        data = self._load_normalized()
        try:
            self._store.save(data)
        except OSError as e:
            log_warning(f"打字字数汇总落盘失败，暂存内存待重试: {e}")
            return False
        self._pending_total = 0
        self._pending_daily = {}
        return True

    def _today_key(self) -> str:
        today = self._today_provider()
        if not isinstance(today, date):
            today = date.today()
        return today.isoformat()

    def _load_normalized(self) -> dict[str, Any]:
        # ADR-681：daily 键只认规范 ISO 日期，垃圾键（同步冲突/
        # 手改毒化曾实测 5 万个）读回即剔除，下一次保存落盘自愈；
        # 条数上限与日历史展开上限同口径（ADR-677 的 3660 天），
        # 超限保留最近日期。
        raw = self._store.load()
        if not isinstance(raw, dict):
            raw = {}
        daily_raw = raw.get("daily", {})
        daily = daily_raw if isinstance(daily_raw, dict) else {}
        cleaned = {
            key: self._safe_int(value)
            for key, value in daily.items()
            if _is_iso_date_key(key)
        }
        if len(cleaned) > _MAX_DAILY_KEYS:
            cleaned = dict(sorted(cleaned.items())[-_MAX_DAILY_KEYS:])
        # ADR-682：待落盘增量叠加到磁盘值（饱和封顶），落盘
        # 成功即清空暂存，不会重复计数。
        for key, value in self._pending_daily.items():
            cleaned[key] = min(cleaned.get(key, 0) + value, MAX_SAFE_COUNT)
        if len(cleaned) > _MAX_DAILY_KEYS:
            cleaned = dict(sorted(cleaned.items())[-_MAX_DAILY_KEYS:])
        return {
            "total_chars": min(
                self._safe_int(raw.get("total_chars")) + self._pending_total,
                MAX_SAFE_COUNT,
            ),
            "daily": cleaned,
        }

    @staticmethod
    def _safe_int(value: Any) -> int:
        return clamp_count(value)
