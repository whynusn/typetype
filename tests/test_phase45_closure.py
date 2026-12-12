"""Phase 45 完成宣告收口门禁（见 ADR-238）。

审计 Phase 45 的既定范围是否全部落地：part1（ADR-237：CharStat /
DailyCharStat.to_dict() 各新增 totalMs——累计 / 当日 total_ms 原值
取整 1 位，不由 avgMs × 次数反推；累计报告与单日榜单三榜条目
直接复用 to_dict()，随之同口径；Service / CLI 直通领域 dict 自动
同口径；Adapter 两路导出校验纳管条目 totalMs；设置页两卡三档
文本行末尾追加条目总耗时，既有顺序文案不动；快照与明细载体
继续用原始字段往返，行为不动；薄弱字页本轮不动）。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
只把 part1 既定范围固化为自动化门禁并宣告 Phase 45 完成。
不联网、不启动 UI；QML 真实加载由 tests/ui_probe 冒烟覆盖。

编号说明：Phase 45 的 ADR 是连续的——237（part1），本收口为 238。
"""

import argparse
import importlib.util
import json
import sys
from pathlib import Path

from src.backend.domain.services.char_daily_report import (
    build_daily_char_ranking,
)
from src.backend.domain.services.char_daily_transfer import (
    daily_detail_from_dict,
    daily_detail_to_dict,
)
from src.backend.domain.services.char_stats_report import build_char_stats_report
from src.backend.domain.services.char_stats_service import CharStatsService
from src.backend.domain.services.char_stats_sync import (
    snapshot_from_dict,
    snapshot_to_dict,
)
from src.backend.integration.sqlite_char_stats_repository import (
    SqliteCharStatsRepository,
)
from src.backend.models.entity.char_daily_stat import DailyCharStat
from src.backend.models.entity.char_stat import CharStat
from src.backend.presentation.adapters.char_stats_adapter import CharStatsAdapter
from tests.sync_thread_pool import SyncThreadPool

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "char_stats_sync.py"
SECTION = REPO_ROOT / "src/qml/settings/CharStatsSyncSection.qml"
PART1_TEST = REPO_ROOT / "tests/test_phase45_part1_entity_total_time.py"

_spec = importlib.util.spec_from_file_location("char_stats_sync_cli_45c", SCRIPT)
assert _spec is not None and _spec.loader is not None
cli = importlib.util.module_from_spec(_spec)
sys.modules["char_stats_sync_cli_45c"] = cli
_spec.loader.exec_module(cli)

D1 = "2026-11-01"

REPORT_KEYS = [
    "ch",
    "charCount",
    "errorCharCount",
    "errorRate",
    "avgMs",
    "totalMs",
    "minMs",
    "maxMs",
    "lastSeen",
]
RANKING_KEYS = [
    "day",
    "ch",
    "charCount",
    "errorCharCount",
    "errorRate",
    "avgMs",
    "totalMs",
    "minMs",
    "maxMs",
]


def _stat(ch, count, errors, total_ms):
    return CharStat(
        char=ch,
        char_count=count,
        error_char_count=errors,
        total_ms=float(total_ms),
        min_ms=100.0,
        max_ms=900.0,
        last_seen="2026-10-31 20:00:00",
    )


def _row(day, char, count=10, errors=0, total_ms=2500.0):
    return DailyCharStat(
        day=day,
        char=char,
        char_count=count,
        error_char_count=errors,
        total_ms=float(total_ms),
        min_ms=200.0,
        max_ms=300.0,
    )


def _seed_report_service(tmp_path: Path, name: str, rows: list[CharStat]):
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / name))
    repo.init_db()
    repo.save_batch(rows)
    return CharStatsService(repository=repo)


def _seed_daily_service(tmp_path: Path, name: str, rows: list[DailyCharStat]):
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / name))
    repo.init_db()
    repo.add_daily_batch(rows)
    repo.close()
    return CharStatsService(
        repository=SqliteCharStatsRepository(db_path=str(tmp_path / name))
    )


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


def _formatter_block(qml: str, start_name: str, end_name: str) -> str:
    return qml[qml.index(f"function {start_name}") : qml.index(f"function {end_name}")]


class TestPhase45Adrs:
    def test_part1_and_closure_adrs_exist(self):
        part1 = _read_adr(237)
        assert "实体级 to_dict() 总耗时字段" in part1
        assert "totalMs" in part1
        closure = _read_adr(238)
        assert "完成" in closure
        assert "实体级" in closure
        # 收口 ADR 必须明言仍未做的事项，不许把阻塞项写成已完成。
        assert "多设备水位同步" in closure
        assert "52dazi" in closure
        assert "薄弱字页" in closure

    def test_part1_test_file_still_present(self):
        assert PART1_TEST.exists(), "Phase 45-part1 测试文件必须仍在"


