"""ADR-576：bridge.py 分段四 Slot 段（行 1295–1497）剩余单点盲区目标测试。

范围：打字输入 Slot（handlePinyin / handlePressed / toggleTypingPause /
pauseTypingFromWindowDeactivate / accumulateCorrection / accumulateBackspace /
setLowerPaneFocused / handleCommittedText / handleLoadedText /
handleTextLoadFailed）+ setTextTitle / setTextId + 载文 Slot（loadFullText /
requestLoadText / loadTextFromClipboard）+ 上传 Slot（uploadText /
uploadTextFromFile）+ 起始/光标 Slot（handleStartStatus / isStart /
isReadOnly / getCursorPos / setCursorPos）+ 成绩 Slot（getScoreMessage /
getScorePlainText / getScoreTextOptions / isScoreTextItemEnabled /
setScoreTextItemEnabled / scoreTextSlowCharsLimit /
setScoreTextSlowCharsLimit / copyScoreMessage）。

夹具：Bridge.__new__ + QObject.__init__ 补 C++ 初始化（同
test_adr573/574/575_src_gaps.py）；adapters 一律 MagicMock，行为属性
逐则显式赋值（MagicMock 默认返回值 truthy，不可依赖）；Qt @Slot
直接调用；信号用 spy 列表接；_copy_text_to_clipboard 换成列表
append 记录（同 test_backend.py 做法）。
"""

from unittest.mock import MagicMock

from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge
from src.backend.presentation.text_load_coordinator import TextLoadCoordinator


def _build_bridge(**attrs):
    bridge = Bridge.__new__(Bridge)
    QObject.__init__(bridge)
    bridge._typing_adapter = MagicMock()
    bridge._typing_adapter.is_started = False
    bridge._typing_adapter.text_read_only = False
    bridge._typing_adapter.is_slice_mode.return_value = False
    bridge._typing_adapter.slice_index = 0
    bridge._typing_adapter.slice_total = 0
    bridge._typing_adapter.cursor_position = 0
    bridge._typing_adapter.get_score_message.return_value = ""
    bridge._typing_adapter.get_score_plain_text.return_value = ""
    bridge._typing_adapter.get_score_text_options.return_value = []
    bridge._typing_adapter.is_score_text_item_enabled.return_value = False
    bridge._typing_adapter.get_score_text_slow_chars_limit.return_value = 0
    bridge._text_adapter = MagicMock()
    bridge._text_adapter.segment_no = ""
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
    bridge._clipboard_calls = []
    bridge._copy_text_to_clipboard = bridge._clipboard_calls.append
    for key, value in attrs.items():
        setattr(bridge, key, value)
    return bridge


def _spy(signal):
    events = []
    signal.connect(lambda *args: events.append(args))
    return events


