"""字符统计学习分析报告参数面板（Phase 8-part3，见 ADR-150）。

把 ADR-140 明确留下的 part3 候选落为设置页参数面板：榜单字数
（top_n）与最低次数（min_count）两个 SpinBox，按钮按面板参数调
已有的双参槽 `buildCharStatsReport(int, int)`；后端一行未动，
本轮只验证参数确实透传到报告口径、以及 QML 静态契约。

测试分两层，均不联网、不启动 UI：
- Adapter 行为：top_n 截断榜单、min_count 过滤未达标字且不影响
  totals、参数非法仍发 failed（与 part2 同款种子）；
- QML 静态契约：两个 SpinBox 的 id / 范围 / 缺省值、按钮参数化
  调用、空榜文案用本次 min_count 而非硬编码 5。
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
BRIDGE = REPO_ROOT / "src/backend/presentation/bridge.py"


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
    captured: dict[str, list] = {"loaded": [], "failed": []}
    adapter.charStatsReportLoaded.connect(captured["loaded"].append)
    adapter.charStatsReportFailed.connect(captured["failed"].append)
    return captured


def _report(tmp_path: Path, name: str, **kwargs) -> dict:
    service = _service(tmp_path, name)
    _seed(service)
    adapter = CharStatsAdapter(char_stats_service=service)
    adapter._thread_pool = SyncThreadPool()
    captured = _capture(adapter)
    adapter.buildReport(**kwargs)
    assert captured["failed"] == []
    assert len(captured["loaded"]) == 1
    return captured["loaded"][0]


class TestAdapterReportParams:
    def test_top_n_truncates_each_list(self, tmp_path: Path):
        report = _report(tmp_path, "top.db", top_n=2)
        assert [e["ch"] for e in report["weakest_by_error_rate"]] == ["是", "的"]
        assert [e["ch"] for e in report["most_practiced"]] == ["的", "我"]
        # totals 不受 top_n 影响。
        assert report["totals"]["distinct_chars"] == 4
        assert report["totals"]["total_keystrokes"] == 23

    def test_min_count_filters_and_leaves_totals(self, tmp_path: Path):
        report = _report(tmp_path, "min.db", min_count=10)
        # 只有 10 次的“的”达标；分桶只含达标字，totals 仍是全库。
        assert [e["ch"] for e in report["weakest_by_error_rate"]] == ["的"]
        assert report["error_rate_buckets"] == {
            "zero": 0,
            "low": 0,
            "medium": 1,
            "high": 0,
        }
        assert report["totals"]["distinct_chars"] == 4
        assert report["totals"]["total_keystrokes"] == 23

    def test_min_count_above_all_yields_empty_lists(self, tmp_path: Path):
        report = _report(tmp_path, "empty.db", min_count=11)
        assert report["weakest_by_error_rate"] == []
        assert report["slowest_by_avg_ms"] == []
        assert report["most_practiced"] == []
        assert report["error_rate_buckets"] == {
            "zero": 0,
            "low": 0,
            "medium": 0,
            "high": 0,
        }

    def test_default_params_match_part2(self, tmp_path: Path):
        report = _report(tmp_path, "default.db")
        assert [e["ch"] for e in report["weakest_by_error_rate"]] == [
            "是",
            "的",
            "我",
        ]


def _code(path: Path) -> str:
    source = path.read_text(encoding="utf-8")
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


class TestQmlParamsPanel:
    def test_spinboxes_and_parameterized_call(self):
        source = _code(SECTION)
        assert "id: reportTopNSpinBox" in source
        assert "id: reportMinCountSpinBox" in source
        assert (
            "appBridge.buildCharStatsReport(reportTopNSpinBox.value, "
            "reportMinCountSpinBox.value)" in source
        )
        # 缺省值与 CLI / Bridge 缺省一致，不再用无参调用。
        assert "appBridge.buildCharStatsReport()\n" not in source

    def test_spinbox_ranges_and_defaults(self):
        source = _code(SECTION)
        # id 与 from 之间允许插行：ADR-458 I15b 起每输入带同名 objectName
        # 与本卡标志禁用绑定（objectName / enabled 各一行）；范围与缺省值
        # 的断言本身不变。
        top = re.search(
            r"id: reportTopNSpinBox\s+"
            r"(?:objectName: \"reportTopNSpinBox\"\s+)?"
            r"(?:enabled: !root\.reportBusy\s+)?"
            r"from: (\d+)\s+to: (\d+)\s+value: (\d+)",
            source,
        )
        assert top is not None
        assert (int(top.group(1)), int(top.group(2)), int(top.group(3))) == (
            1,
            50,
            10,
        )
        min_count = re.search(
            r"id: reportMinCountSpinBox\s+"
            r"(?:objectName: \"reportMinCountSpinBox\"\s+)?"
            r"(?:enabled: !root\.reportBusy\s+)?"
            r"from: (\d+)\s+to: (\d+)\s+value: (\d+)",
            source,
        )
        assert min_count is not None
        assert (
            int(min_count.group(1)),
            int(min_count.group(2)),
            int(min_count.group(3)),
        ) == (1, 100, 5)

    def test_empty_message_uses_current_min_count(self):
        source = _code(SECTION)
        assert "property int reportMinCountShown: 5" in source
        assert "reportMinCountShown = reportMinCountSpinBox.value" in source
        assert (
            'qsTr("暂无达标字（需至少 %1 次才进榜）").arg(reportMinCountShown)'
            in source
        )
        assert "需至少 5 次才进榜" not in source

    def test_bridge_two_arg_slot_unchanged(self):
        source = _code(BRIDGE)
        assert "@Slot(int, int)" in source
        assert "def buildCharStatsReport(self, top_n: int = 10" in source

    def test_adr150_exists(self):
        matches = sorted((REPO_ROOT / "docs" / "decisions").glob("150-*.md"))
        assert len(matches) == 1
        text = matches[0].read_text(encoding="utf-8")
        assert "Phase 8-part3" in text
        assert "reportTopNSpinBox" in text
        assert "reportMinCountSpinBox" in text
