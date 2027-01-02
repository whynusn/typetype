import dataclasses
import functools
import heapq
import threading
from datetime import datetime

from ...models.entity.char_daily_stat import DailyCharStat
from ...models.entity.char_stat import (
    CharStat,
    is_valid_stat_char,
    sanitize_stat_ms,
)
from ...ports.async_executor import AsyncExecutor
from ...ports.char_daily_stats_repository import CharDailyStatsRepository
from ...ports.char_stats_repository import CharStatsRepository
from ...utils.logger import log_debug, log_debug_enabled, log_warning
from ...utils.safe_numbers import (
    MAX_QT_INT,
    clamp_integral,
    clean_bounded_text,
    is_finite_number,
)
from ...utils.text_normalize import fold_space_char, normalize_text
from .char_daily_report import (
    build_daily_char_history,
    build_daily_char_ranking,
    build_daily_range_comparison,
    build_daily_range_ranking,
    build_daily_range_summary,
    build_daily_totals,
    check_day,
    check_day_range,
)
from .char_daily_export_ledger import (
    DailyExportLedgerEntry,
    find_overlapping_ranges,
    ledger_entry_to_dict,
)
from .char_daily_transfer import (
    daily_detail_fingerprint,
    daily_detail_from_dict,
    daily_detail_to_dict,
    merge_daily_rows,
    receipt_overlap_days,
)
from .char_stats_report import build_char_stats_report
from .char_stats_sync import merge_stats, snapshot_from_dict, snapshot_to_dict


# ADR-720：domain 直达面与 adapter/usecase 同口径——char 先
# normalize+折叠再验单字（NUL 拒绝，孤立代理经 normalize 成
# U+FFFD 的既有口径保留），bool 只认真 bool，参数校验在派发
# 仓储/flush 落盘之前，仓储回包形状校验后才进缓存/聚合，
# bool 回包只认 is True。
_SORT_MODES = frozenset({"error_rate", "error_count", "weighted"})
_MAX_WARM_CHARS = 100_000


def _clean_stat_char(value: object) -> str:
    if not isinstance(value, str):
        return ""
    char = fold_space_char(normalize_text(value))
    if char == "\x00" or not is_valid_stat_char(char):
        return ""
    return char


def _clean_weights(weights: object) -> dict | None:
    if not isinstance(weights, dict) or len(weights) > 64:
        return None
    cleaned: dict[str, float] = {}
    for key, weight in weights.items():
        if not isinstance(key, str) or not key or len(key) > 64:
            continue
        if isinstance(weight, bool) or not is_finite_number(weight):
            continue
        cleaned[key] = float(weight)  # type: ignore[arg-type]
    return cleaned or None


def _check_positive_int(name: str, value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f"{name} must be a positive integer")
    return min(value, MAX_QT_INT)


def _valid_char_rows(rows: object) -> list[CharStat]:
    if not isinstance(rows, (list, tuple)):
        return []
    return [
        row
        for row in rows
        if isinstance(row, CharStat) and _clean_stat_char(row.char) == row.char
    ]


def _valid_daily_rows(rows: object) -> list[DailyCharStat]:
    if not isinstance(rows, (list, tuple)):
        return []
    valid: list[DailyCharStat] = []
    for row in rows:
        if not isinstance(row, DailyCharStat):
            continue
        try:
            check_day(row.day)
        except Exception:
            continue
        if _clean_stat_char(row.char) == row.char:
            valid.append(row)
    return valid


def _with_state_lock(method):
    """以 CharStatsService._state_lock 串行化内存会话态访问（ADR-459）。

    打字路径在 GUI 线程 accumulate，字符统计同步入口自 ADR-459
    起在 QThreadPool 线程 flush / 读库；被装饰的方法整段持锁，
    flush 的快照→写盘→清脏与 accumulate 的整段记入互斥，杜绝
    flush 遍历 _dirty 时击键 add 抛错与清脏丢计数两类竞态。
    RLock：flush 内调 _flush_daily、export/import 内调 flush 均重入。
    """

    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        with self._state_lock:
            return method(self, *args, **kwargs)

    return wrapper


@dataclasses.dataclass
class _FlushBatch:
    """一次 flush_async 的在途批次（ADR-675）。

    entries/daily_entries 是提交时刻的拷贝快照（不是 _cache /
    _daily_pending 可变对象的别名）；state: pending（已提交未跑）
    → running（worker 或同步 flush 认领执行中）→ done（已落库
    或失败已回脏）。认领是单次状态迁移，保证日行加法只执行
    一次、累计覆盖写不与更新的脏数据竞态回退。
    """

    entries: list[CharStat]
    daily_entries: list[DailyCharStat]
    state: str = "pending"
    failed: bool = False