class TestSimpleDelegatingSlots:
    def test_handle_pinyin_is_noop(self):
        bridge = _build_bridge()

        bridge.handlePinyin("ni")

        bridge._typing_adapter.handlePressed.assert_not_called()

    def test_handle_pressed_delegates(self):
        bridge = _build_bridge()

        bridge.handlePressed()

        bridge._typing_adapter.handlePressed.assert_called_once_with()

    def test_toggle_typing_pause_true(self):
        bridge = _build_bridge()
        bridge._typing_adapter.toggleTypingPause.return_value = True

        assert bridge.toggleTypingPause() is True

    def test_toggle_typing_pause_false(self):
        bridge = _build_bridge()
        bridge._typing_adapter.toggleTypingPause.return_value = False

        assert bridge.toggleTypingPause() is False

    def test_pause_typing_from_window_deactivate_true(self):
        bridge = _build_bridge()
        bridge._typing_adapter.pauseTyping.return_value = True

        assert bridge.pauseTypingFromWindowDeactivate() is True

    def test_pause_typing_from_window_deactivate_false(self):
        bridge = _build_bridge()
        bridge._typing_adapter.pauseTyping.return_value = False

        assert bridge.pauseTypingFromWindowDeactivate() is False

    def test_accumulate_correction_delegates(self):
        bridge = _build_bridge()

        bridge.accumulateCorrection()

        bridge._typing_adapter.handleCorrection.assert_called_once_with()

    def test_accumulate_backspace_delegates(self):
        bridge = _build_bridge()

        bridge.accumulateBackspace()

        bridge._typing_adapter.handleBackspace.assert_called_once_with()

    def test_set_lower_pane_focused_true(self):
        bridge = _build_bridge()

        bridge.setLowerPaneFocused(True)

        assert bridge._lower_pane_focused is True

    def test_set_lower_pane_focused_false(self):
        bridge = _build_bridge()
        bridge._lower_pane_focused = True

        bridge.setLowerPaneFocused(False)

        assert bridge._lower_pane_focused is False

    def test_handle_committed_text_delegates(self):
        bridge = _build_bridge()

        bridge.handleCommittedText("你好", 2)

        bridge._typing_adapter.handleCommittedText.assert_called_once_with("你好", 2)

    def test_handle_loaded_text_with_text(self):
        bridge = _build_bridge()
        doc = MagicMock()

        bridge.handleLoadedText(doc, "全文")

        bridge._typing_adapter.handleLoadedText.assert_called_once_with(doc, "全文")

    def test_handle_loaded_text_default_text(self):
        bridge = _build_bridge()
        doc = MagicMock()

        bridge.handleLoadedText(doc)

        bridge._typing_adapter.handleLoadedText.assert_called_once_with(doc, "")

    def test_handle_text_load_failed_delegates(self):
        bridge = _build_bridge()

        bridge.handleTextLoadFailed()

        bridge._typing_adapter.handleLoadFailed.assert_called_once_with()

    def test_handle_start_status_true(self):
        bridge = _build_bridge()

        bridge.handleStartStatus(True)

        bridge._typing_adapter.handleStartStatus.assert_called_once_with(True)

    def test_handle_start_status_false(self):
        bridge = _build_bridge()

        bridge.handleStartStatus(False)

        bridge._typing_adapter.handleStartStatus.assert_called_once_with(False)


class TestSetTextTitleAndId:
    def test_set_text_title_emits_signals(self):
        bridge = _build_bridge()
        window_titles = _spy(bridge.windowTitleChanged)
        text_titles = _spy(bridge.textTitleChanged)

        bridge.setTextTitle("文章标题")

        bridge._typing_adapter.setTextTitle.assert_called_once_with("文章标题")
        assert window_titles == [()]
        assert text_titles == [()]

    def test_set_text_id_positive(self):
        bridge = _build_bridge()
        events = _spy(bridge.textIdChanged)

        bridge.setTextId(5)

        assert bridge._text_id == 5
        bridge._typing_adapter.setTextId.assert_called_once_with(5)
        assert events == [()]

    def test_set_text_id_zero_passes_none(self):
        bridge = _build_bridge()
        events = _spy(bridge.textIdChanged)

        bridge.setTextId(0)

        assert bridge._text_id == 0
        bridge._typing_adapter.setTextId.assert_called_once_with(None)
        assert events == [()]

    def test_set_text_id_negative_passes_none(self):
        bridge = _build_bridge()
        events = _spy(bridge.textIdChanged)

        bridge.setTextId(-3)

        # ADR-715：非法身份清洗为 0，不再驻留负数。
        assert bridge._text_id == 0
        bridge._typing_adapter.setTextId.assert_called_once_with(None)
        assert events == [()]


