"""Bridge 模块测试。"""

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QTextCursor, QTextDocument
from dataclasses import dataclass

from src.backend.ports.key_codes import KeyCodes
from src.backend.presentation.bridge import Bridge
from src.backend.application.usecases.slice_progress_usecase import (
    SliceProgressUseCase,
)
from src.backend.domain.services.char_stats_service import CharStatsService
from src.backend.domain.services.typing_service import TypingService
from src.backend.integration.noop_char_stats_repository import NoopCharStatsRepository
from src.backend.application.usecases.load_text_usecase import LoadTextUseCase
from src.backend.application.gateways.score_gateway import ScoreGateway
from src.backend.config.runtime_config import RuntimeConfig
from src.backend.models.dto.fetched_text import FetchedText
from src.backend.models.dto.wenlai_dto import WenlaiText
from src.backend.presentation.adapters.typing_adapter import TypingAdapter
from src.backend.presentation.adapters.text_adapter import TextAdapter
from src.backend.presentation.adapters.char_stats_adapter import CharStatsAdapter
from tests.sync_thread_pool import SyncThreadPool
from src.backend.integration.global_key_listener import GlobalKeyListener
from src.backend.application.session_context import TypingSessionContext
from unittest.mock import MagicMock
from typing import cast


class DeferredThreadPool:
    """Capture asynchronous work without creating cross-test Qt events."""

    def __init__(self) -> None:
        self.started_workers = []

    def start(self, worker) -> None:
        self.started_workers.append(worker)


class DummyListener(QObject):
    keyPressed = Signal(int, str)


class DummyWenlaiAdapter(QObject):
    textLoaded = Signal(str, str)
    loadFailed = Signal(str)
    loadingChanged = Signal()
    loginResult = Signal(bool, str)
    loginStateChanged = Signal()
    configChanged = Signal()
    difficultiesLoaded = Signal(list)
    categoriesLoaded = Signal(list)
    optionsLoadFailed = Signal(str, str)  # ADR-633

    def __init__(self):
        super().__init__()
        self._current_text: WenlaiText | None = None
        self._is_active = False
        self.clear_count = 0
        self.load_random_count = 0
        self.load_next_count = 0
        self._text_loading = False

    @property
    def loading(self) -> bool:
        return False

    @property
    def text_loading(self) -> bool:
        return self._text_loading

    @property
    def logged_in(self) -> bool:
        return True

    @property
    def current_user(self) -> str:
        return "alice"

    @property
    def is_active(self) -> bool:
        return self._is_active

    @property
    def current_text(self):
        return self._current_text

    @property
    def segment_mode(self) -> str:
        return "manual"

    @property
    def base_url(self) -> str:
        return "https://wenlai.example"

    @property
    def length(self) -> int:
        return 0

    @property
    def difficulty_level(self) -> int:
        return 0

    @property
    def category(self) -> str:
        return ""

    @property
    def strict_length(self) -> bool:
        return False

    def clear_active(self) -> None:
        self.clear_count += 1
        self._current_text = None
        self._is_active = False

    def loadRandomText(self) -> None:
        self.load_random_count += 1

    def emit_loaded_text(
        self,
        text: str = "晴发文正文",
        title: str = "晴发文标题",
        mark: str = "1-2",
        sort_num: int = 1,
    ) -> None:
        self._current_text = WenlaiText(
            title=title,
            content=text,
            mark=mark,
            sort_num=sort_num,
            difficulty_label="普",
            difficulty_score=2.3,
        )
        self._is_active = True
        self.textLoaded.emit(text, title)

    def loadNextSegment(self) -> None:
        self.load_next_count += 1


class DummyLocalArticleAdapter(QObject):
    localArticlesLoaded = Signal(list)
    localArticlesLoadFailed = Signal(str)
    localArticleSegmentLoaded = Signal(dict)
    localArticleSegmentLoadFailed = Signal(str)
    localArticleLoadingChanged = Signal()
    localArticleDeleted = Signal(bool, str)
    localArticleRenamed = Signal(bool, str)
    localArticlePreviewLoaded = Signal(str)
    localArticlePreviewFailed = Signal(str)

    def __init__(self):
        super().__init__()
        self.load_articles_count = 0
        self.segment_requests: list[tuple[str, int, int]] = []
        self.clear_count = 0
        self._loading = False

    @property
    def local_article_loading(self) -> bool:
        return self._loading

    def loadLocalArticles(self) -> None:
        self.load_articles_count += 1

    def loadLocalArticleSegment(
        self,
        article_id: str,
        segment_index: int,
        segment_size: int,
    ) -> None:
        self.segment_requests.append((article_id, segment_index, segment_size))

    def clear_active(self) -> None:
        self.clear_count += 1

    def resolve_article_path(self, article_id: str) -> str | None:
        return None

    def get_article_title(self, article_id: str) -> str:
        return ""


class DummyZitiAdapter(QObject):
    schemesLoaded = Signal(list)
    schemesLoadFailed = Signal(str)
    schemeLoaded = Signal(str, int)
    schemeLoadFailed = Signal(str)
    schemeImported = Signal(str)
    schemeImportFailed = Signal(str)
    zitiStateChanged = Signal()

    def __init__(self):
        super().__init__()
        self.load_schemes_count = 0
        self.loaded_scheme_names: list[str] = []
        self.imported_paths: list[str] = []
        self.enabled_values: list[bool] = []
        self._enabled = False
        self._current_scheme = ""
        self._loaded_count = 0
        self.hints = {"一": "yi"}

    @property
    def enabled(self) -> bool:
        return self._enabled

    @property
    def current_scheme(self) -> str:
        return self._current_scheme

    @property
    def loaded_count(self) -> int:
        return self._loaded_count

    def loadSchemes(self) -> None:
        self.load_schemes_count += 1

    def loadScheme(self, name: str) -> None:
        self.loaded_scheme_names.append(name)
        self._current_scheme = name

    def importScheme(self, source_path: str) -> None:
        self.imported_paths.append(source_path)

    def setEnabled(self, enabled: bool) -> None:
        self.enabled_values.append(enabled)
        self._enabled = enabled
        self.zitiStateChanged.emit()

    def get_hint(self, char: str) -> str:
        return self.hints.get(char, "")


class DummyTrainerAdapter(QObject):
    trainersLoaded = Signal(list)
    trainersLoadFailed = Signal(str)
    trainerSegmentLoaded = Signal(dict)
    trainerSegmentLoadFailed = Signal(str)
    trainerLoadingChanged = Signal()
    trainerPreviewLoaded = Signal(str)
    trainerPreviewFailed = Signal(str)

    def __init__(self):
        super().__init__()
        self.load_trainers_count = 0
        self.segment_requests: list[tuple[str, int, int]] = []
        self.current_count = 0
        self.next_count = 0
        self.previous_count = 0
        self.shuffle_count = 0
        self.clear_count = 0
        self._trainer_loading = False

    @property
    def trainer_loading(self) -> bool:
        return self._trainer_loading

    def loadTrainers(self) -> None:
        self.load_trainers_count += 1

    def loadTrainerSegment(
        self,
        trainer_id: str,
        segment_index: int,
        group_size: int,
        full_shuffle: bool = False,
        seed: int | None = None,
    ) -> None:
        self.segment_requests.append((trainer_id, segment_index, group_size))

    def loadCurrentTrainerSegment(self) -> None:
        self.current_count += 1

    def loadNextTrainerSegment(self) -> None:
        self.next_count += 1

    def loadPreviousTrainerSegment(self) -> None:
        self.previous_count += 1

    def shuffleCurrentTrainerGroup(self) -> None:
        self.shuffle_count += 1

    def clear_active(self) -> None:
        self.clear_count += 1


class DummyTypingTotalsGateway:
    def __init__(self):
        self.today_chars = 0
        self.total_chars = 0

    def record_session(self, char_count: int) -> None:
        self.today_chars += char_count
        self.total_chars += char_count


@dataclass
class DummySource:
    key: str
    label: str = "测试来源"
    local_path: str | None = None


