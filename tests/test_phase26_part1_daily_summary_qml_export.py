"""按日明细区间汇总设置页导出（Phase 26-part1，见 ADR-196）。

把 CLI daily-summary --out（ADR-193）接到设置页：Adapter 新增
exportDailyRangeSummary 与 exported / exportFailed 两路信号，
Bridge 转发信号并提供 exportCharStatsDailyRangeSummary 对话框槽
与 exportCharStatsDailyRangeSummaryTo 直写槽，
CharStatsSyncSection.qml 在区间汇总卡内新增“导出区间汇总”按钮。
Service / 纯领域 / CLI 一行未动，本轮只测新增的 Adapter /
Bridge / QML 接线与导出语义：与查看同口径、导出时重新聚合
（会话内未落库当日行经 flush 计入，不是上次查看的缓存）、
非法区间零写盘、无日仓退化为零汇总仍导出成功、导出失败不
清空已展示的汇总（专用信号隔离）、只读不记账不记回执。
不联网、不启动 UI。
"""

import json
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
SECTION = REPO_ROOT / "src/qml/settings/CharStatsSyncSection.qml"
BRIDGE = REPO_ROOT / "src/backend/presentation/bridge.py"
ADAPTER = REPO_ROOT / "src/backend/presentation/adapters/char_stats_adapter.py"
ADR = REPO_ROOT / "docs" / "decisions" / "196-phase26-daily-summary-qml-export.md"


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


def _capture(adapter: CharStatsAdapter) -> dict[str, list]:
    captured: dict[str, list] = {"exported": [], "failed": []}
    adapter.charStatsDailyRangeSummaryExported.connect(captured["exported"].append)
    adapter.charStatsDailyRangeSummaryExportFailed.connect(captured["failed"].append)
    return captured