class TestLoadFullText:
    def test_empty_text_returns_early(self):
        bridge = _build_bridge()
        loaded = _spy(bridge.textLoaded)

        bridge.loadFullText("", "local", "标题", 0)

        bridge._coordinator.invalidate_request.assert_not_called()
        bridge._typing_adapter.prepare_for_text_load.assert_not_called()
        assert loaded == []
        assert bridge._clipboard_calls == []

    def test_full_text_with_title_and_id(self):
        bridge = _build_bridge()
        loaded = _spy(bridge.textLoaded)
        window_titles = _spy(bridge.windowTitleChanged)
        id_events = _spy(bridge.textIdChanged)

        bridge.loadFullText("你好世界", "local", "文章", 7)

        bridge._coordinator.invalidate_request.assert_called_once_with()
        bridge._typing_adapter.prepare_for_text_load.assert_called_once_with()
        bridge._typing_adapter.setup_custom_session.assert_called_once_with("local")
        bridge._typing_adapter.setTextTitle.assert_called_once_with("文章")
        assert bridge._text_id == 7
        bridge._typing_adapter.setTextId.assert_called_once_with(7)
        assert id_events == [()]
        assert window_titles == [()]
        assert bridge._clipboard_calls == [
            "文章 [段 7/1 4字]\n你好世界\n-----第7段-TypeType"
        ]
        assert loaded == [("你好世界", 7, "文章")]

    def test_full_text_defaults(self):
        bridge = _build_bridge()
        loaded = _spy(bridge.textLoaded)

        bridge.loadFullText("abc", "", "", 0)

        bridge._typing_adapter.setup_custom_session.assert_called_once_with("custom")
        bridge._typing_adapter.setTextTitle.assert_called_once_with("自定义文本")
        assert bridge._text_id == 0
        bridge._typing_adapter.setTextId.assert_not_called()
        assert bridge._clipboard_calls == [
            "自定义文本 [段 1/1 3字]\nabc\n-----第1段-TypeType"
        ]
        assert loaded == [("abc", -1, "自定义文本")]

    def test_full_text_slice_mode_exits_first(self):
        bridge = _build_bridge()
        bridge._typing_adapter.is_slice_mode.return_value = True
        bridge._progress_key_text = "旧key"
        loaded = _spy(bridge.textLoaded)

        bridge.loadFullText("abc", "local", "文章", 0)

        bridge._coordinator.exit_slice_mode.assert_called_once_with(bridge)
        assert bridge._progress_key_text == ""
        assert loaded == [("abc", -1, "文章")]

    def test_full_text_sender_empty_skips_clipboard(self, monkeypatch):
        bridge = _build_bridge()
        monkeypatch.setattr(
            TextLoadCoordinator,
            "_build_local_sender_content",
            lambda title, content, index=0, total=0: "",
        )
        loaded = _spy(bridge.textLoaded)

        bridge.loadFullText("abc", "local", "文章", 0)

        assert bridge._clipboard_calls == []
        assert loaded == [("abc", -1, "文章")]

    def test_full_text_clears_local_article_and_trainer(self):
        bridge = _build_bridge(
            _local_article_adapter=MagicMock(), _trainer_adapter=MagicMock()
        )

        bridge.loadFullText("abc", "local", "文章", 0)

        bridge._local_article_adapter.clear_active.assert_called_once_with()
        bridge._trainer_adapter.clear_active.assert_called_once_with()


class TestRequestLoadText:
    def test_request_load_text_standard(self):
        bridge = _build_bridge()

        bridge.requestLoadText("local")

        bridge._coordinator.invalidate_request.assert_called_once_with()
        bridge._typing_adapter.prepare_for_text_load.assert_called_once_with()
        bridge._coordinator.reset_session_for_standard_load.assert_called_once_with(
            bridge
        )
        assert bridge._coordinator.pending_standard_source_key == "local"
        bridge._text_adapter.requestLoadText.assert_called_once_with("local")

    def test_request_load_text_slice_mode_returns_early(self):
        bridge = _build_bridge()
        bridge._typing_adapter.is_slice_mode.return_value = True

        bridge.requestLoadText("local")

        bridge._coordinator.invalidate_request.assert_not_called()
        bridge._text_adapter.requestLoadText.assert_not_called()

    def test_request_load_text_clears_active_adapters(self):
        bridge = _build_bridge(
            _wenlai_adapter=MagicMock(),
            _local_article_adapter=MagicMock(),
            _trainer_adapter=MagicMock(),
        )

        bridge.requestLoadText("local")

        bridge._wenlai_adapter.clear_active.assert_called_once_with()
        bridge._local_article_adapter.clear_active.assert_called_once_with()
        bridge._trainer_adapter.clear_active.assert_called_once_with()


