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


# 错误率分桶边界（与 Phase 8 报告同款口径，见 char_stats_report.py）：
# (0, 5] 为 low，(5, 20] 为 medium，> 20 为 high。
_BUCKET_LOW_MAX = 5.0
_BUCKET_MEDIUM_MAX = 20.0

DEFAULT_TOP_N = 10
DEFAULT_MIN_COUNT = 5


def _check_int(name: str, value: object) -> int:
    """校验 top_n / min_count：须为 >= 1 的整数（布尔除外）。"""
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer (got {value!r})")
    if value < 1:
        raise ValueError(f"{name} must be >= 1 (got {value})")
    return value


def build_daily_char_ranking(
    rows: list[DailyCharStat],
    day: str,
    top_n: int = DEFAULT_TOP_N,
    min_count: int = DEFAULT_MIN_COUNT,
) -> dict:
    """由日行集构建指定某日的单字榜单（只读，不改任何输入行）。

    Phase 9-part3（见 ADR-155）：把 Phase 9-part1 的日表读成一份
    “某日弱字复盘”——与 Phase 8 累计报告同款三榜 + 分桶口径，但
    样本只取该日的日行（他日行即使混入输入也被按 day 过滤掉，
    不会污染本日榜单）。无记录的某日不是错误：totals 全 0、
    三榜与分桶全空，调用方按空榜展示即可。

    输出：
        {
            "day": day,
            "totals": {distinct_chars / total_keystrokes / total_errors /
                       error_rate / avg_ms}（与 build_daily_totals 单日项同口径），
            "weakest_by_error_rate": [...],  # DailyCharStat.to_dict() 条目
            "slowest_by_avg_ms": [...],
            "most_practiced": [...],
            "error_rate_buckets": {"zero" / "low" / "medium" / "high": 字数},
        }

    防噪声与排序约定与 Phase 8 报告逐字一致：榜单与分桶只统计
    达标字（char_count >= min_count，缺省 5）；并列按码点升序断平
    （错误率并列再按次数降序、再按字升序；平均耗时并列同款；
    次数并列按字升序）。totals 不受 min_count 影响，始终反映该日全量。
    参数校验：day 须为 YYYY-MM-DD，top_n / min_count 须为 >= 1
    的整数（布尔除外），否则 ValueError。
    """
    day = check_day(day)
    top_n = _check_int("top_n", top_n)
    min_count = _check_int("min_count", min_count)

    day_rows = [row for row in rows if row.day == day]
    total_keystrokes = sum(row.char_count for row in day_rows)
    total_errors = sum(row.error_char_count for row in day_rows)
    total_ms = sum(row.total_ms for row in day_rows)
    totals = {
        "distinct_chars": len(day_rows),
        "total_keystrokes": total_keystrokes,
        "total_errors": total_errors,
        "error_rate": round((total_errors / total_keystrokes * 100), 1)
        if total_keystrokes
        else 0.0,
        "avg_ms": round((total_ms / total_keystrokes), 1) if total_keystrokes else 0.0,
    }

    qualified = [row for row in day_rows if row.char_count >= min_count]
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
    for row in qualified:
        rate = row.error_rate
        if rate == 0:
            buckets["zero"] += 1
        elif rate <= _BUCKET_LOW_MAX:
            buckets["low"] += 1
        elif rate <= _BUCKET_MEDIUM_MAX:
            buckets["medium"] += 1
        else:
            buckets["high"] += 1

    return {
        "day": day,
        "totals": totals,
        "weakest_by_error_rate": [row.to_dict() for row in weakest],
        "slowest_by_avg_ms": [row.to_dict() for row in slowest],
        "most_practiced": [row.to_dict() for row in most_practiced],
        "error_rate_buckets": buckets,
    }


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


def build_daily_range_summary(
    rows: list[DailyCharStat], start_day: str, end_day: str
) -> dict:
    """由日行集汇总 [start_day, end_day] 闭区间的总量（只读纯函数）。

    Phase 25-part1（见 ADR-193）：逐日列表（build_daily_totals）之上
    的区间聚合——区间内总量、覆盖天数与跨日去重字数，供 Service
    daily_range_summary 与 CLI daily-summary 消费。不读库、不写库、
    不改任何输入行；区间外行（调用方误传时）不计入，days_in_range
    按自然日历算（含无记录的天），口径与 build_daily_totals 一致
    （error_rate / avg_ms 保留 1 位小数，零击键时为 0.0）。
    """
    start, end = check_day_range(start_day, end_day)
    in_range = [row for row in rows if start <= row.day <= end]
    days_in_range = (date.fromisoformat(end) - date.fromisoformat(start)).days + 1
    days_with_records = len({row.day for row in in_range})
    total_keystrokes = sum(row.char_count for row in in_range)
    total_errors = sum(row.error_char_count for row in in_range)
    total_ms = sum(row.total_ms for row in in_range)
    return {
        "start_day": start,
        "end_day": end,
        "days_in_range": days_in_range,
        "days_with_records": days_with_records,
        "days_without_records": days_in_range - days_with_records,
        "distinct_chars": len({row.char for row in in_range}),
        "total_keystrokes": total_keystrokes,
        "total_errors": total_errors,
        "error_rate": round((total_errors / total_keystrokes * 100), 1)
        if total_keystrokes
        else 0.0,
        "avg_ms": round((total_ms / total_keystrokes), 1) if total_keystrokes else 0.0,
    }
