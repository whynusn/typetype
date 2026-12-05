"""ADR-574：bridge.py 分段二（行 508–1024）剩余单点盲区目标测试。

范围：_connect_upload_signals + _on_config_updated +
_connect_ai_text_signals + _on_ai_text_chunk/_generated/_failed +
_connect_font_signals + _on_trainer_segment_loaded/_load_failed +
_on_local_article_segment_loaded/_load_failed +
_on_wenlai_config_changed + _on_wenlai_load_failed +
_connect_update_signals + _on_update_check_finished + checkForUpdate +
downloadAndInstallUpdate + dismissUpdate + openLibraryModel +
currentVersion + updateAvailable + updateVersion +
trigger_auto_update_check + on_key_received 导航键分支。

夹具：Bridge.__new__ + QObject.__init__ 补 C++ 初始化（同
test_adr573_src_gaps.py；只 __new__ 不初始化时信号连接报
"Signal source has been deleted"）；adapters 一律 MagicMock，行为属性
逐则显式赋值（MagicMock 默认返回值 truthy，不可依赖）。
"""

import sys

from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QObject

from src.backend.ports.key_codes import KeyCodes
from src.backend.presentation.bridge import Bridge
from src.backend.version import APP_VERSION


def _build_bridge(**attrs):
    bridge = Bridge.__new__(Bridge)
    QObject.__init__(bridge)
    bridge._typing_adapter = MagicMock()
    bridge._typing_adapter.is_started = False
    bridge._typing_adapter.text_read_only = False
    bridge._text_adapter = MagicMock()
    bridge._upload_text_adapter = None
    bridge._ai_text_adapter = None
    bridge._font_adapter = None
    bridge._trainer_adapter = None
    bridge._local_article_adapter = None
    bridge._update_adapter = None
    bridge._coordinator = MagicMock()
    bridge._coordinator.request_state = "idle"
    bridge._coordinator.current_request_source = ""
    bridge._open_library_model = object()
    bridge._update_available = False
    bridge._update_version = ""
    bridge._lower_pane_focused = False
    bridge._pending_restored_progress = None
    bridge._pending_restore_key = ""
    bridge._slice_progress_usecase = None
    bridge._ai_stream_text = ""
    for key, value in attrs.items():
        setattr(bridge, key, value)
    return bridge


class TestConnectUploadSignals:
    def test_adapter_present_connects_both(self):
        bridge = _build_bridge(_upload_text_adapter=MagicMock())

        bridge._connect_upload_signals()

        bridge._upload_text_adapter.uploadFinished.connect.assert_called_once_with(
            bridge.uploadResult.emit
        )
        bridge._upload_text_adapter.configUpdated.connect.assert_called_once_with(
            bridge._on_config_updated
        )

    def test_adapter_none_is_silent(self):
        bridge = _build_bridge(_upload_text_adapter=None)

        bridge._connect_upload_signals()


class TestOnConfigUpdated:
    def test_refreshes_runtime_config_and_emits_both(self):
        bridge = _build_bridge()
        options: list[None] = []
        keys: list[None] = []
        bridge.textSourceOptionsChanged.connect(lambda: options.append(None))
        bridge.defaultTextSourceKeyChanged.connect(lambda: keys.append(None))

        bridge._on_config_updated()

        bridge._text_adapter.refresh_runtime_config.assert_called_once_with()
        assert len(options) == 1
        assert len(keys) == 1


class TestConnectAiTextSignals:
    def test_adapter_present_connects_all_five(self):
        bridge = _build_bridge(_ai_text_adapter=MagicMock())

        bridge._connect_ai_text_signals()

        adapter = bridge._ai_text_adapter
        adapter.textChunk.connect.assert_called_once_with(bridge._on_ai_text_chunk)
        adapter.textGenerated.connect.assert_called_once_with(
            bridge._on_ai_text_generated
        )
        adapter.generationFailed.connect.assert_called_once_with(
            bridge._on_ai_text_failed
        )
        adapter.loadingChanged.connect.assert_called_once_with(
            bridge.aiTextLoadingChanged.emit
        )
        adapter.configChanged.connect.assert_called_once_with(
            bridge.aiConfigChanged.emit
        )

    def test_adapter_none_is_silent(self):
        bridge = _build_bridge(_ai_text_adapter=None)

        bridge._connect_ai_text_signals()


class TestOnAiTextChunk:
    def test_first_chunk_emits_it(self):
        bridge = _build_bridge()
        received: list[str] = []
        bridge.aiTextPartial.connect(received.append)

        bridge._on_ai_text_chunk("你好")

        assert received == ["你好"]
        assert bridge._ai_stream_text == "你好"

    def test_chunks_accumulate(self):
        bridge = _build_bridge(_ai_stream_text="你好")
        received: list[str] = []
        bridge.aiTextPartial.connect(received.append)

        bridge._on_ai_text_chunk("世界")

        assert received == ["你好世界"]
        assert bridge._ai_stream_text == "你好世界"


