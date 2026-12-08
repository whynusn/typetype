"""Phase 20 完成宣告收口门禁（见 ADR-183）。

审计 Phase 20 的既定范围是否全部落地：Phase 20 只有 part1
（ADR-182：restore / daily-import 加 --backup-to、新增
daily-restore 与仓库 replace_daily_range）。本轮不新增任何
统计口径、载体格式、合并语义与界面组件：收口门禁经 CLI
在真实 SQLite 库上跑通源库按日导出 → 目标库带备份导入 →
备份恢复区间 → 回执与账本不动 → 重导仍被回执挡的完整
闭环，外加全量快照 restore 带备份 → 备份本身可再恢复的
闭环，以及备份写失败、非法恢复载体、干跑与备份冲突的
失败隔离，证明 Phase 20 至此完成。恢复只改日行本身，
不删除导入事实——不得把恢复说成“撤销导入”；多设备水位
同步与 52dazi 官方格式一律不动。不联网、不启动 UI。

编号说明：Phase 20 的 ADR 是连续的——182（part1），本收口为 183。
"""

import argparse
import importlib.util
import json
import sys
from pathlib import Path

from src.backend.domain.services.char_daily_transfer import daily_detail_to_dict
from src.backend.integration.sqlite_char_stats_repository import (
    SqliteCharStatsRepository,
)
from src.backend.models.entity.char_daily_stat import DailyCharStat
from src.backend.models.entity.char_stat import CharStat

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "char_stats_sync.py"

_spec = importlib.util.spec_from_file_location("char_stats_sync_cli_20c", SCRIPT)
assert _spec is not None and _spec.loader is not None
cli = importlib.util.module_from_spec(_spec)
sys.modules["char_stats_sync_cli_20c"] = cli
_spec.loader.exec_module(cli)


def _row(day, char, count, errors=0, total=1000.0, min_ms=100.0, max_ms=200.0):
    return DailyCharStat(
        day=day,
        char=char,
        char_count=count,
        error_char_count=errors,
        total_ms=total,
        min_ms=min_ms,
        max_ms=max_ms,
    )


def _seed_daily(db: str, rows: list[DailyCharStat]) -> None:
    repo = SqliteCharStatsRepository(db_path=db)
    try:
        repo.init_db()
        repo.add_daily_batch(rows)
    finally:
        repo.close()


def _daily(db: str, start: str, end: str) -> list[DailyCharStat]:
    repo = SqliteCharStatsRepository(db_path=db)
    try:
        repo.init_db()
        return repo.get_daily_range(start, end)
    finally:
        repo.close()


def _receipts(db: str) -> list[dict]:
    repo = SqliteCharStatsRepository(db_path=db)
    try:
        repo.init_db()
        return repo.list_daily_import_receipts()
    finally:
        repo.close()


def _ledger(db: str) -> list[dict]:
    repo = SqliteCharStatsRepository(db_path=db)
    try:
        repo.init_db()
        return repo.list_daily_export_ledger()
    finally:
        repo.close()


def _cli_json(capsys, func, namespace: argparse.Namespace) -> dict:
    assert func(namespace) == 0
    return json.loads(capsys.readouterr().out)


def _read_adr(number: int) -> str:
    matches = sorted((REPO_ROOT / "docs" / "decisions").glob(f"{number}-*.md"))
    assert len(matches) == 1, f"ADR-{number} 必须恰有一篇"
    return matches[0].read_text(encoding="utf-8")


class TestPhase20Adrs:
    def test_part_adr_and_closure_adr_exist(self) -> None:
        for number, keyword in (
            (182, "daily-restore"),
            (183, "完成"),
        ):
            text = _read_adr(number)
            assert keyword in text, f"ADR-{number} 应立项 {keyword}"

    def test_closure_adr_states_boundaries(self) -> None:
        text = _read_adr(183)
        assert "恢复不是撤销导入" in text
        assert "多设备水位同步" in text
        assert "52dazi" in text
        assert "daily-restore" in text
        assert "--backup-to" in text


