"""字符统计本地学习分析报告（纯逻辑，无 Qt、无 IO）。

Phase 8-part1（见 ADR-139）：把 Phase 6/7 已落地的字符统计库
读成一份可直接看、可直接存档的学习报告——不联网、不改库、
不改快照合并语义（仍为 max 合并，见 ADR-131），只做只读聚合。

报告结构（全部字段确定性排序，同一输入同一输出，便于存档比对）：
    {
        "totals": {
            "distinct_chars":  distinct 字数（库中行数，含 0 次字），
            "total_keystrokes": 所有字 char_count 之和，
            "total_errors": 所有字 error_char_count 之和，
            "error_rate": 总错误率（%，保留 1 位小数），
            "avg_ms": 加权平均耗时（total_ms / total_keystrokes，保留 1 位），
            "total_ms": 总耗时（全库 total_ms 原值加总，保留 1 位，
                Phase 42-part1 起下发，不由 avg_ms 反推），
        },
        "weakest_by_error_rate": [...],  # 按错误率降序，见下
        "slowest_by_avg_ms": [...],      # 按平均耗时降序，见下
        "most_practiced": [...],         # 按练习次数降序
        "error_rate_buckets": {          # 达标字（char_count >= min_count）
            "zero": 错误率为 0 的字数，
            "low": 0 < 错误率 <= 5 的字数，
            "medium": 5 < 错误率 <= 20 的字数，
            "high": 错误率 > 20 的字数，
        },
    }

榜单条目复用 CharStat.to_dict()（ch / charCount / errorCharCount /
errorRate / avgMs / totalMs / minMs / maxMs / lastSeen；totalMs 自
Phase 45-part1 起下发，见 ADR-237），不另造字段口径。

两个防噪声约定（与薄弱字练习“样本太少不进榜”同款思路）：
- 榜单与分桶只统计达标字：char_count >= min_count（缺省 5）。
  1 次样本的 100% 错误率、0 次字不进榜、不进桶；totals 不受
  min_count 影响，始终反映全库。
- 并列时按码点升序断平：错误率并列再按次数降序、再按字升序；
  平均耗时并列再按次数降序、再按字升序；次数并列按字升序。
  排序键全部可复现，不依赖 dict 插入顺序。

参数校验：top_n / min_count 必须为 >= 1 的整数（bool 除外），
否则 ValueError；调用方（Service / CLI）把 ValueError 翻译为
返回码 2，不得写盘、不得把半成品报告当成功输出。
"""

from __future__ import annotations

from typing import Iterable

from ...models.entity.char_stat import (
    MAX_STAT_COUNT,
    MAX_STAT_MS,
    CharStat,
    is_lone_surrogate,
    is_valid_stat_char,
)
from ...utils.safe_numbers import is_finite_number

DEFAULT_TOP_N = 10
DEFAULT_MIN_COUNT = 5

# 分桶边界（错误率 %）：(0, 5] 为 low，(5, 20] 为 medium，> 20 为 high。
_BUCKET_LOW_MAX = 5.0
_BUCKET_MEDIUM_MAX = 20.0


def _check_int(name: str, value: object, cap: int) -> int:
    """ADR-721：与日报告同款钳制（top_n 钳行数上限、min_count 钳
    MAX_STAT_COUNT + 1），不改变合法语义，只挡巨数直达下游。"""
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer")
    if value < 1:
        raise ValueError(f"{name} must be >= 1")
    return min(value, cap)


# ADR-721：纯函数 rows 直达面行数上限（与 char_daily_report 同款）。
MAX_REPORT_ROWS = 1_000_000


def _strict_char_fields(fields: tuple) -> bool:
    """载体/合并口径的原始字段校验（与 snapshot_from_dict 同款）。

    实体构造会钳制自愈毒化数值，但快照/合并是持久化语义：
    "5"/True/NaN 冒充不得静默改写成 0 后写盘，须整包拒绝。
    """
    char_count, error_count = fields[1], fields[2]
    for count in (char_count, error_count):
        if (
            isinstance(count, bool)
            or not isinstance(count, int)
            or not 0 <= count <= MAX_STAT_COUNT
        ):
            return False
    if error_count > char_count:
        return False
    for ms in fields[3:6]:
        if not is_finite_number(ms) or not 0 <= float(ms) <= MAX_STAT_MS:
            return False
    if (
        float(fields[4]) > 0
        and float(fields[5]) > 0
        and float(fields[4]) > float(fields[5])
    ):
        return False
    last_seen = fields[6]
    return (
        isinstance(last_seen, str)
        and len(last_seen) <= 64
        and not any(is_lone_surrogate(c) for c in last_seen)
    )