class TestBridgeSpecialPlatform:
    """测试 Bridge 平台特殊性处理。"""

    def _create_mock_services(self):
        # Domain Services
        char_stats_service = CharStatsService(repository=NoopCharStatsRepository())
        typing_service = TypingService(char_stats_service=char_stats_service)

        # Gateways
        score_gateway = MagicMock(spec=ScoreGateway)
        runtime_config = MagicMock(spec=RuntimeConfig)
        runtime_config.default_text_source_key = "builtin_demo"

        text_gateway = MagicMock()
        text_gateway.plan_load.return_value = DummySource(
            key="test",
            local_path="test.txt",
        )
        text_gateway.load_from_plan.return_value = (
            True,
            FetchedText(content="test text", text_id=123, title="测试标题"),
            "",
        )

        load_text_usecase = LoadTextUseCase(
            text_gateway=text_gateway,
            clipboard_reader=MagicMock(),
        )

        typing_adapter = TypingAdapter(
            typing_service=typing_service,
            score_gateway=score_gateway,
        )
        local_text_loader = MagicMock()
        from src.backend.integration.segment_provider_factory import (
            SegmentProviderFactory,
        )

        text_adapter = TextAdapter(
            runtime_config=runtime_config,
            load_text_usecase=load_text_usecase,
            local_text_loader=local_text_loader,
            # 与生产装配一致注入真实工厂：本地文件会话需要它建 provider
            # （ADR-484 起未注入时 buildFileTextSession 返回 None）
            segment_provider_factory=SegmentProviderFactory(),
        )
        text_adapter._thread_pool = DeferredThreadPool()

        char_stats_adapter = CharStatsAdapter(char_stats_service=char_stats_service)
        char_stats_adapter._thread_pool = SyncThreadPool()

        return typing_adapter, text_adapter, char_stats_adapter

    def test_bridge_without_listener(self):
        """未传监听器时，应为普通平台"""
        typing_adapter, text_adapter, char_stats_adapter = self._create_mock_services()
        bridge = Bridge(
            typing_adapter=typing_adapter,
            text_adapter=text_adapter,
            char_stats_adapter=char_stats_adapter,
            key_listener=None,
        )
        assert bridge.isSpecialPlatform is False

    def test_bridge_with_listener(self):
        """传入监听器时，应标记为特殊平台"""
        typing_adapter, text_adapter, char_stats_adapter = self._create_mock_services()
        listener = DummyListener()
        bridge = Bridge(
            typing_adapter=typing_adapter,
            text_adapter=text_adapter,
            char_stats_adapter=char_stats_adapter,
            key_listener=cast(GlobalKeyListener, listener),
        )
        assert bridge.isSpecialPlatform is True

    def test_key_received_calls_handle_pressed_when_focused(self):
        typing_adapter, text_adapter, char_stats_adapter = self._create_mock_services()
        listener = DummyListener()
        bridge = Bridge(
            typing_adapter=typing_adapter,
            text_adapter=text_adapter,
            char_stats_adapter=char_stats_adapter,
            key_listener=cast(GlobalKeyListener, listener),
        )
        typing_adapter.handleStartStatus(True)
        bridge.setLowerPaneFocused(True)
        bridge.on_key_received(65, "kbd0")
        assert typing_adapter.score_data.key_stroke_count == 1

    def test_first_global_key_starts_session_and_counts_key(self):
        """特殊平台应从第一个物理输入键启动会话，避免漏算首个拼音键。"""
        typing_adapter, text_adapter, char_stats_adapter = self._create_mock_services()
        listener = DummyListener()
        bridge = Bridge(
            typing_adapter=typing_adapter,
            text_adapter=text_adapter,
            char_stats_adapter=char_stats_adapter,
            key_listener=cast(GlobalKeyListener, listener),
        )
        bridge.setLowerPaneFocused(True)

        bridge.on_key_received(65, "kbd0")

        assert typing_adapter.is_started is True
        assert typing_adapter.score_data.key_stroke_count == 1

    def test_global_modifier_key_is_ignored(self):
        """Shift/Ctrl/Command 等修饰键不计入打字成绩。"""
        typing_adapter, text_adapter, char_stats_adapter = self._create_mock_services()
        listener = DummyListener()
        bridge = Bridge(
            typing_adapter=typing_adapter,
            text_adapter=text_adapter,
            char_stats_adapter=char_stats_adapter,
            key_listener=cast(GlobalKeyListener, listener),
        )
        bridge.setLowerPaneFocused(True)

        bridge.on_key_received(KeyCodes.EVDEV_LEFT_SHIFT, "kbd0")

        assert typing_adapter.is_started is False
        assert typing_adapter.score_data.key_stroke_count == 0

    def test_key_received_ignored_when_not_focused(self):
        typing_adapter, text_adapter, char_stats_adapter = self._create_mock_services()
        listener = DummyListener()
        bridge = Bridge(
            typing_adapter=typing_adapter,
            text_adapter=text_adapter,
            char_stats_adapter=char_stats_adapter,
            key_listener=cast(GlobalKeyListener, listener),
        )
        typing_adapter.handleStartStatus(True)
        bridge.on_key_received(65, "kbd0")
        assert typing_adapter.score_data.key_stroke_count == 0

    def test_evdev_backspace_key_accumulates_backspace_and_key_stroke(self):
        """Linux evdev 退格键应同时累积退格次数和击键数。"""
        typing_adapter, text_adapter, char_stats_adapter = self._create_mock_services()
        listener = DummyListener()
        bridge = Bridge(
            typing_adapter=typing_adapter,
            text_adapter=text_adapter,
            char_stats_adapter=char_stats_adapter,
            key_listener=cast(GlobalKeyListener, listener),
        )
        typing_adapter.handleStartStatus(True)
        bridge.setLowerPaneFocused(True)
        bridge.on_key_received(KeyCodes.EVDEV_BACKSPACE, "kbd0")
        assert typing_adapter.score_data.backspace_count == 1
        assert typing_adapter.score_data.key_stroke_count == 1

    def test_evdev_comma_key_is_not_treated_as_macos_backspace(self):
        """Linux evdev 普通键码 51 不能被误判为 macOS Backspace。"""
        typing_adapter, text_adapter, char_stats_adapter = self._create_mock_services()
        listener = DummyListener()
        bridge = Bridge(
            typing_adapter=typing_adapter,
            text_adapter=text_adapter,
            char_stats_adapter=char_stats_adapter,
            key_listener=cast(GlobalKeyListener, listener),
        )
        typing_adapter.handleStartStatus(True)
        bridge.setLowerPaneFocused(True)

        bridge.on_key_received(51, "linux-kbd")

        assert typing_adapter.score_data.backspace_count == 0
        assert typing_adapter.score_data.key_stroke_count == 1

    def test_macos_backspace_key_accumulates_backspace_and_key_stroke(self):
        """macOS delete/backspace 键应同时累积退格次数和击键数。"""
        typing_adapter, text_adapter, char_stats_adapter = self._create_mock_services()
        listener = DummyListener()
        bridge = Bridge(
            typing_adapter=typing_adapter,
            text_adapter=text_adapter,
            char_stats_adapter=char_stats_adapter,
            key_listener=cast(GlobalKeyListener, listener),
        )
        typing_adapter.handleStartStatus(True)
        bridge.setLowerPaneFocused(True)
        bridge.on_key_received(KeyCodes.MACOS_BACKSPACE, "mac-kbd")
        assert typing_adapter.score_data.backspace_count == 1
        assert typing_adapter.score_data.key_stroke_count == 1

    def test_request_load_text_locks_typing_until_text_ready(self):
        typing_adapter, text_adapter, char_stats_adapter = self._create_mock_services()
        bridge = Bridge(
            typing_adapter=typing_adapter,
            text_adapter=text_adapter,
            char_stats_adapter=char_stats_adapter,
            key_listener=None,
        )

        typing_adapter.handleStartStatus(True)
        assert typing_adapter.text_read_only is False

        bridge.requestLoadText("test")

        assert typing_adapter.text_read_only is True

    def test_load_text_from_clipboard_locks_typing_until_text_ready(self):
        typing_adapter, text_adapter, char_stats_adapter = self._create_mock_services()
        bridge = Bridge(
            typing_adapter=typing_adapter,
            text_adapter=text_adapter,
            char_stats_adapter=char_stats_adapter,
            key_listener=None,
        )

        typing_adapter.handleStartStatus(True)
        assert typing_adapter.text_read_only is False

        bridge.loadTextFromClipboard()

        assert typing_adapter.text_read_only is True

    def test_pause_typing_preserves_score_and_allows_input(self):
        typing_adapter, _, _ = self._create_mock_services()
        typing_adapter._typing_service.set_total_chars(4)
        typing_adapter.handleStartStatus(True)
        typing_adapter._typing_service.score_data.char_count = 2
        typing_adapter._typing_service.score_data.key_stroke_count = 8
        events: list[bool] = []
        typing_adapter.pauseChanged.connect(
            lambda: events.append(typing_adapter.is_paused)
        )

        changed = typing_adapter.pauseTyping()

        assert changed is True
        assert typing_adapter.is_paused is True
        assert typing_adapter.is_started is False
        # 暂停态不再锁定输入区，用户可直接打字恢复
        assert typing_adapter.text_read_only is False
        assert typing_adapter.score_data.char_count == 2
        assert typing_adapter.score_data.key_stroke_count == 8
        assert events == [True]

    def test_resume_typing_continues_paused_score(self):
        typing_adapter, _, _ = self._create_mock_services()
        typing_adapter._typing_service.set_total_chars(4)
        typing_adapter.handleStartStatus(True)
        typing_adapter._typing_service.score_data.char_count = 2
        typing_adapter._typing_service.score_data.key_stroke_count = 8
        typing_adapter.pauseTyping()
        events: list[bool] = []
        typing_adapter.pauseChanged.connect(
            lambda: events.append(typing_adapter.is_paused)
        )

        changed = typing_adapter.resumeTyping()

        assert changed is True
        assert typing_adapter.is_paused is False
        assert typing_adapter.is_started is True
        assert typing_adapter.text_read_only is False
        assert typing_adapter.score_data.char_count == 2
        assert typing_adapter.score_data.key_stroke_count == 8
        assert events == [False]

    def test_window_deactivate_pause_only_affects_running_session(self):
        typing_adapter, text_adapter, char_stats_adapter = self._create_mock_services()
        bridge = Bridge(
            typing_adapter=typing_adapter,
            text_adapter=text_adapter,
            char_stats_adapter=char_stats_adapter,
            key_listener=None,
        )

        assert bridge.pauseTypingFromWindowDeactivate() is False

        typing_adapter._typing_service.set_total_chars(4)
        typing_adapter.handleStartStatus(True)

        assert bridge.pauseTypingFromWindowDeactivate() is True
        assert bridge.typingPaused is True

    def test_setup_slice_mode_emits_slice_mode_changed(self):
        typing_adapter, text_adapter, char_stats_adapter = self._create_mock_services()
        bridge = Bridge(
            typing_adapter=typing_adapter,
            text_adapter=text_adapter,
            char_stats_adapter=char_stats_adapter,
            key_listener=None,
        )
        typing_adapter._session_context = TypingSessionContext()
        events: list[bool] = []

        bridge.sliceModeChanged.connect(lambda: events.append(bridge.sliceMode))

        bridge.setupSliceMode("天地玄黄宇宙洪荒", 4, 1, 0, 0, 0, 1, "retype")

        assert events == [True]
        assert bridge.sliceMode is True

    def test_request_shuffle_in_slice_mode_preserves_slice_state(self):
        """分片模式下点击乱序按钮应保持分片状态，不覆盖 source_mode。"""
        typing_adapter, text_adapter, char_stats_adapter = self._create_mock_services()
        bridge = Bridge(
            typing_adapter=typing_adapter,
            text_adapter=text_adapter,
            char_stats_adapter=char_stats_adapter,
            key_listener=None,
        )
        session = TypingSessionContext()
        typing_adapter._session_context = session

        bridge.setupSliceMode("天地玄黄宇宙洪荒", 4, 1, 0, 0, 0, 1, "retype")
        assert bridge.sliceMode is True
        assert session.source_mode.name == "SLICE"

        # 模拟分片模式下点击乱序按钮
        bridge.requestShuffle()

        # 关键断言：source_mode 应保持为 SLICE，而不是被覆盖为 SHUFFLE
        assert session.source_mode.name == "SLICE"
        assert bridge.sliceMode is True

    def test_load_next_slice_advances_by_one_slice(self):
        typing_adapter, text_adapter, char_stats_adapter = self._create_mock_services()
        bridge = Bridge(
            typing_adapter=typing_adapter,
            text_adapter=text_adapter,
            char_stats_adapter=char_stats_adapter,
            key_listener=None,
        )
        typing_adapter._session_context = TypingSessionContext()
        labels: list[str] = []

        bridge.textLoaded.connect(
            lambda text, text_id, source_label: labels.append(source_label)
        )

        bridge.setupSliceMode("一二三四五六七八九十", 2, 1, 0, 0, 0, 1, "retype")
        bridge.loadNextSlice()
        bridge.loadNextSlice()

        assert labels == ["载文 1/5", "载文 2/5", "载文 3/5"]
        assert bridge._typing_adapter._session_context.slice_index == 3

    def test_wenlai_load_preserves_active_state_for_adjacent_segments(self):
        typing_adapter, text_adapter, char_stats_adapter = self._create_mock_services()
        wenlai_adapter = DummyWenlaiAdapter()
        bridge = Bridge(
            typing_adapter=typing_adapter,
            text_adapter=text_adapter,
            char_stats_adapter=char_stats_adapter,
            wenlai_adapter=wenlai_adapter,
            key_listener=None,
        )
        loaded: list[tuple[str, int, str]] = []
        bridge.textLoaded.connect(
            lambda text, text_id, source_label: loaded.append(
                (text, text_id, source_label)
            )
        )

        wenlai_adapter.emit_loaded_text()

        assert bridge.isWenlaiActive is True
        assert wenlai_adapter.clear_count == 0
        assert loaded == [("晴发文正文", -1, "晴发文标题")]

    def test_wenlai_load_copies_sender_content(self):
        typing_adapter, text_adapter, char_stats_adapter = self._create_mock_services()
        wenlai_adapter = DummyWenlaiAdapter()
        bridge = Bridge(
            typing_adapter=typing_adapter,
            text_adapter=text_adapter,
            char_stats_adapter=char_stats_adapter,
            wenlai_adapter=wenlai_adapter,
            key_listener=None,
        )
        copied: list[str] = []
        bridge._copy_text_to_clipboard = copied.append

        wenlai_adapter.emit_loaded_text()

        assert copied == [
            "[普(2.30)]晴发文标题 [字数5]\n晴发文正文\n-----第1-2段-晴发文"
        ]

    def test_wenlai_auto_next_copies_score_and_next_sender_content(self):
        typing_adapter, text_adapter, char_stats_adapter = self._create_mock_services()
        typing_adapter._score_gateway.build_score_plain_text.return_value = "成绩文本"
        wenlai_adapter = DummyWenlaiAdapter()
        bridge = Bridge(
            typing_adapter=typing_adapter,
            text_adapter=text_adapter,
            char_stats_adapter=char_stats_adapter,
            wenlai_adapter=wenlai_adapter,
            key_listener=None,
        )
        copied: list[str] = []
        bridge._copy_text_to_clipboard = copied.append
        wenlai_adapter.emit_loaded_text("当前段正文", "当前段标题", mark="1-2")
        copied.clear()

        bridge.loadNextWenlaiSegmentWithScore()
        wenlai_adapter.emit_loaded_text("下一段正文", "下一段标题")

        assert wenlai_adapter.load_next_count == 1
        assert copied == [
            "段1-2 成绩文本",
            "段1-2 成绩文本\n[普(2.30)]下一段标题 [字数5]\n下一段正文\n-----第1-2段-晴发文",
        ]

    def test_wenlai_copy_score_message_includes_real_segment_mark(self):
        typing_adapter, text_adapter, char_stats_adapter = self._create_mock_services()
        typing_adapter._score_gateway.build_score_plain_text.return_value = "成绩文本"
        wenlai_adapter = DummyWenlaiAdapter()
        bridge = Bridge(
            typing_adapter=typing_adapter,
            text_adapter=text_adapter,
            char_stats_adapter=char_stats_adapter,
            wenlai_adapter=wenlai_adapter,
            key_listener=None,
        )
        copied: list[str] = []
        bridge._copy_text_to_clipboard = copied.append
        wenlai_adapter.emit_loaded_text("晴发文正文", "晴发文标题", mark="1-2")
        copied.clear()

        bridge.copyScoreMessage()

        assert copied == ["段1-2 成绩文本"]

    def test_wenlai_window_title_includes_difficulty_and_title_without_segment(self):
        typing_adapter, text_adapter, char_stats_adapter = self._create_mock_services()
        wenlai_adapter = DummyWenlaiAdapter()
        bridge = Bridge(
            typing_adapter=typing_adapter,
            text_adapter=text_adapter,
            char_stats_adapter=char_stats_adapter,
            wenlai_adapter=wenlai_adapter,
            key_listener=None,
        )

        wenlai_adapter.emit_loaded_text("晴发文正文", "晴发文标题")
        typing_adapter._typing_service.set_total_chars(5)

        assert bridge.windowTitle == "TypeType 普(2.30) 0/5 晴发文标题"

    def test_wenlai_segment_label_exposes_current_text_progress(self):
        typing_adapter, text_adapter, char_stats_adapter = self._create_mock_services()
        wenlai_adapter = DummyWenlaiAdapter()
        bridge = Bridge(
            typing_adapter=typing_adapter,
            text_adapter=text_adapter,
            char_stats_adapter=char_stats_adapter,
            wenlai_adapter=wenlai_adapter,
            key_listener=None,
        )

        assert bridge.wenlaiSegmentLabel == ""

        wenlai_adapter.emit_loaded_text("晴发文正文", "晴发文标题")

        assert bridge.wenlaiSegmentLabel == "1/2"

    def test_wenlai_segment_label_falls_back_to_sort_num_without_mark(self):
        typing_adapter, text_adapter, char_stats_adapter = self._create_mock_services()
        wenlai_adapter = DummyWenlaiAdapter()
        bridge = Bridge(
            typing_adapter=typing_adapter,
            text_adapter=text_adapter,
            char_stats_adapter=char_stats_adapter,
            wenlai_adapter=wenlai_adapter,
            key_listener=None,
        )

        wenlai_adapter.emit_loaded_text("晴发文正文", "晴发文标题", mark="", sort_num=8)

        assert bridge.wenlaiSegmentLabel == "8"

    def test_wenlai_segment_label_change_signal_emits_when_text_loads(self):
        typing_adapter, text_adapter, char_stats_adapter = self._create_mock_services()
        wenlai_adapter = DummyWenlaiAdapter()
        bridge = Bridge(
            typing_adapter=typing_adapter,
            text_adapter=text_adapter,
            char_stats_adapter=char_stats_adapter,
            wenlai_adapter=wenlai_adapter,
            key_listener=None,
        )
        labels: list[str] = []
        bridge.wenlaiSegmentLabelChanged.connect(
            lambda: labels.append(bridge.wenlaiSegmentLabel)
        )

        wenlai_adapter.emit_loaded_text("晴发文正文", "晴发文标题")

        assert labels[-1] == "1/2"

    def test_history_record_includes_wenlai_segment_and_copyable_score_text(self):
        typing_adapter, text_adapter, char_stats_adapter = self._create_mock_services()
        typing_adapter._score_gateway.build_score_plain_text.return_value = "成绩文本"
        wenlai_adapter = DummyWenlaiAdapter()
        bridge = Bridge(
            typing_adapter=typing_adapter,
            text_adapter=text_adapter,
            char_stats_adapter=char_stats_adapter,
            wenlai_adapter=wenlai_adapter,
            key_listener=None,
        )
        records: list[dict] = []
        bridge.historyRecordUpdated.connect(records.append)
        wenlai_adapter.emit_loaded_text("晴发文正文", "晴发文标题")

        typing_adapter.typingEnded.emit()
        typing_adapter.historyRecordUpdated.emit({"speed": 1.23})

        assert records == [
            {"speed": 1.23, "segmentNo": "1/2", "scoreText": "段1-2 成绩文本"}
        ]

    def test_history_record_updates_persistent_typing_totals(self):
        typing_adapter, text_adapter, char_stats_adapter = self._create_mock_services()
        totals_gateway = DummyTypingTotalsGateway()
        bridge = Bridge(
            typing_adapter=typing_adapter,
            text_adapter=text_adapter,
            char_stats_adapter=char_stats_adapter,
            typing_totals_gateway=totals_gateway,
            key_listener=None,
        )
        records: list[dict] = []
        totals_events: list[tuple[int, int]] = []
        bridge.historyRecordUpdated.connect(records.append)
        bridge.typingTotalsChanged.connect(
            lambda: totals_events.append(
                (bridge.todayTypedChars, bridge.totalTypedChars)
            )
        )

        typing_adapter.historyRecordUpdated.emit({"charNum": 42})

        assert records == [{"charNum": 42}]
        assert bridge.todayTypedChars == 42
        assert bridge.totalTypedChars == 42
        assert totals_events == [(42, 42)]

    def test_collect_slice_result_populates_session_context(self):
        """collectSliceResult 必须将 _last_slice_stats 快照存入 session_context。

        回归测试：防止 get_last_slice_stats 被错误代理到 session_context 导致
        在 collect_slice_result 调用前返回空字典，从而使惩罚条件永远失效。
        """
        typing_adapter, text_adapter, char_stats_adapter = self._create_mock_services()
        bridge = Bridge(
            typing_adapter=typing_adapter,
            text_adapter=text_adapter,
            char_stats_adapter=char_stats_adapter,
            key_listener=None,
        )
        session = TypingSessionContext()
        typing_adapter._session_context = session

        # 模拟打完一片后的状态：_last_slice_stats 已被 _check_typing_complete 捕获
        fake_stats = {"speed": 100.0, "keyAccuracy": 95.0, "wrong_char_count": 0}
        typing_adapter._last_slice_stats = fake_stats

        # 设置分片模式（否则 collect_slice_result 中的 session_context 检查不通过）
        session.setup_slice_mode("天地玄黄", 4, 1, 0, 0, 98, 1, "retype")

        # 关键断言：get_last_slice_stats 必须在 collect_slice_result 之前
        # 返回 _last_slice_stats（快照），而不是 session_context 中空的 _slice_stats
        assert typing_adapter.get_last_slice_stats() == fake_stats

        bridge.collectSliceResult()

        # 验证数据已正确存入 session_context
        assert len(session._slice_stats) == 1
        assert session._slice_stats[0]["speed"] == 100.0
        assert session.should_retype() is True  # keyAccuracy 95 < 98，应触发重打

    def test_local_article_segment_prepares_local_non_ranking_typing_session(self):
        typing_adapter, text_adapter, char_stats_adapter = self._create_mock_services()
        session = TypingSessionContext()
        typing_adapter._session_context = session
        local_article_adapter = DummyLocalArticleAdapter()
        wenlai_adapter = DummyWenlaiAdapter()
        bridge = Bridge(
            typing_adapter=typing_adapter,
            text_adapter=text_adapter,
            char_stats_adapter=char_stats_adapter,
            wenlai_adapter=wenlai_adapter,
            local_article_adapter=local_article_adapter,
            key_listener=None,
        )
        loaded_segments: list[dict] = []
        loaded_texts: list[tuple[str, int, str]] = []
        bridge.localArticleSegmentLoaded.connect(loaded_segments.append)
        bridge.textLoaded.connect(
            lambda content, text_id, label: loaded_texts.append(
                (content, text_id, label)
            )
        )
        bridge.setupSliceMode("天地玄黄宇宙洪荒", 4, 1, 0, 0, 0, 1, "retype")
        wenlai_adapter.emit_loaded_text()
        bridge.setTextId(88)
        bridge.loadLocalArticleSegment("a1", 2, 500)
        clear_count_before_segment = wenlai_adapter.clear_count

        payload = {
            "articleId": "a1",
            "title": "长文",
            "content": "片段内容",
            "index": 2,
            "total": 5,
        }
        local_article_adapter.localArticleSegmentLoaded.emit(payload)

        assert bridge.sliceMode is True
        assert wenlai_adapter.clear_count == clear_count_before_segment
        assert bridge.textId == 0
        assert session.source_mode.name == "SLICE"
        assert loaded_segments == [payload]
        assert loaded_texts[-1] == ("片段内容", -1, "长文 2/5")
        assert typing_adapter.text_title == "长文 2/5"

    def test_local_article_session_resets_text_id(self):
        """本地长文加载后 text_id 归零，成绩不提交（text_id 回查已移除）。"""
        typing_adapter, text_adapter, char_stats_adapter = self._create_mock_services()
        session = TypingSessionContext()
        typing_adapter._session_context = session
        local_article_adapter = DummyLocalArticleAdapter()
        bridge = Bridge(
            typing_adapter=typing_adapter,
            text_adapter=text_adapter,
            char_stats_adapter=char_stats_adapter,
            local_article_adapter=local_article_adapter,
            key_listener=None,
        )
        bridge.loadLocalArticleSegment("a1", 1, 500)
        local_article_adapter.localArticleSegmentLoaded.emit(
            {
                "articleId": "a1",
                "title": "长文",
                "content": "片段内容",
                "index": 1,
                "total": 2,
            }
        )

        assert bridge.textId == 0

    def test_standard_local_load_resets_text_id(self):
        """普通本地载文后 text_id 归零（text_id 回查已移除，状态恒 NA）。"""
        typing_adapter, text_adapter, char_stats_adapter = self._create_mock_services()
        session = TypingSessionContext()
        typing_adapter._session_context = session
        bridge = Bridge(
            typing_adapter=typing_adapter,
            text_adapter=text_adapter,
            char_stats_adapter=char_stats_adapter,
            key_listener=None,
        )

        bridge.requestLoadText("test")
        text_adapter.textLoaded.emit("新本地文本", -1, "新本地")

        assert bridge.textId == 0
        assert session.source_mode.name == "LOCAL"

    def test_request_load_text_invalidates_pending_local_article_results(self):
        typing_adapter, text_adapter, char_stats_adapter = self._create_mock_services()
        local_article_adapter = DummyLocalArticleAdapter()
        bridge = Bridge(
            typing_adapter=typing_adapter,
            text_adapter=text_adapter,
            char_stats_adapter=char_stats_adapter,
            local_article_adapter=local_article_adapter,
            key_listener=None,
        )

        bridge.requestLoadText("test")

        assert local_article_adapter.clear_count >= 1

    def test_load_local_article_segment_locks_input_before_worker_finishes(self):
        typing_adapter, text_adapter, char_stats_adapter = self._create_mock_services()
        session = TypingSessionContext()
        typing_adapter._session_context = session
        local_article_adapter = DummyLocalArticleAdapter()
        bridge = Bridge(
            typing_adapter=typing_adapter,
            text_adapter=text_adapter,
            char_stats_adapter=char_stats_adapter,
            local_article_adapter=local_article_adapter,
            key_listener=None,
        )
        typing_adapter._typing_service.set_total_chars(4)
        typing_adapter.handleStartStatus(True)
        assert typing_adapter.text_read_only is False
        scheduled: list[tuple] = []
        bridge._submit_to_thread_pool = lambda fn, success, failure: scheduled.append(
            (fn, success, failure)
        )

        bridge.loadLocalArticleSegment("a1", 1, 500)

        assert typing_adapter.text_read_only is True
        assert bridge.textId == 0
        worker, on_success, _ = scheduled.pop()
        on_success(worker())
        assert local_article_adapter.segment_requests == [("a1", 1, 500)]
        assert session.source_mode.name == "LOCAL_ARTICLE"

    def test_local_file_session_ignores_superseded_worker_result(self, tmp_path):
        typing_adapter, text_adapter, char_stats_adapter = self._create_mock_services()
        text_adapter._runtime_config.text_session = MagicMock(
            small_file_threshold=100_000,
            full_shuffle_threshold=1_000_000,
        )
        local_article_adapter = DummyLocalArticleAdapter()
        article_path = tmp_path / "article.txt"
        article_path.write_text("天地玄黄", encoding="utf-8")
        local_article_adapter.resolve_article_path = lambda _: str(article_path)
        local_article_adapter.get_article_title = lambda _: "文章"
        bridge = Bridge(
            typing_adapter=typing_adapter,
            text_adapter=text_adapter,
            char_stats_adapter=char_stats_adapter,
            local_article_adapter=local_article_adapter,
            key_listener=None,
        )
        scheduled: list[tuple] = []
        bridge._submit_to_thread_pool = lambda fn, success, failure: scheduled.append(
            (fn, success, failure)
        )
        loaded: list[str] = []
        bridge.textLoaded.connect(lambda text, _, __: loaded.append(text))

        bridge.loadLocalArticleSegment("a1", 1, 2)
        first = scheduled.pop()
        bridge.loadLocalArticleSegment("a1", 2, 2)
        second = scheduled.pop()

        first[1](first[0]())
        second[1](second[0]())

        assert loaded == ["玄黄"]

    def test_local_file_resolution_runs_in_the_background_worker(self, tmp_path):
        typing_adapter, text_adapter, char_stats_adapter = self._create_mock_services()
        text_adapter._runtime_config.text_session = MagicMock(
            small_file_threshold=100_000,
            full_shuffle_threshold=1_000_000,
        )
        local_article_adapter = DummyLocalArticleAdapter()
        article_path = tmp_path / "article.txt"
        article_path.write_text("天地玄黄", encoding="utf-8")
        resolve_path = MagicMock(return_value=str(article_path))
        local_article_adapter.resolve_article_path = resolve_path
        local_article_adapter.get_article_title = lambda _: "文章"
        bridge = Bridge(
            typing_adapter=typing_adapter,
            text_adapter=text_adapter,
            char_stats_adapter=char_stats_adapter,
            local_article_adapter=local_article_adapter,
            key_listener=None,
        )
        scheduled: list[tuple] = []
        bridge._submit_to_thread_pool = lambda fn, success, failure: scheduled.append(
            (fn, success, failure)
        )

        bridge.loadLocalArticleSegment("a1", 1, 2)

        assert resolve_path.call_count == 0
        worker, on_success, _ = scheduled.pop()
        on_success(worker())
        assert resolve_path.call_count == 1

    def test_trainer_selection_supersedes_an_inflight_selection(self):
        typing_adapter, text_adapter, char_stats_adapter = self._create_mock_services()
        trainer_adapter = DummyTrainerAdapter()
        trainer_adapter._trainer_loading = True
        bridge = Bridge(
            typing_adapter=typing_adapter,
            text_adapter=text_adapter,
            char_stats_adapter=char_stats_adapter,
            trainer_adapter=trainer_adapter,
            key_listener=None,
        )

        bridge.loadTrainerSegment("t2", 1, 20)

        assert trainer_adapter.clear_count == 1
        assert trainer_adapter.segment_requests == [("t2", 1, 20)]

    def test_wenlai_load_request_locks_input_before_worker_finishes(self):
        typing_adapter, text_adapter, char_stats_adapter = self._create_mock_services()
        wenlai_adapter = DummyWenlaiAdapter()
        bridge = Bridge(
            typing_adapter=typing_adapter,
            text_adapter=text_adapter,
            char_stats_adapter=char_stats_adapter,
            wenlai_adapter=wenlai_adapter,
            key_listener=None,
        )
        typing_adapter._typing_service.set_total_chars(4)
        typing_adapter.handleStartStatus(True)
        assert typing_adapter.text_read_only is False

        bridge.loadRandomWenlaiText()

        assert wenlai_adapter.load_random_count == 1
        assert typing_adapter.text_read_only is True

    def test_wenlai_duplicate_load_request_is_ignored_at_bridge_boundary(self):
        typing_adapter, text_adapter, char_stats_adapter = self._create_mock_services()
        wenlai_adapter = DummyWenlaiAdapter()
        wenlai_adapter._text_loading = True
        bridge = Bridge(
            typing_adapter=typing_adapter,
            text_adapter=text_adapter,
            char_stats_adapter=char_stats_adapter,
            wenlai_adapter=wenlai_adapter,
            key_listener=None,
        )
        typing_adapter._typing_service.set_total_chars(4)
        typing_adapter.handleStartStatus(True)
        assert typing_adapter.text_read_only is False

        bridge.loadRandomWenlaiText()
        bridge.loadNextWenlaiSegmentWithScore()

        assert wenlai_adapter.load_random_count == 0
        assert wenlai_adapter.load_next_count == 0
        assert typing_adapter.text_read_only is False

    def test_bridge_forwards_local_article_catalog_slots_and_signals(self):
        typing_adapter, text_adapter, char_stats_adapter = self._create_mock_services()
        local_article_adapter = DummyLocalArticleAdapter()
        bridge = Bridge(
            typing_adapter=typing_adapter,
            text_adapter=text_adapter,
            char_stats_adapter=char_stats_adapter,
            local_article_adapter=local_article_adapter,
            key_listener=None,
        )
        catalogs: list[list] = []
        failures: list[str] = []
        bridge.localArticlesLoaded.connect(catalogs.append)
        bridge.localArticlesLoadFailed.connect(failures.append)
        scheduled: list[tuple] = []
        bridge._submit_to_thread_pool = lambda fn, success, failure: scheduled.append(
            (fn, success, failure)
        )

        bridge.loadLocalArticles()
        bridge.loadLocalArticleSegment("a1", 3, 500)
        local_article_adapter.localArticlesLoaded.emit([{"articleId": "a1"}])
        local_article_adapter.localArticlesLoadFailed.emit("失败")
        worker, on_success, _ = scheduled.pop()
        on_success(worker())

        assert local_article_adapter.load_articles_count == 1
        assert local_article_adapter.segment_requests == [("a1", 3, 500)]
        assert catalogs == [[{"articleId": "a1"}]]
        assert failures == ["失败"]

    def test_bridge_forwards_ziti_slots_signals_and_properties(self):
        typing_adapter, text_adapter, char_stats_adapter = self._create_mock_services()
        ziti_adapter = DummyZitiAdapter()
        bridge = Bridge(
            typing_adapter=typing_adapter,
            text_adapter=text_adapter,
            char_stats_adapter=char_stats_adapter,
            ziti_adapter=ziti_adapter,
            key_listener=None,
        )
        schemes: list[list] = []
        scheme_failures: list[str] = []
        loaded: list[tuple[str, int]] = []
        bridge.zitiSchemesLoaded.connect(schemes.append)
        bridge.zitiSchemeLoadFailed.connect(scheme_failures.append)
        bridge.zitiSchemeLoaded.connect(
            lambda name, count: loaded.append((name, count))
        )

        bridge.loadZitiSchemes()
        bridge.loadZitiScheme("小鹤")
        bridge.importZitiScheme("/tmp/scheme.txt")
        bridge.setZitiEnabled(True)
        ziti_adapter.schemesLoaded.emit([{"name": "小鹤", "entryCount": 1}])
        ziti_adapter.schemeLoadFailed.emit("失败")
        ziti_adapter.schemeLoaded.emit("小鹤", 1)

        assert ziti_adapter.load_schemes_count == 1
        assert ziti_adapter.loaded_scheme_names == ["小鹤"]
        assert ziti_adapter.imported_paths == ["/tmp/scheme.txt"]
        assert ziti_adapter.enabled_values == [True]
        assert bridge.zitiEnabled is True
        assert bridge.zitiCurrentScheme == "小鹤"
        assert bridge.getZitiHint("一") == "yi"
        assert schemes == [[{"name": "小鹤", "entryCount": 1}]]
        assert scheme_failures == ["失败"]
        assert loaded == [("小鹤", 1)]

    def test_bridge_forwards_trainer_catalog_slots_signals_and_properties(self):
        typing_adapter, text_adapter, char_stats_adapter = self._create_mock_services()
        trainer_adapter = DummyTrainerAdapter()
        bridge = Bridge(
            typing_adapter=typing_adapter,
            text_adapter=text_adapter,
            char_stats_adapter=char_stats_adapter,
            trainer_adapter=trainer_adapter,
            key_listener=None,
        )
        catalogs: list[list] = []
        failures: list[str] = []
        bridge.trainersLoaded.connect(catalogs.append)
        bridge.trainersLoadFailed.connect(failures.append)

        bridge.loadTrainers()
        trainer_adapter.trainersLoaded.emit([{"trainerId": "t1"}])
        trainer_adapter.trainersLoadFailed.emit("失败")

        assert trainer_adapter.load_trainers_count == 1
        assert bridge.trainerLoading is False
        assert catalogs == [[{"trainerId": "t1"}]]
        assert failures == ["失败"]

    def test_trainer_segment_prepares_non_ranking_typing_session(self):
        typing_adapter, text_adapter, char_stats_adapter = self._create_mock_services()
        session = TypingSessionContext()
        typing_adapter._session_context = session
        trainer_adapter = DummyTrainerAdapter()
        wenlai_adapter = DummyWenlaiAdapter()
        local_article_adapter = DummyLocalArticleAdapter()
        bridge = Bridge(
            typing_adapter=typing_adapter,
            text_adapter=text_adapter,
            char_stats_adapter=char_stats_adapter,
            wenlai_adapter=wenlai_adapter,
            local_article_adapter=local_article_adapter,
            trainer_adapter=trainer_adapter,
            key_listener=None,
        )
        loaded_segments: list[dict] = []
        loaded_texts: list[tuple[str, int, str]] = []
        bridge.trainerSegmentLoaded.connect(loaded_segments.append)
        bridge.textLoaded.connect(
            lambda content, text_id, label: loaded_texts.append(
                (content, text_id, label)
            )
        )
        bridge.setupSliceMode("天地玄黄宇宙洪荒", 4, 1, 0, 0, 0, 1, "retype")
        wenlai_adapter.emit_loaded_text()
        bridge.setTextId(88)

        bridge.loadTrainerSegment("t1", 2, 20)
        payload = {
            "trainerId": "t1",
            "title": "前500",
            "content": "天地玄黄",
            "index": 2,
            "total": 25,
            "groupSize": 20,
        }
        trainer_adapter.trainerSegmentLoaded.emit(payload)

        assert bridge.sliceMode is True
        assert trainer_adapter.segment_requests == [("t1", 2, 20)]
        assert local_article_adapter.clear_count == 1
        assert bridge.textId == 0
        assert session.source_mode.name == "SLICE"
        assert session.on_fail_action == "retype"
        assert loaded_segments == [payload]
        assert loaded_texts[-1] == ("天地玄黄", -1, "前500 2/25")
        assert typing_adapter.text_title == "前500 2/25"

    def test_setup_slice_mode_clears_sourced_backend_flags(self):
        typing_adapter, text_adapter, char_stats_adapter = self._create_mock_services()
        trainer_adapter = DummyTrainerAdapter()
        local_article_adapter = DummyLocalArticleAdapter()
        bridge = Bridge(
            typing_adapter=typing_adapter,
            text_adapter=text_adapter,
            char_stats_adapter=char_stats_adapter,
            trainer_adapter=trainer_adapter,
            local_article_adapter=local_article_adapter,
            key_listener=None,
        )

        # 模拟之前处于 trainer sourced 分片上下文
        bridge._coordinator.source_slice_backend = "trainer"
        bridge._coordinator.source_slice_trainer_id = "t1"
        bridge._coordinator.source_slice_group_size = 20

        # 切到 TypingPage 文本型分片
        bridge.setupSliceMode("天地玄黄宇宙洪荒", 4, 1, 0, 0, 0, 1, "retype")

        # 失败重打应走文本型 reload，不应回调 trainer adapter
        bridge.handleSliceRetype()

        assert bridge._coordinator.source_slice_backend is None
        assert bridge._coordinator.source_slice_trainer_id == ""
        assert trainer_adapter.segment_requests == []

    def test_typing_completed_clears_cursor_before_typing_ended(self):
        typing_adapter, _, _ = self._create_mock_services()
        session = TypingSessionContext()
        typing_adapter._session_context = session

        typing_adapter._typing_service.set_total_chars(1)
        typing_adapter._typing_service.set_plain_doc("中")
        typing_adapter._typing_service.state.is_started = True

        # 模拟已存在 cursor 但本次输入不触发着色路径（避免依赖 QTextCursor）
        typing_adapter._cursor = object()

        cursor_is_none_during_emit: list[bool] = []

        def _on_typing_ended() -> None:
            cursor_is_none_during_emit.append(typing_adapter._cursor is None)

        typing_adapter.typingEnded.connect(_on_typing_ended)

        original_handle = typing_adapter._typing_service.handle_committed_text

        def _complete_without_updates(
            s: str, grow_length: int
        ) -> tuple[list[tuple[int, str, bool]], bool]:
            updates, _ = original_handle(s, grow_length)
            return [], True

        typing_adapter._typing_service.handle_committed_text = _complete_without_updates
        try:
            typing_adapter.handleCommittedText("中", 1)
        finally:
            typing_adapter._typing_service.handle_committed_text = original_handle

        assert cursor_is_none_during_emit == [True]

    def test_committed_text_converts_utf16_growth_for_surrogate_pair(self):
        typing_adapter, _, _ = self._create_mock_services()
        service = typing_adapter._typing_service
        text = "𪸩耳，"
        service.set_total_chars(len(text))
        service.set_plain_doc(text)

        typing_adapter.handleCommittedText("𪸩", 2)
        typing_adapter.handleCommittedText("耳", 1)

        assert service.score_data.char_count == 2
        assert service.score_data.wrong_char_count == 0

    def test_coloring_converts_character_index_to_qt_utf16_position(self):
        typing_adapter, _, _ = self._create_mock_services()
        service = typing_adapter._typing_service
        text = "𪸩耳，"
        doc = QTextDocument(text)
        service.set_total_chars(len(text))
        service.set_plain_doc(text)
        typing_adapter._rich_doc = doc
        typing_adapter._cursor = QTextCursor(doc)

        typing_adapter.handleCommittedText("𪸩", 2)

        html_after_first_char = doc.toHtml()
        assert '<span style=" background-color:#808080;">𪸩</span>耳' in (
            html_after_first_char
        )

        typing_adapter.handleCommittedText("耳", 1)

        cursor = QTextCursor(doc)
        cursor.setPosition(2)
        ear_color = cursor.charFormat().background().color().name()

        assert ear_color == "#808080"

    def test_bridge_forwards_trainer_navigation_slots(self):
        typing_adapter, text_adapter, char_stats_adapter = self._create_mock_services()
        trainer_adapter = DummyTrainerAdapter()
        bridge = Bridge(
            typing_adapter=typing_adapter,
            text_adapter=text_adapter,
            char_stats_adapter=char_stats_adapter,
            trainer_adapter=trainer_adapter,
            key_listener=None,
        )

        bridge.loadCurrentTrainerSegment()
        bridge.loadNextTrainerSegment()
        bridge.loadPreviousTrainerSegment()
        bridge.shuffleCurrentTrainerGroup()

        assert trainer_adapter.current_count == 1
        assert trainer_adapter.next_count == 1
        assert trainer_adapter.previous_count == 1
        assert trainer_adapter.shuffle_count == 1

    def test_trainer_retype_uses_current_segment_not_reload(self):
        typing_adapter, text_adapter, char_stats_adapter = self._create_mock_services()
        session = TypingSessionContext()
        typing_adapter._session_context = session
        trainer_adapter = DummyTrainerAdapter()
        bridge = Bridge(
            typing_adapter=typing_adapter,
            text_adapter=text_adapter,
            char_stats_adapter=char_stats_adapter,
            trainer_adapter=trainer_adapter,
            key_listener=None,
        )

        bridge._coordinator.source_slice_backend = "trainer"
        bridge._coordinator.source_slice_trainer_id = "t1"
        bridge._coordinator.source_slice_group_size = 20
        typing_adapter.setup_sourced_slice_mode(
            slice_index=2,
            slice_total=10,
            on_fail_action="retype",
            key_stroke_min=0,
            speed_min=0,
            accuracy_min=0,
            pass_count_min=1,
        )

        bridge.handleSliceRetype()

        assert trainer_adapter.current_count == 1
        assert trainer_adapter.segment_requests == []

    def test_trainer_shuffle_retype_uses_shuffle_current_group(self):
        typing_adapter, text_adapter, char_stats_adapter = self._create_mock_services()
        session = TypingSessionContext()
        typing_adapter._session_context = session
        trainer_adapter = DummyTrainerAdapter()
        bridge = Bridge(
            typing_adapter=typing_adapter,
            text_adapter=text_adapter,
            char_stats_adapter=char_stats_adapter,
            trainer_adapter=trainer_adapter,
            key_listener=None,
        )

        bridge._coordinator.source_slice_backend = "trainer"
        bridge._coordinator.source_slice_trainer_id = "t1"
        bridge._coordinator.source_slice_group_size = 20
        typing_adapter.setup_sourced_slice_mode(
            slice_index=2,
            slice_total=10,
            on_fail_action="shuffle",
            key_stroke_min=0,
            speed_min=0,
            accuracy_min=0,
            pass_count_min=1,
        )

        bridge.handleSliceRetype()

        assert trainer_adapter.shuffle_count == 1
        assert trainer_adapter.segment_requests == []

    def test_local_article_progress_updates_after_async_next_segment_loaded(
        self, tmp_path
    ):
        from src.backend.integration.in_memory_segment_provider import (
            InMemorySegmentProvider,
        )
        from src.backend.integration.text_slice_progress_store import (
            TextSliceProgressStore,
        )
        from src.backend.application.usecases.text_session_usecase import (
            TextSessionUseCase,
        )
        from src.backend.models.dto.text_session import TextHandle, TextKind
        from src.backend.presentation.bridge import _compute_progress_key

        typing_adapter, text_adapter, char_stats_adapter = self._create_mock_services()
        session = TypingSessionContext()
        typing_adapter._session_context = session
        local_article_adapter = DummyLocalArticleAdapter()
        store = TextSliceProgressStore(tmp_path / "progress.json")
        bridge = Bridge(
            typing_adapter=typing_adapter,
            text_adapter=text_adapter,
            char_stats_adapter=char_stats_adapter,
            local_article_adapter=local_article_adapter,
            slice_progress_usecase=SliceProgressUseCase(store),
            key_listener=None,
        )

        # 通过 TextSessionUseCase 初始化分片状态
        content = (
            "第一段" * 50
            + "第二段" * 50
            + "第三段" * 50
            + "第四段" * 50
            + "第五段" * 50
        )
        provider = InMemorySegmentProvider(content)
        handle = TextHandle(
            kind=TextKind.LOCAL_ARTICLE,
            identifier="a1",
            title="长文",
            char_count=len(content),
            version="1",
        )
        usecase = TextSessionUseCase(provider, handle)
        text_adapter._text_session_usecase = usecase
        text_adapter._session_slice_size = 100

        key = _compute_progress_key("local_article", "a1")
        store.save_progress(
            key,
            "长文",
            {
                "current_slice": 2,
                "total_slices": 5,
                "slice_size": 100,
                "metrics": {},
            },
        )
        bridge._coordinator.source_slice_backend = "local_article"
        bridge._coordinator.source_slice_article_id = "a1"
        bridge._coordinator.source_slice_segment_size = 100
        bridge._coordinator.source_slice_title = "长文"
        typing_adapter.setup_sourced_slice_mode(2, 5, on_fail_action="none")

        bridge.loadNextSlice()

        entry, _ = bridge._find_progress(key, "长文")
        assert entry is not None
        assert entry["current_slice"] == 3

    def test_trainer_progress_updates_after_async_next_segment_loaded(self, tmp_path):
        from src.backend.integration.text_slice_progress_store import (
            TextSliceProgressStore,
        )
        from src.backend.presentation.bridge import _compute_progress_key

        typing_adapter, text_adapter, char_stats_adapter = self._create_mock_services()
        session = TypingSessionContext()
        typing_adapter._session_context = session
        trainer_adapter = DummyTrainerAdapter()
        store = TextSliceProgressStore(tmp_path / "progress.json")
        bridge = Bridge(
            typing_adapter=typing_adapter,
            text_adapter=text_adapter,
            char_stats_adapter=char_stats_adapter,
            trainer_adapter=trainer_adapter,
            slice_progress_usecase=SliceProgressUseCase(store),
            key_listener=None,
        )
        key = _compute_progress_key("trainer", "t1")
        store.save_progress(
            key,
            "前500",
            {
                "current_slice": 2,
                "total_slices": 5,
                "slice_size": 100,
                "metrics": {},
            },
        )
        bridge._coordinator.source_slice_backend = "trainer"
        bridge._coordinator.source_slice_trainer_id = "t1"
        bridge._coordinator.source_slice_group_size = 100
        typing_adapter.setup_sourced_slice_mode(2, 5, on_fail_action="none")

        bridge.loadNextSlice()
        assert trainer_adapter.next_count == 1
        trainer_adapter.trainerSegmentLoaded.emit(
            {
                "trainerId": "t1",
                "title": "前500",
                "content": "第三段",
                "index": 3,
                "total": 5,
                "groupSize": 100,
            }
        )

        entry, _ = bridge._find_progress(key, "前500")
        assert entry is not None
        assert entry["current_slice"] == 3


