from dataclasses import dataclass
from datetime import date

from .char_stat import (
    MAX_STAT_COUNT,
    MAX_STAT_MS,
    is_lone_surrogate,
    sanitize_stat_count,
    sanitize_stat_ms,
)


def is_valid_stat_day(value: object) -> bool:
    """day 是否为真实日历日的规范 YYYY-MM-DD（ADR-711）。

    此前只验长度与连字符位置：2026-99-99、2026-W01-1 等
    假日期可入实体、落库后按字符串区间比较静默错位；
    非 str 则 len() 裸崩。规范形回比与 check_day 同口径。
    """
    if not isinstance(value, str) or len(value) != 10:
        return False
    try:
        return date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


@dataclass
class DailyCharStat:
    """单字单日统计实体（Phase 9-part1，见 ADR-153）。

    与累计 CharStat 的区别只在口径，不在字段语义：同一 (day, char)
    的一日内击键聚合，跨日不合并、跨设备不 max 合并。day 为本地
    日期字符串 ``YYYY-MM-DD``；min_ms == 0 表示当日尚无正确击键
    （与 CharStat.accumulate 的 min 语义一致）。
    """

    day: str
    char: str
    char_count: int = 0
    error_char_count: int = 0
    total_ms: float = 0.0
    min_ms: float = 0.0
    max_ms: float = 0.0

    def __post_init__(self):
        if not is_valid_stat_day(self.day):
            raise ValueError(f"day must be YYYY-MM-DD (got {repr(self.day)[:64]})")
        if self.char == "":
            raise ValueError("char cannot be empty")
        if not isinstance(self.char, str) or len(self.char) != 1:
            raise ValueError("char must be exactly one character")
        if is_lone_surrogate(self.char):
            raise ValueError("char must not be a lone surrogate")
        # ADR-680：与累计实体同一值域单点（见 char_stat）。
        self.char_count = sanitize_stat_count(self.char_count)
        self.error_char_count = min(
            sanitize_stat_count(self.error_char_count), self.char_count
        )
        self.total_ms = sanitize_stat_ms(self.total_ms)
        self.min_ms = sanitize_stat_ms(self.min_ms)
        self.max_ms = sanitize_stat_ms(self.max_ms)

    def accumulate(self, keystroke_ms: float, is_error: bool) -> None:
        """累积一次字符上屏结果，语义与 CharStat.accumulate 逐字一致。

        错误击键同样加 500ms 罚时；只有正确击键才更新 min_ms。
        """
        keystroke_ms = sanitize_stat_ms(keystroke_ms)
        self.char_count = min(MAX_STAT_COUNT, self.char_count + 1)
        self.total_ms = min(MAX_STAT_MS, self.total_ms + keystroke_ms)

        if is_error:
            self.error_char_count = min(self.char_count, self.error_char_count + 1)
            self.total_ms = min(
                MAX_STAT_MS, self.total_ms + 500
            )  # 与累计口径一致：防瞬时按错导致累计时长太短

        if not is_error and (self.min_ms == 0.0 or keystroke_ms < self.min_ms):
            self.min_ms = keystroke_ms

        if keystroke_ms > self.max_ms:
            self.max_ms = keystroke_ms

    @property
    def avg_ms(self) -> float:
        if self.char_count == 0:
            return 0.0
        return self.total_ms / self.char_count

    @property
    def error_rate(self) -> float:
        if self.char_count == 0:
            return 0.0
        return (self.error_char_count / self.char_count) * 100

    def add(self, other: "DailyCharStat") -> None:
        """把另一同 (day, char) 行加法合并进本行（日粒度合并语义）。

        注意：这与累计 CharStat.merge() 的 max 语义不同——日行是
        增量，同一天的两次落库必须相加而非取 max，否则跨会话的
        当日击键会被后一次落库覆盖丢弃。min 按“忽略 0 取最小”
        合并，max 取最大，total_ms 相加。
        """
        if other.day != self.day or other.char != self.char:
            raise ValueError(
                f"Cannot add different daily rows: {(self.day, self.char)} "
                f"vs {(other.day, other.char)}"
            )
        # ADR-680：加法合并封顶，与落库 SQL 的 MIN(cap, 和)
        # 同口径，不溢出 int64、不转 REAL。
        self.char_count = min(MAX_STAT_COUNT, self.char_count + other.char_count)
        self.error_char_count = min(
            self.char_count,
            self.error_char_count + other.error_char_count,
        )
        self.total_ms = min(MAX_STAT_MS, self.total_ms + other.total_ms)
        if other.min_ms > 0 and (self.min_ms == 0 or other.min_ms < self.min_ms):
            self.min_ms = other.min_ms
        self.max_ms = max(self.max_ms, other.max_ms)

    def to_dict(self) -> dict:
        return {
            "day": self.day,
            "ch": self.char,
            "charCount": self.char_count,
            "errorCharCount": self.error_char_count,
            "errorRate": round(self.error_rate, 1),
            "avgMs": round(self.avg_ms, 1),
            # Phase 45-part1（见 ADR-237）：当日 total_ms 原值取整
            # 1 位下发，不由 avgMs × charCount 反推（avgMs 已取整
            # 1 位，反推会引入误差，与区间榜单条目 totalMs 同款
            # 立场）；展示用，非明细传输往返用——明细载体仍须用
            # 原始字段，见 char_daily_transfer.py（取整值往返会失真）。
            "totalMs": round(self.total_ms, 1),
            "minMs": round(self.min_ms, 1),
            "maxMs": round(self.max_ms, 1),
        }
