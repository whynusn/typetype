"""双区间对比条目两端总耗时字段（Phase 44-part1，见 ADR-235）。

缺口：build_daily_range_comparison 聚合时已算出每字在两区间
各自的 total_ms，却只在 base / compare 汇总与 totals_delta 里
用它，变化榜条目公开时丢弃——同均速不同总投入的两端在条目
上同高：例如某字基准 10 次 × 200ms 与对比 20 次 × 200ms，
两端平均耗时同为 200ms，却无法从条目本身读出“基准花了
2000ms、对比花了 4000ms”，只能回两区间汇总心算（汇总是
全字总量，不是单字量）。

本轮：领域条目新增 baseTotalMs / compareTotalMs（各区间原值
加总，1 位小数，不由 avgMs × 次数反推）；Service / CLI 直通
领域 dict 自动同口径；Adapter 导出校验纳管两端总耗时（缺失
走 exportFailed、零写盘）；设置页变化榜文本行末尾追加两端
总耗时。不新增 deltaTotalMs（两端值已下发，差值可由两端
相减得出，且 totals_delta 已有区间总耗时差；不借机扩围）；
不改排序、分桶、min_count、totals 口径；不改发散图（只读
错误率与差值，加法字段不影响其取值）；不碰累计报告与单日
榜单条目；不做多设备水位同步，不碰 52dazi 官方格式。
不联网、不启动 UI。
"""

import argparse
import importlib.util
import json
import sys
from pathlib import Path

from src.backend.domain.services.char_daily_report import (
    build_daily_range_comparison,
)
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
ADR = (
    REPO_ROOT
    / "docs"
    / "decisions"
    / "235-phase44-range-comparison-entry-total-time.md"
)

_spec = importlib.util.spec_from_file_location("char_stats_sync_cli_44", SCRIPT)
assert _spec is not None and _spec.loader is not None
cli = importlib.util.module_from_spec(_spec)
sys.modules["char_stats_sync_cli_44"] = cli
_spec.loader.exec_module(cli)

_ENTRY_KEYS = {
    "ch",
    "baseCount",
    "baseErrorRate",
    "baseAvgMs",
    "baseTotalMs",
    "compareCount",
    "compareErrorRate",
    "compareAvgMs",
    "compareTotalMs",
    "deltaErrorRate",
    "deltaAvgMs",
}


