"""Phase 43 完成宣告收口门禁（见 ADR-234）。

审计 Phase 43 的既定范围是否全部落地：part1 区间单字榜单
条目总耗时字段（三榜条目新增 totalMs = 该字区间内 total_ms
原值加总 1 位小数，不由 avgMs × charCount 反推；空区间三榜
为空；条目仍不含 day / minMs / maxMs；Adapter 区间榜单导出
校验纳管条目 totalMs；设置页区间榜单三档文本行末尾追加条目
总耗时，既有顺序文案不动；CLI daily-range-ranking 直通领域
dict 自动同口径）。本轮不新增任何统计口径、载体格式、合并
语义与界面组件：只把 part1 既定范围固化为自动化门禁并宣告
Phase 43 完成。不联网、不启动 UI；QML 真实加载由
tests/ui_probe 冒烟覆盖。

编号说明：Phase 43 的 ADR 是连续的——233（part1），本收口为 234。
"""

import argparse
import importlib.util
import json
import sys
from pathlib import Path

from src.backend.domain.services.char_daily_report import build_daily_range_ranking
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
PART1_TEST = REPO_ROOT / "tests/test_phase43_part1_range_ranking_entry_total_time.py"

_spec = importlib.util.spec_from_file_location("char_stats_sync_cli_43c", SCRIPT)
assert _spec is not None and _spec.loader is not None
cli = importlib.util.module_from_spec(_spec)
sys.modules["char_stats_sync_cli_43c"] = cli
_spec.loader.exec_module(cli)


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


class TestPhase43Adrs:
    def test_part1_and_closure_adrs_exist(self):
        part1 = _read_adr(233)
        assert "区间单字榜单条目总耗时字段" in part1
        assert "totalMs" in part1
        closure = _read_adr(234)
        assert "完成" in closure
        assert "区间单字榜单条目" in closure
        # 收口 ADR 必须明言仍未做的事项，不许把阻塞项写成已完成。
        assert "多设备水位同步" in closure
        assert "52dazi" in closure
        assert "双区间对比条目" in closure

    def test_part1_test_file_still_present(self):
        assert PART1_TEST.exists(), "Phase 43-part1 测试文件必须仍在"


class TestEntryTotalMsInvariants:
    def test_same_avg_different_total_is_visible_on_entries(self) -> None:
        rows = [
            _row("2026-10-01", "的", count=10, errors=1, total_ms=1000.0),
            _row("2026-10-01", "我", count=5, errors=0, total_ms=500.0),
        ]
        ranking = build_daily_range_ranking(rows, "2026-10-01", "2026-10-01")
        by_char = {e["ch"]: e for e in ranking["slowest_by_avg_ms"]}
        assert by_char["的"]["avgMs"] == 100.0
        assert by_char["我"]["avgMs"] == 100.0
        assert by_char["的"]["totalMs"] == 1000.0
        assert by_char["我"]["totalMs"] == 500.0

    def test_entry_total_is_original_sum_not_avg_times_count(self) -> None:
        rows = [
            _row("2026-10-01", "的", count=2, errors=0, total_ms=100.04),
            _row("2026-10-02", "的", count=2, errors=0, total_ms=100.04),
            _row("2026-10-03", "的", count=2, errors=0, total_ms=100.04),
        ]
        ranking = build_daily_range_ranking(
            rows, "2026-10-01", "2026-10-03", min_count=5
        )
        entry = ranking["most_practiced"][0]
        assert entry["avgMs"] == 50.0
        assert entry["totalMs"] == 300.1
        assert entry["totalMs"] != round(entry["avgMs"] * entry["charCount"], 1)

    def test_all_three_lists_carry_exact_six_keys_no_day_extremes(self) -> None:
        rows = [
            _row("2026-10-01", "的", count=10, errors=1, total_ms=2500.0),
            _row("2026-10-01", "我", count=20, errors=0, total_ms=4000.0),
            _row("2026-10-03", "的", count=5, errors=1, total_ms=1000.0),
        ]
        ranking = build_daily_range_ranking(rows, "2026-10-01", "2026-10-03")
        for key in (
            "weakest_by_error_rate",
            "slowest_by_avg_ms",
            "most_practiced",
        ):
            for entry in ranking[key]:
                assert set(entry.keys()) == {
                    "ch",
                    "charCount",
                    "errorCharCount",
                    "errorRate",
                    "avgMs",
                    "totalMs",
                }
        assert ranking["weakest_by_error_rate"][0]["totalMs"] == 3500.0
        assert "minMs" not in ranking["weakest_by_error_rate"][0]
        assert "maxMs" not in ranking["weakest_by_error_rate"][0]
        assert "day" not in ranking["weakest_by_error_rate"][0]

    def test_empty_range_has_no_entries(self) -> None:
        ranking = build_daily_range_ranking([], "2026-10-01", "2026-10-03")
        assert ranking["weakest_by_error_rate"] == []
        assert ranking["slowest_by_avg_ms"] == []
        assert ranking["most_practiced"] == []
        assert ranking["totals"]["total_ms"] == 0.0

    def test_entry_totals_ignore_min_count(self) -> None:
        # 未达标字不进榜，但其总耗时仍计入区间 totals（与
        # Phase 40 收口同款：totals 不受 min_count 影响）。
        rows = [
            _row("2026-10-01", "的", count=10, errors=1, total_ms=2500.0),
            _row("2026-10-01", "我", count=3, errors=0, total_ms=900.0),
        ]
        ranking = build_daily_range_ranking(
            rows, "2026-10-01", "2026-10-01", min_count=5
        )
        assert ranking["totals"]["total_ms"] == 3400.0
        assert all(e["ch"] != "我" for e in ranking["weakest_by_error_rate"])
        assert ranking["weakest_by_error_rate"][0]["totalMs"] == 2500.0

    def test_out_of_range_rows_do_not_count(self) -> None:
        rows = [
            _row("2026-10-01", "的", count=10, errors=1, total_ms=2500.0),
            _row("2026-10-05", "是", count=10, errors=0, total_ms=9999.0),
        ]
        ranking = build_daily_range_ranking(rows, "2026-10-01", "2026-10-02")
        assert ranking["totals"]["total_ms"] == 2500.0
        assert [e["ch"] for e in ranking["weakest_by_error_rate"]] == ["的"]


