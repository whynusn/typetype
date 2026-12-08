"""Phase 40 完成宣告收口门禁（见 ADR-228）。

审计 Phase 40 的既定范围是否全部落地：part1 按日明细区间榜单
与双区间对比总耗时字段（榜单 totals 直取区间汇总已取整 1 位的
原值加总，不由 avg_ms 反推，totals 不受 min_count 影响；对比
totals_delta 为未舍入原值之差再取整 1 位、可为负；Adapter 两路
导出校验纳管 total_ms；设置页榜单行、对比基准 / 对比行与总量
差行末尾追加总耗时，既有顺序文案不动；CLI daily-range-ranking /
daily-range-comparison 直通领域 dict 自动同口径）。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
只把 part1 既定范围固化为自动化门禁并宣告 Phase 40 完成。
不联网、不启动 UI；QML 真实加载由 tests/ui_probe 冒烟覆盖。

编号说明：Phase 40 的 ADR 是连续的——227（part1），本收口为 228。
"""

import json
from pathlib import Path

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
SECTION = REPO_ROOT / "src/qml/settings/CharStatsSyncSection.qml"
PART1_TEST = REPO_ROOT / "tests/test_phase40_part1_ranking_comparison_total_time.py"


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


def _read_adr(number: int) -> str:
    matches = sorted((REPO_ROOT / "docs" / "decisions").glob(f"{number}-*.md"))
    assert len(matches) == 1, f"ADR-{number} 必须恰有一篇"
    return matches[0].read_text(encoding="utf-8")


def _handler_body(qml: str, handler: str) -> str:
    start = qml.index(f"function {handler}(")
    try:
        end = qml.index("function ", start + 1)
    except ValueError:
        end = len(qml)
    return qml[start:end]


def _adapter(tmp_path: Path, rows: list[DailyCharStat]) -> CharStatsAdapter:
    _seed_repo(tmp_path, "s.db", rows)
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / "s.db"))
    _adapter = CharStatsAdapter(char_stats_service=CharStatsService(repository=repo))
    _adapter._thread_pool = SyncThreadPool()
    return _adapter


class TestPhase40Adrs:
    def test_part1_and_closure_adrs_exist(self):
        part1 = _read_adr(227)
        assert "按日明细区间榜单与双区间对比总耗时字段" in part1
        assert "total_ms" in part1
        closure = _read_adr(228)
        assert "完成" in closure
        assert "区间榜单" in closure
        assert "区间对比" in closure
        # 收口 ADR 必须明言仍未做的事项，不许把阻塞项写成已完成。
        assert "多设备水位同步" in closure
        assert "52dazi" in closure

    def test_part1_test_file_still_present(self):
        assert PART1_TEST.exists(), "Phase 40-part1 测试文件必须仍在"