def test_progress_key_consistency_between_save_and_lookup():
    """验证 full_shuffle 路径的进度 key 在保存和查找时一致。

    回归测试：之前 collectSliceResult 用 _compute_progress_key("custom_text", shuffled_text)
    生成 key，但 QML 用 getProgressKey("local_article", articleId) 查找，
    两个 key 格式不同导致 hash 查找永远失败，只能靠 title 回退匹配旧条目。
    """
    import hashlib
    import tempfile
    from pathlib import Path
    from src.backend.presentation.bridge import _compute_progress_key
    from src.backend.integration.text_slice_progress_store import TextSliceProgressStore

    # 1. 验证 _compute_progress_key 返回一致的格式
    key_from_qml = _compute_progress_key("local_article", "42")
    assert key_from_qml == "__local_article__:42"

    # 2. 验证 store 的 save/get/delete 循环使用一致的 key
    with tempfile.TemporaryDirectory() as td:
        store_path = Path(td) / "progress.json"
        store = TextSliceProgressStore(store_path)

        # 模拟 collectSliceResult 保存进度（使用 local_article 前缀 key）
        progress_data = {
            "last_accessed": "2026-05-29T10:00:00",
            "total_slices": 10,
            "current_slice": 3,
            "slice_size": 100,
            "slice_pass_counts": [1, 1, 0],
            "slice_stats": [],
            "metrics": {},
            "slice_metrics": [],
            "shuffle_seed": 12345,
        }
        store.save_progress(key_from_qml, "前五百", progress_data)

        # 3. 验证 _find_progress 的 hash 查找逻辑能找到刚保存的条目
        #    （模拟 bridge._find_progress 的行为）
        data = store.load()
        hash_key = hashlib.sha256(key_from_qml.encode("utf-8")).hexdigest()
        entry = data.get(hash_key)
        assert entry is not None, f"hash lookup failed for key '{key_from_qml}'"
        assert entry["text_title"] == "前五百"
        assert entry["current_slice"] == 3
        assert entry["shuffle_seed"] == 12345

        # 4. 验证 delete_by_hash_key 能正确删除
        store.delete_by_hash_key(hash_key)
        data_after = store.load()
        assert hash_key not in data_after

    # 5. 验证 custom_text 路径也一致
    custom_text = "这是一段测试文本"
    key_custom = _compute_progress_key("custom_text", custom_text)
    assert key_custom.startswith("__custom_text__:")
    expected_hash = hashlib.sha256(custom_text.encode("utf-8")).hexdigest()[:16]
    assert key_custom == f"__custom_text__:{expected_hash}"


