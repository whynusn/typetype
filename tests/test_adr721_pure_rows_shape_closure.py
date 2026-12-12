"""ADR-721: 纯函数 rows 直达面形状收口。

报告面（只读）：容器/元素毒化过滤、字段毒化经实体钳制自愈、
generator 只物化一遍。载体/指纹/合并面（持久化）：strict 整包
拒绝，不产出自家 from_dict 会拒的载体、毒化不进指纹与合并。
"""

import math

import pytest

from src.backend.domain.services.char_daily_export_ledger import (
    DailyExportLedgerEntry,
    find_overlapping_ranges,
    ledger_entry_to_dict,
)
from src.backend.domain.services.char_daily_report import (
    build_daily_char_history,
    build_daily_char_ranking,
    build_daily_range_comparison,
    build_daily_range_ranking,
    build_daily_range_summary,
    build_daily_totals,
)
from src.backend.domain.services.char_daily_transfer import (
    daily_detail_fingerprint,
    daily_detail_from_dict,
    daily_detail_to_dict,
    merge_daily_rows,
    receipt_overlap_days,
)
from src.backend.domain.services.char_stats_report import build_char_stats_report
from src.backend.domain.services.char_stats_sync import (
    merge_stats,
    snapshot_from_dict,
    snapshot_to_dict,
)
from src.backend.models.entity.char_daily_stat import DailyCharStat
from src.backend.models.entity.char_stat import MAX_STAT_COUNT, CharStat

DAY = "2026-01-01"


def drow(**poison):
    row = DailyCharStat(
        day=DAY,
        char="的",
        char_count=10,
        error_char_count=2,
        total_ms=1000.0,
        min_ms=50.0,
        max_ms=200.0,
    )
    for key, value in poison.items():
        setattr(row, key, value)
    return row


def crow(**poison):
    row = CharStat(
        char="的",
        char_count=10,
        error_char_count=2,
        total_ms=1000.0,
        min_ms=50.0,
        max_ms=200.0,
        last_seen="2026-01-01 00:00:00",
    )
    for key, value in poison.items():
        setattr(row, key, value)
    return row


# --- 报告面：容器与元素形状 ---


@pytest.mark.parametrize("rows", [None, "abc", b"abc", {"a": 1}, 123])
def test_daily_report_bad_container_is_empty(rows):
    assert build_daily_totals(rows) == []
    assert build_daily_range_summary(rows, DAY, DAY)["total_keystrokes"] == 0
    assert build_daily_char_ranking(rows, DAY)["totals"]["distinct_chars"] == 0


@pytest.mark.parametrize("rows", [None, "abc", {"a": 1}, 123])
def test_stats_report_bad_container_is_empty(rows):
    report = build_char_stats_report(rows)
    assert report["totals"]["distinct_chars"] == 0
    assert report["weakest_by_error_rate"] == []


def test_report_non_row_elements_dropped():
    rows = [None, 123, "x", {"day": DAY}, crow(), drow()]
    totals = build_daily_totals(rows)
    assert len(totals) == 1 and totals[0]["total_keystrokes"] == 10
    # DailyCharStat 不冒充 CharStat（此前条目错形带 day 缺 lastSeen）
    report = build_char_stats_report([drow(), crow()])
    assert report["totals"]["distinct_chars"] == 1
    assert "lastSeen" in report["weakest_by_error_rate"][0]


def test_generator_materialized_once():
    ranking = build_daily_range_ranking((r for r in [drow()]), DAY, "2026-01-31")
    assert ranking["totals"]["total_keystrokes"] == 10
    assert len(ranking["weakest_by_error_rate"]) == 1
    comparison = build_daily_range_comparison((r for r in [drow()]), DAY, DAY, DAY, DAY)
    assert comparison["totals_delta"]["total_keystrokes"] == 0
    assert comparison["compare"]["total_keystrokes"] == 10


# --- 报告面：字段毒化自愈 ---


@pytest.mark.parametrize(
    "poison,expected_keys,expected_errors",
    [
        ({"char_count": "5"}, 0, 0),
        ({"char_count": True}, 0, 0),
        ({"char_count": -5}, 0, 0),
        ({"char_count": 10**30}, MAX_STAT_COUNT, 2),
        ({"error_char_count": 999}, 10, 10),
        ({"error_char_count": -1}, 10, 0),
    ],
)
def test_daily_totals_poisoned_counts_healed(poison, expected_keys, expected_errors):
    totals = build_daily_totals([drow(**poison)])[0]
    assert totals["total_keystrokes"] == expected_keys
    assert totals["total_errors"] == expected_errors
    assert 0.0 <= totals["error_rate"] <= 100.0