class TestRankingComparisonTotalMsInvariants:
    def test_ranking_totals_are_six_keys(self):
        ranking = build_daily_range_ranking(
            [_row("2026-10-01", "的", count=10, total_ms=2500.0)],
            "2026-10-01",
            "2026-10-01",
        )
        assert set(ranking["totals"].keys()) == {
            "distinct_chars",
            "total_keystrokes",
            "total_errors",
            "error_rate",
            "avg_ms",
            "total_ms",
        }
        assert ranking["totals"]["total_ms"] == 2500.0

    def test_comparison_delta_is_six_keys(self):
        result = build_daily_range_comparison(
            [_row("2026-10-01", "的", count=10, total_ms=2500.0)],
            "2026-10-01",
            "2026-10-01",
            "2026-10-01",
            "2026-10-01",
        )
        assert set(result["totals_delta"].keys()) == {
            "distinct_chars",
            "total_keystrokes",
            "total_errors",
            "error_rate_pp",
            "avg_ms",
            "total_ms",
        }
        assert result["totals_delta"]["total_ms"] == 0.0

    def test_same_avg_different_total_ranking(self):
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

    def test_same_avg_different_total_delta_is_negative(self):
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

    def test_delta_is_unrounded_difference_rounded(self):
        # 未舍入差 -0.05 取整为 -0.1，而两区间已取整 total_ms
        # （各 0.1）之差为 0.0——本轮口径取前者。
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

    def test_empty_ranges_are_zero(self):
        ranking = build_daily_range_ranking([], "2026-10-01", "2026-10-03")
        assert ranking["totals"]["total_ms"] == 0.0
        result = build_daily_range_comparison(
            [], "2026-10-01", "2026-10-03", "2026-10-05", "2026-10-06"
        )
        assert result["totals_delta"]["total_ms"] == 0.0
        assert result["base"]["total_ms"] == 0.0
        assert result["compare"]["total_ms"] == 0.0

    def test_out_of_range_rows_ignored(self):
        ranking = build_daily_range_ranking(
            [_row("2026-10-05", "的", count=10, total_ms=9999.0)],
            "2026-10-01",
            "2026-10-02",
        )
        assert ranking["totals"]["total_ms"] == 0.0
        result = build_daily_range_comparison(
            [_row("2026-10-05", "的", count=10, total_ms=9999.0)],
            "2026-10-01",
            "2026-10-02",
            "2026-10-03",
            "2026-10-04",
        )
        assert result["totals_delta"]["total_ms"] == 0.0

    def test_ranking_totals_ignore_min_count(self):
        ranking = build_daily_range_ranking(
            [
                _row("2026-10-01", "的", count=10, total_ms=2500.0),
                _row("2026-10-01", "我", count=3, total_ms=900.0),
            ],
            "2026-10-01",
            "2026-10-02",
            min_count=5,
        )
        assert ranking["totals"]["total_ms"] == 3400.0
        assert all(e["ch"] != "我" for e in ranking["weakest_by_error_rate"])

    def test_view_export_round_trip_shares_total_ms(self, tmp_path: Path):
        adapter = _adapter(
            tmp_path,
            [
                _row("2026-10-01", "的", count=10, errors=1, total_ms=2500.0),
                _row("2026-10-02", "我", count=10, errors=0, total_ms=2000.0),
            ],
        )
        captured: dict[str, list] = {
            "ranking_loaded": [],
            "ranking_exported": [],
            "ranking_failed": [],
            "comparison_loaded": [],
            "comparison_exported": [],
            "comparison_failed": [],
        }
        adapter.charStatsDailyRangeRankingLoaded.connect(
            captured["ranking_loaded"].append
        )
        adapter.charStatsDailyRangeRankingExported.connect(
            captured["ranking_exported"].append
        )
        adapter.charStatsDailyRangeRankingExportFailed.connect(
            captured["ranking_failed"].append
        )
        adapter.charStatsDailyRangeComparisonLoaded.connect(
            captured["comparison_loaded"].append
        )
        adapter.charStatsDailyRangeComparisonExported.connect(
            captured["comparison_exported"].append
        )
        adapter.charStatsDailyRangeComparisonExportFailed.connect(
            captured["comparison_failed"].append
        )
        adapter.loadDailyRangeRanking("2026-10-01", "2026-10-02")
        assert captured["ranking_failed"] == []
        assert len(captured["ranking_loaded"]) == 1
        viewed_ranking = captured["ranking_loaded"][0]
        assert viewed_ranking["totals"]["total_ms"] == 4500.0
        ranking_out = tmp_path / "ranking.json"
        adapter.exportDailyRangeRanking("2026-10-01", "2026-10-02", str(ranking_out))
        assert captured["ranking_failed"] == []
        exported_ranking = json.loads(ranking_out.read_text(encoding="utf-8"))
        assert exported_ranking == viewed_ranking

        adapter.loadDailyRangeComparison(
            "2026-10-01", "2026-10-01", "2026-10-02", "2026-10-02"
        )
        assert captured["comparison_failed"] == []
        assert len(captured["comparison_loaded"]) == 1
        viewed_comparison = captured["comparison_loaded"][0]
        assert viewed_comparison["totals_delta"]["total_ms"] == -500.0
        comparison_out = tmp_path / "comparison.json"
        adapter.exportDailyRangeComparison(
            "2026-10-01",
            "2026-10-01",
            "2026-10-02",
            "2026-10-02",
            str(comparison_out),
        )
        assert captured["comparison_failed"] == []
        exported_comparison = json.loads(comparison_out.read_text(encoding="utf-8"))
        assert exported_comparison == viewed_comparison

    def test_damaged_exports_still_rejected(self, tmp_path: Path):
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