class TestLoadTextFromClipboard:
    def test_load_text_from_clipboard_standard(self):
        bridge = _build_bridge()

        bridge.loadTextFromClipboard()

        bridge._coordinator.invalidate_request.assert_called_once_with()
        bridge._typing_adapter.prepare_for_text_load.assert_called_once_with()
        assert bridge._coordinator.pending_standard_source_key == ""
        bridge._text_adapter.loadTextFromClipboard.assert_called_once_with()
        bridge._typing_adapter.setup_clipboard_session.assert_called_once_with()

    def test_load_text_from_clipboard_slice_mode_exits_first(self):
        bridge = _build_bridge()
        bridge._typing_adapter.is_slice_mode.return_value = True
        bridge._progress_key_text = "旧key"

        bridge.loadTextFromClipboard()

        bridge._coordinator.exit_slice_mode.assert_called_once_with(bridge)
        assert bridge._progress_key_text == ""
        bridge._text_adapter.loadTextFromClipboard.assert_called_once_with()

    def test_load_text_from_clipboard_clears_active_adapters(self):
        bridge = _build_bridge(
            _wenlai_adapter=MagicMock(),
            _local_article_adapter=MagicMock(),
            _trainer_adapter=MagicMock(),
        )

        bridge.loadTextFromClipboard()

        bridge._wenlai_adapter.clear_active.assert_called_once_with()
        bridge._local_article_adapter.clear_active.assert_called_once_with()
        bridge._trainer_adapter.clear_active.assert_called_once_with()


class TestUploadSlots:
    def test_upload_text_without_adapter_emits_failure(self):
        bridge = _build_bridge()
        results = _spy(bridge.uploadResult)

        bridge.uploadText("标题", "内容", "local", True, False)

        assert results == [(False, "上传功能未初始化", 0)]

    def test_upload_text_with_adapter_delegates(self):
        bridge = _build_bridge(_upload_text_adapter=MagicMock())
        results = _spy(bridge.uploadResult)

        bridge.uploadText("标题", "内容", "local", True, False)

        bridge._upload_text_adapter.upload.assert_called_once_with(
            "标题", "内容", "local", True, False
        )
        assert results == []

    def test_upload_text_from_file_without_adapter_emits_failure(self):
        bridge = _build_bridge()
        results = _spy(bridge.uploadResult)

        bridge.uploadTextFromFile("标题", "/tmp/a.txt", "local", True, False)

        assert results == [(False, "上传功能未初始化", 0)]

    def test_upload_text_from_file_with_adapter_delegates(self):
        bridge = _build_bridge(_upload_text_adapter=MagicMock())
        results = _spy(bridge.uploadResult)

        bridge.uploadTextFromFile("标题", "/tmp/a.txt", "local", True, False)

        bridge._upload_text_adapter.upload_from_file.assert_called_once_with(
            "标题", "/tmp/a.txt", "local", True, False
        )
        assert results == []


class TestStartAndCursorSlots:
    def test_is_start_true(self):
        bridge = _build_bridge()
        bridge._typing_adapter.is_started = True

        assert bridge.isStart() is True

    def test_is_start_false(self):
        bridge = _build_bridge()

        assert bridge.isStart() is False

    def test_is_read_only_true(self):
        bridge = _build_bridge()
        bridge._typing_adapter.text_read_only = True

        assert bridge.isReadOnly() is True

    def test_is_read_only_false(self):
        bridge = _build_bridge()

        assert bridge.isReadOnly() is False

    def test_get_cursor_pos(self):
        bridge = _build_bridge()
        bridge._typing_adapter.cursor_position = 42

        assert bridge.getCursorPos() == 42

    def test_set_cursor_pos(self):
        bridge = _build_bridge()
        events = _spy(bridge.cursorPosChanged)

        bridge.setCursorPos(7)

        bridge._typing_adapter.setCursorPosition.assert_called_once_with(7)
        assert events == [(7,)]