def _row(
    day: str,
    char: str,
    count: int = 10,
    errors: int = 1,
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


def _db_rows(db: str, start: str, end: str) -> list[tuple]:
    repo = SqliteCharStatsRepository(db_path=db)
    try:
        repo.init_db()
        return [
            (row.day, row.char, row.char_count)
            for row in repo.get_daily_range(start, end)
        ]
    finally:
        repo.close()


class TestDomainEntryTotalMs:
    def test_same_avg_different_total_visible_on_both_ends(self) -> None:
        # 两字两端平均耗时均同为 200ms / 100ms，但两端总投入不同：
        # 此前条目只有 avgMs，两端同高；现两端总耗时把差异读出。
        rows = [
            _row("2026-10-01", "的", count=10, errors=5, total_ms=2000.0),
            _row("2026-10-02", "的", count=20, errors=2, total_ms=4000.0),
            _row("2026-10-01", "我", count=10, errors=0, total_ms=1000.0),
            _row("2026-10-02", "我", count=20, errors=10, total_ms=2000.0),
        ]
        result = build_daily_range_comparison(
            rows, "2026-10-01", "2026-10-01", "2026-10-02", "2026-10-02"
        )
        improved = result["most_improved"][0]
        worsened = result["most_worsened"][0]
        assert improved["ch"] == "的"
        assert improved["baseAvgMs"] == 200.0
        assert improved["compareAvgMs"] == 200.0
        assert improved["baseTotalMs"] == 2000.0
        assert improved["compareTotalMs"] == 4000.0
        assert worsened["ch"] == "我"
        assert worsened["baseAvgMs"] == 100.0
        assert worsened["compareAvgMs"] == 100.0
        assert worsened["baseTotalMs"] == 1000.0
        assert worsened["compareTotalMs"] == 2000.0

    def test_entry_totals_are_original_sums_not_avg_times_count(self) -> None:
        # 某字基准两日各 100.04ms、共 6 次：原值加总 200.08 → 200.1；
        # avgMs 已取整为 33.3，反推得 199.8——鉴别例锁死原值立场。
        rows = [
            _row("2026-10-01", "的", count=3, errors=2, total_ms=100.04),
            _row("2026-10-02", "的", count=3, errors=1, total_ms=100.04),
            _row("2026-10-03", "的", count=3, errors=0, total_ms=100.04),
            _row("2026-10-04", "的", count=3, errors=0, total_ms=100.04),
        ]
        result = build_daily_range_comparison(
            rows,
            "2026-10-01",
            "2026-10-02",
            "2026-10-03",
            "2026-10-04",
            min_count=5,
        )
        entry = result["most_improved"][0]
        assert entry["baseAvgMs"] == 33.3
        assert entry["baseTotalMs"] == 200.1
        assert entry["baseTotalMs"] != round(entry["baseAvgMs"] * entry["baseCount"], 1)
        assert entry["compareTotalMs"] == 200.1

    def test_both_lists_carry_eleven_keys_and_no_delta_total(self) -> None:
        rows = [
            _row("2026-10-01", "的", count=10, errors=5, total_ms=2000.0),
            _row("2026-10-02", "的", count=10, errors=1, total_ms=2000.0),
            _row("2026-10-01", "我", count=10, errors=0, total_ms=1000.0),
            _row("2026-10-02", "我", count=10, errors=3, total_ms=1500.0),
        ]
        result = build_daily_range_comparison(
            rows, "2026-10-01", "2026-10-01", "2026-10-02", "2026-10-02"
        )
        for key in ("most_improved", "most_worsened"):
            for entry in result[key]:
                assert set(entry.keys()) == _ENTRY_KEYS
                # 本轮不新增条目总耗时差：两端值已下发，差值可相减得出。
                assert "deltaTotalMs" not in entry

    def test_empty_ranges_have_no_entries(self) -> None:
        result = build_daily_range_comparison(
            [], "2026-10-01", "2026-10-03", "2026-10-05", "2026-10-06"
        )
        assert result["most_improved"] == []
        assert result["most_worsened"] == []
        assert result["totals_delta"]["total_ms"] == 0.0

    def test_out_of_range_rows_do_not_count(self) -> None:
        rows = [
            _row("2026-10-01", "的", count=10, errors=5, total_ms=2000.0),
            _row("2026-10-02", "的", count=10, errors=1, total_ms=2000.0),
            _row("2026-10-09", "的", count=10, errors=10, total_ms=9999.0),
        ]
        result = build_daily_range_comparison(
            rows, "2026-10-01", "2026-10-01", "2026-10-02", "2026-10-02"
        )
        entry = result["most_improved"][0]
        assert entry["baseTotalMs"] == 2000.0
        assert entry["compareTotalMs"] == 2000.0


class TestServiceAndCliEntryTotalMs:
    def test_service_passthrough(self, tmp_path: Path) -> None:
        _seed_repo(
            tmp_path,
            "s.db",
            [
                _row("2026-10-01", "的", count=10, errors=5, total_ms=2000.0),
                _row("2026-10-02", "的", count=10, errors=1, total_ms=2000.0),
            ],
        )
        repo = SqliteCharStatsRepository(db_path=str(tmp_path / "s.db"))
        service = CharStatsService(repository=repo)
        result = service.daily_range_comparison(
            "2026-10-01", "2026-10-01", "2026-10-02", "2026-10-02"
        )
        entry = result["most_improved"][0]
        assert entry["baseTotalMs"] == 2000.0
        assert entry["compareTotalMs"] == 2000.0

    def test_cli_payload_carries_entry_totals_and_is_read_only(
        self, tmp_path: Path, capsys
    ) -> None:
        db = str(tmp_path / "s.db")
        _seed_repo(
            tmp_path,
            "s.db",
            [
                _row("2026-10-01", "的", count=10, errors=5, total_ms=2000.0),
                _row("2026-10-02", "的", count=10, errors=1, total_ms=3000.0),
            ],
        )
        assert (
            cli._cmd_daily_range_comparison(
                argparse.Namespace(
                    base_start="2026-10-01",
                    base_end="2026-10-01",
                    compare_start="2026-10-02",
                    compare_end="2026-10-02",
                    db=db,
                    out=None,
                    top_n=10,
                    min_count=5,
                )
            )
            == 0
        )
        payload = json.loads(capsys.readouterr().out)
        entry = payload["most_improved"][0]
        assert entry["baseTotalMs"] == 2000.0
        assert entry["compareTotalMs"] == 3000.0
        assert _db_rows(db, "2026-10-01", "2026-10-02") == [
            ("2026-10-01", "的", 10),
            ("2026-10-02", "的", 10),
        ]


class TestAdapterExportEntryTotalMs:
    def _capture(self, adapter: CharStatsAdapter) -> dict:
        captured: dict[str, list] = {"exported": [], "export_failed": []}
        adapter.charStatsDailyRangeComparisonExported.connect(
            captured["exported"].append
        )
        adapter.charStatsDailyRangeComparisonExportFailed.connect(
            captured["export_failed"].append
        )
        return captured

    def test_export_file_contains_entry_totals(self, tmp_path: Path) -> None:
        _seed_repo(
            tmp_path,
            "s.db",
            [
                _row("2026-10-01", "的", count=10, errors=5, total_ms=2000.0),
                _row("2026-10-02", "的", count=10, errors=1, total_ms=2000.0),
            ],
        )
        repo = SqliteCharStatsRepository(db_path=str(tmp_path / "s.db"))
        adapter = CharStatsAdapter(char_stats_service=CharStatsService(repository=repo))
        adapter._thread_pool = SyncThreadPool()
        captured = self._capture(adapter)
        out = tmp_path / "comparison.json"
        adapter.exportDailyRangeComparison(
            "2026-10-01", "2026-10-01", "2026-10-02", "2026-10-02", str(out)
        )
        assert len(captured["exported"]) == 1
        assert captured["export_failed"] == []
        payload = json.loads(out.read_text(encoding="utf-8"))
        assert payload["most_improved"][0]["baseTotalMs"] == 2000.0
        assert payload["most_improved"][0]["compareTotalMs"] == 2000.0

    def test_damaged_entry_missing_compare_total_fails_without_writing(
        self, tmp_path: Path
    ) -> None:
        comparison = build_daily_range_comparison(
            [
                _row("2026-10-01", "的", count=10, errors=5, total_ms=2000.0),
                _row("2026-10-02", "的", count=10, errors=1, total_ms=2000.0),
            ],
            "2026-10-01",
            "2026-10-01",
            "2026-10-02",
            "2026-10-02",
        )
        comparison["most_improved"][0].pop("compareTotalMs")

        class _DamagedService:
            def daily_range_comparison(self, *args, **kwargs):
                return comparison

        adapter = CharStatsAdapter(char_stats_service=_DamagedService())  # type: ignore[arg-type]
        adapter._thread_pool = SyncThreadPool()
        captured = self._capture(adapter)
        out = tmp_path / "comparison.json"
        adapter.exportDailyRangeComparison(
            "2026-10-01", "2026-10-01", "2026-10-02", "2026-10-02", str(out)
        )
        assert captured["exported"] == []
        assert len(captured["export_failed"]) == 1
        assert not out.exists()


class TestQmlAndAdr:
    def test_qml_comparison_formatter_appends_both_end_totals(self) -> None:
        text = SECTION.read_text(encoding="utf-8")
        start = text.index("function _formatDailyRangeComparisonEntries")
        end = text.index("function _formatDailyCharHistorySeries")
        formatter = text[start:end]
        assert "e.baseTotalMs" in formatter
        assert "e.compareTotalMs" in formatter
        assert "总耗时" in formatter

    def test_adr_235_exists_and_names_the_milestone(self) -> None:
        assert ADR.exists()
        text = ADR.read_text(encoding="utf-8")
        assert "Phase 44-part1" in text
        assert "baseTotalMs" in text
        assert "compareTotalMs" in text