def test_ott_progress_key_uses_protocol_identity():
    from src.backend.presentation.bridge import _compute_progress_key

    key = _compute_progress_key("ott", "127.0.0.1:18888:ent_a@rev_b")
    assert key == "ott:127.0.0.1:18888:ent_a@rev_b"


def test_find_progress_title_scan_prefers_newest():
    """验证 title 回退扫描优先返回 last_accessed 最新的条目。

    回归测试：旧版 JSON 中存在大量同标题旧条目（如"前五百 2/50"），
    title 扫描返回第一个匹配项（最早的旧条目），而非最新的进度。
    """
    import tempfile
    from pathlib import Path
    from src.backend.integration.text_slice_progress_store import TextSliceProgressStore
    from src.backend.presentation.bridge import Bridge
    from unittest.mock import MagicMock

    with tempfile.TemporaryDirectory() as td:
        store_path = Path(td) / "progress.json"
        store = TextSliceProgressStore(store_path)

        # 模拟旧数据：多个同标题条目，最早插入的最先被遍历
        old_entry = {
            "text_title": "前五百 2/50",
            "current_slice": 2,
            "total_slices": 50,
            "last_accessed": "2025-01-01T00:00:00",
            "shuffle_seed": None,
        }
        new_entry = {
            "text_title": "前五百 1/50",
            "current_slice": 1,
            "total_slices": 50,
            "last_accessed": "2026-05-29T10:00:00",
            "shuffle_seed": 850682343,
        }
        # 保存顺序：旧条目在前
        store.save_progress("old_text_1", "前五百 2/50", old_entry)
        store.save_progress("old_text_2", "前五百 1/50", new_entry)

        # 用 Bridge 的 _find_progress 做 title 扫描（模拟 hash 查找失败的情况）
        bridge = Bridge(
            typing_adapter=MagicMock(),
            text_adapter=MagicMock(),
            char_stats_adapter=MagicMock(),
            key_listener=None,
        )
        bridge._slice_progress_usecase = SliceProgressUseCase(store)

        # hash 查找一定失败（key 不存在于 JSON）
        entry, key = bridge._find_progress("__local_article__:999", "前五百")
        assert entry is not None, "title scan should find entry"
        # 应该返回最新的条目（last_accessed 更大）
        assert entry["shuffle_seed"] == 850682343, (
            f"expected newest entry (seed=850682343), got seed={entry.get('shuffle_seed')}"
        )


