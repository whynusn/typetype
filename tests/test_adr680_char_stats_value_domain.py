"""ADR-680：字符统计值域 / SQL 变量上限收口。

探针（改前）：快照 charCount=10**30 校验放行、落库 OverflowError；
NaN total_ms 落库变 NULL 撞 NOT NULL；inf max_ms 落库后 MAX 合并
永不自愈；孤立代理 char 落库 UnicodeEncodeError；日行加法溢出
int64 时 SQLite 静默转 REAL 毒化计数类型；get_batch/mark_synced
整表 IN 占位符，快照上限 10 万条超库存 SQLite 变量上限 32766。
"""

import math

import pytest

from src.backend.domain.services.char_daily_transfer import daily_detail_from_dict
from src.backend.domain.services.char_stats_sync import snapshot_from_dict
from src.backend.integration.sqlite_char_stats_repository import (
    SqliteCharStatsRepository,
)
from src.backend.models.entity.char_daily_stat import DailyCharStat
from src.backend.models.entity.char_stat import (
    MAX_STAT_COUNT,
    MAX_STAT_MS,
    CharStat,
)


def _snapshot_entry(**overrides):
    entry = {
        "ch": "a",
        "charCount": 10,
        "errorCharCount": 1,
        "totalMs": 1000.0,
        "minMs": 50.0,
        "maxMs": 200.0,
        "lastSeen": "2026-12-10 00:00:00",
    }
    entry.update(overrides)
    return {"schema_version": 1, "kind": "full", "entries": [entry]}


def _daily_payload(**overrides):
    entry = {
        "day": "2026-12-10",
        "ch": "a",
        "charCount": 10,
        "errorCharCount": 1,
        "totalMs": 1000.0,
        "minMs": 50.0,
        "maxMs": 200.0,
    }
    entry.update(overrides)
    return {
        "schema_version": 1,
        "kind": "daily-detail",
        "start_day": "2026-12-10",
        "end_day": "2026-12-10",
        "entries": [entry],
    }


@pytest.fixture()
def repo(tmp_path):
    repository = SqliteCharStatsRepository(str(tmp_path / "stats.db"))
    repository.init_db()
    yield repository
    repository.close()


class TestEntityDomain:
    def test_huge_count_clamped_not_overflow(self):
        stat = CharStat(char="a", char_count=10**30, error_char_count=10**30)
        assert stat.char_count == MAX_STAT_COUNT
        assert stat.error_char_count == MAX_STAT_COUNT

    def test_non_finite_ms_sanitized(self):
        stat = CharStat(
            char="a",
            char_count=1,
            total_ms=math.nan,
            min_ms=-5.0,
            max_ms=math.inf,
        )
        assert (stat.total_ms, stat.min_ms, stat.max_ms) == (0.0, 0.0, 0.0)

    def test_error_count_never_exceeds_total(self):
        stat = CharStat(char="a", char_count=3, error_char_count=9)
        assert stat.error_char_count == 3
        assert stat.error_rate == 100.0

    def test_lone_surrogate_rejected(self):
        with pytest.raises(ValueError, match="surrogate"):
            CharStat(char="\ud800")
        with pytest.raises(ValueError, match="surrogate"):
            DailyCharStat(day="2026-12-10", char="\udfff")

    def test_accumulate_non_finite_keystroke(self):
        stat = CharStat(char="a")
        stat.accumulate(math.inf, is_error=False)
        stat.accumulate(math.nan, is_error=True)
        assert stat.char_count == 2
        assert stat.total_ms == 500.0  # 只有错误罚时
        assert stat.max_ms == 0.0

    def test_daily_add_capped(self):
        row = DailyCharStat(
            day="2026-12-10",
            char="a",
            char_count=MAX_STAT_COUNT,
            total_ms=MAX_STAT_MS,
        )
        row.add(DailyCharStat(day="2026-12-10", char="a", char_count=5, total_ms=5.0))
        assert row.char_count == MAX_STAT_COUNT
        assert row.total_ms == MAX_STAT_MS


