"""按日明细区间榜单与双区间对比总耗时字段（Phase 40-part1，见 ADR-227）。

ADR-225 / ADR-226 明确留给后续的候选：区间榜单 totals 与双区间对比
totals_delta 的 total_ms。本轮把该候选立项定义并落地：

- 榜单 totals：跟随区间汇总，直取 summary 已取整 1 位的原值加总，
  不由 avg_ms 反推；totals 不受 min_count 影响，仍反映区间全量。
- 对比 totals_delta：未舍入原值之差再取整 1 位（与 avg_ms /
  error_rate_pp 同款“未舍入差再取整”立场），不是两区间已取整
  total_ms 之差；对比区间总投入少于基准时差值为负。
- 展示与导出同款加法追加：榜单展示行末尾追加总耗时，对比
  基准 / 对比行末尾追加总耗时、总量差行末尾追加带符号总耗时差；
  Adapter 榜单 / 对比导出校验纳管 total_ms，损坏载体导出失败零写盘。
- CLI daily-range-ranking / daily-range-comparison 直通领域 dict，
  自动同口径，无新命令与参数。

覆盖：纯领域（空区间、区间外行、同均速不同总投入、min_count
独立性、未舍入差取整鉴别）、Service（种子库榜单 / 对比含
total_ms）、CLI（stdout 与 --out 文件同口径）、Adapter 导出
（文件含 total_ms、缺失字段的损坏载体导出失败零写盘）、QML
展示行（榜单 %9、对比基准 / 对比 %10、总量差 %6）与 ADR 门禁。
不联网、不启动 UI。
"""

import argparse
import importlib.util
import json
import sys
from pathlib import Path

import pytest

from src.backend.domain.services.char_daily_report import (
    build_daily_range_comparison,
    build_daily_range_ranking,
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
ADR = REPO_ROOT / "docs" / "decisions" / "227-phase40-ranking-comparison-total-time.md"

_spec = importlib.util.spec_from_file_location("char_stats_sync_cli_40", SCRIPT)
assert _spec is not None and _spec.loader is not None
cli = importlib.util.module_from_spec(_spec)
sys.modules["char_stats_sync_cli_40"] = cli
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


def _service(tmp_path: Path, name: str) -> CharStatsService:
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / name))
    return CharStatsService(repository=repo)


class TestPureRankingTotalMs:
    def test_empty_range_is_zero(self) -> None:
        ranking = build_daily_range_ranking([], "2026-10-01", "2026-10-03")
        assert ranking["totals"]["total_ms"] == 0.0

    def test_same_avg_different_total(self) -> None:
        # 同均速（250ms）：100 次 × 250ms 与 10 次 × 250ms 在 avg_ms
        # 上同高，榜单 totals 总耗时 25000ms 对 2500ms 必须区分——
        # 这正是 Phase 39-part1 在区间汇总侧修过的缺口在榜单侧的对应项。
        busy = build_daily_range_ranking(
            [_row("2026-10-01", "的", count=100, total_ms=25000.0)],
            "2026-10-01",
            "2026-10-01",
        )
        light = build_daily_range_ranking(
            [_row("2026-10-01", "的", count=10, total_ms=2500.0)],
            "2026-10-01",
            "2026-10-01",
        )
        assert busy["totals"]["avg_ms"] == light["totals"]["avg_ms"] == 250.0
        assert busy["totals"]["total_ms"] == 25000.0
        assert light["totals"]["total_ms"] == 2500.0

    def test_out_of_range_rows_ignored_and_min_count_independent(self) -> None:
        # 区间外行不计入；未达 min_count 的字不进榜，但 totals 仍含它
        # 的总耗时（totals 反映区间全量，与 Phase 27-part1 同款）。
        ranking = build_daily_range_ranking(
            [
                _row("2026-10-01", "的", count=10, total_ms=2500.0),
                _row("2026-10-01", "我", count=3, total_ms=900.0),
                _row("2026-10-05", "他", count=10, total_ms=9999.0),
            ],
            "2026-10-01",
            "2026-10-02",
            min_count=5,
        )
        assert ranking["totals"]["total_ms"] == 3400.0
        assert ranking["totals"]["total_keystrokes"] == 13
        assert all(e["ch"] != "我" for e in ranking["weakest_by_error_rate"])


