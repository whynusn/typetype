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

from datetime import date, timedelta

from ...models.entity.char_daily_stat import DailyCharStat
from ...models.entity.char_stat import (
    MAX_STAT_COUNT,
    MAX_STAT_MS,
    is_lone_surrogate,
)
from ...utils.safe_numbers import is_finite_number


def check_day(value: object) -> str:
    """校验单个 YYYY-MM-DD 日期字符串，返回原值。"""
    if not isinstance(value, str):
        raise ValueError("day must be YYYY-MM-DD string")
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        raise ValueError("day must be YYYY-MM-DD") from None
    # ADR-676：fromisoformat 还接受 ISO 周日期 `2026-W01-1`
    # （恰好 10 字符），下游按字符串比较 day（榜单匹配、SQL
    # 区间删除）会假空 / 误删近一年。规范形回比一处收口。
    if parsed.isoformat() != value:
        raise ValueError("day must be YYYY-MM-DD")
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

# ADR-677：逐日展开（build_daily_char_history）跨度上限。展开
# 物化与区间天数成正比（全区间 365 万天实测外推 ~1.2 GiB），
# 而删除 / 汇总 / 榜单只过滤已有行、大区间合法——上限只加在
# 展开点，不加在共享的 check_day_range。3660 天 ≈ 10 年，
# 单字轨迹足够；超限抛 ValueError，适配层既有 failed 信号承接。
MAX_DAILY_HISTORY_DAYS = 3660