def clean_char_rows(
    rows: object,
    *,
    strict: bool = False,
    limit: int = MAX_REPORT_ROWS,
) -> list[CharStat]:
    """把 rows 入参清洗为独立的累计行拷贝列表（ADR-721 单点）。

    与 clean_daily_rows 同款：容器只认可迭代对象、generator 只
    物化一遍、行数超 limit 响亮 ValueError；每行须为 CharStat 且
    char 身份合法，字段读一次后重构拷贝（构造后直写毒化的数值
    经实体钳制自愈、last_seen 毒化回空串、与入参断别名）。
    非 strict（只读报告）非法行丢弃、容器非法回空集；strict
    （快照/合并）任一非法即 ValueError 整包拒绝、不回显毒化值。
    """
    if rows is None or isinstance(rows, (str, bytes, dict)):
        if strict:
            raise ValueError("rows must be an iterable of CharStat")
        return []
    try:
        iterator = iter(rows)  # type: ignore[arg-type]
    except TypeError:
        if strict:
            raise ValueError("rows must be an iterable of CharStat") from None
        return []
    cleaned: list[CharStat] = []
    for index, row in enumerate(iterator):
        if index >= limit:
            raise ValueError(f"rows exceed the limit {limit}")
        copy: CharStat | None = None
        if isinstance(row, CharStat) and is_valid_stat_char(row.char):
            try:
                fields = (
                    row.char,
                    row.char_count,
                    row.error_char_count,
                    row.total_ms,
                    row.min_ms,
                    row.max_ms,
                    row.last_seen,
                )
                if not strict or _strict_char_fields(fields):
                    copy = CharStat(
                        char=fields[0],
                        char_count=fields[1],
                        error_char_count=fields[2],
                        total_ms=fields[3],
                        min_ms=fields[4],
                        max_ms=fields[5],
                        last_seen=fields[6],
                    )
            except Exception:
                copy = None
        if copy is None:
            if strict:
                raise ValueError(f"row {index} is not a valid char stat row")
            continue
        cleaned.append(copy)
    return cleaned


def _entry(stat: CharStat) -> dict:
    return stat.to_dict()


def build_char_stats_report(
    stats: Iterable[CharStat],
    top_n: int = DEFAULT_TOP_N,
    min_count: int = DEFAULT_MIN_COUNT,
) -> dict:
    """由字符统计行集构建学习分析报告（只读，不改任何输入行）。"""
    top_n = _check_int("top_n", top_n, MAX_REPORT_ROWS)
    min_count = _check_int("min_count", min_count, MAX_STAT_COUNT + 1)

    rows = clean_char_rows(stats)
    total_keystrokes = sum(stat.char_count for stat in rows)
    total_errors = sum(stat.error_char_count for stat in rows)
    total_ms = sum(stat.total_ms for stat in rows)
    totals = {
        # ADR-721：distinct 是字数不是行数（重复行不虚增）。
        "distinct_chars": len({stat.char for stat in rows}),
        "total_keystrokes": total_keystrokes,
        "total_errors": total_errors,
        "error_rate": round((total_errors / total_keystrokes * 100), 1)
        if total_keystrokes
        else 0.0,
        "avg_ms": round((total_ms / total_keystrokes), 1) if total_keystrokes else 0.0,
        # Phase 42-part1（见 ADR-231）：此前 total_ms 只在函数内
        # 用于算 avg_ms 就丢弃，与按日链路 Phase 38 之前的缺口同款：
        # 同均速不同总投入的两库在平均耗时上同高，却无法从报告
        # 本身读出总投入。现下发原值加总 1 位小数，不由 avg_ms 反推
        # （3 字各 100.04ms 鉴别例：反推 300.0ms，原值 300.1ms）。
        "total_ms": round(total_ms, 1),
    }

    qualified = [stat for stat in rows if stat.char_count >= min_count]
    weakest = sorted(
        qualified,
        key=lambda s: (-s.error_rate, -s.char_count, s.char),
    )[:top_n]
    slowest = sorted(
        qualified,
        key=lambda s: (-s.avg_ms, -s.char_count, s.char),
    )[:top_n]
    most_practiced = sorted(
        qualified,
        key=lambda s: (-s.char_count, s.char),
    )[:top_n]

    buckets = {"zero": 0, "low": 0, "medium": 0, "high": 0}
    for stat in qualified:
        rate = stat.error_rate
        if rate == 0:
            buckets["zero"] += 1
        elif rate <= _BUCKET_LOW_MAX:
            buckets["low"] += 1
        elif rate <= _BUCKET_MEDIUM_MAX:
            buckets["medium"] += 1
        else:
            buckets["high"] += 1

    return {
        "totals": totals,
        "weakest_by_error_rate": [_entry(s) for s in weakest],
        "slowest_by_avg_ms": [_entry(s) for s in slowest],
        "most_practiced": [_entry(s) for s in most_practiced],
        "error_rate_buckets": buckets,
    }
