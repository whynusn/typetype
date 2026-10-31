import heapq
from collections import Counter
from dataclasses import dataclass, field
from random import Random

from ...models.entity.char_stat import CharStat


@dataclass(frozen=True)
class WeakPracticeOptions:
    """薄弱字练习材料生成选项。"""

    repetitions_per_char: int = 5
    line_length: int = 20
    seed: int | None = None
    weighted_repetitions: bool = False

    def __post_init__(self) -> None:
        if self.repetitions_per_char < 1:
            raise ValueError("repetitions_per_char must be at least 1")
        if self.line_length < 1:
            raise ValueError("line_length must be at least 1")


@dataclass(frozen=True)
class WeakPracticeMaterial:
    """一次生成的薄弱字练习材料（纯数据，不含 Qt / IO）。"""

    lines: tuple[str, ...] = ()
    chars: tuple[str, ...] = ()
    counts: dict[str, int] = field(default_factory=dict)
    # 每字错误率（与 CharStat.error_rate 同单位：百分比 0–100；统计中
    # 没有该字时按 0 计）。加权遍数只看相对大小，明细展示直接读本字段。
    error_rates: dict[str, float] = field(default_factory=dict)
    repetitions_per_char: int = 5
    line_length: int = 20
    weighted_repetitions: bool = False

    @property
    def text(self) -> str:
        return "\n".join(self.lines)

    @property
    def total_chars(self) -> int:
        return sum(self.counts.values())

    def to_dict(self) -> dict:
        return {
            "text": self.text,
            "lines": list(self.lines),
            "chars": list(self.chars),
            "counts": dict(self.counts),
            "errorRates": dict(self.error_rates),
            "totalChars": self.total_chars,
            "repetitionsPerChar": self.repetitions_per_char,
            "lineLength": self.line_length,
            "weightedRepetitions": self.weighted_repetitions,
        }


def _deadjacent(pool: list[str]) -> list[str]:
    """消除相邻重复：每步取剩余最多且不等于上一字的字（堆式重排）。

    逐字贪心换位在尾部会失效（剩余全为同字时已无可换）；堆式按剩余
    次数取字则在“最高频字数 ≤ (总数+1)/2”（本服务各字次数相等，恒
    成立）时保证无相邻重复。只有一种不同字时无法消除，属必然结果
    （单字练习本就是重复该字），不为此引入填充字——填充会稀释薄弱
    字密度、违背练习材料的初衷。并列时以洗牌后首次出现顺序决胜，
    故同一 seed 下输出仍确定、不同 seed 下顺序仍有变化。
    """
    counts = Counter(pool)
    first_seen: dict[str, int] = {}
    for i, ch in enumerate(pool):
        first_seen.setdefault(ch, i)
    heap = [(-count, first_seen[ch], ch) for ch, count in counts.items()]
    heapq.heapify(heap)
    placed: list[str] = []
    prev: str | None = None
    while heap:
        neg_count, order, ch = heapq.heappop(heap)
        if ch == prev and heap:
            neg_count2, order2, ch2 = heapq.heappop(heap)
            heapq.heappush(heap, (neg_count, order, ch))
            neg_count, order, ch = neg_count2, order2, ch2
        placed.append(ch)
        prev = ch
        if neg_count + 1 < 0:
            heapq.heappush(heap, (neg_count + 1, order, ch))
    return placed


class WeakPracticeService:
    """薄弱字练习材料生成领域服务，纯逻辑、离线、确定性。

    输入为已排好序的薄弱字统计（通常来自 CharStatsService），输出为
    仅由薄弱字组成的跟打练习行：默认每个薄弱字恰好出现
    ``repetitions_per_char`` 次（覆盖保证），行按 ``line_length`` 切分，
    相邻重复尽可能消除。输入顺序不影响输出：生成前按码点排序，
    同一 seed 下同一字集恒得同一材料，便于复现与测试。
    加权模式见 _repetition_counts：每字遍数按错误率缩放，错得越多
    练得越多，但每字至少 1 遍、不丢字。
    不负责：数据库查询（由调用方先取薄弱字）、UI / Bridge 接线。
    """

    def generate(
        self,
        stats: list[CharStat],
        options: WeakPracticeOptions | None = None,
    ) -> WeakPracticeMaterial:
        opts = options or WeakPracticeOptions()
        chars = sorted({stat.char for stat in stats if stat.char})
        if not chars:
            return WeakPracticeMaterial(
                repetitions_per_char=opts.repetitions_per_char,
                line_length=opts.line_length,
                weighted_repetitions=opts.weighted_repetitions,
            )
        counts = self._repetition_counts(chars, stats, opts)
        pool = [ch for ch in chars for _ in range(counts[ch])]
        rng = Random(opts.seed)
        rng.shuffle(pool)
        ordered = _deadjacent(pool)
        lines = tuple(
            "".join(ordered[i : i + opts.line_length])
            for i in range(0, len(ordered), opts.line_length)
        )
        return WeakPracticeMaterial(
            lines=lines,
            chars=tuple(chars),
            counts=counts,
            error_rates=self._rates_by_char(chars, stats),
            repetitions_per_char=opts.repetitions_per_char,
            line_length=opts.line_length,
            weighted_repetitions=opts.weighted_repetitions,
        )

    @staticmethod
    def _rates_by_char(chars: list[str], stats: list[CharStat]) -> dict[str, float]:
        """每字错误率：同一字出现多次取最高，统计中没有该字按 0 计。

        加权遍数与明细展示共用本字段：加权只看相对大小（百分比与
        小数单位不影响缩放结果），明细展示直接按百分比出数。
        """
        rates: dict[str, float] = {}
        for stat in stats:
            if stat.char:
                rates[stat.char] = max(rates.get(stat.char, 0.0), stat.error_rate)
        return {ch: rates.get(ch, 0.0) for ch in chars}

    def _repetition_counts(
        self,
        chars: list[str],
        stats: list[CharStat],
        opts: WeakPracticeOptions,
    ) -> dict[str, int]:
        """按选项算每字遍数：等遍数直接返回基准；加权按错误率缩放。

        加权公式：以该批字中最高错误率为基准，遍数 =
        round(基准 × (0.5 + 0.5 × 错误率 / 最高错误率))，下限 1 遍。
        错得最多的字练满基准遍数，错误率为零的字仍练半数（取整）遍，
        不因加权丢字；各字错误率相等或全为零时退化为等遍数。
        遍数不等时堆式消相邻重复不再恒可做到零相邻（最高频字数可能
        超过总数一半），此时算法仍尽可能消除、剩余相邻属必然结果。
        """
        base = opts.repetitions_per_char
        if not opts.weighted_repetitions:
            return {ch: base for ch in chars}
        rates = self._rates_by_char(chars, stats)
        max_rate = max(rates.values(), default=0.0)
        if max_rate <= 0:
            return {ch: base for ch in chars}
        return {
            ch: max(1, round(base * (0.5 + 0.5 * rates.get(ch, 0.0) / max_rate)))
            for ch in chars
        }
