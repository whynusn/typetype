import sqlite3
import threading
from datetime import datetime
from pathlib import Path

from ..models.entity.char_daily_stat import DailyCharStat
from ..models.entity.char_stat import MAX_STAT_COUNT, MAX_STAT_MS, CharStat
from ..utils.quarantine import quarantine_corrupt_file
from ..utils.safe_numbers import finite_float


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

    # Phase 11-part1（见 ADR-162）：按日明细传输回执表。主键即传输
    # 指纹（daily_detail_fingerprint，条目集 sha256）：同一文件重复
    # 导入时指纹已存在，整包拒绝写入；回执只防同一文件重复导入，
    # 不防区间重叠的不同文件（指纹不同），见 ADR-162 的边界说明。
    # Phase 23-part1（见 ADR-188）：回执增记 start_day / end_day
    # （本次实际导入行的最小 / 最大 day，空导入记 ''），供导入预览
    # 算区间重叠预警；旧库由 init_db 幂等迁移补列，旧行区间为空串、
    # 预览时按“未知”跳过、不谎报重叠。
    CREATE_DAILY_IMPORT_RECEIPT_TABLE_SQL = """
    CREATE TABLE IF NOT EXISTS daily_import_receipts (
        fingerprint       TEXT PRIMARY KEY,
        imported_at       TEXT NOT NULL DEFAULT '',
        row_count         INTEGER NOT NULL DEFAULT 0,
        start_day         TEXT NOT NULL DEFAULT '',
        end_day           TEXT NOT NULL DEFAULT ''
    );
    """

    # Phase 12-part1（见 ADR-165）：按日明细导出区间账本。主键即
    # 传输指纹（daily_detail_fingerprint，条目集 sha256）：同一批
    # 数据换声明区间重导出不新增行（首次记录为准）；账本只记
    # 非空导出，空载体不记账（否则会挡住日后该区间的真实导出）。
    # 账本只存于导出方本地库，不随载体传输，不是多设备水位同步。
    CREATE_DAILY_EXPORT_LEDGER_TABLE_SQL = """
    CREATE TABLE IF NOT EXISTS daily_export_ledger (
        fingerprint       TEXT PRIMARY KEY,
        start_day         TEXT NOT NULL DEFAULT '',
        end_day           TEXT NOT NULL DEFAULT '',
        row_count         INTEGER NOT NULL DEFAULT 0,
        exported_at       TEXT NOT NULL DEFAULT ''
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
            try:
                conn.execute("PRAGMA journal_mode=WAL")
                conn.execute("PRAGMA busy_timeout=5000")
                conn.execute("PRAGMA synchronous=NORMAL")
            except BaseException:
                conn.close()  # ADR-673：损坏库不在此泄漏半开连接
                raise
            self._conn = conn
        return self._conn

    def close(self) -> None:
        """关闭共享连接（进程退出/测试清理时调用）。"""
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None

    # ADR-673：只有确证损坏才隔离重建；locked / readonly 等
    # OperationalError 同为 DatabaseError 子类，搬走活库会丢数据，
    # 必须原样抛给调用方。
    _CORRUPT_MARKERS = ("not a database", "malformed", "is corrupt")

    def init_db(self) -> None:
        with self._lock:
            try:
                self._init_db_locked()
            except sqlite3.DatabaseError as exc:
                if not any(m in str(exc).lower() for m in self._CORRUPT_MARKERS):
                    raise
                # 损坏库隔离（含 -wal/-shm，防旧 WAL 回放到新库），
                # 原件保留可手工修复，空库重建后应用可启动。
                # 先搬 -wal/-shm 再关连接：关最后一条连接会删
                # WAL 文件，先关就保不住未 checkpoint 的数据。
                quarantine_corrupt_file(f"{self._db_path}-wal")
                quarantine_corrupt_file(f"{self._db_path}-shm")
                if self._conn is not None:
                    self._conn.close()
                    self._conn = None
                quarantine_corrupt_file(self._db_path)
                self._init_db_locked()

    def _init_db_locked(self) -> None:
        conn = self._connection()
        with conn:
            conn.execute(self.CREATE_TABLE_SQL)
            conn.execute(self.CREATE_DAILY_TABLE_SQL)
            conn.execute(self.CREATE_DAILY_IMPORT_RECEIPT_TABLE_SQL)
            conn.execute(self.CREATE_DAILY_EXPORT_LEDGER_TABLE_SQL)
            # Phase 23-part1：旧库回执表缺 start_day / end_day 时幂等
            # 补列（CREATE TABLE IF NOT EXISTS 不动已存在的旧表）；
            # 旧行区间为空串，预览按“未知”跳过、不谎报重叠。
            columns = {
                row[1]
                for row in conn.execute(
                    "PRAGMA table_info(daily_import_receipts)"
                ).fetchall()
            }
            if "start_day" not in columns:
                conn.execute(
                    "ALTER TABLE daily_import_receipts "
                    "ADD COLUMN start_day TEXT NOT NULL DEFAULT ''"
                )
            if "end_day" not in columns:
                conn.execute(
                    "ALTER TABLE daily_import_receipts "
                    "ADD COLUMN end_day TEXT NOT NULL DEFAULT ''"
                )

    def get(self, char: str) -> CharStat | None:
        with self._lock:
            conn = self._connection()
            row = conn.execute(
                "SELECT char, char_count, error_char_count, total_ms, min_ms, max_ms, last_seen "
                "FROM char_stats WHERE char = ?",
                (char,),
            ).fetchone()
        return self._row_to_stat(row) if row else None

    # ADR-680：IN 占位符分片。快照条目上限 10 万，库存 SQLite
    # 的 SQLITE_MAX_VARIABLE_NUMBER 默认 32766（本机发行版编
    # 译为 250000 掩盖了问题），整表 IN 在 Windows/macOS 上
    # 导入大快照即 OperationalError。500 一片与各平台余量充足。
    _IN_CHUNK = 500

    def get_batch(self, chars: list[str]) -> list[CharStat]:
        if not chars:
            return []
        rows = []
        with self._lock:
            conn = self._connection()
            for start in range(0, len(chars), self._IN_CHUNK):
                chunk = chars[start : start + self._IN_CHUNK]
                placeholders = ",".join("?" for _ in chunk)
                rows.extend(
                    conn.execute(
                        "SELECT char, char_count, error_char_count, total_ms, min_ms, max_ms, last_seen "
                        f"FROM char_stats WHERE char IN ({placeholders})",
                        chunk,
                    ).fetchall()
                )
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
            w_rate = finite_float(w.get("error_rate", 0.6), 0.6)
            w_total = finite_float(w.get("total_count", 0.2), 0.2)
            w_err = finite_float(w.get("error_count", 0.2), 0.2)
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

    # ADR-678：累计表 save/save_batch 改 max 合并（与 CharStat.merge
    # 同口径），不再绝对覆盖。两进程各持启动时快照累积时，陈旧一方
    # 后落盘曾把另一方已落盘的计数整行回退（探针 110 -> 50）；
    # max 合并保证不回退。增量精确相加需 flush 传 delta（日表已是
    # 加法），累计表 delta 化留后续；显式恢复走 replace_all，不受影响。
    def save(self, stat: CharStat) -> None:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self._lock:
            conn = self._connection()
            with conn:
                conn.execute(
                    "INSERT INTO char_stats (char, char_count, error_char_count, total_ms, min_ms, max_ms, last_seen, last_synced_at, is_dirty) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, NULL, 1) "
                    "ON CONFLICT(char) DO UPDATE SET "
                    "char_count = MAX(char_stats.char_count, excluded.char_count), "
                    "error_char_count = MAX(char_stats.error_char_count, excluded.error_char_count), "
                    "total_ms = MAX(char_stats.total_ms, excluded.total_ms), "
                    "min_ms = CASE WHEN char_stats.min_ms = 0 THEN excluded.min_ms "
                    "WHEN excluded.min_ms = 0 THEN char_stats.min_ms "
                    "ELSE MIN(char_stats.min_ms, excluded.min_ms) END, "
                    "max_ms = MAX(char_stats.max_ms, excluded.max_ms), "
                    "last_seen = MAX(char_stats.last_seen, excluded.last_seen), is_dirty = 1",
                    (
                        stat.char,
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
                    "char_count = MAX(char_stats.char_count, excluded.char_count), "
                    "error_char_count = MAX(char_stats.error_char_count, excluded.error_char_count), "
                    "total_ms = MAX(char_stats.total_ms, excluded.total_ms), "
                    "min_ms = CASE WHEN char_stats.min_ms = 0 THEN excluded.min_ms "
                    "WHEN excluded.min_ms = 0 THEN char_stats.min_ms "
                    "ELSE MIN(char_stats.min_ms, excluded.min_ms) END, "
                    "max_ms = MAX(char_stats.max_ms, excluded.max_ms), "
                    "last_seen = MAX(char_stats.last_seen, excluded.last_seen), is_dirty = 1",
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
        with self._lock:
            conn = self._connection()
            with conn:
                # ADR-680：同 get_batch 分片（脏行可超变量上限），
                # 同一事务内逐片更新，原子性不变。
                for start in range(0, len(chars), self._IN_CHUNK):
                    chunk = chars[start : start + self._IN_CHUNK]
                    placeholders = ",".join("?" for _ in chunk)
                    conn.execute(
                        f"UPDATE char_stats SET is_dirty = 0, last_synced_at = ? "
                        f"WHERE char IN ({placeholders})",
                        [synced_at, *chunk],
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
                    "char_count = MIN(?, char_daily_stats.char_count + excluded.char_count), "
                    "error_char_count = MIN(?, char_daily_stats.error_char_count + excluded.error_char_count), "
                    "total_ms = MIN(?, char_daily_stats.total_ms + excluded.total_ms), "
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
                            MAX_STAT_COUNT,
                            MAX_STAT_COUNT,
                            MAX_STAT_MS,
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

    def has_daily_import_receipt(self, fingerprint: str) -> bool:
        """该传输指纹是否已有回执（Phase 11-part1，见 ADR-162）。"""
        with self._lock:
            conn = self._connection()
            row = conn.execute(
                "SELECT 1 FROM daily_import_receipts WHERE fingerprint = ?",
                (fingerprint,),
            ).fetchone()
        return row is not None

    def apply_daily_import(
        self, stats: list[DailyCharStat], fingerprint: str, imported_at: str
    ) -> bool:
        """把一批日行加法合并进库并在同一事务内记下传输回执。

        指纹已存在时整包拒绝写入、返回 False（调用方报告
        already_imported，不改库）；否则加法合并（与 add_daily_batch
        同款 SQL 语义）并插入回执，同一事务提交，返回 True。
        合并与回执记账不可拆成两步：中途崩溃后重试若只写了
        一半，重复导入要么 double-count、要么回执与数据不一致。
        空行集仍记回执（空传输重复导入亦为 no-op，语义一致）。
        Phase 23-part1：回执同事务记下本次实际导入行的 day 区间
        （最小 / 最大 day，空导入记 ''），供导入预览算区间重叠
        预警；区间取自行本身、不取载体声明区间（声明区间可能含
        空白天，行区间才是 double-count 风险的真实范围）。
        """
        with self._lock:
            conn = self._connection()
            with conn:
                # ADR-678：回执先行 ON CONFLICT DO NOTHING（只吞指纹
                # 冲突，NOT NULL 等真错误仍抛，INSERT OR IGNORE 会一并吞掉）。旧「先 SELECT
                # 查重、后 INSERT」在 DEFERRED 事务里不持写锁，两
                # 进程可同时查无此纹、后写一方在回执 INSERT 撞
                # IntegrityError 而非干净返回 False。回执先写即
                # 先拿写锁（busy_timeout 内等待），冲突方 rowcount
                # =0 整包拒绝；日行合并失败时同事务回滚回执，
                # 重试仍可导入。
                cursor = conn.execute(
                    "INSERT INTO daily_import_receipts "
                    "(fingerprint, imported_at, row_count, start_day, end_day) "
                    "VALUES (?, ?, ?, ?, ?) "
                    "ON CONFLICT(fingerprint) DO NOTHING",
                    (
                        fingerprint,
                        imported_at,
                        len(stats),
                        min((s.day for s in stats), default=""),
                        max((s.day for s in stats), default=""),
                    ),
                )
                if cursor.rowcount == 0:
                    return False
                if stats:
                    conn.executemany(
                        "INSERT INTO char_daily_stats (day, char, char_count, error_char_count, total_ms, min_ms, max_ms) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?) "
                        "ON CONFLICT(day, char) DO UPDATE SET "
                        "char_count = MIN(?, char_daily_stats.char_count + excluded.char_count), "
                        "error_char_count = MIN(?, char_daily_stats.error_char_count + excluded.error_char_count), "
                        "total_ms = MIN(?, char_daily_stats.total_ms + excluded.total_ms), "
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
                                MAX_STAT_COUNT,
                                MAX_STAT_COUNT,
                                MAX_STAT_MS,
                            )
                            for s in stats
                        ],
                    )
        return True

    def replace_daily_range(
        self, stats: list[DailyCharStat], start_day: str, end_day: str
    ) -> None:
        """原子替换 [start_day, end_day] 闭区间的日行（Phase 20-part1）。

        DELETE 区间旧行 + INSERT 给定行包在同一 `with conn:` 事务里，
        中途失败整批回滚，不出现“旧区间已删、新行只写一半”的中间态。
        区间非法（start > end）或任一行落在区间外时 ValueError 且零写盘：
        调用方（CLI daily-restore）传的载体已由 daily_detail_from_dict
        整包校验过区间与条目归属，本方法再守一道，防止误传拼错的
        行集把区间外数据写进来。回执表与账本表一律不动：恢复只改
        日行本身，导入事实仍留在回执里——恢复后重导同一文件仍被
        回执挡为 already_imported，不得把恢复说成“撤销导入”。
        """
        if start_day > end_day:
            raise ValueError(
                f"invalid daily range [{start_day}, {end_day}]: start > end"
            )
        for stat in stats:
            if not start_day <= stat.day <= end_day:
                raise ValueError(
                    f"daily row {stat.day}:{stat.char} is outside "
                    f"[{start_day}, {end_day}]"
                )
        with self._lock:
            conn = self._connection()
            with conn:
                conn.execute(
                    "DELETE FROM char_daily_stats WHERE day >= ? AND day <= ?",
                    (start_day, end_day),
                )
                if stats:
                    conn.executemany(
                        "INSERT INTO char_daily_stats (day, char, char_count, "
                        "error_char_count, total_ms, min_ms, max_ms) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?)",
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

    def list_daily_export_ledger(self) -> list[dict]:
        """返回本机按日明细导出账本的全部行（按区间排序，Phase 12-part1）。

        行字段：fingerprint / start_day / end_day / row_count /
        exported_at。空账本返回空列表，不抛异常。
        """
        with self._lock:
            conn = self._connection()
            rows = conn.execute(
                "SELECT fingerprint, start_day, end_day, row_count, exported_at "
                "FROM daily_export_ledger ORDER BY start_day, end_day",
            ).fetchall()
        return [
            {
                "fingerprint": row[0],
                "start_day": row[1],
                "end_day": row[2],
                "row_count": row[3],
                "exported_at": row[4],
            }
            for row in rows
        ]

    def list_daily_import_receipts(self) -> list[dict]:
        """返回本机按日明细导入回执的全部行（Phase 16-part1，见 ADR-175）。

        行字段：fingerprint / imported_at / row_count / start_day /
        end_day，按导入时间、指纹排序。空回执表返回空列表，不抛
        异常。只读：本方法不写库、不记账，与 list_daily_export_ledger
        同款语义。Phase 23-part1：start_day / end_day 为该次导入的
        实际行区间，旧库迁移前的行区间为空串（未知，预览跳过）。
        """
        with self._lock:
            conn = self._connection()
            rows = conn.execute(
                "SELECT fingerprint, imported_at, row_count, start_day, end_day "
                "FROM daily_import_receipts ORDER BY imported_at, fingerprint",
            ).fetchall()
        return [
            {
                "fingerprint": row[0],
                "imported_at": row[1],
                "row_count": row[2],
                "start_day": row[3],
                "end_day": row[4],
            }
            for row in rows
        ]

    def record_daily_export(
        self,
        fingerprint: str,
        start_day: str,
        end_day: str,
        row_count: int,
        exported_at: str,
    ) -> bool:
        """记下一笔守卫导出（Phase 12-part1）。

        同一指纹已存在时不新增行、返回 False（首次记录为准）；
        否则插入并返回 True。调用方只在载体成功落盘（CLI）或
        成功产出（Service）后才记账：写盘失败不记账，见 ADR-136
        同款两段提交理由。空导出调用方不得调用本方法。
        """
        with self._lock:
            conn = self._connection()
            with conn:
                cursor = conn.execute(
                    "INSERT OR IGNORE INTO daily_export_ledger "
                    "(fingerprint, start_day, end_day, row_count, exported_at) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (fingerprint, start_day, end_day, row_count, exported_at),
                )
        return cursor.rowcount == 1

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
