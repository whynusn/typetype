"""Phase 39 完成宣告收口门禁（见 ADR-226）。

审计 Phase 39 的既定范围是否全部落地：part1 按日明细区间汇总
总耗时字段（build_daily_range_summary 新增 total_ms——区间内
全部日行 total_ms 原值加总，1 位小数，非 avg_ms 反推；Adapter
导出校验纳管 total_ms；设置页区间汇总展示行末尾追加总耗时，
既有十项顺序文案不动；CLI daily-summary 与查看 / 导出直通
汇总 dict 自动同口径；区间榜单 / 对比 totals 本轮不动）。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
只把 part1 既定范围固化为自动化门禁并宣告 Phase 39 完成。
不联网、不启动 UI；QML 真实加载由 tests/ui_probe 冒烟覆盖。

编号说明：Phase 39 的 ADR 是连续的——225（part1），本收口为 226。
"""

import json
from pathlib import Path

from src.backend.domain.services.char_daily_report import (
    build_daily_range_comparison,
    build_daily_range_ranking,
    build_daily_range_summary,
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
PART1_TEST = REPO_ROOT / "tests/test_phase39_part1_daily_range_total_time.py"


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


class TestPhase39Adrs:
    def test_part1_and_closure_adrs_exist(self):
        part1 = _read_adr(225)
        assert "按日明细区间汇总总耗时字段" in part1
        assert "total_ms" in part1
        closure = _read_adr(226)
        assert "完成" in closure
        assert "区间汇总" in closure
        # 收口 ADR 必须明言仍未做的事项，不许把阻塞项与后续候选写成已完成。
        assert "多设备水位同步" in closure
        assert "52dazi" in closure
        assert "区间榜单" in closure
        assert "区间对比" in closure

    def test_part1_test_file_still_present(self):
        assert PART1_TEST.exists(), "Phase 39-part1 测试文件必须仍在"


class TestRangeTotalMsInvariants:
    def test_same_avg_different_total(self):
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

    def test_total_is_raw_sum_rounded_not_back_calculated(self):
        # 原值加总 1234.56 → 1234.6；avg_ms（61.7）× 20 次反推得 1234.0，
        # 两者不同，故本断言能区分“原值加总”与“平均值反推”两种口径。
        summary = build_daily_range_summary(
            [
                _row("2026-10-01", "的", count=10, total_ms=1000.04),
                _row("2026-10-02", "我", count=10, total_ms=234.52),
            ],
            "2026-10-01",
            "2026-10-02",
        )
        assert summary["total_ms"] == 1234.6
        assert summary["total_ms"] != round(summary["avg_ms"] * 20, 1)

    def test_out_of_range_rows_ignored(self):
        summary = build_daily_range_summary(
            [_row("2026-10-05", "的", count=10, total_ms=9999.0)],
            "2026-10-01",
            "2026-10-02",
        )
        assert summary["total_ms"] == 0.0
        assert summary["total_keystrokes"] == 0

    def test_empty_range_is_zero(self):
        summary = build_daily_range_summary([], "2026-10-01", "2026-10-03")
        assert summary["total_ms"] == 0.0
        assert summary["days_with_records"] == 0

    def test_view_export_round_trip_shares_total_ms(self, tmp_path: Path):
        adapter = _adapter(
            tmp_path,
            [
                _row("2026-10-01", "的", count=10, errors=1, total_ms=2500.0),
                _row("2026-10-02", "我", count=10, errors=0, total_ms=2000.0),
            ],
        )
        captured: dict[str, list] = {
            "loaded": [],
            "failed": [],
            "exported": [],
            "export_failed": [],
        }
        adapter.charStatsDailyRangeSummaryLoaded.connect(captured["loaded"].append)
        adapter.charStatsDailyRangeSummaryFailed.connect(captured["failed"].append)
        adapter.charStatsDailyRangeSummaryExported.connect(captured["exported"].append)
        adapter.charStatsDailyRangeSummaryExportFailed.connect(
            captured["export_failed"].append
        )
        adapter.loadDailyRangeSummary("2026-10-01", "2026-10-02")
        assert captured["failed"] == []
        assert len(captured["loaded"]) == 1
        viewed = captured["loaded"][0]
        assert viewed["total_ms"] == 4500.0
        out = tmp_path / "summary.json"
        adapter.exportDailyRangeSummary("2026-10-01", "2026-10-02", str(out))
        assert captured["export_failed"] == []
        assert len(captured["exported"]) == 1
        exported = json.loads(out.read_text(encoding="utf-8"))
        assert exported == viewed

    def test_empty_interval_is_loaded_not_failed(self, tmp_path: Path):
        adapter = _adapter(tmp_path, [])
        captured: dict[str, list] = {"loaded": [], "failed": []}
        adapter.charStatsDailyRangeSummaryLoaded.connect(captured["loaded"].append)
        adapter.charStatsDailyRangeSummaryFailed.connect(captured["failed"].append)
        adapter.loadDailyRangeSummary("2026-10-01", "2026-10-03")
        assert captured["failed"] == []
        assert len(captured["loaded"]) == 1
        assert captured["loaded"][0]["total_ms"] == 0.0
        assert captured["loaded"][0]["days_with_records"] == 0

    def test_damaged_summary_export_still_rejected(self, tmp_path: Path):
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


class TestPhase39QmlSurface:
    def test_summary_line_has_eleven_slots_in_order(self):
        qml = SECTION.read_text(encoding="utf-8")
        body = _handler_body(qml, "onCharStatsDailyRangeSummaryLoaded")
        args = [
            "data.start_day",
            "data.end_day",
            "data.days_in_range",
            "data.days_with_records",
            "data.days_without_records",
            "data.distinct_chars",
            "data.total_keystrokes",
            "data.total_errors",
            "data.error_rate",
            "data.avg_ms",
            "data.total_ms",
        ]
        positions = [body.index(arg) for arg in args]
        assert positions == sorted(positions), "展示行十一项顺序必须与 part1 一致"
        assert "总耗时 %11ms" in body

    def test_old_ten_items_unchanged(self):
        qml = SECTION.read_text(encoding="utf-8")
        assert (
            "共 %3 天，有记录 %4 天，无记录 %5 天，去重 %6 字，"
            "击键 %7 次，错误 %8 次，错误率 %9%，平均耗时 %10ms"
        ) in qml

    def test_loaded_sets_and_failed_clears(self):
        qml = SECTION.read_text(encoding="utf-8")
        loaded = _handler_body(qml, "onCharStatsDailyRangeSummaryLoaded")
        assert "dailyRangeSummaryLoaded = true" in loaded
        assert "dailyRangeSummaryText =" in loaded
        failed = _handler_body(qml, "onCharStatsDailyRangeSummaryFailed")
        assert "dailyRangeSummaryLoaded = false" in failed
        assert 'dailyRangeSummaryText = ""' in failed

    def test_export_does_not_touch_displayed_summary(self):
        qml = SECTION.read_text(encoding="utf-8")
        exported = _handler_body(qml, "onCharStatsDailyRangeSummaryExported")
        assert "dailyRangeSummaryStatusText =" in exported
        assert "dailyRangeSummaryText =" not in exported
        export_failed = _handler_body(qml, "onCharStatsDailyRangeSummaryExportFailed")
        assert "dailyRangeSummaryStatusText =" in export_failed
        assert "dailyRangeSummaryText =" not in export_failed

    def test_ranking_and_comparison_totals_untouched(self):
        # Phase 40-part1（见 ADR-227）门禁演进：本测试原断言榜单 /
        # 对比 totals 不含 total_ms；Phase 40 起两者跟随区间汇总
        # 下发 total_ms，故该“不动”断言改为六项全等断言——
        # 其余五项口径原样不动，只作加法追加。旧断言的历史含义
        # 见 ADR-226：Phase 39 收口时榜单 / 对比确实未动。
        rows = [_row("2026-10-01", "的", count=10, total_ms=2500.0)]
        ranking = build_daily_range_ranking(rows, "2026-10-01", "2026-10-01")
        assert set(ranking["totals"].keys()) == {
            "distinct_chars",
            "total_keystrokes",
            "total_errors",
            "error_rate",
            "avg_ms",
            "total_ms",
        }
        assert ranking["totals"]["total_ms"] == 2500.0
        comparison = build_daily_range_comparison(
            rows,
            "2026-10-01",
            "2026-10-01",
            "2026-10-01",
            "2026-10-01",
        )
        assert set(comparison["totals_delta"].keys()) == {
            "distinct_chars",
            "total_keystrokes",
            "total_errors",
            "error_rate_pp",
            "avg_ms",
            "total_ms",
        }
        assert comparison["totals_delta"]["total_ms"] == 0.0
        qml = SECTION.read_text(encoding="utf-8")
        ranking_body = _handler_body(qml, "onCharStatsDailyRangeRankingLoaded")
        assert "总耗时 %9ms" in ranking_body
        comparison_body = _handler_body(qml, "onCharStatsDailyRangeComparisonLoaded")
        assert "总耗时 %10ms" in comparison_body
        assert "总耗时 %6ms" in comparison_body
