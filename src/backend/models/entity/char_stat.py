import math
from dataclasses import dataclass
from datetime import datetime

# ADR-680：字符统计值域单点。计数 / 毫秒此前只有下界钳制，
# 上界与有限性无人守：快照导入 charCount=10**30 校验放行、
# 落库时 OverflowError 崩导入；NaN total_ms 落库变 NULL 撞
# NOT NULL；inf max_ms 落库后 MAX 合并永不自愈、导出再导入
# 被自家校验拒绝；日行加法溢出 int64 时 SQLite 静默转 REAL，
# 计数类型毒化。上限取远超真实打字量、又给日行加法留足
# int64 余量的值：计数 10**15（两行相加仍远低于 2**63），
# 毫秒 10**18（计数上限 × 每键 1000ms）。实体构造即钳制
# （读回毒化行同样自愈），导入校验则超限整包拒绝。
MAX_STAT_COUNT = 10**15
MAX_STAT_MS = 10**18


def sanitize_stat_count(value: object) -> int:
    """计数钳制到 [0, MAX_STAT_COUNT]：非数值 / 非有限回 0。"""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 0
    if isinstance(value, float) and not math.isfinite(value):
        return 0
    return min(MAX_STAT_COUNT, max(0, int(value)))


def sanitize_stat_ms(value: object) -> float:
    """毫秒钳制到 [0, MAX_STAT_MS]：非数值 / 非有限回 0.0。"""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 0.0
    try:
        result = float(value)
    except OverflowError:
        return MAX_STAT_MS if value > 0 else 0.0
    if not math.isfinite(result):
        return 0.0
    return min(MAX_STAT_MS, max(0.0, result))


def is_lone_surrogate(char: str) -> bool:
    """单字是否为孤立代理（UTF-8 不可编码，落库即崩）。"""
    return isinstance(char, str) and len(char) == 1 and 0xD800 <= ord(char) <= 0xDFFF


def is_valid_stat_char(value: object) -> bool:
    """统计键是否为合法单字（ADR-711 读回/写入同口径单点）。"""
    return isinstance(value, str) and len(value) == 1 and not is_lone_surrogate(value)


def sanitize_last_seen(value: object) -> str:
    """last_seen 清洗（ADR-711）：与快照导入 lastSeen 同口径
    （str、≤64 字、无孤立代理），毒化值回空串自愈，不再让
    merge 的 max(str, int) 崩、十万字时间戳驻留导出。"""
    if (
        not isinstance(value, str)
        or len(value) > 64
        or any(is_lone_surrogate(c) for c in value)
    ):
        return ""
    return value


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
        # ADR-711：非 str 键此前 len()/ord() 裸崩 TypeError、
        # bytes 单字节还被 ord() 放行成 b'a' 键；统一 ValueError。
        if self.char == "":
            raise ValueError("char cannot be empty")
        if not isinstance(self.char, str) or len(self.char) != 1:
            raise ValueError("char must be exactly one character")
        if is_lone_surrogate(self.char):
            raise ValueError("char must not be a lone surrogate")
        self.last_seen = sanitize_last_seen(self.last_seen)
        self.char_count = sanitize_stat_count(self.char_count)
        # 错误数不得超过总数（error_rate ≤ 100 的不变量；导入
        # 校验整包拒绝，实体层钳制兜底读回的毒化行）。
        self.error_char_count = min(
            sanitize_stat_count(self.error_char_count), self.char_count
        )
        self.total_ms = sanitize_stat_ms(self.total_ms)
        self.min_ms = sanitize_stat_ms(self.min_ms)
        self.max_ms = sanitize_stat_ms(self.max_ms)

    def accumulate(self, keystroke_ms: float, is_error: bool) -> None:
        """累积一次字符上屏结果。

        @param keystroke_ms: 此次字符的按键耗时（毫秒）
        @param is_error: 是否错误字符
        """
        # ADR-680：击键耗时同样过值域（NaN/inf/负数回 0，
        # 不毒化 total/min/max）；计数与总时长封顶不溢出。
        keystroke_ms = sanitize_stat_ms(keystroke_ms)
        self.char_count = min(MAX_STAT_COUNT, self.char_count + 1)
        self.total_ms = min(MAX_STAT_MS, self.total_ms + keystroke_ms)

        if is_error:
            self.error_char_count = min(self.char_count, self.error_char_count + 1)
            self.total_ms = min(
                MAX_STAT_MS, self.total_ms + 500
            )  # 防止因瞬时按错导致累计时长太短，特在此罚时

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
