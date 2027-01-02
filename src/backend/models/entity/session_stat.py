"""
会话统计数据结构体

用于封装单次打字会话的各项指标，底层指标为基础数据，其他指标为计算属性。
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import uuid4

from .._shape import (
    count as _count,
    identity as _identity,
    metric as _metric,
    percent as _percent,
    slow_chars as _clean_slow_chars,
    true_bool as _true_bool,
)


def _count_like(value: Any) -> float | int:
    """key_stroke_count 既有 int/float 双形保留：int 钳计数界、
    float 钳指标界，bool/字符串/容器/非有限回 0。"""
    if isinstance(value, int) and not isinstance(value, bool):
        return _count(value)
    return _metric(value)


@dataclass
class SessionStat:
    """会话统计数据结构体"""

    # 唯一标识
    id: str = field(default_factory=lambda: str(uuid4()))

    # 文本ID（服务端主键，仅服务端文本可提交成绩）
    text_id: str = ""

    # 打字统计数据
    time: float = 0.0
    key_stroke_count: float = 0.0
    char_count: int = 0
    wrong_char_count: int = 0
    backspace_count: int = 0
    correction_count: int = 0
    date: str = ""

    # 峰值统计
    peak_speed: float = 0.0
    peak_key_stroke: float = 0.0
    peak_code_length: float = 0.0

    # 错一罚五开关（ADR-147）：由 TypingService 从配置同步，默认关；
    # 开启后 speed 改用 penalized_char_count 计算，旧分数不可比。
    penalized_speed_enabled: bool = False

    # 慢字列表 [(char, seconds), ...]
    # 打词率（0~100）
    word_typing_rate: float = 0.0
    # 标顶次数
    biao_ding_count: int = 0
    slow_chars: list[tuple[str, float]] = field(default_factory=list)

    # 首字耗时（秒）：按下「开始」到打出第一个字之间计时器累计的用时，
    # 1 位小数；默认 0.0 为“未测得”哨兵（本场未打出第一个字，或未按
    # 「开始」直接提交），见 ADR-395。
    first_char_time: float = 0.0

    # 最快字耗时（秒）：本场打得最快的那一个单字的平均耗时（会话级单字
    # 平均耗时 avg_ms 的最小值，2 位小数）；默认 0.0 为“未测得”哨兵（本场
    # 未打字），见 ADR-397。
    fastest_char_time: float = 0.0

    # 最长连续正确字数（字）：本场连续打对的字数的最大值；按提交顺序连续
    # 提交且与原文一致的字计入当前连续，一个错字打断、当前连续清零，删除 /
    # 替换后当前连续按已打文本末尾重算，历史最大值不回退（与峰值速度“峰值
    # 不回退”同款语义）；默认 0 为合法值（未打出连续正确字，或未打字），
    # 显示侧直接显示 0，不设“-”哨兵，见 ADR-399。
    longest_correct_streak: int = 0

    # 最长连续错误字数（字）：本场连续打错的字数的最大值；按提交顺序连续
    # 提交且与原文不一致的字计入当前连续，一个正确字打断、当前连续清零，
    # 删除 / 替换后当前连续按已打文本末尾重算，历史最大值不回退（与峰值
    # 速度“峰值不回退”同款语义）；默认 0 为合法值（未打出连续错误字，或
    # 未打字），显示侧直接显示 0，不设“-”哨兵，见 ADR-403。
    longest_wrong_streak: int = 0

    # 平均连续正确字数（字）：本场已打文本中各段连续正确字（maximal
    # correct runs）的长度均值，1 位小数；由 typing_events._sync_avg_
    # correct_streak 在每次 TextCommitted 折叠后同步（纯追加路径由已闭合
    # 段累计逐字维护，覆盖 / 替换 / 删除路径由 _recompute_correct_streak
    # 全量重算后同步）；默认 0.0 为合法值（无正确字场：全错或未打字），
    # 显示侧直接显示 0.0，不设“-”哨兵；无“历史最大值不回退”语义——它
    # 是当前已打文本的函数，删除 / 覆盖后按新文本重算，与最长连对的峰值
    # 语义不同，见 ADR-405。
    avg_correct_streak: float = 0.0

    # 平均连续错误字数（字）：本场已打文本中各段连续错误字（maximal
    # wrong runs）的长度均值，1 位小数；由 typing_events._sync_avg_
    # wrong_streak 在每次 TextCommitted 折叠后同步（纯追加路径由已闭合
    # 段累计逐字维护，覆盖 / 替换 / 删除路径由 _recompute_correct_streak
    # 全量重算后同步）；默认 0.0 为合法值（无错误字场：全对或未打字），
    # 显示侧直接显示 0.0，不设“-”哨兵；无“历史最大值不回退”语义——它
    # 是当前已打文本的函数，删除 / 覆盖后按新文本重算，与最长连错的峰值
    # 语义不同，见 ADR-407。
    avg_wrong_streak: float = 0.0

    def __post_init__(self):
        # ADR-723：直达构造收口——身份整串拒绝（id 毒化/为空
        # 重新生成防碰撞）、计数/指标钳界（字符串/容器/bool/
        # NaN/inf/巨数/负数不驻留、不裸崩）、错字数不超过字数、
        # penalized 只认真 bool、slow_chars 清洗拷贝断别名、
        # date 只认有界 str（毒化回当前时间，与空串同路）。
        self.id = _identity(self.id) or str(uuid4())
        self.text_id = _identity(self.text_id)
        self.time = _metric(self.time)
        self.key_stroke_count = _count_like(self.key_stroke_count)
        self.char_count = _count(self.char_count)
        self.wrong_char_count = min(_count(self.wrong_char_count), self.char_count)
        self.backspace_count = _count(self.backspace_count)
        self.correction_count = _count(self.correction_count)
        self.peak_speed = _metric(self.peak_speed)
        self.peak_key_stroke = _metric(self.peak_key_stroke)
        self.peak_code_length = _metric(self.peak_code_length)
        self.penalized_speed_enabled = _true_bool(self.penalized_speed_enabled)
        self.word_typing_rate = _percent(self.word_typing_rate)
        self.biao_ding_count = _count(self.biao_ding_count)
        self.slow_chars = _clean_slow_chars(self.slow_chars)
        self.first_char_time = _metric(self.first_char_time)
        self.fastest_char_time = _metric(self.fastest_char_time)
        self.longest_correct_streak = _count(self.longest_correct_streak)
        self.longest_wrong_streak = _count(self.longest_wrong_streak)
        self.avg_correct_streak = _metric(self.avg_correct_streak)
        self.avg_wrong_streak = _metric(self.avg_wrong_streak)
        if (
            not isinstance(self.date, str)
            or not self.date
            or len(self.date) > 64
            or any(0xD800 <= ord(ch) <= 0xDFFF for ch in self.date)
        ):
            self.date = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    @property
    def penalized_char_count(self) -> int:
        """错一罚五：有效字数 = 已打字数 - 错字数 × 5，最低为 0。"""
        return max(0, _count(self.char_count) - _count(self.wrong_char_count) * 5)

    @property
    def speed(self) -> float:
        time = _metric(self.time)
        if time == 0:
            return 0.0
        counted = (
            self.penalized_char_count
            if _true_bool(self.penalized_speed_enabled)
            else _count(self.char_count)
        )
        return _metric(counted * 60 / time)

    @property
    def keyStroke(self) -> float:
        time = _metric(self.time)
        if time == 0:
            return 0.0
        return _metric(_metric(self.key_stroke_count) / time)

    @property
    def codeLength(self) -> float:
        char_count = _count(self.char_count)
        if char_count == 0:
            return 0.0
        return _metric(_metric(self.key_stroke_count) / char_count)

    @property
    def accuracy(self) -> float:
        char_count = _count(self.char_count)
        if char_count == 0:
            return 100.0
        correct_chars = char_count - min(_count(self.wrong_char_count), char_count)
        return (correct_chars / char_count) * 100

    @property
    def effectiveSpeed(self) -> float:
        return self.speed * (self.accuracy / 100)

    @property
    def correction_rate(self) -> float:
        """回改率：回改次数占已打字数的百分比；无字场记 0.0（无字则无回改，

        与 accuracy 空字场记 100.0 不同是定义不同，见 ADR-383）。回改
        次数理论上可超过字数（同一字反复回改），比值不钳制上限。
        """
        char_count = _count(self.char_count)
        if char_count == 0:
            return 0.0
        return _metric(_count(self.correction_count) / char_count * 100)

    @property
    def backspace_rate(self) -> float:
        """退格率：退格次数占已打字数的百分比；无字场记 0.0（无字则无退格，

        与 accuracy 空字场记 100.0 不同是定义不同，见 ADR-385）。退格
        次数理论上可超过字数（同一字反复退格），比值不钳制上限。
        """
        char_count = _count(self.char_count)
        if char_count == 0:
            return 0.0
        return _metric(_count(self.backspace_count) / char_count * 100)

    @property
    def biao_ding_rate(self) -> float:
        """标顶率：标顶次数占已打字数的百分比；无字场记 0.0（无字则无标顶，

        与 accuracy 空字场记 100.0 不同是定义不同，见 ADR-387）。标顶
        按提交事件计次（每次提交至多计 1 次，见 typing_events.py），字数
        按增长计，零增长提交仍可计标顶，故比值理论上可超过字数，不钳制上限。
        """
        char_count = _count(self.char_count)
        if char_count == 0:
            return 0.0
        return _metric(_count(self.biao_ding_count) / char_count * 100)

    @property
    def slowest_char_time(self) -> float:
        """最慢字耗时：单场慢字条目中的最大单字平均耗时（秒）；无慢字场记 0.0。

        慢字条目由 CharStatsService.get_slow_entries 产出（单字平均耗时
        >= 500ms、按耗时降序、至多 10 条，见 char_stats_service.py），
        最大值即本场最卡的单字耗时；不钳制上限，见 ADR-389。
        """
        return max(
            (seconds for _, seconds in _clean_slow_chars(self.slow_chars)),
            default=0.0,
        )

    @property
    def slow_char_count(self) -> int:
        """慢字个数：单场慢字条目数；无慢字场记 0。

        慢字条目由 CharStatsService.get_slow_entries 产出（单字平均耗时
        >= 500ms、按耗时降序、至多 10 条，见 char_stats_service.py），
        故个数上限为 10；连续慢字成词时合并为一条，计 1 条，见 ADR-391。
        """
        return len(_clean_slow_chars(self.slow_chars))

    @property
    def slow_char_total_time(self) -> float:
        """慢字总耗时：单场慢字条目各条秒数之和（秒）；无慢字场记 0.0。

        慢字条目由 CharStatsService.get_slow_entries 产出（单字平均耗时
        >= 500ms、按耗时降序、至多 10 条，见 char_stats_service.py），
        每条秒数已是 1 位小数（avg_ms / 1000 四舍五入；成词合并条亦对
        各字秒数之和取 1 位小数）；故总和再 round(..., 1)，只为抹掉
        二进制浮点求和 artifact（如 1.2 + 1.1 = 2.3000000000000003），
        不改变数值口径；不钳制上限（条目至多 10 条、每条秒数不钳制，
        与最慢字耗时不钳制同款，见 ADR-389）。
        """
        return round(
            sum(seconds for _, seconds in _clean_slow_chars(self.slow_chars)), 1
        )

    @property
    def keyAccuracy(self) -> float:
        key_stroke_count = _metric(self.key_stroke_count)
        if key_stroke_count == 0:
            return 100.0
        wrong_keys = (
            _count(self.backspace_count)
            + _count(self.correction_count) * self.codeLength
        )
        return (
            min(
                100.0,
                max(0.0, (key_stroke_count - wrong_keys) / key_stroke_count),
            )
            * 100
        )
