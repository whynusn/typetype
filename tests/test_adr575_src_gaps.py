"""ADR-575：bridge.py 分段三属性代理段（行 1042–1294）剩余单点盲区目标测试。

范围：打字/文本适配器标量属性代理（textReadOnly … typingProgress）+
注册表守卫属性（reposLoading / federatedEntriesLoading /
refreshingFederatedRepo / refreshingFederatedSource /
refreshingFederatedSources）+ scriptsEnabled / penalizedSpeedEnabled /
chordModeEnabled + todayTypedChars / totalTypedChars +
_build_window_title 全分支 + windowTitle 委托 + 晴发文标量属性代理
（wenlaiLoading … wenlaiStrictLength）+ localArticleLoading /
trainerLoading / zitiLoadedCount。

夹具：Bridge.__new__ + QObject.__init__ 补 C++ 初始化（同
test_adr573/574_src_gaps.py；只 __new__ 不初始化时信号连接报
"Signal source has been deleted"）；adapters 一律 MagicMock，行为属性
逐则显式赋值（MagicMock 默认返回值 truthy，不可依赖）；Qt @Property
一律按属性访问、不可调用（ADR-574 教训）。
"""

from types import SimpleNamespace
from unittest.mock import MagicMock

from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge


def _build_bridge(**attrs):
    bridge = Bridge.__new__(Bridge)
    QObject.__init__(bridge)
    bridge._typing_adapter = MagicMock()
    bridge._typing_adapter.is_started = False
    bridge._typing_adapter.text_read_only = False
    bridge._typing_adapter.text_title = ""
    bridge._typing_adapter.char_num = "0/0"
    bridge._typing_adapter.is_paused = False
    bridge._text_adapter = MagicMock()
    bridge._registry_adapter = None
    bridge._wenlai_adapter = None
    bridge._local_article_adapter = None
    bridge._trainer_adapter = None
    bridge._ziti_adapter = None
    bridge._typing_totals_gateway = None
    bridge._is_special_platform = False
    bridge._text_id = 0
    for key, value in attrs.items():
        setattr(bridge, key, value)
    return bridge


class TestTypingTextScalarProxies:
    def test_text_read_only(self):
        bridge = _build_bridge()
        bridge._typing_adapter.text_read_only = True

        assert bridge.textReadOnly is True

    def test_text_loading(self):
        bridge = _build_bridge()
        bridge._text_adapter.text_loading = True

        assert bridge.textLoading is True

    def test_default_text_source_key(self):
        bridge = _build_bridge()
        bridge._text_adapter.get_default_source_key.return_value = "local"

        assert bridge.defaultTextSourceKey == "local"

    def test_startup_text_source_key(self):
        bridge = _build_bridge()
        bridge._text_adapter.get_startup_source_key.return_value = "ott"

        assert bridge.startupTextSourceKey == "ott"

    def test_default_text_title(self):
        bridge = _build_bridge()
        bridge._text_adapter.get_default_source_label.return_value = "本地文库"

        assert bridge.defaultTextTitle == "本地文库"

    def test_text_title(self):
        bridge = _build_bridge()
        bridge._typing_adapter.text_title = "标题"

        assert bridge.textTitle == "标题"

    def test_text_source_options(self):
        bridge = _build_bridge()
        bridge._text_adapter.get_source_options.return_value = [{"key": "a"}]

        assert bridge.textSourceOptions == [{"key": "a"}]

    def test_total_time(self):
        bridge = _build_bridge()
        bridge._typing_adapter.total_time = 12.5

        assert bridge.totalTime == 12.5

    def test_type_speed(self):
        bridge = _build_bridge()
        bridge._typing_adapter.type_speed = 100.0

        assert bridge.typeSpeed == 100.0

    def test_key_stroke(self):
        bridge = _build_bridge()
        bridge._typing_adapter.key_stroke = 3.0

        assert bridge.keyStroke == 3.0

    def test_code_length(self):
        bridge = _build_bridge()
        bridge._typing_adapter.code_length = 2.5

        assert bridge.codeLength == 2.5

    def test_wrong_num(self):
        bridge = _build_bridge()
        bridge._typing_adapter.wrong_num = 3

        assert bridge.wrongNum == 3

    def test_backspace(self):
        bridge = _build_bridge()
        bridge._typing_adapter.backspace_count = 5

        assert bridge.backspace == 5

    def test_correction(self):
        bridge = _build_bridge()
        bridge._typing_adapter.correction_count = 2

        assert bridge.correction == 2

    def test_key_accuracy(self):
        bridge = _build_bridge()
        bridge._typing_adapter.key_accuracy = 0.97

        assert bridge.keyAccuracy == 0.97

    def test_char_num(self):
        bridge = _build_bridge()
        bridge._typing_adapter.char_num = "7/10"

        assert bridge.charNum == "7/10"

    def test_typing_progress(self):
        bridge = _build_bridge()
        bridge._typing_adapter.typing_progress = 0.7

        assert bridge.typingProgress == 0.7


