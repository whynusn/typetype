"""Phase 19 完成宣告收口门禁（见 ADR-181）。

审计 Phase 19 的既定范围是否全部落地：Phase 19 只有 part1
（ADR-180：新增 daily-import-receipts 子命令，既有
daily-export-ledger 加 --out，两路共用 _emit_audit_payload，
stdout 紧凑 JSON、写盘 indent=2 + 末尾换行，写盘失败返回码
2 且不改库，旧无 out 属性 Namespace 仍可调用）。本轮不新增
任何统计口径、载体格式、导入判定与界面组件：收口门禁经 CLI
在真实 SQLite 库上跑通源库播种 → 守卫导出 → 账本查看 →
跨库导入 → 回执查看 → 两路 --out 写盘 → 重复读取与重复
导入后状态不变的完整闭环，证明同一指纹贯穿账本、导入报告
与回执三方、CLI 条目与 Service 条目逐项一致、两路写盘与
失败隔离、空库诚实视图，且 QML / Adapter / Bridge / Service /
Repo 零改动（本轮生产代码零改动）。不联网、不启动 UI。

编号说明：Phase 19 的 ADR 是连续的——180（part1），本收口为 181。
"""

import argparse
import importlib.util
import json
import sys
from pathlib import Path

from src.backend.domain.services.char_stats_service import CharStatsService
from src.backend.integration.sqlite_char_stats_repository import (
    SqliteCharStatsRepository,
)
from src.backend.models.entity.char_daily_stat import DailyCharStat

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "char_stats_sync.py"

_spec = importlib.util.spec_from_file_location("char_stats_sync_cli_19c", SCRIPT)
assert _spec is not None and _spec.loader is not None
cli = importlib.util.module_from_spec(_spec)
sys.modules["char_stats_sync_cli_19c"] = cli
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


def _read_adr(number: int) -> str:
    matches = sorted((REPO_ROOT / "docs" / "decisions").glob(f"{number}-*.md"))
    assert len(matches) == 1, f"ADR-{number} 必须恰有一篇"
    return matches[0].read_text(encoding="utf-8")


def _seed_and_guarded_export(tmp_path: Path) -> Path:
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / "s.db"))
    try:
        repo.init_db()
        repo.add_daily_batch([_row()])
    finally:
        repo.close()
    detail = tmp_path / "detail.json"
    assert (
        cli._cmd_daily_export(
            argparse.Namespace(
                db=str(tmp_path / "s.db"),
                out=str(detail),
                start="2026-11-01",
                end="2026-11-01",
                guarded=True,
                allow_overlap=False,
            )
        )
        == 0
    )
    return detail


def _cli_json(capsys, func, namespace: argparse.Namespace) -> tuple[int, dict]:
    assert func(namespace) == 0
    return 0, json.loads(capsys.readouterr().out)


def _cli_stdout(capsys, func, namespace: argparse.Namespace) -> tuple[int, str]:
    rc = func(namespace)
    return rc, capsys.readouterr().out


class TestPhase19Adrs:
    def test_part_adr_and_closure_adr_exist(self) -> None:
        for number, keyword in (
            (180, "daily-import-receipts"),
            (181, "完成"),
        ):
            text = _read_adr(number)
            assert keyword in text, f"ADR-{number} 应立项 {keyword}"

    def test_closure_adr_states_read_only_and_not_water_level(self) -> None:
        text = _read_adr(181)
        assert "只读" in text
        assert "多设备水位同步" in text
        assert "不得把回执说成" in text
        assert "52dazi" in text
        assert "daily-import-receipts" in text
        assert "daily-export-ledger" in text


