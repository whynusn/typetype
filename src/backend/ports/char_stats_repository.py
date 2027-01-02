from typing import Protocol, runtime_checkable

from ..models.entity.char_stat import CharStat


@runtime_checkable
class CharStatsRepository(Protocol):
    """字符统计持久化协议。

    负责将 CharStat 实体与存储介质（SQLite 等）之间的读写解耦。
    """

    def init_db(self) -> None:
        """初始化数据库（创建表结构）。"""
        ...

    def get(self, char: str) -> CharStat | None:
        """获取单个字符的统计。"""
        ...

    def get_batch(self, chars: list[str]) -> list[CharStat]:
        """批量获取字符统计。"""
        ...

    def get_chars_by_sort(
        self,
        sort_mode: str = "error_rate",
        weights: dict | None = None,
        n: int = 10,
        recent_days: int = 0,
    ) -> list[CharStat]:
        """按指定排序模式获取薄弱字列表。

        Args:
            sort_mode: 排序模式 — "error_rate" | "error_count" | "weighted"
            weights: weighted 模式的权重 {"error_rate": float, "total_count": float, "error_count": float}
            n: 返回数量
        """
        ...

    def get_weakest_chars(self, n: int) -> list[CharStat]:
        """获取最薄弱的 n 个字符统计"""
        ...

    def save(self, stat: CharStat) -> None:
        """保存单个字符的统计（插入或更新）。"""
        ...

    def save_batch(self, stats: list[CharStat]) -> None:
        """批量保存字符统计。"""
        ...

    def get_all(self) -> list[CharStat]:
        """获取全部字符统计。"""
        ...

    def get_dirty(self) -> list[CharStat]:
        """获取自上次同步以来变更过的字符统计（is_dirty=1 的行）。

        增量快照导出的数据源（Phase 6-part2，见 ADR-132）。
        """
        ...

    def mark_synced(self, chars: list[str], synced_at: str) -> None:
        """把指定字符标为已同步：is_dirty 清零并写 last_synced_at。

        增量快照导出的水位推进（Phase 6-part2）。空列表时无操作。
        """
        ...

    def replace_all(self, stats: list[CharStat]) -> None:
        """原子替换整张表：删除全部行后写入给定行集。

        恢复（Phase 6-part3）的底层原语：导入是 max 合并、不可逆，
        只有整表替换才能把一次误导入精确回滚到备份时的状态。
        写入行一律标脏（is_dirty=1、last_synced_at 清空，与
        save_batch 语义一致），恢复后的状态可经下一次增量导出
        继续传播；空列表表示清空整表。
        """
        ...