class TestOnAiTextGenerated:
    def test_resets_stream_and_loads_via_ai_recommend(self):
        bridge = _build_bridge(_ai_stream_text="半截")
        bridge.loadFullText = MagicMock()

        bridge._on_ai_text_generated("全文", "标题")

        assert bridge._ai_stream_text == ""
        bridge.loadFullText.assert_called_once_with("全文", "ai_recommend", "标题")

    def test_next_chunk_after_generated_starts_fresh(self):
        bridge = _build_bridge(_ai_stream_text="旧")
        bridge.loadFullText = MagicMock()
        received: list[str] = []
        bridge.aiTextPartial.connect(received.append)

        bridge._on_ai_text_generated("全文", "标题")
        bridge._on_ai_text_chunk("新")

        assert received == ["新"]


class TestOnAiTextFailed:
    def test_resets_stream_and_emits_message(self):
        bridge = _build_bridge(_ai_stream_text="半截")
        received: list[str] = []
        bridge.aiTextFailed.connect(received.append)

        bridge._on_ai_text_failed("网络超时")

        assert bridge._ai_stream_text == ""
        assert received == ["网络超时"]


class TestConnectFontSignals:
    def test_adapter_present_connects_all_four(self):
        bridge = _build_bridge(_font_adapter=MagicMock())

        bridge._connect_font_signals()

        adapter = bridge._font_adapter
        adapter.fontsLoaded.connect.assert_called_once_with(bridge.fontsLoaded.emit)
        adapter.fontsLoadFailed.connect.assert_called_once_with(
            bridge.fontsLoadFailed.emit
        )
        adapter.fontAdded.connect.assert_called_once_with(bridge.fontAdded.emit)
        adapter.fontRemoved.connect.assert_called_once_with(bridge.fontRemoved.emit)

    def test_adapter_none_is_silent(self):
        bridge = _build_bridge(_font_adapter=None)

        bridge._connect_font_signals()


class TestOnTrainerSegmentLoaded:
    def test_stale_request_returns_without_completing(self):
        bridge = _build_bridge()
        bridge._coordinator.is_current_request.return_value = False

        bridge._on_trainer_segment_loaded({"index": 2, "trainerId": "t1"})

        bridge._coordinator.is_current_request.assert_called_once_with(
            "trainer", "t1", 2
        )
        bridge._coordinator.complete_request.assert_not_called()
        bridge._coordinator.on_trainer_segment_loaded.assert_not_called()

    def test_current_request_completes_and_delegates(self):
        bridge = _build_bridge(_pending_restored_progress={"current_slice": 1})
        bridge._coordinator.is_current_request.return_value = True
        payload = {"index": 2, "trainerId": "t1"}

        bridge._on_trainer_segment_loaded(payload)

        bridge._coordinator.complete_request.assert_called_once_with()
        bridge._coordinator.on_trainer_segment_loaded.assert_called_once_with(
            payload, bridge
        )
        bridge._typing_adapter.restore_slice_progress.assert_called_once_with(
            {"current_slice": 1}
        )
        assert bridge._pending_restored_progress is None

    def test_missing_index_passes_none(self):
        bridge = _build_bridge()
        bridge._coordinator.is_current_request.return_value = True

        bridge._on_trainer_segment_loaded({"trainerId": "t9"})

        bridge._coordinator.is_current_request.assert_called_once_with(
            "trainer", "t9", None
        )


class TestOnTrainerSegmentLoadFailed:
    def test_idle_request_returns_without_failing(self):
        bridge = _build_bridge()
        bridge._coordinator.request_state = "idle"
        bridge._coordinator.current_request_source = "trainer"
        received: list[str] = []
        bridge.trainerSegmentLoadFailed.connect(received.append)

        bridge._on_trainer_segment_load_failed("boom")

        bridge._coordinator.fail_request.assert_not_called()
        assert received == []

    def test_active_request_from_other_source_returns(self):
        bridge = _build_bridge()
        bridge._coordinator.request_state = "active"
        bridge._coordinator.current_request_source = "local"
        received: list[str] = []
        bridge.trainerSegmentLoadFailed.connect(received.append)

        bridge._on_trainer_segment_load_failed("boom")

        bridge._coordinator.fail_request.assert_not_called()
        assert received == []

    def test_active_trainer_request_fails_and_emits(self):
        bridge = _build_bridge(_pending_restored_progress={"current_slice": 1})
        bridge._coordinator.request_state = "active"
        bridge._coordinator.current_request_source = "trainer"
        received: list[str] = []
        bridge.trainerSegmentLoadFailed.connect(received.append)

        bridge._on_trainer_segment_load_failed("boom")

        bridge._coordinator.fail_request.assert_called_once_with()
        assert bridge._pending_restored_progress is None
        assert received == ["boom"]