def test_full_shuffle_save_restore_cycle():
    """端到端验证：full_shuffle 路径的进度保存和恢复。

    模拟完整的 save → lookup → restore 流程，
    验证 _progress_key_override 使得 key 在保存和查找时一致。
    """
    import tempfile
    from pathlib import Path
    from src.backend.presentation.bridge import Bridge, _compute_progress_key
    from src.backend.integration.text_slice_progress_store import TextSliceProgressStore

    with tempfile.TemporaryDirectory() as td:
        store = TextSliceProgressStore(Path(td) / "progress.json")
        bridge = Bridge(
            typing_adapter=MagicMock(),
            text_adapter=MagicMock(),
            char_stats_adapter=MagicMock(),
            key_listener=None,
        )
        bridge._slice_progress_usecase = SliceProgressUseCase(store)

        article_id = "前五百-abc123def456"
        article_title = "前五百"

        # 1. 模拟 full_shuffle 路径设置 _progress_key_override
        bridge._progress_key_override = _compute_progress_key(
            "local_article", article_id
        )
        expected_key = f"__local_article__:{article_id}"

        # 2. 模拟 collectSliceResult 保存进度
        #    （使用 _progress_key_override 作为 key）
        progress = {
            "last_accessed": "2026-05-30T10:00:00",
            "total_slices": 50,
            "current_slice": 3,
            "slice_size": 100,
            "slice_pass_counts": [1, 1, 0],
            "slice_stats": [],
            "metrics": {},
            "slice_metrics": [],
            "shuffle_seed": 999999,
            "advance_mode": "sequential",
        }
        store.save_progress(expected_key, article_title, progress)

        # 3. 验证 hash 查找能找到刚保存的条目
        entry, hash_key = bridge._find_progress(expected_key, article_title)
        assert entry is not None, "hash lookup should find entry"
        assert entry["current_slice"] == 3
        assert entry["shuffle_seed"] == 999999
        assert entry["text_title"] == article_title

        # 4. 验证 prepareSliceProgressRestore 能正确恢复
        bridge._pending_restored_progress = None
        bridge._pending_restore_key = ""
        bridge.prepareSliceProgressRestore(expected_key, article_title)
        assert bridge._pending_restored_progress is not None
        assert bridge._pending_restored_progress["shuffle_seed"] == 999999
        assert bridge._pending_restore_key == hash_key

        # 5. 验证 applySliceProgressRestore 能返回进度且不删除
        store.save_progress(expected_key, article_title, progress)
        result = bridge.applySliceProgressRestore(expected_key, True, article_title)
        import json

        restored = json.loads(result)
        assert restored["shuffle_seed"] == 999999
        assert restored["current_slice"] == 3

        # 6. 验证恢复后进度仍保留在存储中（由 collectSliceResult 自然覆盖）
        entry2, _ = bridge._find_progress(expected_key, article_title)
        assert entry2 is not None, "progress should persist after restore"
        assert entry2["current_slice"] == 3

        # 7. 验证 restore=False 时删除进度
        result2 = bridge.applySliceProgressRestore(expected_key, False, article_title)
        assert result2 == ""
        entry3, _ = bridge._find_progress(expected_key, article_title)
        assert entry3 is None, "progress should be deleted when restore=False"

        # 7. 验证 save_progress 按 hash key 覆盖同源条目
        store.save_progress(expected_key, article_title, progress)
        # 再次保存不同 slice 的进度（同 key，应覆盖）
        progress2 = dict(progress, current_slice=5, slice_size=200)
        store.save_progress(expected_key, article_title, progress2)
        entry4, _ = bridge._find_progress(expected_key, article_title)
        assert entry4 is not None
        assert entry4["current_slice"] == 5
        assert entry4["slice_size"] == 200


