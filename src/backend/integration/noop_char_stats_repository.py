from ..models.entity.char_daily_stat import DailyCharStat
from ..models.entity.char_stat import CharStat


# test-only: 仅测试消费（3 个测试文件），生产未装配（container.py 无引用）；删除前需确认无生产装配
class NoopCharStatsRepository:
    """占位实现，无持久化时不影响打字功能。"""

    def init_db(self) -> None:
        pass

    def get(self, char: str) -> CharStat | None:
        return None

    def get_batch(self, chars: list[str]) -> list[CharStat]:
        return []

    def get_chars_by_sort(
        self,
        sort_mode: str = "error_rate",
        weights: dict | None = None,
        n: int = 10,
    ) -> list[CharStat]:
        return []

    def get_weakest_chars(self, n: int) -> list[CharStat]:
        return []

    def save(self, stat: CharStat) -> None:
        pass

    def save_batch(self, stats: list[CharStat]) -> None:
        pass

    def get_all(self) -> list[CharStat]:
        return []

    def get_dirty(self) -> list[CharStat]:
        return []

    def mark_synced(self, chars: list[str], synced_at: str) -> None:
        pass

    def replace_all(self, stats: list[CharStat]) -> None:
        pass

    def add_daily_batch(self, stats: list[DailyCharStat]) -> None:
        pass

    def get_daily_range(self, start_day: str, end_day: str) -> list[DailyCharStat]:
        return []
