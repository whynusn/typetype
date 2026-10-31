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
    repetitions_per_char: int = 5
    line_length: int = 20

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
            "totalChars": self.total_chars,
            "repetitionsPerChar": self.repetitions_per_char,
            "lineLength": self.line_length,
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
    仅由薄弱字组成的跟打练习行：每个薄弱字恰好出现
    ``repetitions_per_char`` 次（覆盖保证），行按 ``line_length`` 切分，
    相邻重复尽可能消除。输入顺序不影响输出：生成前按码点排序，
    同一 seed 下同一字集恒得同一材料，便于复现与测试。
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
            )
        pool = [ch for ch in chars for _ in range(opts.repetitions_per_char)]
        rng = Random(opts.seed)
        rng.shuffle(pool)
        ordered = _deadjacent(pool)
        lines = tuple(
            "".join(ordered[i : i + opts.line_length])
            for i in range(0, len(ordered), opts.line_length)
        )
        counts = {ch: opts.repetitions_per_char for ch in chars}
        return WeakPracticeMaterial(
            lines=lines,
            chars=tuple(chars),
            counts=counts,
            repetitions_per_char=opts.repetitions_per_char,
            line_length=opts.line_length,
        )
