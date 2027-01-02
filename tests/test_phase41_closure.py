"""Phase 41 完成宣告收口门禁（见 ADR-230）。

审计 Phase 41 的既定范围是否全部落地：part1 按日单字榜单
总耗时字段（单日榜单 totals 新增 total_ms = 当日 total_ms 原值
加总 1 位小数，不由 avg_ms 反推；空日 0.0；他日行不计入；
totals 不受 min_count 影响；Adapter 单日榜单导出校验纳管
total_ms；设置页单日榜单展示行末尾追加总耗时，既有顺序文案
不动；CLI daily-ranking 直通领域 dict 自动同口径）。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
只把 part1 既定范围固化为自动化门禁并宣告 Phase 41 完成。
不联网、不启动 UI；QML 真实加载由 tests/ui_probe 冒烟覆盖。

编号说明：Phase 41 的 ADR 是连续的——229（part1），本收口为 230。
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
PART1_TEST = REPO_ROOT / "tests/test_phase41_part1_daily_ranking_total_time.py"

_spec = importlib.util.spec_from_file_location("char_stats_sync_cli_41c", SCRIPT)
assert _spec is not None and _spec.loader is not None
cli = importlib.util.module_from_spec(_spec)
sys.modules["char_stats_sync_cli_41c"] = cli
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


class TestPhase41Adrs:
    def test_part1_and_closure_adrs_exist(self):
        part1 = _read_adr(229)
        assert "按日单字榜单总耗时字段" in part1
        assert "total_ms" in part1
        closure = _read_adr(230)
        assert "完成" in closure
        assert "单日榜单" in closure
        # 收口 ADR 必须明言仍未做的事项，不许把阻塞项写成已完成。
        assert "多设备水位同步" in closure
        assert "52dazi" in closure

    def test_part1_test_file_still_present(self):
        assert PART1_TEST.exists(), "Phase 41-part1 测试文件必须仍在"


class TestDailyRankingTotalMsInvariants:
    def test_ranking_totals_are_six_keys(self):
        ranking = build_daily_char_ranking(
            [_row(D1, "的", count=10, total_ms=2500.0)], D1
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

    def test_same_avg_different_total(self):
        busy = build_daily_char_ranking(
            [_row(D1, "的", count=100, total_ms=25000.0)], D1
        )
        light = build_daily_char_ranking(
            [_row(D1, "的", count=10, total_ms=2500.0)], D1
        )
        assert busy["totals"]["avg_ms"] == light["totals"]["avg_ms"] == 250.0
        assert busy["totals"]["total_ms"] == 25000.0
        assert light["totals"]["total_ms"] == 2500.0

    def test_total_is_raw_sum_not_avg_times_count(self):
        # 原值加总鉴别例：3 次、总耗时 100.04ms，avg_ms 已取整为
        # 33.3ms，若由 avg_ms 反推得 99.9ms；原值加总取整为 100.0ms。
        ranking = build_daily_char_ranking(
            [_row(D1, "的", count=3, total_ms=100.04)], D1
        )
        assert ranking["totals"]["avg_ms"] == 33.3
        assert ranking["totals"]["total_ms"] == 100.0

    def test_empty_day_totals_are_zero(self):
        ranking = build_daily_char_ranking([], "2026-11-03")
        assert ranking["totals"] == {
            "distinct_chars": 0,
            "total_keystrokes": 0,
            "total_errors": 0,
            "error_rate": 0.0,
            "avg_ms": 0.0,
            "total_ms": 0.0,
        }

    def test_other_day_rows_ignored(self):
        ranking = build_daily_char_ranking(
            [_row(D2, "他", count=10, total_ms=9999.0)], D1
        )
        assert ranking["totals"]["total_ms"] == 0.0
        assert ranking["totals"]["total_keystrokes"] == 0

    def test_ranking_totals_ignore_min_count(self):
        ranking = build_daily_char_ranking(
            [
                _row(D1, "的", count=10, total_ms=2500.0),
                _row(D1, "我", count=3, total_ms=900.0),
            ],
            D1,
            min_count=5,
        )
        assert ranking["totals"]["total_ms"] == 3400.0
        assert ranking["totals"]["total_keystrokes"] == 13
        assert all(e["ch"] != "我" for e in ranking["weakest_by_error_rate"])

    def test_service_ranking_carries_total_ms(self, tmp_path: Path) -> None:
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

    def test_view_export_round_trip_shares_total_ms(self, tmp_path: Path) -> None:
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
        assert captured["failed"] == []
        assert len(captured["loaded"]) == 1
        viewed = captured["loaded"][0]
        assert viewed["totals"]["total_ms"] == 2500.0
        out = tmp_path / "ranking.json"
        adapter.exportDailyCharRanking(str(out), D1)
        assert captured["failed"] == []
        exported = json.loads(out.read_text(encoding="utf-8"))
        assert exported == viewed

    def test_damaged_export_still_rejected(self, tmp_path: Path) -> None:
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


class TestPhase41QmlSurface:
    def test_ranking_line_has_seven_slots_in_order(self):
        qml = SECTION.read_text(encoding="utf-8")
        body = _handler_body(qml, "onCharStatsDailyRankingLoaded")
        args = [
            "data.day",
            "totals.distinct_chars",
            "totals.total_keystrokes",
            "totals.total_errors",
            "totals.error_rate",
            "totals.avg_ms",
            "totals.total_ms",
        ]
        positions = [body.index(arg) for arg in args]
        assert positions == sorted(positions), "单日榜单展示行七项顺序必须与 part1 一致"
        assert "总耗时 %7ms" in body

    def test_loaded_sets_entries(self):
        qml = SECTION.read_text(encoding="utf-8")
        loaded = _handler_body(qml, "onCharStatsDailyRankingLoaded")
        assert "dailyRankingLoaded = true" in loaded
        assert (
            "dailyRankingWeakestEntries = _cleanEntries(data.weakest_by_error_rate, 500)"
            in loaded
        )
        assert (
            "dailyRankingSlowestEntries = _cleanEntries(data.slowest_by_avg_ms, 500)"
            in loaded
        )
        assert (
            "dailyRankingMostEntries = _cleanEntries(data.most_practiced, 500)"
            in loaded
        )

    def test_failed_clears_entries(self):
        qml = SECTION.read_text(encoding="utf-8")
        failed = _handler_body(qml, "onCharStatsDailyRankingFailed")
        assert "dailyRankingLoaded = false" in failed
        assert "dailyRankingWeakestEntries = []" in failed
        assert "dailyRankingSlowestEntries = []" in failed
        assert "dailyRankingMostEntries = []" in failed

    def test_export_does_not_touch_displayed_payload(self):
        qml = SECTION.read_text(encoding="utf-8")
        exported = _handler_body(qml, "onCharStatsDailyRankingExported")
        assert "dailyRankingStatusText =" in exported
        assert "dailyRankingTotalsText =" not in exported
        assert "dailyRankingWeakestEntries =" not in exported
        failed = _handler_body(qml, "onCharStatsDailyRankingExportFailed")
        assert "dailyRankingStatusText =" in failed
        assert "dailyRankingTotalsText =" not in failed
