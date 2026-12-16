"""按日明细导出区间账本（纯逻辑，无 Qt、无 IO）。

Phase 12-part1（见 ADR-165）：补上 ADR-162 / ADR-164 如实留下的
缺口——回执只防“同一文件重复导入”，不防“同一设备两次导出
区间重叠的不同文件”（指纹不同，导入侧会 double-count）。
本模块给导出侧一个本机账本：每次守卫导出成功后记下
（指纹，声明区间，行数，导出时间），下次导出先查账本，
区间与已记区间重叠时默认拒绝，调用方须显式放行。

明确不是什么（ADR-164 的边界原话继续有效）：
- 不是多设备水位同步：账本只存在导出方的本地库里，不随
  载体传到导入方，导入方无法据此判断“这批数据是否已被
  别人导过”；真正的设备维度增量口径仍属后续立项。
- 不是导入回执的替代：同一文件重复导入仍由回执挡，账本
  只挡“不同文件、区间重叠”这一回执看不见的情况。
- 不是导出禁令：重叠导出在数据追加后是合法需求（例如
  补导含新增击键的同一区间），故拒绝只是默认，调用方
  用 allow_overlap=True 显式放行时仍可导出，且放行记录
  不重复记账（同一指纹只保留首次记录）。

记账规则（与回执、快照水位都不混用）：
- 只记非空导出：空区间产出的空载体不含任何传输，记下它
  只会挡住日后该区间真正有数据时的导出，故空导出永不记账。
- 同一指纹只保留首次记录：同一批数据换声明区间重导出
  （指纹与区间无关，见 char_daily_transfer）是同一份传输，
  账本不为它新增一行；首次记录的区间即为准。
- 区间比较用闭区间重叠：[a, b] 与 [c, d] 重叠当且仅当
  a <= d 且 c <= b；相邻不重叠（b 的次日 = c 时不算重叠）。
- 账本行是纯数据载体：本模块只算重叠、不读写库；持久化
  走仓库的 daily_export_ledger 表（见
  SqliteCharStatsRepository），Service 与 CLI 共用同一纯函数。
"""

from __future__ import annotations

from dataclasses import dataclass

from ...models.entity.char_stat import is_lone_surrogate
from ...utils.safe_numbers import clamp_integral, clean_bounded_text
from .char_daily_report import MAX_REPORT_ROWS, check_day_range


@dataclass(frozen=True)
class DailyExportLedgerEntry:
    """账本一行：一次守卫导出的记录。

    fingerprint 为条目集 sha256（daily_detail_fingerprint），
    与声明区间 / 导出时间无关；start_day / end_day 为导出时
    声明的闭区间（不一定等于条目实际覆盖的天，见上）。
    """

    fingerprint: str
    start_day: str
    end_day: str
    row_count: int
    exported_at: str


def ranges_overlap(
    first_start: str, first_end: str, second_start: str, second_end: str
) -> bool:
    """两闭区间是否重叠（日期非法时 ValueError，不返回含糊结果）。"""
    first_start, first_end = check_day_range(first_start, first_end)
    second_start, second_end = check_day_range(second_start, second_end)
    return first_start <= second_end and second_start <= first_end


def find_overlapping_ranges(
    entries: list[DailyExportLedgerEntry], start_day: str, end_day: str
) -> list[DailyExportLedgerEntry]:
    """返回账本中与 [start_day, end_day] 重叠的全部行（按区间排序）。

    日期非法时 ValueError；账本行为非法区间时同样 ValueError——
    账本行是本模块写出的，非法即数据损坏，不得静默跳过。
    """
    start_day, end_day = check_day_range(start_day, end_day)
    # ADR-721：容器/条目形状收口——None/str/dict 容器与非账本行
    # 条目响亮 ValueError（与非法区间同款“数据损坏不静默跳过”），
    # generator 物化一遍、行数封顶防无界消费。
    if entries is None or isinstance(entries, (str, bytes, dict)):
        raise ValueError("entries must be an iterable of DailyExportLedgerEntry")
    try:
        iterator = iter(entries)  # type: ignore[arg-type]
    except TypeError:
        raise ValueError(
            "entries must be an iterable of DailyExportLedgerEntry"
        ) from None
    overlapping: list[DailyExportLedgerEntry] = []
    for index, entry in enumerate(iterator):
        if index >= MAX_REPORT_ROWS:
            raise ValueError(f"entries exceed the limit {MAX_REPORT_ROWS}")
        if not isinstance(entry, DailyExportLedgerEntry):
            raise ValueError(f"entry {index} is not a DailyExportLedgerEntry")
        if ranges_overlap(entry.start_day, entry.end_day, start_day, end_day):
            overlapping.append(entry)
    overlapping.sort(key=lambda entry: (entry.start_day, entry.end_day))
    return overlapping


def ledger_entry_to_dict(entry: DailyExportLedgerEntry) -> dict:
    """账本行转 JSON 友好 dict（CLI daily-export-ledger 输出用）。

    ADR-721：身份字段整串拒绝不截断——fingerprint 非 str/超 128
    字/含孤立代理、区间非法即 ValueError（截断指纹即冒充另一份
    传输）；row_count/exported_at 为展示字段，毒化清洗
    （计数只认真 int/整数 float 钳界、时间截断 64 字）。
    """
    if not isinstance(entry, DailyExportLedgerEntry):
        raise ValueError("entry is not a DailyExportLedgerEntry")
    fingerprint = entry.fingerprint
    if (
        not isinstance(fingerprint, str)
        or len(fingerprint) > 128
        or any(is_lone_surrogate(c) for c in fingerprint)
    ):
        raise ValueError("ledger entry has invalid fingerprint")
    start_day, end_day = check_day_range(entry.start_day, entry.end_day)
    return {
        "fingerprint": fingerprint,
        "start_day": start_day,
        "end_day": end_day,
        "row_count": clamp_integral(entry.row_count, 0, MAX_REPORT_ROWS, 0),
        "exported_at": clean_bounded_text(entry.exported_at, 64),
    }
