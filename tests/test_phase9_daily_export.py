"""按日趋势与按日单字榜单的 QML 导出（Phase 9-part4，见 ADR-156）。

把 ADR-154 / ADR-155 明确留下的“趋势与榜单导出仍只走 CLI”
落为设置页入口：趋势卡与榜单卡内各新增导出按钮，经 Bridge
系统保存对话框（AcceptSave，缺省 char-stats-daily-trend.json /
char-stats-daily-ranking.json）调 Adapter 的 exportDailyTrend /
exportDailyCharRanking 写盘，参数取面板值。

测试分三层，均不联网、不启动 UI：
- Adapter 行为：导出文件内容与同参数查看口径一致、参数透传、
  参数非法与写盘失败发专用 exportFailed 且不产生文件、无服务
  发 exportFailed、导出不改库、导出失败不走趋势 / 榜单的 Failed
  信号（已展示的趋势区与榜单区不会因此被清空）；
- Bridge 静态契约：四路新信号与转发、对话框槽与直写路径槽、
  对话框样式（AcceptSave / .json 缺省后缀 / 过滤 / 缺省文件名）、
  相邻 requestLocalTextContents 的 @Slot(list) 未被抢占；
- QML 静态契约：两个导出按钮按面板参数调对话框槽、四路导出
  信号处理器存在、导出失败处理器不碰 Loaded 标志（与生成失败
  处理器区分：生成失败才清展示区）。
"""

import json
import re
from datetime import date, timedelta
from pathlib import Path

from src.backend.domain.services.char_stats_service import CharStatsService
from src.backend.integration.sqlite_char_stats_repository import (
    SqliteCharStatsRepository,
)
from src.backend.models.entity.char_daily_stat import DailyCharStat
from src.backend.presentation.adapters.char_stats_adapter import CharStatsAdapter
from tests.sync_thread_pool import SyncThreadPool

REPO_ROOT = Path(__file__).resolve().parents[1]
SECTION = REPO_ROOT / "src/qml/settings/CharStatsSyncSection.qml"
PAGE = REPO_ROOT / "src/qml/pages/SettingsPage.qml"
QMLDIR = REPO_ROOT / "src/qml/settings/qmldir"
BRIDGE = REPO_ROOT / "src/backend/presentation/bridge.py"
ADAPTER = REPO_ROOT / "src/backend/presentation/adapters/char_stats_adapter.py"


def _service(tmp_path: Path, name: str) -> CharStatsService:
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / name))
    return CharStatsService(repository=repo)


def _seed(service: CharStatsService) -> None:
    # 全部落在今天：的 10 次 1 错（250ms）、是 5 次 3 错（400ms）、
    # 我 5 次 0 错（100ms）；错误各加 500ms 罚时，当日总耗时 7000ms。
    for _ in range(9):
        service.accumulate("的", 250.0, False)
    service.accumulate("的", 250.0, True)
    for _ in range(2):
        service.accumulate("是", 400.0, False)
    for _ in range(3):
        service.accumulate("是", 400.0, True)
    for _ in range(5):
        service.accumulate("我", 100.0, False)
    service.flush()


def _capture(adapter: CharStatsAdapter) -> dict[str, list]:
    captured: dict[str, list] = {
        "trend_exported": [],
        "trend_export_failed": [],
        "trend_loaded": [],
        "trend_failed": [],
        "ranking_exported": [],
        "ranking_export_failed": [],
        "ranking_loaded": [],
        "ranking_failed": [],
    }
    adapter.charStatsDailyTrendExported.connect(captured["trend_exported"].append)
    adapter.charStatsDailyTrendExportFailed.connect(
        captured["trend_export_failed"].append
    )
    adapter.charStatsDailyTrendLoaded.connect(captured["trend_loaded"].append)
    adapter.charStatsDailyTrendFailed.connect(captured["trend_failed"].append)
    adapter.charStatsDailyRankingExported.connect(captured["ranking_exported"].append)
    adapter.charStatsDailyRankingExportFailed.connect(
        captured["ranking_export_failed"].append
    )
    adapter.charStatsDailyRankingLoaded.connect(captured["ranking_loaded"].append)
    adapter.charStatsDailyRankingFailed.connect(captured["ranking_failed"].append)
    return captured