class TestOnLocalArticleSegmentLoaded:
    def test_stale_request_returns_without_completing(self):
        bridge = _build_bridge()
        bridge._coordinator.is_current_request.return_value = False

        bridge._on_local_article_segment_loaded({"index": 1, "articleId": "a1"})

        bridge._coordinator.is_current_request.assert_called_once_with("local", "a1", 1)
        bridge._coordinator.complete_request.assert_not_called()
        bridge._coordinator.on_local_article_segment_loaded.assert_not_called()

    def test_current_request_completes_and_delegates(self):
        bridge = _build_bridge(_pending_restored_progress={"current_slice": 2})
        bridge._coordinator.is_current_request.return_value = True
        payload = {"index": 1, "articleId": "a1"}

        bridge._on_local_article_segment_loaded(payload)

        bridge._coordinator.complete_request.assert_called_once_with()
        bridge._coordinator.on_local_article_segment_loaded.assert_called_once_with(
            payload, bridge
        )
        bridge._typing_adapter.restore_slice_progress.assert_called_once_with(
            {"current_slice": 2}
        )
        assert bridge._pending_restored_progress is None


class TestOnLocalArticleSegmentLoadFailed:
    def test_idle_request_returns_without_failing(self):
        bridge = _build_bridge()
        bridge._coordinator.request_state = "idle"
        bridge._coordinator.current_request_source = "local"
        received: list[str] = []
        bridge.localArticleSegmentLoadFailed.connect(received.append)

        bridge._on_local_article_segment_load_failed("boom")

        bridge._coordinator.fail_request.assert_not_called()
        assert received == []

    def test_active_request_from_other_source_returns(self):
        bridge = _build_bridge()
        bridge._coordinator.request_state = "active"
        bridge._coordinator.current_request_source = "trainer"
        received: list[str] = []
        bridge.localArticleSegmentLoadFailed.connect(received.append)

        bridge._on_local_article_segment_load_failed("boom")

        bridge._coordinator.fail_request.assert_not_called()
        assert received == []

    def test_active_local_request_fails_and_emits(self):
        bridge = _build_bridge(_pending_restored_progress={"current_slice": 2})
        bridge._coordinator.request_state = "active"
        bridge._coordinator.current_request_source = "local"
        received: list[str] = []
        bridge.localArticleSegmentLoadFailed.connect(received.append)

        bridge._on_local_article_segment_load_failed("boom")

        bridge._coordinator.fail_request.assert_called_once_with()
        assert bridge._pending_restored_progress is None
        assert received == ["boom"]


class TestOnWenlaiConfigChanged:
    def test_emits_all_three(self):
        bridge = _build_bridge()
        config: list[None] = []
        label: list[None] = []
        title: list[None] = []
        bridge.wenlaiConfigChanged.connect(lambda: config.append(None))
        bridge.wenlaiSegmentLabelChanged.connect(lambda: label.append(None))
        bridge.windowTitleChanged.connect(lambda: title.append(None))

        bridge._on_wenlai_config_changed()

        assert len(config) == 1
        assert len(label) == 1
        assert len(title) == 1


class TestOnWenlaiLoadFailed:
    def test_clears_pending_score_text_and_emits(self):
        bridge = _build_bridge()
        bridge._coordinator.pending_wenlai_score_text = "60字/分"
        received: list[str] = []
        bridge.wenlaiLoadFailed.connect(received.append)

        bridge._on_wenlai_load_failed("oops")

        assert bridge._coordinator.pending_wenlai_score_text == ""
        assert received == ["oops"]


class TestConnectUpdateSignals:
    def test_adapter_present_connects_all_three(self):
        bridge = _build_bridge(_update_adapter=MagicMock())

        bridge._connect_update_signals()

        adapter = bridge._update_adapter
        adapter.checkFinished.connect.assert_called_once_with(
            bridge._on_update_check_finished
        )
        adapter.downloadProgress.connect.assert_called_once_with(
            bridge.updateDownloadProgress.emit
        )
        adapter.statusChanged.connect.assert_called_once_with(
            bridge.updateStatusChanged.emit
        )

    def test_adapter_none_is_silent(self):
        bridge = _build_bridge(_update_adapter=None)

        bridge._connect_update_signals()