class TestEntityTotalMsInvariants:
    def test_both_key_sets_are_nine_with_total_ms_after_avg_ms(self) -> None:
        entry = _stat("的", 10, 1, 2500.0).to_dict()
        assert list(entry.keys()) == REPORT_KEYS
        assert entry["avgMs"] == 250.0
        assert entry["totalMs"] == 2500.0
        entry = _row(D1, "的", count=10, errors=1, total_ms=2500.0).to_dict()
        assert list(entry.keys()) == RANKING_KEYS
        assert entry["avgMs"] == 250.0
        assert entry["totalMs"] == 2500.0

    def test_entity_total_is_original_not_avg_times_count(self) -> None:
        # 鉴别例：6 次、total_ms 300.12ms：avgMs 取整为 50.0ms，
        # 反推得 300.0ms；原值取整为 300.1ms。两实体同款。
        assert _stat("的", 6, 0, 300.12).to_dict()["totalMs"] == 300.1
        assert _stat("的", 6, 0, 300.12).to_dict()["avgMs"] == 50.0
        assert _row(D1, "的", count=6, total_ms=300.12).to_dict()["totalMs"] == 300.1
        assert _row(D1, "的", count=6, total_ms=300.12).to_dict()["avgMs"] == 50.0

    def test_snapshot_and_detail_still_use_raw_fields(self) -> None:
        # to_dict() 的 totalMs 是取整展示值（1234.56 → 1234.6），
        # 快照 / 明细载体必须用原始字段往返，否则会失真。
        stat = _stat("的", 10, 1, 1234.56)
        assert stat.to_dict()["totalMs"] == 1234.6
        assert snapshot_from_dict(snapshot_to_dict([stat]))[0].total_ms == 1234.56
        row = _row(D1, "的", count=10, errors=1, total_ms=2500.04)
        assert row.to_dict()["totalMs"] == 2500.0
        back = daily_detail_from_dict(daily_detail_to_dict([row], D1, D1))
        assert back[0].total_ms == 2500.04

    def test_empty_report_and_ranking_have_no_entries(self) -> None:
        report = build_char_stats_report([])
        for key in ("weakest_by_error_rate", "slowest_by_avg_ms", "most_practiced"):
            assert report[key] == []
        assert report["totals"]["total_ms"] == 0.0
        ranking = build_daily_char_ranking([], D1)
        for key in ("weakest_by_error_rate", "slowest_by_avg_ms", "most_practiced"):
            assert ranking[key] == []
        assert ranking["totals"]["total_ms"] == 0.0