class TestAdapterSummaryExport:
    def test_no_service_fails_without_writing(self, tmp_path: Path) -> None:
        out = tmp_path / "summary.json"
        adapter = CharStatsAdapter(char_stats_service=None)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.exportDailyRangeSummary("2026-10-01", "2026-10-03", str(out))
        assert captured["exported"] == []
        assert len(captured["failed"]) == 1
        assert "不可用" in captured["failed"][0]
        assert not out.exists()

    def test_export_matches_view_and_cli_out(self, tmp_path: Path) -> None:
        _seed_repo(
            tmp_path,
            "a.db",
            [
                _row("2026-10-01", "的", count=10, errors=1, total_ms=2500.0),
                _row("2026-10-01", "我", count=20, errors=2, total_ms=4000.0),
                _row("2026-10-03", "的", count=5, errors=0, total_ms=1000.0),
                _row("2026-10-05", "你", count=99, errors=9, total_ms=9000.0),
            ],
        )
        service = _service(tmp_path, "a.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        out = tmp_path / "summary.json"
        adapter.exportDailyRangeSummary("2026-10-01", "2026-10-03", str(out))
        assert captured["failed"] == []
        assert len(captured["exported"]) == 1
        assert captured["exported"][0]["path"] == str(out)
        assert captured["exported"][0]["start_day"] == "2026-10-01"
        assert captured["exported"][0]["end_day"] == "2026-10-03"
        # 文件内容即 Service 汇总，与查看 / CLI daily-summary 同口径：
        # 区间外行不计、同一字跨日只计一次、覆盖天数含无记录天。
        summary = json.loads(out.read_text(encoding="utf-8"))
        assert summary["days_in_range"] == 3
        assert summary["days_with_records"] == 2
        assert summary["days_without_records"] == 1
        assert summary["distinct_chars"] == 2
        assert summary["total_keystrokes"] == 35
        assert summary["total_errors"] == 3
        assert summary["error_rate"] == 8.6
        assert summary["avg_ms"] == 214.3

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
        # 先查看一次旧值（此时 flush 已把当日行落库），再累积一行、
        # 不重新查看直接导出：导出必须重新聚合，含第二行。
        adapter.loadDailyRangeSummary(today, today)
        service.accumulate("我", 300.0, True)
        adapter.exportDailyRangeSummary(today, today, str(out))
        assert captured["failed"] == []
        summary = json.loads(out.read_text(encoding="utf-8"))
        assert summary["total_keystrokes"] == 2
        assert summary["total_errors"] == 1

    def test_invalid_interval_fails_without_writing(self, tmp_path: Path) -> None:
        _seed_repo(tmp_path, "a.db", [_row("2026-10-01", "的")])
        service = _service(tmp_path, "a.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        out = tmp_path / "summary.json"
        adapter.exportDailyRangeSummary("2026-10-02", "2026-10-01", str(out))
        adapter.exportDailyRangeSummary("2026-13-01", "2026-10-02", str(out))
        assert captured["exported"] == []
        assert len(captured["failed"]) == 2
        assert not out.exists()

    def test_write_failure_fails_without_exported(self, tmp_path: Path) -> None:
        _seed_repo(tmp_path, "a.db", [_row("2026-10-01", "的")])
        service = _service(tmp_path, "a.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        # 以目录作输出路径，写盘必失败。
        adapter.exportDailyRangeSummary("2026-10-01", "2026-10-01", str(tmp_path))
        assert captured["exported"] == []
        assert len(captured["failed"]) == 1

    def test_no_daily_repo_degrades_to_zero_export(self, tmp_path: Path) -> None:
        service = CharStatsService(repository=NoopCharStatsRepository())
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        out = tmp_path / "summary.json"
        adapter.exportDailyRangeSummary("2026-10-01", "2026-10-03", str(out))
        # 无日仓不是失败：仍导出零汇总，QML 展示零值。
        assert captured["failed"] == []
        assert len(captured["exported"]) == 1
        summary = json.loads(out.read_text(encoding="utf-8"))
        assert summary["total_keystrokes"] == 0
        assert summary["days_in_range"] == 3
        assert summary["days_without_records"] == 3

    def test_export_is_read_only(self, tmp_path: Path) -> None:
        _seed_repo(
            tmp_path,
            "a.db",
            [_row("2026-10-01", "的", count=10), _row("2026-10-02", "我")],
        )
        service = _service(tmp_path, "a.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        out = tmp_path / "summary.json"
        adapter.exportDailyRangeSummary("2026-10-01", "2026-10-02", str(out))
        adapter.exportDailyRangeSummary("2026-10-01", "2026-10-02", str(out))
        first = json.loads(out.read_text(encoding="utf-8"))
        assert first["total_keystrokes"] == 20
        assert service._daily_repo is not None
        rows = service._daily_repo.get_daily_range("2026-10-01", "2026-10-02")
        assert sorted((r.day, r.char, r.char_count) for r in rows) == sorted(
            [("2026-10-01", "的", 10), ("2026-10-02", "我", 10)]
        )


class TestStaticWiring:
    def test_qml_button_and_handlers(self) -> None:
        text = SECTION.read_text(encoding="utf-8")
        assert "导出区间汇总" in text
        assert "exportCharStatsDailyRangeSummary(" in text
        assert "onCharStatsDailyRangeSummaryExported" in text
        assert "onCharStatsDailyRangeSummaryExportFailed" in text
        # 导出成功 / 失败只改状态行：导出处理器不得清空已展示汇总。
        exported = text.split("onCharStatsDailyRangeSummaryExported")[1]
        exported = exported.split("function onCharStatsDailyRangeSummaryExportFailed")[
            0
        ]
        assert "dailyRangeSummaryLoaded = false" not in exported
        assert 'dailyRangeSummaryText = ""' not in exported
        failed = text.split("onCharStatsDailyRangeSummaryExportFailed")[1]
        failed = failed.split("}")[0]
        assert "dailyRangeSummaryLoaded = false" not in failed

    def test_bridge_and_adapter_wiring(self) -> None:
        bridge = BRIDGE.read_text(encoding="utf-8")
        adapter = ADAPTER.read_text(encoding="utf-8")
        for name in (
            "charStatsDailyRangeSummaryExported",
            "charStatsDailyRangeSummaryExportFailed",
            "exportCharStatsDailyRangeSummary",
            "exportCharStatsDailyRangeSummaryTo",
        ):
            assert name in bridge, name
        for name in (
            "charStatsDailyRangeSummaryExported",
            "charStatsDailyRangeSummaryExportFailed",
            "exportDailyRangeSummary",
        ):
            assert name in adapter, name
        # 缺省文件名与账本 / 回执导出同款 AcceptSave 样式。
        assert "char-stats-daily-range-summary.json" in bridge

    def test_adr_exists(self) -> None:
        assert ADR.exists()
        assert "Phase 26-part1" in ADR.read_text(encoding="utf-8")
