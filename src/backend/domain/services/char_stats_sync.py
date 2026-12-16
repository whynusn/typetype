"""字符统计离线快照同步：导出 / 校验 / 合并（纯逻辑，无 Qt、无 IO）。

Phase 6-part1（见 ADR-131）：把“远端同步字符统计”先落为不依赖任何
服务器的离线载体——一台设备导出快照 JSON 文件，另一台设备导入合并。
传输通道（文件拷贝、网盘、U盘等）由用户自选，本模块只管载体格式
与合并语义，不碰网络、不碰配置、不碰 QML。

格式（schema_version=1）：
    {
        "schema_version": 1,
        "exported_at": "2026-11-01 02:44:00",
        "entries": [
            {"ch": "的", "charCount": 120, "errorCharCount": 9,
             "totalMs": 54321.0, "minMs": 210.0, "maxMs": 980.0,
             "lastSeen": "2026-10-31 20:00:00"},
            ...
        ],
    }

设计取舍（ADR-131 有完整论证）：
- 序列化用原始累计字段（totalMs），不用 CharStat.to_dict()：后者
  各数值均为取整 1 位的展示值（Phase 45-part1 起含 totalMs，但
  仍为取整值），用它往返会失真，无法再精确合并。
- 导入先整包校验、再写盘：任一条目非法即整包拒绝，不做部分合并，
  避免“导一半、数一半”的脏状态。
- 合并复用 CharStat.merge() 的 max 语义：同字取两边累计值的极值。
  因此重复导入同一文件是幂等的（changed=0），绝不会重复计数；
  代价是跨设备合计是下限而非求和——真正的求和需要带设备维度的
  增量同步（is_dirty / last_synced_at 目前只写不读），留待后续立项，
  本轮不谎称“已求和”。
- 未知顶层 / 条目键一律忽略（前向兼容：旧客户端读新快照不炸），
  但缺失必填键、类型错误、负数、错误数超总数、重复单字一律拒绝。

Phase 6-part2（见 ADR-132）：增量快照。`snapshot_to_dict` 新增
`kind` 参数（"full" 全量 / "delta" 增量），快照 dict 带 "kind" 键；
`snapshot_from_dict` 校验 kind（缺失视为 "full"，非法值整包拒绝）。
kind 只说明导出范围，不改变合并语义：导入对 full / delta 一视同仁
（max 合并），故 part1 旧客户端读增量快照仍能正确收敛，只是无法
得知它是局部包。增量范围与水位推进不在本模块：调用方（Service /
CLI）用仓库的 is_dirty 选行、用 mark_synced 推进水位。
"""

from __future__ import annotations

from dataclasses import asdict, replace
from typing import Iterable

from ...models.entity.char_stat import (
    MAX_STAT_COUNT,
    MAX_STAT_MS,
    CharStat,
    is_lone_surrogate,
)
from ...utils.safe_numbers import is_finite_number
from .char_daily_transfer import _bounded_repr, check_exported_at
from .char_stats_report import clean_char_rows

SNAPSHOT_SCHEMA_VERSION = 1
MAX_SNAPSHOT_ENTRIES = 100_000
SNAPSHOT_KINDS = ("full", "delta")

_ENTRY_KEYS = (
    "ch",
    "charCount",
    "errorCharCount",
    "totalMs",
    "minMs",
    "maxMs",
    "lastSeen",
)


def _is_int(value: object) -> bool:
    # bool 是 int 的子类，必须先排除，否则 True 会被当成 1。
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value: object) -> bool:
    # ADR-660：超大 int 的 float() 溢出不再抛 OverflowError。
    return is_finite_number(value)


def snapshot_to_dict(
    stats: Iterable[CharStat],
    exported_at: str | None = None,
    kind: str = "full",
) -> dict:
    """把一组 CharStat 序列化为快照 dict（按码点排序，输出确定）。

    kind="full" 为全量快照，kind="delta" 为增量快照（仅含调用方
    选出的脏行，见 ADR-132）；非法 kind 直接 ValueError，不产出
    含义不明的快照。
    """
    if kind not in SNAPSHOT_KINDS:
        raise ValueError(
            f"invalid snapshot kind: {_bounded_repr(kind)} "
            f"(expected one of {SNAPSHOT_KINDS})"
        )
    # ADR-721：strict 清洗——毒化/重复/超限行整包拒绝，不产出
    # 自家 snapshot_from_dict 会拒的快照（此前 charCount="5"、
    # 十万字 lastSeen、重复单字、超 MAX 条目都原样进快照）。
    cleaned = clean_char_rows(stats, strict=True, limit=MAX_SNAPSHOT_ENTRIES)
    seen: set[str] = set()
    for stat in cleaned:
        if stat.char in seen:
            raise ValueError(f"duplicate char {stat.char!r}")
        seen.add(stat.char)
    entries = [
        {
            "ch": stat.char,
            "charCount": stat.char_count,
            "errorCharCount": stat.error_char_count,
            "totalMs": stat.total_ms,
            "minMs": stat.min_ms,
            "maxMs": stat.max_ms,
            "lastSeen": stat.last_seen,
        }
        for stat in cleaned
    ]
    entries.sort(key=lambda entry: entry["ch"])
    return {
        "schema_version": SNAPSHOT_SCHEMA_VERSION,
        "kind": kind,
        "exported_at": check_exported_at(exported_at),
        "entries": entries,
    }


