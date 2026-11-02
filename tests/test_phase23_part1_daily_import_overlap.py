"""按日明细导入区间重叠预警（Phase 23-part1，见 ADR-188）。

背景缺口（ADR-162 如实写明的边界）：回执只防“同一文件重复导入”，
不防“同一设备两次导出区间重叠的不同文件”——后者指纹不同，照常
加法合并、悄悄 double-count。本轮收窄该边界，但不谎称已实现多
设备水位同步：回执同事务记下实际行区间，导入预览对重叠天作非
阻塞预警（重叠可能是另一台设备的正常数据，回执不记设备来源，
故无法区分、只提示不拦截）。

覆盖，均不联网、不启动 UI：
- 纯函数 receipt_overlap_days：部分重叠、无重叠、旧行空区间跳过、
  空待导入、同一回执覆盖多天只计一次；
- 仓库：新库回执记行区间；旧库（3 列旧表 + 旧行）经 init_db 幂等
  迁移补列、旧行区间为空串、新导入照常记区间；
- Service 预览：重叠文件报重叠天与回执数、无重叠报空、已导入文件
  按 no-op 计且重叠字段置空、预览不写盘、回执列表透传区间；
- QML 静态契约：确认框含重叠预警属性、文案与 data.overlap_days
  接线（真实加载由 tests/ui_probe 冒烟覆盖）；
- CLI：daily-import --dry-run 打印重叠字段且不写盘，真实导入打印
  的报告亦含重叠字段；ADR-188 存在且立项正确。
"""

import importlib.util
import json
import sqlite3
import sys
from pathlib import Path

from src.backend.domain.services.char_daily_transfer import (
    daily_detail_to_dict,
    receipt_overlap_days,
)
from src.backend.domain.services.char_stats_service import CharStatsService
from src.backend.integration.sqlite_char_stats_repository import (
    SqliteCharStatsRepository,
)
from src.backend.models.entity.char_daily_stat import DailyCharStat

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "char_stats_sync.py"
SECTION = REPO_ROOT / "src/qml/settings/CharStatsSyncSection.qml"
ADR = REPO_ROOT / "docs" / "decisions" / "188-phase23-daily-import-overlap-warning.md"

_spec = importlib.util.spec_from_file_location("char_stats_sync_cli_23", SCRIPT)
assert _spec is not None and _spec.loader is not None
cli = importlib.util.module_from_spec(_spec)
sys.modules["char_stats_sync_cli_23"] = cli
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


def _payload(rows: list[DailyCharStat], start: str, end: str) -> dict:
    return daily_detail_to_dict(rows, start, end)


class TestReceiptOverlapDays:
    def test_partial_overlap_reports_days_and_receipt_count(self):
        days, count = receipt_overlap_days(
            ["2026-10-02", "2026-10-03"],
            [("2026-10-01", "2026-10-02"), ("2026-10-05", "2026-10-06")],
        )
        assert days == ["2026-10-02"]
        assert count == 1

    def test_no_overlap_and_empty_inputs(self):
        assert receipt_overlap_days(["2026-10-03"], [("2026-10-01", "2026-10-02")]) == (
            [],
            0,
        )
        assert receipt_overlap_days([], [("2026-10-01", "2026-10-02")]) == ([], 0)
        assert receipt_overlap_days(["2026-10-01"], []) == ([], 0)

    def test_legacy_empty_intervals_are_skipped_not_counted(self):
        days, count = receipt_overlap_days(
            ["2026-10-01"], [("", ""), ("2026-10-01", "2026-10-01")]
        )
        assert days == ["2026-10-01"]
        assert count == 1

    def test_one_receipt_covering_many_days_counts_once(self):
        days, count = receipt_overlap_days(
            ["2026-10-01", "2026-10-02", "2026-10-03"],
            [("2026-10-01", "2026-10-03")],
        )
        assert days == ["2026-10-01", "2026-10-02", "2026-10-03"]
        assert count == 1


