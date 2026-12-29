"""字符统计离线快照同步（Phase 6-part1，见 ADR-131）。

覆盖：快照往返（totalMs 不丢）、严格校验（非法整包拒绝）、
max 合并语义与幂等、服务级导出/导入（含未 flush 与缓存刷新）、
CLI 导出/导入（含非法文件零写盘）。不联网、不启动 UI。
"""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

from src.backend.domain.services.char_stats_service import CharStatsService
from src.backend.domain.services.char_stats_sync import (
    merge_stats,
    snapshot_from_dict,
    snapshot_to_dict,
)
from src.backend.integration.sqlite_char_stats_repository import (
    SqliteCharStatsRepository,
)
from src.backend.models.entity.char_stat import CharStat

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "char_stats_sync.py"

_spec = importlib.util.spec_from_file_location("char_stats_sync_cli", SCRIPT)
assert _spec is not None and _spec.loader is not None
cli = importlib.util.module_from_spec(_spec)
sys.modules["char_stats_sync_cli"] = cli
_spec.loader.exec_module(cli)


def _stat(
    char: str,
    count: int = 10,
    errors: int = 2,
    total_ms: float = 5000.0,
    min_ms: float = 100.0,
    max_ms: float = 900.0,
    last_seen: str = "2026-10-31 20:00:00",
) -> CharStat:
    return CharStat(
        char=char,
        char_count=count,
        error_char_count=errors,
        total_ms=total_ms,
        min_ms=min_ms,
        max_ms=max_ms,
        last_seen=last_seen,
    )


def _service(tmp_path: Path, name: str = "stats.db") -> CharStatsService:
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / name))
    return CharStatsService(repository=repo)


def _stable_snapshot(snapshot):
    # exported_at 是导出时刻（秒级）：两次导出跨秒即不同，
    # 与库内容无关，比较时剔除（CI 跨秒偶发红的根因）。
    return {k: v for k, v in snapshot.items() if k != "exported_at"}


class TestSnapshotRoundTrip:
    def test_sorted_and_total_ms_preserved(self):
        stats = [_stat("打", total_ms=1234.5), _stat("的", total_ms=9999.0)]
        payload = snapshot_to_dict(stats, exported_at="2026-11-01 02:44:00")
        assert [entry["ch"] for entry in payload["entries"]] == ["打", "的"]
        assert payload["schema_version"] == 1
        back = snapshot_from_dict(payload)
        assert back == sorted(stats, key=lambda s: s.char)
        # to_dict() 各值均为取整 1 位的展示值（Phase 45-part1 起含
        # totalMs，但仍为取整值）：快照必须用原始累计字段，
        # 否则往返后合并失真。
        assert back[0].total_ms == 1234.5

    def test_empty_snapshot_round_trips(self):
        assert snapshot_from_dict(snapshot_to_dict([])) == []

    def test_unknown_keys_ignored_for_forward_compat(self):
        payload = snapshot_to_dict([_stat("的")])
        payload["future_field"] = True
        payload["entries"][0]["future_key"] = 1
        assert snapshot_from_dict(payload) == [_stat("的")]


class TestSnapshotValidation:
    def _valid(self) -> dict:
        return snapshot_to_dict([_stat("的")])

    @pytest.mark.parametrize(
        "mutate",
        [
            lambda p: p.update(schema_version=2),
            lambda p: p.pop("schema_version"),
            lambda p: p.update(entries={}),
            lambda p: p["entries"].append(dict(p["entries"][0])),
            lambda p: p["entries"][0].update(ch=""),
            lambda p: p["entries"][0].update(ch="ab"),
            lambda p: p["entries"][0].update(charCount=-1),
            lambda p: p["entries"][0].update(charCount=True),
            lambda p: p["entries"][0].update(errorCharCount=11),
            lambda p: p["entries"][0].update(totalMs=float("nan")),
            lambda p: p["entries"][0].update(totalMs=-5.0),
            lambda p: p["entries"][0].update(lastSeen=123),
            lambda p: p["entries"][0].pop("minMs"),
            lambda p: p["entries"].append("not-a-dict"),
        ],
    )
    def test_invalid_payload_rejected(self, mutate):
        payload = self._valid()
        mutate(payload)
        with pytest.raises(ValueError):
            snapshot_from_dict(payload)

    def test_non_object_rejected(self):
        with pytest.raises(ValueError):
            snapshot_from_dict([{"schema_version": 1}])

    def test_entry_limit_rejected(self):
        payload = {"schema_version": 1, "entries": [{"ch": "x"}] * 100_001}
        with pytest.raises(ValueError):
            snapshot_from_dict(payload)