class TestCliAuditLoop:
    def test_full_loop_one_fingerprint_across_ledger_report_receipt(
        self, tmp_path: Path, capsys
    ) -> None:
        detail = _seed_and_guarded_export(tmp_path)
        _, ledger = _cli_json(
            capsys,
            cli._cmd_daily_export_ledger,
            argparse.Namespace(db=str(tmp_path / "s.db"), out=None),
        )
        assert len(ledger["entries"]) == 1
        ledger_entry = ledger["entries"][0]
        assert ledger_entry["start_day"] == "2026-11-01"
        assert ledger_entry["end_day"] == "2026-11-01"
        assert ledger_entry["row_count"] == 1
        assert len(ledger_entry["fingerprint"]) == 64

        _, report = _cli_json(
            capsys,
            cli._cmd_daily_import,
            argparse.Namespace(
                file=str(detail), db=str(tmp_path / "d.db"), dry_run=False
            ),
        )
        assert report["applied_rows"] == 1
        assert report["fingerprint"] == ledger_entry["fingerprint"]

        _, receipts = _cli_json(
            capsys,
            cli._cmd_daily_import_receipts,
            argparse.Namespace(db=str(tmp_path / "d.db"), out=None),
        )
        assert len(receipts["entries"]) == 1
        receipt = receipts["entries"][0]
        assert receipt["fingerprint"] == report["fingerprint"]
        assert receipt["row_count"] == 1
        assert receipt["imported_at"] != ""
        assert len(receipt["fingerprint"]) == 64

        # 两路 --out 写盘载荷与 stdout 载荷相同、格式同款、写盘时 stdout 为空。
        ledger_out = tmp_path / "ledger.json"
        rc, stdout = _cli_stdout(
            capsys,
            cli._cmd_daily_export_ledger,
            argparse.Namespace(db=str(tmp_path / "s.db"), out=str(ledger_out)),
        )
        assert rc == 0 and stdout == ""
        ledger_text = ledger_out.read_text(encoding="utf-8")
        assert ledger_text.endswith("\n") and ledger_text.startswith('{\n  "entries"')
        assert json.loads(ledger_text) == ledger
        receipts_out = tmp_path / "receipts.json"
        rc, stdout = _cli_stdout(
            capsys,
            cli._cmd_daily_import_receipts,
            argparse.Namespace(db=str(tmp_path / "d.db"), out=str(receipts_out)),
        )
        assert rc == 0 and stdout == ""
        receipts_text = receipts_out.read_text(encoding="utf-8")
        assert receipts_text.endswith("\n")
        assert receipts_text.startswith('{\n  "entries"')
        assert json.loads(receipts_text) == receipts

        # 重复读取与重复导入 no-op 后状态不变，再写盘仍为同一载荷。
        _, ledger2 = _cli_json(
            capsys,
            cli._cmd_daily_export_ledger,
            argparse.Namespace(db=str(tmp_path / "s.db"), out=None),
        )
        _, receipts2 = _cli_json(
            capsys,
            cli._cmd_daily_import_receipts,
            argparse.Namespace(db=str(tmp_path / "d.db"), out=None),
        )
        assert ledger2 == ledger and receipts2 == receipts
        _, report2 = _cli_json(
            capsys,
            cli._cmd_daily_import,
            argparse.Namespace(
                file=str(detail), db=str(tmp_path / "d.db"), dry_run=False
            ),
        )
        assert report2["already_imported"] is True
        assert report2["applied_rows"] == 0
        _, receipts3 = _cli_json(
            capsys,
            cli._cmd_daily_import_receipts,
            argparse.Namespace(db=str(tmp_path / "d.db"), out=None),
        )
        assert receipts3 == receipts
        assert json.loads(ledger_out.read_text(encoding="utf-8")) == ledger
        assert json.loads(receipts_out.read_text(encoding="utf-8")) == receipts

    def test_cli_entries_match_service_entries_without_outer_flag(
        self, tmp_path: Path, capsys
    ) -> None:
        detail = _seed_and_guarded_export(tmp_path)
        _cli_json(
            capsys,
            cli._cmd_daily_import,
            argparse.Namespace(
                file=str(detail), db=str(tmp_path / "d.db"), dry_run=False
            ),
        )
        _, ledger = _cli_json(
            capsys,
            cli._cmd_daily_export_ledger,
            argparse.Namespace(db=str(tmp_path / "s.db"), out=None),
        )
        _, receipts = _cli_json(
            capsys,
            cli._cmd_daily_import_receipts,
            argparse.Namespace(db=str(tmp_path / "d.db"), out=None),
        )
        # CLI 载荷只有 entries 一个外层键；Service 载荷外层另含支持标记。
        assert set(ledger) == {"entries"} and set(receipts) == {"entries"}
        src = CharStatsService(
            repository=SqliteCharStatsRepository(db_path=str(tmp_path / "s.db"))
        )
        dst = CharStatsService(
            repository=SqliteCharStatsRepository(db_path=str(tmp_path / "d.db"))
        )
        src_view = src.list_daily_export_ledger()
        dst_view = dst.list_daily_import_receipts()
        assert src_view["ledger_supported"] is True
        assert dst_view["receipt_supported"] is True
        assert src_view["entries"] == ledger["entries"]
        assert dst_view["entries"] == receipts["entries"]

    def test_empty_databases_are_honest_empty_on_stdout_and_out(
        self, tmp_path: Path, capsys
    ) -> None:
        for func, db, out_name in (
            (cli._cmd_daily_export_ledger, "e1.db", "ledger.json"),
            (cli._cmd_daily_import_receipts, "e2.db", "receipts.json"),
        ):
            _, payload = _cli_json(
                capsys, func, argparse.Namespace(db=str(tmp_path / db), out=None)
            )
            assert payload == {"entries": []}
            out = tmp_path / out_name
            rc, stdout = _cli_stdout(
                capsys, func, argparse.Namespace(db=str(tmp_path / db), out=str(out))
            )
            assert rc == 0 and stdout == ""
            text = out.read_text(encoding="utf-8")
            assert text.endswith("\n") and json.loads(text) == {"entries": []}

    def test_out_failure_returns_2_and_changes_nothing(
        self, tmp_path: Path, capsys
    ) -> None:
        detail = _seed_and_guarded_export(tmp_path)
        _cli_json(
            capsys,
            cli._cmd_daily_import,
            argparse.Namespace(
                file=str(detail), db=str(tmp_path / "d.db"), dry_run=False
            ),
        )
        for func, db in (
            (cli._cmd_daily_export_ledger, "s.db"),
            (cli._cmd_daily_import_receipts, "d.db"),
        ):
            _, before = _cli_json(
                capsys, func, argparse.Namespace(db=str(tmp_path / db), out=None)
            )
            rc, stdout = _cli_stdout(
                capsys,
                func,
                argparse.Namespace(
                    db=str(tmp_path / db),
                    out=str(tmp_path / "no-such-dir" / "x.json"),
                ),
            )
            assert rc == 2 and stdout == ""
            _, after = _cli_json(
                capsys, func, argparse.Namespace(db=str(tmp_path / db), out=None)
            )
            assert after == before


class TestParserAndStaticContract:
    def test_both_audit_commands_parse_and_old_ledger_namespace_works(
        self, tmp_path: Path, capsys
    ) -> None:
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
        _seed_and_guarded_export(tmp_path)
        assert (
            cli._cmd_daily_export_ledger(argparse.Namespace(db=str(tmp_path / "s.db")))
            == 0
        )
        assert len(json.loads(capsys.readouterr().out)["entries"]) == 1

    def test_audit_output_shared_and_script_has_no_qt(self) -> None:
        text = SCRIPT.read_text(encoding="utf-8")
        assert "def _emit_audit_payload" in text
        # 定义 1 处 + 两路命令各调用 1 处。
        assert text.count("_emit_audit_payload") >= 3
        assert "daily-import-receipts" in text
        assert "daily-export-ledger" in text
        assert "PySide" not in text and "PyQt" not in text