class TestPhase40QmlSurface:
    def test_ranking_line_has_nine_slots_in_order(self):
        qml = SECTION.read_text(encoding="utf-8")
        body = _handler_body(qml, "onCharStatsDailyRangeRankingLoaded")
        args = [
            "data.start_day",
            "data.end_day",
            "totals.distinct_chars",
            "totals.total_keystrokes",
            "totals.total_errors",
            "totals.error_rate",
            "totals.avg_ms",
            "data.days_with_records",
            "totals.total_ms",
        ]
        positions = [body.index(arg) for arg in args]
        assert positions == sorted(positions), "榜单展示行九项顺序必须与 part1 一致"
        assert "总耗时 %9ms" in body

    def test_comparison_lines_have_ten_and_six_slots_in_order(self):
        qml = SECTION.read_text(encoding="utf-8")
        body = _handler_body(qml, "onCharStatsDailyRangeComparisonLoaded")
        base_args = [
            "base.start_day",
            "base.end_day",
            "base.days_in_range",
            "base.days_with_records",
            "base.distinct_chars",
            "base.total_keystrokes",
            "base.total_errors",
            "base.error_rate",
            "base.avg_ms",
            "base.total_ms",
        ]
        positions = [body.index(arg) for arg in base_args]
        assert positions == sorted(positions), "对比基准行十项顺序必须与 part1 一致"
        assert "总耗时 %10ms" in body
        # 总量差六项的顺序以 qsTr 文本后的 .arg 链为准（变量定义
        # 行的顺序是击键 / 错误 / 字数，与 .arg 链不同，不得混用）。
        delta_body = body[body.index("总量差") :]
        delta_args = [
            "deltaChars",
            "deltaKeys",
            "deltaErrors",
            "deltaRate",
            "deltaAvg",
            "deltaTotal",
        ]
        positions = [delta_body.index(arg) for arg in delta_args]
        assert positions == sorted(positions), "总量差行六项顺序必须与 part1 一致"
        assert "总耗时 %6ms" in body

    def test_loaded_sets_and_failed_clears(self):
        qml = SECTION.read_text(encoding="utf-8")
        ranking_loaded = _handler_body(qml, "onCharStatsDailyRangeRankingLoaded")
        assert "dailyRangeRankingLoaded = true" in ranking_loaded
        ranking_failed = _handler_body(qml, "onCharStatsDailyRangeRankingFailed")
        assert "dailyRangeRankingLoaded = false" in ranking_failed
        comparison_loaded = _handler_body(qml, "onCharStatsDailyRangeComparisonLoaded")
        assert "dailyRangeComparisonLoaded = true" in comparison_loaded
        comparison_failed = _handler_body(qml, "onCharStatsDailyRangeComparisonFailed")
        assert "dailyRangeComparisonLoaded = false" in comparison_failed
        assert 'dailyRangeComparisonDeltaText = ""' in comparison_failed

    def test_export_does_not_touch_displayed_payloads(self):
        qml = SECTION.read_text(encoding="utf-8")
        ranking_exported = _handler_body(qml, "onCharStatsDailyRangeRankingExported")
        assert "dailyRangeRankingStatusText =" in ranking_exported
        assert "dailyRangeRankingTotalsText =" not in ranking_exported
        comparison_exported = _handler_body(
            qml, "onCharStatsDailyRangeComparisonExported"
        )
        assert "dailyRangeComparisonStatusText =" in comparison_exported
        assert "dailyRangeComparisonBaseText =" not in comparison_exported
        assert "dailyRangeComparisonDeltaText =" not in comparison_exported