@pytest.mark.parametrize("total_ms", [float("nan"), float("inf"), "x", -5.0, True])
def test_daily_totals_poisoned_ms_healed(total_ms):
    totals = build_daily_totals([drow(total_ms=total_ms)])[0]
    assert totals["total_ms"] == 0.0
    assert math.isfinite(totals["avg_ms"])


@pytest.mark.parametrize(
    "poison",
    [
        {"char": "的的"},
        {"char": "x" * 100_000},
        {"char": "\ud800"},
        {"char": ["的"]},
        {"day": "2026-99-99"},
        {"day": "2026-W01-1"},
        {"day": 123},
        {"day": "x" * 100_000},
    ],
)
def test_daily_totals_invalid_identity_dropped(poison):
    assert build_daily_totals([drow(**poison)]) == []


def test_stats_report_poisoned_last_seen_healed():
    report = build_char_stats_report([crow(last_seen="x" * 100_000)])
    assert report["weakest_by_error_rate"][0]["lastSeen"] == ""


def test_distinct_chars_counts_chars_not_rows():
    assert build_daily_totals([drow(), drow()])[0]["distinct_chars"] == 1
    assert build_char_stats_report([crow(), crow()])["totals"]["distinct_chars"] == 1


def test_history_surrogate_char_rejected():
    with pytest.raises(ValueError):
        build_daily_char_history([drow()], "\ud800", DAY, DAY)


def test_top_n_and_min_count_clamped_not_crashing():
    ranking = build_daily_char_ranking([drow()], DAY, top_n=10**30, min_count=10**30)
    assert ranking["weakest_by_error_rate"] == []
    report = build_char_stats_report([crow()], top_n=10**30)
    assert len(report["weakest_by_error_rate"]) == 1


def test_report_rows_limit_loud():
    from src.backend.domain.services.char_daily_report import clean_daily_rows

    with pytest.raises(ValueError):
        clean_daily_rows((drow() for _ in range(10)), limit=3)


# --- 载体面：strict 整包拒绝 ---


@pytest.mark.parametrize("rows", [None, "abc", {"a": 1}, 123, [None], [crow()]])
def test_daily_to_dict_bad_rows_rejected(rows):
    with pytest.raises(ValueError):
        daily_detail_to_dict(rows, DAY, "2026-01-31")


@pytest.mark.parametrize(
    "poison",
    [
        {"char_count": "5"},
        {"char_count": True},
        {"char_count": 10**30},
        {"error_char_count": 999},
        {"total_ms": float("nan")},
        {"total_ms": float("inf")},
        {"min_ms": 300.0},  # min > max
        {"char": "的的"},
        {"day": "2025-01-01"},  # 区间外
    ],
)
def test_daily_to_dict_poisoned_row_rejected(poison):
    with pytest.raises(ValueError):
        daily_detail_to_dict([drow(**poison)], DAY, "2026-01-31")


def test_daily_to_dict_duplicate_and_exported_at_rejected():
    with pytest.raises(ValueError):
        daily_detail_to_dict([drow(), drow()], DAY, "2026-01-31")
    for exported_at in (123, "x" * 100_000, "\ud800"):
        with pytest.raises(ValueError):
            daily_detail_to_dict([drow()], DAY, "2026-01-31", exported_at)


def test_daily_carrier_roundtrip_legal_unchanged():
    payload = daily_detail_to_dict([drow()], DAY, "2026-01-31")
    assert daily_detail_from_dict(payload)[0].char_count == 10


@pytest.mark.parametrize(
    "poison",
    [
        {"char_count": "5"},
        {"char_count": True},
        {"error_char_count": 999},
        {"total_ms": float("inf")},
        {"last_seen": "x" * 100_000},
        {"last_seen": 123},
    ],
)
def test_snapshot_to_dict_poisoned_row_rejected(poison):
    with pytest.raises(ValueError):
        snapshot_to_dict([crow(**poison)])


def test_snapshot_duplicate_and_kind_echo_bounded():
    with pytest.raises(ValueError):
        snapshot_to_dict([crow(), crow()])
    with pytest.raises(ValueError) as excinfo:
        snapshot_to_dict([crow()], kind="x" * 100_000)
    assert len(str(excinfo.value)) < 200


# --- from_dict：schema 冒充与文案有界 ---


@pytest.mark.parametrize(
    "schema_version", [True, 1.0, "1"], ids=["bool", "float", "str"]
)
def test_from_dict_schema_version_must_be_true_int(schema_version):
    with pytest.raises(ValueError) as excinfo:
        daily_detail_from_dict(
            {
                "kind": "daily-detail",
                "schema_version": schema_version,
                "start_day": DAY,
                "end_day": DAY,
                "entries": [],
            }
        )
    assert len(str(excinfo.value)) < 200
    with pytest.raises(ValueError):
        snapshot_from_dict({"schema_version": schema_version, "entries": []})
    # 巨数回显不触发 int-max-str-digits 掩盖真错误
    with pytest.raises(ValueError) as excinfo:
        snapshot_from_dict({"schema_version": 10**5000, "entries": []})
    assert "schema_version" in str(excinfo.value)


