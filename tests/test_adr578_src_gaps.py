"""ADR-578：bridge.py 分段六字符统计报告 / 按日 Slot 段（行 1697–1912）剩余单点盲区目标测试。

范围：buildCharStatsReport / exportCharStatsReport / exportCharStatsReportTo /
buildCharStatsDailyTrend / buildCharStatsDailyRanking / exportCharStatsDailyTrend /
exportCharStatsDailyTrendTo / exportCharStatsDailyRanking /
exportCharStatsDailyRankingTo / exportCharStatsDailyDetail /
exportCharStatsDailyDetailTo / exportCharStatsDailyDetailGuarded /
exportCharStatsDailyDetailGuardedTo。回执 / 账本 / 导入 / 恢复 / 按日区间
Slot（行 1914 起）留待分段七。

夹具：Bridge.__new__ + QObject.__init__ 补 C++ 初始化（同
test_adr573/574/575/576/577_src_gaps.py）；adapters 一律 MagicMock，行为属性
逐则显式赋值（MagicMock 默认返回值 truthy，不可依赖）；Qt @Slot
直接调用；对话框槽用 _FakeFileDialog 隔离真实 QFileDialog（同
test_adr459_char_stats_worker.py 手法，exec 返回值与选文件由类属性控制；
导出对话框另需 setAcceptMode / setDefaultSuffix / selectFile）。
"""

import pytest
from unittest.mock import MagicMock

from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge


def _build_bridge(**attrs):
    bridge = Bridge.__new__(Bridge)
    QObject.__init__(bridge)
    bridge._typing_adapter = MagicMock()
    bridge._text_adapter = MagicMock()
    bridge._text_adapter.runtime_config = None
    bridge._char_stats_adapter = MagicMock()
    bridge._coordinator = MagicMock()
    bridge._upload_text_adapter = None
    bridge._registry_adapter = None
    bridge._wenlai_adapter = None
    bridge._local_article_adapter = None
    bridge._trainer_adapter = None
    bridge._ziti_adapter = None
    bridge._typing_totals_gateway = None
    bridge._is_special_platform = False
    bridge._text_id = 0
    bridge._lower_pane_focused = False
    bridge._progress_key_text = ""
    bridge._progress_key_override = ""
    bridge._current_shuffle_seed = None
    for key, value in attrs.items():
        setattr(bridge, key, value)
    return bridge


class _FakeFileDialog:
    """替代 QFileDialog：exec 返回值与选文件由类属性控制。"""

    accepted = True
    files: list[str] = []

    class AcceptMode:
        AcceptOpen = 0
        AcceptSave = 1

    class FileMode:
        ExistingFile = 0
        ExistingFiles = 1  # ADR-862 文本/快照对话框多选

    def setAcceptMode(self, *_args) -> None:
        pass

    def setDefaultSuffix(self, *_args) -> None:
        pass

    def setFileMode(self, *_args) -> None:
        pass

    def setNameFilter(self, *_args) -> None:
        pass

    def setWindowTitle(self, *_args) -> None:
        pass

    def selectFile(self, *_args) -> None:
        pass

    def exec(self) -> int:
        return 1 if type(self).accepted else 0

    def selectedFiles(self) -> list[str]:
        return list(type(self).files)


