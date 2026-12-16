"""累计学习分析报告总耗时字段（Phase 42-part1，见 ADR-231）。

Phase 33–41 已把 total_ms 补齐到按日链路全部 totals 口径（趋势
单日项、单日榜单、区间汇总、区间榜单、双区间对比、单字轨迹），
唯独 Phase 8 的累计学习分析报告 build_char_stats_report 的 totals
仍缺它：同均速不同总投入的两库在平均耗时上同高，却无法从报告
本身读出“全库总共花了多久”——只能回各字 total_ms 心算。本轮把
按日系列之外的这一处同款缺口补齐：

- 领域：报告 totals 新增 total_ms = 全库 total_ms 原值加总
  （1 位小数，不由 avg_ms × total_keystrokes 反推，与按日链路
  同款立场）；空库 0.0；totals 不受 min_count 影响，仍反映全库。
- Service / CLI 直通领域 dict，自动同口径，无新命令与参数。
- Adapter 报告导出校验纳管 total_ms：缺失或非数值字段的
  损坏载体走 exportFailed、零写盘。
- 设置页报告总量行末尾追加总耗时，既有顺序文案不动。

覆盖：纯领域（空库、同均速不同总投入、min_count 独立性、
原值加总鉴别）、Service、CLI（stdout 与 --out 同口径）、
Adapter 导出（文件含 total_ms、损坏载体导出失败零写盘、查看 →
导出往返同源）、QML 展示行与 ADR 门禁。不联网、不启动 UI。
"""

import argparse
import importlib.util
import json
import sys
from pathlib import Path

from src.backend.domain.services.char_stats_report import build_char_stats_report
from src.backend.domain.services.char_stats_service import CharStatsService
from src.backend.integration.sqlite_char_stats_repository import (
    SqliteCharStatsRepository,
)
from src.backend.models.entity.char_stat import CharStat
from src.backend.presentation.adapters.char_stats_adapter import CharStatsAdapter
from tests.sync_thread_pool import SyncThreadPool

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "char_stats_sync.py"
SECTION = REPO_ROOT / "src/qml/settings/CharStatsSyncSection.qml"
ADR = REPO_ROOT / "docs" / "decisions" / "231-phase42-report-total-time.md"

_spec = importlib.util.spec_from_file_location("char_stats_sync_cli_42", SCRIPT)
assert _spec is not None and _spec.loader is not None
cli = importlib.util.module_from_spec(_spec)
sys.modules["char_stats_sync_cli_42"] = cli
_spec.loader.exec_module(cli)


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


def _seeded_service(
    tmp_path: Path, name: str, rows: list[CharStat]
) -> CharStatsService:
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / name))
    repo.init_db()
    repo.save_batch(rows)
    return CharStatsService(repository=repo)


class TestPureReportTotalMs:
    def test_empty_library_totals_are_six_fields_with_zero_total(self) -> None:
        report = build_char_stats_report([])
        assert report["totals"] == {
            "distinct_chars": 0,
            "total_keystrokes": 0,
            "total_errors": 0,
            "error_rate": 0.0,
            "avg_ms": 0.0,
            "total_ms": 0.0,
        }

    def test_same_avg_different_total(self) -> None:
        # 同均速（250ms）：100 次 × 250ms 与 10 次 × 250ms 在 avg_ms
        # 上同高，报告 totals 总耗时 25000ms 对 2500ms 必须区分。
        busy = build_char_stats_report([_stat("的", 100, 0, 25000.0)])
        light = build_char_stats_report([_stat("的", 10, 0, 2500.0)])
        assert busy["totals"]["avg_ms"] == light["totals"]["avg_ms"] == 250.0
        assert busy["totals"]["total_ms"] == 25000.0
        assert light["totals"]["total_ms"] == 2500.0

    def test_min_count_independent(self) -> None:
        # 未达 min_count 的字不进榜，但 totals 仍含它的总耗时
        # （totals 反映全库，与 Phase 8-part1 同款）。
        report = build_char_stats_report(
            [_stat("的", 10, 1, 2500.0), _stat("我", 3, 0, 900.0)],
            min_count=5,
        )
        assert report["totals"]["total_ms"] == 3400.0
        assert report["totals"]["total_keystrokes"] == 13
        assert all(e["ch"] != "我" for e in report["weakest_by_error_rate"])

    def test_total_is_raw_sum_not_avg_times_count(self) -> None:
        # 原值加总鉴别例：3 字各 1 次、总耗时 100.04ms，avg_ms 已取整
        # 为 100.0ms，若由 avg_ms 反推得 300.0ms；原值加总取整为
        # 300.1ms。
        report = build_char_stats_report(
            [
                _stat("的", 1, 0, 100.04),
                _stat("是", 1, 0, 100.04),
                _stat("我", 1, 0, 100.04),
            ]
        )
        assert report["totals"]["avg_ms"] == 100.0
        assert report["totals"]["total_ms"] == 300.1


