"""Phase 6 完成宣告收口门禁（见 ADR-134）。

审计 Phase 6 的既定范围是否全部落地：part1 全量导出 / 导入合并、
part2 增量快照与同步水位、part3 导入安全网（干跑 / 备份 / 恢复），
并用两个真实 SQLite 库跑通整条闭环。不联网、不启动 UI。
服务与仓库构造方式与 test_char_stats_sync.py 一致，CLI 加载方式与
test_char_stats_delta_sync.py 一致。
"""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

from src.backend.domain.services import char_stats_sync as sync_mod
from src.backend.domain.services.char_stats_service import CharStatsService
from src.backend.integration.noop_char_stats_repository import (
    NoopCharStatsRepository,
)
from src.backend.integration.sqlite_char_stats_repository import (
    SqliteCharStatsRepository,
)
from src.backend.models.entity.char_stat import CharStat
from src.backend.ports.char_stats_repository import CharStatsRepository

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


def _read_adr(number: int) -> str:
    matches = sorted((REPO_ROOT / "docs" / "decisions").glob(f"{number}-*.md"))
    assert len(matches) == 1, f"ADR-{number} 必须恰有一篇"
    return matches[0].read_text(encoding="utf-8")


class TestAdrContinuity:
    def test_phase6_adrs_continuous_and_closure_exists(self):
        assert "离线快照同步" in _read_adr(131)
        assert "增量快照" in _read_adr(132)
        assert "导入安全网" in _read_adr(133)
        assert "Phase 6 完成宣告" in _read_adr(134)


class TestChainSurface:
    def test_pure_module_and_service_surface(self):
        assert callable(sync_mod.snapshot_to_dict)
        assert callable(sync_mod.snapshot_from_dict)
        assert callable(sync_mod.merge_stats)
        for method in (
            "export_snapshot",
            "export_delta_snapshot",
            "import_snapshot",
            "preview_import",
            "restore_snapshot",
        ):
            assert callable(getattr(CharStatsService, method)), method

    def test_repository_protocol_on_both_implementations(self):
        for cls in (SqliteCharStatsRepository, NoopCharStatsRepository):
            assert issubclass(cls, CharStatsRepository)
            for method in ("get_dirty", "mark_synced", "replace_all"):
                assert callable(getattr(cls, method)), (cls.__name__, method)

    def test_cli_subcommands_and_flags(self):
        parser = cli.build_parser()
        export = parser.parse_args(["export", "--db", "x.db", "--delta"])
        assert export.delta is True
        export_plain = parser.parse_args(["export", "--db", "x.db"])
        assert export_plain.delta is False
        dry = parser.parse_args(
            ["import", "--file", "s.json", "--db", "x.db", "--dry-run"]
        )
        assert dry.dry_run is True
        backup = parser.parse_args(
            ["import", "--file", "s.json", "--db", "x.db", "--backup-to", "b.json"]
        )
        assert backup.backup_to == "b.json"
        restore = parser.parse_args(["restore", "--file", "s.json", "--db", "x.db"])
        assert restore.command == "restore"