class TestServiceCliAdapterEntryTotalMs:
    def test_service_passthrough(self, tmp_path: Path) -> None:
        _seed_repo(
            tmp_path,
            "s.db",
            [_row("2026-10-01", "的", count=10, errors=1, total_ms=2500.0)],
        )
        repo = SqliteCharStatsRepository(db_path=str(tmp_path / "s.db"))
        service = CharStatsService(repository=repo)
        ranking = service.daily_range_ranking("2026-10-01", "2026-10-01")
        assert ranking["weakest_by_error_rate"][0]["totalMs"] == 2500.0

    def test_cli_payload_carries_entry_total_ms_and_is_read_only(
        self, tmp_path: Path, capsys
    ) -> None:
        db = str(tmp_path / "s.db")
        _seed_repo(
            tmp_path,
            "s.db",
            [
                _row("2026-10-01", "的", count=10, errors=1, total_ms=2500.0),
                _row("2026-10-02", "的", count=5, errors=0, total_ms=1000.0),
            ],
        )
        assert (
            cli._cmd_daily_range_ranking(
                argparse.Namespace(
                    start="2026-10-01",
                    end="2026-10-02",
                    db=db,
                    out=None,
                    top_n=10,
                    min_count=5,
                )
            )
            == 0
        )
        payload = json.loads(capsys.readouterr().out)
        assert payload["weakest_by_error_rate"][0]["totalMs"] == 3500.0
        repo = SqliteCharStatsRepository(db_path=db)
        try:
            repo.init_db()
            assert len(repo.get_daily_range("2026-10-01", "2026-10-02")) == 2
        finally:
            repo.close()

    def test_view_export_round_trip_shares_entry_total_ms(self, tmp_path: Path) -> None:
        _seed_repo(
            tmp_path,
            "s.db",
            [_row("2026-10-01", "的", count=10, errors=1, total_ms=2500.0)],
        )
        repo = SqliteCharStatsRepository(db_path=str(tmp_path / "s.db"))
        adapter = CharStatsAdapter(char_stats_service=CharStatsService(repository=repo))
        adapter._thread_pool = SyncThreadPool()
        captured: dict[str, list] = {
            "loaded": [],
            "exported": [],
            "failed": [],
        }
        adapter.charStatsDailyRangeRankingLoaded.connect(captured["loaded"].append)
        adapter.charStatsDailyRangeRankingExported.connect(captured["exported"].append)
        adapter.charStatsDailyRangeRankingExportFailed.connect(
            captured["failed"].append
        )
        adapter.loadDailyRangeRanking("2026-10-01", "2026-10-01")
        assert captured["loaded"][0]["weakest_by_error_rate"][0]["totalMs"] == 2500.0
        out = tmp_path / "ranking.json"
        adapter.exportDailyRangeRanking("2026-10-01", "2026-10-01", str(out))
        assert captured["failed"] == []
        payload = json.loads(out.read_text(encoding="utf-8"))
        assert payload["weakest_by_error_rate"][0]["totalMs"] == 2500.0
        assert payload == captured["loaded"][0]

    def test_damaged_entry_missing_total_ms_fails_without_writing(
        self, tmp_path: Path
    ) -> None:
        ranking = build_daily_range_ranking(
            [_row("2026-10-01", "的", count=10, errors=1, total_ms=2500.0)],
            "2026-10-01",
            "2026-10-01",
        )
        ranking["weakest_by_error_rate"][0].pop("totalMs")

        class _DamagedService:
            def daily_range_ranking(self, *args, **kwargs):
                return ranking

        adapter = CharStatsAdapter(char_stats_service=_DamagedService())  # type: ignore[arg-type]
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


