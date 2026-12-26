"""按日单字榜单总耗时字段（Phase 41-part1，见 ADR-229）。

Phase 38–40 已把 total_ms 补齐到按日趋势单日项、区间汇总、
区间榜单 totals 与双区间对比 totals_delta，唯独单日榜单
build_daily_char_ranking 的 totals 仍缺它：同均速不同总投入的
两天在单日榜单平均耗时上同高，却无法从榜单本身读出“该日总共
花了多久”——只能回趋势单日项心算。本轮把该最后一处缺口补齐：

- 领域：单日榜单 totals 新增 total_ms = 当日 total_ms 原值加总
  （1 位小数，不由 avg_ms × total_keystrokes 反推，与趋势单日项
  同款立场）；空日 0.0；区间外（他日）行不计入；totals 不受
  min_count 影响，仍反映该日全量。
- Service / CLI 直通领域 dict，自动同口径，无新命令与参数。
- Adapter 单日榜单导出校验纳管 total_ms：缺失或非数值字段的
  损坏载体走 exportFailed、零写盘。
- 设置页单日榜单展示行末尾追加总耗时，既有顺序文案不动。

覆盖：纯领域（空日、他日行过滤、同均速不同总投入、min_count
独立性、原值加总鉴别）、Service、CLI（stdout 与 --out 同口径）、
Adapter 导出（文件含 total_ms、损坏载体导出失败零写盘、查看 →
导出往返同源）、QML 展示行与 ADR 门禁。不联网、不启动 UI。
"""

import argparse
import importlib.util
import json
import sys
from pathlib import Path