class TestRegistryGuardedProxies:
    def test_repos_loading_present(self):
        bridge = _build_bridge(_registry_adapter=MagicMock())
        bridge._registry_adapter.repos_loading = True

        assert bridge.reposLoading is True

    def test_repos_loading_absent(self):
        bridge = _build_bridge(_registry_adapter=None)

        assert bridge.reposLoading is False

    def test_federated_entries_loading_present(self):
        bridge = _build_bridge(_registry_adapter=MagicMock())
        bridge._registry_adapter.entries_loading = True

        assert bridge.federatedEntriesLoading is True

    def test_federated_entries_loading_absent(self):
        bridge = _build_bridge(_registry_adapter=None)

        assert bridge.federatedEntriesLoading is False

    def test_refreshing_federated_repo_present(self):
        bridge = _build_bridge(_registry_adapter=MagicMock())
        bridge._registry_adapter.refreshing_repo = "repo-x"

        assert bridge.refreshingFederatedRepo == "repo-x"

    def test_refreshing_federated_repo_absent(self):
        bridge = _build_bridge(_registry_adapter=None)

        assert bridge.refreshingFederatedRepo == ""

    def test_refreshing_federated_source_present(self):
        bridge = _build_bridge(_registry_adapter=MagicMock())
        bridge._registry_adapter.refreshing_authority = "auth-y"

        assert bridge.refreshingFederatedSource == "auth-y"

    def test_refreshing_federated_source_absent(self):
        bridge = _build_bridge(_registry_adapter=None)

        assert bridge.refreshingFederatedSource == ""

    def test_refreshing_federated_sources_present(self):
        bridge = _build_bridge(_registry_adapter=MagicMock())
        bridge._registry_adapter.refreshing_authorities = ["a", "b"]

        assert bridge.refreshingFederatedSources == ["a", "b"]

    def test_refreshing_federated_sources_absent(self):
        bridge = _build_bridge(_registry_adapter=None)

        assert bridge.refreshingFederatedSources == []


class TestScriptsPenalizedChord:
    def test_scripts_enabled_true(self):
        bridge = _build_bridge()
        bridge._text_adapter.runtime_config.ott.scripts_enabled = True

        assert bridge.scriptsEnabled is True

    def test_scripts_enabled_false(self):
        bridge = _build_bridge()
        bridge._text_adapter.runtime_config.ott.scripts_enabled = False

        assert bridge.scriptsEnabled is False

    def test_penalized_speed_enabled_true(self):
        bridge = _build_bridge()
        bridge._text_adapter.runtime_config = SimpleNamespace(
            typing=SimpleNamespace(penalized_speed_enabled=True)
        )

        assert bridge.penalizedSpeedEnabled is True

    def test_penalized_speed_enabled_false(self):
        bridge = _build_bridge()
        bridge._text_adapter.runtime_config = SimpleNamespace(
            typing=SimpleNamespace(penalized_speed_enabled=False)
        )

        assert bridge.penalizedSpeedEnabled is False

    def test_penalized_speed_no_runtime_config(self):
        bridge = _build_bridge()
        bridge._text_adapter.runtime_config = None

        assert bridge.penalizedSpeedEnabled is False

    def test_penalized_speed_no_typing_section(self):
        bridge = _build_bridge()
        bridge._text_adapter.runtime_config = SimpleNamespace(typing=None)

        assert bridge.penalizedSpeedEnabled is False

    def test_chord_mode_enabled_true(self):
        bridge = _build_bridge()
        bridge._text_adapter.runtime_config = SimpleNamespace(
            typing=SimpleNamespace(chord_mode_enabled=True)
        )

        assert bridge.chordModeEnabled is True

    def test_chord_mode_enabled_false(self):
        bridge = _build_bridge()
        bridge._text_adapter.runtime_config = SimpleNamespace(
            typing=SimpleNamespace(chord_mode_enabled=False)
        )

        assert bridge.chordModeEnabled is False

    def test_chord_mode_no_runtime_config(self):
        bridge = _build_bridge()
        bridge._text_adapter.runtime_config = None

        assert bridge.chordModeEnabled is False

    def test_chord_mode_no_typing_section(self):
        bridge = _build_bridge()
        bridge._text_adapter.runtime_config = SimpleNamespace(typing=None)

        assert bridge.chordModeEnabled is False


