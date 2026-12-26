"""ADR-577：bridge.py 分段五薄弱字 + 快照 Slot 段（行 1499–1693）剩余单点盲区目标测试。

范围：loadWeakChars / getWeakPracticeParams / setWeakPracticeParams /
generateWeakPractice / importCharStatsSnapshot / importCharStatsSnapshotFrom /
restoreCharStatsSnapshot / previewRestoreCharStatsSnapshotFrom /
restoreCharStatsSnapshotFrom；另锁 exportCharStatsSnapshotTo 的 delta 透传
契约（该槽本体已由 test_adr459 经对话框路径覆盖，本轮只补直接调用契约）。
exportCharStatsSnapshot 本体已由 test_adr459 用假对话框覆盖，不重复。

夹具：Bridge.__new__ + QObject.__init__ 补 C++ 初始化（同
test_adr573/574/575/576_src_gaps.py）；adapters 一律 MagicMock，行为属性
逐则显式赋值（MagicMock 默认返回值 truthy，不可依赖）；Qt @Slot
直接调用；对话框槽用 _FakeFileDialog 隔离真实 QFileDialog（同
test_adr459_char_stats_worker.py 手法，exec 返回值与选文件由类属性控制）。
"""

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from PySide6.QtCore import QObject

from src.backend.config.runtime_config import WeakPracticeConfig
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

    class FileMode:
        ExistingFile = 0
        ExistingFiles = 1  # ADR-862 文本/快照对话框多选

    def setFileMode(self, *_args) -> None:
        pass

    def setNameFilter(self, *_args) -> None:
        pass

    def setWindowTitle(self, *_args) -> None:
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


class TestLoadWeakChars:
    def test_defaults(self):
        bridge = _build_bridge()

        bridge.loadWeakChars()

        bridge._char_stats_adapter.loadWeakChars.assert_called_once_with(
            n=10, sort_mode="error_rate", weights=None
        )

    def test_custom_n_sort_weights_passthrough(self):
        bridge = _build_bridge()
        weights = {"error_rate": 0.7, "total_count": 0.3}

        bridge.loadWeakChars(5, "error_count", weights)

        bridge._char_stats_adapter.loadWeakChars.assert_called_once_with(
            n=5, sort_mode="error_count", weights=weights
        )

    def test_empty_weights_becomes_none(self):
        bridge = _build_bridge()

        bridge.loadWeakChars(10, "error_rate", {})

        bridge._char_stats_adapter.loadWeakChars.assert_called_once_with(
            n=10, sort_mode="error_rate", weights=None
        )

    def test_positional_n_only(self):
        bridge = _build_bridge()

        bridge.loadWeakChars(3)

        bridge._char_stats_adapter.loadWeakChars.assert_called_once_with(
            n=3, sort_mode="error_rate", weights=None
        )


class TestGetWeakPracticeParams:
    def test_runtime_config_none_returns_defaults(self):
        bridge = _build_bridge()
        bridge._text_adapter.runtime_config = None

        assert bridge.getWeakPracticeParams() == {
            "charCount": 10,
            "repetitionsPerChar": 5,
            "lineLength": 20,
            "seed": -1,
            "weightedRepetitions": False,
        }

    def test_weak_practice_none_returns_defaults(self):
        bridge = _build_bridge()
        runtime_config = MagicMock()
        runtime_config.weak_practice = None
        bridge._text_adapter.runtime_config = runtime_config

        assert bridge.getWeakPracticeParams() == {
            "charCount": 10,
            "repetitionsPerChar": 5,
            "lineLength": 20,
            "seed": -1,
            "weightedRepetitions": False,
        }

    def test_weak_practice_present_maps_fields(self):
        bridge = _build_bridge()
        runtime_config = MagicMock()
        runtime_config.weak_practice = WeakPracticeConfig(
            char_count=12,
            repetitions_per_char=3,
            line_length=40,
            seed=7,
            weighted_repetitions=True,
        )
        bridge._text_adapter.runtime_config = runtime_config

        assert bridge.getWeakPracticeParams() == {
            "charCount": 12,
            "repetitionsPerChar": 3,
            "lineLength": 40,
            "seed": 7,
            "weightedRepetitions": True,
        }