def test_from_dict_poisoned_exported_at_and_kind_echo_bounded():
    with pytest.raises(ValueError) as excinfo:
        daily_detail_from_dict({"kind": "x" * 100_000})
    assert len(str(excinfo.value)) < 200
    with pytest.raises(ValueError):
        snapshot_from_dict(
            {"schema_version": 1, "exported_at": {"a": 1}, "entries": []}
        )


# --- 指纹与合并 ---


def test_fingerprint_poison_rejected_and_canonical():
    with pytest.raises(ValueError):
        daily_detail_fingerprint([drow(total_ms=float("nan"))])
    with pytest.raises(ValueError):
        daily_detail_fingerprint([drow(char="\ud800")])
    with pytest.raises(ValueError):
        daily_detail_fingerprint([drow(), drow()])
    # int/float 与 -0.0 规范化：同一批数据指纹不漂移
    assert daily_detail_fingerprint(
        [drow(total_ms=1000, min_ms=-0.0)]
    ) == daily_detail_fingerprint([drow(total_ms=1000.0, min_ms=0.0)])


def test_merge_daily_strict_and_generator():
    affected, report = merge_daily_rows([], (r for r in [drow()]))
    assert report == {"imported": 1, "new": 1, "merged": 0, "changed": 0}
    assert affected[0].char_count == 10
    with pytest.raises(ValueError):
        merge_daily_rows([drow(char_count="5")], [drow()])
    with pytest.raises(ValueError):
        merge_daily_rows([drow(), drow()], [drow()])
    with pytest.raises(ValueError):
        merge_daily_rows([], [drow(), drow()])
    with pytest.raises(ValueError):
        merge_daily_rows([drow()], [drow(total_ms=float("nan"))])


def test_merge_stats_strict_and_generator():
    affected, report = merge_stats([], (r for r in [crow()]))
    assert report["new"] == 1 and affected[0].char_count == 10
    with pytest.raises(ValueError):
        merge_stats([crow()], [crow(last_seen=123)])
    with pytest.raises(ValueError):
        merge_stats([crow(), crow()], [crow()])
    with pytest.raises(ValueError):
        merge_stats([crow()], [crow(error_char_count=999)])


def test_merge_inputs_not_mutated_or_aliased():
    existing, incoming = [drow()], [drow(char_count=5)]
    affected, _ = merge_daily_rows(existing, incoming)
    affected[0].char_count = 999
    assert existing[0].char_count == 10
    assert incoming[0].char_count == 5


# --- 回执重叠预警 ---


def test_receipt_overlap_cleaned():
    assert receipt_overlap_days(DAY, [(DAY, DAY)]) == ([], 0)
    assert receipt_overlap_days(
        [DAY, "2026-99-99", 123, [DAY]],
        [
            (123, 456),
            ("x",),
            None,
            "ab",
            (DAY, DAY, "extra"),
            (DAY, DAY),
        ],
    ) == ([DAY], 1)
    assert receipt_overlap_days(None, None) == ([], 0)


# --- 账本 ---


def _entry(**poison):
    fields = {
        "fingerprint": "a" * 64,
        "start_day": DAY,
        "end_day": "2026-01-31",
        "row_count": 5,
        "exported_at": "2026-01-01 00:00:00",
    }
    fields.update(poison)
    return DailyExportLedgerEntry(**fields)


def test_find_overlapping_ranges_shape():
    assert find_overlapping_ranges((e for e in [_entry()]), DAY, DAY)
    for entries in (None, "abc", {"a": 1}, [None], [{"start_day": DAY}]):
        with pytest.raises(ValueError):
            find_overlapping_ranges(entries, DAY, DAY)


def test_ledger_entry_to_dict_cleaned():
    assert ledger_entry_to_dict(_entry())["row_count"] == 5
    cleaned = ledger_entry_to_dict(_entry(row_count="5", exported_at="x" * 100_000))
    assert cleaned["row_count"] == 0
    assert len(cleaned["exported_at"]) == 64
    for poison in (
        {"fingerprint": "x" * 100_000},
        {"fingerprint": 123},
        {"start_day": "2026-01-31", "end_day": DAY},
    ):
        with pytest.raises(ValueError):
            ledger_entry_to_dict(_entry(**poison))
    with pytest.raises(ValueError):
        ledger_entry_to_dict(None)