class TestAdapterTrendExport:
    def test_export_file_matches_daily_totals(self, tmp_path: Path):
        service = _service(tmp_path, "trend.db")
        _seed(service)
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        out = tmp_path / "char-stats-daily-trend.json"
        adapter.exportDailyTrend(str(out))
        assert captured["trend_export_failed"] == []
        assert captured["trend_failed"] == []
        assert len(captured["trend_exported"]) == 1
        exported = captured["trend_exported"][0]
        today = date.today()
        assert exported["path"] == str(out)
        assert exported["days"] == 30
        assert exported["start_day"] == (today - timedelta(days=29)).isoformat()
        assert exported["end_day"] == today.isoformat()
        assert exported["day_count"] == 1
        data = json.loads(out.read_text(encoding="utf-8"))
        assert data["days"] == service.daily_totals(
            exported["start_day"], exported["end_day"]
        )
        assert data["days"][0]["total_keystrokes"] == 20
        assert data["days"][0]["total_errors"] == 4
        assert data["days"][0]["error_rate"] == 20.0
        assert data["days"][0]["avg_ms"] == 350.0
        # 导出不改库：再算一次同一区间，结果不变。
        assert data["days"] == service.daily_totals(
            exported["start_day"], exported["end_day"]
        )

    def test_export_window_excludes_older_days(self, tmp_path: Path):
        service = _service(tmp_path, "window.db")
        _seed(service)
        old_day = (date.today() - timedelta(days=40)).isoformat()
        repo = service._repo  # type: ignore[attr-defined]
        repo.add_daily_batch(
            [
                DailyCharStat(
                    day=old_day,
                    char="古",
                    char_count=2,
                    error_char_count=0,
                    total_ms=200.0,
                    min_ms=100.0,
                    max_ms=100.0,
                )
            ]
        )
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        out = tmp_path / "window.json"
        adapter.exportDailyTrend(str(out), days=30)
        assert captured["trend_export_failed"] == []
        data = json.loads(out.read_text(encoding="utf-8"))
        assert [d["day"] for d in data["days"]] == [date.today().isoformat()]

    def test_illegal_days_emit_export_failed_and_write_nothing(self, tmp_path: Path):
        service = _service(tmp_path, "illegal.db")
        _seed(service)
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        out = tmp_path / "illegal.json"
        adapter.exportDailyTrend(str(out), days=0)
        adapter.exportDailyTrend(str(out), days=366)
        adapter.exportDailyTrend(str(out), days=True)
        assert len(captured["trend_export_failed"]) == 3
        assert captured["trend_exported"] == []
        assert captured["trend_failed"] == []
        assert not out.exists()

    def test_write_failure_and_no_service(self, tmp_path: Path):
        service = _service(tmp_path, "writefail.db")
        _seed(service)
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.exportDailyTrend(str(tmp_path / "no-such-dir" / "t.json"))
        assert len(captured["trend_export_failed"]) == 1
        assert "无法写入趋势文件" in captured["trend_export_failed"][0]
        assert captured["trend_exported"] == []
        assert captured["trend_failed"] == []

        adapter2 = CharStatsAdapter(char_stats_service=None)
        adapter2._thread_pool = SyncThreadPool()
        captured2 = _capture(adapter2)
        adapter2.exportDailyTrend(str(tmp_path / "noservice.json"))
        assert len(captured2["trend_export_failed"]) == 1
        assert captured2["trend_exported"] == []
        assert not (tmp_path / "noservice.json").exists()


