"""字符统计学习分析报告 QML 导出（Phase 8-part4，见 ADR-151）。

把 ADR-140 / ADR-150 明确留下的“报告导出仍只走 CLI”落为设置页
入口：同一报告卡内新增“导出报告 JSON”按钮，经 Bridge 系统保存
对话框（AcceptSave，缺省 char-stats-report.json）调 Adapter 的
exportReport 写盘，参数取面板的 top_n / min_count。

测试分三层，均不联网、不启动 UI：
- Adapter 行为：导出文件内容与同参数 build_report 口径一致、
  top_n / min_count 透传、参数非法与写盘失败发 exportFailed 且
  不产生文件、无服务发 exportFailed、导出不清空 / 不改变已展示
  报告的语义由专用 exportFailed 信号保证（不复用 reportFailed）；
- Bridge 静态契约：两路新信号与转发、对话框槽与直写路径槽、
  对话框样式（AcceptSave / .json 缺省后缀 / 报告过滤 / 缺省文件名）、
  相邻 requestLocalTextContents 的 @Slot(list) 未被抢占；
- QML 静态契约：导出按钮按面板参数调对话框槽、两路导出信号
  处理器存在、导出失败处理器不碰 reportLoaded（与生成失败处理器
  区分：生成失败才清展示区）。
"""

import json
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
BRIDGE = REPO_ROOT / "src/backend/presentation/bridge.py"
ADAPTER = REPO_ROOT / "src/backend/presentation/adapters/char_stats_adapter.py"


def _service(tmp_path: Path, name: str) -> CharStatsService:
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / name))
    return CharStatsService(repository=repo)


def _seed(service: CharStatsService) -> None:
    # 的：10 次 1 错；是：5 次 3 错；我：5 次 0 错；你：3 次 3 错。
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


def _capture(adapter: CharStatsAdapter) -> dict[str, list]:
    captured: dict[str, list] = {
        "exported": [],
        "export_failed": [],
        "loaded": [],
        "failed": [],
    }
    adapter.charStatsReportExported.connect(captured["exported"].append)
    adapter.charStatsReportExportFailed.connect(captured["export_failed"].append)
    adapter.charStatsReportLoaded.connect(captured["loaded"].append)
    adapter.charStatsReportFailed.connect(captured["failed"].append)
    return captured


class TestAdapterReportExport:
    def test_export_file_matches_build_report(self, tmp_path: Path):
        service = _service(tmp_path, "export.db")
        _seed(service)
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        out = tmp_path / "char-stats-report.json"
        adapter.exportReport(str(out))
        assert captured["export_failed"] == []
        assert captured["failed"] == []
        assert len(captured["exported"]) == 1
        exported = captured["exported"][0]
        assert exported["path"] == str(out)
        assert exported["top_n"] == 10
        assert exported["min_count"] == 5
        assert exported["distinct_chars"] == 4
        assert exported["total_keystrokes"] == 23
        data = json.loads(out.read_text(encoding="utf-8"))
        assert data == service.build_report()
        assert [e["ch"] for e in data["weakest_by_error_rate"]] == [
            "是",
            "的",
            "我",
        ]

    def test_export_params_pass_through(self, tmp_path: Path):
        service = _service(tmp_path, "params.db")
        _seed(service)
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        out = tmp_path / "truncated.json"
        adapter.exportReport(str(out), top_n=2, min_count=10)
        assert captured["export_failed"] == []
        data = json.loads(out.read_text(encoding="utf-8"))
        # 只有 10 次的“的”达标；榜单截断到 2 条，totals 仍是全库。
        assert [e["ch"] for e in data["weakest_by_error_rate"]] == ["的"]
        assert data["totals"]["distinct_chars"] == 4
        assert data["totals"]["total_keystrokes"] == 23
        assert captured["exported"][0]["top_n"] == 2
        assert captured["exported"][0]["min_count"] == 10

    def test_illegal_params_emit_export_failed_and_write_nothing(self, tmp_path: Path):
        service = _service(tmp_path, "illegal.db")
        _seed(service)
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        out = tmp_path / "illegal.json"
        adapter.exportReport(str(out), top_n=0)
        adapter.exportReport(str(out), min_count=0)
        assert len(captured["export_failed"]) == 2
        assert captured["exported"] == []
        # 导出失败不走生成失败信号：已展示的报告不会因此被清空。
        assert captured["failed"] == []
        assert not out.exists()

    def test_write_failure_emit_export_failed(self, tmp_path: Path):
        service = _service(tmp_path, "writefail.db")
        _seed(service)
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.exportReport(str(tmp_path / "no-such-dir" / "r.json"))
        assert len(captured["export_failed"]) == 1
        assert "无法写入报告文件" in captured["export_failed"][0]
        assert captured["exported"] == []
        assert captured["failed"] == []

    def test_no_service_emit_export_failed(self, tmp_path: Path):
        adapter = CharStatsAdapter(char_stats_service=None)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.exportReport(str(tmp_path / "noservice.json"))
        assert len(captured["export_failed"]) == 1
        assert captured["exported"] == []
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
            ("charStatsReportExported", "Signal(dict)"),
            ("charStatsReportExportFailed", "Signal(str)"),
        ):
            assert f"{name} = {sig}" in source, name
            assert f"self._char_stats_adapter.{name}.connect" in source, name
        assert "def exportCharStatsReport(self, top_n: int = 10" in source
        assert "def exportCharStatsReportTo(" in source
        assert "self._char_stats_adapter.exportReport(path, top_n, min_count)" in source
        # 对话框样式与快照导出一致：保存模式 / .json 缺省后缀 / 报告过滤。
        assert "AcceptSave" in source
        assert 'setDefaultSuffix("json")' in source
        assert 'setNameFilter("报告 JSON (*.json)")' in source
        assert 'selectFile("char-stats-report.json")' in source
        assert 'setWindowTitle("导出学习分析报告")' in source
        # 本轮插入不得抢占相邻槽的装饰器：requestLocalTextContents
        # 仍须带 @Slot(list)。
        assert "@Slot(list)\n    def requestLocalTextContents" in source

    def test_adapter_surface(self):
        source = _code(ADAPTER)
        assert "charStatsReportExported = Signal(dict)" in source
        assert "charStatsReportExportFailed = Signal(str)" in source
        assert "def exportReport(" in source


class TestQmlContract:
    def test_section_export_button_and_handlers(self):
        assert SECTION.exists()
        source = _code(SECTION)
        assert (
            "appBridge.exportCharStatsReport(reportTopNSpinBox.value, "
            "reportMinCountSpinBox.value)"
        ) in source
        assert "导出报告 JSON" in source
        assert "function onCharStatsReportExported(data)" in source
        assert "function onCharStatsReportExportFailed(message)" in source
        # 导出失败处理器只改状态行，不碰 reportLoaded；生成失败
        # 处理器仍是唯一清展示区的那一个。
        exported_block = source.split(
            "function onCharStatsReportExportFailed(message)"
        )[1].split("}")[0]
        assert "reportLoaded = false" not in exported_block
        assert "报告导出失败" in exported_block
        assert "报告已导出" in source

    def test_adr151_exists(self):
        matches = sorted((REPO_ROOT / "docs" / "decisions").glob("151-*.md"))
        assert len(matches) == 1
        text = matches[0].read_text(encoding="utf-8")
        assert "Phase 8-part4" in text
        assert "exportCharStatsReport" in text
        assert "exportReport" in text
