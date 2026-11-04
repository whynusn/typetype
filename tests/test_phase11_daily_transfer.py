"""按日明细离线传输（Phase 11-part1，见 ADR-162）。

覆盖：载体往返（totalMs 不丢、按 (day, ch) 排序）、严格校验
（非法整包拒绝、区间外条目拒绝）、指纹与区间 / 导出时间无关、
加法合并（计数与耗时相加、min 忽略 0 取最小、max 取最大）与
重复文件回执（第二次导入为 no-op、库严格不变）、预览不写盘、
CLI daily-export / daily-import（含非法文件零写盘、干跑不写盘）。
不联网、不启动 UI；QML 入口属后续候选，本轮不测 QML。
"""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

from src.backend.domain.services.char_daily_transfer import (
    daily_detail_fingerprint,
    daily_detail_from_dict,
    daily_detail_to_dict,
    merge_daily_rows,
)
from src.backend.domain.services.char_stats_service import CharStatsService
from src.backend.integration.sqlite_char_stats_repository import (
    SqliteCharStatsRepository,
)
from src.backend.models.entity.char_daily_stat import DailyCharStat

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "char_stats_sync.py"
ADR = REPO_ROOT / "docs" / "decisions" / "162-phase11-daily-detail-transfer.md"

_spec = importlib.util.spec_from_file_location("char_stats_sync_cli_11", SCRIPT)
assert _spec is not None and _spec.loader is not None
cli = importlib.util.module_from_spec(_spec)
sys.modules["char_stats_sync_cli_11"] = cli
_spec.loader.exec_module(cli)


def _row(
    day: str,
    char: str,
    count: int = 10,
    errors: int = 1,
    total_ms: float = 2500.0,
    min_ms: float = 200.0,
    max_ms: float = 300.0,
) -> DailyCharStat:
    return DailyCharStat(
        day=day,
        char=char,
        char_count=count,
        error_char_count=errors,
        total_ms=total_ms,
        min_ms=min_ms,
        max_ms=max_ms,
    )


def _service(tmp_path: Path, name: str) -> CharStatsService:
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / name))
    return CharStatsService(repository=repo)


def _seed_repo(tmp_path: Path, name: str, rows: list[DailyCharStat]) -> None:
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / name))
    try:
        repo.init_db()
        repo.add_daily_batch(rows)
    finally:
        repo.close()


class TestDailyDetailFormat:
    def test_round_trip_sorted_and_total_ms_preserved(self):
        rows = [_row("2026-10-02", "是"), _row("2026-10-01", "的")]
        payload = daily_detail_to_dict(rows, "2026-10-01", "2026-10-02")
        assert payload["kind"] == "daily-detail"
        assert payload["schema_version"] == 1
        assert [(e["day"], e["ch"]) for e in payload["entries"]] == [
            ("2026-10-01", "的"),
            ("2026-10-02", "是"),
        ]
        back = daily_detail_from_dict(payload)
        assert back == sorted(rows, key=lambda r: (r.day, r.char))
        # to_dict() 各值均为取整 1 位的展示值（Phase 45-part1 起含
        # totalMs，但仍为取整值）：明细载体必须用原始字段，
        # 否则往返后求和失真。
        assert back[0].total_ms == 2500.0

    def test_empty_range_round_trips(self):
        payload = daily_detail_to_dict([], "2026-10-01", "2026-10-31")
        assert daily_detail_from_dict(payload) == []
        assert payload["entries"] == []

    def test_unknown_keys_ignored_for_forward_compat(self):
        payload = daily_detail_to_dict(
            [_row("2026-10-01", "的")], "2026-10-01", "2026-10-01"
        )
        payload["future_field"] = True
        payload["entries"][0]["future_key"] = 1
        assert daily_detail_from_dict(payload) == [_row("2026-10-01", "的")]

    @pytest.mark.parametrize(
        "mutate",
        [
            lambda p: p.update(kind="daily"),
            lambda p: p.update(schema_version=2),
            lambda p: p.update(start_day="2026-10-02"),
            lambda p: p.update(end_day="2026-09-30"),
            lambda p: p["entries"].append(
                {
                    "day": "2026-10-01",
                    "ch": "的",
                    "charCount": 1,
                    "errorCharCount": 0,
                    "totalMs": 100.0,
                    "minMs": 100.0,
                    "maxMs": 100.0,
                }
            ),
            lambda p: p["entries"].append(
                {
                    "day": "2026-10-05",
                    "ch": "是",
                    "charCount": 1,
                    "errorCharCount": 0,
                    "totalMs": 100.0,
                    "minMs": 100.0,
                    "maxMs": 100.0,
                }
            ),
            lambda p: p["entries"][0].update(errorCharCount=99),
            lambda p: p["entries"][0].update(charCount=True),
            lambda p: p["entries"][0].update(totalMs=-1.0),
            lambda p: p["entries"][0].update(minMs=500.0, maxMs=100.0),
            lambda p: p["entries"][0].pop("totalMs"),
            lambda p: p.update(entries="not-a-list"),
        ],
    )
    def test_invalid_payload_rejected_whole(self, mutate):
        payload = daily_detail_to_dict(
            [_row("2026-10-01", "的")], "2026-10-01", "2026-10-01"
        )
        mutate(payload)
        with pytest.raises(ValueError):
            daily_detail_from_dict(payload)

    def test_fingerprint_ignores_order_range_and_export_time(self):
        rows = [_row("2026-10-01", "的"), _row("2026-10-02", "是")]
        payload_a = daily_detail_to_dict(rows, "2026-10-01", "2026-10-02")
        payload_b = daily_detail_to_dict(
            list(reversed(rows)),
            "2026-09-01",
            "2026-12-31",
            exported_at="2030-01-01 00:00:00",
        )
        assert daily_detail_fingerprint(
            daily_detail_from_dict(payload_a)
        ) == daily_detail_fingerprint(daily_detail_from_dict(payload_b))

    def test_fingerprint_changes_when_a_count_changes(self):
        rows = [_row("2026-10-01", "的")]
        changed = [_row("2026-10-01", "的", count=11)]
        assert daily_detail_fingerprint(rows) != daily_detail_fingerprint(changed)


