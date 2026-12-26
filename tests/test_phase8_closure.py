"""Phase 8 完成宣告收口门禁（见 ADR-152）。

审计 Phase 8 的既定范围是否全部落地：part1 本地学习分析报告
（领域 + Service + CLI）、part2 报告 QML 入口（设置页展示）、
part3 报告参数面板、part4 报告 QML 导出，并用真实 SQLite 库、
经 CharStatsAdapter 信号跑通“查看 → 导出”整条界面链路。
不联网、不启动 UI；QML 与 Bridge 的静态契约用文件文本断言（与
part2 / part3 / part4 测试同款做法，真实加载由 tests/ui_probe
冒烟覆盖）。

编号说明：Phase 8 的 ADR 不是连续的——139（part1）、140（part2）
之后，141–149 是同一天并行落地的 fork 重实现 ADR（事件日志上限、
分片源历史恢复、峰值守卫、单调时钟、和弦模式、布局与快照、
错一罚五、自定义成绩文本、字提示方案导入），Phase 8 的 part3 /
part4 随后编号为 150 / 151，本收口为 152。收口断言的是 Phase 8
四轮各自的 ADR 存在，而非编号连续。
"""

import json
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
DOMAIN = REPO_ROOT / "src/backend/domain/services/char_stats_report.py"
CLI = REPO_ROOT / "scripts/char_stats_sync.py"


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


def _rows(service: CharStatsService) -> dict:
    service.flush()
    repo = service._repo  # type: ignore[attr-defined]
    return {stat.char: stat.to_dict() for stat in repo.get_all()}


def _read_adr(number: int) -> str:
    matches = sorted((REPO_ROOT / "docs" / "decisions").glob(f"{number}-*.md"))
    assert len(matches) == 1, f"ADR-{number} 必须恰有一篇"
    return matches[0].read_text(encoding="utf-8")


def _capture(adapter: CharStatsAdapter) -> dict[str, list]:
    captured: dict[str, list] = {
        "loaded": [],
        "failed": [],
        "exported": [],
        "export_failed": [],
    }
    adapter.charStatsReportLoaded.connect(captured["loaded"].append)
    adapter.charStatsReportFailed.connect(captured["failed"].append)
    adapter.charStatsReportExported.connect(captured["exported"].append)
    adapter.charStatsReportExportFailed.connect(captured["export_failed"].append)
    return captured


class TestAdrContinuity:
    def test_phase8_adrs_exist(self):
        assert "本地学习分析报告" in _read_adr(139)
        assert "QML 入口" in _read_adr(140)
        assert "参数面板" in _read_adr(150)
        assert "QML 导出" in _read_adr(151)
        closure = _read_adr(152)
        assert "Phase 8 完成宣告" in closure

    def test_phase8_adrs_do_not_claim_trends_or_remote(self):
        # 收口不把未立项项说成已落地：趋势与远端传输仍属后续候选。
        for number in (139, 140, 150, 151, 152):
            text = _read_adr(number)
            assert "按日" in text or "趋势" in text
        assert "未立项" in _read_adr(152)


