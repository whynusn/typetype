"""ADR-579：bridge.py 分段七回执 / 账本 / 导入 / 恢复 / 按日区间 Slot 段
（行 1914–2412）剩余单点盲区目标测试。

范围：loadCharStatsDailyImportReceipts / exportCharStatsDailyImportReceipts /
exportCharStatsDailyImportReceiptsTo / loadCharStatsDailyExportLedger /
exportCharStatsDailyExportLedger / exportCharStatsDailyExportLedgerTo /
previewCharStatsDailyDetailImport / previewCharStatsDailyDetailImportFrom /
importCharStatsDailyDetailImportFrom / restoreCharStatsDailyDetail /
previewRestoreCharStatsDailyDetailFrom / restoreCharStatsDailyDetailFrom /
previewCharStatsDailyDetailDelete / loadCharStatsDailyRangeSummary /
exportCharStatsDailyRangeSummary / exportCharStatsDailyRangeSummaryTo /
loadCharStatsDailyRangeRanking / exportCharStatsDailyRangeRanking /
exportCharStatsDailyRangeRankingTo / loadCharStatsDailyRangeComparison /
exportCharStatsDailyRangeComparison / exportCharStatsDailyRangeComparisonTo /
loadCharStatsDailyCharHistory / exportCharStatsDailyCharHistory /
exportCharStatsDailyCharHistoryTo / deleteCharStatsDailyDetailFrom。行 2414 起
（requestLocalTextContents / queueTextSession / 联邦分段 Slot）留待分段八。

夹具：Bridge.__new__ + QObject.__init__ 补 C++ 初始化（同
test_adr573/574/575/576/577/578_src_gaps.py）；adapters 一律 MagicMock，行为属性
逐则显式赋值（MagicMock 默认返回值 truthy，不可依赖）；Qt @Slot
直接调用；对话框槽用 _FakeFileDialog 隔离真实 QFileDialog（同
test_adr578_src_gaps.py 手法，exec 返回值与选文件由类属性控制；
导出对话框另需 setAcceptMode / setDefaultSuffix / selectFile，
导入 / 恢复对话框另需 setFileMode / FileMode.ExistingFile）。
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


class TestLoadCharStatsDailyImportReceipts:
    def test_dispatches(self):
        bridge = _build_bridge()

        bridge.loadCharStatsDailyImportReceipts()

        bridge._char_stats_adapter.loadDailyImportReceipts.assert_called_once_with()


class TestExportCharStatsDailyImportReceipts:
    def test_accept_with_file_dispatches_and_returns_true(self):
        bridge = _build_bridge()
        _FakeFileDialog.accepted = True
        _FakeFileDialog.files = ["/tmp/receipts.json"]

        assert bridge.exportCharStatsDailyImportReceipts() is True

        bridge._char_stats_adapter.exportDailyImportReceipts.assert_called_once_with(
            "/tmp/receipts.json"
        )

    def test_cancel_returns_false_without_adapter_call(self):
        bridge = _build_bridge()
        _FakeFileDialog.accepted = False
        _FakeFileDialog.files = ["/tmp/receipts.json"]

        assert bridge.exportCharStatsDailyImportReceipts() is False

        bridge._char_stats_adapter.exportDailyImportReceipts.assert_not_called()

    def test_accept_no_file_returns_false_without_adapter_call(self):
        bridge = _build_bridge()
        _FakeFileDialog.accepted = True
        _FakeFileDialog.files = []

        assert bridge.exportCharStatsDailyImportReceipts() is False

        bridge._char_stats_adapter.exportDailyImportReceipts.assert_not_called()


class TestExportCharStatsDailyImportReceiptsTo:
    def test_dispatches(self):
        bridge = _build_bridge()

        bridge.exportCharStatsDailyImportReceiptsTo("/tmp/receipts.json")

        bridge._char_stats_adapter.exportDailyImportReceipts.assert_called_once_with(
            "/tmp/receipts.json"
        )


class TestLoadCharStatsDailyExportLedger:
    def test_dispatches(self):
        bridge = _build_bridge()

        bridge.loadCharStatsDailyExportLedger()

        bridge._char_stats_adapter.loadDailyExportLedger.assert_called_once_with()


class TestExportCharStatsDailyExportLedger:
    def test_accept_with_file_dispatches_and_returns_true(self):
        bridge = _build_bridge()
        _FakeFileDialog.accepted = True
        _FakeFileDialog.files = ["/tmp/ledger.json"]

        assert bridge.exportCharStatsDailyExportLedger() is True

        bridge._char_stats_adapter.exportDailyExportLedger.assert_called_once_with(
            "/tmp/ledger.json"
        )

    def test_cancel_returns_false_without_adapter_call(self):
        bridge = _build_bridge()
        _FakeFileDialog.accepted = False
        _FakeFileDialog.files = ["/tmp/ledger.json"]

        assert bridge.exportCharStatsDailyExportLedger() is False

        bridge._char_stats_adapter.exportDailyExportLedger.assert_not_called()

    def test_accept_no_file_returns_false_without_adapter_call(self):
        bridge = _build_bridge()
        _FakeFileDialog.accepted = True
        _FakeFileDialog.files = []

        assert bridge.exportCharStatsDailyExportLedger() is False

        bridge._char_stats_adapter.exportDailyExportLedger.assert_not_called()


class TestExportCharStatsDailyExportLedgerTo:
    def test_dispatches(self):
        bridge = _build_bridge()

        bridge.exportCharStatsDailyExportLedgerTo("/tmp/ledger.json")

        bridge._char_stats_adapter.exportDailyExportLedger.assert_called_once_with(
            "/tmp/ledger.json"
        )


class TestPreviewCharStatsDailyDetailImport:
    def test_accept_with_file_dispatches_and_returns_true(self):
        bridge = _build_bridge()
        _FakeFileDialog.accepted = True
        _FakeFileDialog.files = ["/tmp/detail.json"]

        assert bridge.previewCharStatsDailyDetailImport() is True

        bridge._char_stats_adapter.previewDailyDetailImport.assert_called_once_with(
            "/tmp/detail.json"
        )

    def test_cancel_returns_false_without_adapter_call(self):
        bridge = _build_bridge()
        _FakeFileDialog.accepted = False
        _FakeFileDialog.files = ["/tmp/detail.json"]

        assert bridge.previewCharStatsDailyDetailImport() is False

        bridge._char_stats_adapter.previewDailyDetailImport.assert_not_called()

    def test_accept_no_file_returns_false_without_adapter_call(self):
        bridge = _build_bridge()
        _FakeFileDialog.accepted = True
        _FakeFileDialog.files = []

        assert bridge.previewCharStatsDailyDetailImport() is False

        bridge._char_stats_adapter.previewDailyDetailImport.assert_not_called()


class TestPreviewCharStatsDailyDetailImportFrom:
    def test_dispatches(self):
        bridge = _build_bridge()

        bridge.previewCharStatsDailyDetailImportFrom("/tmp/detail.json")

        bridge._char_stats_adapter.previewDailyDetailImport.assert_called_once_with(
            "/tmp/detail.json"
        )


class TestImportCharStatsDailyDetailImportFrom:
    def test_dispatches(self):
        bridge = _build_bridge()

        bridge.importCharStatsDailyDetailImportFrom("/tmp/detail.json")

        bridge._char_stats_adapter.importDailyDetail.assert_called_once_with(
            "/tmp/detail.json"
        )


class TestRestoreCharStatsDailyDetail:
    def test_accept_with_file_dispatches_and_returns_true(self):
        bridge = _build_bridge()
        _FakeFileDialog.accepted = True
        _FakeFileDialog.files = ["/tmp/detail.json"]

        assert bridge.restoreCharStatsDailyDetail() is True

        bridge._char_stats_adapter.previewDailyDetailRestore.assert_called_once_with(
            "/tmp/detail.json"
        )

    def test_cancel_returns_false_without_adapter_call(self):
        bridge = _build_bridge()
        _FakeFileDialog.accepted = False
        _FakeFileDialog.files = ["/tmp/detail.json"]

        assert bridge.restoreCharStatsDailyDetail() is False

        bridge._char_stats_adapter.previewDailyDetailRestore.assert_not_called()

    def test_accept_no_file_returns_false_without_adapter_call(self):
        bridge = _build_bridge()
        _FakeFileDialog.accepted = True
        _FakeFileDialog.files = []

        assert bridge.restoreCharStatsDailyDetail() is False

        bridge._char_stats_adapter.previewDailyDetailRestore.assert_not_called()


class TestPreviewRestoreCharStatsDailyDetailFrom:
    def test_dispatches(self):
        bridge = _build_bridge()

        bridge.previewRestoreCharStatsDailyDetailFrom("/tmp/detail.json")

        bridge._char_stats_adapter.previewDailyDetailRestore.assert_called_once_with(
            "/tmp/detail.json"
        )


class TestRestoreCharStatsDailyDetailFrom:
    def test_dispatches(self):
        bridge = _build_bridge()

        bridge.restoreCharStatsDailyDetailFrom("/tmp/detail.json")

        bridge._char_stats_adapter.restoreDailyDetail.assert_called_once_with(
            "/tmp/detail.json"
        )


class TestPreviewCharStatsDailyDetailDelete:
    def test_dispatches(self):
        bridge = _build_bridge()

        bridge.previewCharStatsDailyDetailDelete("2026-11-01", "2026-11-30")

        bridge._char_stats_adapter.previewDailyDetailDelete.assert_called_once_with(
            "2026-11-01", "2026-11-30"
        )


class TestLoadCharStatsDailyRangeSummary:
    def test_dispatches(self):
        bridge = _build_bridge()

        bridge.loadCharStatsDailyRangeSummary("2026-11-01", "2026-11-30")

        bridge._char_stats_adapter.loadDailyRangeSummary.assert_called_once_with(
            "2026-11-01", "2026-11-30"
        )


class TestExportCharStatsDailyRangeSummary:
    def test_accept_with_file_dispatches_and_returns_true(self):
        bridge = _build_bridge()
        _FakeFileDialog.accepted = True
        _FakeFileDialog.files = ["/tmp/summary.json"]

        assert (
            bridge.exportCharStatsDailyRangeSummary("2026-11-01", "2026-11-30") is True
        )

        bridge._char_stats_adapter.exportDailyRangeSummary.assert_called_once_with(
            "2026-11-01", "2026-11-30", "/tmp/summary.json"
        )

    def test_accept_with_file_custom_range(self):
        bridge = _build_bridge()
        _FakeFileDialog.accepted = True
        _FakeFileDialog.files = ["/tmp/summary.json"]

        assert (
            bridge.exportCharStatsDailyRangeSummary("2026-12-01", "2026-12-05") is True
        )

        bridge._char_stats_adapter.exportDailyRangeSummary.assert_called_once_with(
            "2026-12-01", "2026-12-05", "/tmp/summary.json"
        )

    def test_cancel_returns_false_without_adapter_call(self):
        bridge = _build_bridge()
        _FakeFileDialog.accepted = False
        _FakeFileDialog.files = ["/tmp/summary.json"]

        assert (
            bridge.exportCharStatsDailyRangeSummary("2026-11-01", "2026-11-30") is False
        )

        bridge._char_stats_adapter.exportDailyRangeSummary.assert_not_called()

    def test_accept_no_file_returns_false_without_adapter_call(self):
        bridge = _build_bridge()
        _FakeFileDialog.accepted = True
        _FakeFileDialog.files = []

        assert (
            bridge.exportCharStatsDailyRangeSummary("2026-11-01", "2026-11-30") is False
        )

        bridge._char_stats_adapter.exportDailyRangeSummary.assert_not_called()


class TestExportCharStatsDailyRangeSummaryTo:
    def test_dispatches(self):
        bridge = _build_bridge()

        bridge.exportCharStatsDailyRangeSummaryTo(
            "2026-11-01", "2026-11-30", "/tmp/summary.json"
        )

        bridge._char_stats_adapter.exportDailyRangeSummary.assert_called_once_with(
            "2026-11-01", "2026-11-30", "/tmp/summary.json"
        )

    def test_custom_range(self):
        bridge = _build_bridge()

        bridge.exportCharStatsDailyRangeSummaryTo(
            "2026-12-01", "2026-12-05", "/tmp/summary.json"
        )

        bridge._char_stats_adapter.exportDailyRangeSummary.assert_called_once_with(
            "2026-12-01", "2026-12-05", "/tmp/summary.json"
        )


class TestLoadCharStatsDailyRangeRanking:
    def test_defaults(self):
        bridge = _build_bridge()

        bridge.loadCharStatsDailyRangeRanking("2026-11-01", "2026-11-30")

        bridge._char_stats_adapter.loadDailyRangeRanking.assert_called_once_with(
            "2026-11-01", "2026-11-30", 10, 5
        )

    def test_custom_top_n_min_count(self):
        bridge = _build_bridge()

        bridge.loadCharStatsDailyRangeRanking("2026-11-01", "2026-11-30", 3, 2)

        bridge._char_stats_adapter.loadDailyRangeRanking.assert_called_once_with(
            "2026-11-01", "2026-11-30", 3, 2
        )


class TestExportCharStatsDailyRangeRanking:
    def test_accept_with_file_dispatches_and_returns_true(self):
        bridge = _build_bridge()
        _FakeFileDialog.accepted = True
        _FakeFileDialog.files = ["/tmp/ranking.json"]

        assert (
            bridge.exportCharStatsDailyRangeRanking("2026-11-01", "2026-11-30") is True
        )

        bridge._char_stats_adapter.exportDailyRangeRanking.assert_called_once_with(
            "2026-11-01", "2026-11-30", "/tmp/ranking.json", 10, 5
        )

    def test_accept_with_file_custom_params(self):
        bridge = _build_bridge()
        _FakeFileDialog.accepted = True
        _FakeFileDialog.files = ["/tmp/ranking.json"]

        assert (
            bridge.exportCharStatsDailyRangeRanking("2026-11-01", "2026-11-30", 3, 2)
            is True
        )

        bridge._char_stats_adapter.exportDailyRangeRanking.assert_called_once_with(
            "2026-11-01", "2026-11-30", "/tmp/ranking.json", 3, 2
        )

    def test_cancel_returns_false_without_adapter_call(self):
        bridge = _build_bridge()
        _FakeFileDialog.accepted = False
        _FakeFileDialog.files = ["/tmp/ranking.json"]

        assert (
            bridge.exportCharStatsDailyRangeRanking("2026-11-01", "2026-11-30") is False
        )

        bridge._char_stats_adapter.exportDailyRangeRanking.assert_not_called()

    def test_accept_no_file_returns_false_without_adapter_call(self):
        bridge = _build_bridge()
        _FakeFileDialog.accepted = True
        _FakeFileDialog.files = []

        assert (
            bridge.exportCharStatsDailyRangeRanking("2026-11-01", "2026-11-30") is False
        )

        bridge._char_stats_adapter.exportDailyRangeRanking.assert_not_called()


class TestExportCharStatsDailyRangeRankingTo:
    def test_defaults(self):
        bridge = _build_bridge()

        bridge.exportCharStatsDailyRangeRankingTo(
            "2026-11-01", "2026-11-30", "/tmp/ranking.json"
        )

        bridge._char_stats_adapter.exportDailyRangeRanking.assert_called_once_with(
            "2026-11-01", "2026-11-30", "/tmp/ranking.json", 10, 5
        )

    def test_custom_params(self):
        bridge = _build_bridge()

        bridge.exportCharStatsDailyRangeRankingTo(
            "2026-11-01", "2026-11-30", "/tmp/ranking.json", 3, 2
        )

        bridge._char_stats_adapter.exportDailyRangeRanking.assert_called_once_with(
            "2026-11-01", "2026-11-30", "/tmp/ranking.json", 3, 2
        )


class TestLoadCharStatsDailyRangeComparison:
    def test_defaults(self):
        bridge = _build_bridge()

        bridge.loadCharStatsDailyRangeComparison(
            "2026-10-01", "2026-10-31", "2026-11-01", "2026-11-30"
        )

        bridge._char_stats_adapter.loadDailyRangeComparison.assert_called_once_with(
            "2026-10-01", "2026-10-31", "2026-11-01", "2026-11-30", 10, 5
        )

    def test_custom_top_n_min_count(self):
        bridge = _build_bridge()

        bridge.loadCharStatsDailyRangeComparison(
            "2026-10-01", "2026-10-31", "2026-11-01", "2026-11-30", 3, 2
        )

        bridge._char_stats_adapter.loadDailyRangeComparison.assert_called_once_with(
            "2026-10-01", "2026-10-31", "2026-11-01", "2026-11-30", 3, 2
        )


class TestExportCharStatsDailyRangeComparison:
    def test_accept_with_file_dispatches_and_returns_true(self):
        bridge = _build_bridge()
        _FakeFileDialog.accepted = True
        _FakeFileDialog.files = ["/tmp/comparison.json"]

        assert (
            bridge.exportCharStatsDailyRangeComparison(
                "2026-10-01", "2026-10-31", "2026-11-01", "2026-11-30"
            )
            is True
        )

        bridge._char_stats_adapter.exportDailyRangeComparison.assert_called_once_with(
            "2026-10-01",
            "2026-10-31",
            "2026-11-01",
            "2026-11-30",
            "/tmp/comparison.json",
            10,
            5,
        )

    def test_accept_with_file_custom_params(self):
        bridge = _build_bridge()
        _FakeFileDialog.accepted = True
        _FakeFileDialog.files = ["/tmp/comparison.json"]

        assert (
            bridge.exportCharStatsDailyRangeComparison(
                "2026-10-01", "2026-10-31", "2026-11-01", "2026-11-30", 3, 2
            )
            is True
        )

        bridge._char_stats_adapter.exportDailyRangeComparison.assert_called_once_with(
            "2026-10-01",
            "2026-10-31",
            "2026-11-01",
            "2026-11-30",
            "/tmp/comparison.json",
            3,
            2,
        )

    def test_cancel_returns_false_without_adapter_call(self):
        bridge = _build_bridge()
        _FakeFileDialog.accepted = False
        _FakeFileDialog.files = ["/tmp/comparison.json"]

        assert (
            bridge.exportCharStatsDailyRangeComparison(
                "2026-10-01", "2026-10-31", "2026-11-01", "2026-11-30"
            )
            is False
        )

        bridge._char_stats_adapter.exportDailyRangeComparison.assert_not_called()

    def test_accept_no_file_returns_false_without_adapter_call(self):
        bridge = _build_bridge()
        _FakeFileDialog.accepted = True
        _FakeFileDialog.files = []

        assert (
            bridge.exportCharStatsDailyRangeComparison(
                "2026-10-01", "2026-10-31", "2026-11-01", "2026-11-30"
            )
            is False
        )

        bridge._char_stats_adapter.exportDailyRangeComparison.assert_not_called()


class TestExportCharStatsDailyRangeComparisonTo:
    def test_defaults(self):
        bridge = _build_bridge()

        bridge.exportCharStatsDailyRangeComparisonTo(
            "2026-10-01",
            "2026-10-31",
            "2026-11-01",
            "2026-11-30",
            "/tmp/comparison.json",
        )

        bridge._char_stats_adapter.exportDailyRangeComparison.assert_called_once_with(
            "2026-10-01",
            "2026-10-31",
            "2026-11-01",
            "2026-11-30",
            "/tmp/comparison.json",
            10,
            5,
        )

    def test_custom_params(self):
        bridge = _build_bridge()

        bridge.exportCharStatsDailyRangeComparisonTo(
            "2026-10-01",
            "2026-10-31",
            "2026-11-01",
            "2026-11-30",
            "/tmp/comparison.json",
            3,
            2,
        )

        bridge._char_stats_adapter.exportDailyRangeComparison.assert_called_once_with(
            "2026-10-01",
            "2026-10-31",
            "2026-11-01",
            "2026-11-30",
            "/tmp/comparison.json",
            3,
            2,
        )


class TestLoadCharStatsDailyCharHistory:
    def test_dispatches(self):
        bridge = _build_bridge()

        bridge.loadCharStatsDailyCharHistory("的", "2026-11-01", "2026-11-30")

        bridge._char_stats_adapter.loadDailyCharHistory.assert_called_once_with(
            "的", "2026-11-01", "2026-11-30"
        )


class TestExportCharStatsDailyCharHistory:
    def test_accept_with_file_dispatches_and_returns_true(self):
        bridge = _build_bridge()
        _FakeFileDialog.accepted = True
        _FakeFileDialog.files = ["/tmp/history.json"]

        assert (
            bridge.exportCharStatsDailyCharHistory("的", "2026-11-01", "2026-11-30")
            is True
        )

        bridge._char_stats_adapter.exportDailyCharHistory.assert_called_once_with(
            "的", "2026-11-01", "2026-11-30", "/tmp/history.json"
        )

    def test_cancel_returns_false_without_adapter_call(self):
        bridge = _build_bridge()
        _FakeFileDialog.accepted = False
        _FakeFileDialog.files = ["/tmp/history.json"]

        assert (
            bridge.exportCharStatsDailyCharHistory("的", "2026-11-01", "2026-11-30")
            is False
        )

        bridge._char_stats_adapter.exportDailyCharHistory.assert_not_called()

    def test_accept_no_file_returns_false_without_adapter_call(self):
        bridge = _build_bridge()
        _FakeFileDialog.accepted = True
        _FakeFileDialog.files = []

        assert (
            bridge.exportCharStatsDailyCharHistory("的", "2026-11-01", "2026-11-30")
            is False
        )

        bridge._char_stats_adapter.exportDailyCharHistory.assert_not_called()


class TestExportCharStatsDailyCharHistoryTo:
    def test_dispatches(self):
        bridge = _build_bridge()

        bridge.exportCharStatsDailyCharHistoryTo(
            "的", "2026-11-01", "2026-11-30", "/tmp/history.json"
        )

        bridge._char_stats_adapter.exportDailyCharHistory.assert_called_once_with(
            "的", "2026-11-01", "2026-11-30", "/tmp/history.json"
        )


class TestDeleteCharStatsDailyDetailFrom:
    def test_dispatches(self):
        bridge = _build_bridge()

        bridge.deleteCharStatsDailyDetailFrom("2026-11-01", "2026-11-30")

        bridge._char_stats_adapter.deleteDailyDetail.assert_called_once_with(
            "2026-11-01", "2026-11-30"
        )
