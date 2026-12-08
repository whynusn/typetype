"""Phase 27 完成宣告收口门禁（见 ADR-200）。

审计 Phase 27 的既定范围是否全部落地：Phase 27 只有 part1
（ADR-198：纯领域 build_daily_range_ranking + Service
daily_range_ranking + CLI daily-range-ranking）与 part2
（ADR-199：Adapter 查看 / 导出 + Bridge 四路信号与三槽 +
设置页区间榜单卡与 Phase 10 柱状图展示区）与本收口 part3。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
收口门禁把 part1 + part2 的不变量锁死为自动化测试——领域 +
Service + CLI + QML 四路同口径、导出时重新聚合（不是上次
查看的缓存）、导出失败不清空已展示榜单、导出只读不写库
不记账不记回执、无日仓退化为空榜仍查看与导出成功、非法
区间与写盘失败零写盘且不发 exported、CLI stdout 与 --out
文件同口径、设置页“区间汇总卡 → 区间榜单卡（查看 + 导出
同卡）”顺序与接线完整。多设备水位同步与 52dazi 官方格式
一律不动；不联网、不启动 UI。

编号说明：Phase 27 的 ADR 是连续的——198（part1）、
199（part2），本收口为 200。
"""

import argparse
import importlib.util
import json
import sys
from pathlib import Path

from src.backend.domain.services.char_stats_service import CharStatsService
from src.backend.integration.noop_char_stats_repository import (
    NoopCharStatsRepository,
)
from src.backend.integration.sqlite_char_stats_repository import (
    SqliteCharStatsRepository,
)
from src.backend.models.entity.char_daily_stat import DailyCharStat
from src.backend.presentation.adapters.char_stats_adapter import CharStatsAdapter
from tests.sync_thread_pool import SyncThreadPool

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "char_stats_sync.py"
SECTION = REPO_ROOT / "src/qml/settings/CharStatsSyncSection.qml"
BRIDGE = REPO_ROOT / "src/backend/presentation/bridge.py"
ADAPTER = REPO_ROOT / "src/backend/presentation/adapters/char_stats_adapter.py"
SERVICE = REPO_ROOT / "src/backend/domain/services/char_stats_service.py"
PART1 = REPO_ROOT / "tests" / "test_phase27_part1_daily_range_ranking.py"
PART2 = REPO_ROOT / "tests" / "test_phase27_part2_daily_range_ranking_qml_entry.py"
PHASE26_CLOSURE = REPO_ROOT / "tests" / "test_phase26_closure.py"

_spec = importlib.util.spec_from_file_location("char_stats_sync_cli_27c", SCRIPT)
assert _spec is not None and _spec.loader is not None
cli = importlib.util.module_from_spec(_spec)
sys.modules["char_stats_sync_cli_27c"] = cli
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


def _read_adr(number: int) -> str:
    matches = sorted((REPO_ROOT / "docs" / "decisions").glob(f"{number}-*.md"))
    assert len(matches) == 1, f"ADR-{number} 必须恰有一篇"
    return matches[0].read_text(encoding="utf-8")


def _capture(adapter: CharStatsAdapter) -> dict[str, list]:
    captured: dict[str, list] = {
        "loaded": [],
        "failed": [],
        "exported": [],
        "export_failed": [],
    }
    adapter.charStatsDailyRangeRankingLoaded.connect(captured["loaded"].append)
    adapter.charStatsDailyRangeRankingFailed.connect(captured["failed"].append)
    adapter.charStatsDailyRangeRankingExported.connect(captured["exported"].append)
    adapter.charStatsDailyRangeRankingExportFailed.connect(
        captured["export_failed"].append
    )
    return captured


def _function_body(text: str, name: str) -> str:
    start = text.index(f"function {name}")
    rest = text[start:]
    nxt = rest.find("\n        function ", 1)
    return rest if nxt == -1 else rest[:nxt]


_SEED = [
    _row("2026-10-01", "的", count=10, errors=1, total_ms=2500.0),
    _row("2026-10-01", "我", count=20, errors=2, total_ms=4000.0),
    _row("2026-10-03", "的", count=5, errors=0, total_ms=1000.0),
    _row("2026-10-05", "你", count=99, errors=9, total_ms=9000.0),
]


class TestPhase27Adrs:
    def test_part_adrs_and_closure_adr_exist(self) -> None:
        assert "Phase 27-part1" in _read_adr(198)
        assert "Phase 27-part2" in _read_adr(199)
        closure = _read_adr(200)
        assert "Phase 27-part3" in closure
        # 收口 ADR 明确多设备水位同步与 52dazi 官方格式仍为未做事项。
        assert "多设备水位同步" in closure
        assert "52dazi" in closure

    def test_part_test_files_still_present(self) -> None:
        assert PART1.exists()
        assert PART2.exists()
        assert PHASE26_CLOSURE.exists()


