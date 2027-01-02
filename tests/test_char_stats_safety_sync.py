"""字符统计同步导入安全网（Phase 6-part3，见 ADR-133）。

覆盖：干跑预览（与真实导入报告一致、零写盘、幂等预览为空）、
导入前备份（备份内容即导入前全库、备份写失败取消导入、非法
导入不产生备份）、全量恢复（精确回滚、删导入新增字、服务缓存
逐出、恢复行标脏可再传播、增量快照拒绝恢复、空快照清空）。
不联网、不启动 UI。服务与仓库构造方式与 test_char_stats_sync.py
一致，CLI 加载方式与 test_char_stats_delta_sync.py 一致。
"""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

from src.backend.domain.services.char_stats_service import CharStatsService
from src.backend.domain.services.char_stats_sync import snapshot_to_dict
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


def _rows(repo: SqliteCharStatsRepository) -> dict[str, CharStat]:
    return {stat.char: stat for stat in repo.get_all()}


def _stable_snapshot(snapshot):
    # exported_at 是导出时刻（秒级）：两次导出跨秒即不同，
    # 与库内容无关，比较时剔除（CI 跨秒偶发红的根因）。
    return {k: v for k, v in snapshot.items() if k != "exported_at"}


class TestPreviewImport:
    def test_preview_matches_real_import_and_writes_nothing(self, tmp_path):
        service, repo = _service_with_repo(tmp_path, "a.db")
        repo.save_batch([_stat("的", count=10)])
        before = service.export_snapshot()
        payload = snapshot_to_dict(
            [_stat("的", count=20, errors=5), _stat("打", count=3)]
        )
        preview = service.preview_import(payload)
        assert preview["imported"] == 2
        assert preview["new"] == 1 and preview["merged"] == 1
        # changed 只计已存在且字段确实变化的行（新增字计入 new，不重复计）；
        # changed_chars 则含新增字与变化字两类。
        assert preview["changed"] == 1
        assert preview["changed_chars"] == ["打", "的"]
        # 预览零写盘：库与导出快照均与预览前一致。
        assert _stable_snapshot(service.export_snapshot()) == _stable_snapshot(before)
        # 预览的报告与随后真实导入的报告一致。
        assert service.import_snapshot(payload)["changed"] == 1

    def test_preview_idempotent_import_is_empty(self, tmp_path):
        service, repo = _service_with_repo(tmp_path, "b.db")
        repo.save_batch([_stat("的")])
        payload = snapshot_to_dict([_stat("的")])
        preview = service.preview_import(payload)
        assert preview["changed"] == 0 and preview["changed_chars"] == []

    def test_preview_invalid_writes_nothing(self, tmp_path):
        service, repo = _service_with_repo(tmp_path, "c.db")
        repo.save_batch([_stat("的")])
        before = service.export_snapshot()
        with pytest.raises(ValueError):
            service.preview_import({"schema_version": 99, "entries": []})
        assert _stable_snapshot(service.export_snapshot()) == _stable_snapshot(before)

    def test_preview_does_not_flush_session_keystrokes(self, tmp_path):
        # 干跑连会话击键都不落盘：预览前后持久态与脏标记严格不变。
        service, repo = _service_with_repo(tmp_path, "d.db")
        service.accumulate("的", 200.0, False)
        service.preview_import(snapshot_to_dict([_stat("打")]))
        assert repo.get_all() == []
        assert service._dirty == {"的"}


class TestRestoreService:
    def test_restore_rolls_back_bad_import_exactly(self, tmp_path):
        service, repo = _service_with_repo(tmp_path, "a.db")
        repo.save_batch([_stat("的", count=10, errors=1)])
        backup = service.export_snapshot()
        # 一次误导入：抬高已有字、新增一个字。
        service.import_snapshot(
            snapshot_to_dict([_stat("的", count=999, errors=9), _stat("错", count=50)])
        )
        assert _rows(repo)["的"].char_count == 999
        assert "错" in _rows(repo)
        report = service.restore_snapshot(backup)
        assert report == {"restored": 1}
        rows = _rows(repo)
        assert set(rows) == {"的"}
        assert rows["的"].char_count == 10 and rows["的"].error_char_count == 1
        # 服务缓存已逐出导入字，恢复后不再含它。
        assert set(service.get_all()) == {"的"}

    def test_restored_rows_are_dirty_for_onward_delta(self, tmp_path):
        service, repo = _service_with_repo(tmp_path, "b.db")
        repo.save_batch([_stat("的")])
        backup = service.export_snapshot()
        service.import_snapshot(snapshot_to_dict([_stat("打")]))
        service.restore_snapshot(backup)
        onward = service.export_delta_snapshot(mark_synced=False)
        assert [e["ch"] for e in onward["entries"]] == ["的"]

    def test_restore_delta_snapshot_rejected(self, tmp_path):
        service, repo = _service_with_repo(tmp_path, "c.db")
        repo.save_batch([_stat("的")])
        before = service.export_snapshot()
        delta = snapshot_to_dict([_stat("打")], kind="delta")
        with pytest.raises(ValueError):
            service.restore_snapshot(delta)
        assert _stable_snapshot(service.export_snapshot()) == _stable_snapshot(before)

    def test_restore_invalid_writes_nothing(self, tmp_path):
        service, repo = _service_with_repo(tmp_path, "d.db")
        repo.save_batch([_stat("的")])
        before = service.export_snapshot()
        with pytest.raises(ValueError):
            service.restore_snapshot({"schema_version": 99, "entries": []})
        assert _stable_snapshot(service.export_snapshot()) == _stable_snapshot(before)

    def test_restore_empty_full_snapshot_clears_table(self, tmp_path):
        service, repo = _service_with_repo(tmp_path, "e.db")
        repo.save_batch([_stat("的"), _stat("打")])
        assert service.restore_snapshot(snapshot_to_dict([])) == {"restored": 0}
        assert repo.get_all() == []
        assert service.get_all() == {}

    def test_replace_all_direct(self, tmp_path):
        repo = SqliteCharStatsRepository(db_path=str(tmp_path / "f.db"))
        repo.init_db()
        repo.save_batch([_stat("的"), _stat("打")])
        repo.replace_all([_stat("字", count=7)])
        assert [s.char for s in repo.get_all()] == ["字"]
        assert [s.char for s in repo.get_dirty()] == ["字"]
        repo.replace_all([])
        assert repo.get_all() == []
        repo.close()