class TestCliBackupRestoreLoop:
    def test_daily_export_import_backup_restore_reimport_loop(
        self, tmp_path: Path, capsys
    ) -> None:
        src_db = str(tmp_path / "src.db")
        dst_db = str(tmp_path / "dst.db")
        _seed_daily(src_db, [_row("2026-11-01", "的", 3)])
        _seed_daily(
            dst_db,
            [
                _row("2026-11-01", "的", 10),
                _row("2026-11-02", "的", 5),
            ],
        )
        # 源库按日导出（非守卫，不记账）得到明细载体。
        detail = tmp_path / "detail.json"
        assert (
            cli._cmd_daily_export(
                argparse.Namespace(
                    db=src_db,
                    out=str(detail),
                    start="2026-11-01",
                    end="2026-11-01",
                    guarded=False,
                    allow_overlap=False,
                )
            )
            == 0
        )
        detail_payload = json.loads(detail.read_text(encoding="utf-8"))
        assert detail_payload["kind"] == "daily-detail"
        assert len(detail_payload["entries"]) == 1
        assert detail_payload["entries"][0]["charCount"] == 3

        # 目标库带备份导入：区间合并 10 + 3 = 13，区间外不动。
        backup = tmp_path / "backup.json"
        report = _cli_json(
            capsys,
            cli._cmd_daily_import,
            argparse.Namespace(
                file=str(detail),
                db=dst_db,
                dry_run=False,
                backup_to=str(backup),
            ),
        )
        assert report["already_imported"] is False
        assert report["applied_rows"] == 1
        assert _daily(dst_db, "2026-11-01", "2026-11-01")[0].char_count == 13
        assert _daily(dst_db, "2026-11-02", "2026-11-02")[0].char_count == 5
        backup_text = backup.read_text(encoding="utf-8")
        assert backup_text.endswith("\n")
        backup_payload = json.loads(backup_text)
        assert backup_payload["kind"] == "daily-detail"
        assert backup_payload["start_day"] == "2026-11-01"
        assert backup_payload["end_day"] == "2026-11-01"
        assert len(backup_payload["entries"]) == 1
        assert backup_payload["entries"][0]["charCount"] == 10
        assert len(_receipts(dst_db)) == 1
        assert _ledger(dst_db) == []

        # 用备份恢复区间：日行回到导入前 10，区间外不动，回执与账本不动。
        restore_report = _cli_json(
            capsys,
            cli._cmd_daily_restore,
            argparse.Namespace(file=str(backup), db=dst_db),
        )
        assert restore_report["restored"] == 1
        assert restore_report["start_day"] == "2026-11-01"
        assert _daily(dst_db, "2026-11-01", "2026-11-01")[0].char_count == 10
        assert _daily(dst_db, "2026-11-02", "2026-11-02")[0].char_count == 5
        assert len(_receipts(dst_db)) == 1
        assert _ledger(dst_db) == []

        # 恢复不是撤销导入：重导同一文件仍被回执挡为 no-op，区间保持 10。
        report2 = _cli_json(
            capsys,
            cli._cmd_daily_import,
            argparse.Namespace(
                file=str(detail), db=dst_db, dry_run=False, backup_to=None
            ),
        )
        assert report2["already_imported"] is True
        assert report2["applied_rows"] == 0
        assert _daily(dst_db, "2026-11-01", "2026-11-01")[0].char_count == 10
        assert len(_receipts(dst_db)) == 1

    def test_full_snapshot_restore_backup_is_restorable(
        self, tmp_path: Path, capsys
    ) -> None:
        db = str(tmp_path / "s.db")
        repo = SqliteCharStatsRepository(db_path=db)
        try:
            repo.init_db()
            repo.save(CharStat(char="的", char_count=7, total_ms=2100.0))
        finally:
            repo.close()
        snap = tmp_path / "new.json"
        snap.write_text(
            json.dumps(
                {
                    "kind": "full",
                    "schema_version": 1,
                    "entries": [
                        {
                            "ch": "是",
                            "charCount": 3,
                            "errorCharCount": 0,
                            "totalMs": 900.0,
                            "minMs": 100.0,
                            "maxMs": 300.0,
                            "lastSeen": "",
                        }
                    ],
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        backup = tmp_path / "backup.json"
        assert (
            cli._cmd_restore(
                argparse.Namespace(file=str(snap), db=db, backup_to=str(backup))
            )
            == 0
        )
        capsys.readouterr()
        backup_text = backup.read_text(encoding="utf-8")
        assert backup_text.endswith("\n")
        backup_payload = json.loads(backup_text)
        assert backup_payload["kind"] == "full"
        assert backup_payload["entries"][0]["ch"] == "的"
        assert backup_payload["entries"][0]["charCount"] == 7
        # 备份本身可作 restore 输入：写回全新库即还原备份前状态。
        fresh = str(tmp_path / "fresh.db")
        assert (
            cli._cmd_restore(
                argparse.Namespace(file=str(backup), db=fresh, backup_to=None)
            )
            == 0
        )
        capsys.readouterr()
        repo = SqliteCharStatsRepository(db_path=fresh)
        try:
            repo.init_db()
            rows = repo.get_all()
        finally:
            repo.close()
        assert len(rows) == 1 and rows[0].char_count == 7

    def test_failure_isolation_for_backup_and_restore(
        self, tmp_path: Path, capsys
    ) -> None:
        # restore 备份写失败取消恢复，库严格不变。
        db = str(tmp_path / "s.db")
        repo = SqliteCharStatsRepository(db_path=db)
        try:
            repo.init_db()
            repo.save(CharStat(char="的", char_count=7, total_ms=2100.0))
        finally:
            repo.close()
        snap = tmp_path / "new.json"
        snap.write_text(
            json.dumps({"kind": "full", "schema_version": 1, "entries": []}),
            encoding="utf-8",
        )
        assert (
            cli._cmd_restore(
                argparse.Namespace(
                    file=str(snap),
                    db=db,
                    backup_to=str(tmp_path / "no-such-dir" / "b.json"),
                )
            )
            == 2
        )
        repo = SqliteCharStatsRepository(db_path=db)
        try:
            repo.init_db()
            rows = repo.get_all()
        finally:
            repo.close()
        assert len(rows) == 1 and rows[0].char_count == 7

        # daily-import 备份写失败取消导入，库与回执严格不变。
        daily_db = str(tmp_path / "d.db")
        _seed_daily(daily_db, [_row("2026-11-01", "的", 10)])
        detail = tmp_path / "detail.json"
        detail.write_text(
            json.dumps(
                daily_detail_to_dict(
                    [_row("2026-11-01", "的", 3)],
                    "2026-11-01",
                    "2026-11-01",
                ),
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        assert (
            cli._cmd_daily_import(
                argparse.Namespace(
                    file=str(detail),
                    db=daily_db,
                    dry_run=False,
                    backup_to=str(tmp_path / "no-such-dir" / "b.json"),
                )
            )
            == 2
        )
        assert _daily(daily_db, "2026-11-01", "2026-11-01")[0].char_count == 10
        assert _receipts(daily_db) == []

        # 干跑与备份冲突：返回码 2，不写备份、不写库。
        backup = tmp_path / "conflict.json"
        assert (
            cli._cmd_daily_import(
                argparse.Namespace(
                    file=str(detail),
                    db=daily_db,
                    dry_run=True,
                    backup_to=str(backup),
                )
            )
            == 2
        )
        assert not backup.exists()
        assert _daily(daily_db, "2026-11-01", "2026-11-01")[0].char_count == 10

        # 非法恢复载体零写盘。
        bad = tmp_path / "bad.json"
        bad.write_text('{"kind": "daily-detail", "entries": []}', encoding="utf-8")
        assert (
            cli._cmd_daily_restore(argparse.Namespace(file=str(bad), db=daily_db)) == 2
        )
        assert _daily(daily_db, "2026-11-01", "2026-11-01")[0].char_count == 10

        # 旧无 backup_to 属性的 restore Namespace 仍可调用。
        assert cli._cmd_restore(argparse.Namespace(file=str(snap), db=db)) == 0


class TestParserWiringAndStaticContract:
    def test_parser_wiring(self) -> None:
        parser = cli.build_parser()
        args = parser.parse_args(
            ["restore", "--file", "a.json", "--backup-to", "b.json"]
        )
        assert args.backup_to == "b.json"
        assert args.func is cli._cmd_restore
        args = parser.parse_args(
            ["daily-import", "--file", "a.json", "--backup-to", "b.json"]
        )
        assert args.backup_to == "b.json"
        assert args.func is cli._cmd_daily_import
        args = parser.parse_args(["daily-restore", "--file", "a.json", "--db", "x.db"])
        assert args.func is cli._cmd_daily_restore
        assert args.db == "x.db"

    def test_script_static_contract(self) -> None:
        text = SCRIPT.read_text(encoding="utf-8")
        assert "daily-restore" in text
        assert "def _cmd_daily_restore" in text
        assert "replace_daily_range" in text
        assert "from PySide6" not in text
        assert "import PySide6" not in text