def _check_int(name: str, value: object, cap: int) -> int:
    """校验 top_n / min_count：须为 >= 1 的整数（布尔除外），超界钳制。

    ADR-721：top_n 钳到行数上限（再大也只是全取）、min_count 钳到
    MAX_STAT_COUNT + 1（计数清洗后不超 MAX_STAT_COUNT，再大同为
    无字达标）——钳制不改变任何合法输入的语义，只挡巨数直达下游。
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer")
    if value < 1:
        raise ValueError(f"{name} must be >= 1")
    return min(value, cap)


# ADR-721：纯函数 rows 直达面行数上限。报告/合并物化入参时封顶，
# 防 generator 无界消费；100 万行远超真实日表（服务层按区间取行），
# 超限响亮 ValueError，不静默截断出错误总量。载体导出另有更严的
# MAX_DAILY_DETAIL_ENTRIES（与导入校验同口径，见 char_daily_transfer）。
MAX_REPORT_ROWS = 1_000_000


def _strict_daily_fields(fields: tuple) -> bool:
    """载体/合并口径的原始字段校验（与 daily_detail_from_dict 同款）。

    实体构造会把毒化数值钳制自愈，但载体与合并是持久化语义：
    "5"/True/NaN 这类冒充不得被静默改写成 0 后写盘或进指纹，
    须整包拒绝。故 strict 路径先验原始类型/值域，再重构拷贝。
    """
    char_count, error_count = fields[2], fields[3]
    for count in (char_count, error_count):
        if (
            isinstance(count, bool)
            or not isinstance(count, int)
            or not 0 <= count <= MAX_STAT_COUNT
        ):
            return False
    if error_count > char_count:
        return False
    for ms in fields[4:7]:
        if not is_finite_number(ms) or not 0 <= float(ms) <= MAX_STAT_MS:
            return False
    return not (
        float(fields[5]) > 0
        and float(fields[6]) > 0
        and float(fields[5]) > float(fields[6])
    )


def clean_daily_rows(
    rows: object,
    *,
    strict: bool = False,
    limit: int = MAX_REPORT_ROWS,
) -> list[DailyCharStat]:
    """把 rows 入参清洗为独立的日行拷贝列表（ADR-721 单点）。

    容器只认可迭代对象（str/bytes/dict/None/不可迭代不是行集）；
    generator 只物化一遍（此前区间榜单/对比多遍消费，totals 与
    榜单口径 silently 分叉）。每行须为 DailyCharStat 且 day/char
    身份合法；字段逐项读一次后重构拷贝——构造后被直写毒化的
    数值字段（"5"/True/负数/NaN/inf/巨数、error > total）经实体
    钳制自愈，返回行与入参断别名。

    非 strict（只读报告）：非法行丢弃、容器非法回空集，与服务层
    _valid_daily_rows 的过滤口径一致；行数超 limit 响亮 ValueError
    （截断会算错总量）。strict（载体/指纹/合并）：任一非法即
    ValueError 整包拒绝（含原始数值冒充，见 _strict_daily_fields），
    异常文案不回显毒化值。
    """
    if rows is None or isinstance(rows, (str, bytes, dict)):
        if strict:
            raise ValueError("rows must be an iterable of DailyCharStat")
        return []
    try:
        iterator = iter(rows)  # type: ignore[arg-type]
    except TypeError:
        if strict:
            raise ValueError("rows must be an iterable of DailyCharStat") from None
        return []
    cleaned: list[DailyCharStat] = []
    for index, row in enumerate(iterator):
        if index >= limit:
            raise ValueError(f"rows exceed the limit {limit}")
        copy: DailyCharStat | None = None
        if isinstance(row, DailyCharStat):
            try:
                fields = (
                    row.day,
                    row.char,
                    row.char_count,
                    row.error_char_count,
                    row.total_ms,
                    row.min_ms,
                    row.max_ms,
                )
                if not strict or _strict_daily_fields(fields):
                    copy = DailyCharStat(
                        day=fields[0],
                        char=fields[1],
                        char_count=fields[2],
                        error_char_count=fields[3],
                        total_ms=fields[4],
                        min_ms=fields[5],
                        max_ms=fields[6],
                    )
            except Exception:
                copy = None
        if copy is None:
            if strict:
                raise ValueError(f"row {index} is not a valid daily stat row")
            continue
        cleaned.append(copy)
    return cleaned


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
                       error_rate / avg_ms / total_ms}（与 build_daily_totals
                       单日项同口径，Phase 41-part1 起含 total_ms），
            "weakest_by_error_rate": [...],  # DailyCharStat.to_dict() 条目
            # （Phase 45-part1 起含 totalMs，见 ADR-237），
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
    top_n = _check_int("top_n", top_n, MAX_REPORT_ROWS)
    min_count = _check_int("min_count", min_count, MAX_STAT_COUNT + 1)

    day_rows = [row for row in clean_daily_rows(rows) if row.day == day]
    total_keystrokes = sum(row.char_count for row in day_rows)
    total_errors = sum(row.error_char_count for row in day_rows)
    total_ms = sum(row.total_ms for row in day_rows)
    totals = {
        # ADR-721：distinct 是字数不是行数（重复行不虚增）。
        "distinct_chars": len({row.char for row in day_rows}),
        "total_keystrokes": total_keystrokes,
        "total_errors": total_errors,
        "error_rate": round((total_errors / total_keystrokes * 100), 1)
        if total_keystrokes
        else 0.0,
        "avg_ms": round((total_ms / total_keystrokes), 1) if total_keystrokes else 0.0,
        # Phase 41-part1（见 ADR-229）：当日总耗时原值加总，1 位小数——
        # 此前 total_ms 只在函数内用于算 avg_ms 就丢弃，与 Phase 38-part1
        # 之前 build_daily_totals、Phase 39-part1 之前区间汇总的缺口
        # 同款：同均速不同总投入的两天在平均耗时上同高，总投入却
        # 差一个数量级；下发后单日榜单展示行与 CLI daily-ranking
        # 直接取原值，不由 avg_ms × total_keystrokes 反推。空日 0.0；
        # totals 不受 min_count 影响，仍反映该日全量。
        "total_ms": round(total_ms, 1),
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
    for row in clean_daily_rows(rows):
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
                "distinct_chars": len({row.char for row in day_rows}),
                "total_keystrokes": total_keystrokes,
                "total_errors": total_errors,
                "error_rate": round((total_errors / total_keystrokes * 100), 1)
                if total_keystrokes
                else 0.0,
                "avg_ms": round((total_ms / total_keystrokes), 1)
                if total_keystrokes
                else 0.0,
                # Phase 38-part1（见 ADR-223）：当日总耗时原值加总，
                # 1 位小数——此前 total_ms 只在函数内用于算 avg_ms
                # 就丢弃，平均耗时图掩盖了“同均速不同总投入”的
                # 差异；下发后趋势总耗时分图直接取原值，不由
                # avg_ms × total_keystrokes 反推（avg_ms 已取整
                # 1 位，反推会引入误差，与单字轨迹 totalMs 同款
                # 立场，见 ADR-219）。
                "total_ms": round(total_ms, 1),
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
    in_range = [row for row in clean_daily_rows(rows) if start <= row.day <= end]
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
        # Phase 39-part1（见 ADR-225）：区间总耗时原值加总，1 位小数——
        # 此前 total_ms 只在函数内用于算 avg_ms 就丢弃，与 Phase 38-part1
        # 之前 build_daily_totals 的缺口同款：同均速不同总投入的两个区间
        # 在平均耗时上同高，总投入却差一个数量级；下发后区间汇总展示行
        # 与 CLI daily-summary 直接取原值，不由 avg_ms × total_keystrokes
        # 反推（avg_ms 已取整 1 位，反推会引入误差，与单日项 total_ms
        # 同款立场）。Phase 40-part1（见 ADR-227）起，区间榜单 totals
        # 与双区间对比 totals_delta 跟随本汇总下发 total_ms。
        "total_ms": round(total_ms, 1),
    }


def build_daily_range_ranking(
    rows: list[DailyCharStat],
    start_day: str,
    end_day: str,
    top_n: int = DEFAULT_TOP_N,
    min_count: int = DEFAULT_MIN_COUNT,
) -> dict:
    """由日行集构建 [start_day, end_day] 闭区间的单字榜单（只读纯函数）。

    Phase 27-part1（见 ADR-198）：区间汇总（build_daily_range_summary）
    之上的“区间弱字复盘”——把某日榜单（build_daily_char_ranking）
    的样本从单日放宽到整个闭区间：同一字跨日先加法聚合（与日表
    合并语义一致：计数 / 错误数 / 总耗时相加），再按 Phase 8 /
    Phase 9-part3 同款三榜 + 分桶口径出榜。totals 与区间汇总同源
    （复用 build_daily_range_summary 的总量字段，Phase 40-part1 起
    含 total_ms：区间原值加总，1 位小数，见 ADR-227），榜单条目不含
    day / min_ms / max_ms（跨日聚合后单日极值无意义），只含
    ch / charCount / errorCharCount / errorRate / avgMs / totalMs
    （1 位小数，totalMs 自 Phase 43-part1 起下发）。
    区间外行不计入；无记录的区间不是错误：totals 全 0、三榜与
    分桶全空。参数校验与单日榜单一致，否则 ValueError。
    榜单条目字段：ch / charCount / errorCharCount / errorRate /
    avgMs / totalMs（Phase 43-part1，见 ADR-233：该字在区间内
    total_ms 原值加总，1 位小数，不由 avgMs × charCount 反推——
    avgMs 已取整 1 位，反推会引入误差，与 totals total_ms 同款
    立场；此前聚合时已算出该字 total_ms，却只在 totals 用它，
    条目公开时丢弃，导致同均速不同总投入的两字在榜单条目上
    同高、无法从条目本身读出单字总投入）。
    """
    start, end = check_day_range(start_day, end_day)
    top_n = _check_int("top_n", top_n, MAX_REPORT_ROWS)
    min_count = _check_int("min_count", min_count, MAX_STAT_COUNT + 1)

    cleaned = clean_daily_rows(rows)
    summary = build_daily_range_summary(cleaned, start, end)
    aggregated: dict[str, dict] = {}
    for row in cleaned:
        if not (start <= row.day <= end):
            continue
        entry = aggregated.setdefault(
            row.char, {"char_count": 0, "error_char_count": 0, "total_ms": 0.0}
        )
        entry["char_count"] += row.char_count
        entry["error_char_count"] += row.error_char_count
        entry["total_ms"] += row.total_ms

    qualified: list[dict] = []
    for char, agg in aggregated.items():
        if agg["char_count"] < min_count:
            continue
        count = agg["char_count"]
        errors = agg["error_char_count"]
        qualified.append(
            {
                "ch": char,
                "charCount": count,
                "errorCharCount": errors,
                "errorRate": round((errors / count * 100), 1) if count else 0.0,
                "avgMs": round((agg["total_ms"] / count), 1) if count else 0.0,
                # Phase 43-part1（见 ADR-233）：该字区间总耗时原值加总，
                # 1 位小数，不由 avgMs × charCount 反推（avgMs 已取整
                # 1 位，反推会引入误差，与 totals total_ms 同款立场）。
                "totalMs": round(agg["total_ms"], 1),
                "_rate": (errors / count * 100) if count else 0.0,
                "_avg": (agg["total_ms"] / count) if count else 0.0,
            }
        )

    weakest = sorted(qualified, key=lambda e: (-e["_rate"], -e["charCount"], e["ch"]))[
        :top_n
    ]
    slowest = sorted(qualified, key=lambda e: (-e["_avg"], -e["charCount"], e["ch"]))[
        :top_n
    ]
    most_practiced = sorted(qualified, key=lambda e: (-e["charCount"], e["ch"]))[:top_n]

    buckets = {"zero": 0, "low": 0, "medium": 0, "high": 0}
    for entry in qualified:
        rate = entry["_rate"]
        if rate == 0:
            buckets["zero"] += 1
        elif rate <= _BUCKET_LOW_MAX:
            buckets["low"] += 1
        elif rate <= _BUCKET_MEDIUM_MAX:
            buckets["medium"] += 1
        else:
            buckets["high"] += 1

    def _public(entries: list[dict]) -> list[dict]:
        return [
            {
                "ch": e["ch"],
                "charCount": e["charCount"],
                "errorCharCount": e["errorCharCount"],
                "errorRate": e["errorRate"],
                "avgMs": e["avgMs"],
                "totalMs": e["totalMs"],
            }
            for e in entries
        ]

    return {
        "start_day": start,
        "end_day": end,
        "days_in_range": summary["days_in_range"],
        "days_with_records": summary["days_with_records"],
        "days_without_records": summary["days_without_records"],
        "totals": {
            "distinct_chars": summary["distinct_chars"],
            "total_keystrokes": summary["total_keystrokes"],
            "total_errors": summary["total_errors"],
            "error_rate": summary["error_rate"],
            "avg_ms": summary["avg_ms"],
            # Phase 40-part1（见 ADR-227）：跟随区间汇总下发 total_ms，
            # 直取 summary 已取整 1 位的原值加总，不由 avg_ms 反推。
            "total_ms": summary["total_ms"],
        },
        "weakest_by_error_rate": _public(weakest),
        "slowest_by_avg_ms": _public(slowest),
        "most_practiced": _public(most_practiced),
        "error_rate_buckets": buckets,
    }


def _aggregate_range_chars(
    rows: list[DailyCharStat], start_day: str, end_day: str
) -> dict[str, dict]:
    """把 [start_day, end_day] 内日行按字加法聚合（与区间榜单同款语义）。

    返回 {字: {"char_count": int, "error_char_count": int, "total_ms": float}}。
    区间外行不计入；本函数只供 build_daily_range_comparison 使用，
    不改动 build_daily_range_ranking 的既有聚合代码。
    """
    aggregated: dict[str, dict] = {}
    for row in clean_daily_rows(rows):
        if not (start_day <= row.day <= end_day):
            continue
        entry = aggregated.setdefault(
            row.char, {"char_count": 0, "error_char_count": 0, "total_ms": 0.0}
        )
        entry["char_count"] += row.char_count
        entry["error_char_count"] += row.error_char_count
        entry["total_ms"] += row.total_ms
    return aggregated


def build_daily_range_comparison(
    rows: list[DailyCharStat],
    base_start_day: str,
    base_end_day: str,
    compare_start_day: str,
    compare_end_day: str,
    top_n: int = DEFAULT_TOP_N,
    min_count: int = DEFAULT_MIN_COUNT,
) -> dict:
    """对比两个闭区间的日明细（只读纯函数）。

    Phase 28-part1（见 ADR-201）：区间汇总（build_daily_range_summary）
    与区间榜单（build_daily_range_ranking）之上的“双区间对比”——回答
    “后一区间比前一区间练得更好还是更差”。两区间各自先出与
    build_daily_range_summary 同口径的汇总（base / compare），再出
    总量差（compare − base）与逐字错误率变化榜：

    - totals_delta：total_keystrokes / total_errors 为整数差；
      distinct_chars 为字数差；error_rate_pp 为未舍入错误率之差
      再保留 1 位小数（百分点）；avg_ms 为未舍入加权平均耗时之差
      再保留 1 位小数；total_ms 为未舍入区间总耗时之差再保留
      1 位小数（Phase 40-part1，见 ADR-227：与 avg_ms / error_rate_pp
      同款“未舍入差再取整”立场，不是两区间已取整 total_ms 之差，
      极端舍入下两者可差 0.1）。零击键的区间错误率 / 平均耗时按
      0.0 计，空区间 total_ms 差为 0.0。
    - most_improved：两区间均达标（聚合次数 >= min_count）的字中
      错误率下降最多者（delta < 0），按 delta 升序、对比区间次数
      降序、码点升序，截断 top_n；most_worsened 对称（delta > 0，
      按 delta 降序、对比区间次数降序、码点升序）。
    - 只在一区间出现的字没有可比错误率，不进两榜（其练习量仍
      反映在各自 totals 与 totals_delta 里）；两区间重叠是合法的
      （如“本月 vs 本周”子集对比），不设重叠拒绝。
    - 无记录的区间不是错误：汇总全 0、两榜全空、差值按 0 计。
    - 参数校验：两区间各须为合法闭区间，top_n / min_count 须为
      >= 1 的整数（布尔除外），否则 ValueError。

    榜单条目字段：ch / baseCount / baseErrorRate / baseAvgMs /
    baseTotalMs / compareCount / compareErrorRate / compareAvgMs /
    compareTotalMs /
    deltaErrorRate（百分点，1 位小数）/ deltaAvgMs（1 位小数）。
    baseTotalMs / compareTotalMs 自 Phase 44-part1 起下发（见
    ADR-235：该字在各区间内 total_ms 原值加总，1 位小数，不由
    avgMs × 次数反推）。
    """
    base_start, base_end = check_day_range(base_start_day, base_end_day)
    compare_start, compare_end = check_day_range(compare_start_day, compare_end_day)
    top_n = _check_int("top_n", top_n, MAX_REPORT_ROWS)
    min_count = _check_int("min_count", min_count, MAX_STAT_COUNT + 1)

    cleaned = clean_daily_rows(rows)
    base_summary = build_daily_range_summary(cleaned, base_start, base_end)
    compare_summary = build_daily_range_summary(cleaned, compare_start, compare_end)
    base_agg = _aggregate_range_chars(cleaned, base_start, base_end)
    compare_agg = _aggregate_range_chars(cleaned, compare_start, compare_end)

    def _rate(agg: dict) -> float:
        count = agg["char_count"]
        return (agg["error_char_count"] / count * 100) if count else 0.0

    def _avg(agg: dict) -> float:
        count = agg["char_count"]
        return (agg["total_ms"] / count) if count else 0.0

    base_keys = base_summary["total_keystrokes"]
    compare_keys = compare_summary["total_keystrokes"]
    base_errors = base_summary["total_errors"]
    compare_errors = compare_summary["total_errors"]
    base_rate = (base_errors / base_keys * 100) if base_keys else 0.0
    compare_rate = (compare_errors / compare_keys * 100) if compare_keys else 0.0
    base_total_ms = sum(entry["total_ms"] for entry in base_agg.values())
    compare_total_ms = sum(entry["total_ms"] for entry in compare_agg.values())
    base_avg = (base_total_ms / base_keys) if base_keys else 0.0
    compare_avg = (compare_total_ms / compare_keys) if compare_keys else 0.0

    deltas: list[dict] = []
    for char in sorted(set(base_agg) & set(compare_agg)):
        base_entry = base_agg[char]
        compare_entry = compare_agg[char]
        if (
            base_entry["char_count"] < min_count
            or compare_entry["char_count"] < min_count
        ):
            continue
        base_r = _rate(base_entry)
        compare_r = _rate(compare_entry)
        base_a = _avg(base_entry)
        compare_a = _avg(compare_entry)
        deltas.append(
            {
                "ch": char,
                "baseCount": base_entry["char_count"],
                "baseErrorRate": round(base_r, 1),
                "baseAvgMs": round(base_a, 1),
                # Phase 44-part1（见 ADR-235）：两端总耗时为各区间
                # total_ms 原值加总 1 位小数，不由 avgMs 反推。
                "baseTotalMs": round(base_entry["total_ms"], 1),
                "compareCount": compare_entry["char_count"],
                "compareErrorRate": round(compare_r, 1),
                "compareAvgMs": round(compare_a, 1),
                "compareTotalMs": round(compare_entry["total_ms"], 1),
                "deltaErrorRate": round(compare_r - base_r, 1),
                "deltaAvgMs": round(compare_a - base_a, 1),
                "_delta_rate": compare_r - base_r,
            }
        )

    most_improved = sorted(
        (d for d in deltas if d["_delta_rate"] < 0),
        key=lambda d: (d["_delta_rate"], -d["compareCount"], d["ch"]),
    )[:top_n]
    most_worsened = sorted(
        (d for d in deltas if d["_delta_rate"] > 0),
        key=lambda d: (-d["_delta_rate"], -d["compareCount"], d["ch"]),
    )[:top_n]

    def _public(entries: list[dict]) -> list[dict]:
        return [
            {
                "ch": e["ch"],
                "baseCount": e["baseCount"],
                "baseErrorRate": e["baseErrorRate"],
                "baseAvgMs": e["baseAvgMs"],
                "baseTotalMs": e["baseTotalMs"],
                "compareCount": e["compareCount"],
                "compareErrorRate": e["compareErrorRate"],
                "compareAvgMs": e["compareAvgMs"],
                "compareTotalMs": e["compareTotalMs"],
                "deltaErrorRate": e["deltaErrorRate"],
                "deltaAvgMs": e["deltaAvgMs"],
            }
            for e in entries
        ]

    return {
        "base": base_summary,
        "compare": compare_summary,
        "totals_delta": {
            "distinct_chars": compare_summary["distinct_chars"]
            - base_summary["distinct_chars"],
            "total_keystrokes": compare_keys - base_keys,
            "total_errors": compare_errors - base_errors,
            "error_rate_pp": round(compare_rate - base_rate, 1),
            "avg_ms": round(compare_avg - base_avg, 1),
            # Phase 40-part1（见 ADR-227）：总耗时差 = 未舍入原值之差
            # 再取整 1 位，可为负（对比区间总投入少于基准时）。
            "total_ms": round(compare_total_ms - base_total_ms, 1),
        },
        "most_improved": _public(most_improved),
        "most_worsened": _public(most_worsened),
    }


def _check_char(value: object) -> str:
    """校验单字参数：须为恰好一个字符的字符串，否则 ValueError。"""
    if not isinstance(value, str) or len(value) != 1 or is_lone_surrogate(value):
        raise ValueError("char must be exactly one character")
    return value


def build_daily_char_history(
    rows: list[DailyCharStat], char: str, start_day: str, end_day: str
) -> dict:
    """由日行集构建 [start_day, end_day] 闭区间内某字的逐日轨迹（只读纯函数）。

    Phase 29-part1（见 ADR-204）：区间榜单（build_daily_range_ranking）
    回答“区间内谁最弱”，本函数回答“某弱字每天怎么变”——供弱字
    复盘与后续折线图消费。同一 (day, char) 的多行先加法聚合
    （与日表合并语义一致：计数 / 错误数 / 总耗时相加，min 按
    “忽略 0 取最小”合并，max 取最大），再按自然日历逐日展开：

    - series 覆盖区间内每一天（含无记录的天），按 day 升序；无记
      录的天以 charCount / errorCharCount / total 均为 0、errorRate /
      avgMs / minMs / maxMs / totalMs 均为 0.0、hasRecord 为 False 占位——
      连续横轴不断档，无记录与“练了但全对 / 全错”可区分；
    - 有记录的天 errorRate / avgMs / minMs / maxMs / totalMs 保留 1 位小数，
      口径与 DailyCharStat.to_dict 一致（零击键时为 0.0）；totalMs 是
      当日 total_ms 的原值加总（不是 avgMs × charCount 反推，反推会
      因 avgMs 已取整 1 位而引入误差），与平均耗时是两个量；
    - totals 为该字在区间内的聚合（与区间榜单跨日加法同款），
      不受任何 min_count 门槛影响；days_in_range 按自然日历算；
      totals 另含 total_ms（区间总耗时，1 位小数，与各日 totalMs
      加总一致）。
    - 区间外行与其他字的行一律不计入；无记录的区间不是错误：
      series 全为占位行、totals 全 0、first / last_record_day 为 None。
    - 参数校验：char 须为恰好一个字符，区间须为合法闭区间，
      否则 ValueError。

    榜单条目字段：day / charCount / errorCharCount / errorRate /
    avgMs / minMs / maxMs / totalMs / hasRecord。只读聚合，不读库、不写库、
    不改任何输入行、不记账、不记回执。
    """
    char = _check_char(char)
    start, end = check_day_range(start_day, end_day)
    span_days = (date.fromisoformat(end) - date.fromisoformat(start)).days + 1
    if span_days > MAX_DAILY_HISTORY_DAYS:
        raise ValueError(
            f"daily history range {span_days} days exceeds "
            f"{MAX_DAILY_HISTORY_DAYS} days (ADR-677)"
        )
    aggregated: dict[str, dict] = {}
    for row in clean_daily_rows(rows):
        if row.char != char or not (start <= row.day <= end):
            continue
        entry = aggregated.setdefault(
            row.day,
            {
                "char_count": 0,
                "error_char_count": 0,
                "total_ms": 0.0,
                "min_ms": 0.0,
                "max_ms": 0.0,
            },
        )
        entry["char_count"] += row.char_count
        entry["error_char_count"] += row.error_char_count
        entry["total_ms"] += row.total_ms
        if row.min_ms > 0 and (entry["min_ms"] == 0 or row.min_ms < entry["min_ms"]):
            entry["min_ms"] = row.min_ms
        entry["max_ms"] = max(entry["max_ms"], row.max_ms)

    series: list[dict] = []
    cursor = date.fromisoformat(start)
    last = date.fromisoformat(end)
    total_keystrokes = 0
    total_errors = 0
    total_ms = 0.0
    while cursor <= last:
        day = cursor.isoformat()
        entry = aggregated.get(day)
        if entry is None:
            series.append(
                {
                    "day": day,
                    "charCount": 0,
                    "errorCharCount": 0,
                    "errorRate": 0.0,
                    "avgMs": 0.0,
                    "minMs": 0.0,
                    "maxMs": 0.0,
                    "totalMs": 0.0,
                    "hasRecord": False,
                }
            )
        else:
            count = entry["char_count"]
            errors = entry["error_char_count"]
            total_keystrokes += count
            total_errors += errors
            total_ms += entry["total_ms"]
            series.append(
                {
                    "day": day,
                    "charCount": count,
                    "errorCharCount": errors,
                    "errorRate": round((errors / count * 100), 1) if count else 0.0,
                    "avgMs": round((entry["total_ms"] / count), 1) if count else 0.0,
                    "minMs": round(entry["min_ms"], 1),
                    "maxMs": round(entry["max_ms"], 1),
                    "totalMs": round(entry["total_ms"], 1),
                    "hasRecord": True,
                }
            )
        cursor += timedelta(days=1)

    days_with_records = len(aggregated)
    days_in_range = (last - date.fromisoformat(start)).days + 1
    recorded_days = sorted(aggregated)
    return {
        "char": char,
        "start_day": start,
        "end_day": end,
        "days_in_range": days_in_range,
        "days_with_records": days_with_records,
        "days_without_records": days_in_range - days_with_records,
        "first_record_day": recorded_days[0] if recorded_days else None,
        "last_record_day": recorded_days[-1] if recorded_days else None,
        "totals": {
            "total_keystrokes": total_keystrokes,
            "total_errors": total_errors,
            "error_rate": round((total_errors / total_keystrokes * 100), 1)
            if total_keystrokes
            else 0.0,
            "avg_ms": round((total_ms / total_keystrokes), 1)
            if total_keystrokes
            else 0.0,
            "total_ms": round(total_ms, 1),
        },
        "series": series,
    }