class TestPhase43QmlSurface:
    def test_ranking_totals_line_keeps_order_and_appends_total(self):
        qml = SECTION.read_text(encoding="utf-8")
        body = _handler_body(qml, "onCharStatsDailyRangeRankingLoaded")
        args = [
            "totals.distinct_chars",
            "totals.total_keystrokes",
            "totals.total_errors",
            "totals.error_rate",
            "totals.avg_ms",
            "data.days_with_records",
            "totals.total_ms",
        ]
        positions = [body.index(arg) for arg in args]
        assert positions == sorted(positions), "榜单总量行各项顺序必须与 part1 一致"
        assert "总耗时 %9ms" in body

    def test_formatter_appends_entry_total_in_all_three_modes(self):
        text = SECTION.read_text(encoding="utf-8")
        start = text.index("function _formatDailyRangeRankingEntries")
        end = text.index("function _formatDailyRangeComparisonEntries")
        formatter = text[start:end]
        # 三档（error / slow / count）各有一处 e.totalMs 与“总耗时”。
        assert formatter.count("e.totalMs") == 3
        assert formatter.count("总耗时") == 3

    def test_loaded_sets_display_and_entries(self):
        qml = SECTION.read_text(encoding="utf-8")
        loaded = _handler_body(qml, "onCharStatsDailyRangeRankingLoaded")
        assert "dailyRangeRankingLoaded = true" in loaded
        assert "dailyRangeRankingTotalsText =" in loaded
        assert (
            'dailyRangeRankingWeakestText = _formatDailyRangeRankingEntries(data.weakest_by_error_rate, "error")'
            in loaded
        )
        assert (
            'dailyRangeRankingSlowestText = _formatDailyRangeRankingEntries(data.slowest_by_avg_ms, "slow")'
            in loaded
        )
        assert (
            'dailyRangeRankingMostText = _formatDailyRangeRankingEntries(data.most_practiced, "count")'
            in loaded
        )
        assert "dailyRangeRankingWeakestEntries =" in loaded
        assert "dailyRangeRankingSlowestEntries =" in loaded
        assert "dailyRangeRankingMostEntries =" in loaded

    def test_failed_clears_entries_but_not_display_texts(self):
        # 榜单生成失败处理器清 Loaded 与三榜条目列表、设状态行；
        # 它本身不设总量行与三榜文本，门禁如实锁死该语义，
        # 不虚构一个“清空文本”的行为。
        qml = SECTION.read_text(encoding="utf-8")
        failed = _handler_body(qml, "onCharStatsDailyRangeRankingFailed")
        assert "dailyRangeRankingLoaded = false" in failed
        assert "dailyRangeRankingWeakestEntries = []" in failed
        assert "dailyRangeRankingSlowestEntries = []" in failed
        assert "dailyRangeRankingMostEntries = []" in failed
        assert "dailyRangeRankingStatusText =" in failed
        assert "dailyRangeRankingTotalsText =" not in failed
        assert "dailyRangeRankingWeakestText =" not in failed
        assert "dailyRangeRankingSlowestText =" not in failed
        assert "dailyRangeRankingMostText =" not in failed

    def test_export_only_touches_status_text(self):
        qml = SECTION.read_text(encoding="utf-8")
        exported = _handler_body(qml, "onCharStatsDailyRangeRankingExported")
        assert "dailyRangeRankingStatusText =" in exported
        assert "dailyRangeRankingTotalsText =" not in exported
        assert "dailyRangeRankingWeakestText =" not in exported
        assert "dailyRangeRankingLoaded" not in exported
        assert "dailyRangeRankingWeakestEntries" not in exported
        failed = _handler_body(qml, "onCharStatsDailyRangeRankingExportFailed")
        assert "dailyRangeRankingStatusText =" in failed
        assert "dailyRangeRankingTotalsText =" not in failed
        assert "dailyRangeRankingLoaded" not in failed
        assert "dailyRangeRankingWeakestEntries" not in failed