class TestScoreSlots:
    def test_get_score_plain_text_empty(self):
        bridge = _build_bridge()
        bridge._typing_adapter.get_score_plain_text.return_value = ""

        assert bridge._build_current_score_plain_text() == ""

    def test_get_score_plain_text_adds_segment_prefix(self):
        bridge = _build_bridge()
        bridge._typing_adapter.get_score_plain_text.return_value = "速度100"

        assert bridge._build_current_score_plain_text() == "第1段 速度100"

    def test_get_score_plain_text_keeps_existing_prefix(self):
        bridge = _build_bridge()
        bridge._typing_adapter.get_score_plain_text.return_value = "第1段 速度100"

        assert bridge._build_current_score_plain_text() == "第1段 速度100"

    def test_get_score_plain_text_uses_text_id_prefix(self):
        bridge = _build_bridge()
        bridge._typing_adapter.get_score_plain_text.return_value = "速度100"
        bridge._text_id = 3

        assert bridge._build_current_score_plain_text() == "第3段 速度100"

    def test_get_score_plain_text_uses_segment_no_prefix(self):
        bridge = _build_bridge()
        bridge._typing_adapter.get_score_plain_text.return_value = "速度100"
        # segment_no 生产类型为 str（load_text_usecase 提取的段号标记）；
        # ADR-722 展示文本只认 str，int 不再 str() 冒充。
        bridge._text_adapter.segment_no = "5"

        assert bridge._build_current_score_plain_text() == "第5段 速度100"

    def test_get_score_text_options(self):
        bridge = _build_bridge()
        bridge._typing_adapter.get_score_text_options.return_value = [
            {"key": "a", "label": "甲"}
        ]

        assert bridge.getScoreTextOptions() == [{"key": "a", "label": "甲"}]

    def test_is_score_text_item_enabled_true(self):
        bridge = _build_bridge()
        bridge._typing_adapter.is_score_text_item_enabled.return_value = True

        assert bridge.isScoreTextItemEnabled("a") is True
        bridge._typing_adapter.is_score_text_item_enabled.assert_called_once_with("a")

    def test_is_score_text_item_enabled_false(self):
        bridge = _build_bridge()

        assert bridge.isScoreTextItemEnabled("a") is False

    def test_set_score_text_item_enabled(self):
        bridge = _build_bridge()
        events = _spy(bridge.scoreTextConfigChanged)

        bridge.setScoreTextItemEnabled("a", True)

        bridge._typing_adapter.set_score_text_item_enabled.assert_called_once_with(
            "a", True
        )
        assert events == [()]

    def test_score_text_slow_chars_limit(self):
        bridge = _build_bridge()
        bridge._typing_adapter.get_score_text_slow_chars_limit.return_value = 8

        assert bridge.scoreTextSlowCharsLimit == 8

    def test_set_score_text_slow_chars_limit(self):
        bridge = _build_bridge()
        events = _spy(bridge.scoreTextConfigChanged)

        # ADR-722：钳 config 值域 [1, 10]（runtime_config 同口径），
        # 12 钳到 10 再派发，不原样透传。
        bridge.setScoreTextSlowCharsLimit(12)

        bridge._typing_adapter.set_score_text_slow_chars_limit.assert_called_once_with(
            10
        )
        assert events == [()]

    def test_copy_score_message(self):
        bridge = _build_bridge()
        bridge._typing_adapter.get_score_plain_text.return_value = "速度100"

        bridge.copyScoreMessage()

        assert bridge._clipboard_calls == ["第1段 速度100"]