class _FakeRegistryAdapter(QObject):
    """测试用 registry adapter：直接操作真实 RuntimeConfig，模拟面板侧订阅操作。"""

    reposChanged = Signal(list)
    reposLoadFailed = Signal(str)
    reposLoadingChanged = Signal()
    entriesLoaded = Signal(list)
    entriesLoadFailed = Signal(str)
    entriesLoadingChanged = Signal()
    refreshingRepoChanged = Signal()
    refreshingAuthorityChanged = Signal()

    def __init__(self, runtime_config: RuntimeConfig):
        super().__init__()
        self._runtime_config = runtime_config

    def addRepo(self, url: str) -> None:
        self._runtime_config.add_source_repo(url)

    def removeRepo(self, url: str) -> None:
        self._runtime_config.remove_source_repo(url)

    def setRepoEnabled(self, url: str, enabled: bool) -> None:
        self._runtime_config.set_source_repo_enabled(url, enabled)

    def setRepoPinnedRef(self, url: str, ref: str) -> None:
        self._runtime_config.set_source_repo_pinned_ref(url, ref)


class TestBridgeRegistryRepoSignals:
    """Bridge 订阅槽经 registry_adapter 转发并持久化到 source_repos。"""

    def _make_bridge(self, tmp_path):
        char_stats_service = CharStatsService(repository=NoopCharStatsRepository())
        typing_service = TypingService(char_stats_service=char_stats_service)

        score_gateway = MagicMock(spec=ScoreGateway)
        runtime_config = RuntimeConfig(_config_path=str(tmp_path / "config.json"))

        text_gateway = MagicMock()
        text_gateway.plan_load.return_value = DummySource(
            key="test",
            local_path="test.txt",
        )
        text_gateway.load_from_plan.return_value = (
            True,
            FetchedText(content="test text", text_id=123, title="测试标题"),
            "",
        )
        load_text_usecase = LoadTextUseCase(
            text_gateway=text_gateway,
            clipboard_reader=MagicMock(),
        )
        typing_adapter = TypingAdapter(
            typing_service=typing_service,
            score_gateway=score_gateway,
        )
        text_adapter = TextAdapter(
            runtime_config=runtime_config,
            load_text_usecase=load_text_usecase,
            local_text_loader=MagicMock(),
        )
        text_adapter._thread_pool = DeferredThreadPool()
        char_stats_adapter = CharStatsAdapter(char_stats_service=char_stats_service)
        char_stats_adapter._thread_pool = SyncThreadPool()
        bridge = Bridge(
            typing_adapter=typing_adapter,
            text_adapter=text_adapter,
            char_stats_adapter=char_stats_adapter,
            registry_adapter=_FakeRegistryAdapter(runtime_config),
        )
        return bridge, runtime_config

    def test_repo_slots_forward_to_registry_adapter(self, tmp_path):
        """addRepo/removeRepo/setRepoEnabled 应更新 source_repos 订阅配置。"""
        bridge, runtime_config = self._make_bridge(tmp_path)

        bridge.addRepo("https://a.org/repo.json")
        repos = [(r.url, r.enabled) for r in runtime_config.source_repos.repos]
        assert repos == [("https://a.org/repo.json", True)]

        bridge.setRepoEnabled("https://a.org/repo.json", False)
        repos = [(r.url, r.enabled) for r in runtime_config.source_repos.repos]
        assert repos == [("https://a.org/repo.json", False)]

        bridge.removeRepo("https://a.org/repo.json")
        assert runtime_config.source_repos.repos == []

    def test_set_repo_pinned_ref_slot_forwards_and_persists(self, tmp_path):
        """D2-part2：Bridge.setRepoPinnedRef 经适配器持久化 pinned_ref。

        钉扎 → 写盘；非法 ref → 不写盘（保持旧值）；空 ref → 清除钉扎。
        """
        bridge, runtime_config = self._make_bridge(tmp_path)
        url = (
            "https://raw.githubusercontent.com/whynusn/ott-source-hub/"
            "main/ott-repo.json"
        )
        bridge.addRepo(url)

        bridge.setRepoPinnedRef(url, "v1.2.3")
        assert runtime_config.source_repos.repos[0].pinned_ref == "v1.2.3"

        bridge.setRepoPinnedRef(url, "bad/ref")
        assert runtime_config.source_repos.repos[0].pinned_ref == "v1.2.3"

        bridge.setRepoPinnedRef(url, "")
        assert runtime_config.source_repos.repos[0].pinned_ref == ""

    def test_set_registry_urls_noop_does_not_revive_subscription(self, tmp_path):
        """P2 场景：setRegistryUrls 是兼容占位，不复活已禁用订阅。"""
        bridge, runtime_config = self._make_bridge(tmp_path)
        bridge.addRepo("https://a.org/repo.json")
        bridge.setRepoEnabled("https://a.org/repo.json", False)

        # 设置页"应用"传空 primary（旧字段已随 ADR-013 移除，本槽为兼容占位）
        bridge.setRegistryUrls("", "")
        repos = [(r.url, r.enabled) for r in runtime_config.source_repos.repos]
        assert repos == [("https://a.org/repo.json", False)], (
            f"禁用订阅不应被复活: {repos}"
        )
