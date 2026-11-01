import sqlite3
import threading
from datetime import datetime
from pathlib import Path

from ..models.entity.char_daily_stat import DailyCharStat
from ..models.entity.char_stat import CharStat


class SqliteCharStatsRepository:
    """基于 SQLite 的字符统计持久化实现。

    连接管理：进程内单连接复用（惰性创建），全部访问经 Lock 串行化——
    调用方既有主线程（打字路径逐字 get）也有 QThreadPool 线程
    （flush_async 的 save_batch），旧实现逐次新建连接、无 WAL、
    无 busy_timeout，读写并发存在 database is locked 风险。
    现统一：WAL + busy_timeout + synchronous=NORMAL。
    """

    CREATE_TABLE_SQL = """
    CREATE TABLE IF NOT EXISTS char_stats (
        char              TEXT PRIMARY KEY,
        char_count        INTEGER NOT NULL DEFAULT 0,
        error_char_count  INTEGER NOT NULL DEFAULT 0,
        total_ms          REAL NOT NULL DEFAULT 0.0,
        min_ms            REAL NOT NULL DEFAULT 0.0,
        max_ms            REAL NOT NULL DEFAULT 0.0,
        last_seen         TEXT NOT NULL DEFAULT '',
        last_synced_at    TEXT,
        is_dirty          INTEGER NOT NULL DEFAULT 1
    );
    """

    # Phase 9-part1（见 ADR-153）：日粒度表。主键 (day, char)，与累计
    # 表分离——累计表是 max 合并的同步载体，日表是本地趋势日志，
    # 不进快照、不标脏、不参与 mark_synced / replace_all。
    CREATE_DAILY_TABLE_SQL = """
    CREATE TABLE IF NOT EXISTS char_daily_stats (
        day               TEXT NOT NULL,
        char              TEXT NOT NULL,
        char_count        INTEGER NOT NULL DEFAULT 0,
        error_char_count  INTEGER NOT NULL DEFAULT 0,
        total_ms          REAL NOT NULL DEFAULT 0.0,
        min_ms            REAL NOT NULL DEFAULT 0.0,
        max_ms            REAL NOT NULL DEFAULT 0.0,
        PRIMARY KEY (day, char)
    );
    """

    def __init__(self, db_path: str):
        self._db_path = db_path
        self._conn: sqlite3.Connection | None = None
        self._lock = threading.Lock()

    def _connection(self) -> sqlite3.Connection:
        """惰性创建并复用唯一连接（调用方必须持锁）。"""
        if self._conn is None:
            Path(self._db_path).parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(self._db_path, check_same_thread=False)
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA busy_timeout=5000")
            conn.execute("PRAGMA synchronous=NORMAL")
            self._conn = conn
        return self._conn

    def close(self) -> None:
        """关闭共享连接（进程退出/测试清理时调用）。"""
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None

    def init_db(self) -> None:
        with self._lock:
            conn = self._connection()
            with conn:
                conn.execute(self.CREATE_TABLE_SQL)
                conn.execute(self.CREATE_DAILY_TABLE_SQL)

    def get(self, char: str) -> CharStat | None:
        with self._lock:
            conn = self._connection()
            row = conn.execute(
                "SELECT char, char_count, error_char_count, total_ms, min_ms, max_ms, last_seen "
                "FROM char_stats WHERE char = ?",
                (char,),
            ).fetchone()
        return self._row_to_stat(row) if row else None

    def get_batch(self, chars: list[str]) -> list[CharStat]:
        if not chars:
            return []
        placeholders = ",".join("?" for _ in chars)
        with self._lock:
            conn = self._connection()
            rows = conn.execute(
                "SELECT char, char_count, error_char_count, total_ms, min_ms, max_ms, last_seen "
                f"FROM char_stats WHERE char IN ({placeholders})",
                chars,
            ).fetchall()
        return [self._row_to_stat(row) for row in rows]

    def get_chars_by_sort(
        self,
        sort_mode: str = "error_rate",
        weights: dict | None = None,
        n: int = 10,
        recent_days: int = 0,
    ) -> list[CharStat]:
        if n <= 0:
            return []
        if sort_mode == "error_rate":
            order_by = "CAST(error_char_count AS REAL) / char_count DESC"
        elif sort_mode == "error_count":
            order_by = "error_char_count DESC"
        elif sort_mode == "weighted":
            w = weights or {}
            w_rate = float(w.get("error_rate", 0.6))
            w_total = float(w.get("total_count", 0.2))
            w_err = float(w.get("error_count", 0.2))
            order_by = (
                f"POWER(CAST(error_char_count AS REAL) / MAX(char_count, 1), {w_rate}) "
                f"* POWER(LOG(MAX(char_count, 1) + 1), {w_total}) "
                f"* POWER(LOG(MAX(error_char_count, 0) + 1), {w_err}) DESC"
            )
        else:
            order_by = "CAST(error_char_count AS REAL) / char_count DESC"

        where = "WHERE char_count > 0"
        params: list[int | str] = []
        if recent_days > 0:
            cutoff = (
                datetime.now()
                .replace(hour=0, minute=0, second=0, microsecond=0)
                .isoformat()
            )
            where += " AND last_seen >= datetime(?, '-' || ? || ' days')"
            params.extend([cutoff, recent_days])

        params.append(n)
        with self._lock:
            conn = self._connection()
            rows = conn.execute(
                f"SELECT char, char_count, error_char_count, total_ms, min_ms, max_ms, last_seen "
                f"FROM char_stats {where} ORDER BY {order_by} LIMIT ?",
                params,
            ).fetchall()
        return [self._row_to_stat(row) for row in rows]

    def get_weakest_chars(self, n: int) -> list[CharStat]:
        return self.get_chars_by_sort("error_rate", None, n)

    def save(self, stat: CharStat) -> None:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self._lock:
            conn = self._connection()
            with conn:
                conn.execute(
                    "INSERT INTO char_stats (char, char_count, error_char_count, total_ms, min_ms, max_ms, last_seen, last_synced_at, is_dirty) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, NULL, 1) "
                    "ON CONFLICT(char) DO UPDATE SET "
                    "char_count = ?, error_char_count = ?, total_ms = ?, "
                    "min_ms = ?, max_ms = ?, last_seen = ?, is_dirty = 1",
                    (
                        stat.char,
                        stat.char_count,
                        stat.error_char_count,
                        stat.total_ms,
                        stat.min_ms,
                        stat.max_ms,
                        stat.last_seen or now,
                        stat.char_count,
                        stat.error_char_count,
                        stat.total_ms,
                        stat.min_ms,
                        stat.max_ms,
                        stat.last_seen or now,
                    ),
                )

    def save_batch(self, stats: list[CharStat]) -> None:
        if not stats:
            return
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self._lock:
            conn = self._connection()
            with conn:
                conn.executemany(
                    "INSERT INTO char_stats (char, char_count, error_char_count, total_ms, min_ms, max_ms, last_seen, last_synced_at, is_dirty) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, NULL, 1) "
                    "ON CONFLICT(char) DO UPDATE SET "
                    "char_count = ?, error_char_count = ?, total_ms = ?, "
                    "min_ms = ?, max_ms = ?, last_seen = ?, is_dirty = 1",
                    [
                        (
                            s.char,
                            s.char_count,
                            s.error_char_count,
                            s.total_ms,
                            s.min_ms,
                            s.max_ms,
                            s.last_seen or now,
                            s.char_count,
                            s.error_char_count,
                            s.total_ms,
                            s.min_ms,
                            s.max_ms,
                            s.last_seen or now,
                        )
                        for s in stats
                    ],
                )

    def get_all(self) -> list[CharStat]:
        with self._lock:
            conn = self._connection()
            rows = conn.execute(
                "SELECT char, char_count, error_char_count, total_ms, min_ms, max_ms, last_seen "
                "FROM char_stats"
            ).fetchall()
        return [self._row_to_stat(row) for row in rows]

    def get_dirty(self) -> list[CharStat]:
        """返回 is_dirty=1 的行（Phase 6-part2 增量导出的数据源）。

        save/save_batch 一律把写过的行标脏，mark_synced 负责清脏；
        导入的合并行经 save_batch 同样标脏，故可继续向第三台设备
        传播（max 合并语义下收敛，不重复计数）。
        """
        with self._lock:
            conn = self._connection()
            rows = conn.execute(
                "SELECT char, char_count, error_char_count, total_ms, min_ms, max_ms, last_seen "
                "FROM char_stats WHERE is_dirty = 1"
            ).fetchall()
        return [self._row_to_stat(row) for row in rows]

    def mark_synced(self, chars: list[str], synced_at: str) -> None:
        """把指定字符标为已同步（Phase 6-part2 增量导出的水位推进）。"""
        if not chars:
            return
        placeholders = ",".join("?" for _ in chars)
        with self._lock:
            conn = self._connection()
            with conn:
                conn.execute(
                    f"UPDATE char_stats SET is_dirty = 0, last_synced_at = ? "
                    f"WHERE char IN ({placeholders})",
                    [synced_at, *chars],
                )

    def replace_all(self, stats: list[CharStat]) -> None:
        """原子替换整张表：先删全部行，再写入给定行集（Phase 6-part3 恢复原语）。

        DELETE + INSERT 包在同一 `with conn:` 事务里，中途失败整批
        回滚，不会出现“旧表已删、新表只写一半”的中间态。写入行
        一律标脏（is_dirty=1、last_synced_at=NULL，与 save_batch
        语义一致），恢复后的状态可经下一次增量导出继续传播。
        """
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self._lock:
            conn = self._connection()
            with conn:
                conn.execute("DELETE FROM char_stats")
                if stats:
                    conn.executemany(
                        "INSERT INTO char_stats (char, char_count, error_char_count, total_ms, min_ms, max_ms, last_seen, last_synced_at, is_dirty) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, NULL, 1)",
                        [
                            (
                                s.char,
                                s.char_count,
                                s.error_char_count,
                                s.total_ms,
                                s.min_ms,
                                s.max_ms,
                                s.last_seen or now,
                            )
                            for s in stats
                        ],
                    )

    def add_daily_batch(self, stats: list[DailyCharStat]) -> None:
        """把一批日行加法合并进 char_daily_stats（Phase 9-part1）。

        同 (day, char) 的计数与 total_ms 相加（增量语义，区别于
        累计表的覆盖写）；min 按“忽略 0 取最小”合并（0 表示当
        日尚无正确击键，与 DailyCharStat.add 的语义逐字一致），
        max 取最大。空列表无操作。调用方只传自上次 flush 以来
        新增的行，重复传入已落库行会 double-count。
        """
        if not stats:
            return
        with self._lock:
            conn = self._connection()
            with conn:
                conn.executemany(
                    "INSERT INTO char_daily_stats (day, char, char_count, error_char_count, total_ms, min_ms, max_ms) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?) "
                    "ON CONFLICT(day, char) DO UPDATE SET "
                    "char_count = char_daily_stats.char_count + excluded.char_count, "
                    "error_char_count = char_daily_stats.error_char_count + excluded.error_char_count, "
                    "total_ms = char_daily_stats.total_ms + excluded.total_ms, "
                    "min_ms = CASE "
                    "WHEN char_daily_stats.min_ms = 0 THEN excluded.min_ms "
                    "WHEN excluded.min_ms = 0 THEN char_daily_stats.min_ms "
                    "ELSE MIN(char_daily_stats.min_ms, excluded.min_ms) END, "
                    "max_ms = MAX(char_daily_stats.max_ms, excluded.max_ms)",
                    [
                        (
                            s.day,
                            s.char,
                            s.char_count,
                            s.error_char_count,
                            s.total_ms,
                            s.min_ms,
                            s.max_ms,
                        )
                        for s in stats
                    ],
                )

    def get_daily_range(self, start_day: str, end_day: str) -> list[DailyCharStat]:
        """取 [start_day, end_day] 闭区间的日行，按 (day, char) 排序。"""
        if start_day > end_day:
            return []
        with self._lock:
            conn = self._connection()
            rows = conn.execute(
                "SELECT day, char, char_count, error_char_count, total_ms, min_ms, max_ms "
                "FROM char_daily_stats WHERE day >= ? AND day <= ? "
                "ORDER BY day, char",
                (start_day, end_day),
            ).fetchall()
        return [self._row_to_daily(row) for row in rows]

    @staticmethod
    def _row_to_daily(row: tuple) -> DailyCharStat:
        return DailyCharStat(
            day=row[0],
            char=row[1],
            char_count=row[2],
            error_char_count=row[3],
            total_ms=row[4],
            min_ms=row[5],
            max_ms=row[6],
        )

    @staticmethod
    def _row_to_stat(row: tuple) -> CharStat:
        return CharStat(
            char=row[0],
            char_count=row[1],
            error_char_count=row[2],
            total_ms=row[3],
            min_ms=row[4],
            max_ms=row[5],
            last_seen=row[6],
        )
