"""ADR-711：SQLite 字统计读回形状收口。

探针：TEXT 列驻留 BLOB、多字/空键、假日期日行让
get_all/get_dirty/日区间整表崩；last_seen 非 str 让 merge
崩、十万字驻留；账本 blob 指纹/文本 row_count 透传服务层
int() 崩；排序 n 巨数/float 绑定崩、文本计数混入弱字榜。
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from src.backend.integration.sqlite_char_stats_repository import (
    SqliteCharStatsRepository,
)
from src.backend.models.entity.char_daily_stat import DailyCharStat
from src.backend.models.entity.char_stat import CharStat


def _repo(tmp_path: Path) -> tuple[SqliteCharStatsRepository, Path]:
    db = tmp_path / "stats.db"
    repo = SqliteCharStatsRepository(str(db))
    repo.init_db()
    return repo, db


def _insert(db: Path, sql: str, rows: list[tuple]) -> None:
    conn = sqlite3.connect(db)
    conn.executemany(sql, rows)
    conn.commit()
    conn.close()


# --- 实体层 -----------------------------------------------------------


@pytest.mark.parametrize("bad_char", [123, b"a", ["a"], None, "ab"])
def test_char_stat_rejects_non_str_or_multi_char(bad_char):
    with pytest.raises(ValueError, match="exactly one"):
        CharStat(char=bad_char)


@pytest.mark.parametrize("bad_last_seen", [123, b"2026", "x" * 100_000, "\ud800"])
def test_char_stat_sanitizes_last_seen(bad_last_seen):
    stat = CharStat(char="a", last_seen=bad_last_seen)
    assert stat.last_seen == ""
    stat.merge(CharStat(char="a", last_seen="2026-01-01 00:00:00"))
    assert stat.last_seen == "2026-01-01 00:00:00"


@pytest.mark.parametrize(
    "bad_day", [20260101, b"2026-01-01", "2026-99-99", "2026-W01-1", "x" * 1000]
)
def test_daily_stat_rejects_fake_day(bad_day):
    with pytest.raises(ValueError, match="day must be YYYY-MM-DD"):
        DailyCharStat(day=bad_day, char="a")


def test_valid_entities_unchanged():
    stat = CharStat(
        char="字",
        char_count=3,
        error_char_count=1,
        total_ms=30.0,
        last_seen="2026-01-01 00:00:00",
    )
    assert (stat.char, stat.char_count, stat.last_seen) == (
        "字",
        3,
        "2026-01-01 00:00:00",
    )
    daily = DailyCharStat(day="2024-02-29", char="字", char_count=2)
    assert daily.day == "2024-02-29"


# --- 读回跳毒行 -------------------------------------------------------


def test_poison_stat_rows_skipped_not_brick_table(tmp_path):
    repo, db = _repo(tmp_path)
    _insert(
        db,
        "INSERT INTO char_stats(char,char_count,error_char_count,"
        "total_ms,min_ms,max_ms,last_seen) VALUES(?,?,?,?,?,?,?)",
        [
            (b"a", 1, 0, 1, 1, 1, ""),
            ("ab", 1, 0, 1, 1, 1, ""),
            ("", 1, 0, 1, 1, 1, ""),
            ("x", 1, 0, 1, 1, 1, b"2026"),
            ("z", "txt", b"blob", "txt", "txt", float("inf"), "2026-01-01"),
            ("o", 2, 1, 10, 5, 5, "2026-01-01 00:00:00"),
        ],
    )
    assert [s.char for s in repo.get_all()] == ["x", "z", "o"]
    assert [s.char for s in repo.get_dirty()] == ["x", "z", "o"]
    assert repo.get("x").last_seen == ""
    assert repo.get("o").char_count == 2
    # 文本计数行不混入弱字榜、不吃 LIMIT 名额
    assert [s.char for s in repo.get_weakest_chars(10)] == ["o", "x"]
    assert [s.char for s in repo.get_batch([["o"], "o", 123])] == ["o"]
    assert repo.get(["o"]) is None


def test_poison_daily_rows_skipped(tmp_path):
    repo, db = _repo(tmp_path)
    _insert(
        db,
        "INSERT INTO char_daily_stats(day,char,char_count) VALUES(?,?,?)",
        [
            (20260101, "a", 1),
            ("2026-99-99", "b", 1),
            ("2026-01-01", b"c", 1),
            ("2026-01-02", "d", 2),
        ],
    )
    rows = repo.get_daily_range("0001-01-01", "9999-12-31")
    assert [(r.day, r.char, r.char_count) for r in rows] == [("2026-01-02", "d", 2)]
    with pytest.raises(ValueError, match="day must be"):
        repo.get_daily_range(1, 2)  # type: ignore[arg-type]


def test_ledger_and_receipt_rows_cleaned(tmp_path):
    repo, db = _repo(tmp_path)
    _insert(
        db,
        "INSERT INTO daily_import_receipts"
        "(fingerprint,imported_at,row_count,start_day,end_day)"
        " VALUES(?,?,?,?,?)",
        [
            (b"fp", b"at", "txt", "x" * 100_000, b"end"),
            ("realfp", "2026-01-01", 3, "2026-01-01", "2026-01-02"),
        ],
    )
    _insert(
        db,
        "INSERT INTO daily_export_ledger"
        "(fingerprint,start_day,end_day,row_count,exported_at)"
        " VALUES(?,?,?,?,?)",
        [(b"fp", "2026-01-01", "2026-01-02", "txt", b"at")],
    )
    receipts = repo.list_daily_import_receipts()
    poison = next(r for r in receipts if r["fingerprint"] == "")
    assert poison == {
        "fingerprint": "",
        "imported_at": "",
        "row_count": 0,
        "start_day": "",
        "end_day": "",
    }
    real = next(r for r in receipts if r["fingerprint"] == "realfp")
    assert real["row_count"] == 3
    # 账本毒指纹清为空串但行保留，区间仍可判重叠
    assert repo.list_daily_export_ledger() == [
        {
            "fingerprint": "",
            "start_day": "2026-01-01",
            "end_day": "2026-01-02",
            "row_count": 0,
            "exported_at": "",
        }
    ]


# --- 排序参数 ---------------------------------------------------------


def test_sort_params_clamped(tmp_path):
    repo, _db = _repo(tmp_path)
    repo.save(CharStat(char="a", char_count=10, error_char_count=5))
    assert [s.char for s in repo.get_chars_by_sort(n=10**30)] == ["a"]
    assert repo.get_chars_by_sort(n=1.5) == []  # type: ignore[arg-type]
    assert repo.get_chars_by_sort(n=True) == []  # type: ignore[arg-type]
    assert [s.char for s in repo.get_chars_by_sort(recent_days=10**30)] == ["a"]
    weighted = repo.get_chars_by_sort(
        sort_mode="weighted", weights={"error_rate": 1e308}
    )
    assert [s.char for s in weighted] == ["a"]


# --- 写入侧 -----------------------------------------------------------


def test_write_side_revalidates_mutated_entities(tmp_path):
    repo, _db = _repo(tmp_path)
    repo.save(CharStat(char="o", char_count=1))
    bad = CharStat(char="a", char_count=1)
    bad.char = b"a"  # type: ignore[assignment]
    with pytest.raises(ValueError, match="exactly one"):
        repo.save(bad)
    with pytest.raises(ValueError, match="exactly one"):
        repo.save_batch([CharStat(char="b", char_count=1), bad])
    assert repo.get("b") is None  # 整批先校验，零写盘
    with pytest.raises(ValueError, match="exactly one"):
        repo.replace_all([bad])
    assert repo.get("o") is not None  # 毒批不清空旧表

    poison_seen = CharStat(char="c", char_count=1)
    poison_seen.last_seen = 123  # type: ignore[assignment]
    repo.save(poison_seen)
    assert repo.get("c").last_seen != 123


def test_daily_write_side_and_ledger_validation(tmp_path):
    repo, _db = _repo(tmp_path)
    bad = DailyCharStat(day="2026-01-01", char="a", char_count=1)
    bad.day = "2026-99-99"
    with pytest.raises(ValueError, match="day must be"):
        repo.add_daily_batch([bad])
    with pytest.raises(ValueError, match="fingerprint"):
        repo.apply_daily_import([], b"fp", "2026-01-01")  # type: ignore[arg-type]
    assert repo.has_daily_import_receipt(b"fp") is False  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="day must be"):
        repo.record_daily_export("fp", "2026-99-99", "2026-01-01", 1, "")
    assert repo.list_daily_export_ledger() == []
    # 合法路径不变
    assert (
        repo.record_daily_export("fp", "2026-01-01", "2026-01-01", 1, "2026-01-02")
        is True
    )
    assert (
        repo.apply_daily_import(
            [DailyCharStat(day="2026-01-01", char="a", char_count=1)],
            "fp2",
            "2026-01-02",
        )
        is True
    )