class TestSetWeakPracticeParams:
    def test_runtime_config_none_is_noop(self):
        bridge = _build_bridge()
        bridge._text_adapter.runtime_config = None

        # runtime_config 为 None 时直接返回：不抛错、不写盘（无写方法可断言，
        #  early-return 本身即契约；写路径由其余各则锁定）。
        assert bridge.setWeakPracticeParams(20, 3, 30) is None

    def test_three_params_keep_seed_and_weighted(self):
        bridge = _build_bridge()
        runtime_config = MagicMock()
        bridge._text_adapter.runtime_config = runtime_config

        bridge.setWeakPracticeParams(20, 3, 30)

        runtime_config.update_weak_practice_config.assert_called_once_with(
            char_count=20, repetitions_per_char=3, line_length=30
        )

    def test_four_params_writes_seed(self):
        bridge = _build_bridge()
        runtime_config = MagicMock()
        bridge._text_adapter.runtime_config = runtime_config

        bridge.setWeakPracticeParams(20, 3, 30, 42)

        runtime_config.update_weak_practice_config.assert_called_once_with(
            char_count=20, repetitions_per_char=3, line_length=30, seed=42
        )

    def test_seed_zero_is_written(self):
        bridge = _build_bridge()
        runtime_config = MagicMock()
        bridge._text_adapter.runtime_config = runtime_config

        bridge.setWeakPracticeParams(20, 3, 30, 0)

        runtime_config.update_weak_practice_config.assert_called_once_with(
            char_count=20, repetitions_per_char=3, line_length=30, seed=0
        )

    def test_five_params_writes_weighted_true(self):
        bridge = _build_bridge()
        runtime_config = MagicMock()
        bridge._text_adapter.runtime_config = runtime_config

        bridge.setWeakPracticeParams(20, 3, 30, 42, True)

        runtime_config.update_weak_practice_config.assert_called_once_with(
            char_count=20,
            repetitions_per_char=3,
            line_length=30,
            seed=42,
            weighted_repetitions=True,
        )

    def test_five_params_weighted_false_is_written(self):
        bridge = _build_bridge()
        runtime_config = MagicMock()
        bridge._text_adapter.runtime_config = runtime_config

        bridge.setWeakPracticeParams(20, 3, 30, None, False)

        runtime_config.update_weak_practice_config.assert_called_once_with(
            char_count=20,
            repetitions_per_char=3,
            line_length=30,
            weighted_repetitions=False,
        )


class TestGenerateWeakPractice:
    def test_defaults_seed_none(self):
        bridge = _build_bridge()

        bridge.generateWeakPractice()

        bridge._char_stats_adapter.generateWeakPractice.assert_called_once_with(
            n=10,
            sort_mode="error_rate",
            weights=None,
            repetitions=5,
            line_length=20,
            seed=None,
            weighted_repetitions=False,
        )

    def test_seed_minus_one_becomes_none(self):
        bridge = _build_bridge()

        bridge.generateWeakPractice(seed=-1)

        assert (
            bridge._char_stats_adapter.generateWeakPractice.call_args.kwargs["seed"]
            is None
        )

    def test_seed_negative_becomes_none(self):
        bridge = _build_bridge()

        bridge.generateWeakPractice(seed=-5)

        assert (
            bridge._char_stats_adapter.generateWeakPractice.call_args.kwargs["seed"]
            is None
        )

    def test_seed_zero_kept(self):
        bridge = _build_bridge()

        bridge.generateWeakPractice(seed=0)

        assert (
            bridge._char_stats_adapter.generateWeakPractice.call_args.kwargs["seed"]
            == 0
        )

    def test_seed_positive_kept(self):
        bridge = _build_bridge()

        bridge.generateWeakPractice(seed=7)

        assert (
            bridge._char_stats_adapter.generateWeakPractice.call_args.kwargs["seed"]
            == 7
        )

    def test_seed_string_becomes_none(self):
        bridge = _build_bridge()

        bridge.generateWeakPractice(seed="3")

        assert (
            bridge._char_stats_adapter.generateWeakPractice.call_args.kwargs["seed"]
            is None
        )

    def test_seed_float_becomes_none(self):
        bridge = _build_bridge()

        bridge.generateWeakPractice(seed=3.5)

        assert (
            bridge._char_stats_adapter.generateWeakPractice.call_args.kwargs["seed"]
            is None
        )

    def test_weights_dict_passthrough_empty_dict_becomes_none(self):
        bridge = _build_bridge()
        weights = {"error_rate": 0.6}

        bridge.generateWeakPractice(weights=weights)

        assert (
            bridge._char_stats_adapter.generateWeakPractice.call_args.kwargs["weights"]
            is weights
        )

        bridge._char_stats_adapter.generateWeakPractice.reset_mock()
        bridge.generateWeakPractice(weights={})

        assert (
            bridge._char_stats_adapter.generateWeakPractice.call_args.kwargs["weights"]
            is None
        )

    def test_weighted_repetitions_bool_coerced(self):
        bridge = _build_bridge()

        bridge.generateWeakPractice(weighted_repetitions=1)

        assert (
            bridge._char_stats_adapter.generateWeakPractice.call_args.kwargs[
                "weighted_repetitions"
            ]
            is True
        )

        bridge._char_stats_adapter.generateWeakPractice.reset_mock()
        bridge.generateWeakPractice(weighted_repetitions=0)

        assert (
            bridge._char_stats_adapter.generateWeakPractice.call_args.kwargs[
                "weighted_repetitions"
            ]
            is False
        )

    def test_full_custom_call(self):
        bridge = _build_bridge()
        weights = {"error_count": 1.0}

        bridge.generateWeakPractice(8, "weighted", weights, 4, 25, 9, True)

        bridge._char_stats_adapter.generateWeakPractice.assert_called_once_with(
            n=8,
            sort_mode="weighted",
            weights=weights,
            repetitions=4,
            line_length=25,
            seed=9,
            weighted_repetitions=True,
        )


