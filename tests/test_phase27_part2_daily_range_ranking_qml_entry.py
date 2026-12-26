"""按日明细区间单字榜单设置页入口（Phase 27-part2，见 ADR-199）。

把 CLI daily-range-ranking（ADR-198）接到设置页：Adapter 新增
loadDailyRangeRanking / exportDailyRangeRanking 与 loaded / failed /
exported / exportFailed 四路信号，Bridge 转发信号并提供
loadCharStatsDailyRangeRanking 槽与导出对话框 / 直写槽，
CharStatsSyncSection.qml 在区间汇总卡后新增“区间单字榜单”卡片
（起止日期框 + 榜单字数 / 最低次数 SpinBox + 查看 / 导出按钮 +
Phase 10 柱状图三张与文本明细展示区）。Service 层方法本身已由
part1 覆盖，本轮只测新增的 Adapter / Bridge / QML 接线与榜单语义
在 QML 入口上的复现：同一字跨日加法聚合、三榜排序、区间外行
不计入、会话内未落库当日行经 flush 计入、非法参数零写盘、
无日仓退化为空榜（仍发 loaded / 仍导出成功，不是失败）、导出时
重新聚合、导出失败不复用查看侧信号、只读不记账不记回执。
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
SERVICE = REPO_ROOT / "src/backend/domain/services/char_stats_service.py"
ADR = REPO_ROOT / "docs" / "decisions" / "199-phase27-daily-range-ranking-qml-entry.md"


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


def _rows(service: CharStatsService, start: str, end: str) -> list[tuple]:
    assert service._daily_repo is not None
    return [
        (s.day, s.char, s.char_count)
        for s in service._daily_repo.get_daily_range(start, end)
    ]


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


_SEED = [
    _row("2026-10-01", "的", count=10, errors=1, total_ms=2500.0),
    _row("2026-10-01", "我", count=20, errors=2, total_ms=4000.0),
    _row("2026-10-03", "的", count=5, errors=0, total_ms=1000.0),
    _row("2026-10-05", "你", count=99, errors=9, total_ms=9000.0),
]


class TestAdapterRanking:
    def test_no_service_fails(self, tmp_path: Path) -> None:
        adapter = CharStatsAdapter(char_stats_service=None)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.loadDailyRangeRanking("2026-10-01", "2026-10-03")
        adapter.exportDailyRangeRanking(
            "2026-10-01", "2026-10-03", str(tmp_path / "x.json")
        )
        assert captured["loaded"] == []
        assert captured["exported"] == []
        assert len(captured["failed"]) == 1
        assert "不可用" in captured["failed"][0]
        assert len(captured["export_failed"]) == 1
        assert "不可用" in captured["export_failed"][0]
        assert not (tmp_path / "x.json").exists()

    def test_cross_day_aggregation_and_outside_rows_ignored(
        self, tmp_path: Path
    ) -> None:
        _seed_repo(tmp_path, "a.db", _SEED)
        service = _service(tmp_path, "a.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.loadDailyRangeRanking("2026-10-01", "2026-10-03")
        assert captured["failed"] == []
        assert len(captured["loaded"]) == 1
        ranking = captured["loaded"][0]
        assert ranking["start_day"] == "2026-10-01"
        assert ranking["end_day"] == "2026-10-03"
        assert ranking["days_in_range"] == 3
        assert ranking["days_with_records"] == 2
        assert ranking["days_without_records"] == 1
        totals = ranking["totals"]
        assert totals["distinct_chars"] == 2  # “的”跨日只计一次
        assert totals["total_keystrokes"] == 35
        assert totals["total_errors"] == 3
        assert totals["error_rate"] == 8.6
        assert totals["avg_ms"] == 214.3
        # “的”跨日聚合：15 次 / 1 错 / 3500ms，错误率 6.7%，均耗 233.3ms；
        # “我”：20 次 / 2 错，错误率 10.0%，均耗 200.0ms。
        assert [e["ch"] for e in ranking["weakest_by_error_rate"]] == [
            "我",
            "的",
        ]
        assert [e["ch"] for e in ranking["slowest_by_avg_ms"]] == [
            "的",
            "我",
        ]
        assert [e["ch"] for e in ranking["most_practiced"]] == ["我", "的"]
        assert ranking["weakest_by_error_rate"][1]["errorRate"] == 6.7
        assert ranking["weakest_by_error_rate"][1]["avgMs"] == 233.3
        # 条目不含单日极值字段。
        assert "day" not in ranking["weakest_by_error_rate"][0]
        assert "min_ms" not in ranking["weakest_by_error_rate"][0]
        assert "max_ms" not in ranking["weakest_by_error_rate"][0]
        assert ranking["error_rate_buckets"] == {
            "zero": 0,
            "low": 0,
            "medium": 2,
            "high": 0,
        }
        # 只读：库未被改动。
        assert sorted(_rows(service, "2026-10-01", "2026-10-05")) == sorted(
            [
                ("2026-10-01", "的", 10),
                ("2026-10-01", "我", 20),
                ("2026-10-03", "的", 5),
                ("2026-10-05", "你", 99),
            ]
        )

    def test_min_count_filters_and_top_n_caps(self, tmp_path: Path) -> None:
        _seed_repo(tmp_path, "a.db", _SEED)
        service = _service(tmp_path, "a.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.loadDailyRangeRanking("2026-10-01", "2026-10-03", top_n=1, min_count=16)
        ranking = captured["loaded"][0]
        # min_count=16 只剩“我”（20 次），“的”（15 次）被滤掉；
        # top_n=1 每榜只留首位。
        assert [e["ch"] for e in ranking["weakest_by_error_rate"]] == ["我"]
        assert [e["ch"] for e in ranking["most_practiced"]] == ["我"]
        # totals 不受 min_count 影响，仍反映区间全量。
        assert ranking["totals"]["total_keystrokes"] == 35

    def test_pending_session_rows_flushed_first(self, tmp_path: Path) -> None:
        from datetime import datetime

        today = datetime.now().strftime("%Y-%m-%d")
        repo = SqliteCharStatsRepository(db_path=str(tmp_path / "s.db"))
        service = CharStatsService(repository=repo)
        service.accumulate("的", 200.0, False)
        assert service._daily_pending, "accumulate 应产生待落库日行"
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.loadDailyRangeRanking(today, today)
        assert captured["failed"] == []
        assert captured["loaded"][0]["totals"]["total_keystrokes"] == 1
        assert captured["loaded"][0]["days_with_records"] == 1

    def test_invalid_params_fail_without_writing(self, tmp_path: Path) -> None:
        _seed_repo(tmp_path, "a.db", [_row("2026-10-01", "的")])
        service = _service(tmp_path, "a.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.loadDailyRangeRanking("2026-10-02", "2026-10-01")
        adapter.loadDailyRangeRanking("2026-13-01", "2026-10-02")
        adapter.loadDailyRangeRanking("2026-10-01", "2026-10-03", top_n=0)
        adapter.loadDailyRangeRanking("2026-10-01", "2026-10-03", min_count=True)
        adapter.exportDailyRangeRanking(
            "2026-10-02", "2026-10-01", str(tmp_path / "bad.json")
        )
        assert captured["loaded"] == []
        assert captured["exported"] == []
        assert len(captured["failed"]) == 4
        assert len(captured["export_failed"]) == 1
        assert not (tmp_path / "bad.json").exists()
        assert _rows(service, "2026-10-01", "2026-10-01") == [("2026-10-01", "的", 10)]

    def test_no_daily_repo_degrades_to_empty_ranking(self) -> None:
        service = CharStatsService(repository=NoopCharStatsRepository())
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.loadDailyRangeRanking("2026-10-01", "2026-10-03")
        # 无日仓不是失败：仍发 loaded 空榜，QML 展示空榜。
        assert captured["failed"] == []
        assert len(captured["loaded"]) == 1
        ranking = captured["loaded"][0]
        assert ranking["totals"]["total_keystrokes"] == 0
        assert ranking["weakest_by_error_rate"] == []
        assert ranking["slowest_by_avg_ms"] == []
        assert ranking["most_practiced"] == []
        assert ranking["days_in_range"] == 3
        assert ranking["days_without_records"] == 3


class TestAdapterExport:
    def test_export_reaggregates_and_matches_cli_shape(self, tmp_path: Path) -> None:
        _seed_repo(tmp_path, "a.db", _SEED)
        service = _service(tmp_path, "a.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        out = tmp_path / "range-ranking.json"
        adapter.exportDailyRangeRanking("2026-10-01", "2026-10-03", str(out))
        assert captured["export_failed"] == []
        assert len(captured["exported"]) == 1
        exported = captured["exported"][0]
        assert exported["path"] == str(out)
        assert exported["start_day"] == "2026-10-01"
        assert exported["end_day"] == "2026-10-03"
        assert exported["top_n"] == 10
        assert exported["min_count"] == 5
        payload = json.loads(out.read_text(encoding="utf-8"))
        assert payload["totals"]["total_keystrokes"] == 35
        assert [e["ch"] for e in payload["weakest_by_error_rate"]] == [
            "我",
            "的",
        ]
        # 导出只读：库未被改动，不记账不记回执（行数不变即证不写库）。
        assert sorted(_rows(service, "2026-10-01", "2026-10-05")) == sorted(
            [
                ("2026-10-01", "的", 10),
                ("2026-10-01", "我", 20),
                ("2026-10-03", "的", 5),
                ("2026-10-05", "你", 99),
            ]
        )

    def test_export_empty_ranking_succeeds(self, tmp_path: Path) -> None:
        service = CharStatsService(repository=NoopCharStatsRepository())
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        out = tmp_path / "empty.json"
        adapter.exportDailyRangeRanking("2026-10-01", "2026-10-03", str(out))
        assert captured["export_failed"] == []
        assert len(captured["exported"]) == 1
        payload = json.loads(out.read_text(encoding="utf-8"))
        assert payload["weakest_by_error_rate"] == []
        assert payload["totals"]["total_keystrokes"] == 0

    def test_export_write_failure_fails_without_exported(self, tmp_path: Path) -> None:
        _seed_repo(tmp_path, "a.db", _SEED)
        service = _service(tmp_path, "a.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.exportDailyRangeRanking(
            "2026-10-01", "2026-10-03", str(tmp_path / "nope" / "x.json")
        )
        assert captured["exported"] == []
        assert len(captured["export_failed"]) == 1
        # 导出失败走专用信号，不复用查看侧 Failed：查看侧保持干净。
        assert captured["failed"] == []
        assert captured["loaded"] == []


class TestStaticWiring:
    def test_qml_card_and_handlers(self) -> None:
        text = SECTION.read_text(encoding="utf-8")
        assert "区间单字榜单" in text
        assert "查看区间单字榜单" in text
        assert "导出区间单字榜单" in text
        assert "loadCharStatsDailyRangeRanking(" in text
        assert "exportCharStatsDailyRangeRanking(" in text
        assert "dailyRangeRankingStartDayTextField" in text
        assert "dailyRangeRankingEndDayTextField" in text
        assert "dailyRangeRankingTopNSpinBox" in text
        assert "dailyRangeRankingMinCountSpinBox" in text
        assert "onCharStatsDailyRangeRankingLoaded" in text
        assert "onCharStatsDailyRangeRankingFailed" in text
        assert "onCharStatsDailyRangeRankingExported" in text
        assert "onCharStatsDailyRangeRankingExportFailed" in text
        # 展示区复用 Phase 10 柱状图，三榜各一图，分图不合图。
        assert text.count("DailyRankingBarChart") >= 3
        assert 'metricField: "errorRate"' in text
        assert 'metricField: "avgMs"' in text
        assert 'metricField: "charCount"' in text
        # 榜单卡必须同时说清三点：只读不写库、与 CLI 同口径、
        # 会话内当日行经 flush 计入（不是预览值）。
        assert "只读聚合" in text
        assert "daily-range-ranking" in text
        assert "flush" in text

    def test_bridge_and_adapter_wiring(self) -> None:
        bridge = BRIDGE.read_text(encoding="utf-8")
        adapter = ADAPTER.read_text(encoding="utf-8")
        service = SERVICE.read_text(encoding="utf-8")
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
        assert "daily_range_ranking" in service

    def test_adr_exists(self) -> None:
        assert ADR.exists()
        assert "Phase 27-part2" in ADR.read_text(encoding="utf-8")