class TestReceiptIntervalStorage:
    def test_fresh_db_receipt_records_row_interval(self, tmp_path: Path):
        service = _service(tmp_path, "a.db")
        service.import_daily_detail(
            _payload(
                [_row("2026-10-01", "的"), _row("2026-10-03", "我")],
                "2026-10-01",
                "2026-10-03",
            )
        )
        receipts = service.list_daily_import_receipts()
        assert receipts["receipt_supported"] is True
        assert len(receipts["entries"]) == 1
        entry = receipts["entries"][0]
        # 区间取自行本身（10-01 至 10-03），不取载体声明区间的空白天。
        assert entry["start_day"] == "2026-10-01"
        assert entry["end_day"] == "2026-10-03"
        assert entry["row_count"] == 2

    def test_empty_import_receipt_interval_is_empty(self, tmp_path: Path):
        service = _service(tmp_path, "a.db")
        service.import_daily_detail(_payload([], "2026-10-01", "2026-10-02"))
        entry = service.list_daily_import_receipts()["entries"][0]
        assert entry["start_day"] == "" and entry["end_day"] == ""
        assert entry["row_count"] == 0

    def test_legacy_db_migrates_and_old_rows_stay_unknown(self, tmp_path: Path):
        db_path = tmp_path / "legacy.db"
        conn = sqlite3.connect(str(db_path))
        conn.execute(
            "CREATE TABLE daily_import_receipts ("
            "fingerprint TEXT PRIMARY KEY, "
            "imported_at TEXT NOT NULL DEFAULT '', "
            "row_count INTEGER NOT NULL DEFAULT 0)"
        )
        conn.execute(
            "INSERT INTO daily_import_receipts VALUES ('oldfp', '2026-10-01', 3)"
        )
        conn.commit()
        conn.close()
        repo = SqliteCharStatsRepository(db_path=str(db_path))
        try:
            repo.init_db()
            # 幂等：再跑一次 init_db 不报错、不丢旧行。
            repo.init_db()
            rows = repo.list_daily_import_receipts()
        finally:
            repo.close()
        assert len(rows) == 1
        assert rows[0]["fingerprint"] == "oldfp"
        assert rows[0]["start_day"] == "" and rows[0]["end_day"] == ""
        # 迁移后新导入照常记区间。
        service = _service(tmp_path, "legacy.db")
        service.import_daily_detail(
            _payload([_row("2026-10-02", "的")], "2026-10-02", "2026-10-02")
        )
        entries = service.list_daily_import_receipts()["entries"]
        assert len(entries) == 2
        new = [e for e in entries if e["fingerprint"] != "oldfp"][0]
        assert new["start_day"] == "2026-10-02"
        assert new["end_day"] == "2026-10-02"


class TestPreviewOverlapWarning:
    def test_overlapping_file_warns_but_does_not_block(self, tmp_path: Path):
        service = _service(tmp_path, "a.db")
        service.import_daily_detail(
            _payload(
                [_row("2026-10-01", "的"), _row("2026-10-02", "我")],
                "2026-10-01",
                "2026-10-02",
            )
        )
        # 不同文件（计数不同 → 指纹不同），区间与既往回执交于 10-02。
        preview = service.preview_daily_import(
            _payload(
                [_row("2026-10-02", "我", count=7), _row("2026-10-03", "你")],
                "2026-10-02",
                "2026-10-03",
            )
        )
        assert preview["already_imported"] is False
        assert preview["overlap_days"] == ["2026-10-02"]
        assert preview["overlap_receipt_count"] == 1
        # 预警不拦截：真实导入仍可进行（由用户确认，本测试直接导入）。
        imported = service.import_daily_detail(
            _payload(
                [_row("2026-10-02", "我", count=7), _row("2026-10-03", "你")],
                "2026-10-02",
                "2026-10-03",
            )
        )
        assert imported["already_imported"] is False
        assert imported["applied_rows"] == 2
        assert imported["overlap_days"] == ["2026-10-02"]

    def test_non_overlapping_file_reports_empty(self, tmp_path: Path):
        service = _service(tmp_path, "a.db")
        service.import_daily_detail(
            _payload([_row("2026-10-01", "的")], "2026-10-01", "2026-10-01")
        )
        preview = service.preview_daily_import(
            _payload([_row("2026-10-05", "你")], "2026-10-05", "2026-10-05")
        )
        assert preview["overlap_days"] == []
        assert preview["overlap_receipt_count"] == 0

    def test_already_imported_file_reports_no_overlap(self, tmp_path: Path):
        service = _service(tmp_path, "a.db")
        payload = _payload(
            [_row("2026-10-01", "的"), _row("2026-10-02", "我")],
            "2026-10-01",
            "2026-10-02",
        )
        service.import_daily_detail(payload)
        preview = service.preview_daily_import(payload)
        assert preview["already_imported"] is True
        assert preview["changed"] == 0
        assert preview["overlap_days"] == []
        assert preview["overlap_receipt_count"] == 0

    def test_preview_writes_nothing(self, tmp_path: Path):
        service = _service(tmp_path, "a.db")
        service.import_daily_detail(
            _payload([_row("2026-10-01", "的")], "2026-10-01", "2026-10-01")
        )
        before = service.list_daily_import_receipts()["entries"]
        service.preview_daily_import(
            _payload([_row("2026-10-01", "的", count=5)], "2026-10-01", "2026-10-01")
        )
        after = service.list_daily_import_receipts()["entries"]
        assert before == after

    def test_legacy_receipt_interval_does_not_fake_overlap(self, tmp_path: Path):
        db_path = tmp_path / "legacy.db"
        conn = sqlite3.connect(str(db_path))
        conn.execute(
            "CREATE TABLE daily_import_receipts ("
            "fingerprint TEXT PRIMARY KEY, "
            "imported_at TEXT NOT NULL DEFAULT '', "
            "row_count INTEGER NOT NULL DEFAULT 0)"
        )
        conn.execute(
            "INSERT INTO daily_import_receipts VALUES ('oldfp', '2026-10-01', 3)"
        )
        conn.commit()
        conn.close()
        service = _service(tmp_path, "legacy.db")
        preview = service.preview_daily_import(
            _payload([_row("2026-10-01", "的")], "2026-10-01", "2026-10-01")
        )
        assert preview["overlap_days"] == []
        assert preview["overlap_receipt_count"] == 0


