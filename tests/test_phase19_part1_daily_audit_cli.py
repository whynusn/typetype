"""CLI 按日审计视图补齐（Phase 19-part1，见 ADR-180）。

覆盖：新增 daily-import-receipts 子命令（空回执诚实空列表、
真实导入后回执恰 1 行且指纹与导入报告一致、重复导入 no-op
后回执仍恰 1 行、--out 写盘格式 indent=2 + 末尾换行且 stdout
为空、写盘失败返回码 2 且库状态不变），以及既有
daily-export-ledger 加 --out（写盘载荷与 stdout 载荷相同、
写盘失败返回码 2、旧的无 out 属性 Namespace 仍可调用）。
只读性：两路审计命令本身不写库、不记账、不改日行，
init_db 仅补建表。不联网、不启动 UI；QML / Adapter /
Bridge / Service / Repo 一行未动，载体格式、指纹算法、
加法合并语义、多设备水位与 52dazi 格式一律不动。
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

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "char_stats_sync.py"
ADR = REPO_ROOT / "docs" / "decisions" / "180-phase19-daily-audit-cli.md"

_spec = importlib.util.spec_from_file_location("char_stats_sync_cli_19", SCRIPT)
assert _spec is not None and _spec.loader is not None
cli = importlib.util.module_from_spec(_spec)
sys.modules["char_stats_sync_cli_19"] = cli
_spec.loader.exec_module(cli)


def _row() -> DailyCharStat:
    return DailyCharStat(
        day="2026-11-01",
        char="的",
        char_count=15,
        error_char_count=1,
        total_ms=3000.0,
        min_ms=150.0,
        max_ms=300.0,
    )


def _import_once(tmp_path: Path, capsys) -> dict:
    detail = tmp_path / "detail.json"
    detail.write_text(
        json.dumps(
            daily_detail_to_dict([_row()], "2026-11-01", "2026-11-01"),
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    assert (
        cli._cmd_daily_import(
            argparse.Namespace(
                file=str(detail), db=str(tmp_path / "s.db"), dry_run=False
            )
        )
        == 0
    )
    return json.loads(capsys.readouterr().out)


def _receipts(tmp_path: Path) -> list[dict]:
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / "s.db"))
    try:
        repo.init_db()
        return repo.list_daily_import_receipts()
    finally:
        repo.close()


class TestDailyImportReceiptsCli:
    def test_empty_receipts_is_honest_empty_list(self, tmp_path, capsys):
        assert (
            cli._cmd_daily_import_receipts(
                argparse.Namespace(db=str(tmp_path / "s.db"), out=None)
            )
            == 0
        )
        assert json.loads(capsys.readouterr().out) == {"entries": []}

    def test_real_import_creates_exactly_one_receipt(self, tmp_path, capsys):
        report = _import_once(tmp_path, capsys)
        assert report["applied_rows"] == 1
        assert len(report["fingerprint"]) == 64
        assert (
            cli._cmd_daily_import_receipts(
                argparse.Namespace(db=str(tmp_path / "s.db"), out=None)
            )
            == 0
        )
        printed = json.loads(capsys.readouterr().out)
        assert len(printed["entries"]) == 1
        entry = printed["entries"][0]
        assert entry["fingerprint"] == report["fingerprint"]
        assert entry["row_count"] == 1
        assert entry["imported_at"] != ""

    def test_repeat_import_noop_keeps_single_receipt(self, tmp_path, capsys):
        _import_once(tmp_path, capsys)
        _import_once(tmp_path, capsys)
        assert (
            cli._cmd_daily_import_receipts(
                argparse.Namespace(db=str(tmp_path / "s.db"), out=None)
            )
            == 0
        )
        printed = json.loads(capsys.readouterr().out)
        assert len(printed["entries"]) == 1

    def test_receipts_out_writes_indented_file_and_no_stdout(self, tmp_path, capsys):
        report = _import_once(tmp_path, capsys)
        out = tmp_path / "receipts.json"
        assert (
            cli._cmd_daily_import_receipts(
                argparse.Namespace(db=str(tmp_path / "s.db"), out=str(out))
            )
            == 0
        )
        assert capsys.readouterr().out == ""
        text = out.read_text(encoding="utf-8")
        assert text.endswith("\n")
        assert text.startswith('{\n  "entries"')
        assert json.loads(text)["entries"][0]["fingerprint"] == report["fingerprint"]

    def test_receipts_out_failure_returns_2_and_changes_nothing(self, tmp_path, capsys):
        bad_out = tmp_path / "no-such-dir" / "receipts.json"
        assert (
            cli._cmd_daily_import_receipts(
                argparse.Namespace(db=str(tmp_path / "s.db"), out=str(bad_out))
            )
            == 2
        )
        assert capsys.readouterr().out == ""
        assert _receipts(tmp_path) == []


class TestDailyExportLedgerOut:
    def _guarded_export(self, tmp_path: Path) -> None:
        repo = SqliteCharStatsRepository(db_path=str(tmp_path / "s.db"))
        try:
            repo.init_db()
            repo.add_daily_batch([_row()])
        finally:
            repo.close()
        out = tmp_path / "detail.json"
        assert (
            cli._cmd_daily_export(
                argparse.Namespace(
                    db=str(tmp_path / "s.db"),
                    out=str(out),
                    start="2026-11-01",
                    end="2026-11-01",
                    guarded=True,
                    allow_overlap=False,
                )
            )
            == 0
        )

    def test_ledger_out_writes_same_payload_as_stdout(self, tmp_path, capsys):
        self._guarded_export(tmp_path)
        out = tmp_path / "ledger.json"
        assert (
            cli._cmd_daily_export_ledger(
                argparse.Namespace(db=str(tmp_path / "s.db"), out=str(out))
            )
            == 0
        )
        assert capsys.readouterr().out == ""
        text = out.read_text(encoding="utf-8")
        assert text.endswith("\n")
        entries = json.loads(text)["entries"]
        assert len(entries) == 1
        assert entries[0]["start_day"] == "2026-11-01"
        assert entries[0]["end_day"] == "2026-11-01"

    def test_ledger_out_failure_returns_2(self, tmp_path, capsys):
        self._guarded_export(tmp_path)
        bad_out = tmp_path / "no-such-dir" / "ledger.json"
        assert (
            cli._cmd_daily_export_ledger(
                argparse.Namespace(db=str(tmp_path / "s.db"), out=str(bad_out))
            )
            == 2
        )
        assert capsys.readouterr().out == ""

    def test_ledger_without_out_attribute_still_works(self, tmp_path, capsys):
        self._guarded_export(tmp_path)
        # 旧调用形态（Phase 12 测试同款）：Namespace 只有 db。
        assert (
            cli._cmd_daily_export_ledger(argparse.Namespace(db=str(tmp_path / "s.db")))
            == 0
        )
        assert len(json.loads(capsys.readouterr().out)["entries"]) == 1


class TestParserWiring:
    def test_both_audit_commands_parse(self):
        parser = cli.build_parser()
        receipts = parser.parse_args(
            ["daily-import-receipts", "--db", "x.db", "--out", "r.json"]
        )
        assert receipts.func is cli._cmd_daily_import_receipts
        assert receipts.out == "r.json"
        ledger = parser.parse_args(
            ["daily-export-ledger", "--db", "x.db", "--out", "l.json"]
        )
        assert ledger.func is cli._cmd_daily_export_ledger
        assert ledger.out == "l.json"


class TestAdrExists:
    def test_adr_180_exists(self):
        assert ADR.exists()
