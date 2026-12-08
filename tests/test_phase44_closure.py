"""Phase 44 完成宣告收口门禁（见 ADR-236）。

审计 Phase 44 的既定范围是否全部落地：part1（ADR-235：双区间
对比变化榜两榜条目新增 baseTotalMs / compareTotalMs——各区间
内 total_ms 原值加总 1 位小数，不由 avgMs × 次数反推；不新增
deltaTotalMs；Adapter 对比导出校验纳管两端总耗时；设置页变化
榜文本行末尾追加两端总耗时，既有顺序文案不动；发散图不动；
CLI daily-range-comparison 直通领域 dict 自动同口径）。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
只把 part1 既定范围固化为自动化门禁并宣告 Phase 44 完成。
不联网、不启动 UI；QML 真实加载由 tests/ui_probe 冒烟覆盖。

编号说明：Phase 44 的 ADR 是连续的——235（part1），本收口为 236。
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
CHART = REPO_ROOT / "src/qml/settings/DailyRangeComparisonDeltaChart.qml"
PART1_TEST = REPO_ROOT / "tests/test_phase44_part1_range_comparison_entry_total_time.py"

_spec = importlib.util.spec_from_file_location("char_stats_sync_cli_44c", SCRIPT)
assert _spec is not None and _spec.loader is not None
cli = importlib.util.module_from_spec(_spec)
sys.modules["char_stats_sync_cli_44c"] = cli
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


class TestPhase44Adrs:
    def test_part1_and_closure_adrs_exist(self):
        part1 = _read_adr(235)
        assert "双区间对比条目两端总耗时字段" in part1
        assert "baseTotalMs" in part1
        assert "compareTotalMs" in part1
        closure = _read_adr(236)
        assert "完成" in closure
        assert "双区间对比条目" in closure
        # 收口 ADR 必须明言仍未做的事项，不许把阻塞项写成已完成。
        assert "多设备水位同步" in closure
        assert "52dazi" in closure
        assert "累计报告与单日榜单条目" in closure

    def test_part1_test_file_still_present(self):
        assert PART1_TEST.exists(), "Phase 44-part1 测试文件必须仍在"


class TestEntryTotalMsInvariants:
    def test_same_avg_different_total_visible_on_both_ends(self) -> None:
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
        assert entry["compareTotalMs"] != round(
            entry["compareAvgMs"] * entry["compareCount"], 1
        )

    def test_both_lists_carry_exact_eleven_keys_no_delta_total(self) -> None:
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
                assert "deltaTotalMs" not in entry

    def test_empty_ranges_have_no_entries(self) -> None:
        result = build_daily_range_comparison(
            [], "2026-10-01", "2026-10-03", "2026-10-05", "2026-10-06"
        )
        assert result["most_improved"] == []
        assert result["most_worsened"] == []
        assert result["totals_delta"]["total_ms"] == 0.0

    def test_totals_ignore_min_count(self) -> None:
        # 未达标字不进榜，但其总耗时仍计入两区间 totals 与差值
        # （与 Phase 40 收口同款：totals 不受 min_count 影响）。
        rows = [
            _row("2026-10-01", "的", count=3, errors=1, total_ms=900.0),
            _row("2026-10-02", "的", count=3, errors=0, total_ms=600.0),
        ]
        result = build_daily_range_comparison(
            rows,
            "2026-10-01",
            "2026-10-01",
            "2026-10-02",
            "2026-10-02",
            min_count=5,
        )
        assert result["most_improved"] == []
        assert result["most_worsened"] == []
        assert result["base"]["total_ms"] == 900.0
        assert result["compare"]["total_ms"] == 600.0
        assert result["totals_delta"]["total_ms"] == -300.0

    def test_out_of_range_and_single_side_rows(self) -> None:
        rows = [
            _row("2026-10-01", "的", count=10, errors=5, total_ms=2000.0),
            _row("2026-10-02", "的", count=10, errors=1, total_ms=2000.0),
            _row("2026-10-01", "他", count=10, errors=2, total_ms=2000.0),
            _row("2026-10-09", "的", count=10, errors=10, total_ms=9999.0),
        ]
        result = build_daily_range_comparison(
            rows, "2026-10-01", "2026-10-01", "2026-10-02", "2026-10-02"
        )
        # 只在基准出现的“他”不进榜，但仍计入基准 totals；
        # 区间外行既不进榜、也不计入 totals。
        assert [e["ch"] for e in result["most_improved"]] == ["的"]
        assert result["most_improved"][0]["baseTotalMs"] == 2000.0
        assert result["most_improved"][0]["compareTotalMs"] == 2000.0
        assert result["base"]["total_ms"] == 4000.0
        assert result["compare"]["total_ms"] == 2000.0


class TestServiceCliAdapterEntryTotals:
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
        repo = SqliteCharStatsRepository(db_path=db)
        try:
            repo.init_db()
            assert len(repo.get_daily_range("2026-10-01", "2026-10-02")) == 2
        finally:
            repo.close()

    def test_view_export_round_trip_shares_entry_totals(self, tmp_path: Path) -> None:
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
        captured: dict[str, list] = {
            "loaded": [],
            "exported": [],
            "failed": [],
        }
        adapter.charStatsDailyRangeComparisonLoaded.connect(captured["loaded"].append)
        adapter.charStatsDailyRangeComparisonExported.connect(
            captured["exported"].append
        )
        adapter.charStatsDailyRangeComparisonExportFailed.connect(
            captured["failed"].append
        )
        adapter.loadDailyRangeComparison(
            "2026-10-01", "2026-10-01", "2026-10-02", "2026-10-02"
        )
        assert captured["loaded"][0]["most_improved"][0]["baseTotalMs"] == 2000.0
        assert captured["loaded"][0]["most_improved"][0]["compareTotalMs"] == 2000.0
        out = tmp_path / "comparison.json"
        adapter.exportDailyRangeComparison(
            "2026-10-01", "2026-10-01", "2026-10-02", "2026-10-02", str(out)
        )
        assert captured["failed"] == []
        payload = json.loads(out.read_text(encoding="utf-8"))
        assert payload["most_improved"][0]["baseTotalMs"] == 2000.0
        assert payload["most_improved"][0]["compareTotalMs"] == 2000.0
        assert payload == captured["loaded"][0]

    def test_damaged_entry_missing_base_total_fails_without_writing(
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
        comparison["most_improved"][0].pop("baseTotalMs")

        class _DamagedService:
            def daily_range_comparison(self, *args, **kwargs):
                return comparison

        adapter = CharStatsAdapter(char_stats_service=_DamagedService())  # type: ignore[arg-type]
        adapter._thread_pool = SyncThreadPool()
        captured: dict[str, list] = {"exported": [], "failed": []}
        adapter.charStatsDailyRangeComparisonExported.connect(
            captured["exported"].append
        )
        adapter.charStatsDailyRangeComparisonExportFailed.connect(
            captured["failed"].append
        )
        out = tmp_path / "comparison.json"
        adapter.exportDailyRangeComparison(
            "2026-10-01", "2026-10-01", "2026-10-02", "2026-10-02", str(out)
        )
        assert captured["exported"] == []
        assert len(captured["failed"]) == 1
        assert not out.exists()


class TestPhase44QmlSurface:
    def test_formatter_keeps_order_and_appends_both_end_totals(self):
        text = SECTION.read_text(encoding="utf-8")
        start = text.index("function _formatDailyRangeComparisonEntries")
        end = text.index("function _formatDailyCharHistorySeries")
        formatter = text[start:end]
        # 既有顺序原样不动，只在行末追加两端总耗时。
        args = [
            "e.baseErrorRate",
            "e.compareErrorRate",
            "e.baseCount",
            "e.compareCount",
            "e.baseTotalMs",
            "e.compareTotalMs",
        ]
        positions = [formatter.index(arg) for arg in args]
        assert positions == sorted(positions)
        assert "基准总耗时" in formatter
        assert "对比总耗时" in formatter

    def test_divergence_chart_reads_only_error_rates(self):
        chart = CHART.read_text(encoding="utf-8")
        assert "deltaErrorRate" in chart
        assert "baseTotalMs" not in chart
        assert "compareTotalMs" not in chart

    def test_loaded_sets_display_and_entries(self):
        qml = SECTION.read_text(encoding="utf-8")
        loaded = _handler_body(qml, "onCharStatsDailyRangeComparisonLoaded")
        assert "dailyRangeComparisonLoaded = true" in loaded
        assert "dailyRangeComparisonBaseText =" in loaded
        assert "dailyRangeComparisonCompareText =" in loaded
        assert "dailyRangeComparisonDeltaText =" in loaded
        assert (
            "dailyRangeComparisonImprovedText = _formatDailyRangeComparisonEntries(data.most_improved)"
            in loaded
        )
        assert (
            "dailyRangeComparisonWorsenedText = _formatDailyRangeComparisonEntries(data.most_worsened)"
            in loaded
        )
        assert "dailyRangeComparisonImprovedEntries =" in loaded
        assert "dailyRangeComparisonWorsenedEntries =" in loaded

    def test_failed_clears_display_and_entries(self):
        # 对比查看失败处理器清 Loaded、全部展示文本与两榜条目
        # 列表、设状态行——如实锁死该语义，不套用榜单卡的
        # “失败不清文本”语义。
        qml = SECTION.read_text(encoding="utf-8")
        failed = _handler_body(qml, "onCharStatsDailyRangeComparisonFailed")
        assert "dailyRangeComparisonLoaded = false" in failed
        assert 'dailyRangeComparisonBaseText = ""' in failed
        assert 'dailyRangeComparisonCompareText = ""' in failed
        assert 'dailyRangeComparisonDeltaText = ""' in failed
        assert 'dailyRangeComparisonImprovedText = ""' in failed
        assert 'dailyRangeComparisonWorsenedText = ""' in failed
        assert "dailyRangeComparisonImprovedEntries = []" in failed
        assert "dailyRangeComparisonWorsenedEntries = []" in failed
        assert "dailyRangeComparisonStatusText =" in failed

    def test_export_only_touches_status_text(self):
        qml = SECTION.read_text(encoding="utf-8")
        exported = _handler_body(qml, "onCharStatsDailyRangeComparisonExported")
        assert "dailyRangeComparisonStatusText =" in exported
        assert "dailyRangeComparisonBaseText =" not in exported
        assert "dailyRangeComparisonCompareText =" not in exported
        assert "dailyRangeComparisonDeltaText =" not in exported
        assert "dailyRangeComparisonImprovedText =" not in exported
        assert "dailyRangeComparisonLoaded" not in exported
        assert "dailyRangeComparisonImprovedEntries" not in exported
        failed = _handler_body(qml, "onCharStatsDailyRangeComparisonExportFailed")
        assert "dailyRangeComparisonStatusText =" in failed
        assert "dailyRangeComparisonBaseText =" not in failed
        assert "dailyRangeComparisonLoaded" not in failed
        assert "dailyRangeComparisonImprovedEntries" not in failed
