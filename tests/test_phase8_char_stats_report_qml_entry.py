"""字符统计学习分析报告 QML 入口（Phase 8-part2，见 ADR-140）。

把 Phase 8-part1（ADR-139）的本地学习报告接到设置页：
CharStatsAdapter 新增 buildReport 与两路信号
（charStatsReportLoaded / charStatsReportFailed），Bridge 转发信号
并提供三重载槽 buildCharStatsReport，CharStatsSyncSection.qml 新增
“学习分析报告”卡片与展示区；SettingsPage 与 qmldir 零改动（沿用
Phase 7-part3 在同一区块内加卡片的做法）。

测试分三层，均不联网、不启动 UI：
- Adapter 行为：用真实 SQLite 库跑通报告口径（与 CLI report 同款
  build_report）、榜单排序与分桶、未达标字不进榜、重复生成一致
  且库未改动、无服务与非法参数发 failed 且无 loaded；
- Bridge / Adapter / QML 静态契约：信号、槽、接线、卡片按钮与
  信号处理函数的名字与调用关系（与 Phase 7-part1 的 QML 入口测试
  同款做法，真实加载由 tests/ui_probe 冒烟覆盖）；
- ADR-140 存在且立项正确（QML 只展示、不导出文件，导出仍走 CLI）。
"""

import re
from pathlib import Path

from src.backend.domain.services.char_stats_service import CharStatsService
from src.backend.integration.sqlite_char_stats_repository import (
    SqliteCharStatsRepository,
)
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
    # 的：10 次 1 错（10%，平均 250ms）；是：5 次 3 错（60%，400ms）；
    # 我：5 次 0 错（0%，100ms）；你：3 次 3 错（100%，未达标不进榜）。
    for _ in range(9):
        service.accumulate("的", 250.0, False)
    service.accumulate("的", 250.0, True)
    for _ in range(2):
        service.accumulate("是", 400.0, False)
    for _ in range(3):
        service.accumulate("是", 400.0, True)
    for _ in range(5):
        service.accumulate("我", 100.0, False)
    for _ in range(3):
        service.accumulate("你", 300.0, True)
    service.flush()


def _rows(service: CharStatsService) -> dict:
    service.flush()
    repo = service._repo  # type: ignore[attr-defined]
    return {stat.char: stat for stat in repo.get_all()}


def _capture(adapter: CharStatsAdapter) -> dict[str, list]:
    captured: dict[str, list] = {"loaded": [], "failed": []}
    adapter.charStatsReportLoaded.connect(captured["loaded"].append)
    adapter.charStatsReportFailed.connect(captured["failed"].append)
    return captured


