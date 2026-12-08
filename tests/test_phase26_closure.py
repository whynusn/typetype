"""Phase 26 完成宣告收口门禁（见 ADR-197）。

审计 Phase 26 的既定范围是否全部落地：Phase 26 只有 part1
（ADR-196：Adapter exportDailyRangeSummary + Bridge 对话框 /
直写槽 + 设置页区间汇总卡导出按钮，把 CLI daily-summary --out
接到设置页）与本收口 part2。本轮不新增任何统计口径、载体
格式、合并语义与界面组件：收口门禁把 part1 + Phase 25 链的
不变量锁死为自动化测试——查看与导出同口径、导出时重新聚合
（不是上次查看的缓存）、导出失败不清空已展示汇总、导出只读
不写库不记账不记回执、无日仓退化为零汇总仍导出成功、非法
区间与写盘失败零写盘且不发 exported、CLI stdout 与 --out 文件
同口径、设置页“删除卡 → 区间汇总卡（查看 + 导出同卡）”顺序
与接线完整。多设备水位同步与 52dazi 官方格式一律不动；
不联网、不启动 UI。

编号说明：Phase 26 的 ADR 是连续的——196（part1），本收口为 197。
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
PART1 = REPO_ROOT / "tests" / "test_phase26_part1_daily_summary_qml_export.py"
PHASE25_CLOSURE = REPO_ROOT / "tests" / "test_phase25_closure.py"

_spec = importlib.util.spec_from_file_location("char_stats_sync_cli_26c", SCRIPT)
assert _spec is not None and _spec.loader is not None
cli = importlib.util.module_from_spec(_spec)
sys.modules["char_stats_sync_cli_26c"] = cli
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
    captured: dict[str, list] = {"exported": [], "failed": []}
    adapter.charStatsDailyRangeSummaryExported.connect(captured["exported"].append)
    adapter.charStatsDailyRangeSummaryExportFailed.connect(captured["failed"].append)
    return captured


def _function_body(text: str, name: str) -> str:
    start = text.index(f"function {name}")
    rest = text[start:]
    # 下一个同级 function 即本函数结束；若无则取到文件尾。
    nxt = rest.find("\n        function ", 1)
    return rest if nxt == -1 else rest[:nxt]


class TestPhase26Adrs:
    def test_part_adr_and_closure_adr_exist(self) -> None:
        assert "Phase 26-part1" in _read_adr(196)
        closure = _read_adr(197)
        assert "Phase 26-part2" in closure
        # 收口 ADR 明确多设备水位同步与 52dazi 官方格式仍为未做事项。
        assert "多设备水位同步" in closure
        assert "52dazi" in closure

    def test_part_test_files_still_present(self) -> None:
        assert PART1.exists()
        assert PHASE25_CLOSURE.exists()


class TestSummaryExportChainInvariants:
    def test_closed_interval_distinct_and_coverage(self, tmp_path: Path) -> None:
        _seed_repo(
            tmp_path,
            "s.db",
            [
                _row("2026-10-01", "的", count=10, errors=1, total_ms=2500.0),
                _row("2026-10-02", "的", count=10, errors=1, total_ms=2500.0),
                _row("2026-10-02", "我", count=10, errors=0, total_ms=2000.0),
                _row("2026-10-04", "你", count=10, errors=0, total_ms=1000.0),
            ],
        )
        service = _service(tmp_path, "s.db")
        summary = service.daily_range_summary("2026-10-01", "2026-10-03")
        # 两端都计、区间外行（10-04）不计；同一字跨日只计一次。
        assert summary["total_keystrokes"] == 30
        assert summary["distinct_chars"] == 2
        assert summary["days_in_range"] == 3
        assert summary["days_with_records"] == 2
        assert summary["days_without_records"] == 1

    def test_export_file_equals_service_summary_and_is_repeatable(
        self, tmp_path: Path
    ) -> None:
        _seed_repo(
            tmp_path,
            "s.db",
            [_row("2026-10-01", "的", count=10), _row("2026-10-02", "我")],
        )
        service = _service(tmp_path, "s.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        out = tmp_path / "summary.json"
        adapter.exportDailyRangeSummary("2026-10-01", "2026-10-02", str(out))
        assert captured["failed"] == []
        assert len(captured["exported"]) == 1
        # 导出文件即 Service 汇总（与查看 / CLI 同口径），重复导出一致。
        assert json.loads(
            out.read_text(encoding="utf-8")
        ) == service.daily_range_summary("2026-10-01", "2026-10-02")
        first = out.read_text(encoding="utf-8")
        adapter.exportDailyRangeSummary("2026-10-01", "2026-10-02", str(out))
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
        out = tmp_path / "summary.json"
        # 不先查看直接导出：导出必须先 flush 再聚合，含待落库行。
        adapter.exportDailyRangeSummary(today, today, str(out))
        assert captured["failed"] == []
        summary = json.loads(out.read_text(encoding="utf-8"))
        assert summary["total_keystrokes"] == 1
        assert summary["days_with_records"] == 1

    def test_no_daily_repo_degrades_to_zero_export(self, tmp_path: Path) -> None:
        service = CharStatsService(repository=NoopCharStatsRepository())
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        out = tmp_path / "summary.json"
        adapter.exportDailyRangeSummary("2026-10-01", "2026-10-03", str(out))
        # 无日仓不是失败：仍导出零汇总。
        assert captured["failed"] == []
        assert len(captured["exported"]) == 1
        summary = json.loads(out.read_text(encoding="utf-8"))
        assert summary["total_keystrokes"] == 0
        assert summary["days_in_range"] == 3
        assert summary["days_without_records"] == 3

    def test_invalid_and_write_failure_write_nothing(self, tmp_path: Path) -> None:
        _seed_repo(tmp_path, "s.db", [_row("2026-10-01", "的")])
        service = _service(tmp_path, "s.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        out = tmp_path / "summary.json"
        adapter.exportDailyRangeSummary("2026-10-02", "2026-10-01", str(out))
        adapter.exportDailyRangeSummary("2026-10-01", "2026-10-01", str(tmp_path))
        assert captured["exported"] == []
        assert len(captured["failed"]) == 2
        assert not out.exists()


class TestCliSummaryClosure:
    def test_stdout_and_out_file_agree(self, tmp_path: Path, capsys) -> None:
        db = str(tmp_path / "s.db")
        _seed_repo(
            tmp_path,
            "s.db",
            [
                _row("2026-10-01", "的", count=10, errors=1, total_ms=2500.0),
                _row("2026-10-02", "我", count=10, errors=0, total_ms=2000.0),
            ],
        )
        assert (
            cli._cmd_daily_summary(
                argparse.Namespace(
                    start="2026-10-01",
                    end="2026-10-02",
                    db=db,
                    out=None,
                )
            )
            == 0
        )
        stdout_summary = json.loads(capsys.readouterr().out)
        out = str(tmp_path / "summary.json")
        assert (
            cli._cmd_daily_summary(
                argparse.Namespace(
                    start="2026-10-01",
                    end="2026-10-02",
                    db=db,
                    out=out,
                )
            )
            == 0
        )
        # 设置页导出文件与 CLI --out 同口径：此处 CLI 两路一致即锁死口径源。
        assert json.loads(Path(out).read_text(encoding="utf-8")) == stdout_summary


class TestQmlSummaryExportLoopWiring:
    def test_summary_card_follows_delete_card_with_view_and_export(self) -> None:
        text = SECTION.read_text(encoding="utf-8")
        delete_pos = text.index("原子删除起止日期闭区间内的日行")
        summary_pos = text.index('title: qsTr("区间汇总")')
        assert summary_pos > delete_pos
        # 查看与导出同卡、同起止日期框。
        assert "查看区间汇总" in text
        assert "导出区间汇总" in text
        assert "dailyRangeSummaryStartDayTextField" in text
        assert "dailyRangeSummaryEndDayTextField" in text
        assert "onCharStatsDailyRangeSummaryLoaded" in text
        assert "onCharStatsDailyRangeSummaryExported" in text
        assert "onCharStatsDailyRangeSummaryExportFailed" in text
        # 汇总卡只读：不写库、不记账、不记回执，且与 CLI 同口径。
        assert "只读聚合" in text
        assert "daily-summary" in text
        assert "不写库" in text
        assert "不记账" in text
        assert "不记回执" in text

    def test_export_handlers_do_not_clear_displayed_summary(self) -> None:
        text = SECTION.read_text(encoding="utf-8")
        exported = _function_body(text, "onCharStatsDailyRangeSummaryExported")
        failed = _function_body(text, "onCharStatsDailyRangeSummaryExportFailed")
        # 导出成功 / 失败只改状态行：不得清空已展示的汇总行与 loaded 标记。
        # 注意：查看失败处理器本来就会清空，这是查看语义，不是导出语义。
        for body in (exported, failed):
            assert "dailyRangeSummaryLoaded = false" not in body
            assert 'dailyRangeSummaryText = ""' not in body

    def test_bridge_and_adapter_wiring(self) -> None:
        bridge = BRIDGE.read_text(encoding="utf-8")
        adapter = ADAPTER.read_text(encoding="utf-8")
        for name in (
            "charStatsDailyRangeSummaryLoaded",
            "charStatsDailyRangeSummaryFailed",
            "charStatsDailyRangeSummaryExported",
            "charStatsDailyRangeSummaryExportFailed",
            "loadCharStatsDailyRangeSummary",
            "exportCharStatsDailyRangeSummary",
            "exportCharStatsDailyRangeSummaryTo",
        ):
            assert name in bridge, name
        for name in (
            "charStatsDailyRangeSummaryLoaded",
            "charStatsDailyRangeSummaryFailed",
            "charStatsDailyRangeSummaryExported",
            "charStatsDailyRangeSummaryExportFailed",
            "loadDailyRangeSummary",
            "exportDailyRangeSummary",
        ):
            assert name in adapter, name
        assert "char-stats-daily-range-summary.json" in bridge
