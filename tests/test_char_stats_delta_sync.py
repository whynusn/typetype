"""字符统计增量快照同步（Phase 6-part2，见 ADR-132）。

覆盖：增量快照 kind 校验、脏行筛选、水位推进与不推进、空增量、
导入行标脏后的向第三台设备传播、CLI 增量导出/导入。不联网、
不启动 UI。服务与仓库构造方式与 test_char_stats_sync.py 一致。
"""

import importlib.util
import json
import sqlite3
import sys
from pathlib import Path

import pytest

from src.backend.domain.services.char_stats_service import CharStatsService
from src.backend.domain.services.char_stats_sync import (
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


def _service_with_repo(tmp_path: Path, name: str):
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / name))
    return CharStatsService(repository=repo), repo


def _sync_columns(db_path: str, chars: list[str]) -> dict[str, tuple]:
    conn = sqlite3.connect(db_path)
    try:
        rows = conn.execute(
            f"SELECT char, is_dirty, last_synced_at FROM char_stats "
            f"WHERE char IN ({','.join('?' for _ in chars)})",
            chars,
        ).fetchall()
    finally:
        conn.close()
    return {row[0]: (row[1], row[2]) for row in rows}


class TestDeltaKind:
    def test_delta_payload_carries_kind_and_parses(self):
        payload = snapshot_to_dict([_stat("的")], kind="delta")
        assert payload["kind"] == "delta"
        assert snapshot_from_dict(payload) == [_stat("的")]

    def test_full_is_default_kind(self):
        assert snapshot_to_dict([_stat("的")])["kind"] == "full"

    def test_missing_kind_means_full_for_old_snapshots(self):
        payload = snapshot_to_dict([_stat("的")])
        del payload["kind"]
        assert snapshot_from_dict(payload) == [_stat("的")]

    def test_invalid_kind_rejected(self):
        payload = snapshot_to_dict([_stat("的")], kind="delta")
        payload["kind"] = "partial"
        with pytest.raises(ValueError):
            snapshot_from_dict(payload)

    def test_invalid_kind_not_produced(self):
        with pytest.raises(ValueError):
            snapshot_to_dict([_stat("的")], kind="partial")


class TestDeltaExportWatermark:
    def test_export_only_dirty_rows_and_advances_watermark(self, tmp_path):
        service, repo = _service_with_repo(tmp_path, "a.db")
        repo.save_batch([_stat("的"), _stat("打")])
        repo.mark_synced(["的"], "2026-10-31 21:00:00")
        service.accumulate("新", 200.0, False)
        payload = service.export_delta_snapshot()
        assert payload["kind"] == "delta"
        assert [e["ch"] for e in payload["entries"]] == ["打", "新"]
        # 已同步行与新导出行均清脏并写水位；第二轮增量为空。
        assert service.export_delta_snapshot()["entries"] == []
        cols = _sync_columns(str(tmp_path / "a.db"), ["的", "打", "新"])
        assert cols["的"] == (0, "2026-10-31 21:00:00")
        assert cols["打"][0] == 0 and cols["打"][1] == payload["exported_at"]
        assert cols["新"][0] == 0 and cols["新"][1] == payload["exported_at"]

    def test_no_mark_synced_leaves_watermark_untouched(self, tmp_path):
        service, _repo = _service_with_repo(tmp_path, "b.db")
        service.accumulate("的", 200.0, False)
        first = service.export_delta_snapshot(mark_synced=False)
        second = service.export_delta_snapshot(mark_synced=False)
        assert [e["ch"] for e in first["entries"]] == ["的"]
        assert [e["ch"] for e in second["entries"]] == ["的"]
        cols = _sync_columns(str(tmp_path / "b.db"), ["的"])
        assert cols["的"][0] == 1 and cols["的"][1] is None

    def test_empty_delta_exports_no_entries_and_writes_nothing(self, tmp_path):
        service, repo = _service_with_repo(tmp_path, "c.db")
        repo.save_batch([_stat("的")])
        repo.mark_synced(["的"], "2026-10-31 21:00:00")
        payload = service.export_delta_snapshot()
        assert payload["kind"] == "delta"
        assert payload["entries"] == []
        assert _sync_columns(str(tmp_path / "c.db"), ["的"])["的"] == (
            0,
            "2026-10-31 21:00:00",
        )

    def test_mark_synced_empty_is_noop(self, tmp_path):
        repo = SqliteCharStatsRepository(db_path=str(tmp_path / "d.db"))
        repo.init_db()
        repo.mark_synced([], "2026-10-31 21:00:00")
        assert repo.get_dirty() == []

    def test_export_flushes_unflushed_keystrokes_into_delta(self, tmp_path):
        # 未 flush 的击键若不进增量，水位推进后会被当成已同步而丢失。
        service, _repo = _service_with_repo(tmp_path, "e.db")
        service.accumulate("的", 200.0, False)
        assert service._dirty == {"的"}
        payload = service.export_delta_snapshot()
        assert [e["ch"] for e in payload["entries"]] == ["的"]
        assert service.export_delta_snapshot()["entries"] == []