class TestTypingTotals:
    def test_today_typed_chars_present(self):
        bridge = _build_bridge(_typing_totals_gateway=MagicMock())
        bridge._typing_totals_gateway.today_chars = 123

        assert bridge.todayTypedChars == 123

    def test_today_typed_chars_absent(self):
        bridge = _build_bridge(_typing_totals_gateway=None)

        assert bridge.todayTypedChars == 0

    def test_total_typed_chars_present(self):
        bridge = _build_bridge(_typing_totals_gateway=MagicMock())
        bridge._typing_totals_gateway.total_chars = 456

        assert bridge.totalTypedChars == 456

    def test_total_typed_chars_absent(self):
        bridge = _build_bridge(_typing_totals_gateway=None)

        assert bridge.totalTypedChars == 0


def _wenlai_bridge(**typing_attrs):
    bridge = _build_bridge(_wenlai_adapter=MagicMock())
    bridge._typing_adapter.is_paused = typing_attrs.get("is_paused", False)
    bridge._typing_adapter.char_num = typing_attrs.get("char_num", "0/0")
    bridge._typing_adapter.text_title = typing_attrs.get("text_title", "")
    bridge._wenlai_adapter.is_active = typing_attrs.get("is_active", True)
    bridge._wenlai_adapter.current_text = typing_attrs.get("current_text")
    return bridge


class TestBuildWindowTitle:
    def test_wenlai_active_full(self):
        bridge = _wenlai_bridge(
            is_paused=True,
            char_num="5/20",
            current_text=SimpleNamespace(difficulty_text="困难", title="文章"),
        )

        assert bridge._build_window_title() == "TypeType 暂停 困难 5/20 文章"

    def test_wenlai_active_bare(self):
        bridge = _wenlai_bridge(
            is_paused=False,
            char_num="5/20",
            current_text=SimpleNamespace(difficulty_text="", title=""),
        )

        assert bridge._build_window_title() == "TypeType 5/20"

    def test_wenlai_inactive_falls_back_to_standard(self):
        bridge = _wenlai_bridge(
            is_active=False, is_paused=False, char_num="3/10", text_title="本地文"
        )

        assert bridge._build_window_title() == "TypeType 3/10 本地文"

    def test_wenlai_adapter_none_standard_paused_no_title(self):
        bridge = _build_bridge()
        bridge._typing_adapter.is_paused = True
        bridge._typing_adapter.char_num = "0/0"
        bridge._typing_adapter.text_title = ""

        assert bridge._build_window_title() == "TypeType 暂停"

    def test_standard_zero_progress_with_title(self):
        bridge = _build_bridge()
        bridge._typing_adapter.is_paused = False
        bridge._typing_adapter.char_num = "0/0"
        bridge._typing_adapter.text_title = "标题"

        assert bridge._build_window_title() == "TypeType 标题"

    def test_wenlai_active_no_current_text_falls_back(self):
        bridge = _wenlai_bridge(
            is_active=True, is_paused=False, char_num="1/2", current_text=None
        )

        assert bridge._build_window_title() == "TypeType 1/2"

    def test_window_title_delegates(self):
        bridge = _wenlai_bridge(
            is_paused=True,
            char_num="5/20",
            current_text=SimpleNamespace(difficulty_text="困难", title="文章"),
        )

        assert bridge.windowTitle == "TypeType 暂停 困难 5/20 文章"


