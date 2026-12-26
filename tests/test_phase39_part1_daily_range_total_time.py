"""按日明细区间汇总总耗时字段（Phase 39-part1，见 ADR-225）。

把 build_daily_range_summary 内部算出又丢弃的 total_ms 补为区间汇总
的加法字段（原值加总，1 位小数，非 avg_ms × total_keystrokes 反推）：
同均速不同总投入的两个区间在平均耗时上同高，总耗时必须能区分它们。
覆盖：纯领域（空区间 0.0、同均速不同总投入、取整 1 位、区间外行不计入）、
Service（种子库汇总含 total_ms）、CLI daily-summary（stdout 与 --out 文件
同口径）、Adapter 导出（文件含 total_ms、缺失字段的损坏汇总导出失败零写盘）、
QML 展示行（总耗时 %11 位）与 ADR 门禁。
不联网、不启动 UI。
"""

import argparse
import importlib.util
import json
import sys
from pathlib import Path

import pytest

from src.backend.domain.services.char_daily_report import build_daily_range_summary
from src.backend.domain.services.char_stats_service import CharStatsService
from src.backend.integration.sqlite_char_stats_repository import (
    SqliteCharStatsRepository,
)
from src.backend.models.entity.char_daily_stat import DailyCharStat
from src.backend.presentation.adapters.char_stats_adapter import CharStatsAdapter
from tests.sync_thread_pool import SyncThreadPool

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "char_stats_sync.py"
SECTION = REPO_ROOT / "src/qml/settings/CharStatsSyncSection.qml"
ADR = REPO_ROOT / "docs" / "decisions" / "225-phase39-daily-range-total-time.md"

_spec = importlib.util.spec_from_file_location("char_stats_sync_cli_39", SCRIPT)
assert _spec is not None and _spec.loader is not None
cli = importlib.util.module_from_spec(_spec)
sys.modules["char_stats_sync_cli_39"] = cli
_spec.loader.exec_module(cli)


def _row(
    day: str,
    char: str,
    count: int = 10,
    errors: int = 0,
    total_ms: float = 2500.0,
) -> DailyCharStat:
    return DailyCharStat(
        day=day,
        char=char,
        char_count=count,
        error_char_count=errors,
        total_ms=total_ms,
        min_ms=200.0,
        max_ms=300.0,
    )


def _seed_repo(tmp_path: Path, name: str, rows: list[DailyCharStat]) -> None:
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / name))
    try:
        repo.init_db()
        repo.add_daily_batch(rows)
    finally:
        repo.close()


class TestPureRangeTotalMs:
    def test_empty_range_is_zero(self) -> None:
        summary = build_daily_range_summary([], "2026-10-01", "2026-10-03")
        assert summary["total_ms"] == 0.0

    def test_same_avg_different_total(self) -> None:
        # 同均速（250ms）：100 次 × 250ms 与 10 次 × 250ms 在 avg_ms 上同高，
        # 总耗时 25000ms 对 2500ms 必须区分——这正是 Phase 38-part1 在单日项
        # 上修过的缺口在区间汇总侧的对应项。
        busy = build_daily_range_summary(
            [_row("2026-10-01", "的", count=100, total_ms=25000.0)],
            "2026-10-01",
            "2026-10-01",
        )
        light = build_daily_range_summary(
            [_row("2026-10-01", "的", count=10, total_ms=2500.0)],
            "2026-10-01",
            "2026-10-01",
        )
        assert busy["avg_ms"] == light["avg_ms"] == 250.0
        assert busy["total_ms"] == 25000.0
        assert light["total_ms"] == 2500.0

    def test_total_is_raw_sum_rounded_to_one_decimal(self) -> None:
        # 原值加总后取整 1 位，不是 avg_ms 反推：两行合计 1234.56 → 1234.6，
        # 而 avg_ms（617.3）× 2 次反推得 1234.6 在此例碰巧一致，故另用
        # 非整除例锁定口径：合计 1000.05 → 1000.1（round half even 下
        # 1000.05 的二进制近似决定结果，只断言与 round 原值一致，不硬编码
        # 十进制直觉）。
        summary = build_daily_range_summary(
            [
                _row("2026-10-01", "的", count=10, total_ms=600.03),
                _row("2026-10-02", "我", count=10, total_ms=400.02),
            ],
            "2026-10-01",
            "2026-10-02",
        )
        assert summary["total_ms"] == round(600.03 + 400.02, 1)
        # 既有字段口径原样不动。
        assert summary["total_keystrokes"] == 20
        assert summary["avg_ms"] == round((600.03 + 400.02) / 20, 1)

    def test_out_of_range_rows_ignored(self) -> None:
        summary = build_daily_range_summary(
            [_row("2026-10-05", "的", count=10, total_ms=9999.0)],
            "2026-10-01",
            "2026-10-02",
        )
        assert summary["total_ms"] == 0.0
        assert summary["total_keystrokes"] == 0


