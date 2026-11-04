from dataclasses import dataclass
from datetime import datetime


@dataclass
class CharStat:
    """单字打字统计实体。

    记录每个字符的输入历史，用于跨会话累积统计。
    聚合数据天然无冲突 —— 每个字只有一个维度的值，
    不存在"本地说 100 次、远端说 200 次"的矛盾。
    """

    char: str
    char_count: int = 0
    error_char_count: int = 0
    total_ms: float = 0.0
    min_ms: float = 0.0
    max_ms: float = 0.0
    last_seen: str = ""

    def __post_init__(self):
        if not self.char:
            raise ValueError("char cannot be empty")
        if len(self.char) != 1:
            raise ValueError("char must be exactly one character")
        if self.char_count < 0:
            self.char_count = 0
        if self.error_char_count < 0:
            self.error_char_count = 0
        if self.total_ms < 0:
            self.total_ms = 0.0

    def accumulate(self, keystroke_ms: float, is_error: bool) -> None:
        """累积一次字符上屏结果。

        @param keystroke_ms: 此次字符的按键耗时（毫秒）
        @param is_error: 是否错误字符
        """
        self.char_count += 1
        self.total_ms += keystroke_ms

        if is_error:
            self.error_char_count += 1
            self.total_ms += 500  # 防止因瞬时按错导致累计时长太短，特在此罚时

        # 只有打字正确才考虑更新最短耗时
        if not is_error and (self.min_ms == 0.0 or keystroke_ms < self.min_ms):
            self.min_ms = keystroke_ms

        if keystroke_ms > self.max_ms:
            self.max_ms = keystroke_ms

        self.last_seen = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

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

    def merge(self, other: "CharStat") -> None:
        """合并另一个 CharStat（用于跨设备同步）。

        策略：char_count 系取 max，min/max/ms 取极值，last_seen 取最新。
        """
        if other.char != self.char:
            raise ValueError(
                f"Cannot merge different chars: {self.char} vs {other.char}"
            )

        self.char_count = max(self.char_count, other.char_count)
        self.error_char_count = max(self.error_char_count, other.error_char_count)
        self.total_ms = max(self.total_ms, other.total_ms)
        # min_ms==0 表示“尚未有正确击键”（accumulate 只在正确时更新
        # min），此时传入的真实最小值必须采纳；旧条件
        # other.min_ms < self.min_ms 在 self.min_ms==0 时恒假，
        # 会导致合并后 min 永远卡在 0（Phase 6-part1 激活 merge 时发现并修正）。
        if other.min_ms > 0 and (self.min_ms == 0 or other.min_ms < self.min_ms):
            self.min_ms = other.min_ms
        self.max_ms = max(self.max_ms, other.max_ms)
        self.last_seen = max(self.last_seen, other.last_seen)

    def to_dict(self) -> dict:
        return {
            "ch": self.char,
            "charCount": self.char_count,
            "errorCharCount": self.error_char_count,
            "errorRate": round(self.error_rate, 1),
            "avgMs": round(self.avg_ms, 1),
            # Phase 45-part1（见 ADR-237）：累计 total_ms 原值取整
            # 1 位下发，不由 avgMs × charCount 反推（avgMs 已取整
            # 1 位，反推会引入误差，与区间榜单条目 totalMs 同款
            # 立场）；展示用，非快照往返用——快照仍须用原始字段，
            # 见 char_stats_sync.py（取整值往返会失真）。
            "totalMs": round(self.total_ms, 1),
            "minMs": round(self.min_ms, 1),
            "maxMs": round(self.max_ms, 1),
            "lastSeen": self.last_seen,
        }