class TestClosedLoop:
    def test_full_export_import_and_idempotent_reimport(self, tmp_path):
        service_a, repo_a = _service_with_repo(tmp_path, "a.db")
        repo_a.save_batch([_stat("的", count=10), _stat("打", count=3)])
        full = service_a.export_snapshot()
        service_b, repo_b = _service_with_repo(tmp_path, "b.db")
        report = service_b.import_snapshot(full)
        assert report["imported"] == 2 and report["new"] == 2
        rows = _rows(repo_b)
        assert rows["的"].char_count == 10 and rows["打"].char_count == 3
        again = service_b.import_snapshot(full)
        assert again["new"] == 0 and again["changed"] == 0

    def test_delta_only_dirty_advances_watermark_and_repropagates(self, tmp_path):
        service_a, repo_a = _service_with_repo(tmp_path, "a.db")
        repo_a.save_batch([_stat("的", count=10), _stat("打", count=3)])
        first = service_a.export_delta_snapshot()
        assert {e["ch"] for e in first["entries"]} == {"的", "打"}
        repo_a.save_batch([_stat("的", count=20, errors=5)])
        delta = service_a.export_delta_snapshot()
        assert [e["ch"] for e in delta["entries"]] == ["的"]
        assert delta["kind"] == "delta"
        assert service_a.export_delta_snapshot()["entries"] == []
        service_b, repo_b = _service_with_repo(tmp_path, "b.db")
        service_b.import_snapshot(service_a.export_snapshot())
        service_b.import_snapshot(delta)
        assert _rows(repo_b)["的"].char_count == 20
        # 导入行经 save_batch 自动标脏：B 的增量导出可继续向第三台传播。
        propagated = service_b.export_delta_snapshot(mark_synced=False)
        assert "的" in {e["ch"] for e in propagated["entries"]}

    def test_preview_matches_real_import_and_writes_nothing(self, tmp_path):
        service, repo = _service_with_repo(tmp_path, "a.db")
        repo.save_batch([_stat("的", count=10)])
        before = service.export_snapshot()
        payload = sync_mod.snapshot_to_dict(
            [_stat("的", count=20, errors=5), _stat("打", count=3)]
        )
        preview = service.preview_import(payload)
        real = service.import_snapshot(payload)
        assert {k: preview[k] for k in ("imported", "new", "merged", "changed")} == {
            k: real[k] for k in ("imported", "new", "merged", "changed")
        }
        assert preview["changed_chars"] == ["打", "的"]
        service2, repo2 = _service_with_repo(tmp_path, "b.db")
        repo2.save_batch([_stat("的", count=10)])
        service2.preview_import(payload)
        # 干跑零写盘：只比条目（exported_at 时间戳每次导出都不同）。
        assert service2.export_snapshot()["entries"] == before["entries"]

    def test_cli_backup_restore_round_trip_and_delta_restore_rejected(self, tmp_path):
        db = str(tmp_path / "cli.db")
        repo = SqliteCharStatsRepository(db_path=db)
        repo.init_db()
        repo.save(_stat("的", count=10))
        repo.close()
        incoming = tmp_path / "incoming.json"
        incoming.write_text(
            json.dumps(
                sync_mod.snapshot_to_dict(
                    [_stat("的", count=30), _stat("打", count=3)]
                ),
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        backup = tmp_path / "backup.json"
        assert (
            cli.main(
                [
                    "import",
                    "--file",
                    str(incoming),
                    "--db",
                    db,
                    "--backup-to",
                    str(backup),
                ]
            )
            == 0
        )
        check = SqliteCharStatsRepository(db_path=db)
        check.init_db()
        assert _rows(check)["的"].char_count == 30
        check.close()
        assert cli.main(["restore", "--file", str(backup), "--db", db]) == 0
        check = SqliteCharStatsRepository(db_path=db)
        check.init_db()
        rows = _rows(check)
        check.close()
        assert rows["的"].char_count == 10 and "打" not in rows
        # 增量快照恢复在服务层与 CLI 层双双拒绝，且零写盘。
        service, repo_b = _service_with_repo(tmp_path, "svc.db")
        repo_b.save_batch([_stat("的", count=10)])
        delta = sync_mod.snapshot_to_dict([_stat("的", count=20)], kind="delta")
        with pytest.raises(ValueError):
            service.restore_snapshot(delta)
        assert _rows(repo_b)["的"].char_count == 10
        delta_file = tmp_path / "delta.json"
        delta_file.write_text(json.dumps(delta, ensure_ascii=False), encoding="utf-8")
        assert cli.main(["restore", "--file", str(delta_file), "--db", db]) == 2
        check = SqliteCharStatsRepository(db_path=db)
        check.init_db()
        assert _rows(check)["的"].char_count == 10
        check.close()

    def test_snapshot_format_invariants(self):
        payload = sync_mod.snapshot_to_dict([_stat("的"), _stat("打")])
        assert payload["schema_version"] == 1
        assert payload.get("kind", "full") == "full"
        assert [e["ch"] for e in payload["entries"]] == ["打", "的"]
        assert payload["entries"][0]["totalMs"] == 5000.0
        with pytest.raises(ValueError):
            sync_mod.snapshot_from_dict({**payload, "kind": "partial"})
        with pytest.raises(ValueError):
            sync_mod.snapshot_from_dict({**payload, "schema_version": 99})
