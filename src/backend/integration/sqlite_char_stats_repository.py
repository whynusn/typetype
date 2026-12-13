import os
import sqlite3
import threading
from datetime import datetime
from pathlib import Path

from ..models.entity.char_daily_stat import DailyCharStat, is_valid_stat_day
from ..models.entity.char_stat import (
    MAX_STAT_COUNT,
    MAX_STAT_MS,
    CharStat,
    is_lone_surrogate,
    is_valid_stat_char,
    sanitize_last_seen,
    sanitize_stat_count,
)
from ..utils.file_read import ensure_regular_file
from ..utils.logger import log_error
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

    # ADR-711：读回形状单点。SQLite 类型亲和只做弱转换，
    # TEXT 列可驻留 BLOB、INTEGER 列可驻留文本，旧库/手工
    # 改库/异版本写入的一行毒化此前让 get_all/get_dirty/
    # 日区间整表崩（实体 ValueError/TypeError 穿透），账本
    # blob/十万字指纹与文本 row_count 原样透传到服务层
    # int()/str() 崩或垃圾化。读回跳过身份毒化行、清洗
    # 附属字段，合法行逐字不变；写入侧重构实体校验，
    # 构造后被改毒的字段也不落盘。
    _MAX_SORT_N = 100_000
    _MAX_RECENT_DAYS = 36_600

    # ADR-751：库 schema 版本盖章（PRAGMA user_version）。
    # 此前从不盖章：未来版库（新列/新语义）被旧版打开时
    # 读照常、写逐次 IntegrityError 裸抛（新列 NOT NULL
    # 无默认），或 replace_all 的 DELETE 静默销毁新列
    # 数据（新列有默认）。今后改任一表结构必须同步
    # +1 本常量；旧版见 user_version 超版或已知表出现
    # 未知列即判定未来版：只读播种内存库、原库逐字
    # 不动（同 ADR-750 配置口径）。存量库 user_version
    # 为 0，init 时盖章为当前版，不降级未来版。
    _SCHEMA_VERSION = 1
    _KNOWN_COLUMNS: dict[str, tuple[str, ...]] = {
        "char_stats": (
            "char",
            "char_count",
            "error_char_count",
            "total_ms",
            "min_ms",
            "max_ms",
            "last_seen",
            "last_synced_at",
            "is_dirty",
        ),
        "char_daily_stats": (
            "day",
            "char",
            "char_count",
            "error_char_count",
            "total_ms",
            "min_ms",
            "max_ms",
        ),
        "daily_import_receipts": (
            "fingerprint",
            "imported_at",
            "row_count",
            "start_day",
            "end_day",
        ),
        "daily_export_ledger": (
            "fingerprint",
            "start_day",
            "end_day",
            "row_count",
            "exported_at",
        ),
    }

    @staticmethod
    def _clean_fingerprint(value: object) -> str:
        """指纹清洗：合法 str（非空、≤128、无代理）原样，
        毒化回空串——账本行保留供区间重叠判定，不静默丢行。"""
        if (
            not isinstance(value, str)
            or not value
            or len(value) > 128
            or any(is_lone_surrogate(c) for c in value)
        ):
            return ""
        return value

    @classmethod
    def _require_fingerprint(cls, value: object) -> str:
        cleaned = cls._clean_fingerprint(value)
        if not cleaned:
            raise ValueError("fingerprint must be a non-empty string")
        return cleaned

    @staticmethod
    def _clean_ledger_day(value: object) -> str:
        """账本区间日：str 且 ≤64 原样保留（含假日期——
        find_overlapping_ranges 对非法区间响亮 ValueError
        是既有决策，不在此静默跳过）；非 str/超长回空串，
        下游同样以 ValueError 响亮报错而非类型崩。"""
        return value if isinstance(value, str) and len(value) <= 64 else ""

    @staticmethod
    def _clean_receipt_day(value: object) -> str:
        """回执区间日：只认真日历日，毒化回空串（旧行
        「未知区间跳过」既有语义），不谎报重叠。"""
        return value if is_valid_stat_day(value) else ""

    @staticmethod
    def _clean_stat(stat: CharStat) -> CharStat:
        return CharStat(
            char=stat.char,
            char_count=stat.char_count,
            error_char_count=stat.error_char_count,
            total_ms=stat.total_ms,
            min_ms=stat.min_ms,
            max_ms=stat.max_ms,
            last_seen=stat.last_seen,
        )

    @staticmethod
    def _clean_daily(stat: DailyCharStat) -> DailyCharStat:
        return DailyCharStat(
            day=stat.day,
            char=stat.char,
            char_count=stat.char_count,
            error_char_count=stat.error_char_count,
            total_ms=stat.total_ms,
            min_ms=stat.min_ms,
            max_ms=stat.max_ms,
        )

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
        # ADR-749：文件库不可用（数据根不可写/只读/磁盘满）
        # 时降级内存库——本会话统计照常工作、不落盘，启动与
        # 击键路径不裸崩；原库文件不动，环境恢复后重启即回
        # 文件库。降级只发生一次，不反复重试坏路径。
        self._degraded_to_memory = False
        # ADR-751：未来版库标记（user_version 超版或未知
        # 列）；非 None 时本会话走播种的内存库、原库不动。
        self._future_schema_version: int | None = None

    def _connection(self) -> sqlite3.Connection:
        """惰性创建并复用唯一连接（调用方必须持锁）。"""
        if self._conn is None:
            future = self._detect_future_schema()
            if future is not None:
                version, seed = future
                self._future_schema_version = version
                log_error(
                    f"[CharStats] 数据库为未来版本（schema {version} > "
                    f"{self._SCHEMA_VERSION}），只读播种内存库"
                    f"（本会话不落盘、原库不动）: {self._db_path}"
                )
                self._fallback_to_memory_locked()
                self._seed_memory_locked(seed)
                return self._conn
            try:
                self._conn = self._open_connection()
            except (OSError, sqlite3.Error) as exc:
                # 损坏库（pragma 阶段即报 not a database）不走
                # 内存降级：上抛给 init_db 按 ADR-673 隔离重建，
                # 原件保留可手工修复；只读 get 实例同旧口径上抛。
                if any(m in str(exc).lower() for m in self._CORRUPT_MARKERS):
                    raise
                if self._db_path in (":memory:", "") or self._degraded_to_memory:
                    raise
                log_error(
                    f"[CharStats] 数据库不可用，降级内存库（本会话不落盘）: "
                    f"{self._db_path} ({exc})"
                )
                self._fallback_to_memory_locked()
        return self._conn

    def _detect_future_schema(
        self,
    ) -> tuple[int, dict[str, tuple[tuple[str, ...], list[tuple]]]] | None:
        """只读探未来版库（ADR-751，调用方必须持锁）。

        返回 (版本, {表: (已知列, 行)}) 表示未来版；None
        表示本版/旧版/不存在/探不出——探不出时走既有
        打开路径（损坏隔离 ADR-673、不可写降级
        ADR-749 原样生效）。探针全程 mode=ro，不写
        原库一个字节（不切 WAL、不 checkpoint）。
        """
        if self._db_path in (":memory:", "") or self._degraded_to_memory:
            return None
        path = Path(self._db_path)
        try:
            # ADR-747：FIFO/设备先拒，ro 打开同样会挂死。
            ensure_regular_file(path)
            if path.stat().st_size == 0:
                return None
        except OSError:
            return None
        try:
            conn = sqlite3.connect(f"{path.absolute().as_uri()}?mode=ro", uri=True)
        except sqlite3.Error:
            return None
        try:
            try:
                row = conn.execute("PRAGMA user_version").fetchone()
                version = int(row[0]) if row else 0
                actual: dict[str, list[str]] = {}
                for table in self._KNOWN_COLUMNS:
                    actual[table] = [
                        r[1] for r in conn.execute(f"PRAGMA table_info({table})")
                    ]
            except sqlite3.Error:
                return None
            unknown = any(
                set(cols) - set(self._KNOWN_COLUMNS[table])
                for table, cols in actual.items()
            )
            if version <= self._SCHEMA_VERSION and not unknown:
                return None
            # 未知列但未盖章（漏 bump/异源库）同样按未来版
            # 处理，版本记当前版+1 表示「高于本版」。
            future_version = max(version, self._SCHEMA_VERSION + 1)
            seed: dict[str, tuple[tuple[str, ...], list[tuple]]] = {}
            for table, known in self._KNOWN_COLUMNS.items():
                cols = tuple(c for c in known if c in actual[table])
                if not cols:
                    continue
                try:
                    rows = conn.execute(
                        f"SELECT {', '.join(cols)} FROM {table}"
                    ).fetchall()
                except sqlite3.Error:
                    rows = []  # 读不出也绝不回落读写打开原库
                seed[table] = (cols, rows)
            return future_version, seed
        finally:
            conn.close()

    def _seed_memory_locked(
        self, seed: dict[str, tuple[tuple[str, ...], list[tuple]]]
    ) -> None:
        """把未来版库已知列行播种进内存库（调用方必须持锁）。

        未来版把某列改 nullable 时毒行可能撞本版 NOT
        NULL：INSERT OR IGNORE 逐行跳过，合法行照常
        可见；读路径清洗（ADR-711）再兜一层。
        """
        assert self._conn is not None
        with self._conn:
            for table, (cols, rows) in seed.items():
                if not rows:
                    continue
                placeholders = ", ".join("?" for _ in cols)
                self._conn.executemany(
                    f"INSERT OR IGNORE INTO {table} "
                    f"({', '.join(cols)}) VALUES ({placeholders})",
                    rows,
                )

    def _fallback_to_memory_locked(self) -> None:
        """切到内存库并立即建表（调用方必须持锁）。

        立即建表是因为同进程第二个仓库实例从不调 init_db
        （use_cases 侧只读 get）：降级内存库若无表，读路径
        会以 no such table 裸崩，降级等于没降。
        """
        if self._conn is not None:
            self._conn.close()
            self._conn = None
        self._db_path = ":memory:"
        self._degraded_to_memory = True
        self._conn = self._open_connection()
        self._create_tables(self._conn)

    def _open_connection(self) -> sqlite3.Connection:
        if self._db_path not in (":memory:", ""):
            Path(self._db_path).parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        # ADR-747：库路径是 FIFO/设备时 sqlite 打开即挂死或
        # 行为未定义；已存在且非普通文件抛 OperationalError，由 _connection
        # 按 ADR-749 降级内存库（不触发隔离重建）。不存在时照常新建。
        if self._db_path not in (":memory:", "") and Path(self._db_path).exists():
            try:
                ensure_regular_file(self._db_path)
            except OSError as exc:
                raise sqlite3.OperationalError(
                    f"数据库路径不是普通文件: {self._db_path}"
                ) from exc
        if self._db_path not in (":memory:", ""):
            # ADR-748：字符统计库是个人数据。sqlite 新建库
            # 吃 umask（022 下 0o644 全员可读），先以 0o600
            # 预建空库（sqlite 认零长文件为空库），存量库
            # 同步收紧；-wal/-shm 由 sqlite 按库文件权限
            # 创建（实测继承），存量一并收紧。失败静默：
            # 真正的不可写由下方 connect 抛错、_connection 降级内存库。
            try:
                fd = os.open(self._db_path, os.O_CREAT | os.O_WRONLY, 0o600)
                os.close(fd)
            except OSError:
                pass
            for suffix in ("", "-wal", "-shm"):
                try:
                    os.chmod(f"{self._db_path}{suffix}", 0o600)
                except OSError:
                    pass
        conn = sqlite3.connect(self._db_path, check_same_thread=False)
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA busy_timeout=5000")
            conn.execute("PRAGMA synchronous=NORMAL")
        except BaseException:
            conn.close()  # ADR-673：损坏库不在此泄漏半开连接
            raise
        return conn

    def close(self) -> None:
        """关闭共享连接（进程退出/测试清理时调用）。"""
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None

    # ADR-673：只有确证损坏才隔离重建；locked / readonly 等
    # OperationalError 同为 DatabaseError 子类，搬走活库会丢数据，
    # 绝不隔离；ADR-749 起改降级内存库（原库不动、本会话不
    # 落盘），不再原样抛给调用方拖崩启动。
    _CORRUPT_MARKERS = ("not a database", "malformed", "is corrupt")

    def init_db(self) -> None:
        with self._lock:
            try:
                self._init_db_locked()
            except sqlite3.DatabaseError as exc:
                if not any(m in str(exc).lower() for m in self._CORRUPT_MARKERS):
                    # ADR-749：只读/锁定/磁盘满的存量库 connect
                    # 能成、建表才失败——降级内存库，原库不动。
                    if self._db_path in (":memory:", "") or (self._degraded_to_memory):
                        raise
                    log_error(
                        f"[CharStats] 数据库不可写，降级内存库"
                        f"（本会话不落盘）: {self._db_path} ({exc})"
                    )
                    self._fallback_to_memory_locked()
                    return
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
        self._create_tables(self._connection())

    def _create_tables(self, conn: sqlite3.Connection) -> None:
        with conn:
            # ADR-751：存量/新建库盖章当前 schema 版；
            # 已超版绝不降写（未来版走播种路径，本应到不了
            # 这里，守卫兜住直调）。
            row = conn.execute("PRAGMA user_version").fetchone()
            if row is None or int(row[0]) < self._SCHEMA_VERSION:
                conn.execute(f"PRAGMA user_version = {self._SCHEMA_VERSION}")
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
        if not is_valid_stat_char(char):
            return None
        with self._lock:
            conn = self._connection()
            row = conn.execute(
                "SELECT char, char_count, error_char_count, total_ms, min_ms, max_ms, last_seen "
                "FROM char_stats WHERE char = ?",
                (char,),
            ).fetchone()
        return self._row_to_stat(row) if row else None  # 毒行回 None

    # ADR-680：IN 占位符分片。快照条目上限 10 万，库存 SQLite
    # 的 SQLITE_MAX_VARIABLE_NUMBER 默认 32766（本机发行版编
    # 译为 250000 掩盖了问题），整表 IN 在 Windows/macOS 上
    # 导入大快照即 OperationalError。500 一片与各平台余量充足。
    _IN_CHUNK = 500

    def get_batch(self, chars: list[str]) -> list[CharStat]:
        # ADR-711：容器/非单字键绑定即 ProgrammingError，先滤。
        chars = [c for c in chars if is_valid_stat_char(c)]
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
        return self._rows_to_stats(rows)

    def get_chars_by_sort(
        self,
        sort_mode: str = "error_rate",
        weights: dict | None = None,
        n: int = 10,
        recent_days: int = 0,
    ) -> list[CharStat]:
        # ADR-711：n/recent_days 只认非 bool int 并钳制——
        # 巨数绑定 OverflowError、float LIMIT datatype mismatch。
        if isinstance(n, bool) or not isinstance(n, int) or n <= 0:
            return []
        n = min(n, self._MAX_SORT_N)
        if (
            isinstance(recent_days, bool)
            or not isinstance(recent_days, int)
            or recent_days < 0
        ):
            recent_days = 0
        recent_days = min(recent_days, self._MAX_RECENT_DAYS)
        if sort_mode == "error_rate":
            order_by = "CAST(error_char_count AS REAL) / char_count DESC"
        elif sort_mode == "error_count":
            order_by = "error_char_count DESC"
        elif sort_mode == "weighted":
            w = weights or {}
            # 权重钳 [-10, 10]：有限但天文数字的指数让
            # POWER 溢出成 inf/NULL 排序无意义（ADR-711）。
            w_rate = min(10.0, max(-10.0, finite_float(w.get("error_rate", 0.6), 0.6)))
            w_total = min(
                10.0, max(-10.0, finite_float(w.get("total_count", 0.2), 0.2))
            )
            w_err = min(10.0, max(-10.0, finite_float(w.get("error_count", 0.2), 0.2)))
            order_by = (
                f"POWER(CAST(error_char_count AS REAL) / MAX(char_count, 1), {w_rate}) "
                f"* POWER(LOG(MAX(char_count, 1) + 1), {w_total}) "
                f"* POWER(LOG(MAX(error_char_count, 0) + 1), {w_err}) DESC"
            )
        else:
            order_by = "CAST(error_char_count AS REAL) / char_count DESC"

        # ADR-711：文本计数在 SQLite 类型序里恒 > 整数，
        # 'txt' 行曾混入弱字榜且吃 LIMIT 名额；身份/计数
        # 类型在 SQL 层先滤，毒行不占名额。
        where = (
            "WHERE typeof(char) = 'text' AND length(char) = 1 "
            "AND typeof(char_count) IN ('integer', 'real') "
            "AND char_count > 0"
        )
        params: list[int | str] = []
        if recent_days > 0:
            cutoff = (
                datetime.now()
                .replace(hour=0, minute=0, second=0, microsecond=0)
                .isoformat()
            )
            where += (
                " AND typeof(last_seen) = 'text' "
                "AND last_seen >= datetime(?, '-' || ? || ' days')"
            )
            params.extend([cutoff, recent_days])

        params.append(n)
        with self._lock:
            conn = self._connection()
            rows = conn.execute(
                f"SELECT char, char_count, error_char_count, total_ms, min_ms, max_ms, last_seen "
                f"FROM char_stats {where} ORDER BY {order_by} LIMIT ?",
                params,
            ).fetchall()
        return self._rows_to_stats(rows)

    def get_weakest_chars(self, n: int) -> list[CharStat]:
        return self.get_chars_by_sort("error_rate", None, n)

    # ADR-678：累计表 save/save_batch 改 max 合并（与 CharStat.merge
    # 同口径），不再绝对覆盖。两进程各持启动时快照累积时，陈旧一方
    # 后落盘曾把另一方已落盘的计数整行回退（探针 110 -> 50）；
    # max 合并保证不回退。增量精确相加需 flush 传 delta（日表已是
    # 加法），累计表 delta 化留后续；显式恢复走 replace_all，不受影响。
    def save(self, stat: CharStat) -> None:
        stat = self._clean_stat(stat)  # ADR-711 写入侧同口径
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
        # ADR-711：整批先校验再开事务，毒行零写盘。
        stats = [self._clean_stat(s) for s in stats]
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
        return self._rows_to_stats(rows)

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
        return self._rows_to_stats(rows)

    def mark_synced(self, chars: list[str], synced_at: str) -> None:
        """把指定字符标为已同步（Phase 6-part2 增量导出的水位推进）。"""
        chars = [c for c in chars if is_valid_stat_char(c)]
        synced_at = sanitize_last_seen(synced_at)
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
        # ADR-711：先整批校验再 DELETE，毒行不清空旧表。
        stats = [self._clean_stat(s) for s in stats]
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
        stats = [self._clean_daily(s) for s in stats]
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
        # 区间界是查询界不是落库日：CLI 全时段哨兵
        # 0000-01-01 合法（字典序下界），只拒非 str 界
        # （比较/绑定裸崩）；行本身仍逐行验真日历日。
        if not isinstance(start_day, str) or not isinstance(end_day, str):
            raise ValueError(
                f"day must be YYYY-MM-DD (got {repr(start_day)[:64]}, "
                f"{repr(end_day)[:64]})"
            )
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
        return [daily for row in rows if (daily := self._row_to_daily(row)) is not None]

    def has_daily_import_receipt(self, fingerprint: str) -> bool:
        """该传输指纹是否已有回执（Phase 11-part1，见 ADR-162）。"""
        if not self._clean_fingerprint(fingerprint):
            return False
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
        ADR-711：指纹/日行先整批校验，毒输入零写盘。
        合并与回执记账不可拆成两步：中途崩溃后重试若只写了
        一半，重复导入要么 double-count、要么回执与数据不一致。
        空行集仍记回执（空传输重复导入亦为 no-op，语义一致）。
        Phase 23-part1：回执同事务记下本次实际导入行的 day 区间
        （最小 / 最大 day，空导入记 ''），供导入预览算区间重叠
        预警；区间取自行本身、不取载体声明区间（声明区间可能含
        空白天，行区间才是 double-count 风险的真实范围）。
        """
        fingerprint = self._require_fingerprint(fingerprint)
        imported_at = sanitize_last_seen(imported_at)
        stats = [self._clean_daily(s) for s in stats]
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
        if not is_valid_stat_day(start_day) or not is_valid_stat_day(end_day):
            raise ValueError(
                f"day must be YYYY-MM-DD (got {repr(start_day)[:64]}, "
                f"{repr(end_day)[:64]})"
            )
        stats = [self._clean_daily(s) for s in stats]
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
                "fingerprint": self._clean_fingerprint(row[0]),
                "start_day": self._clean_ledger_day(row[1]),
                "end_day": self._clean_ledger_day(row[2]),
                "row_count": sanitize_stat_count(row[3]),
                "exported_at": sanitize_last_seen(row[4]),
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
                "fingerprint": self._clean_fingerprint(row[0]),
                "imported_at": sanitize_last_seen(row[1]),
                "row_count": sanitize_stat_count(row[2]),
                "start_day": self._clean_receipt_day(row[3]),
                "end_day": self._clean_receipt_day(row[4]),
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

        ADR-711：指纹/区间先校验，毒输入 ValueError 零写盘。
        同一指纹已存在时不新增行、返回 False（首次记录为准）；
        否则插入并返回 True。调用方只在载体成功落盘（CLI）或
        成功产出（Service）后才记账：写盘失败不记账，见 ADR-136
        同款两段提交理由。空导出调用方不得调用本方法。
        """
        fingerprint = self._require_fingerprint(fingerprint)
        if not is_valid_stat_day(start_day) or not is_valid_stat_day(end_day):
            raise ValueError(
                f"day must be YYYY-MM-DD (got {repr(start_day)[:64]}, "
                f"{repr(end_day)[:64]})"
            )
        row_count = sanitize_stat_count(row_count)
        exported_at = sanitize_last_seen(exported_at)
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

    @classmethod
    def _rows_to_stats(cls, rows: list) -> list[CharStat]:
        return [stat for row in rows if (stat := cls._row_to_stat(row)) is not None]

    @staticmethod
    def _row_to_daily(row: tuple) -> DailyCharStat | None:
        """毒行（假日期/blob 键/多字键）回 None 跳过（ADR-711），
        不让一行毒化整表读；计数/毫秒由实体值域清洗。"""
        try:
            return DailyCharStat(
                day=row[0],
                char=row[1],
                char_count=row[2],
                error_char_count=row[3],
                total_ms=row[4],
                min_ms=row[5],
                max_ms=row[6],
            )
        except ValueError:
            return None

    @staticmethod
    def _row_to_stat(row: tuple) -> CharStat | None:
        try:
            return CharStat(
                char=row[0],
                char_count=row[1],
                error_char_count=row[2],
                total_ms=row[3],
                min_ms=row[4],
                max_ms=row[5],
                last_seen=row[6],
            )
        except ValueError:
            return None