class TestWenlaiScalarProxies:
    def test_wenlai_loading_present(self):
        bridge = _build_bridge(_wenlai_adapter=MagicMock())
        bridge._wenlai_adapter.text_loading = True

        assert bridge.wenlaiLoading is True

    def test_wenlai_loading_absent(self):
        bridge = _build_bridge(_wenlai_adapter=None)

        assert bridge.wenlaiLoading is False

    def test_wenlai_logged_in_present(self):
        bridge = _build_bridge(_wenlai_adapter=MagicMock())
        bridge._wenlai_adapter.logged_in = True

        assert bridge.wenlaiLoggedIn is True

    def test_wenlai_logged_in_absent(self):
        bridge = _build_bridge(_wenlai_adapter=None)

        assert bridge.wenlaiLoggedIn is False

    def test_wenlai_current_user_present(self):
        bridge = _build_bridge(_wenlai_adapter=MagicMock())
        bridge._wenlai_adapter.current_user = "user1"

        assert bridge.wenlaiCurrentUser == "user1"

    def test_wenlai_current_user_absent(self):
        bridge = _build_bridge(_wenlai_adapter=None)

        assert bridge.wenlaiCurrentUser == ""

    def test_wenlai_segment_mode_present(self):
        bridge = _build_bridge(_wenlai_adapter=MagicMock())
        bridge._wenlai_adapter.segment_mode = "auto"

        assert bridge.wenlaiSegmentMode == "auto"

    def test_wenlai_segment_mode_absent(self):
        bridge = _build_bridge(_wenlai_adapter=None)

        assert bridge.wenlaiSegmentMode == "manual"

    def test_wenlai_base_url_present(self):
        bridge = _build_bridge(_wenlai_adapter=MagicMock())
        bridge._wenlai_adapter.base_url = "https://example.com"

        assert bridge.wenlaiBaseUrl == "https://example.com"

    def test_wenlai_base_url_absent(self):
        bridge = _build_bridge(_wenlai_adapter=None)

        assert bridge.wenlaiBaseUrl == ""

    def test_wenlai_length_present(self):
        bridge = _build_bridge(_wenlai_adapter=MagicMock())
        bridge._wenlai_adapter.length = 500

        assert bridge.wenlaiLength == 500

    def test_wenlai_length_absent(self):
        bridge = _build_bridge(_wenlai_adapter=None)

        assert bridge.wenlaiLength == 0

    def test_wenlai_difficulty_level_present(self):
        bridge = _build_bridge(_wenlai_adapter=MagicMock())
        bridge._wenlai_adapter.difficulty_level = 3

        assert bridge.wenlaiDifficultyLevel == 3

    def test_wenlai_difficulty_level_absent(self):
        bridge = _build_bridge(_wenlai_adapter=None)

        assert bridge.wenlaiDifficultyLevel == 0

    def test_wenlai_category_present(self):
        bridge = _build_bridge(_wenlai_adapter=MagicMock())
        bridge._wenlai_adapter.category = "小说"

        assert bridge.wenlaiCategory == "小说"

    def test_wenlai_category_absent(self):
        bridge = _build_bridge(_wenlai_adapter=None)

        assert bridge.wenlaiCategory == ""

    def test_wenlai_strict_length_present(self):
        bridge = _build_bridge(_wenlai_adapter=MagicMock())
        bridge._wenlai_adapter.strict_length = True

        assert bridge.wenlaiStrictLength is True

    def test_wenlai_strict_length_absent(self):
        bridge = _build_bridge(_wenlai_adapter=None)

        assert bridge.wenlaiStrictLength is False


class TestLocalTrainerZitiProxies:
    def test_local_article_loading_present(self):
        bridge = _build_bridge(_local_article_adapter=MagicMock())
        bridge._local_article_adapter.local_article_loading = True

        assert bridge.localArticleLoading is True

    def test_local_article_loading_absent(self):
        bridge = _build_bridge(_local_article_adapter=None)

        assert bridge.localArticleLoading is False

    def test_trainer_loading_present(self):
        bridge = _build_bridge(_trainer_adapter=MagicMock())
        bridge._trainer_adapter.trainer_loading = True

        assert bridge.trainerLoading is True

    def test_trainer_loading_absent(self):
        bridge = _build_bridge(_trainer_adapter=None)

        assert bridge.trainerLoading is False

    def test_ziti_loaded_count_present(self):
        bridge = _build_bridge(_ziti_adapter=MagicMock())
        bridge._ziti_adapter.loaded_count = 7

        assert bridge.zitiLoadedCount == 7

    def test_ziti_loaded_count_absent(self):
        bridge = _build_bridge(_ziti_adapter=None)

        assert bridge.zitiLoadedCount == 0