class TestRankingChainInvariants:
    def test_closed_interval_distinct_coverage_and_three_rankings(
        self, tmp_path: Path
    ) -> None:
        _seed_repo(tmp_path, "s.db", _SEED)
        service = _service(tmp_path, "s.db")
        ranking = service.daily_range_ranking("2026-10-01", "2026-10-03")
        # 两端都计、区间外行（10-05）不计；同一字跨日只计一次。
        assert ranking["start_day"] == "2026-10-01"
        assert ranking["end_day"] == "2026-10-03"
        assert ranking["days_in_range"] == 3
        assert ranking["days_with_records"] == 2
        assert ranking["days_without_records"] == 1
        assert ranking["totals"]["distinct_chars"] == 2
        assert ranking["totals"]["total_keystrokes"] == 35
        assert ranking["totals"]["total_errors"] == 3
        assert ranking["totals"]["error_rate"] == 8.6
        assert ranking["totals"]["avg_ms"] == 214.3
        # “的”跨日聚合 15 次 / 1 错 / 3500ms（6.7%，233.3ms）；
        # “我”20 次 / 2 错（10.0%，200.0ms）。
        assert [e["ch"] for e in ranking["weakest_by_error_rate"]] == [
            "我",
            "的",
        ]
        assert [e["ch"] for e in ranking["slowest_by_avg_ms"]] == ["的", "我"]
        assert [e["ch"] for e in ranking["most_practiced"]] == ["我", "的"]
        assert ranking["error_rate_buckets"] == {
            "zero": 0,
            "low": 0,
            "medium": 2,
            "high": 0,
        }
        # 条目不含单日极值字段。
        assert "day" not in ranking["weakest_by_error_rate"][0]
        assert "min_ms" not in ranking["weakest_by_error_rate"][0]
        assert "max_ms" not in ranking["weakest_by_error_rate"][0]

    def test_export_file_equals_service_ranking_and_is_repeatable(
        self, tmp_path: Path
    ) -> None:
        _seed_repo(tmp_path, "s.db", _SEED)
        service = _service(tmp_path, "s.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        out = tmp_path / "ranking.json"
        adapter.exportDailyRangeRanking("2026-10-01", "2026-10-03", str(out))
        assert captured["export_failed"] == []
        assert len(captured["exported"]) == 1
        # 导出文件即 Service 榜单（与查看 / CLI 同口径），重复导出一致。
        assert json.loads(
            out.read_text(encoding="utf-8")
        ) == service.daily_range_ranking("2026-10-01", "2026-10-03")
        first = out.read_text(encoding="utf-8")
        adapter.exportDailyRangeRanking("2026-10-01", "2026-10-03", str(out))
        assert out.read_text(encoding="utf-8") == first
        assert len(captured["exported"]) == 2

    def test_export_recomputes_pending_session_rows(self, tmp_path: Path) -> None:
        from datetime import datetime

        today = datetime.now().strftime("%Y-%m-%d")
        repo = SqliteCharStatsRepository(db_path=str(tmp_path / "s.db"))
        service = CharStatsService(repository=repo)
        service.accumulate("的", 200.0, False)
        assert service._daily_pending, "accumulate 应产生待落库日行"
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        out = tmp_path / "ranking.json"
        # 不先查看直接导出：导出必须先 flush 再聚合，含待落库行。
        adapter.exportDailyRangeRanking(today, today, str(out))
        assert captured["export_failed"] == []
        payload = json.loads(out.read_text(encoding="utf-8"))
        assert payload["totals"]["total_keystrokes"] == 1
        assert payload["days_with_records"] == 1

    def test_no_daily_repo_degrades_to_empty_ranking_export(
        self, tmp_path: Path
    ) -> None:
        service = CharStatsService(repository=NoopCharStatsRepository())
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        out = tmp_path / "ranking.json"
        adapter.exportDailyRangeRanking("2026-10-01", "2026-10-03", str(out))
        # 无日仓不是失败：仍导出空榜。
        assert captured["export_failed"] == []
        assert len(captured["exported"]) == 1
        payload = json.loads(out.read_text(encoding="utf-8"))
        assert payload["totals"]["total_keystrokes"] == 0
        assert payload["weakest_by_error_rate"] == []
        assert payload["days_in_range"] == 3
        assert payload["days_without_records"] == 3

    def test_invalid_and_write_failure_write_nothing(self, tmp_path: Path) -> None:
        _seed_repo(tmp_path, "s.db", [_row("2026-10-01", "的")])
        service = _service(tmp_path, "s.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        out = tmp_path / "ranking.json"
        adapter.exportDailyRangeRanking("2026-10-02", "2026-10-01", str(out))
        adapter.exportDailyRangeRanking("2026-10-01", "2026-10-01", str(tmp_path))
        assert captured["exported"] == []
        assert len(captured["export_failed"]) == 2
        assert not out.exists()


class TestCliRankingClosure:
    def test_stdout_and_out_file_agree(self, tmp_path, capsys) -> None:
        db = str(tmp_path / "s.db")
        _seed_repo(tmp_path, "s.db", _SEED)
        assert (
            cli._cmd_daily_range_ranking(
                argparse.Namespace(
                    start="2026-10-01",
                    end="2026-10-03",
                    db=db,
                    out=None,
                    top_n=10,
                    min_count=5,
                )
            )
            == 0
        )
        stdout_ranking = json.loads(capsys.readouterr().out)
        out = str(tmp_path / "ranking.json")
        assert (
            cli._cmd_daily_range_ranking(
                argparse.Namespace(
                    start="2026-10-01",
                    end="2026-10-03",
                    db=db,
                    out=out,
                    top_n=10,
                    min_count=5,
                )
            )
            == 0
        )
        # 设置页导出文件与 CLI --out 同口径：此处 CLI 两路一致即锁死口径源。
        assert json.loads(Path(out).read_text(encoding="utf-8")) == stdout_ranking


class TestQmlRankingLoopWiring:
    def test_ranking_card_follows_summary_card_with_view_and_export(
        self,
    ) -> None:
        text = SECTION.read_text(encoding="utf-8")
        summary_pos = text.index('title: qsTr("区间汇总")')
        ranking_pos = text.index('title: qsTr("区间单字榜单")')
        assert ranking_pos > summary_pos
        # 查看与导出同卡、同起止日期框、同榜单参数框。
        assert "查看区间单字榜单" in text
        assert "导出区间单字榜单" in text
        assert "dailyRangeRankingStartDayTextField" in text
        assert "dailyRangeRankingEndDayTextField" in text
        assert "dailyRangeRankingTopNSpinBox" in text
        assert "dailyRangeRankingMinCountSpinBox" in text
        assert "onCharStatsDailyRangeRankingLoaded" in text
        assert "onCharStatsDailyRangeRankingFailed" in text
        assert "onCharStatsDailyRangeRankingExported" in text
        assert "onCharStatsDailyRangeRankingExportFailed" in text
        # 榜单卡只读：不写库、不记账、不记回执，且与 CLI 同口径、先 flush。
        assert "只读聚合" in text
        assert "daily-range-ranking" in text
        assert "flush" in text
        assert "不写库" in text
        assert "不记账" in text
        assert "不记回执" in text
        # 展示区在卡片外、共享 loaded 门控：三榜各一图一轴。
        display_pos = text.index("visible: dailyRangeRankingLoaded")
        assert display_pos > ranking_pos
        assert "rankingEntries: dailyRangeRankingWeakestEntries" in text
        assert "rankingEntries: dailyRangeRankingSlowestEntries" in text
        assert "rankingEntries: dailyRangeRankingMostEntries" in text
        assert 'metricField: "errorRate"' in text
        assert 'metricField: "avgMs"' in text
        assert 'metricField: "charCount"' in text

    def test_export_handlers_do_not_clear_displayed_ranking(self) -> None:
        text = SECTION.read_text(encoding="utf-8")
        exported = _function_body(text, "onCharStatsDailyRangeRankingExported")
        failed = _function_body(text, "onCharStatsDailyRangeRankingExportFailed")
        # 导出成功 / 失败只改状态行：不得清空已展示的榜单与 loaded 标记。
        # 注意：查看失败处理器本来就会清空，这是查看语义，不是导出语义。
        for body in (exported, failed):
            assert "dailyRangeRankingLoaded = false" not in body
            assert "dailyRangeRankingWeakestEntries = []" not in body
            assert "dailyRangeRankingSlowestEntries = []" not in body
            assert "dailyRangeRankingMostEntries = []" not in body

    def test_bridge_and_adapter_wiring(self) -> None:
        bridge = BRIDGE.read_text(encoding="utf-8")
        adapter = ADAPTER.read_text(encoding="utf-8")
        for name in (
            "charStatsDailyRangeRankingLoaded",
            "charStatsDailyRangeRankingFailed",
            "charStatsDailyRangeRankingExported",
            "charStatsDailyRangeRankingExportFailed",
            "loadCharStatsDailyRangeRanking",
            "exportCharStatsDailyRangeRanking",
            "exportCharStatsDailyRangeRankingTo",
        ):
            assert name in bridge, name
        for name in (
            "charStatsDailyRangeRankingLoaded",
            "charStatsDailyRangeRankingFailed",
            "charStatsDailyRangeRankingExported",
            "charStatsDailyRangeRankingExportFailed",
            "loadDailyRangeRanking",
            "exportDailyRangeRanking",
        ):
            assert name in adapter, name
        assert "char-stats-daily-range-ranking.json" in bridge