class CharStatsService:
    """字符统计领域服务，纯业务逻辑。

    采用按需加载（lazy loading）：首次遇到字符时才从数据库读取，
    避免启动时全量加载到内存。

    职责：
    - 字符统计数据的缓存管理
    - 击键时间和错误统计的累积
    - 薄弱字符查询逻辑

    不负责：
    - 数据库操作（由 Repository 负责）
    - 异步任务执行（由 AsyncExecutor 负责）
    """

    def __init__(
        self,
        repository: CharStatsRepository,
        async_executor: AsyncExecutor | None = None,
        daily_repository: CharDailyStatsRepository | None = None,
    ):
        if repository is None or not callable(getattr(repository, "init_db", None)):
            raise ValueError("invalid char stats repository")
        self._repo = repository
        self._async_executor = async_executor
        # Phase 9-part1：日粒度仓。未显式传入时，累计仓本身若已
        # 实现日协议（Sqlite / Noop 均已实现）即复用它，生产装配
        # （container.py）无需改动；既不显式传入、累计仓又无日
        # 方法的旧测试替身则日记录静默关闭，累计路径不受影响。
        if daily_repository is not None and not callable(
            getattr(daily_repository, "get_daily_range", None)
        ):
            self._daily_repo = None
        elif daily_repository is not None and callable(
            getattr(daily_repository, "get_daily_range", None)
        ):
            self._daily_repo = daily_repository
        elif isinstance(repository, CharDailyStatsRepository):
            self._daily_repo = repository
        else:
            self._daily_repo = None
        self._cache: dict[str, CharStat] = {}  # 全局数据（持久化，弱字分析用）
        self._dirty: set[str] = set()  # 全局脏标记
        self._session_cache: dict[str, CharStat] = {}  # 会话数据（慢字统计用）
        self._session_dirty: set[str] = set()
        # 日粒度待落库行：只含自上次 flush 以来新增的增量，键为
        # (day, char)。flush 时经 add_daily_batch 加法合并进库后
        # 清空——重复传入已落库行会 double-count，故清空是语义
        # 的一部分，不是缓存清理。
        self._daily_pending: dict[tuple[str, str], DailyCharStat] = {}
        # ADR-459（I15a）：内存会话态（_cache / _dirty /
        # _session_cache / _session_dirty / _daily_pending）的并发
        # 锁。打字路径在 GUI 线程 accumulate，字符统计同步入口
        # 自本轮起在 QThreadPool 线程 flush / 读库；无锁时 worker
        # flush 遍历 _dirty 的同时 GUI 线程击键 add 会抛
        # RuntimeError（set changed size during iteration），且
        # flush_async 的快照与击键计数会撕裂。RLock：flush 内调
        # _flush_daily 与 flush_async 内调 _flush_daily 均重入。
        # 锁序固定为服务锁 → 仓库锁（仓库自带 threading.Lock），
        # 仓库不回调服务，无环。锁只护内存态，不护纯仓库读
        # （get_weakest_chars 等直读仓库，已有仓库锁）。
        self._state_lock = threading.RLock()
        # ADR-675：在途 flush 批次登记 + 完成通知。同步 flush
        # （导出/关机）必须先收割在途批次，否则清脏先于落库
        # 会让导出漏行、关机丢击键。
        self._inflight_batches: list[_FlushBatch] = []
        self._inflight_cond = threading.Condition(self._state_lock)
        self._repo.init_db()

    @_with_state_lock
    def accumulate(self, char: str, keystroke_ms: float, is_error: bool) -> None:
        # ADR-657/694/720：NFC + 空格折叠后验单字，毒化整动作
        # 拒绝且不派发仓储；is_error 只认真 True。
        clean_char = _clean_stat_char(char)
        if not clean_char:
            raise ValueError("char must be exactly one character")
        char = clean_char
        is_error = is_error is True
        keystroke_ms = sanitize_stat_ms(keystroke_ms)
        # 全局缓存（持久化，弱字分析）
        if char not in self._cache:
            existing = self._repo.get(char)
            self._cache[char] = (
                existing
                if isinstance(existing, CharStat) and existing.char == char
                else CharStat(char)
            )
        self._cache[char].accumulate(keystroke_ms, is_error)
        self._dirty.add(char)

        # Phase 9-part1：同一次击键同步记入当日行。day 取本地
        # 日期（与 CharStat.last_seen 同一时钟源）；跨午夜的击键
        # 自然落入新一天的键，不跨日合并。日仓缺失时跳过。
        if self._daily_repo is not None:
            day = datetime.now().strftime("%Y-%m-%d")
            key = (day, char)
            if key not in self._daily_pending:
                self._daily_pending[key] = DailyCharStat(day=day, char=char)
            self._daily_pending[key].accumulate(keystroke_ms, is_error)

        # 会话缓存（慢字统计，从零开始）
        if char not in self._session_cache:
            self._session_cache[char] = CharStat(char)
        session_stat = self._session_cache[char]
        old_avg = session_stat.avg_ms
        old_count = session_stat.char_count
        session_stat.accumulate(keystroke_ms, is_error)
        self._session_dirty.add(char)
        if log_debug_enabled():
            log_debug(
                f"[CharStatsService] accumulate: char='{char}' "
                f"input_ms={keystroke_ms:.0f} session_count={old_count} session_avg={old_avg:.0f}ms "
                f"→ session_count={session_stat.char_count} session_avg={session_stat.avg_ms:.0f}ms"
            )

    @_with_state_lock
    def warm_chars(self, chars: list[str]) -> None:
        if not isinstance(chars, (list, tuple)) or not chars:
            return
        clean_chars = list(
            dict.fromkeys(
                clean
                for clean in (_clean_stat_char(c) for c in chars[:_MAX_WARM_CHARS])
                if clean
            )
        )
        if not clean_chars:
            return
        existing = self._repo.get_batch(clean_chars)
        wanted = set(clean_chars)
        for stat in _valid_char_rows(existing):
            if stat.char in wanted:
                self._cache[stat.char] = stat
        for char in clean_chars:
            if char not in self._cache:
                self._cache[char] = CharStat(char)

    @_with_state_lock
    def _flush_daily(self) -> None:
        """把待落库日行加法合并进库并清空（Phase 9-part1）。

        与累计 save_batch 的覆盖写不同：这里传的只是自上次
        flush 以来的增量，库侧必须相加；清空后新击键重新累计，
        故同一行不会被两次 flush 重复计入。
        """
        if not self._daily_pending or self._daily_repo is None:
            self._daily_pending.clear()
            return
        entries = list(self._daily_pending.values())
        # ADR-675：先落库后清空。旧顺序先 clear 再 add，add 抛错
        # （磁盘满等）时日行永久丢失且累计已写，两表口径分叉。
        # 本方法全程持 _state_lock，accumulate 不能中途插入。
        self._daily_repo.add_daily_batch(entries)
        self._daily_pending.clear()

    @_with_state_lock
    def flush(self) -> None:
        # ADR-675：先收割在途批次。pending 的由本线程认领执行
        # （不等队列，单线程池也不会死锁）；running 的等 worker
        # 完成通知。失败批次已回脏，下面同步路径会重试并如实抛错，
        # 导出/关机不再漏行或假成功。
        while self._inflight_batches:
            batch = self._inflight_batches[0]
            if batch.state == "pending":
                self._execute_batch(batch)
            else:
                self._inflight_cond.wait()
        if not self._dirty and not self._daily_pending:
            return
        if self._dirty:
            entries = [self._cache[c] for c in self._dirty if c in self._cache]
            self._repo.save_batch(entries)
            self._dirty.clear()
        self._flush_daily()

    @_with_state_lock
    def flush_async(self) -> None:
        if not self._dirty and not self._daily_pending:
            return
        # ADR-675：拷贝快照而非别名——提交后击键改写 _cache 对象
        # 会让 worker 落库的计数与提交时刻不一致，且 worker 逐字段
        # 读时不持锁可撕裂。清脏与登记在途批次同临界区完成。
        entries = [
            dataclasses.replace(self._cache[c]) for c in self._dirty if c in self._cache
        ]
        self._dirty.clear()
        daily_entries = (
            [dataclasses.replace(row) for row in self._daily_pending.values()]
            if self._daily_repo is not None
            else []
        )
        self._daily_pending.clear()
        batch = _FlushBatch(entries=entries, daily_entries=daily_entries)
        if self._async_executor is None:
            self._execute_batch(batch)
            return
        self._inflight_batches.append(batch)
        try:
            self._async_executor.submit(lambda: self._execute_batch(batch))
        except Exception:
            # 提交失败：摘除登记并回脏，下次 flush/关机重试；
            # 不穿透打字完成路径（数据已保留，只留痕）。
            self._inflight_batches.remove(batch)
            self._restore_batch(batch)
            log_warning("[CharStatsService] flush_async 提交失败，数据已回脏待重试")

    def _restore_batch(self, batch: _FlushBatch) -> None:
        """把失败批次回脏（调用方须持 _state_lock）。

        累计只重新标脏（下次 flush 以 _cache 当前值为准，含提交后
        的新击键）；日行是增量，必须加法合并回 pending，不能覆盖
        提交后新累计的同键行。
        """
        for entry in batch.entries:
            if entry.char in self._cache:
                self._dirty.add(entry.char)
        for row in batch.daily_entries:
            key = (row.day, row.char)
            pending = self._daily_pending.get(key)
            if pending is None:
                self._daily_pending[key] = dataclasses.replace(row)
            else:
                pending.add(row)

    def _execute_batch(self, batch: _FlushBatch) -> None:
        """认领并执行一个在途批次（worker 与同步 flush 共用）。

        认领是 pending→running 的单次迁移：同步 flush 抢先认领
        后，队列里的 worker 任务看到非 pending 直接跳过，日行
        加法不会执行两次。失败回脏 + 留痕，不抛给 worker。
        """
        with self._state_lock:
            if batch.state != "pending":
                return
            batch.state = "running"
        try:
            if batch.entries:
                self._repo.save_batch(batch.entries)
            if batch.daily_entries and self._daily_repo is not None:
                self._daily_repo.add_daily_batch(batch.daily_entries)
        except Exception:
            batch.failed = True
            with self._state_lock:
                self._restore_batch(batch)
            log_warning("[CharStatsService] 后台落库失败，数据已回脏待重试")
        finally:
            with self._state_lock:
                batch.state = "done"
                if batch in self._inflight_batches:
                    self._inflight_batches.remove(batch)
                self._inflight_cond.notify_all()

    def get_weakest_chars(
        self,
        n: int = 10,
        sort_mode: str = "error_rate",
        weights: dict | None = None,
    ) -> list[CharStat]:
        rows = self._repo.get_chars_by_sort(
            sort_mode
            if isinstance(sort_mode, str) and sort_mode in _SORT_MODES
            else "error_rate",
            _clean_weights(weights),
            clamp_integral(n, 0, 100_000, 10),
        )
        return _valid_char_rows(rows)

    @_with_state_lock
    def get_all(self) -> dict[str, CharStat]:
        # 拷贝防别名改写毒化缓存行后 flush 原样落盘（ADR-720）。
        return {char: dataclasses.replace(stat) for char, stat in self._cache.items()}

    def export_snapshot(self) -> dict:
        """导出全部字符统计快照（Phase 6-part1，见 ADR-131）。

        先 flush 再读库：get_all() 只含本会话缓存，漏掉库里从未
        warm 的字；导出必须以仓库全集为准，否则跨设备会丢字。
        """
        self.flush()
        return snapshot_to_dict(_valid_char_rows(self._repo.get_all()))

    def build_report(self, top_n: int = 10, min_count: int = 5) -> dict:
        """构建本地学习分析报告（Phase 8-part1，见 ADR-139）。

        只读聚合：先 flush 再读库全集（与 export_snapshot 同款理由——
        get_all() 只含本会话缓存，会漏掉库里从未 warm 的字），
        报告本身不写库、不改快照、不改合并语义。
        """
        top_n = _check_positive_int("top_n", top_n)
        min_count = _check_positive_int("min_count", min_count)
        self.flush()
        return build_char_stats_report(
            _valid_char_rows(self._repo.get_all()),
            top_n=top_n,
            min_count=min_count,
        )

    def daily_totals(self, start_day: str, end_day: str) -> list[dict]:
        """取 [start_day, end_day] 的每日总量（Phase 9-part1）。

        先 flush 再读日表：会话内未落库的当日击键也必须计入
        本日总量，否则当日趋势在进程退出前永远少一块。日仓缺
        失时返回空列表（不抛异常，与无日记录的旧替身兼容）。
        日期非法或 start > end 时 ValueError。
        """
        start_day, end_day = check_day_range(start_day, end_day)
        self.flush()
        if self._daily_repo is None:
            return []
        return build_daily_totals(
            _valid_daily_rows(
                _valid_daily_rows(self._daily_repo.get_daily_range(start_day, end_day))
            )
        )

    def daily_range_summary(self, start_day: str, end_day: str) -> dict:
        """取 [start_day, end_day] 的区间汇总（Phase 25-part1，见 ADR-193）。

        先 flush 再读日表（与 daily_totals 同款理由——会话内未落库
        的当日击键也必须计入本区间汇总）。只读聚合，不写库、不改
        快照、不改合并语义。日仓缺失时返回该区间的零汇总（不抛
        异常，与无日记录的旧替身兼容）；日期非法或 start > end 时
        ValueError。设置页 QML 入口属 part2 候选，本轮不做。
        """
        start_day, end_day = check_day_range(start_day, end_day)
        self.flush()
        rows = (
            _valid_daily_rows(self._daily_repo.get_daily_range(start_day, end_day))
            if self._daily_repo is not None
            else []
        )
        return build_daily_range_summary(rows, start_day, end_day)

    def daily_range_ranking(
        self,
        start_day: str,
        end_day: str,
        top_n: int = 10,
        min_count: int = 5,
    ) -> dict:
        """取 [start_day, end_day] 的区间单字榜单（Phase 27-part1，见 ADR-198）。

        先 flush 再读日表（与 daily_range_summary 同款理由——会话内
        未落库的当日击键也必须计入本区间榜单）。只读聚合，不写库、
        不改快照、不改合并语义。日仓缺失时返回该区间的空榜结构
        （totals 全 0、三榜与分桶全空），不抛异常；日期或 top_n /
        min_count 非法时 ValueError。设置页 QML 入口属 part2 候选，
        本轮不做。
        """
        start_day, end_day = check_day_range(start_day, end_day)
        top_n = _check_positive_int("top_n", top_n)
        min_count = _check_positive_int("min_count", min_count)
        self.flush()
        rows = (
            _valid_daily_rows(self._daily_repo.get_daily_range(start_day, end_day))
            if self._daily_repo is not None
            else []
        )
        return build_daily_range_ranking(
            rows, start_day, end_day, top_n=top_n, min_count=min_count
        )

    def daily_range_comparison(
        self,
        base_start_day: str,
        base_end_day: str,
        compare_start_day: str,
        compare_end_day: str,
        top_n: int = 10,
        min_count: int = 5,
    ) -> dict:
        """对比两个闭区间的日明细（Phase 28-part1，见 ADR-201）。

        先 flush 再读日表（与 daily_range_summary 同款理由——会话内
        未落库的当日击键也必须计入对比）。只读聚合，不写库、不改
        快照、不改合并语义。日仓缺失时返回两区间的空对比结构
        （汇总全 0、两榜全空、差值全 0），不抛异常；日期或 top_n /
        min_count 非法时 ValueError。设置页 QML 入口属 part2 候选，
        本轮不做。
        """
        base_start_day, base_end_day = check_day_range(base_start_day, base_end_day)
        compare_start_day, compare_end_day = check_day_range(
            compare_start_day, compare_end_day
        )
        top_n = _check_positive_int("top_n", top_n)
        min_count = _check_positive_int("min_count", min_count)
        self.flush()
        if self._daily_repo is None:
            rows: list = []
        else:
            rows = self._daily_repo.get_daily_range(
                min(base_start_day, compare_start_day),
                max(base_end_day, compare_end_day),
            )
        return build_daily_range_comparison(
            rows,
            base_start_day,
            base_end_day,
            compare_start_day,
            compare_end_day,
            top_n=top_n,
            min_count=min_count,
        )

    def daily_char_history(self, char: str, start_day: str, end_day: str) -> dict:
        """取某字在 [start_day, end_day] 的逐日轨迹（Phase 29-part1，见 ADR-204）。

        先 flush 再读日表（与 daily_range_summary 同款理由——会话内
        未落库的当日击键也必须计入本字轨迹）。只读聚合，不写库、
        不改快照、不改合并语义。日仓缺失时返回该字该区间的空轨迹
        （series 全为占位行、totals 全 0、首末记录日为 None），不抛
        异常；char 非单字或日期非法时 ValueError。设置页 QML 入口
        属 part2 候选，本轮不做。
        """
        start_day, end_day = check_day_range(start_day, end_day)
        if not _clean_stat_char(char) or _clean_stat_char(char) != char:
            raise ValueError("char must be exactly one character")
        from datetime import date as _date

        if (_date.fromisoformat(end_day) - _date.fromisoformat(start_day)).days > 3660:
            raise ValueError("daily history range too large")
        self.flush()
        rows = (
            _valid_daily_rows(self._daily_repo.get_daily_range(start_day, end_day))
            if self._daily_repo is not None
            else []
        )
        return build_daily_char_history(rows, char, start_day, end_day)

    def daily_char_ranking(self, day: str, top_n: int = 10, min_count: int = 5) -> dict:
        """取某日的单字榜单（Phase 9-part3，见 ADR-155）。

        先 flush 再读日表（与 daily_totals 同款理由——会话内未落库
        的当日击键也必须计入本日榜单）。日仓缺失时返回该日的空榜
        结构（totals 全 0、三榜与分桶全空），不抛异常，与无日记
        录的旧替身兼容；日期非法或 top_n / min_count 非法时
        ValueError。只读聚合，不写库、不改快照、不改合并语义。
        """
        day = check_day(day)
        top_n = _check_positive_int("top_n", top_n)
        min_count = _check_positive_int("min_count", min_count)
        self.flush()
        rows = (
            _valid_daily_rows(self._daily_repo.get_daily_range(day, day))
            if self._daily_repo is not None
            else []
        )
        return build_daily_char_ranking(rows, day, top_n=top_n, min_count=min_count)

    def export_daily_detail(self, start_day: str, end_day: str) -> dict:
        """导出 [start_day, end_day] 的按日明细载体（Phase 11-part1）。

        先 flush 再读日表（与 daily_totals 同款理由——会话内未落库
        的当日击键也必须计入本次导出）。只读：不改库、不推进任何
        水位、不记回执（导出不是传输，重复导出同一区间是合法的，
        指纹只在导入侧用于防重）。日仓缺失时返回该区间的空载体，
        不抛异常，与无日记录的旧替身兼容；日期非法时 ValueError。
        """
        start_day, end_day = check_day_range(start_day, end_day)
        self.flush()
        rows = (
            _valid_daily_rows(self._daily_repo.get_daily_range(start_day, end_day))
            if self._daily_repo is not None
            else []
        )
        return daily_detail_to_dict(rows, start_day, end_day)

    def list_daily_export_ledger(self) -> dict:
        """返回本机按日明细导出账本（Phase 12-part1，见 ADR-165）。

        只读：不 flush、不写库。日仓缺失或仓库无账本能力时
        ledger_supported 为 False、entries 为空——调用方不得把
        “无账本”读成“无重叠导出”，守卫导出在该路径下照常产出
        载体但不记账（与回执 receipt_guarded 退化同款语义）。
        """
        if self._daily_repo is None:
            return {"ledger_supported": False, "entries": []}
        lister = getattr(self._daily_repo, "list_daily_export_ledger", None)
        if not callable(lister):
            return {"ledger_supported": False, "entries": []}
        rows = lister()
        if not isinstance(rows, (list, tuple)):
            return {"ledger_supported": False, "entries": []}
        entries = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            try:
                entry = DailyExportLedgerEntry(
                    fingerprint=clean_bounded_text(row.get("fingerprint"), 128),
                    start_day=check_day(row.get("start_day")),
                    end_day=check_day(row.get("end_day")),
                    row_count=clamp_integral(row.get("row_count"), 0, MAX_QT_INT, 0),
                    exported_at=clean_bounded_text(row.get("exported_at"), 64),
                )
            except Exception:
                continue
            if entry.fingerprint:
                entries.append(ledger_entry_to_dict(entry))
        return {"ledger_supported": True, "entries": entries}

    def list_daily_import_receipts(self) -> dict:
        """返回本机按日明细导入回执（Phase 16-part1，见 ADR-175）。

        只读：不 flush、不写库。日仓缺失或仓库无回执能力时
        receipt_supported 为 False、entries 为空——调用方不得把
        “无回执”读成“未导入过”，与账本退化语义（ADR-165）
        同款。回执行字段：fingerprint / imported_at / row_count。
        """
        if self._daily_repo is None:
            return {"receipt_supported": False, "entries": []}
        lister = getattr(self._daily_repo, "list_daily_import_receipts", None)
        if not callable(lister):
            return {"receipt_supported": False, "entries": []}
        rows = lister()
        if not isinstance(rows, (list, tuple)):
            return {"receipt_supported": False, "entries": []}
        entries = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            fingerprint = clean_bounded_text(row.get("fingerprint"), 128)
            if not fingerprint:
                continue
            entries.append(
                {
                    "fingerprint": fingerprint,
                    "imported_at": clean_bounded_text(row.get("imported_at"), 64),
                    "row_count": clamp_integral(row.get("row_count"), 0, MAX_QT_INT, 0),
                    "start_day": clean_bounded_text(row.get("start_day"), 64),
                    "end_day": clean_bounded_text(row.get("end_day"), 64),
                }
            )
        return {"receipt_supported": True, "entries": entries}

    def export_daily_detail_guarded(
        self, start_day: str, end_day: str, allow_overlap: bool = False
    ) -> dict:
        """守卫导出 [start_day, end_day] 的按日明细载体（Phase 12-part1）。

        与只读的 export_daily_detail 不同：本方法在产出载体后记账。
        流程：先 flush 再读日表（与 export_daily_detail 同款理由），
        再查本机账本——区间与已记区间重叠且未显式放行时拒绝，
        返回 exported=False、payload=None，不写账本；空导出
        （entries 为空）恒放行且不记账（空区间不含传输，记账只
        会挡住日后该区间的真实导出）；放行或无重叠时产出载体并
        记账（同一指纹只保留首次记录，放行重导出不新增行）。
        日仓缺失时退化为只读导出（ledger_supported=False、
        recorded=False）；日期非法时 ValueError。
        """
        start_day, end_day = check_day_range(start_day, end_day)
        self.flush()
        rows = (
            _valid_daily_rows(self._daily_repo.get_daily_range(start_day, end_day))
            if self._daily_repo is not None
            else []
        )
        payload = daily_detail_to_dict(rows, start_day, end_day)
        if not rows:
            # 空导出不记账，但账本能力如实报告：有账本的仓库
            # ledger_supported 仍为 True，只是 recorded 为 False。
            return {
                "exported": True,
                "payload": payload,
                "fingerprint": daily_detail_fingerprint(rows),
                "recorded": False,
                "ledger_supported": self.list_daily_export_ledger()["ledger_supported"],
                "overlapping": [],
            }
        ledger = self.list_daily_export_ledger()
        if not ledger["ledger_supported"]:
            return {
                "exported": True,
                "payload": payload,
                "fingerprint": daily_detail_fingerprint(rows),
                "recorded": False,
                "ledger_supported": False,
                "overlapping": [],
            }
        entries = [
            DailyExportLedgerEntry(
                fingerprint=str(row["fingerprint"]),
                start_day=str(row["start_day"]),
                end_day=str(row["end_day"]),
                row_count=int(row["row_count"]),
                exported_at=str(row["exported_at"]),
            )
            for row in ledger["entries"]
        ]
        overlapping = [
            ledger_entry_to_dict(entry)
            for entry in find_overlapping_ranges(entries, start_day, end_day)
        ]
        if overlapping and allow_overlap is not True:
            return {
                "exported": False,
                "payload": None,
                "fingerprint": daily_detail_fingerprint(rows),
                "recorded": False,
                "ledger_supported": True,
                "overlapping": overlapping,
            }
        recorder = getattr(self._daily_repo, "record_daily_export", None)
        recorded = False
        if callable(recorder):
            recorded = recorder(
                daily_detail_fingerprint(rows),
                start_day,
                end_day,
                len(rows),
                payload["exported_at"],
            )
        return {
            "exported": True,
            "payload": payload,
            "fingerprint": daily_detail_fingerprint(rows),
            "recorded": recorded is True,
            "ledger_supported": True,
            "overlapping": overlapping,
        }

    def record_daily_export(self, start_day: str, end_day: str) -> dict:
        """在写盘成功后补记一次守卫导出（Phase 12-part2，见 ADR-166）。

        供 Adapter 的 QML 守卫导出用：Adapter 先查账本、再只读导出、
        写盘，写盘成功后才调本方法记账——与 CLI daily-export
        --guarded 的两段提交同款顺序。不得用本方法代替查账：
        它不做重叠判定，只记账；空区间不记账（与 guarded 同款
        理由）；日仓缺失或仓库无记账能力时 recorded 为 False、
        ledger_supported 为 False。日期非法时 ValueError。
        """
        start_day, end_day = check_day_range(start_day, end_day)
        self.flush()
        rows = (
            _valid_daily_rows(self._daily_repo.get_daily_range(start_day, end_day))
            if self._daily_repo is not None
            else []
        )
        if not rows:
            return {
                "recorded": False,
                "ledger_supported": self.list_daily_export_ledger()["ledger_supported"],
                "fingerprint": daily_detail_fingerprint(rows),
            }
        recorder = (
            getattr(self._daily_repo, "record_daily_export", None)
            if self._daily_repo is not None
            else None
        )
        if not callable(recorder):
            return {
                "recorded": False,
                "ledger_supported": False,
                "fingerprint": daily_detail_fingerprint(rows),
            }
        payload = daily_detail_to_dict(rows, start_day, end_day)
        recorded = recorder(
            daily_detail_fingerprint(rows),
            start_day,
            end_day,
            len(rows),
            payload["exported_at"],
        )
        return {
            "recorded": recorded is True,
            "ledger_supported": True,
            "fingerprint": daily_detail_fingerprint(rows),
        }

    def preview_daily_import(self, payload: object) -> dict:
        """干跑按日明细导入：只算加法合并报告，不写盘（Phase 11-part1）。

        与 import_daily_detail 共用同一校验与同一 merge_daily_rows，
        故预览报告与真实导入一致；区别是本方法不 flush、不写库、
        不记回执——预览前后持久态严格不变，重复预览同一文件也不会
        被回执挡住（回执只在真实导入时记）。已导入过的文件预览时
        already_imported 为真、changed 为 0，调用方可据此提示用户
        “该文件已导入过，真实导入将是 no-op”。日仓缺失时报告
        daily_repository 为 False，调用方不得据此假装已合并。
        Phase 23-part1：预览另附区间重叠预警（overlap_days /
        overlap_receipt_count）：待导入天与既往回执区间相交的天与
        回执条数，只提示、不拦截——重叠可能是另一台设备的正常
        数据，也可能是同一设备重叠导出的重复数据，回执不记设备
        来源故无法区分；已导入过的文件按 no-op 计、重叠字段置空，
        以免把“已导入”与“待确认的重叠”混成两条提示。
        """
        incoming = daily_detail_from_dict(payload)
        fingerprint = daily_detail_fingerprint(incoming)
        if self._daily_repo is None:
            return {
                **{
                    "imported": len(incoming),
                    "new": 0,
                    "merged": 0,
                    "changed": 0,
                },
                "already_imported": False,
                "daily_repository": False,
                "fingerprint": fingerprint,
                "changed_rows": [],
                "overlap_days": [],
                "overlap_receipt_count": 0,
            }
        has_receipt = getattr(self._daily_repo, "has_daily_import_receipt", None)
        already = has_receipt(fingerprint) is True if callable(has_receipt) else False
        if not incoming:
            return {
                "imported": 0,
                "new": 0,
                "merged": 0,
                "changed": 0,
                "already_imported": already,
                "daily_repository": True,
                "fingerprint": fingerprint,
                "changed_rows": [],
                "overlap_days": [],
                "overlap_receipt_count": 0,
            }
        days = sorted({stat.day for stat in incoming})
        existing = _valid_daily_rows(
            self._daily_repo.get_daily_range(days[0], days[-1])
        )
        _affected, report = merge_daily_rows(existing, incoming)
        # changed_rows 只列合并后确实变化的行：merge 报告只给计数不
        # 定位行，故在此按“新增行必变、已存在行按字段比对”重算一次
        # （预览不写库，重算无副作用）。
        existing_by_key = {(s.day, s.char): s for s in existing}
        changed_rows = []
        for stat in incoming:
            current = existing_by_key.get((stat.day, stat.char))
            if current is None:
                changed_rows.append(f"{stat.day}:{stat.char}")
                continue
            merged_copy = DailyCharStat(
                day=current.day,
                char=current.char,
                char_count=current.char_count,
                error_char_count=current.error_char_count,
                total_ms=current.total_ms,
                min_ms=current.min_ms,
                max_ms=current.max_ms,
            )
            merged_copy.add(stat)
            if (
                merged_copy.char_count != current.char_count
                or merged_copy.error_char_count != current.error_char_count
                or merged_copy.total_ms != current.total_ms
                or merged_copy.min_ms != current.min_ms
                or merged_copy.max_ms != current.max_ms
            ):
                changed_rows.append(f"{stat.day}:{stat.char}")
        if already:
            # 已导入过的文件真实导入将是 no-op：预览报告也按 no-op
            # 计，不展示“若再合并一次”的假设数字，以免误导用户。
            report = {
                "imported": len(incoming),
                "new": 0,
                "merged": 0,
                "changed": 0,
            }
            changed_rows = []
            overlap_days: list[str] = []
            overlap_receipt_count = 0
        else:
            lister = getattr(self._daily_repo, "list_daily_import_receipts", None)
            intervals: list[tuple[str, str]] = []
            if callable(lister):
                receipt_rows = lister()
                if isinstance(receipt_rows, (list, tuple)):
                    for row in receipt_rows:
                        if not isinstance(row, dict):
                            continue
                        try:
                            intervals.append(
                                (
                                    check_day(row.get("start_day")),
                                    check_day(row.get("end_day")),
                                )
                            )
                        except Exception:
                            continue
            overlap_days, overlap_receipt_count = receipt_overlap_days(days, intervals)
        return {
            **report,
            "already_imported": already,
            "daily_repository": True,
            "fingerprint": fingerprint,
            "changed_rows": sorted(changed_rows),
            "overlap_days": overlap_days,
            "overlap_receipt_count": overlap_receipt_count,
        }

    def import_daily_detail(self, payload: object) -> dict:
        """导入按日明细载体并加法合并，返回合并报告（Phase 11-part1）。

        先整包校验（非法即 ValueError、零写盘），再 flush、查回执、
        原子写库 + 记回执。已导入过的文件整包拒绝写入，报告
        already_imported 为真、applied_rows 为 0，库严格不变——
        这是加法合并唯一的幂等护栏，调用方不得绕过本方法直接
        调 add_daily_batch 做传输导入（内部 flush 路径除外）。
        日仓缺失时 ValueError（静默丢弃传输比报错更危险）；无
        回执能力的旧仓库（无 apply_daily_import 方法）退化为
        直接加法合并并报告 receipt_guarded 为 False，调用方须知
        该路径下重复导入会 double-count——生产 SQLite 仓库恒有
        回执能力，此退化只影响测试替身。
        """
        incoming = daily_detail_from_dict(payload)
        fingerprint = daily_detail_fingerprint(incoming)
        if self._daily_repo is None:
            raise ValueError("daily repository unavailable for daily import")
        self.flush()
        preview = self.preview_daily_import(payload)
        apply = getattr(self._daily_repo, "apply_daily_import", None)
        if callable(apply):
            applied = apply(
                incoming,
                fingerprint,
                datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            )
            return {
                **preview,
                "already_imported": applied is not True,
                "applied_rows": len(incoming) if applied is True else 0,
                "receipt_guarded": True,
            }
        self._daily_repo.add_daily_batch(incoming)
        return {
            **preview,
            "already_imported": False,
            "applied_rows": len(incoming),
            "receipt_guarded": False,
        }

    def preview_daily_restore(self, payload: object) -> dict:
        """干跑按日明细恢复：只算载体声明区间与本机现有行数，不写盘
        （Phase 21-part1，见 ADR-184）。

        与 CLI daily-restore 同款语义：载体先经
        daily_detail_from_dict 整包校验（非法即 ValueError、零写盘），
        再读声明区间内本机现有行数。预览本身不 flush、不写库、
        不动回执与账本；日仓缺失时报告 daily_repository 为 False，
        调用方不得据此假装已恢复。
        """
        incoming = daily_detail_from_dict(payload)
        assert isinstance(payload, dict)
        start_day = str(payload["start_day"])
        end_day = str(payload["end_day"])
        if self._daily_repo is None:
            return {
                "start_day": start_day,
                "end_day": end_day,
                "incoming": len(incoming),
                "existing": 0,
                "daily_repository": False,
            }
        existing = _valid_daily_rows(
            self._daily_repo.get_daily_range(start_day, end_day)
        )
        return {
            "start_day": start_day,
            "end_day": end_day,
            "incoming": len(incoming),
            "existing": len(existing),
            "daily_repository": True,
        }

    def restore_daily_detail(self, payload: object) -> dict:
        """用按日明细载体原子替换其声明区间的日行（Phase 21-part1）。

        与 CLI daily-restore 同款语义：先整包校验（非法即
        ValueError、零写盘），再 flush、经仓库 replace_daily_range
        在同一事务内删旧行 + 写载体行（载体行集为空即清空该区间）。
        回执表与账本表一律不动：恢复只改日行，不删除“曾经导入过”
        的事实，恢复后重导同一文件仍被回执挡为 already_imported；
        累计快照表与同步水位一律不动。恢复不是撤销导入——恢复是
        “把区间日行写回载体值”，不得把两者说成一回事。日仓缺失
        或仓库无 replace_daily_range 能力时 ValueError。
        """
        incoming = daily_detail_from_dict(payload)
        assert isinstance(payload, dict)
        start_day = str(payload["start_day"])
        end_day = str(payload["end_day"])
        if self._daily_repo is None:
            raise ValueError("daily repository unavailable for daily restore")
        replace = getattr(self._daily_repo, "replace_daily_range", None)
        if not callable(replace):
            raise ValueError("daily repository does not support daily range restore")
        self.flush()
        replace(incoming, start_day, end_day)
        return {
            "restored": len(incoming),
            "start_day": start_day,
            "end_day": end_day,
            "row_count": len(incoming),
        }

    def preview_daily_delete(self, start_day: str, end_day: str) -> dict:
        """干跑按日明细区间删除：只算区间内本机现有行数，不写盘
        （Phase 24-part1，见 ADR-190）。

        与 preview_daily_restore 同款语义：区间先经 check_day_range
        校验（非法即 ValueError、零写盘），预览本身不 flush、不写库、
        不动回执与账本；日仓缺失时报告 daily_repository 为 False，
        调用方不得据此假装已删除。注意：预览不 flush，故会话内
        未落库的当日行不在计数内；真实删除先 flush 再计数，删除
        报告的行数才是权威值，两者差额只能来自未落库的会话行。
        """
        start_day, end_day = check_day_range(start_day, end_day)
        if self._daily_repo is None:
            return {
                "start_day": start_day,
                "end_day": end_day,
                "existing_rows": 0,
                "days_with_rows": [],
                "daily_repository": False,
            }
        existing = _valid_daily_rows(
            self._daily_repo.get_daily_range(start_day, end_day)
        )
        return {
            "start_day": start_day,
            "end_day": end_day,
            "existing_rows": len(existing),
            "days_with_rows": sorted({stat.day for stat in existing}),
            "daily_repository": True,
        }

    def delete_daily_detail_range(self, start_day: str, end_day: str) -> dict:
        """原子删除 [start_day, end_day] 闭区间的日行（Phase 24-part1）。

        与 restore_daily_detail 同款底座：先校验区间、再确认日仓与
        replace 能力（缺失即 ValueError、零写盘），然后 flush、经
        仓库 replace_daily_range([], start, end) 在同一事务内删区间
        旧行——复用 Phase 20 的原子替换，不新增删除 SQL。删除只改
        日行本身：回执表与账本表一律不动（删除不是撤销导入，删后
        重导同一文件仍被回执挡为 already_imported）；累计快照表与
        同步水位一律不动（日行删除不改累计历史，累计报告口径不变）。
        返回的 deleted 为 flush 后区间内实际删掉的行数。
        """
        start_day, end_day = check_day_range(start_day, end_day)
        if self._daily_repo is None:
            raise ValueError("daily repository unavailable for daily delete")
        replace = getattr(self._daily_repo, "replace_daily_range", None)
        if not callable(replace):
            raise ValueError("daily repository does not support daily range delete")
        self.flush()
        existing = _valid_daily_rows(
            self._daily_repo.get_daily_range(start_day, end_day)
        )
        replace([], start_day, end_day)
        return {
            "deleted": len(existing),
            "start_day": start_day,
            "end_day": end_day,
        }

    def prepare_delta_snapshot(self) -> dict:
        """准备增量快照：仅含自上次同步以来变更过的行，不推进水位
        （Phase 7-part2，见 ADR-136）。

        先 flush 再读脏行：会话缓存里未落库的击键也必须进本次增量。
        本方法只取快照、不标水位——写盘类调用方（CLI / QML 入口）
        必须在写盘成功后调用 confirm_delta_export() 传入同一 payload
        确认，水位才推进；写盘失败时不确认，脏行仍在，下次增量
        导出会再次含它们，不会丢增量。空增量（无脏行）时确认亦为
        空操作。确认只标 payload 里列出的字：准备后新产生的脏行
        不在确认之列，下次增量仍会导出它们。
        """
        self.flush()
        dirty = _valid_char_rows(self._repo.get_dirty())
        exported_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        return snapshot_to_dict(dirty, exported_at=exported_at, kind="delta")

    def confirm_delta_export(self, payload: dict) -> int:
        """确认一次增量导出已落盘，推进其中各字的水位（Phase 7-part2）。

        只接受 prepare_delta_snapshot() 产出的增量快照原样传入：
        kind 非 \"delta\" 即 ValueError；entries 为空时不写水位，
        返回 0。返回本次标为已同步的字数。写盘失败时不要调用本
        方法——未确认的增量下次仍可导出，这是两段提交的全部意义。
        """
        if not isinstance(payload, dict) or payload.get("kind") != "delta":
            raise ValueError("confirm_delta_export requires a delta snapshot")
        entries = payload.get("entries")
        if not isinstance(entries, list) or len(entries) > 100_000:
            raise ValueError("delta snapshot entries must be a list")
        chars: list[str] = []
        seen: set[str] = set()
        for entry in entries:
            if not isinstance(entry, dict):
                raise ValueError("delta snapshot entry is missing a valid ch")
            char = _clean_stat_char(entry.get("ch"))
            if not char or char != entry.get("ch"):
                raise ValueError("delta snapshot entry is missing a valid ch")
            if char not in seen:
                seen.add(char)
                chars.append(char)
        exported_at = payload.get("exported_at")
        if chars:
            if (
                not isinstance(exported_at, str)
                or not exported_at
                or len(exported_at) > 64
            ):
                raise ValueError("delta snapshot is missing exported_at")
            self._repo.mark_synced(chars, exported_at)
        return len(chars)

    def export_delta_snapshot(self, mark_synced: bool = True) -> dict:
        """导出增量快照：仅含自上次同步以来变更过的行（Phase 6-part2，见 ADR-132）。

        mark_synced 为真时在返回前即推进水位——调用方取到 dict
        的那一刻起就视为已交付：只适用于 dict 不再经磁盘写盘的
        内存内调用（如测试、程序内直接转交）。凡是要写盘的调用
        方一律改走 prepare_delta_snapshot() + confirm_delta_export()
        两段提交，不得用本方法先标水位、后写盘（旧 flaw，见
        ADR-135 已知取舍与 ADR-136）。为假时只预览、不推进水位，
        可重复导出同一增量。空增量（无脏行）时不写水位。
        注意：导出读行与标水位之间若有新击键落库（仅异步 flush
        路径可能），该行会被一并标为已同步——单进程离线导出场景
        下不构成实际风险，见 ADR-132；两段提交路径只确认准备时
        列出的字，不受此影响。
        """
        if not isinstance(mark_synced, bool):
            raise ValueError("mark_synced must be a bool")
        payload = self.prepare_delta_snapshot()
        if mark_synced:
            self.confirm_delta_export(payload)
        return payload

    @_with_state_lock
    def import_snapshot(self, payload: object) -> dict[str, int]:
        """导入快照并合并，返回 merge_stats 报告（Phase 6-part1）。

        先整包校验（非法即 ValueError、零写盘），再 flush、按快照
        字集取库中现有行、合并、批量写回并刷新会话缓存。会话级
        缓存（慢字统计）不受影响：导入只动全局持久统计。
        """
        incoming = snapshot_from_dict(payload)
        self.flush()
        existing = _valid_char_rows(
            self._repo.get_batch([stat.char for stat in incoming])
        )
        affected, report = merge_stats(existing, incoming)
        if affected:
            self._repo.save_batch(affected)
            for stat in affected:
                self._cache[stat.char] = stat
        return report

    def preview_import(self, payload: object) -> dict:
        """干跑导入：只算合并结果，不写盘（Phase 6-part3）。

        与 import_snapshot 共用同一校验与同一 merge_stats，故预览
        的报告与真实导入一致；区别是本方法不 flush、不 save、不
        改缓存——连未落库的会话击键也不会被顺带写盘，预览前后
        持久态严格不变。返回报告 + changed_chars（新增或字段确实
        变化的字，按码点排序；重复导入同一快照时为空）。
        注意：预览以持久库为准；调用方若有未 flush 的会话击键，
        真实导入会先 flush 再合并，个别字的合并结果可能与预览
        不同——CLI 路径无会话缓存，预览即精确。
        """
        incoming = snapshot_from_dict(payload)
        existing = _valid_char_rows(
            self._repo.get_batch([stat.char for stat in incoming])
        )
        affected, report = merge_stats(existing, incoming)
        before = {stat.char: stat for stat in existing}
        changed_chars = sorted(
            stat.char
            for stat in affected
            if stat.char not in before or before[stat.char] != stat
        )
        return {**report, "changed_chars": changed_chars}

    @_with_state_lock
    def preview_restore(self, payload: object) -> dict:
        """干跑恢复：只算删除清单，不写盘（Phase 7-part3）。

        与 preview_import 共用同一校验（整包校验、只接受全量快照）：
        增量包拒绝，防止用局部包恢复误删全部非增量行。删除清单 =
        （持久行 ∪ 未 flush 的脏字）中不在快照里的字，按码点排序；
        仅 warm 未脏的字不是持久行，恢复不会删它们，故不计入。
        预览不 flush、不 save：恢复本身会先 flush 再整表替换，预览
        列出的删除集与真实恢复一致（与 preview_import 的会话偏差
        说明同款：预览以持久库 + 脏集为准）。
        """
        if not isinstance(payload, dict) or payload.get("kind", "full") != "full":
            raise ValueError("restore preview requires a full snapshot ")
        incoming = snapshot_from_dict(payload)
        incoming_chars = {stat.char for stat in incoming}
        persisted = {stat.char for stat in _valid_char_rows(self._repo.get_all())}
        deleted_chars = sorted((persisted | set(self._dirty)) - incoming_chars)
        return {
            "restored": len(incoming),
            "deleted": len(deleted_chars),
            "deleted_chars": deleted_chars,
        }

    @_with_state_lock
    def restore_snapshot(self, payload: object) -> dict[str, int]:
        """从全量快照恢复整库：整表替换，不是合并（Phase 6-part3）。

        导入是 max 合并、不可逆：一次误导入（错文件、被抬高的计数）
        无法靠“再导一次”撤销。本方法把库精确恢复到备份快照的
        状态——备份里没有的字会被删除，备份里的计数原样写回。
        只接受全量快照（kind 缺失视为 full、kind="delta" 拒绝）：
        用增量包恢复会误删全部非增量行，是数据丢失陷阱，必须挡住。
        恢复后会话缓存与库一致（不在备份里的字从缓存逐出），
        会话级慢字缓存不受影响；恢复行经 replace_all 一律标脏，
        可经下一次增量导出继续传播。
        """
        if not isinstance(payload, dict) or payload.get("kind", "full") != "full":
            raise ValueError("restore requires a full snapshot ")
        incoming = snapshot_from_dict(payload)
        self.flush()
        self._repo.replace_all(incoming)
        self._cache = {stat.char: stat for stat in incoming}
        self._dirty.clear()
        return {"restored": len(incoming)}

    @_with_state_lock
    def get_slow_chars(
        self, threshold_ms: float = 500.0, limit: int = 10
    ) -> list[tuple[str, float]]:
        threshold_ms = (
            min(10.0**18, max(0.0, float(threshold_ms)))
            if is_finite_number(threshold_ms)
            else 500.0
        )
        limit = clamp_integral(limit, 0, 100_000, 10)
        if limit == 0:
            return []
        heap: list[tuple[float, str]] = []
        for char in self._session_dirty:
            if char in self._session_cache:
                stat = self._session_cache[char]
                if stat.avg_ms >= threshold_ms:
                    time_s = round(stat.avg_ms / 1000, 1)
                    if len(heap) < limit:
                        heapq.heappush(heap, (time_s, char))
                    elif time_s > heap[0][0]:
                        heapq.heapreplace(heap, (time_s, char))
        return [(char, time) for time, char in sorted(heap, reverse=True)]

    @_with_state_lock
    def get_fastest_char_time(self) -> float:
        """本场最快字耗时（秒）：会话级单字平均耗时（avg_ms）的最小值。

        与 get_slow_chars 同源对称：都读 _session_cache / _session_dirty
        （本场会话级，clear() 清空）；最慢取阈值上的最大值，最快取全量
        单字最小值，不设阈值——快字无需慢字阈值。秒数 round(..., 2)：
        最快字值落在 0.0–0.5 秒区间，1 位小数会把真实 0.04 秒抹成 0.0
        与“未测得”哨兵重合，见 ADR-397。无击键场记 0.0（哨兵）。
        avg_ms 与最慢字耗时同款口径（含错字 500ms 罚时，见
        char_stat.py 的 accumulate），快慢两极值同源可比。
        """
        fastest: float | None = None
        for char in self._session_dirty:
            if char in self._session_cache:
                stat = self._session_cache[char]
                time_s = round(stat.avg_ms / 1000, 2)
                if fastest is None or time_s < fastest:
                    fastest = time_s
        return fastest if fastest is not None else 0.0

    @_with_state_lock
    def get_slow_entries(
        self,
        text: str,
        threshold_ms: float = 500.0,
        limit: int = 10,
        phrase_positions: set[int] | None = None,
    ) -> list[tuple[str, float]]:
        """Get slow entries, grouping only chars actually typed as a phrase.

        Args:
            text: The source text being typed (for word boundary detection).
            threshold_ms: Minimum average time in ms to be considered slow.
            limit: Maximum number of entries to return.
            phrase_positions: Positions marked as phrase input (grow_length > 1).
                Only consecutive positions BOTH slow AND in phrase_positions are grouped.

        Returns:
            List of (entry_text, avg_time_seconds) sorted by time descending.
        """
        if not isinstance(text, str):
            return []
        threshold_ms = (
            min(10.0**18, max(0.0, float(threshold_ms)))
            if is_finite_number(threshold_ms)
            else 500.0
        )
        limit = clamp_integral(limit, 0, 100_000, 10)
        if limit == 0:
            return []
        phrase_positions = (
            {
                pos
                for pos in phrase_positions
                if isinstance(pos, int)
                and not isinstance(pos, bool)
                and 0 <= pos < len(text)
            }
            if isinstance(phrase_positions, (set, frozenset, list, tuple))
            else set()
        )
        slow_data: dict[str, float] = {}
        for char in self._session_dirty:
            if char in self._session_cache:
                stat = self._session_cache[char]
                if stat.avg_ms >= threshold_ms:
                    slow_data[char] = round(stat.avg_ms / 1000, 1)

        if not slow_data:
            return []

        slow_positions: set[int] = set()
        for i, ch in enumerate(text):
            # ADR-694：慢字键已折叠空格类，位置匹配同口径折叠
            if fold_space_char(ch) in slow_data:
                slow_positions.add(i)

        if not slow_positions:
            return sorted(slow_data.items(), key=lambda item: (-item[1], item[0]))[
                :limit
            ]

        phrase = phrase_positions or set()

        if log_debug_enabled():
            log_debug(
                f"[CharStatsService] get_slow_entries: text='{text}' "
                f"slow_positions={sorted(slow_positions)} phrase_positions={sorted(phrase)}"
            )

        # 1. 提取 phrase_positions 中的连续区间（词组区间）
        phrase_ranges: list[tuple[int, int]] = []
        if phrase:
            sorted_phrase = sorted(phrase)
            start = sorted_phrase[0]
            prev = start
            for pos in sorted_phrase[1:]:
                if pos == prev + 1:
                    prev = pos
                else:
                    phrase_ranges.append((start, prev + 1))
                    start = pos
                    prev = pos
            phrase_ranges.append((start, prev + 1))

        log_debug(f"[CharStatsService] phrase_ranges={phrase_ranges}")

        # 2. 先处理词组区间：只要区间内包含慢字，就把整个词组作为一个条目
        #    时间取词组内所有字的耗时之和（反映词组整体输入耗时）
        covered_slow: set[int] = set()
        result: list[tuple[str, float]] = []
        for start, end in phrase_ranges:
            range_slow = [p for p in range(start, end) if p in slow_positions]
            if range_slow:
                word_text = "".join(text[p] for p in range(start, end))
                # 词组耗时 = 词组内所有字的时间之和（每个字的 per_char_ms 相同）
                sum_time = round(
                    sum(slow_data[fold_space_char(text[p])] for p in range_slow), 1
                )
                result.append((word_text, sum_time))
                covered_slow.update(range_slow)
                log_debug(
                    f"[CharStatsService] phrase word: '{word_text}' "
                    f"range=({start},{end}) slow_in_range={range_slow} sum_time={sum_time}s"
                )

        # 3. 处理未被词组覆盖的慢字（逐字输入部分），不合并
        remaining_slow = sorted(slow_positions - covered_slow)
        for pos in remaining_slow:
            ch = text[pos]
            if fold_space_char(ch) in slow_data:
                result.append((ch, slow_data[fold_space_char(ch)]))
                log_debug(
                    f"[CharStatsService] remaining single: '{ch}' "
                    f"time={slow_data[fold_space_char(ch)]}s"
                )

        heap: list[tuple[float, str]] = []
        for entry_text, time_s in result:
            if len(heap) < limit:
                heapq.heappush(heap, (time_s, entry_text))
            elif time_s > heap[0][0]:
                heapq.heapreplace(heap, (time_s, entry_text))
        top = [(entry_text, time) for time, entry_text in sorted(heap, reverse=True)]
        log_debug(f"[CharStatsService] get_slow_entries result: {top}")
        return top

    @_with_state_lock
    def clear(self) -> None:
        """清空会话级数据（慢字统计），保留全局数据（弱字分析）。"""
        self._session_cache.clear()
        self._session_dirty.clear()