class TestServiceAndCliTotalMs:
    def test_seeded_service_summary_carries_total_ms(self, tmp_path: Path) -> None:
        _seed_repo(
            tmp_path,
            "s.db",
            [
                _row("2026-10-01", "的", count=10, errors=1, total_ms=2500.0),
                _row("2026-10-02", "我", count=10, errors=0, total_ms=2000.0),
            ],
        )
        repo = SqliteCharStatsRepository(db_path=str(tmp_path / "s.db"))
        service = CharStatsService(repository=repo)
        summary = service.daily_range_summary("2026-10-01", "2026-10-02")
        assert summary["total_ms"] == 4500.0

    def test_cli_stdout_and_out_file_carry_total_ms(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        db = str(tmp_path / "s.db")
        _seed_repo(
            tmp_path,
            "s.db",
            [_row("2026-10-01", "的", count=10, errors=1, total_ms=2500.0)],
        )
        assert (
            cli._cmd_daily_summary(
                argparse.Namespace(
                    start="2026-10-01", end="2026-10-01", db=db, out=None
                )
            )
            == 0
        )
        assert json.loads(capsys.readouterr().out)["total_ms"] == 2500.0
        out = str(tmp_path / "summary.json")
        assert (
            cli._cmd_daily_summary(
                argparse.Namespace(start="2026-10-01", end="2026-10-01", db=db, out=out)
            )
            == 0
        )
        assert json.loads(Path(out).read_text(encoding="utf-8"))["total_ms"] == 2500.0


class TestAdapterExportAndQml:
    def test_adapter_export_file_carries_total_ms(self, tmp_path: Path) -> None:
        _seed_repo(
            tmp_path,
            "s.db",
            [_row("2026-10-01", "的", count=10, errors=1, total_ms=2500.0)],
        )
        repo = SqliteCharStatsRepository(db_path=str(tmp_path / "s.db"))
        adapter = CharStatsAdapter(char_stats_service=CharStatsService(repository=repo))
        adapter._thread_pool = SyncThreadPool()
        captured: dict[str, list] = {"exported": [], "failed": []}
        adapter.charStatsDailyRangeSummaryExported.connect(captured["exported"].append)
        adapter.charStatsDailyRangeSummaryExportFailed.connect(
            captured["failed"].append
        )
        out = tmp_path / "summary.json"
        adapter.exportDailyRangeSummary("2026-10-01", "2026-10-01", str(out))
        assert captured["failed"] == []
        assert len(captured["exported"]) == 1
        assert json.loads(out.read_text(encoding="utf-8"))["total_ms"] == 2500.0

    def test_adapter_export_rejects_summary_missing_total_ms(
        self, tmp_path: Path
    ) -> None:
        class _DamagedService:
            def daily_range_summary(self, start_day: str, end_day: str) -> dict:
                return {
                    "start_day": start_day,
                    "end_day": end_day,
                    "days_in_range": 1,
                    "days_with_records": 1,
                    "days_without_records": 0,
                    "distinct_chars": 1,
                    "total_keystrokes": 10,
                    "total_errors": 1,
                    "error_rate": 10.0,
                    "avg_ms": 250.0,
                    # 故意缺 total_ms：导出校验必须拦截，不写盘。
                }

        adapter = CharStatsAdapter(char_stats_service=_DamagedService())  # type: ignore[arg-type]
        adapter._thread_pool = SyncThreadPool()
        captured: dict[str, list] = {"exported": [], "failed": []}
        adapter.charStatsDailyRangeSummaryExported.connect(captured["exported"].append)
        adapter.charStatsDailyRangeSummaryExportFailed.connect(
            captured["failed"].append
        )
        out = tmp_path / "summary.json"
        adapter.exportDailyRangeSummary("2026-10-01", "2026-10-01", str(out))
        assert captured["exported"] == []
        assert len(captured["failed"]) == 1
        assert not out.exists()

    def test_qml_summary_line_shows_total_ms(self) -> None:
        text = SECTION.read_text(encoding="utf-8")
        assert "总耗时 %11ms" in text
        assert ".arg(_msDisplay(data.total_ms))" in text

    def test_adr_exists_and_states_scope(self) -> None:
        assert ADR.exists()
        text = ADR.read_text(encoding="utf-8")
        assert "total_ms" in text
        assert "build_daily_range_summary" in text
        assert "区间榜单" in text  # 明确榜单 totals 本轮不动，属后续候选