class TestDeltaPropagation:
    def test_imported_rows_stay_dirty_for_onward_propagation(self, tmp_path):
        source, _ = _service_with_repo(tmp_path, "a.db")
        source.accumulate("的", 200.0, False)
        delta = source.export_delta_snapshot()
        target, _ = _service_with_repo(tmp_path, "b.db")
        target.import_snapshot(delta)
        onward = target.export_delta_snapshot(mark_synced=False)
        assert [e["ch"] for e in onward["entries"]] == ["的"]

    def test_delta_chain_converges_across_three_devices(self, tmp_path):
        a, _ = _service_with_repo(tmp_path, "a.db")
        a.accumulate("的", 200.0, False)
        a.accumulate("打", 300.0, True)
        b, _ = _service_with_repo(tmp_path, "b.db")
        b.import_snapshot(a.export_delta_snapshot())
        b.accumulate("字", 150.0, False)
        c, _ = _service_with_repo(tmp_path, "c.db")
        c.import_snapshot(b.export_delta_snapshot())
        merged = {s.char: s for s in c._repo.get_all()}
        assert set(merged) == {"的", "打", "字"}
        assert merged["打"].error_char_count == 1
        # B 的增量已含 A 的字：C 不需要再从 A 导一次。
        assert c.export_delta_snapshot(mark_synced=False)["entries"] != []


class TestDeltaCli:
    def test_cli_delta_export_import_round_trip(self, tmp_path):
        db_a = str(tmp_path / "a.db")
        db_b = str(tmp_path / "b.db")
        repo = SqliteCharStatsRepository(db_path=db_a)
        repo.init_db()
        repo.save_batch([_stat("的"), _stat("打")])
        repo.mark_synced(["的"], "2026-10-31 21:00:00")
        repo.close()
        out = str(tmp_path / "delta.json")
        assert cli.main(["export", "--delta", "--db", db_a, "--out", out]) == 0
        payload = json.loads(Path(out).read_text(encoding="utf-8"))
        assert payload["kind"] == "delta"
        assert [e["ch"] for e in payload["entries"]] == ["打"]
        # 缺省推进水位：第二次增量导出为空。
        out2 = str(tmp_path / "delta2.json")
        assert cli.main(["export", "--delta", "--db", db_a, "--out", out2]) == 0
        assert json.loads(Path(out2).read_text(encoding="utf-8"))["entries"] == []
        assert cli.main(["import", "--file", out, "--db", db_b]) == 0
        check = SqliteCharStatsRepository(db_path=db_b)
        check.init_db()
        assert [s.char for s in check.get_all()] == ["打"]
        assert [s.char for s in check.get_dirty()] == ["打"]
        check.close()

    def test_cli_delta_no_mark_synced_repeats(self, tmp_path):
        db = str(tmp_path / "a.db")
        repo = SqliteCharStatsRepository(db_path=db)
        repo.init_db()
        repo.save_batch([_stat("的")])
        repo.close()
        out = str(tmp_path / "delta.json")
        assert (
            cli.main(
                ["export", "--delta", "--no-mark-synced", "--db", db, "--out", out]
            )
            == 0
        )
        assert (
            cli.main(
                ["export", "--delta", "--no-mark-synced", "--db", db, "--out", out]
            )
            == 0
        )
        assert [
            e["ch"]
            for e in json.loads(Path(out).read_text(encoding="utf-8"))["entries"]
        ] == ["的"]

    def test_cli_full_export_still_full_kind(self, tmp_path):
        db = str(tmp_path / "a.db")
        repo = SqliteCharStatsRepository(db_path=db)
        repo.init_db()
        repo.save_batch([_stat("的")])
        repo.close()
        out = str(tmp_path / "full.json")
        assert cli.main(["export", "--db", db, "--out", out]) == 0
        assert json.loads(Path(out).read_text(encoding="utf-8"))["kind"] == "full"