class TestServiceAndCliTotalMs:
    def test_seeded_service_report_carries_total_ms(self, tmp_path: Path) -> None:
        service = _seeded_service(
            tmp_path,
            "s.db",
            [_stat("的", 10, 1, 2500.0), _stat("是", 5, 0, 500.0)],
        )
        assert service.build_report()["totals"]["total_ms"] == 3000.0

    def test_cli_report_carries_total_ms(self, tmp_path: Path, capsys) -> None:
        db = str(tmp_path / "s.db")
        repo = SqliteCharStatsRepository(db_path=db)
        repo.init_db()
        repo.save_batch([_stat("的", 10, 1, 2500.0)])
        repo.close()
        assert (
            cli._cmd_report(argparse.Namespace(db=db, out=None, top_n=10, min_count=5))
            == 0
        )
        assert json.loads(capsys.readouterr().out)["totals"]["total_ms"] == 2500.0
        out = str(tmp_path / "report.json")
        assert (
            cli._cmd_report(argparse.Namespace(db=db, out=out, top_n=10, min_count=5))
            == 0
        )
        payload = json.loads(Path(out).read_text(encoding="utf-8"))
        assert payload["totals"]["total_ms"] == 2500.0


class TestAdapterExportAndQml:
    def test_adapter_view_then_export_share_total_ms(self, tmp_path: Path) -> None:
        service = _seeded_service(tmp_path, "s.db", [_stat("的", 10, 1, 2500.0)])
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured: dict[str, list] = {
            "loaded": [],
            "exported": [],
            "failed": [],
        }
        adapter.charStatsReportLoaded.connect(captured["loaded"].append)
        adapter.charStatsReportExported.connect(captured["exported"].append)
        adapter.charStatsReportExportFailed.connect(captured["failed"].append)
        adapter.buildReport()
        assert captured["loaded"][0]["totals"]["total_ms"] == 2500.0
        out = tmp_path / "report.json"
        adapter.exportReport(str(out))
        assert captured["failed"] == []
        payload = json.loads(out.read_text(encoding="utf-8"))
        assert payload["totals"]["total_ms"] == 2500.0
        assert payload == captured["loaded"][0]

    def test_adapter_export_rejects_damaged_totals(self, tmp_path: Path) -> None:
        class _DamagedReportService:
            def build_report(self, top_n: int = 10, min_count: int = 5) -> dict:
                return {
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

    def test_qml_report_line_shows_total_ms(self) -> None:
        text = SECTION.read_text(encoding="utf-8")
        assert (
            "共 %1 字，%2 次击键，%3 次错误，错误率 %4%，平均耗时 %5ms，总耗时 %6ms"
            in text
        )

    def test_adr_exists_and_states_scope(self) -> None:
        assert ADR.exists()
        text = ADR.read_text(encoding="utf-8")
        assert "total_ms" in text
        assert "build_char_stats_report" in text
        assert "Phase 42-part1" in text
