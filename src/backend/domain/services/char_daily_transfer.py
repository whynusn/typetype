"""按日明细离线传输载体（纯逻辑，无 Qt、无 IO）。

Phase 11-part1（见 ADR-162）：把 Phase 9 的日粒度记录做成可跨设备
搬运的明细载体，补上 ADR-131 留下的“真正的求和”缺口的第一步——
按日明细的求和式合并。背景缺口：既有 CLI daily / daily-ranking
只导出聚合结果（每日总量、某日榜单），丢了单字明细，另一台设备
拿到聚合文件后无法还原单字榜单；既有累计快照是 max 合并、幂等，
但它不含日表，日粒度数据此前根本没有离线载体。

格式（kind="daily-detail"，schema_version=1）：
    {
        "kind": "daily-detail",
        "schema_version": 1,
        "exported_at": "2026-11-02 01:00:00",
        "start_day": "2026-10-01",
        "end_day": "2026-10-31",
        "entries": [
            {"day": "2026-10-01", "ch": "的", "charCount": 120,
             "errorCharCount": 9, "totalMs": 54321.0, "minMs": 210.0,
             "maxMs": 980.0},
            ...
        ],
    }

设计取舍（ADR-162 有完整论证）：
- 序列化用原始日行字段（totalMs 等），不用 DailyCharStat.to_dict()：
  后者各数值均为取整 1 位的展示值（Phase 45-part1 起含 totalMs，
  但仍为取整值），用它往返会失真，无法再精确求和——
  与 ADR-131 快照不用 to_dict() 同款理由。
- 合并用 DailyCharStat.add() 的加法语义（计数与 total_ms 相加、
  min 忽略 0 取最小、max 取最大），与日表 add_daily_batch 的 SQL
  语义逐字一致；与累计快照的 max 语义不同，调用方不得混用。
- 加法天然不幂等：同一文件导两次会 double-count。本模块用文件
  指纹 + 仓库回执表堵住最常见的重复导入——指纹只由条目集算出
  （与起止区间、导出时间无关：同一批数据换区间重导出仍是同一
  份传输），仓库在与写库同一事务内记下指纹，重复文件整包拒绝
  写入、报告 already_imported。回执只防“同一文件重复导入”，
  不拦“同一设备两次导出区间重叠的不同文件”：后者是不同传输，
  指纹不同；Phase 23-part1（见 ADR-188）起回执同事务记下实际
  行区间、预览对重叠天作非阻塞预警，但回执不记设备来源、无法
  区分“另一台设备的正常数据”与“同一设备的重复导出”，故预警
  不拦截导入，这仍不是多设备水位同步，调用方导出时仍应选不
  重叠的区间，ADR-162 的边界说明至此被 ADR-188 部分收窄而非
  废除。
- 导入先整包校验、再写盘：任一条目非法即整包拒绝，不做部分
  合并；未知顶层 / 条目键一律忽略（前向兼容，见 ADR-131），但
  缺失必填键、类型错误、负数、错误数超总数、重复 (day, ch)、
  条目落在声明区间外一律拒绝。
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime

from ...models.entity.char_daily_stat import DailyCharStat
from ...models.entity.char_stat import (
    MAX_STAT_COUNT,
    MAX_STAT_MS,
    is_lone_surrogate,
)
from ...utils.safe_numbers import is_finite_number
from .char_daily_report import check_day, check_day_range, clean_daily_rows

DAILY_DETAIL_KIND = "daily-detail"
DAILY_DETAIL_SCHEMA_VERSION = 1
MAX_DAILY_DETAIL_ENTRIES = 100_000

_ENTRY_KEYS = (
    "day",
    "ch",
    "charCount",
    "errorCharCount",
    "totalMs",
    "minMs",
    "maxMs",
)


def _is_int(value: object) -> bool:
    # bool 是 int 的子类，必须先排除，否则 True 会被当成 1。
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value: object) -> bool:
    # ADR-660：超大 int 的 float() 溢出不再抛 OverflowError。
    return is_finite_number(value)


def _bounded_repr(value: object) -> str:
    """异常文案有界回显（ADR-721）：毒化值十万字不进错误消息。"""
    try:
        return repr(value)[:64]
    except Exception:
        return "<unrepresentable>"


def check_exported_at(value: object) -> str:
    """校验载体 exported_at（ADR-721）：None/空串回当前时间（既有
    口径），其余须为 ≤64 字、无孤立代理的 str，否则 ValueError——
    此前 int/十万字原样进载体，产出自家 from_dict 都不认的形状
    （from_dict 不读 exported_at，毒化在下游落盘/展示时才爆）。"""
    if value is None or value == "":
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if (
        not isinstance(value, str)
        or len(value) > 64
        or any(is_lone_surrogate(c) for c in value)
    ):
        raise ValueError(f"invalid exported_at: {_bounded_repr(value)}")
    return value


def daily_detail_to_dict(
    rows: list[DailyCharStat],
    start_day: str,
    end_day: str,
    exported_at: str | None = None,
) -> dict:
    """把一组日行序列化为按日明细载体 dict（按 (day, ch) 排序，输出确定）。

    只含调用方传入的行：导出方负责按区间取行，本函数不按区间过滤、
    不读库；区间非法（格式错或 start > end）时 ValueError，不产出
    含义不明的载体。空区间产出 entries 为空的合法载体（与空日非
    错误的 Phase 9 口径一致：无记录不是错误）。
    """
    start_day, end_day = check_day_range(start_day, end_day)
    # ADR-721：strict 清洗——毒化/重复/超限行整包拒绝，不产出
    # 自家 from_dict 会拒的载体（此前 charCount="5"、重复
    # (day, ch)、区间外行、超 MAX 条目都原样进载体）。
    cleaned = clean_daily_rows(rows, strict=True, limit=MAX_DAILY_DETAIL_ENTRIES)
    seen: set[tuple[str, str]] = set()
    for row in cleaned:
        if not start_day <= row.day <= end_day:
            raise ValueError(f"row day {row.day!r} is outside [{start_day}, {end_day}]")
        key = (row.day, row.char)
        if key in seen:
            raise ValueError(f"duplicate (day, ch) {key!r}")
        seen.add(key)
    entries = [
        {
            "day": row.day,
            "ch": row.char,
            "charCount": row.char_count,
            "errorCharCount": row.error_char_count,
            "totalMs": row.total_ms,
            "minMs": row.min_ms,
            "maxMs": row.max_ms,
        }
        for row in cleaned
    ]
    entries.sort(key=lambda entry: (entry["day"], entry["ch"]))
    return {
        "kind": DAILY_DETAIL_KIND,
        "schema_version": DAILY_DETAIL_SCHEMA_VERSION,
        "exported_at": check_exported_at(exported_at),
        "start_day": start_day,
        "end_day": end_day,
        "entries": entries,
    }


def daily_detail_from_dict(payload: object) -> list[DailyCharStat]:
    """严格校验并解析按日明细载体，非法即 raises ValueError（不返回半包）。

    校验项：顶层为 dict、kind 恰为 "daily-detail"、schema_version
    恰为 1、start_day / end_day 齐全合法且 start <= end、entries 为
    list 且不超上限、每条目必填键齐全且类型 / 范围合法、(day, ch)
    不重复、errorCharCount 不超 charCount、毫秒数有限非负、
    min / max 均 > 0 时 min 不超 max、条目 day 落在声明区间内。
    """
    if not isinstance(payload, dict):
        raise ValueError("daily detail must be a JSON object")
    if payload.get("kind") != DAILY_DETAIL_KIND:
        raise ValueError(
            "unsupported daily detail kind: "
            f"{_bounded_repr(payload.get('kind'))} "
            f"(expected {DAILY_DETAIL_KIND!r})"
        )
    # ADR-721：schema_version 只认真 int 1——True/1.0 此前靠 == 冒充。
    schema_version = payload.get("schema_version")
    if (
        isinstance(schema_version, bool)
        or not isinstance(schema_version, int)
        or schema_version != DAILY_DETAIL_SCHEMA_VERSION
    ):
        raise ValueError(
            "unsupported daily detail schema_version: "
            f"{_bounded_repr(schema_version)} "
            f"(expected {DAILY_DETAIL_SCHEMA_VERSION})"
        )
    try:
        start_day, end_day = check_day_range(
            payload.get("start_day"),
            payload.get("end_day"),  # type: ignore[arg-type]
        )
    except ValueError as exc:
        raise ValueError(f"daily detail has invalid day range: {exc}") from None
    # ADR-721：exported_at 是已知键，出现时须合法（未知键仍忽略
    # 前向兼容）；此前 dict/十万字原样放行，下游落盘才爆。
    if "exported_at" in payload:
        check_exported_at(payload.get("exported_at"))
    entries = payload.get("entries")
    if not isinstance(entries, list):
        raise ValueError("daily detail entries must be a list")
    if len(entries) > MAX_DAILY_DETAIL_ENTRIES:
        raise ValueError(
            f"daily detail has {len(entries)} entries, "
            f"exceeding the limit {MAX_DAILY_DETAIL_ENTRIES}"
        )

    stats: list[DailyCharStat] = []
    seen: set[tuple[str, str]] = set()
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise ValueError(f"entry {index} must be an object")
        for key in _ENTRY_KEYS:
            if key not in entry:
                raise ValueError(f"entry {index} is missing key {key!r}")
        day = entry["day"]
        try:
            day = check_day(day)
        except ValueError:
            raise ValueError(
                f"entry {index} has invalid day: {_bounded_repr(day)}"
            ) from None
        if not start_day <= day <= end_day:
            raise ValueError(
                f"entry {index} day {day!r} is outside [{start_day}, {end_day}]"
            )
        ch = entry["ch"]
        if not isinstance(ch, str) or len(ch) != 1 or is_lone_surrogate(ch):
            raise ValueError(f"entry {index} has invalid ch: {_bounded_repr(ch)}")
        if (day, ch) in seen:
            raise ValueError(f"entry {index} duplicates (day, ch) {(day, ch)!r}")
        seen.add((day, ch))
        char_count = entry["charCount"]
        error_count = entry["errorCharCount"]
        # ADR-680：计数超值域上限整包拒绝，不等落库溢出转 REAL。
        if not _is_int(char_count) or not 0 <= char_count <= MAX_STAT_COUNT:
            raise ValueError(
                f"entry {index} has invalid charCount: {_bounded_repr(char_count)}"
            )
        if not _is_int(error_count) or not 0 <= error_count <= MAX_STAT_COUNT:
            raise ValueError(
                f"entry {index} has invalid errorCharCount: {_bounded_repr(error_count)}"
            )
        if error_count > char_count:
            raise ValueError(
                f"entry {index} errorCharCount {error_count} exceeds "
                f"charCount {char_count}"
            )
        ms_values: dict[str, float] = {}
        for key in ("totalMs", "minMs", "maxMs"):
            value = entry[key]
            if not _is_number(value):
                raise ValueError(
                    f"entry {index} has invalid {key}: {_bounded_repr(value)}"
                )
            if float(value) < 0:
                raise ValueError(
                    f"entry {index} has negative {key}: {_bounded_repr(value)}"
                )
            if float(value) > MAX_STAT_MS:
                raise ValueError(
                    f"entry {index} {key} {_bounded_repr(value)} exceeds limit {MAX_STAT_MS}"
                )
            ms_values[key] = float(value)
        if (
            ms_values["minMs"] > 0
            and ms_values["maxMs"] > 0
            and ms_values["minMs"] > ms_values["maxMs"]
        ):
            raise ValueError(
                f"entry {index} minMs {ms_values['minMs']} exceeds "
                f"maxMs {ms_values['maxMs']}"
            )
        stats.append(
            DailyCharStat(
                day=day,
                char=ch,
                char_count=char_count,
                error_char_count=error_count,
                total_ms=ms_values["totalMs"],
                min_ms=ms_values["minMs"],
                max_ms=ms_values["maxMs"],
            )
        )
    stats.sort(key=lambda stat: (stat.day, stat.char))
    return stats


def daily_detail_fingerprint(rows: list[DailyCharStat]) -> str:
    """由条目集算出传输指纹（sha256，条目顺序无关）。

    只含条目本身的七个字段，不含 kind / 区间 / 导出时间：同一批
    数据换区间或换时间重导出，指纹不变，重复导入仍可被回执挡住；
    任一计数字段变化，指纹即变，视为一次新的传输。
    """
    # ADR-721：strict 清洗——毒化行不进指纹（NaN 此前算出指纹、
    # 孤立代理 char 在 encode 裸崩 UnicodeEncodeError）；重复
    # (day, ch) 整包拒绝，与载体口径一致，防指纹与条目集分叉。
    cleaned = clean_daily_rows(rows, strict=True, limit=MAX_DAILY_DETAIL_ENTRIES)
    seen: set[tuple[str, str]] = set()
    for row in cleaned:
        key = (row.day, row.char)
        if key in seen:
            raise ValueError(f"duplicate (day, ch) {key!r}")
        seen.add(key)
    canonical = [
        [
            row.day,
            row.char,
            row.char_count,
            row.error_char_count,
            row.total_ms,
            row.min_ms,
            row.max_ms,
        ]
        for row in sorted(cleaned, key=lambda r: (r.day, r.char))
    ]
    text = json.dumps(canonical, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def receipt_overlap_days(
    incoming_days: list[str],
    receipt_intervals: list[tuple[str, str]],
) -> tuple[list[str], int]:
    """算 incoming 天与既往导入回执区间的重叠（Phase 23-part1，见 ADR-188）。

    纯函数：incoming_days 为待导入文件实际含有的天（已去重与否均可），
    receipt_intervals 为既往回执的 (start_day, end_day)。返回（重叠
    天排序列表，重叠到的回执条数）。区间为空串的旧行视为“未知”、
    直接跳过——不把未知算成重叠，也不谎称无重叠。

    语义边界：这只是非阻塞预警，不是 double-count 证明——重叠天可能
    是另一台设备的正常数据（加法合并本就是期望行为），也可能是同
    一设备两次导出区间重叠的不同文件（会 double-count）；回执不记
    设备来源，无法区分两者，故预览只提示、导入仍由用户确认。
    """

    # ADR-721：预警面清洗——incoming 只认合法 day（str 容器不再
    # 逐字拆、unhashable 元素不再裸崩）；回执区间只认合法闭区间，
    # 空串/毒化/倒置区间按“未知”跳过（与旧行空串同口径），
    # 不把未知算成重叠、也不裸崩整场预览。
    def _valid_days(values: object) -> set[str]:
        if values is None or isinstance(values, (str, bytes, dict)):
            return set()
        try:
            iterator = iter(values)  # type: ignore[arg-type]
        except TypeError:
            return set()
        days: set[str] = set()
        for index, value in enumerate(iterator):
            if index >= 1_000_000:
                raise ValueError("incoming_days exceed the limit 1000000")
            try:
                days.add(check_day(value))
            except Exception:
                continue
        return days

    incoming = _valid_days(incoming_days)
    if not incoming:
        return [], 0
    intervals: list[tuple[str, str]] = []
    if receipt_intervals is not None and not isinstance(
        receipt_intervals, (str, bytes, dict)
    ):
        try:
            raw_intervals = iter(receipt_intervals)  # type: ignore[arg-type]
        except TypeError:
            raw_intervals = iter(())
        for index, interval in enumerate(raw_intervals):
            if index >= 1_000_000:
                raise ValueError("receipt_intervals exceed the limit 1000000")
            if not isinstance(interval, (list, tuple)) or len(interval) != 2:
                continue
            try:
                intervals.append(check_day_range(interval[0], interval[1]))
            except Exception:
                continue
    overlap: set[str] = set()
    overlapping_receipts = 0
    for start_day, end_day in intervals:
        covered = {day for day in incoming if start_day <= day <= end_day}
        if covered:
            overlap |= covered
            overlapping_receipts += 1
    return sorted(overlap), overlapping_receipts


def merge_daily_rows(
    existing: list[DailyCharStat],
    incoming: list[DailyCharStat],
) -> tuple[list[DailyCharStat], dict[str, int]]:
    """把 incoming 按加法语义合并进 existing 的快照，返回（受影响行，报告）。

    只返回新增或参与合并的行（调用方写库时不碰无关行）；不改动任何
    入参对象：existing 逐项复制后再 add，incoming 只读。报告：
    imported=本次处理行数、new=新增 (day, ch) 数、merged=已存在行数、
    changed=合并后字段确实变化的行数（零计数行合并后不变，不计入）。
    本函数只算不写库：真正的写库走仓库的加法合并（SQL 或 add()），
    预览与真实导入共用同一加法语义，故预览报告与真实导入一致。
    """
    # ADR-721：strict 清洗两边——毒化行不进合并（此前 existing
    # char_count="5" 被实体重构静默改 0 后参与合并、incoming
    # generator 在 len() 裸崩）；重复键整包拒绝（此前 existing
    # 重复 last-wins 静默丢行、incoming 重复加法 double-count）。
    existing = clean_daily_rows(existing, strict=True)
    incoming = clean_daily_rows(incoming, strict=True)
    for label, side in (("existing", existing), ("incoming", incoming)):
        seen_keys: set[tuple[str, str]] = set()
        for stat in side:
            key = (stat.day, stat.char)
            if key in seen_keys:
                raise ValueError(f"duplicate (day, ch) in {label}: {key!r}")
            seen_keys.add(key)
    by_key: dict[tuple[str, str], DailyCharStat] = {}
    for stat in existing:
        by_key[(stat.day, stat.char)] = DailyCharStat(
            day=stat.day,
            char=stat.char,
            char_count=stat.char_count,
            error_char_count=stat.error_char_count,
            total_ms=stat.total_ms,
            min_ms=stat.min_ms,
            max_ms=stat.max_ms,
        )
    affected: dict[tuple[str, str], DailyCharStat] = {}
    new = 0
    merged = 0
    changed = 0
    for stat in incoming:
        key = (stat.day, stat.char)
        current = by_key.get(key)
        if current is None:
            copy = DailyCharStat(
                day=stat.day,
                char=stat.char,
                char_count=stat.char_count,
                error_char_count=stat.error_char_count,
                total_ms=stat.total_ms,
                min_ms=stat.min_ms,
                max_ms=stat.max_ms,
            )
            by_key[key] = copy
            affected[key] = copy
            new += 1
            continue
        before = (
            current.char_count,
            current.error_char_count,
            current.total_ms,
            current.min_ms,
            current.max_ms,
        )
        current.add(stat)
        affected[key] = current
        merged += 1
        after = (
            current.char_count,
            current.error_char_count,
            current.total_ms,
            current.min_ms,
            current.max_ms,
        )
        if after != before:
            changed += 1
    ordered = [affected[key] for key in sorted(affected)]
    report = {
        "imported": len(incoming),
        "new": new,
        "merged": merged,
        "changed": changed,
    }
    return ordered, report
