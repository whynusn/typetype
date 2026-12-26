from typing import Protocol, runtime_checkable

from ..models.entity.char_daily_stat import DailyCharStat


@runtime_checkable
class CharDailyStatsRepository(Protocol):
    """日粒度字符统计持久化协议（Phase 9-part1，见 ADR-153）。

    与 CharStatsRepository 分离成独立协议：旧的累计协议一行不改，
    旧实现（测试替身等）不因新增日粒度能力而被迫实现新方法；
    CharStatsService 在日仓缺失时把日记录静默降级为不记录，
    累计统计路径不受影响。
    """

    def add_daily_batch(self, stats: list[DailyCharStat]) -> None:
        """把一批日行加法合并进库（同 (day, char) 相加，见 add()）。

        空列表时无操作。本方法是日粒度唯一的写入口：Service 的
        flush 只写自上次 flush 以来新增的待落库行，故加法合并
        不会重复计数；直接对同一行调两次本方法会 double-count，
        调用方不得把已落库的行再次传入。
        """
        ...

    def get_daily_range(self, start_day: str, end_day: str) -> list[DailyCharStat]:
        """取 [start_day, end_day] 闭区间内的全部日行，按 (day, char) 排序。

        日期格式 YYYY-MM-DD；start_day > end_day 时返回空列表。
        """
        ...