class TestMerge:
    def test_max_semantics_both_directions(self):
        existing = [_stat("的", count=20, errors=1, total_ms=9000.0, min_ms=50.0)]
        incoming = [_stat("的", count=10, errors=5, total_ms=5000.0, min_ms=100.0)]
        affected, report = merge_stats(existing, incoming)
        assert report == {"imported": 1, "new": 0, "merged": 1, "changed": 1}
        merged = affected[0]
        assert (merged.char_count, merged.error_char_count) == (20, 5)
        assert merged.total_ms == 9000.0
        assert merged.min_ms == 50.0
        assert merged.max_ms == 900.0

    def test_min_zero_adopts_incoming_min(self):
        # Phase 6-part1 修正：自身 min_ms==0（无正确击键）时旧条件恒假。
        existing = [_stat("的", min_ms=0.0)]
        incoming = [_stat("的", min_ms=120.0)]
        affected, _ = merge_stats(existing, incoming)
        assert affected[0].min_ms == 120.0

    def test_new_char_and_idempotent_reimport(self):
        existing = [_stat("的")]
        incoming = [_stat("打"), _stat("的")]
        affected, report = merge_stats(existing, incoming)
        assert report == {"imported": 2, "new": 1, "merged": 1, "changed": 0}
        assert [s.char for s in affected] == ["打", "的"]
        # 重复导入同一快照：changed 必须为 0（幂等，不重复计数）。
        _, report2 = merge_stats(
            affected, incoming
        )  # ADR-721：existing 重复键整包拒绝，不再 last-wins
        assert report2["changed"] == 0 and report2["new"] == 0

    def test_inputs_not_mutated(self):
        existing = [_stat("的", count=5)]
        incoming = [_stat("的", count=9)]
        merge_stats(existing, incoming)
        assert existing[0].char_count == 5
        assert incoming[0].char_count == 9

    def test_unaffected_existing_not_returned(self):
        existing = [_stat("的"), _stat("打")]
        affected, _ = merge_stats(existing, [_stat("打", count=99)])
        assert [s.char for s in affected] == ["打"]


class TestServiceSync:
    def test_export_flushes_and_import_merges_across_dbs(self, tmp_path):
        source = _service(tmp_path, "a.db")
        source.accumulate("的", 300.0, False)
        source.accumulate("的", 400.0, True)
        # 未 flush 也要能导出（export 内部先 flush）。
        payload = source.export_snapshot()
        assert payload["entries"][0]["ch"] == "的"
        assert payload["entries"][0]["charCount"] == 2

        target = _service(tmp_path, "b.db")
        target.accumulate("的", 100.0, False)
        target.flush()
        report = target.import_snapshot(payload)
        assert report["imported"] == 1 and report["merged"] == 1
        assert report["changed"] == 1
        # 缓存已刷新：get_all()（会话缓存口径）能看到导入的字。
        assert "的" in target.get_all()
        # 幂等：再导一次，changed/new 均为 0。
        assert target.import_snapshot(payload)["changed"] == 0

    def test_import_invalid_writes_nothing(self, tmp_path):
        service = _service(tmp_path, "c.db")
        service.accumulate("的", 300.0, False)
        service.flush()
        before = service.export_snapshot()
        with pytest.raises(ValueError):
            service.import_snapshot({"schema_version": 99, "entries": []})
        assert _stable_snapshot(service.export_snapshot()) == _stable_snapshot(before)

    def test_export_covers_db_chars_never_warmed(self, tmp_path):
        # 直接写库、不经过服务缓存的字，导出也不能丢。
        repo = SqliteCharStatsRepository(db_path=str(tmp_path / "d.db"))
        repo.init_db()
        repo.save(_stat("冷"))
        repo.close()
        service = _service(tmp_path, "d.db")
        assert service.export_snapshot()["entries"][0]["ch"] == "冷"


class TestCli:
    def test_cli_export_import_round_trip(self, tmp_path):
        db_a = str(tmp_path / "a.db")
        db_b = str(tmp_path / "b.db")
        out = str(tmp_path / "snap.json")
        repo = SqliteCharStatsRepository(db_path=db_a)
        repo.init_db()
        repo.save(_stat("的", count=7, errors=3, total_ms=2100.0))
        repo.close()
        assert cli.main(["export", "--db", db_a, "--out", out]) == 0
        payload = json.loads(Path(out).read_text(encoding="utf-8"))
        assert payload["entries"][0]["charCount"] == 7
        assert cli.main(["import", "--file", out, "--db", db_b]) == 0
        check = SqliteCharStatsRepository(db_path=db_b)
        check.init_db()
        rows = check.get_all()
        check.close()
        assert len(rows) == 1 and rows[0].char_count == 7

    def test_cli_import_invalid_file_writes_nothing(self, tmp_path):
        bad = tmp_path / "bad.json"
        bad.write_text('{"schema_version": 99, "entries": []}', encoding="utf-8")
        db = str(tmp_path / "e.db")
        assert cli.main(["import", "--file", str(bad), "--db", db]) == 2
        repo = SqliteCharStatsRepository(db_path=db)
        repo.init_db()
        assert repo.get_all() == []
        repo.close()