@pytest.fixture(autouse=True)
def _fake_dialog(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr("PySide6.QtWidgets.QFileDialog", _FakeFileDialog)
    _FakeFileDialog.accepted = True
    _FakeFileDialog.files = []
    yield
    _FakeFileDialog.accepted = True
    _FakeFileDialog.files = []


class TestBuildCharStatsReport:
    def test_defaults(self):
        bridge = _build_bridge()

        bridge.buildCharStatsReport()

        bridge._char_stats_adapter.buildReport.assert_called_once_with(10, 5)

    def test_custom_top_n_min_count(self):
        bridge = _build_bridge()

        bridge.buildCharStatsReport(3, 2)

        bridge._char_stats_adapter.buildReport.assert_called_once_with(3, 2)


class TestExportCharStatsReport:
    def test_accept_with_file_dispatches_and_returns_true(self):
        bridge = _build_bridge()
        _FakeFileDialog.accepted = True
        _FakeFileDialog.files = ["/tmp/report.json"]

        assert bridge.exportCharStatsReport() is True

        bridge._char_stats_adapter.exportReport.assert_called_once_with(
            "/tmp/report.json", 10, 5
        )

    def test_accept_with_file_custom_params(self):
        bridge = _build_bridge()
        _FakeFileDialog.accepted = True
        _FakeFileDialog.files = ["/tmp/report.json"]

        assert bridge.exportCharStatsReport(7, 3) is True

        bridge._char_stats_adapter.exportReport.assert_called_once_with(
            "/tmp/report.json", 7, 3
        )

    def test_cancel_returns_false_without_adapter_call(self):
        bridge = _build_bridge()
        _FakeFileDialog.accepted = False
        _FakeFileDialog.files = ["/tmp/report.json"]

        assert bridge.exportCharStatsReport() is False

        bridge._char_stats_adapter.exportReport.assert_not_called()

    def test_accept_no_file_returns_false_without_adapter_call(self):
        bridge = _build_bridge()
        _FakeFileDialog.accepted = True
        _FakeFileDialog.files = []

        assert bridge.exportCharStatsReport() is False

        bridge._char_stats_adapter.exportReport.assert_not_called()


class TestExportCharStatsReportTo:
    def test_defaults(self):
        bridge = _build_bridge()

        bridge.exportCharStatsReportTo("/tmp/report.json")

        bridge._char_stats_adapter.exportReport.assert_called_once_with(
            "/tmp/report.json", 10, 5
        )

    def test_custom_params(self):
        bridge = _build_bridge()

        bridge.exportCharStatsReportTo("/tmp/report.json", 7, 3)

        bridge._char_stats_adapter.exportReport.assert_called_once_with(
            "/tmp/report.json", 7, 3
        )


class TestBuildCharStatsDailyTrend:
    def test_defaults(self):
        bridge = _build_bridge()

        bridge.buildCharStatsDailyTrend()

        bridge._char_stats_adapter.buildDailyTrend.assert_called_once_with(30, "")

    def test_custom_days_end_day(self):
        bridge = _build_bridge()

        bridge.buildCharStatsDailyTrend(7, "2026-12-01")

        bridge._char_stats_adapter.buildDailyTrend.assert_called_once_with(
            7, "2026-12-01"
        )


class TestBuildCharStatsDailyRanking:
    def test_defaults(self):
        bridge = _build_bridge()

        bridge.buildCharStatsDailyRanking()

        bridge._char_stats_adapter.buildDailyCharRanking.assert_called_once_with(
            "", 10, 5
        )

    def test_custom_day_top_n_min_count(self):
        bridge = _build_bridge()

        bridge.buildCharStatsDailyRanking("2026-12-01", 3, 2)

        bridge._char_stats_adapter.buildDailyCharRanking.assert_called_once_with(
            "2026-12-01", 3, 2
        )


class TestExportCharStatsDailyTrend:
    def test_accept_with_file_dispatches_and_returns_true(self):
        bridge = _build_bridge()
        _FakeFileDialog.accepted = True
        _FakeFileDialog.files = ["/tmp/trend.json"]

        assert bridge.exportCharStatsDailyTrend() is True

        bridge._char_stats_adapter.exportDailyTrend.assert_called_once_with(
            "/tmp/trend.json", 30, ""
        )

    def test_accept_with_file_custom_params(self):
        bridge = _build_bridge()
        _FakeFileDialog.accepted = True
        _FakeFileDialog.files = ["/tmp/trend.json"]

        assert bridge.exportCharStatsDailyTrend(7, "2026-12-01") is True

        bridge._char_stats_adapter.exportDailyTrend.assert_called_once_with(
            "/tmp/trend.json", 7, "2026-12-01"
        )

    def test_cancel_returns_false_without_adapter_call(self):
        bridge = _build_bridge()
        _FakeFileDialog.accepted = False
        _FakeFileDialog.files = ["/tmp/trend.json"]

        assert bridge.exportCharStatsDailyTrend() is False

        bridge._char_stats_adapter.exportDailyTrend.assert_not_called()

    def test_accept_no_file_returns_false_without_adapter_call(self):
        bridge = _build_bridge()
        _FakeFileDialog.accepted = True
        _FakeFileDialog.files = []

        assert bridge.exportCharStatsDailyTrend() is False

        bridge._char_stats_adapter.exportDailyTrend.assert_not_called()


class TestExportCharStatsDailyTrendTo:
    def test_defaults(self):
        bridge = _build_bridge()

        bridge.exportCharStatsDailyTrendTo("/tmp/trend.json")

        bridge._char_stats_adapter.exportDailyTrend.assert_called_once_with(
            "/tmp/trend.json", 30, ""
        )

    def test_custom_params(self):
        bridge = _build_bridge()

        bridge.exportCharStatsDailyTrendTo("/tmp/trend.json", 7, "2026-12-01")

        bridge._char_stats_adapter.exportDailyTrend.assert_called_once_with(
            "/tmp/trend.json", 7, "2026-12-01"
        )


class TestExportCharStatsDailyRanking:
    def test_accept_with_file_dispatches_and_returns_true(self):
        bridge = _build_bridge()
        _FakeFileDialog.accepted = True
        _FakeFileDialog.files = ["/tmp/ranking.json"]

        assert bridge.exportCharStatsDailyRanking() is True

        bridge._char_stats_adapter.exportDailyCharRanking.assert_called_once_with(
            "/tmp/ranking.json", "", 10, 5
        )

    def test_accept_with_file_custom_params(self):
        bridge = _build_bridge()
        _FakeFileDialog.accepted = True
        _FakeFileDialog.files = ["/tmp/ranking.json"]

        assert bridge.exportCharStatsDailyRanking("2026-12-01", 3, 2) is True

        bridge._char_stats_adapter.exportDailyCharRanking.assert_called_once_with(
            "/tmp/ranking.json", "2026-12-01", 3, 2
        )

    def test_cancel_returns_false_without_adapter_call(self):
        bridge = _build_bridge()
        _FakeFileDialog.accepted = False
        _FakeFileDialog.files = ["/tmp/ranking.json"]

        assert bridge.exportCharStatsDailyRanking() is False

        bridge._char_stats_adapter.exportDailyCharRanking.assert_not_called()

    def test_accept_no_file_returns_false_without_adapter_call(self):
        bridge = _build_bridge()
        _FakeFileDialog.accepted = True
        _FakeFileDialog.files = []

        assert bridge.exportCharStatsDailyRanking() is False

        bridge._char_stats_adapter.exportDailyCharRanking.assert_not_called()


class TestExportCharStatsDailyRankingTo:
    def test_defaults(self):
        bridge = _build_bridge()

        bridge.exportCharStatsDailyRankingTo("/tmp/ranking.json")

        bridge._char_stats_adapter.exportDailyCharRanking.assert_called_once_with(
            "/tmp/ranking.json", "", 10, 5
        )

    def test_custom_params(self):
        bridge = _build_bridge()

        bridge.exportCharStatsDailyRankingTo("/tmp/ranking.json", "2026-12-01", 3, 2)

        bridge._char_stats_adapter.exportDailyCharRanking.assert_called_once_with(
            "/tmp/ranking.json", "2026-12-01", 3, 2
        )


class TestExportCharStatsDailyDetail:
    def test_accept_with_file_dispatches_and_returns_true(self):
        bridge = _build_bridge()
        _FakeFileDialog.accepted = True
        _FakeFileDialog.files = ["/tmp/detail.json"]

        assert bridge.exportCharStatsDailyDetail() is True

        bridge._char_stats_adapter.exportDailyDetail.assert_called_once_with(
            "/tmp/detail.json", 30
        )

    def test_cancel_returns_false_without_adapter_call(self):
        bridge = _build_bridge()
        _FakeFileDialog.accepted = False
        _FakeFileDialog.files = ["/tmp/detail.json"]

        assert bridge.exportCharStatsDailyDetail() is False

        bridge._char_stats_adapter.exportDailyDetail.assert_not_called()

    def test_accept_no_file_returns_false_without_adapter_call(self):
        bridge = _build_bridge()
        _FakeFileDialog.accepted = True
        _FakeFileDialog.files = []

        assert bridge.exportCharStatsDailyDetail() is False

        bridge._char_stats_adapter.exportDailyDetail.assert_not_called()


class TestExportCharStatsDailyDetailTo:
    def test_defaults(self):
        bridge = _build_bridge()

        bridge.exportCharStatsDailyDetailTo("/tmp/detail.json")

        bridge._char_stats_adapter.exportDailyDetail.assert_called_once_with(
            "/tmp/detail.json", 30
        )

    def test_custom_days(self):
        bridge = _build_bridge()

        bridge.exportCharStatsDailyDetailTo("/tmp/detail.json", 7)

        bridge._char_stats_adapter.exportDailyDetail.assert_called_once_with(
            "/tmp/detail.json", 7
        )


class TestExportCharStatsDailyDetailGuarded:
    def test_accept_with_file_dispatches_and_returns_true(self):
        bridge = _build_bridge()
        _FakeFileDialog.accepted = True
        _FakeFileDialog.files = ["/tmp/detail.json"]

        assert bridge.exportCharStatsDailyDetailGuarded() is True

        bridge._char_stats_adapter.exportDailyDetailGuarded.assert_called_once_with(
            "/tmp/detail.json", 30, False
        )

    def test_cancel_returns_false_without_adapter_call(self):
        bridge = _build_bridge()
        _FakeFileDialog.accepted = False
        _FakeFileDialog.files = ["/tmp/detail.json"]

        assert bridge.exportCharStatsDailyDetailGuarded() is False

        bridge._char_stats_adapter.exportDailyDetailGuarded.assert_not_called()

    def test_accept_no_file_returns_false_without_adapter_call(self):
        bridge = _build_bridge()
        _FakeFileDialog.accepted = True
        _FakeFileDialog.files = []

        assert bridge.exportCharStatsDailyDetailGuarded() is False

        bridge._char_stats_adapter.exportDailyDetailGuarded.assert_not_called()


class TestExportCharStatsDailyDetailGuardedTo:
    def test_defaults(self):
        bridge = _build_bridge()

        bridge.exportCharStatsDailyDetailGuardedTo("/tmp/detail.json")

        bridge._char_stats_adapter.exportDailyDetailGuarded.assert_called_once_with(
            "/tmp/detail.json", 30, False
        )

    def test_custom_days(self):
        bridge = _build_bridge()

        bridge.exportCharStatsDailyDetailGuardedTo("/tmp/detail.json", 7)

        bridge._char_stats_adapter.exportDailyDetailGuarded.assert_called_once_with(
            "/tmp/detail.json", 7, False
        )

    def test_allow_overlap_true(self):
        bridge = _build_bridge()

        bridge.exportCharStatsDailyDetailGuardedTo("/tmp/detail.json", 7, True)

        bridge._char_stats_adapter.exportDailyDetailGuarded.assert_called_once_with(
            "/tmp/detail.json", 7, True
        )