class TestDailyDetailMerge:
    def test_merge_sums_not_max(self):
        existing = [
            _row(
                "2026-10-01",
                "的",
                count=5,
                errors=0,
                total_ms=1000.0,
                min_ms=150.0,
                max_ms=250.0,
            )
        ]
        incoming = [_row("2026-10-01", "的"), _row("2026-10-01", "是", count=4)]
        affected, report = merge_daily_rows(existing, incoming)
        # changed 只计已存在行合并后字段确实变化的行（与累计快照
        # merge_stats 同款口径）；新增行另计 new，不重复计入 changed。
        assert report == {"imported": 2, "new": 1, "merged": 1, "changed": 1}
        merged = {(r.day, r.char): r for r in affected}
        row = merged[("2026-10-01", "的")]
        assert (row.char_count, row.error_char_count, row.total_ms) == (15, 1, 3500.0)
        assert (row.min_ms, row.max_ms) == (150.0, 300.0)
        # 入参对象不得被改动：merge 只算不写库。
        assert existing[0].char_count == 5

    def test_merge_ignores_zero_min(self):
        existing = [_row("2026-10-01", "的", min_ms=0.0, max_ms=0.0)]
        incoming = [_row("2026-10-01", "的", min_ms=180.0, max_ms=260.0)]
        affected, _ = merge_daily_rows(existing, incoming)
        assert (affected[0].min_ms, affected[0].max_ms) == (180.0, 260.0)