class TestReportAndRankingEntries:
    def test_same_avg_different_total_is_visible_on_both(self) -> None:
        # 两字均速同为 100.0ms，但总投入 1000ms 对 500ms：
        # 此前条目只有 avgMs，两字同高；现 totalMs 把差异读出。
        report = build_char_stats_report(
            [_stat("的", 10, 1, 1000.0), _stat("我", 5, 0, 500.0)]
        )
        by_char = {e["ch"]: e for e in report["slowest_by_avg_ms"]}
        assert by_char["的"]["avgMs"] == by_char["我"]["avgMs"] == 100.0
        assert by_char["的"]["totalMs"] == 1000.0
        assert by_char["我"]["totalMs"] == 500.0
        ranking = build_daily_char_ranking(
            [
                _row(D1, "的", count=10, errors=1, total_ms=1000.0),
                _row(D1, "我", count=5, errors=0, total_ms=500.0),
            ],
            D1,
        )
        by_char = {e["ch"]: e for e in ranking["slowest_by_avg_ms"]}
        assert by_char["的"]["avgMs"] == by_char["我"]["avgMs"] == 100.0
        assert by_char["的"]["totalMs"] == 1000.0
        assert by_char["我"]["totalMs"] == 500.0

    def test_all_three_lists_match_entity_key_sets(self) -> None:
        report = build_char_stats_report(
            [_stat("的", 10, 1, 2500.0), _stat("我", 20, 0, 4000.0)]
        )
        for key in ("weakest_by_error_rate", "slowest_by_avg_ms", "most_practiced"):
            for entry in report[key]:
                assert list(entry.keys()) == REPORT_KEYS
        ranking = build_daily_char_ranking(
            [
                _row(D1, "的", count=10, errors=1, total_ms=2500.0),
                _row(D1, "我", count=20, errors=0, total_ms=4000.0),
            ],
            D1,
        )
        for key in ("weakest_by_error_rate", "slowest_by_avg_ms", "most_practiced"):
            for entry in ranking[key]:
                assert list(entry.keys()) == RANKING_KEYS
        # totals 口径原样不动，仍含 Phase 42 / 41 的 total_ms。
        assert report["totals"]["total_ms"] == 6500.0
        assert ranking["totals"]["total_ms"] == 6500.0

    def test_min_count_and_other_day_rules_unchanged(self) -> None:
        report = build_char_stats_report(
            [_stat("的", 10, 1, 2500.0), _stat("我", 3, 0, 900.0)], min_count=5
        )
        assert report["totals"]["total_ms"] == 3400.0
        assert all(e["ch"] != "我" for e in report["weakest_by_error_rate"])
        ranking = build_daily_char_ranking(
            [
                _row(D1, "的", count=10, errors=1, total_ms=2500.0),
                _row(D1, "我", count=3, errors=0, total_ms=900.0),
                _row("2026-11-02", "他", count=10, total_ms=9999.0),
            ],
            D1,
        )
        assert ranking["totals"]["total_ms"] == 3400.0
        assert all(e["ch"] != "我" for e in ranking["weakest_by_error_rate"])
        assert all(e["ch"] != "他" for e in ranking["weakest_by_error_rate"])

    def test_empty_inputs_are_not_errors(self) -> None:
        # 空库 / 空日不是错误：三榜为空、totals 全 0（领域层
        # 既有语义，收口只锁死 total_ms 一项不被空输入带偏）。
        report = build_char_stats_report([])
        assert report["totals"]["total_ms"] == 0.0
        ranking = build_daily_char_ranking([], D1)
        assert ranking["totals"]["total_ms"] == 0.0
        assert ranking["day"] == D1


