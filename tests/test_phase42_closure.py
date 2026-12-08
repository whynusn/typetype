"""Phase 42 完成宣告收口门禁（见 ADR-232）。

审计 Phase 42 的既定范围是否全部落地：part1 累计学习分析报告
总耗时字段（报告 totals 新增 total_ms = 全库 total_ms 原值加总
1 位小数，不由 avg_ms 反推；空库 0.0；totals 不受 min_count
影响；Adapter 报告导出校验纳管 total_ms；设置页报告总量行末尾
追加总耗时，既有顺序文案不动；CLI report 直通领域 dict 自动
同口径）。本轮不新增任何统计口径、载体格式、合并语义与界面
组件：只把 part1 既定范围固化为自动化门禁并宣告 Phase 42 完成。
不联网、不启动 UI；QML 真实加载由 tests/ui_probe 冒烟覆盖。

编号说明：Phase 42 的 ADR 是连续的——231（part1），本收口为 232。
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
PART1_TEST = REPO_ROOT / "tests/test_phase42_part1_report_total_time.py"

_spec = importlib.util.spec_from_file_location("char_stats_sync_cli_42c", SCRIPT)
assert _spec is not None and _spec.loader is not None
cli = importlib.util.module_from_spec(_spec)
sys.modules["char_stats_sync_cli_42c"] = cli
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


class TestPhase42Adrs:
    def test_part1_and_closure_adrs_exist(self):
        part1 = _read_adr(231)
        assert "累计学习分析报告总耗时字段" in part1
        assert "total_ms" in part1
        closure = _read_adr(232)
        assert "完成" in closure
        assert "累计学习分析报告" in closure
        # 收口 ADR 必须明言仍未做的事项，不许把阻塞项写成已完成。
        assert "多设备水位同步" in closure
        assert "52dazi" in closure

    def test_part1_test_file_still_present(self):
        assert PART1_TEST.exists(), "Phase 42-part1 测试文件必须仍在"


class TestReportTotalMsInvariants:
    def test_report_totals_are_six_keys_in_order(self):
        report = build_char_stats_report([_stat("的", 10, 1, 2500.0)])
        assert list(report["totals"].keys()) == [
            "distinct_chars",
            "total_keystrokes",
            "total_errors",
            "error_rate",
            "avg_ms",
            "total_ms",
        ]

    def test_same_avg_different_total(self):
        busy = build_char_stats_report([_stat("的", 100, 0, 25000.0)])
        light = build_char_stats_report([_stat("的", 10, 0, 2500.0)])
        assert busy["totals"]["avg_ms"] == light["totals"]["avg_ms"] == 250.0
        assert busy["totals"]["total_ms"] == 25000.0
        assert light["totals"]["total_ms"] == 2500.0

    def test_total_is_raw_sum_not_avg_times_count(self):
        report = build_char_stats_report(
            [
                _stat("的", 1, 0, 100.04),
                _stat("是", 1, 0, 100.04),
                _stat("我", 1, 0, 100.04),
            ]
        )
        assert report["totals"]["avg_ms"] == 100.0
        assert report["totals"]["total_ms"] == 300.1

    def test_empty_library_totals_are_zero(self):
        assert build_char_stats_report([])["totals"] == {
            "distinct_chars": 0,
            "total_keystrokes": 0,
            "total_errors": 0,
            "error_rate": 0.0,
            "avg_ms": 0.0,
            "total_ms": 0.0,
        }

    def test_report_totals_ignore_min_count(self):
        report = build_char_stats_report(
            [_stat("的", 10, 1, 2500.0), _stat("我", 3, 0, 900.0)],
            min_count=5,
        )
        assert report["totals"]["total_ms"] == 3400.0
        assert report["totals"]["total_keystrokes"] == 13
        assert all(e["ch"] != "我" for e in report["weakest_by_error_rate"])

    def test_service_report_carries_total_ms(self, tmp_path: Path) -> None:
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

    def test_view_export_round_trip_shares_total_ms(self, tmp_path: Path) -> None:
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

    def test_damaged_export_still_rejected(self, tmp_path: Path) -> None:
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


class TestPhase42QmlSurface:
    def test_report_line_has_six_slots_in_order(self):
        qml = SECTION.read_text(encoding="utf-8")
        body = _handler_body(qml, "onCharStatsReportLoaded")
        args = [
            "totals.distinct_chars",
            "totals.total_keystrokes",
            "totals.total_errors",
            "totals.error_rate",
            "totals.avg_ms",
            "totals.total_ms",
        ]
        positions = [body.index(arg) for arg in args]
        assert positions == sorted(positions), "报告总量行六项顺序必须与 part1 一致"
        assert "总耗时 %6ms" in body

    def test_loaded_sets_display(self):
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

    def test_failed_clears_loaded_flag_only(self):
        # 报告生成失败处理器只清 reportLoaded 与状态行（Phase 8
        # 收口同款）：它不设总量行与三榜文本，门禁如实锁死该语义，
        # 不虚构一个“清空榜单”的行为。
        qml = SECTION.read_text(encoding="utf-8")
        failed = _handler_body(qml, "onCharStatsReportFailed")
        assert "reportLoaded = false" in failed
        assert "reportStatusText =" in failed
        assert "reportTotalsText =" not in failed
        assert "reportWeakestText =" not in failed

    def test_export_does_not_touch_displayed_payload(self):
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