class TestQmlOverlapWiring:
    def test_confirm_dialog_shows_overlap_warning(self):
        qml = SECTION.read_text(encoding="utf-8")
        assert "pendingDailyDetailOverlapText" in qml
        assert "data.overlap_days" in qml
        assert "此前已导入过其他按日明细文件" in qml
        assert "确认这不是同一设备的重复导出" in qml


class TestCliOverlapWarning:
    def test_dry_run_prints_overlap_and_writes_nothing(self, tmp_path: Path, capsys):
        db = str(tmp_path / "b.db")
        first = tmp_path / "first.json"
        first.write_text(
            json.dumps(
                _payload(
                    [_row("2026-10-01", "的"), _row("2026-10-02", "我")],
                    "2026-10-01",
                    "2026-10-02",
                ),
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        assert cli.main(["daily-import", "--file", str(first), "--db", db]) == 0
        capsys.readouterr()
        second = tmp_path / "second.json"
        second.write_text(
            json.dumps(
                _payload(
                    [_row("2026-10-02", "我", count=7), _row("2026-10-03", "你")],
                    "2026-10-02",
                    "2026-10-03",
                ),
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        assert (
            cli.main(["daily-import", "--file", str(second), "--db", db, "--dry-run"])
            == 0
        )
        dry = json.loads(capsys.readouterr().out)
        assert dry["already_imported"] is False
        assert dry["overlap_days"] == ["2026-10-02"]
        assert dry["overlap_receipt_count"] == 1
        # 干跑不写盘：回执仍只有第一条。
        assert cli.main(["daily-import-receipts", "--db", db]) == 0
        receipts = json.loads(capsys.readouterr().out)
        assert len(receipts["entries"]) == 1

    def test_real_import_report_carries_overlap(self, tmp_path: Path, capsys):
        db = str(tmp_path / "b.db")
        first = tmp_path / "first.json"
        first.write_text(
            json.dumps(
                _payload([_row("2026-10-01", "的")], "2026-10-01", "2026-10-01"),
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        assert cli.main(["daily-import", "--file", str(first), "--db", db]) == 0
        capsys.readouterr()
        second = tmp_path / "second.json"
        second.write_text(
            json.dumps(
                _payload(
                    [_row("2026-10-01", "的", count=3)],
                    "2026-10-01",
                    "2026-10-01",
                ),
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        assert cli.main(["daily-import", "--file", str(second), "--db", db]) == 0
        report = json.loads(capsys.readouterr().out)
        assert report["applied_rows"] == 1
        assert report["overlap_days"] == ["2026-10-01"]
        assert report["overlap_receipt_count"] == 1


class TestAdr:
    def test_adr_exists_and_states_non_blocking_semantics(self):
        text = ADR.read_text(encoding="utf-8")
        assert "188" in text
        assert "overlap" in text.lower() or "重叠" in text
        assert "不拦截" in text
        assert "水位同步" in text