class TestServiceCliAdapterEntryTotals:
    def test_seeded_services_carry_entry_total_ms(self, tmp_path: Path) -> None:
        service = _seed_report_service(tmp_path, "s.db", [_stat("的", 10, 1, 2500.0)])
        entry = service.build_report()["slowest_by_avg_ms"][0]
        assert entry["totalMs"] == 2500.0
        service = _seed_daily_service(
            tmp_path, "d.db", [_row(D1, "的", count=10, errors=1, total_ms=2500.0)]
        )
        entry = service.daily_char_ranking(D1)["slowest_by_avg_ms"][0]
        assert entry["totalMs"] == 2500.0

    def test_cli_payloads_carry_entry_total_ms_and_ranking_is_read_only(
        self, tmp_path: Path, capsys
    ) -> None:
        db = str(tmp_path / "s.db")
        repo = SqliteCharStatsRepository(db_path=db)
        repo.init_db()
        repo.save_batch([_stat("的", 10, 1, 2500.0)])
        repo.close()
        assert (
            cli._cmd_report(argparse.Namespace(db=db, out=None, top_n=10, min_count=5))
            == 0
        )
        payload = json.loads(capsys.readouterr().out)
        assert payload["slowest_by_avg_ms"][0]["totalMs"] == 2500.0
        db2 = str(tmp_path / "d2.db")
        repo2 = SqliteCharStatsRepository(db_path=db2)
        repo2.init_db()
        repo2.add_daily_batch([_row(D1, "的", count=10, errors=1, total_ms=2500.0)])
        repo2.close()
        assert (
            cli._cmd_daily_ranking(
                argparse.Namespace(day=D1, db=db2, out=None, top_n=10, min_count=5)
            )
            == 0
        )
        payload = json.loads(capsys.readouterr().out)
        assert payload["slowest_by_avg_ms"][0]["totalMs"] == 2500.0
        repo3 = SqliteCharStatsRepository(db_path=db2)
        try:
            repo3.init_db()
            assert len(repo3.get_daily_range(D1, D1)) == 1
        finally:
            repo3.close()

    def test_view_export_round_trip_shares_entry_total_ms(self, tmp_path: Path) -> None:
        service = _seed_report_service(tmp_path, "s.db", [_stat("的", 10, 1, 2500.0)])
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured: dict[str, list] = {"loaded": [], "exported": [], "failed": []}
        adapter.charStatsReportLoaded.connect(captured["loaded"].append)
        adapter.charStatsReportExported.connect(captured["exported"].append)
        adapter.charStatsReportExportFailed.connect(captured["failed"].append)
        adapter.buildReport()
        assert captured["loaded"][0]["slowest_by_avg_ms"][0]["totalMs"] == 2500.0
        out = tmp_path / "report.json"
        adapter.exportReport(str(out))
        assert captured["failed"] == []
        payload = json.loads(out.read_text(encoding="utf-8"))
        assert payload["slowest_by_avg_ms"][0]["totalMs"] == 2500.0
        assert payload == captured["loaded"][0]

        service = _seed_daily_service(
            tmp_path, "d.db", [_row(D1, "的", count=10, errors=1, total_ms=2500.0)]
        )
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = {"loaded": [], "exported": [], "failed": []}
        adapter.charStatsDailyRankingLoaded.connect(captured["loaded"].append)
        adapter.charStatsDailyRankingExported.connect(captured["exported"].append)
        adapter.charStatsDailyRankingExportFailed.connect(captured["failed"].append)
        adapter.buildDailyCharRanking(D1)
        assert captured["loaded"][0]["slowest_by_avg_ms"][0]["totalMs"] == 2500.0
        out = tmp_path / "ranking.json"
        adapter.exportDailyCharRanking(str(out), D1)
        assert captured["failed"] == []
        payload = json.loads(out.read_text(encoding="utf-8"))
        assert payload["slowest_by_avg_ms"][0]["totalMs"] == 2500.0
        assert payload == captured["loaded"][0]

    def test_adapter_export_rejects_damaged_entries(self, tmp_path: Path) -> None:
        class _DamagedReportService:
            def build_report(self, top_n: int = 10, min_count: int = 5) -> dict:
                return {
                    "totals": {
                        "distinct_chars": 1,
                        "total_keystrokes": 10,
                        "total_errors": 1,
                        "error_rate": 10.0,
                        "avg_ms": 250.0,
                        "total_ms": 2500.0,
                    },
                    "weakest_by_error_rate": [
                        {
                            "ch": "的",
                            "charCount": 10,
                            "errorCharCount": 1,
                            "errorRate": 10.0,
                            "avgMs": 250.0,
                            "minMs": 100.0,
                            "maxMs": 900.0,
                            "lastSeen": "2026-10-31 20:00:00",
                        }
                    ],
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
            char_stats_service=_DamagedReportService()  # type: ignore[arg-type]
        )
        adapter._thread_pool = SyncThreadPool()
        captured: dict[str, list] = {"exported": [], "failed": []}
        adapter.charStatsReportExported.connect(captured["exported"].append)
        adapter.charStatsReportExportFailed.connect(captured["failed"].append)
        out = tmp_path / "report.json"
        adapter.exportReport(str(out))
        assert captured["exported"] == []
        assert len(captured["failed"]) == 1
        assert not out.exists()

        class _DamagedRankingService:
            def daily_char_ranking(
                self, day: str, top_n: int = 10, min_count: int = 5
            ) -> dict:
                return {
                    "day": day,
                    "totals": {
                        "distinct_chars": 1,
                        "total_keystrokes": 10,
                        "total_errors": 1,
                        "error_rate": 10.0,
                        "avg_ms": 250.0,
                        "total_ms": 2500.0,
                    },
                    "weakest_by_error_rate": [
                        {
                            "day": day,
                            "ch": "的",
                            "charCount": 10,
                            "errorCharCount": 1,
                            "errorRate": 10.0,
                            "avgMs": 250.0,
                            "minMs": 200.0,
                            "maxMs": 300.0,
                        }
                    ],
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
        captured = {"exported": [], "failed": []}
        adapter.charStatsDailyRankingExported.connect(captured["exported"].append)
        adapter.charStatsDailyRankingExportFailed.connect(captured["failed"].append)
        out = tmp_path / "ranking.json"
        adapter.exportDailyCharRanking(str(out), D1)
        assert captured["exported"] == []
        assert len(captured["failed"]) == 1
        assert not out.exists()


class TestPhase45QmlSurface:
    def test_report_formatter_appends_entry_total_in_all_three_modes(self):
        qml = SECTION.read_text(encoding="utf-8")
        block = _formatter_block(
            qml, "_formatReportEntries", "_formatDailyRankingEntries"
        )
        assert block.count("总耗时 ") == 3
        assert '总耗时 " + _msDisplay(e.totalMs) + "ms' in block
        assert "e.errorRate" in block
        assert "e.avgMs" in block
        assert "e.charCount" in block

    def test_daily_ranking_formatter_appends_entry_total_in_all_three_modes(self):
        qml = SECTION.read_text(encoding="utf-8")
        block = _formatter_block(
            qml, "_formatDailyRankingEntries", "_formatDailyRangeRankingEntries"
        )
        assert block.count("总耗时 ") == 3
        assert '总耗时 " + _msDisplay(e.totalMs) + "ms' in block
        assert "e.errorRate" in block
        assert "e.avgMs" in block
        assert "e.charCount" in block

    def test_report_loaded_sets_display(self):
        qml = SECTION.read_text(encoding="utf-8")
        loaded = _handler_body(qml, "onCharStatsReportLoaded")
        assert "reportLoaded = true" in loaded
        assert "reportTotalsText =" in loaded
        assert (
            'reportWeakestText = _formatReportEntries(data.weakest_by_error_rate, "error")'
            in loaded
        )
        assert (
            'reportSlowestText = _formatReportEntries(data.slowest_by_avg_ms, "slow")'
            in loaded
        )
        assert (
            'reportMostText = _formatReportEntries(data.most_practiced, "count")'
            in loaded
        )
        assert "reportStatusText =" in loaded

    def test_report_failed_clears_loaded_flag_only(self):
        # 报告生成失败处理器只清 reportLoaded 与状态行（Phase 8
        # 收口同款）：它不设总量行与三榜文本，门禁如实锁死该语义，
        # 不虚构一个“清空榜单”的行为。
        qml = SECTION.read_text(encoding="utf-8")
        failed = _handler_body(qml, "onCharStatsReportFailed")
        assert "reportLoaded = false" in failed
        assert "reportStatusText =" in failed
        assert "reportTotalsText =" not in failed
        assert "reportWeakestText =" not in failed

    def test_daily_ranking_loaded_sets_entries_and_display(self):
        qml = SECTION.read_text(encoding="utf-8")
        loaded = _handler_body(qml, "onCharStatsDailyRankingLoaded")
        assert "dailyRankingLoaded = true" in loaded
        assert "dailyRankingTotalsText =" in loaded
        assert "dailyRankingWeakestEntries =" in loaded
        assert "dailyRankingSlowestEntries =" in loaded
        assert "dailyRankingMostEntries =" in loaded
        assert (
            'dailyRankingWeakestText = _formatDailyRankingEntries(data.weakest_by_error_rate, "error")'
            in loaded
        )
        assert (
            'dailyRankingSlowestText = _formatDailyRankingEntries(data.slowest_by_avg_ms, "slow")'
            in loaded
        )
        assert (
            'dailyRankingMostText = _formatDailyRankingEntries(data.most_practiced, "count")'
            in loaded
        )
        assert "dailyRankingStatusText =" in loaded

    def test_daily_ranking_failed_clears_entries_not_texts(self):
        # 单日榜单失败处理器清 Loaded 与三榜条目列表、设状态行，
        # 但不设总量行与三榜文本——如实锁死该语义，不套用报告卡
        # 或对比卡的语义。
        qml = SECTION.read_text(encoding="utf-8")
        failed = _handler_body(qml, "onCharStatsDailyRankingFailed")
        assert "dailyRankingLoaded = false" in failed
        assert "dailyRankingWeakestEntries = []" in failed
        assert "dailyRankingSlowestEntries = []" in failed
        assert "dailyRankingMostEntries = []" in failed
        assert "dailyRankingStatusText =" in failed
        assert "dailyRankingTotalsText =" not in failed
        assert "dailyRankingWeakestText =" not in failed

    def test_exports_touch_only_status_text(self):
        qml = SECTION.read_text(encoding="utf-8")
        exported = _handler_body(qml, "onCharStatsReportExported")
        assert "reportStatusText =" in exported
        assert "reportTotalsText =" not in exported
        assert "reportWeakestText =" not in exported
        assert "reportLoaded" not in exported
        failed = _handler_body(qml, "onCharStatsReportExportFailed")
        assert "reportStatusText =" in failed
        assert "reportTotalsText =" not in failed
        assert "reportLoaded" not in failed
        exported = _handler_body(qml, "onCharStatsDailyRankingExported")
        assert "dailyRankingStatusText =" in exported
        assert "dailyRankingTotalsText =" not in exported
        assert "dailyRankingWeakestText =" not in exported
        assert "dailyRankingLoaded" not in exported
        assert "dailyRankingWeakestEntries" not in exported
        failed = _handler_body(qml, "onCharStatsDailyRankingExportFailed")
        assert "dailyRankingStatusText =" in failed
        assert "dailyRankingTotalsText =" not in failed
        assert "dailyRankingLoaded" not in failed
        assert "dailyRankingWeakestEntries" not in failed