from src.backend.domain.services.char_daily_report import (
    build_daily_char_ranking,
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
ADR = REPO_ROOT / "docs" / "decisions" / "229-phase41-daily-ranking-total-time.md"

_spec = importlib.util.spec_from_file_location("char_stats_sync_cli_41", SCRIPT)
assert _spec is not None and _spec.loader is not None
cli = importlib.util.module_from_spec(_spec)
sys.modules["char_stats_sync_cli_41"] = cli
_spec.loader.exec_module(cli)

D1 = "2026-11-01"
D2 = "2026-11-02"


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


class TestPureDailyRankingTotalMs:
    def test_empty_day_totals_are_six_fields_with_zero_total(self) -> None:
        ranking = build_daily_char_ranking([], "2026-11-03")
        assert ranking["totals"] == {
            "distinct_chars": 0,
            "total_keystrokes": 0,
            "total_errors": 0,
            "error_rate": 0.0,
            "avg_ms": 0.0,
            "total_ms": 0.0,
        }

    def test_same_avg_different_total(self) -> None:
        # 同均速（250ms）：100 次 × 250ms 与 10 次 × 250ms 在 avg_ms
        # 上同高，单日榜单 totals 总耗时 25000ms 对 2500ms 必须区分。
        busy = build_daily_char_ranking(
            [_row(D1, "的", count=100, total_ms=25000.0)], D1
        )
        light = build_daily_char_ranking(
            [_row(D1, "的", count=10, total_ms=2500.0)], D1
        )
        assert busy["totals"]["avg_ms"] == light["totals"]["avg_ms"] == 250.0
        assert busy["totals"]["total_ms"] == 25000.0
        assert light["totals"]["total_ms"] == 2500.0

    def test_other_day_ignored_and_min_count_independent(self) -> None:
        # 他日行不计入；未达 min_count 的字不进榜，但 totals 仍含它
        # 的总耗时（totals 反映该日全量，与 Phase 9-part3 同款）。
        ranking = build_daily_char_ranking(
            [
                _row(D1, "的", count=10, total_ms=2500.0),
                _row(D1, "我", count=3, total_ms=900.0),
                _row(D2, "他", count=10, total_ms=9999.0),
            ],
            D1,
        )
        assert ranking["totals"]["total_ms"] == 3400.0
        assert ranking["totals"]["total_keystrokes"] == 13
        assert all(e["ch"] != "我" for e in ranking["weakest_by_error_rate"])

    def test_total_is_raw_sum_not_avg_times_count(self) -> None:
        # 原值加总鉴别例：3 次、总耗时 100.04ms，avg_ms 已取整为
        # 33.3ms，若由 avg_ms 反推得 99.9ms；原值加总取整为 100.0ms。
        ranking = build_daily_char_ranking(
            [_row(D1, "的", count=3, total_ms=100.04)], D1
        )
        assert ranking["totals"]["avg_ms"] == 33.3
        assert ranking["totals"]["total_ms"] == 100.0


class TestServiceAndCliTotalMs:
    def test_seeded_service_ranking_carries_total_ms(self, tmp_path: Path) -> None:
        _seed_repo(
            tmp_path,
            "s.db",
            [
                _row(D1, "的", count=10, errors=1, total_ms=2500.0),
                _row(D1, "是", count=5, errors=0, total_ms=500.0),
            ],
        )
        service = _service(tmp_path, "s.db")
        assert service.daily_char_ranking(D1)["totals"]["total_ms"] == 3000.0

    def test_cli_ranking_carries_total_ms(self, tmp_path: Path, capsys) -> None:
        db = str(tmp_path / "s.db")
        _seed_repo(
            tmp_path,
            "s.db",
            [_row(D1, "的", count=10, errors=1, total_ms=2500.0)],
        )
        assert (
            cli._cmd_daily_ranking(
                argparse.Namespace(day=D1, db=db, out=None, top_n=10, min_count=5)
            )
            == 0
        )
        assert json.loads(capsys.readouterr().out)["totals"]["total_ms"] == 2500.0
        out = str(tmp_path / "ranking.json")
        assert (
            cli._cmd_daily_ranking(
                argparse.Namespace(day=D1, db=db, out=out, top_n=10, min_count=5)
            )
            == 0
        )
        payload = json.loads(Path(out).read_text(encoding="utf-8"))
        assert payload["totals"]["total_ms"] == 2500.0


class TestAdapterExportAndQml:
    def test_adapter_view_then_export_share_total_ms(self, tmp_path: Path) -> None:
        _seed_repo(
            tmp_path,
            "s.db",
            [_row(D1, "的", count=10, errors=1, total_ms=2500.0)],
        )
        adapter = CharStatsAdapter(char_stats_service=_service(tmp_path, "s.db"))
        adapter._thread_pool = SyncThreadPool()
        captured: dict[str, list] = {
            "loaded": [],
            "exported": [],
            "failed": [],
        }
        adapter.charStatsDailyRankingLoaded.connect(captured["loaded"].append)
        adapter.charStatsDailyRankingExported.connect(captured["exported"].append)
        adapter.charStatsDailyRankingExportFailed.connect(captured["failed"].append)
        adapter.buildDailyCharRanking(D1)
        assert captured["loaded"][0]["totals"]["total_ms"] == 2500.0
        out = tmp_path / "ranking.json"
        adapter.exportDailyCharRanking(str(out), D1)
        assert captured["failed"] == []
        payload = json.loads(out.read_text(encoding="utf-8"))
        assert payload["totals"]["total_ms"] == 2500.0
        assert payload == captured["loaded"][0]

    def test_adapter_export_rejects_damaged_totals(self, tmp_path: Path) -> None:
        class _DamagedRankingService:
            def daily_char_ranking(
                self, day: str, top_n: int = 10, min_count: int = 5
            ) -> dict:
                return {
                    "day": day,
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
        adapter.charStatsDailyRankingExported.connect(captured["exported"].append)
        adapter.charStatsDailyRankingExportFailed.connect(captured["failed"].append)
        out = tmp_path / "ranking.json"
        adapter.exportDailyCharRanking(str(out), D1)
        assert captured["exported"] == []
        assert len(captured["failed"]) == 1
        assert not out.exists()

    def test_qml_daily_ranking_line_shows_total_ms(self) -> None:
        text = SECTION.read_text(encoding="utf-8")
        assert "总耗时 %7ms" in text
        assert ".arg(_msDisplay(totals.total_ms))" in text

    def test_adr_exists_and_states_scope(self) -> None:
        assert ADR.exists()
        text = ADR.read_text(encoding="utf-8")
        assert "total_ms" in text
        assert "build_daily_char_ranking" in text
        assert "Phase 41-part1" in text
