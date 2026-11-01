"""日粒度字符统计聚合（纯逻辑，无 Qt、无 IO）。

Phase 9-part1（见 ADR-153）：把 DailyCharStat 日行按天汇总为
每日总量，供按日趋势（下一轮）与 CLI daily 子命令消费。本模块
只做只读聚合，不读库、不写库、不改快照合并语义。

输出按 day 升序，每项：
    {
        "day": "2026-11-01",
        "distinct_chars": 当日有记录的字数，
        "total_keystrokes": 当日 char_count 之和，
        "total_errors": 当日 error_char_count 之和，
        "error_rate": 总错误率（%，保留 1 位小数），
        "avg_ms": 加权平均耗时（total_ms / total_keystrokes，保留 1 位），
    }

日期校验：start_day / end_day 必须为 YYYY-MM-DD 且 start <= end，
否则 ValueError；调用方（Service / CLI）把 ValueError 翻译为
返回码 2，不得输出半成品。
"""

from __future__ import annotations

from datetime import date

from ...models.entity.char_daily_stat import DailyCharStat


def check_day(value: object) -> str:
    """校验单个 YYYY-MM-DD 日期字符串，返回原值。"""
    if not isinstance(value, str):
        raise ValueError(f"day must be YYYY-MM-DD string (got {value!r})")
    try:
        date.fromisoformat(value)
    except ValueError:
        raise ValueError(f"day must be YYYY-MM-DD (got {value!r})") from None
    if len(value) != 10:
        raise ValueError(f"day must be YYYY-MM-DD (got {value!r})")
    return value


def check_day_range(start_day: str, end_day: str) -> tuple[str, str]:
    """校验闭区间 [start_day, end_day]，返回原值对。"""
    start = check_day(start_day)
    end = check_day(end_day)
    if start > end:
        raise ValueError(f"start_day {start} must not be after end_day {end}")
    return start, end


def build_daily_totals(rows: list[DailyCharStat]) -> list[dict]:
    """由日行集按天汇总总量（只读，不改任何输入行）。"""
    grouped: dict[str, list[DailyCharStat]] = {}
    for row in rows:
        grouped.setdefault(row.day, []).append(row)

    result: list[dict] = []
    for day in sorted(grouped):
        day_rows = grouped[day]
        total_keystrokes = sum(row.char_count for row in day_rows)
        total_errors = sum(row.error_char_count for row in day_rows)
        total_ms = sum(row.total_ms for row in day_rows)
        result.append(
            {
                "day": day,
                "distinct_chars": len(day_rows),
                "total_keystrokes": total_keystrokes,
                "total_errors": total_errors,
                "error_rate": round((total_errors / total_keystrokes * 100), 1)
                if total_keystrokes
                else 0.0,
                "avg_ms": round((total_ms / total_keystrokes), 1)
                if total_keystrokes
                else 0.0,
            }
        )
    return result