class TestPureComparisonTotalMs:
    def test_empty_comparison_delta_is_zero(self) -> None:
        result = build_daily_range_comparison(
            [], "2026-10-01", "2026-10-03", "2026-10-05", "2026-10-06"
        )
        assert result["totals_delta"]["total_ms"] == 0.0

    def test_same_avg_different_total_delta_is_negative(self) -> None:
        # 两区间平均耗时同为 250ms，avg_ms 差为 0，但总投入
        # 2500ms 对 25000ms，差值必须为 -22500.0（带符号），
        # 不能因平均值同高而把两区间判为“投入相当”。
        result = build_daily_range_comparison(
            [
                _row("2026-10-01", "的", count=100, total_ms=25000.0),
                _row("2026-10-02", "的", count=10, total_ms=2500.0),
            ],
            "2026-10-01",
            "2026-10-01",
            "2026-10-02",
            "2026-10-02",
        )
        assert result["totals_delta"]["avg_ms"] == 0.0
        assert result["totals_delta"]["total_ms"] == -22500.0
        assert result["base"]["total_ms"] == 25000.0
        assert result["compare"]["total_ms"] == 2500.0

    def test_delta_is_unrounded_difference_rounded(self) -> None:
        # 未舍入差再取整的鉴别例：对比 0.05ms、基准 0.1ms，
        # 未舍入差 -0.05 取整为 -0.1，而两区间已取整 total_ms
        # （各 0.1）之差为 0.0——本轮口径取前者，与 avg_ms /
        # error_rate_pp 的差值立场一致。
        result = build_daily_range_comparison(
            [
                _row("2026-10-01", "的", count=1, total_ms=0.1),
                _row("2026-10-02", "的", count=1, total_ms=0.05),
            ],
            "2026-10-01",
            "2026-10-01",
            "2026-10-02",
            "2026-10-02",
        )
        assert result["totals_delta"]["total_ms"] == round(0.05 - 0.1, 1)
        assert result["totals_delta"]["total_ms"] != round(0.05, 1) - round(0.1, 1)

    def test_out_of_range_rows_ignored(self) -> None:
        result = build_daily_range_comparison(
            [_row("2026-10-05", "的", count=10, total_ms=9999.0)],
            "2026-10-01",
            "2026-10-02",
            "2026-10-03",
            "2026-10-04",
        )
        assert result["totals_delta"]["total_ms"] == 0.0
        assert result["base"]["total_ms"] == 0.0
        assert result["compare"]["total_ms"] == 0.0