class TestCliSafety:
    def test_cli_dry_run_writes_nothing(self, tmp_path, capsys):
        db = str(tmp_path / "a.db")
        repo = SqliteCharStatsRepository(db_path=db)
        repo.init_db()
        repo.save_batch([_stat("的", count=10)])
        repo.close()
        snap = str(tmp_path / "snap.json")
        Path(snap).write_text(
            json.dumps(snapshot_to_dict([_stat("的", count=20), _stat("打")])),
            encoding="utf-8",
        )
        assert cli.main(["import", "--dry-run", "--file", snap, "--db", db]) == 0
        out = json.loads(capsys.readouterr().out)
        assert out["changed_chars"] == ["打", "的"] and out["changed"] == 1
        check = SqliteCharStatsRepository(db_path=db)
        check.init_db()
        assert _rows(check)["的"].char_count == 10
        assert "打" not in _rows(check)
        check.close()

    def test_cli_backup_then_restore_round_trip(self, tmp_path):
        db = str(tmp_path / "a.db")
        repo = SqliteCharStatsRepository(db_path=db)
        repo.init_db()
        repo.save_batch([_stat("的", count=10, errors=1)])
        repo.close()
        snap = str(tmp_path / "snap.json")
        Path(snap).write_text(
            json.dumps(snapshot_to_dict([_stat("的", count=999), _stat("错")])),
            encoding="utf-8",
        )
        backup = str(tmp_path / "backup.json")
        assert (
            cli.main(["import", "--file", snap, "--db", db, "--backup-to", backup]) == 0
        )
        # 备份即导入前全库：只有“的”且计数未被抬高。
        backup_payload = json.loads(Path(backup).read_text(encoding="utf-8"))
        assert backup_payload["kind"] == "full"
        assert [(e["ch"], e["charCount"]) for e in backup_payload["entries"]] == [
            ("的", 10)
        ]
        assert cli.main(["restore", "--file", backup, "--db", db]) == 0
        check = SqliteCharStatsRepository(db_path=db)
        check.init_db()
        rows = _rows(check)
        assert set(rows) == {"的"} and rows["的"].char_count == 10
        check.close()

    def test_cli_invalid_import_creates_no_backup(self, tmp_path):
        db = str(tmp_path / "b.db")
        bad = str(tmp_path / "bad.json")
        Path(bad).write_text('{"schema_version": 99, "entries": []}', encoding="utf-8")
        backup = str(tmp_path / "backup.json")
        assert (
            cli.main(["import", "--file", bad, "--db", db, "--backup-to", backup]) == 2
        )
        assert not Path(backup).exists()

    def test_cli_backup_write_failure_cancels_import(self, tmp_path):
        db = str(tmp_path / "c.db")
        repo = SqliteCharStatsRepository(db_path=db)
        repo.init_db()
        repo.save_batch([_stat("的", count=10)])
        repo.close()
        snap = str(tmp_path / "snap.json")
        Path(snap).write_text(
            json.dumps(snapshot_to_dict([_stat("的", count=999)])),
            encoding="utf-8",
        )
        # 备份路径指向一个目录：写备份失败，导入必须取消、库不变。
        backup_dir = tmp_path / "backup_dir"
        backup_dir.mkdir()
        assert (
            cli.main(
                ["import", "--file", snap, "--db", db, "--backup-to", str(backup_dir)]
            )
            == 2
        )
        check = SqliteCharStatsRepository(db_path=db)
        check.init_db()
        assert _rows(check)["的"].char_count == 10
        check.close()

    def test_cli_dry_run_with_backup_is_rejected(self, tmp_path):
        db = str(tmp_path / "d.db")
        snap = str(tmp_path / "snap.json")
        Path(snap).write_text(
            json.dumps(snapshot_to_dict([_stat("的")])), encoding="utf-8"
        )
        assert (
            cli.main(
                [
                    "import",
                    "--dry-run",
                    "--backup-to",
                    str(tmp_path / "b.json"),
                    "--file",
                    snap,
                    "--db",
                    db,
                ]
            )
            == 2
        )

    def test_cli_restore_rejects_delta_and_invalid(self, tmp_path):
        db = str(tmp_path / "e.db")
        repo = SqliteCharStatsRepository(db_path=db)
        repo.init_db()
        repo.save_batch([_stat("的")])
        repo.close()
        delta = str(tmp_path / "delta.json")
        Path(delta).write_text(
            json.dumps(snapshot_to_dict([_stat("打")], kind="delta")),
            encoding="utf-8",
        )
        assert cli.main(["restore", "--file", delta, "--db", db]) == 2
        bad = str(tmp_path / "bad.json")
        Path(bad).write_text('{"schema_version": 99, "entries": []}', encoding="utf-8")
        assert cli.main(["restore", "--file", bad, "--db", db]) == 2
        check = SqliteCharStatsRepository(db_path=db)
        check.init_db()
        assert [s.char for s in check.get_all()] == ["的"]
        check.close()