class TestAdapterRankingExport:
    def test_export_file_matches_daily_char_ranking(self, tmp_path: Path):
        service = _service(tmp_path, "ranking.db")
        _seed(service)
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        out = tmp_path / "char-stats-daily-ranking.json"
        adapter.exportDailyCharRanking(str(out))
        assert captured["ranking_export_failed"] == []
        assert captured["ranking_failed"] == []
        assert len(captured["ranking_exported"]) == 1
        exported = captured["ranking_exported"][0]
        today = date.today().isoformat()
        assert exported["path"] == str(out)
        assert exported["day"] == today
        assert exported["top_n"] == 10
        assert exported["min_count"] == 5
        assert exported["distinct_chars"] == 3
        assert exported["total_keystrokes"] == 20
        data = json.loads(out.read_text(encoding="utf-8"))
        assert data == service.daily_char_ranking(today)
        assert [e["ch"] for e in data["weakest_by_error_rate"]] == [
            "是",
            "的",
            "我",
        ]
        # 导出不改库：再算一次同一日榜单，结果不变。
        assert data == service.daily_char_ranking(today)

    def test_export_params_and_explicit_day(self, tmp_path: Path):
        service = _service(tmp_path, "params.db")
        _seed(service)
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        out = tmp_path / "truncated.json"
        adapter.exportDailyCharRanking(
            str(out), day=date.today().isoformat(), top_n=2, min_count=10
        )
        assert captured["ranking_export_failed"] == []
        data = json.loads(out.read_text(encoding="utf-8"))
        # 只有 10 次的“的”达标；榜单截断到 2 条，totals 仍是当日全量。
        assert [e["ch"] for e in data["weakest_by_error_rate"]] == ["的"]
        assert data["totals"]["distinct_chars"] == 3
        assert data["totals"]["total_keystrokes"] == 20
        assert captured["ranking_exported"][0]["top_n"] == 2
        assert captured["ranking_exported"][0]["min_count"] == 10

    def test_empty_day_exports_empty_ranking(self, tmp_path: Path):
        service = _service(tmp_path, "empty.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        out = tmp_path / "empty.json"
        adapter.exportDailyCharRanking(str(out), day="2020-01-01")
        assert captured["ranking_export_failed"] == []
        assert captured["ranking_failed"] == []
        data = json.loads(out.read_text(encoding="utf-8"))
        assert data["day"] == "2020-01-01"
        assert data["totals"]["total_keystrokes"] == 0
        assert data["weakest_by_error_rate"] == []

    def test_illegal_params_write_failure_and_no_service(self, tmp_path: Path):
        service = _service(tmp_path, "illegal2.db")
        _seed(service)
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        out = tmp_path / "illegal.json"
        adapter.exportDailyCharRanking(str(out), day="2026-13-01")
        adapter.exportDailyCharRanking(str(out), top_n=0)
        adapter.exportDailyCharRanking(str(out), min_count=0)
        assert len(captured["ranking_export_failed"]) == 3
        assert captured["ranking_exported"] == []
        assert captured["ranking_failed"] == []
        assert not out.exists()

        adapter.exportDailyCharRanking(str(tmp_path / "no-such-dir" / "r.json"))
        assert len(captured["ranking_export_failed"]) == 4
        assert "无法写入榜单文件" in captured["ranking_export_failed"][3]

        adapter2 = CharStatsAdapter(char_stats_service=None)
        adapter2._thread_pool = SyncThreadPool()
        captured2 = _capture(adapter2)
        adapter2.exportDailyCharRanking(str(tmp_path / "noservice.json"))
        assert len(captured2["ranking_export_failed"]) == 1
        assert captured2["ranking_exported"] == []
        assert not (tmp_path / "noservice.json").exists()


def _code(path: Path) -> str:
    source = path.read_text(encoding="utf-8")
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


class TestBridgeContract:
    def test_bridge_signals_slots_and_forwarding(self):
        source = _code(BRIDGE)
        for name, sig in (
            ("charStatsDailyTrendExported", "Signal(dict)"),
            ("charStatsDailyTrendExportFailed", "Signal(str)"),
            ("charStatsDailyRankingExported", "Signal(dict)"),
            ("charStatsDailyRankingExportFailed", "Signal(str)"),
        ):
            assert f"{name} = {sig}" in source, name
            assert f"self._char_stats_adapter.{name}.connect" in source, name
        assert "def exportCharStatsDailyTrend(self, days: int = 30" in source
        assert "def exportCharStatsDailyTrendTo(" in source
        assert (
            "self._char_stats_adapter.exportDailyTrend(path, days, end_day)" in source
        )
        assert "def exportCharStatsDailyRanking(" in source
        assert "def exportCharStatsDailyRankingTo(" in source
        assert (
            "self._char_stats_adapter.exportDailyCharRanking(path, day, top_n, min_count)"
            in source
        )
        # 对话框样式与报告导出一致：保存模式 / .json 缺省后缀。
        assert "AcceptSave" in source
        assert 'setDefaultSuffix("json")' in source
        assert 'setNameFilter("趋势 JSON (*.json)")' in source
        assert 'setNameFilter("榜单 JSON (*.json)")' in source
        assert 'selectFile("char-stats-daily-trend.json")' in source
        assert 'selectFile("char-stats-daily-ranking.json")' in source
        assert 'setWindowTitle("导出按日趋势")' in source
        assert 'setWindowTitle("导出按日单字榜单")' in source
        # 本轮插入不得抢占相邻槽的装饰器：requestLocalTextContents
        # 仍须带 @Slot(list)。
        assert "@Slot(list)\n    def requestLocalTextContents" in source

    def test_adapter_surface(self):
        source = _code(ADAPTER)
        assert "charStatsDailyTrendExported = Signal(dict)" in source
        assert "charStatsDailyTrendExportFailed = Signal(str)" in source
        assert "charStatsDailyRankingExported = Signal(dict)" in source
        assert "charStatsDailyRankingExportFailed = Signal(str)" in source
        assert "def exportDailyTrend(" in source
        assert "def exportDailyCharRanking(" in source


class TestQmlContract:
    def test_section_export_buttons_and_handlers(self):
        assert SECTION.exists()
        source = _code(SECTION)
        assert (
            "appBridge.exportCharStatsDailyTrend(dailyTrendDaysSpinBox.value)" in source
        )
        assert (
            'appBridge.exportCharStatsDailyRanking("", '
            "dailyRankingTopNSpinBox.value, dailyRankingMinCountSpinBox.value)"
            in source
        )
        assert "导出按日趋势 JSON" in source
        assert "导出今日单字榜单 JSON" in source
        assert "function onCharStatsDailyTrendExported(data)" in source
        assert "function onCharStatsDailyTrendExportFailed(message)" in source
        assert "function onCharStatsDailyRankingExported(data)" in source
        assert "function onCharStatsDailyRankingExportFailed(message)" in source
        # 导出失败处理器只改状态行，不碰 Loaded 标志；生成失败
        # 处理器仍是唯一清展示区的那一个。
        for handler in (
            "function onCharStatsDailyTrendExportFailed(message)",
            "function onCharStatsDailyRankingExportFailed(message)",
        ):
            block = source.split(handler)[1].split("}")[0]
            assert "Loaded = false" not in block
        assert "按日趋势导出失败" in source
        assert "今日单字榜单导出失败" in source
        assert "按日趋势已导出" in source
        assert "今日单字榜单已导出" in source

    def test_settings_page_and_qmldir_unchanged(self):
        # 本轮只在同一区块内加按钮与处理器：SettingsPage 与 qmldir
        # 仍不引用新增的导出槽名（沿用 Phase 9-part2 / part3 的做法）。
        page = PAGE.read_text(encoding="utf-8")
        qmldir = QMLDIR.read_text(encoding="utf-8")
        assert "exportCharStatsDailyTrend" not in page
        assert "exportCharStatsDailyRanking" not in page
        assert "CharStatsSyncSection" in qmldir

    def test_adr156_exists(self):
        matches = sorted((REPO_ROOT / "docs" / "decisions").glob("156-*.md"))
        assert len(matches) == 1
        text = matches[0].read_text(encoding="utf-8")
        assert "Phase 9-part4" in text
        assert "exportDailyTrend" in text
        assert "exportDailyCharRanking" in text