def snapshot_from_dict(payload: object) -> list[CharStat]:
    """严格校验并解析快照 dict，非法即 raises ValueError（不返回半包）。

    校验项：顶层为 dict、schema_version 恰为 1、entries 为 list 且
    不超上限、每条目必填键齐全且类型 / 范围合法、单字不重复、
    errorCharCount 不超 charCount、毫秒数有限非负、lastSeen 为 str。
    """
    if not isinstance(payload, dict):
        raise ValueError("snapshot must be a JSON object")
    # ADR-721：schema_version 只认真 int 1——True/1.0 此前靠 == 冒充。
    schema_version = payload.get("schema_version")
    if (
        isinstance(schema_version, bool)
        or not isinstance(schema_version, int)
        or schema_version != SNAPSHOT_SCHEMA_VERSION
    ):
        raise ValueError(
            "unsupported snapshot schema_version: "
            f"{_bounded_repr(schema_version)} "
            f"(expected {SNAPSHOT_SCHEMA_VERSION})"
        )
    kind = payload.get("kind", "full")
    if kind not in SNAPSHOT_KINDS:
        raise ValueError(
            f"unsupported snapshot kind: {_bounded_repr(kind)} "
            f"(expected one of {SNAPSHOT_KINDS})"
        )
    # ADR-721：exported_at 是已知键，出现时须合法（未知键仍忽略
    # 前向兼容）；此前 dict/十万字原样放行，下游落盘才爆。
    if "exported_at" in payload:
        check_exported_at(payload.get("exported_at"))
    entries = payload.get("entries")
    if not isinstance(entries, list):
        raise ValueError("snapshot entries must be a list")
    if len(entries) > MAX_SNAPSHOT_ENTRIES:
        raise ValueError(
            f"snapshot has {len(entries)} entries, "
            f"exceeding the limit {MAX_SNAPSHOT_ENTRIES}"
        )

    stats: list[CharStat] = []
    seen: set[str] = set()
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise ValueError(f"entry {index} must be an object")
        for key in _ENTRY_KEYS:
            if key not in entry:
                raise ValueError(f"entry {index} is missing key {key!r}")
        ch = entry["ch"]
        if not isinstance(ch, str) or len(ch) != 1 or is_lone_surrogate(ch):
            raise ValueError(f"entry {index} has invalid ch: {_bounded_repr(ch)}")
        if ch in seen:
            raise ValueError(f"entry {index} duplicates char {ch!r}")
        seen.add(ch)
        char_count = entry["charCount"]
        error_count = entry["errorCharCount"]
        # ADR-680：计数超值域上限整包拒绝，不等落库 OverflowError。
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
        # ADR-680：与日明细同口径补 min≤max 一致性（旧快照校验
        # 缺这一条，min>max 的毒化行可经快照进库）。
        if (
            ms_values["minMs"] > 0
            and ms_values["maxMs"] > 0
            and ms_values["minMs"] > ms_values["maxMs"]
        ):
            raise ValueError(
                f"entry {index} minMs {ms_values['minMs']} exceeds "
                f"maxMs {ms_values['maxMs']}"
            )
        last_seen = entry["lastSeen"]
        if (
            not isinstance(last_seen, str)
            or len(last_seen) > 64
            or any(is_lone_surrogate(c) for c in last_seen)
        ):
            raise ValueError(
                f"entry {index} has invalid lastSeen: {_bounded_repr(last_seen)}"
            )
        stats.append(
            CharStat(
                char=ch,
                char_count=char_count,
                error_char_count=error_count,
                total_ms=ms_values["totalMs"],
                min_ms=ms_values["minMs"],
                max_ms=ms_values["maxMs"],
                last_seen=last_seen,
            )
        )
    return stats


def merge_stats(
    existing: list[CharStat],
    incoming: list[CharStat],
) -> tuple[list[CharStat], dict[str, int]]:
    """把 incoming 合并进 existing，返回（受影响条目，按码点排序，报告）。

    只返回新增或参与合并的条目（调用方 save_batch 时不碰无关行，
    避免把全库标脏）；未触及的 existing 条目不在返回中。
    不改动任何入参对象：existing 逐项复制后再 merge，incoming 只读。
    报告：imported=本次处理条数、new=新增字数、merged=已存在字数、
    changed=合并后字段确实变化的字数（重复导入同一快照时为 0，
    即导入幂等性的可断言指标）。
    """
    # ADR-721：strict 清洗两边——毒化行不进合并（此前 incoming
    # last_seen=123 在 merge 的 max(str, int) 裸崩、generator 在
    # len() 裸崩）；重复单字整包拒绝（此前 existing 重复
    # last-wins 静默丢行）。
    existing = clean_char_rows(existing, strict=True)
    incoming = clean_char_rows(incoming, strict=True)
    for label, side in (("existing", existing), ("incoming", incoming)):
        seen_chars: set[str] = set()
        for stat in side:
            if stat.char in seen_chars:
                raise ValueError(f"duplicate char in {label}: {stat.char!r}")
            seen_chars.add(stat.char)
    by_char: dict[str, CharStat] = {stat.char: replace(stat) for stat in existing}
    affected: dict[str, CharStat] = {}
    new = 0
    merged = 0
    changed = 0
    for stat in incoming:
        current = by_char.get(stat.char)
        if current is None:
            copy = replace(stat)
            by_char[stat.char] = copy
            affected[stat.char] = copy
            new += 1
            continue
        before = asdict(current)
        current.merge(stat)
        affected[stat.char] = current
        merged += 1
        if asdict(current) != before:
            changed += 1
    ordered = [affected[char] for char in sorted(affected)]
    report = {
        "imported": len(incoming),
        "new": new,
        "merged": merged,
        "changed": changed,
    }
    return ordered, report