class TestServiceDailyTransfer:
    def test_export_import_sums_and_duplicate_is_noop(self, tmp_path: Path):
        _seed_repo(
            tmp_path,
            "a.db",
            [_row("2026-10-01", "的"), _row("2026-10-01", "是", count=4)],
        )
        _seed_repo(
            tmp_path,
            "b.db",
            [
                _row(
                    "2026-10-01",
                    "的",
                    count=5,
                    errors=0,
                    total_ms=1000.0,
                    min_ms=150.0,
                    max_ms=250.0,
                )
            ],
        )
        service_a = _service(tmp_path, "a.db")
        payload = service_a.export_daily_detail("2026-10-01", "2026-10-01")
        service_b = _service(tmp_path, "b.db")
        preview = service_b.preview_daily_import(payload)
        assert preview["new"] == 1 and preview["merged"] == 1
        # changed 只计已存在行的变化（的 5→15 次），新增行另计 new；
        # changed_rows 则列出全部将变化的行（含新增），与累计快照
        # preview_import 的 changed_chars 口径一致。
        assert preview["changed"] == 1 and preview["already_imported"] is False
        # 预览不写盘：预览前后 B 库总量不变。
        before = service_b.daily_totals("2026-10-01", "2026-10-01")
        assert service_b.preview_daily_import(payload)["changed_rows"] == [
            "2026-10-01:是",
            "2026-10-01:的",
        ]
        assert service_b.daily_totals("2026-10-01", "2026-10-01") == before
        report = service_b.import_daily_detail(payload)
        assert report["already_imported"] is False
        assert report["applied_rows"] == 2 and report["receipt_guarded"] is True
        totals = service_b.daily_totals("2026-10-01", "2026-10-01")
        assert totals[0]["total_keystrokes"] == 19
        assert totals[0]["total_errors"] == 2
        # 榜单由求和后的日行还原：的 15 次 1 错、是 4 次 1 错。
        ranking = service_b.daily_char_ranking("2026-10-01", top_n=10, min_count=1)
        assert ranking["totals"]["total_keystrokes"] == 19
        # 重复导入同一文件：整包 no-op，库严格不变。
        again = service_b.import_daily_detail(payload)
        assert again["already_imported"] is True and again["applied_rows"] == 0
        assert again["changed"] == 0
        assert service_b.daily_totals("2026-10-01", "2026-10-01") == totals
        assert service_b.preview_daily_import(payload)["already_imported"] is True

    def test_import_invalid_payload_writes_nothing(self, tmp_path: Path):
        _seed_repo(tmp_path, "b.db", [_row("2026-10-01", "的")])
        service_b = _service(tmp_path, "b.db")
        payload = service_b.export_daily_detail("2026-10-01", "2026-10-01")
        payload["entries"][0]["errorCharCount"] = 999
        before = service_b.daily_totals("2026-10-01", "2026-10-01")
        with pytest.raises(ValueError):
            service_b.import_daily_detail(payload)
        assert service_b.daily_totals("2026-10-01", "2026-10-01") == before

    def test_adr_exists(self):
        assert ADR.exists()


class TestCliDailyTransfer:
    def test_cli_export_import_and_duplicate(self, tmp_path: Path, capsys):
        _seed_repo(
            tmp_path,
            "a.db",
            [_row("2026-10-01", "的"), _row("2026-10-02", "是", count=3)],
        )
        _seed_repo(tmp_path, "b.db", [])
        out = tmp_path / "daily-detail.json"
        assert (
            cli.main(
                [
                    "daily-export",
                    "--db",
                    str(tmp_path / "a.db"),
                    "--out",
                    str(out),
                    "--start",
                    "2026-10-01",
                    "--end",
                    "2026-10-02",
                ]
            )
            == 0
        )
        data = json.loads(out.read_text(encoding="utf-8"))
        assert data["kind"] == "daily-detail" and len(data["entries"]) == 2
        assert (
            cli.main(
                [
                    "daily-import",
                    "--file",
                    str(out),
                    "--db",
                    str(tmp_path / "b.db"),
                    "--dry-run",
                ]
            )
            == 0
        )
        dry = json.loads(capsys.readouterr().out)
        assert dry["already_imported"] is False and dry["new"] == 2
        # 干跑不写盘：B 库仍为空。
        assert cli.main(["daily", "--db", str(tmp_path / "b.db")]) == 0
        assert json.loads(capsys.readouterr().out) == []
        assert (
            cli.main(
                ["daily-import", "--file", str(out), "--db", str(tmp_path / "b.db")]
            )
            == 0
        )
        imported = json.loads(capsys.readouterr().out)
        assert imported["applied_rows"] == 2 and imported["already_imported"] is False
        assert (
            cli.main(
                ["daily-import", "--file", str(out), "--db", str(tmp_path / "b.db")]
            )
            == 0
        )
        duplicate = json.loads(capsys.readouterr().out)
        assert duplicate["already_imported"] is True and duplicate["applied_rows"] == 0

    def test_cli_import_invalid_file_writes_nothing(self, tmp_path: Path, capsys):
        _seed_repo(tmp_path, "b.db", [_row("2026-10-01", "的")])
        bad = tmp_path / "bad.json"
        bad.write_text(
            '{"kind": "daily-detail", "schema_version": 99, "entries": []}',
            encoding="utf-8",
        )
        assert (
            cli.main(
                ["daily-import", "--file", str(bad), "--db", str(tmp_path / "b.db")]
            )
            == 2
        )
        assert cli.main(["daily", "--db", str(tmp_path / "b.db")]) == 0
        totals = json.loads(capsys.readouterr().out)
        assert totals[0]["total_keystrokes"] == 10