class TestImportCharStatsSnapshotDialog:
    def test_accepted_file_dispatches_dry_run_false(self):
        bridge = _build_bridge()
        _FakeFileDialog.accepted = True
        _FakeFileDialog.files = ["/tmp/snap.json"]

        assert bridge.importCharStatsSnapshot(False) is True

        bridge._char_stats_adapter.importSnapshot.assert_called_once_with(
            Path("/tmp/snap.json").absolute().as_posix(), False
        )

    def test_accepted_file_dispatches_dry_run_true(self):
        bridge = _build_bridge()
        _FakeFileDialog.accepted = True
        _FakeFileDialog.files = ["/tmp/snap.json"]

        assert bridge.importCharStatsSnapshot(True) is True

        bridge._char_stats_adapter.importSnapshot.assert_called_once_with(
            Path("/tmp/snap.json").absolute().as_posix(), True
        )

    def test_cancelled_returns_false_without_dispatch(self):
        bridge = _build_bridge()
        _FakeFileDialog.accepted = False
        _FakeFileDialog.files = ["/tmp/snap.json"]

        assert bridge.importCharStatsSnapshot(False) is False

        bridge._char_stats_adapter.importSnapshot.assert_not_called()

    def test_accepted_no_file_returns_false_without_dispatch(self):
        bridge = _build_bridge()
        _FakeFileDialog.accepted = True
        _FakeFileDialog.files = []

        assert bridge.importCharStatsSnapshot(False) is False

        bridge._char_stats_adapter.importSnapshot.assert_not_called()


class TestImportCharStatsSnapshotFrom:
    def test_default_dry_run_false(self):
        bridge = _build_bridge()

        bridge.importCharStatsSnapshotFrom("/tmp/snap.json")

        bridge._char_stats_adapter.importSnapshot.assert_called_once_with(
            "/tmp/snap.json", False
        )

    def test_dry_run_true(self):
        bridge = _build_bridge()

        bridge.importCharStatsSnapshotFrom("/tmp/snap.json", True)

        bridge._char_stats_adapter.importSnapshot.assert_called_once_with(
            "/tmp/snap.json", True
        )


class TestRestoreCharStatsSnapshotDialog:
    def test_accepted_file_dispatches_preview(self):
        bridge = _build_bridge()
        _FakeFileDialog.accepted = True
        _FakeFileDialog.files = ["/tmp/snap.json"]

        assert bridge.restoreCharStatsSnapshot() is True

        bridge._char_stats_adapter.previewRestoreSnapshot.assert_called_once_with(
            "/tmp/snap.json"
        )

    def test_cancelled_returns_false_without_dispatch(self):
        bridge = _build_bridge()
        _FakeFileDialog.accepted = False
        _FakeFileDialog.files = ["/tmp/snap.json"]

        assert bridge.restoreCharStatsSnapshot() is False

        bridge._char_stats_adapter.previewRestoreSnapshot.assert_not_called()

    def test_accepted_no_file_returns_false_without_dispatch(self):
        bridge = _build_bridge()
        _FakeFileDialog.accepted = True
        _FakeFileDialog.files = []

        assert bridge.restoreCharStatsSnapshot() is False

        bridge._char_stats_adapter.previewRestoreSnapshot.assert_not_called()


class TestPreviewAndRestoreFrom:
    def test_preview_restore_from_delegates(self):
        bridge = _build_bridge()

        bridge.previewRestoreCharStatsSnapshotFrom("/tmp/snap.json")

        bridge._char_stats_adapter.previewRestoreSnapshot.assert_called_once_with(
            "/tmp/snap.json"
        )

    def test_restore_from_default_empty_backup(self):
        bridge = _build_bridge()

        bridge.restoreCharStatsSnapshotFrom("/tmp/snap.json")

        bridge._char_stats_adapter.restoreSnapshot.assert_called_once_with(
            "/tmp/snap.json", ""
        )

    def test_restore_from_with_backup(self):
        bridge = _build_bridge()

        bridge.restoreCharStatsSnapshotFrom("/tmp/snap.json", "/tmp/backup.json")

        bridge._char_stats_adapter.restoreSnapshot.assert_called_once_with(
            "/tmp/snap.json", "/tmp/backup.json"
        )


class TestExportCharStatsSnapshotToContract:
    def test_default_delta_false(self):
        bridge = _build_bridge()

        bridge.exportCharStatsSnapshotTo("/tmp/out.json")

        bridge._char_stats_adapter.exportSnapshot.assert_called_once_with(
            "/tmp/out.json", False
        )

    def test_delta_true(self):
        bridge = _build_bridge()

        bridge.exportCharStatsSnapshotTo("/tmp/out.json", True)

        bridge._char_stats_adapter.exportSnapshot.assert_called_once_with(
            "/tmp/out.json", True
        )