class TestServiceAndCliTotalMs:
    def test_seeded_service_ranking_and_comparison_carry_total_ms(
        self, tmp_path: Path
    ) -> None:
        _seed_repo(
            tmp_path,
            "s.db",
            [
                _row("2026-10-01", "的", count=10, errors=1, total_ms=2500.0),
                _row("2026-10-02", "我", count=10, errors=0, total_ms=2000.0),
            ],
        )
        service = _service(tmp_path, "s.db")
        ranking = service.daily_range_ranking("2026-10-01", "2026-10-02")
        assert ranking["totals"]["total_ms"] == 4500.0
        comparison = service.daily_range_comparison(
            "2026-10-01", "2026-10-01", "2026-10-02", "2026-10-02"
        )
        assert comparison["base"]["total_ms"] == 2500.0
        assert comparison["compare"]["total_ms"] == 2000.0
        assert comparison["totals_delta"]["total_ms"] == -500.0

    def test_cli_ranking_and_comparison_carry_total_ms(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        db = str(tmp_path / "s.db")
        _seed_repo(
            tmp_path,
            "s.db",
            [_row("2026-10-01", "的", count=10, errors=1, total_ms=2500.0)],
        )
        assert (
            cli._cmd_daily_range_ranking(
                argparse.Namespace(
                    start="2026-10-01",
                    end="2026-10-01",
                    db=db,
                    out=None,
                    top_n=10,
                    min_count=5,
                )
            )
            == 0
        )
        assert json.loads(capsys.readouterr().out)["totals"]["total_ms"] == 2500.0
        out = str(tmp_path / "comparison.json")
        assert (
            cli._cmd_daily_range_comparison(
                argparse.Namespace(
                    base_start="2026-10-01",
                    base_end="2026-10-01",
                    compare_start="2026-10-01",
                    compare_end="2026-10-01",
                    db=db,
                    out=out,
                    top_n=10,
                    min_count=5,
                )
            )
            == 0
        )
        payload = json.loads(Path(out).read_text(encoding="utf-8"))
        assert payload["totals_delta"]["total_ms"] == 0.0


class TestAdapterExportAndQml:
    def test_adapter_exports_carry_total_ms(self, tmp_path: Path) -> None:
        _seed_repo(
            tmp_path,
            "s.db",
            [_row("2026-10-01", "的", count=10, errors=1, total_ms=2500.0)],
        )
        adapter = CharStatsAdapter(char_stats_service=_service(tmp_path, "s.db"))
        adapter._thread_pool = SyncThreadPool()
        captured: dict[str, list] = {"exported": [], "failed": []}
        adapter.charStatsDailyRangeRankingExported.connect(captured["exported"].append)
        adapter.charStatsDailyRangeRankingExportFailed.connect(
            captured["failed"].append
        )
        ranking_out = tmp_path / "ranking.json"
        adapter.exportDailyRangeRanking("2026-10-01", "2026-10-01", str(ranking_out))
        assert captured["failed"] == []
        assert (
            json.loads(ranking_out.read_text(encoding="utf-8"))["totals"]["total_ms"]
            == 2500.0
        )
        adapter.charStatsDailyRangeComparisonExported.connect(
            captured["exported"].append
        )
        adapter.charStatsDailyRangeComparisonExportFailed.connect(
            captured["failed"].append
        )
        comparison_out = tmp_path / "comparison.json"
        adapter.exportDailyRangeComparison(
            "2026-10-01",
            "2026-10-01",
            "2026-10-01",
            "2026-10-01",
            str(comparison_out),
        )
        assert captured["failed"] == []
        assert (
            json.loads(comparison_out.read_text(encoding="utf-8"))["totals_delta"][
                "total_ms"
            ]
            == 0.0
        )

    def test_adapter_exports_reject_damaged_totals(self, tmp_path: Path) -> None:
        class _DamagedRankingService:
            def daily_range_ranking(
                self, start_day: str, end_day: str, top_n: int = 10, min_count: int = 5
            ) -> dict:
                return {
                    "start_day": start_day,
                    "end_day": end_day,
                    "totals": {
                        "distinct_chars": 1,
                        "total_keystrokes": 10,
                        # 故意缺 total_ms：导出校验必须拦截，不写盘。
                    },
                    "weakest_by_error_rate": [],
                    "slowest_by_avg_ms": [],
                    "most_practiced": [],
                    "error_rate_buckets": {
                        "zero": 0,
                        "low": 0,
                        "medium": 0,
                        "high": 0,
                    },
                }

        adapter = CharStatsAdapter(
            char_stats_service=_DamagedRankingService()  # type: ignore[arg-type]
        )
        adapter._thread_pool = SyncThreadPool()
        captured: dict[str, list] = {"exported": [], "failed": []}
        adapter.charStatsDailyRangeRankingExported.connect(captured["exported"].append)
        adapter.charStatsDailyRangeRankingExportFailed.connect(
            captured["failed"].append
        )
        out = tmp_path / "ranking.json"
        adapter.exportDailyRangeRanking("2026-10-01", "2026-10-01", str(out))
        assert captured["exported"] == []
        assert len(captured["failed"]) == 1
        assert not out.exists()

        class _DamagedComparisonService:
            def daily_range_comparison(
                self,
                base_start_day: str,
                base_end_day: str,
                compare_start_day: str,
                compare_end_day: str,
                top_n: int = 10,
                min_count: int = 5,
            ) -> dict:
                return {
                    "base": {
                        "start_day": base_start_day,
                        "end_day": base_end_day,
                        "total_keystrokes": 10,
                    },
                    "compare": {
                        "start_day": compare_start_day,
                        "end_day": compare_end_day,
                        "total_keystrokes": 10,
                    },
                    "totals_delta": {
                        "distinct_chars": 0,
                        "total_keystrokes": 0,
                        # 故意缺 total_ms：导出校验必须拦截，不写盘。
                    },
                    "most_improved": [],
                    "most_worsened": [],
                }

        adapter = CharStatsAdapter(
            char_stats_service=_DamagedComparisonService()  # type: ignore[arg-type]
        )
        adapter._thread_pool = SyncThreadPool()
        captured = {"exported": [], "failed": []}
        adapter.charStatsDailyRangeComparisonExported.connect(
            captured["exported"].append
        )
        adapter.charStatsDailyRangeComparisonExportFailed.connect(
            captured["failed"].append
        )
        out = tmp_path / "comparison.json"
        adapter.exportDailyRangeComparison(
            "2026-10-01",
            "2026-10-01",
            "2026-10-01",
            "2026-10-01",
            str(out),
        )
        assert captured["exported"] == []
        assert len(captured["failed"]) == 1
        assert not out.exists()

    def test_qml_ranking_and_comparison_lines_show_total_ms(self) -> None:
        text = SECTION.read_text(encoding="utf-8")
        assert "总耗时 %9ms" in text
        assert ".arg(_msDisplay(totals.total_ms))" in text
        assert "总耗时 %10ms" in text
        assert ".arg(_msDisplay(base.total_ms))" in text
        assert ".arg(_msDisplay(compare.total_ms))" in text
        assert "总耗时 %6ms" in text
        assert "deltaTotal" in text
        assert ".arg(deltaTotal)" in text

    def test_adr_exists_and_states_scope(self) -> None:
        assert ADR.exists()
        text = ADR.read_text(encoding="utf-8")
        assert "total_ms" in text
        assert "build_daily_range_ranking" in text
        assert "build_daily_range_comparison" in text
        assert "totals_delta" in text