class TestOnUpdateCheckFinished:
    def test_available_keeps_version(self):
        bridge = _build_bridge()
        received: list[tuple] = []
        bridge.updateCheckFinished.connect(lambda a, v, e: received.append((a, v, e)))

        bridge._on_update_check_finished(True, "2.0.0", "")

        assert bridge._update_available is True
        assert bridge._update_version == "2.0.0"
        assert received == [(True, "2.0.0", "")]

    def test_unavailable_clears_version_but_emits_args(self):
        bridge = _build_bridge(_update_version="9.9.9")
        received: list[tuple] = []
        bridge.updateCheckFinished.connect(lambda a, v, e: received.append((a, v, e)))

        bridge._on_update_check_finished(False, "2.0.0", "net err")

        assert bridge._update_available is False
        assert bridge._update_version == ""
        assert received == [(False, "2.0.0", "net err")]


class TestCheckForUpdate:
    def test_adapter_present_checks_now(self):
        bridge = _build_bridge(_update_adapter=MagicMock())

        bridge.checkForUpdate()

        bridge._update_adapter.check_now.assert_called_once_with()

    def test_adapter_none_is_silent(self):
        bridge = _build_bridge(_update_adapter=None)

        bridge.checkForUpdate()


class TestDownloadAndInstallUpdate:
    def test_adapter_present_downloads_version(self):
        bridge = _build_bridge(_update_adapter=MagicMock())

        bridge.downloadAndInstallUpdate("1.2.3")

        bridge._update_adapter.download_and_install.assert_called_once_with("1.2.3")

    def test_adapter_none_is_silent(self):
        bridge = _build_bridge(_update_adapter=None)

        bridge.downloadAndInstallUpdate("1.2.3")


class TestDismissUpdate:
    def test_adapter_present_clears_dismisses_and_emits(self):
        bridge = _build_bridge(
            _update_adapter=MagicMock(), _update_available=True, _update_version="3.0"
        )
        received: list[str] = []
        bridge.updateStatusChanged.connect(received.append)

        bridge.dismissUpdate()

        assert bridge._update_available is False
        assert bridge._update_version == ""
        bridge._update_adapter.dismiss.assert_called_once_with()
        assert received == [""]

    def test_adapter_none_still_clears_and_emits(self):
        bridge = _build_bridge(
            _update_adapter=None, _update_available=True, _update_version="3.0"
        )
        received: list[str] = []
        bridge.updateStatusChanged.connect(received.append)

        bridge.dismissUpdate()

        assert bridge._update_available is False
        assert bridge._update_version == ""
        assert received == [""]


class TestOpenLibraryModel:
    def test_returns_injected_model(self):
        model = object()
        bridge = _build_bridge(_open_library_model=model)

        assert bridge.openLibraryModel is model


class TestCurrentVersion:
    def test_adapter_present_returns_adapter_version(self):
        bridge = _build_bridge(_update_adapter=MagicMock())
        bridge._update_adapter.current_version = "4.5.6"

        assert bridge.currentVersion == "4.5.6"

    def test_adapter_none_returns_app_version(self):
        bridge = _build_bridge(_update_adapter=None)

        assert bridge.currentVersion == str(APP_VERSION)

    def test_adapter_none_and_import_fails_returns_fallback(
        self, monkeypatch: pytest.MonkeyPatch
    ):
        bridge = _build_bridge(_update_adapter=None)
        monkeypatch.setitem(sys.modules, "src.backend.version", None)

        assert bridge.currentVersion == "0.1.0"


class TestUpdateProperties:
    def test_update_available_reflects_flag(self):
        bridge = _build_bridge(_update_available=True)

        assert bridge.updateAvailable is True

    def test_update_version_reflects_flag(self):
        bridge = _build_bridge(_update_version="2.0.0")

        assert bridge.updateVersion == "2.0.0"


class TestTriggerAutoUpdateCheck:
    def test_adapter_present_starts_auto_check(self):
        bridge = _build_bridge(_update_adapter=MagicMock())

        bridge.trigger_auto_update_check()

        bridge._update_adapter.start_auto_check.assert_called_once_with()

    def test_adapter_none_is_silent(self):
        bridge = _build_bridge(_update_adapter=None)

        bridge.trigger_auto_update_check()


class TestOnKeyReceivedNavigation:
    def test_evdev_navigation_key_is_ignored(self):
        bridge = _build_bridge(_lower_pane_focused=True)

        bridge.on_key_received(KeyCodes.EVDEV_LEFT, "kbd0")

        bridge._typing_adapter.handleStartStatus.assert_not_called()
        bridge._typing_adapter.handlePressed.assert_not_called()

    def test_macos_navigation_key_is_ignored(self):
        bridge = _build_bridge(_lower_pane_focused=True)

        bridge.on_key_received(KeyCodes.MACOS_LEFT_ARROW, "kbd0")

        bridge._typing_adapter.handleStartStatus.assert_not_called()
        bridge._typing_adapter.handlePressed.assert_not_called()
