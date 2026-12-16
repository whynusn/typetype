"""实体级 to_dict() 总耗时字段（Phase 45-part1，见 ADR-237）。

缺口：CharStat / DailyCharStat 内部都持有 total_ms，却在
to_dict() 公开时丢弃——累计报告与单日榜单三榜条目都直接复用
to_dict()，于是同均速不同总投入的两字在条目平均耗时上同高，
无法从条目本身读出单字总投入，与 Phase 43 区间榜单条目缺口
同款，只是位置从聚合层移到了实体序列化层。

本轮：两实体 to_dict() 各新增 totalMs（原值取整 1 位，不由
avgMs × charCount 反推）；累计报告与单日榜单条目随之同口径；
Service / CLI 直通领域 dict 自动同口径；Adapter 两路导出校验
纳管条目 totalMs（缺失走 exportFailed、零写盘）；设置页两卡
三档文本行末尾追加条目总耗时。快照与明细载体继续用原始字段
（to_dict() 的 totalMs 是取整展示值，往返会失真），行为不动，
只同步四处旧注释的表述。
不改排序、分桶、min_count、totals 口径；不改薄弱字页展示；
不做多设备水位同步，不碰 52dazi 官方格式。
不联网、不启动 UI。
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
ADR = REPO_ROOT / "docs" / "decisions" / "237-phase45-entity-total-time.md"

_spec = importlib.util.spec_from_file_location("char_stats_sync_cli_45", SCRIPT)
assert _spec is not None and _spec.loader is not None
cli = importlib.util.module_from_spec(_spec)
sys.modules["char_stats_sync_cli_45"] = cli
_spec.loader.exec_module(cli)

D1 = "2026-11-01"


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


class TestEntityTotalMs:
    def test_char_stat_key_set_is_nine_with_total_ms(self) -> None:
        entry = _stat("的", 10, 1, 2500.0).to_dict()
        assert set(entry.keys()) == {
            "ch",
            "charCount",
            "errorCharCount",
            "errorRate",
            "avgMs",
            "totalMs",
            "minMs",
            "maxMs",
            "lastSeen",
        }
        assert entry["avgMs"] == 250.0
        assert entry["totalMs"] == 2500.0

    def test_daily_stat_key_set_is_nine_with_total_ms(self) -> None:
        entry = _row(D1, "的", count=10, errors=1, total_ms=2500.0).to_dict()
        assert set(entry.keys()) == {
            "day",
            "ch",
            "charCount",
            "errorCharCount",
            "errorRate",
            "avgMs",
            "totalMs",
            "minMs",
            "maxMs",
        }
        assert entry["avgMs"] == 250.0
        assert entry["totalMs"] == 2500.0

    def test_entity_total_is_original_not_avg_times_count(self) -> None:
        # 鉴别例：6 次、total_ms 300.12ms：avgMs 取整为 50.0ms，
        # 反推得 300.0ms；原值取整为 300.1ms。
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


class TestReportAndRankingEntries:
    def test_same_avg_different_total_is_visible_on_entries(self) -> None:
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

    def test_all_three_lists_carry_total_ms_with_exact_key_sets(self) -> None:
        report = build_char_stats_report(
            [_stat("的", 10, 1, 2500.0), _stat("我", 20, 0, 4000.0)]
        )
        for key in ("weakest_by_error_rate", "slowest_by_avg_ms", "most_practiced"):
            for entry in report[key]:
                assert set(entry.keys()) == {
                    "ch",
                    "charCount",
                    "errorCharCount",
                    "errorRate",
                    "avgMs",
                    "totalMs",
                    "minMs",
                    "maxMs",
                    "lastSeen",
                }
        ranking = build_daily_char_ranking(
            [
                _row(D1, "的", count=10, errors=1, total_ms=2500.0),
                _row(D1, "我", count=20, errors=0, total_ms=4000.0),
            ],
            D1,
        )
        for key in ("weakest_by_error_rate", "slowest_by_avg_ms", "most_practiced"):
            for entry in ranking[key]:
                assert set(entry.keys()) == {
                    "day",
                    "ch",
                    "charCount",
                    "errorCharCount",
                    "errorRate",
                    "avgMs",
                    "totalMs",
                    "minMs",
                    "maxMs",
                }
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


class TestServiceAndCli:
    def test_seeded_services_carry_entry_total_ms(self, tmp_path: Path) -> None:
        service = _seed_report_service(tmp_path, "s.db", [_stat("的", 10, 1, 2500.0)])
        entry = service.build_report()["slowest_by_avg_ms"][0]
        assert entry["totalMs"] == 2500.0
        service = _seed_daily_service(
            tmp_path, "d.db", [_row(D1, "的", count=10, errors=1, total_ms=2500.0)]
        )
        entry = service.daily_char_ranking(D1)["slowest_by_avg_ms"][0]
        assert entry["totalMs"] == 2500.0

    def test_cli_report_and_ranking_carry_entry_total_ms(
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
        out = str(tmp_path / "report.json")
        assert (
            cli._cmd_report(argparse.Namespace(db=db, out=out, top_n=10, min_count=5))
            == 0
        )
        payload = json.loads(Path(out).read_text(encoding="utf-8"))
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


class TestAdapterExportAndQml:
    def test_adapter_view_then_export_share_entry_total_ms(
        self, tmp_path: Path
    ) -> None:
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
                    # 故意缺 totalMs：导出校验必须拦截，不写盘。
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
                    # 故意缺 totalMs：导出校验必须拦截，不写盘。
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

    def test_qml_entry_lines_show_total_ms(self) -> None:
        text = SECTION.read_text(encoding="utf-8")
        start = text.index("function _formatReportEntries")
        end = text.index("function _formatDailyRangeRankingEntries")
        block = text[start:end]
        assert "总耗时 " + '" + _msDisplay(e.totalMs) + "ms' in block
        # 两卡三档文案顺序原样不动：错误率档在前、平均耗时档居中、
        # 次数档在后，且每档都追加总耗时。
        assert block.count("总耗时 ") == 6

    def test_adr_exists_and_states_scope(self) -> None:
        assert ADR.exists()
        text = ADR.read_text(encoding="utf-8")
        assert "totalMs" in text
        assert "CharStat.to_dict()" in text
        assert "DailyCharStat.to_dict()" in text
        assert "Phase 45-part1" in text