class TestImportValidation:
    def test_snapshot_huge_count_rejected_cleanly(self):
        with pytest.raises(ValueError, match="charCount"):
            snapshot_from_dict(_snapshot_entry(charCount=10**30))

    def test_snapshot_huge_ms_rejected(self):
        with pytest.raises(ValueError, match="exceeds limit"):
            snapshot_from_dict(_snapshot_entry(totalMs=1e308))

    def test_snapshot_surrogate_and_min_max_rejected(self):
        with pytest.raises(ValueError, match="invalid ch"):
            snapshot_from_dict(_snapshot_entry(ch="\ud800"))
        with pytest.raises(ValueError, match="minMs"):
            snapshot_from_dict(_snapshot_entry(minMs=300.0, maxMs=200.0))

    def test_snapshot_bad_last_seen_rejected(self):
        with pytest.raises(ValueError, match="lastSeen"):
            snapshot_from_dict(_snapshot_entry(lastSeen="x" * 65))
        with pytest.raises(ValueError, match="lastSeen"):
            snapshot_from_dict(_snapshot_entry(lastSeen="2026\ud800"))

    def test_daily_huge_count_and_ms_rejected(self):
        with pytest.raises(ValueError, match="charCount"):
            daily_detail_from_dict(_daily_payload(charCount=2**63))
        with pytest.raises(ValueError, match="exceeds limit"):
            daily_detail_from_dict(_daily_payload(maxMs=1e308))
        with pytest.raises(ValueError, match="invalid ch"):
            daily_detail_from_dict(_daily_payload(ch="\ud800"))


class TestRepositoryDomain:
    def test_nan_inf_save_roundtrip_heals(self, repo):
        repo.save(CharStat(char="b", char_count=1, total_ms=math.nan, max_ms=math.inf))
        loaded = repo.get("b")
        assert loaded is not None
        assert loaded.total_ms == 0.0 and loaded.max_ms == 0.0

    def test_daily_addition_never_overflows_to_real(self, repo):
        repo.add_daily_batch(
            [
                DailyCharStat(
                    day="2026-12-10",
                    char="c",
                    char_count=MAX_STAT_COUNT,
                    total_ms=MAX_STAT_MS,
                )
            ]
        )
        repo.add_daily_batch(
            [
                DailyCharStat(
                    day="2026-12-10",
                    char="c",
                    char_count=MAX_STAT_COUNT,
                    total_ms=MAX_STAT_MS,
                )
            ]
        )
        rows = repo.get_daily_range("2026-12-10", "2026-12-10")
        assert rows[0].char_count == MAX_STAT_COUNT
        assert isinstance(rows[0].char_count, int)
        assert rows[0].total_ms == MAX_STAT_MS

    def test_poisoned_row_read_back_sanitized(self, repo):
        # 直写毒化行（旧版本 inf max_ms / REAL 计数），读回自愈。
        repo.save(CharStat(char="d", char_count=1))
        conn = repo._connection()
        with conn:
            conn.execute(
                "UPDATE char_stats SET max_ms = ?, char_count = ? WHERE char = 'd'",
                (math.inf, 9.223372036854776e18),
            )
        loaded = repo.get("d")
        assert loaded is not None
        assert loaded.max_ms == 0.0
        assert loaded.char_count == MAX_STAT_COUNT

    def test_in_lists_chunked_beyond_variable_limit(self, repo):
        # 40000 > 库存 SQLite 变量上限 32766；分片后整批可用。
        chars = [chr(0x10000 + i) for i in range(40000)]
        repo.save_batch([CharStat(char=c, char_count=1) for c in chars[:10]])
        found = repo.get_batch(chars)
        assert len(found) == 10
        repo.mark_synced(chars, "2026-12-10 00:00:00")
        assert repo.get_dirty() == []
