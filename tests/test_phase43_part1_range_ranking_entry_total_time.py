"""区间单字榜单条目总耗时字段（Phase 43-part1，见 ADR-233）。

缺口：build_daily_range_ranking 跨日聚合时已算出每字区间
total_ms，却只在 totals 里用它，榜单条目公开时丢弃——同均速
不同总投入的两字在条目平均耗时上同高，无法从条目本身读出
单字总投入，与 Phase 38–42 的 totals total_ms 缺口同款，只是
位置从 totals 移到了条目。

本轮：领域条目新增 totalMs（区间原值加总，1 位小数，不由
avgMs × charCount 反推）；Service / CLI 直通领域 dict 自动同
口径；Adapter 导出校验纳管条目 totalMs（缺失走 exportFailed、
零写盘）；设置页区间榜单三档文本行末尾追加条目总耗时。
不改排序、分桶、min_count、totals 口径；不碰双区间对比条目
（其 base / compare 两端总耗时属后续候选，本轮不顺带扩围）；
不碰累计报告与单日榜单条目（CharStat / DailyCharStat.to_dict
口径不动）；不做多设备水位同步，不碰 52dazi 官方格式。
不联网、不启动 UI。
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
ADR = REPO_ROOT / "docs" / "decisions" / "233-phase43-range-ranking-entry-total-time.md"

_spec = importlib.util.spec_from_file_location("char_stats_sync_cli_43", SCRIPT)
assert _spec is not None and _spec.loader is not None
cli = importlib.util.module_from_spec(_spec)
sys.modules["char_stats_sync_cli_43"] = cli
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


class TestDomainEntryTotalMs:
    def test_same_avg_different_total_is_visible_on_entries(self) -> None:
        # 两字均速同为 100.0ms，但总投入 1000ms 对 500ms：
        # 此前条目只有 avgMs，两字同高；现 totalMs 把差异读出。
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
        # 某字三日各 100.04ms、共 6 次：原值加总 300.12 → 300.1；
        # avgMs 已取整为 50.0，反推得 300.0——鉴别例锁死原值立场。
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

    def test_all_three_lists_carry_total_ms_and_no_day_extremes(self) -> None:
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
        # 跨日聚合后单日极值仍不进条目：totalMs 是加总，不是极值。
        assert "minMs" not in ranking["weakest_by_error_rate"][0]
        assert "maxMs" not in ranking["weakest_by_error_rate"][0]
        assert "day" not in ranking["weakest_by_error_rate"][0]

    def test_empty_range_has_no_entries(self) -> None:
        ranking = build_daily_range_ranking([], "2026-10-01", "2026-10-03")
        assert ranking["weakest_by_error_rate"] == []
        assert ranking["totals"]["total_ms"] == 0.0


class TestServiceAndCliEntryTotalMs:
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


class TestAdapterExportEntryTotalMs:
    def _capture(self, adapter: CharStatsAdapter) -> dict:
        captured: dict[str, list] = {"exported": [], "export_failed": []}
        adapter.charStatsDailyRangeRankingExported.connect(captured["exported"].append)
        adapter.charStatsDailyRangeRankingExportFailed.connect(
            captured["export_failed"].append
        )
        return captured

    def test_export_file_contains_entry_total_ms(self, tmp_path: Path) -> None:
        _seed_repo(
            tmp_path,
            "s.db",
            [_row("2026-10-01", "的", count=10, errors=1, total_ms=2500.0)],
        )
        repo = SqliteCharStatsRepository(db_path=str(tmp_path / "s.db"))
        adapter = CharStatsAdapter(char_stats_service=CharStatsService(repository=repo))
        adapter._thread_pool = SyncThreadPool()
        captured = self._capture(adapter)
        out = tmp_path / "ranking.json"
        adapter.exportDailyRangeRanking("2026-10-01", "2026-10-01", str(out))
        assert len(captured["exported"]) == 1
        assert captured["export_failed"] == []
        payload = json.loads(out.read_text(encoding="utf-8"))
        assert payload["weakest_by_error_rate"][0]["totalMs"] == 2500.0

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
        captured = self._capture(adapter)
        out = tmp_path / "ranking.json"
        adapter.exportDailyRangeRanking("2026-10-01", "2026-10-01", str(out))
        assert captured["exported"] == []
        assert len(captured["export_failed"]) == 1
        assert not out.exists()


class TestQmlAndAdr:
    def test_qml_range_ranking_formatter_appends_entry_total(self) -> None:
        text = SECTION.read_text(encoding="utf-8")
        start = text.index("function _formatDailyRangeRankingEntries")
        end = text.index("function _formatDailyRangeComparisonEntries")
        formatter = text[start:end]
        assert "e.totalMs" in formatter
        assert "总耗时" in formatter

    def test_adr_233_exists_and_names_the_milestone(self) -> None:
        assert ADR.exists()
        text = ADR.read_text(encoding="utf-8")
        assert "Phase 43-part1" in text
        assert "totalMs" in text