class TestReportChain:
    def test_view_then_export_round_trip(self, tmp_path: Path):
        service = _service(tmp_path, "closure.db")
        _seed(service)
        before = _rows(service)
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.buildReport()
        assert captured["failed"] == []
        assert len(captured["loaded"]) == 1
        report = captured["loaded"][0]
        assert report == service.build_report()
        assert report["totals"]["distinct_chars"] == 4
        assert report["totals"]["total_keystrokes"] == 23
        # 查看与导出同一口径：导出文件等于同参数 build_report。
        out = tmp_path / "char-stats-report.json"
        adapter.exportReport(str(out))
        assert captured["export_failed"] == []
        assert captured["failed"] == []
        assert len(captured["exported"]) == 1
        assert captured["exported"][0]["path"] == str(out)
        raw = out.read_text(encoding="utf-8")
        assert raw.endswith("\n")
        assert json.loads(raw) == report
        # 写盘口径取服务层原序：信号透传的 dict 键序可能与原序不同，
        # 故字符串级比对以 build_report() 为准，语义级比对以上面的解析为准。
        assert (
            raw
            == json.dumps(service.build_report(), ensure_ascii=False, indent=2) + "\n"
        )
        # 查看与导出均只读：库未改动。
        assert _rows(service) == before

    def test_repeat_generation_is_identical(self, tmp_path: Path):
        service = _service(tmp_path, "repeat.db")
        _seed(service)
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.buildReport(top_n=2, min_count=10)
        adapter.buildReport(top_n=2, min_count=10)
        assert len(captured["loaded"]) == 2
        assert captured["loaded"][0] == captured["loaded"][1]
        # 只有 10 次的“的”达标；totals 仍是全库。
        assert [e["ch"] for e in captured["loaded"][0]["weakest_by_error_rate"]] == [
            "的"
        ]
        assert captured["loaded"][0]["totals"]["distinct_chars"] == 4

    def test_min_count_above_all_empties_boards_not_totals(self, tmp_path: Path):
        service = _service(tmp_path, "empty.db")
        _seed(service)
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.buildReport(min_count=11)
        report = captured["loaded"][0]
        assert report["weakest_by_error_rate"] == []
        assert report["slowest_by_avg_ms"] == []
        assert report["most_practiced"] == []
        assert report["totals"]["total_keystrokes"] == 23

    def test_export_failure_does_not_emit_report_failed(self, tmp_path: Path):
        service = _service(tmp_path, "fail.db")
        _seed(service)
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.buildReport()
        assert len(captured["loaded"]) == 1
        adapter.exportReport(str(tmp_path / "no-such-dir" / "r.json"))
        assert len(captured["export_failed"]) == 1
        # 导出失败走专用信号：生成失败信号保持安静，已展示报告不被清。
        assert captured["failed"] == []
        assert len(captured["loaded"]) == 1


class TestStaticContracts:
    def test_domain_service_cli_surface(self):
        domain = DOMAIN.read_text(encoding="utf-8")
        assert "def build_char_stats_report" in domain
        assert "error_rate_buckets" in domain
        service = (
            REPO_ROOT / "src/backend/domain/services/char_stats_service.py"
        ).read_text(encoding="utf-8")
        assert "def build_report" in service
        cli = CLI.read_text(encoding="utf-8")
        assert "report" in cli
        assert "--top-n" in cli
        assert "--min-count" in cli

    def test_adapter_bridge_qml_surface(self):
        adapter = ADAPTER.read_text(encoding="utf-8")
        assert "def buildReport" in adapter
        assert "def exportReport" in adapter
        assert "charStatsReportLoaded" in adapter
        assert "charStatsReportFailed" in adapter
        assert "charStatsReportExported" in adapter
        assert "charStatsReportExportFailed" in adapter
        bridge = BRIDGE.read_text(encoding="utf-8")
        assert "def buildCharStatsReport" in bridge
        assert "def exportCharStatsReport" in bridge
        assert "def exportCharStatsReportTo" in bridge
        assert "charStatsReportExported" in bridge
        assert "charStatsReportExportFailed" in bridge
        qml = SECTION.read_text(encoding="utf-8")
        assert "id: reportTopNSpinBox" in qml
        assert "id: reportMinCountSpinBox" in qml
        assert (
            "appBridge.buildCharStatsReport(reportTopNSpinBox.value,"
            " reportMinCountSpinBox.value)" in qml
        )
        assert (
            "appBridge.exportCharStatsReport(reportTopNSpinBox.value,"
            " reportMinCountSpinBox.value)" in qml
        )
        assert "function onCharStatsReportLoaded(data)" in qml
        assert "function onCharStatsReportFailed(message)" in qml
        assert "function onCharStatsReportExported(data)" in qml
        assert "function onCharStatsReportExportFailed(message)" in qml
        # 导出失败处理器只改状态行：其函数体到下一个函数之间不碰
        # reportLoaded（生成失败处理器才是唯一清展示区的那一个）。
        failed_block = qml.split("function onCharStatsReportExportFailed")[1]
        failed_block = failed_block.split("function ")[0]
        assert "reportLoaded" not in failed_block
        assert "报告导出失败" in failed_block