class TestAdapterBuildReport:
    def test_report_matches_cli_semantics(self, tmp_path: Path):
        service = _service(tmp_path, "a.db")
        _seed(service)
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)

        adapter.buildReport()
        assert captured["failed"] == []
        assert len(captured["loaded"]) == 1
        report = captured["loaded"][0]
        totals = report["totals"]
        assert totals["distinct_chars"] == 4
        assert totals["total_keystrokes"] == 23
        assert totals["total_errors"] == 7
        # 最弱榜：是 60% 在前，的 10% 次之，我 0% 末尾；你未达标不进榜。
        assert [entry["ch"] for entry in report["weakest_by_error_rate"]] == [
            "是",
            "的",
            "我",
        ]
        # 最慢榜：是 400ms > 的 250ms > 我 100ms。
        assert [entry["ch"] for entry in report["slowest_by_avg_ms"]] == [
            "是",
            "的",
            "我",
        ]
        # 最多练榜：的 10 次 > 是 / 我各 5 次（并列按码点：我是 25105 < 是 26159）。
        assert [entry["ch"] for entry in report["most_practiced"]] == [
            "的",
            "我",
            "是",
        ]
        # 分桶：零错 1（我）、低 0、中 1（的 10%）、高 1（是 60%）。
        assert report["error_rate_buckets"] == {
            "zero": 1,
            "low": 0,
            "medium": 1,
            "high": 1,
        }

    def test_repeated_build_is_stable_and_read_only(self, tmp_path: Path):
        service = _service(tmp_path, "a.db")
        _seed(service)
        before = {
            ch: (stat.char_count, stat.error_char_count)
            for ch, stat in _rows(service).items()
        }
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)

        adapter.buildReport()
        adapter.buildReport()
        assert len(captured["loaded"]) == 2
        assert captured["loaded"][0] == captured["loaded"][1]
        after = {
            ch: (stat.char_count, stat.error_char_count)
            for ch, stat in _rows(service).items()
        }
        assert after == before

    def test_no_service_emits_failed(self, tmp_path: Path):
        adapter = CharStatsAdapter(char_stats_service=None)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.buildReport()
        assert len(captured["failed"]) == 1
        assert captured["loaded"] == []

    def test_illegal_params_emit_failed(self, tmp_path: Path):
        service = _service(tmp_path, "a.db")
        _seed(service)
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.buildReport(top_n=0)
        adapter.buildReport(min_count=0)
        assert len(captured["failed"]) == 2
        assert captured["loaded"] == []
        # 非法参数不改库。
        assert _rows(service)["的"].char_count == 10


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
            ("charStatsReportLoaded", "Signal(dict)"),
            ("charStatsReportFailed", "Signal(str)"),
        ):
            assert f"{name} = {sig}" in source, name
            assert f"self._char_stats_adapter.{name}.connect" in source, name
        assert "def buildCharStatsReport(self, top_n: int = 10" in source
        assert "self._char_stats_adapter.buildReport(top_n, min_count)" in source
        # 本轮插入不得抢占相邻槽的装饰器：queueTextSession
        # 仍须带 @Slot(list)。
        assert "@Slot(\"QVariantMap\")\n    def queueTextSession" in source  # ADR-640

    def test_adapter_surface(self):
        source = _code(ADAPTER)
        assert "charStatsReportLoaded = Signal(dict)" in source
        assert "charStatsReportFailed = Signal(str)" in source
        assert "def buildReport(self, top_n: int = 10" in source


class TestQmlContract:
    def test_section_report_card_and_handlers(self):
        assert SECTION.exists()
        source = _code(SECTION)
        # Phase 8-part3（ADR-150）：按钮改走参数面板，不再用无参调用。
        assert (
            "appBridge.buildCharStatsReport(reportTopNSpinBox.value, reportMinCountSpinBox.value)"
            in source
        )
        assert "function onCharStatsReportLoaded(data)" in source
        assert "function onCharStatsReportFailed(message)" in source
        assert "function _formatReportEntries(entries, mode)" in source
        assert "reportStatusText" in source
        assert "reportTotalsText" in source
        assert "reportWeakestText" in source
        assert "reportSlowestText" in source
        assert "reportMostText" in source
        assert "reportBucketsText" in source
        assert "visible: reportLoaded" in source
        # 展示区在卡片外（SettingCard 内容槽为横向右区，放不下多行榜单）。
        assert "学习分析报告" in source

    def test_page_and_qmldir_unchanged(self):
        page = _code(PAGE)
        assert "CharStatsSyncSection {" in page
        # 同一区块内加卡片：不新增区块文件，qmldir 不新增注册行。
        assert "CharStatsReportSection" not in QMLDIR.read_text(encoding="utf-8")

    def test_adr140_exists_and_scopes_export_out(self):
        matches = sorted((REPO_ROOT / "docs" / "decisions").glob("140-*.md"))
        assert len(matches) == 1
        text = matches[0].read_text(encoding="utf-8")
        assert "Phase 8-part2" in text
        assert "CharStatsSyncSection" in text
        assert "buildCharStatsReport" in text
        assert "CLI" in text
