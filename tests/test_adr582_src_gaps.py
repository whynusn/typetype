"""ADR-582：bridge.py 分段十（行 2970–3173）剩余单点盲区目标测试。

范围：loadZitiSchemes / loadZitiScheme / importZitiScheme /
openZitiFileDialog / setZitiEnabled / getZitiHint / requestShuffle /
copyToClipboard / _copy_text_to_clipboard / sliceMode / totalSliceCount /
sliceIndex / slicePassCount / startFileTextSession / setupSliceMode。
缺口来源：全量 coverage（ADR-581 轮，
hidden_files/coverage_adr581_src.txt）：bridge.py 81%（2423 句 /
370 缺失），本段缺失 2972->exit, 2977->exit, 2982->exit, 2988-2997,
3001->exit, 3007, 3023-3036, 3041, 3045, 3049, 3051->exit, 3064, 3068,
3072, 3086-3110, 3133, 3140-3141, 3148-3159。

夹具：Bridge.__new__ + QObject.__init__ 补 C++ 初始化（同
test_adr573/574/575/576/577/578/579/580/581_src_gaps.py）；adapters 一律
MagicMock，行为属性逐则显式赋值（MagicMock 默认返回值 truthy，不可
依赖；_typing_adapter.is_slice_mode 缺省 False）；信号用 connect 抓
取，只断言状态 / 信号 / 行为，不断言文案；openZitiFileDialog 用
_FakeFileDialog 隔离真实 QFileDialog（同 test_adr579_src_gaps.py）；
剪贴板路径一律用假 QGuiApplication 承接，绝不调真实
clipboard().setText()（offscreen 下会段错误，见
test_adr459_char_stats_worker.py 的 _ensure_app 注释）。
"""

import random
import types
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QObject

from src.backend.models.dto.text_session import TextKind
from src.backend.presentation.bridge import Bridge

_PENDING = {
    "key_stroke_min": 100.0,
    "speed_min": 60,
    "accuracy_min": 95,
    "pass_count_min": 2,
    "on_fail_action": "retry",
    "auto_decrease_enabled": True,
    "key_stroke_decrease": 5.0,
    "speed_decrease": 3,
    "accuracy_decrease": 2,
}


def _build_bridge(**attrs):
    bridge = Bridge.__new__(Bridge)
    QObject.__init__(bridge)
    bridge._typing_adapter = MagicMock()
    bridge._typing_adapter.is_slice_mode.return_value = False
    bridge._text_adapter = MagicMock()
    bridge._text_adapter.runtime_config = None
    bridge._char_stats_adapter = MagicMock()
    bridge._coordinator = MagicMock()
    bridge._coordinator.pending_slice_params = dict(_PENDING)
    bridge._coordinator._source_slice_title = "标题"
    bridge._coordinator.source_slice_segment_size = 500
    bridge._coordinator.source_slice_backend = "trainer"
    bridge._coordinator.source_slice_trainer_id = "t1"
    bridge._coordinator.source_slice_group_size = 100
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
    bridge._pending_restored_progress = None
    bridge._slice_progress_usecase = None
    bridge._ott_segment_provider_factory = None
    for key, value in attrs.items():
        setattr(bridge, key, value)
    return bridge


def _capture(bridge):
    loaded: list[tuple] = []
    failures: list[str] = []
    bridge.textLoaded.connect(lambda c, i, t: loaded.append((c, i, t)))
    bridge.textLoadFailed.connect(failures.append)
    return loaded, failures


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


def _patch_gui_app(monkeypatch, instance_result, clipboard_result):
    """用假 QGuiApplication 承接剪贴板路径，不碰真实剪贴板。"""
    monkeypatch.setattr(
        "PySide6.QtGui.QGuiApplication.instance", lambda: instance_result
    )
    monkeypatch.setattr(
        "PySide6.QtGui.QGuiApplication.clipboard", lambda: clipboard_result
    )


def _slice_kwargs(**overrides):
    kwargs = {
        "text": "测试文本",
        "slice_size": 100,
        "start_slice": 1,
        "key_stroke_min": 100.0,
        "speed_min": 60,
        "accuracy_min": 95,
        "pass_count_min": 2,
        "on_fail_action": "retry",
    }
    kwargs.update(overrides)
    return kwargs


# ============================================================
# A 字提示简单 Slot 透传 ×8
# ============================================================


def test_a1_load_ziti_schemes_adapter_none_is_noop():
    bridge = _build_bridge()
    bridge.loadZitiSchemes()


def test_a2_load_ziti_schemes_forwards_to_adapter():
    adapter = MagicMock()
    bridge = _build_bridge(_ziti_adapter=adapter)
    bridge.loadZitiSchemes()
    adapter.loadSchemes.assert_called_once_with()


def test_a3_load_ziti_scheme_adapter_none_is_noop():
    bridge = _build_bridge()
    bridge.loadZitiScheme("五笔")


def test_a4_load_ziti_scheme_forwards_with_name():
    adapter = MagicMock()
    bridge = _build_bridge(_ziti_adapter=adapter)
    bridge.loadZitiScheme("五笔")
    adapter.loadScheme.assert_called_once_with("五笔")


def test_a5_import_ziti_scheme_adapter_none_is_noop():
    bridge = _build_bridge()
    bridge.importZitiScheme("/tmp/ziti.txt")


def test_a6_import_ziti_scheme_forwards_with_path():
    adapter = MagicMock()
    bridge = _build_bridge(_ziti_adapter=adapter)
    bridge.importZitiScheme("/tmp/ziti.txt")
    adapter.importScheme.assert_called_once_with("/tmp/ziti.txt")


def test_a7_set_ziti_enabled_adapter_none_is_noop():
    bridge = _build_bridge()
    bridge.setZitiEnabled(True)


def test_a8_set_ziti_enabled_forwards_flag():
    adapter = MagicMock()
    bridge = _build_bridge(_ziti_adapter=adapter)
    bridge.setZitiEnabled(False)
    adapter.setEnabled.assert_called_once_with(False)


# ============================================================
# B openZitiFileDialog ×3
# ============================================================


def test_b1_dialog_rejected_does_not_import():
    bridge = _build_bridge(_ziti_adapter=MagicMock())  # ADR-635
    bridge.importZitiScheme = MagicMock()
    _FakeFileDialog.accepted = False
    _FakeFileDialog.files = ["/tmp/ziti.txt"]
    bridge.openZitiFileDialog()
    bridge.importZitiScheme.assert_not_called()


def test_b2_dialog_accepted_empty_selection_does_not_import():
    bridge = _build_bridge(_ziti_adapter=MagicMock())  # ADR-635
    bridge.importZitiScheme = MagicMock()
    _FakeFileDialog.accepted = True
    _FakeFileDialog.files = []
    bridge.openZitiFileDialog()
    bridge.importZitiScheme.assert_not_called()


def test_b3_dialog_accepted_imports_first_selected_file():
    # ADR-635：无适配器时对话框不开、直接报失败，故此处给适配器替身
    bridge = _build_bridge(_ziti_adapter=MagicMock())
    bridge.importZitiScheme = MagicMock()
    _FakeFileDialog.accepted = True
    _FakeFileDialog.files = ["/tmp/ziti.txt", "/tmp/other.txt"]
    bridge.openZitiFileDialog()
    bridge.importZitiScheme.assert_called_once_with("/tmp/ziti.txt")


# ============================================================
# C getZitiHint ×2
# ============================================================


def test_c1_get_ziti_hint_adapter_none_returns_empty():
    bridge = _build_bridge()
    assert bridge.getZitiHint("的") == ""


def test_c2_get_ziti_hint_forwards_and_returns_value():
    adapter = MagicMock()
    adapter.get_hint.return_value = "拼音提示"
    bridge = _build_bridge(_ziti_adapter=adapter)
    assert bridge.getZitiHint("的") == "拼音提示"
    adapter.get_hint.assert_called_once_with("的")


# ============================================================
# D requestShuffle ×3
# ============================================================


def test_d1_slice_mode_shuffles_current_slice_only():
    bridge = _build_bridge()
    bridge._typing_adapter.is_slice_mode.return_value = True
    bridge.shuffleCurrentSlice = MagicMock()
    bridge.requestShuffle()
    bridge.shuffleCurrentSlice.assert_called_once_with()
    bridge._typing_adapter.shuffle_and_prepare.assert_not_called()


def test_d2_shuffle_prepare_none_returns_silently():
    bridge = _build_bridge()
    loaded, _ = _capture(bridge)
    bridge._typing_adapter.shuffle_and_prepare.return_value = None
    bridge.requestShuffle()
    assert loaded == []
    bridge._coordinator.clear_text_id.assert_not_called()


def test_d3_shuffle_success_clears_sources_and_emits():
    bridge = _build_bridge()
    bridge._wenlai_adapter = MagicMock()
    bridge._local_article_adapter = MagicMock()
    bridge._trainer_adapter = MagicMock()
    loaded, _ = _capture(bridge)
    bridge._typing_adapter.shuffle_and_prepare.return_value = ("洗后文本", "标题")
    bridge.requestShuffle()
    bridge._wenlai_adapter.clear_active.assert_called_once_with()
    bridge._local_article_adapter.clear_active.assert_called_once_with()
    bridge._trainer_adapter.clear_active.assert_called_once_with()
    bridge._coordinator.clear_text_id.assert_called_once_with(bridge)
    bridge._typing_adapter.setup_shuffle_session.assert_called_once_with()
    assert loaded == [("洗后文本", -1, "标题")]


# ============================================================
# E copyToClipboard / _copy_text_to_clipboard ×5
# ============================================================


def test_e1_copy_to_clipboard_forwards_to_helper():
    bridge = _build_bridge()
    bridge._copy_text_to_clipboard = MagicMock()
    bridge.copyToClipboard("复制文本")
    bridge._copy_text_to_clipboard.assert_called_once_with("复制文本")


def test_e2_empty_text_never_touches_clipboard(monkeypatch):
    bridge = _build_bridge()
    clipboard = MagicMock()
    _patch_gui_app(monkeypatch, MagicMock(), clipboard)
    bridge._copy_text_to_clipboard("")
    clipboard.setText.assert_not_called()


def test_e3_no_gui_application_instance_returns(monkeypatch):
    bridge = _build_bridge()
    clipboard = MagicMock()
    _patch_gui_app(monkeypatch, None, clipboard)
    bridge._copy_text_to_clipboard("复制文本")
    clipboard.setText.assert_not_called()


def test_e4_none_clipboard_returns(monkeypatch):
    bridge = _build_bridge()
    _patch_gui_app(monkeypatch, MagicMock(), None)
    bridge._copy_text_to_clipboard("复制文本")


def test_e5_clipboard_set_text_with_exact_text(monkeypatch):
    bridge = _build_bridge()
    clipboard = MagicMock()
    _patch_gui_app(monkeypatch, MagicMock(), clipboard)
    bridge._copy_text_to_clipboard("复制文本")
    clipboard.setText.assert_called_once_with("复制文本")


# ============================================================
# F 分片模式属性直读 ×4
# ============================================================


def test_f1_slice_mode_reads_typing_adapter():
    bridge = _build_bridge()
    bridge._typing_adapter.is_slice_mode.return_value = True
    assert bridge.sliceMode is True


def test_f2_total_slice_count_reads_typing_adapter():
    bridge = _build_bridge()
    bridge._typing_adapter.slice_total = 7
    assert bridge.totalSliceCount == 7


def test_f3_slice_index_reads_typing_adapter():
    bridge = _build_bridge()
    bridge._typing_adapter.slice_index = 3
    assert bridge.sliceIndex == 3


def test_f4_slice_pass_count_reads_typing_adapter():
    bridge = _build_bridge()
    bridge._typing_adapter.get_slice_pass_count.return_value = 2
    assert bridge.slicePassCount == 2


# ============================================================
# G startFileTextSession ×5
# ============================================================


def test_g1_empty_path_or_zero_slice_size_early_returns():
    bridge = _build_bridge()
    bridge.startFileTextSession("", "local_article", "a1", "标题", "v1", 100)
    bridge.startFileTextSession("/tmp/a.txt", "local_article", "a1", "标题", "v1", 0)
    bridge._text_adapter.startFileTextSession.assert_not_called()


def test_g2_none_result_emits_nothing():
    bridge = _build_bridge()
    loaded, _ = _capture(bridge)
    bridge._text_adapter.startFileTextSession.return_value = None
    bridge.startFileTextSession("/tmp/a.txt", "local_article", "a1", "标题", "v1", 100)
    assert loaded == []


def test_g3_multi_slice_with_title_labels_index_total():
    bridge = _build_bridge()
    loaded, _ = _capture(bridge)
    result = types.SimpleNamespace(content="正文", index=2, total=5)
    bridge._text_adapter.startFileTextSession.return_value = result
    bridge.startFileTextSession(
        "/tmp/a.txt", "local_article", "a1", "标题", "v1", 100, 2
    )
    assert loaded == [("正文", -1, "标题 2/5")]
    bridge._text_adapter.startFileTextSession.assert_called_once_with(
        file_path="/tmp/a.txt",
        kind=TextKind.LOCAL_ARTICLE,
        identifier="a1",
        title="标题",
        version="v1",
        slice_size=100,
        start_slice=2,
    )


def test_g4_multi_slice_empty_title_labels_index_total_only():
    bridge = _build_bridge()
    loaded, _ = _capture(bridge)
    result = types.SimpleNamespace(content="正文", index=2, total=5)
    bridge._text_adapter.startFileTextSession.return_value = result
    bridge.startFileTextSession("/tmp/a.txt", "local_article", "a1", "", "v1", 100, 2)
    assert loaded == [("正文", -1, "2/5")]


def test_g5_single_slice_keeps_plain_title():
    bridge = _build_bridge()
    loaded, _ = _capture(bridge)
    result = types.SimpleNamespace(content="正文", index=1, total=1)
    bridge._text_adapter.startFileTextSession.return_value = result
    bridge.startFileTextSession("/tmp/a.txt", "local_article", "a1", "标题", "v1", 100)
    assert loaded == [("正文", -1, "标题")]


# ============================================================
# H setupSliceMode ×5
# ============================================================


def test_h1_empty_text_or_zero_slice_size_early_returns():
    bridge = _build_bridge()
    bridge._apply_slice_setup = MagicMock()
    bridge.setupSliceMode(**_slice_kwargs(text=""))
    bridge.setupSliceMode(**_slice_kwargs(slice_size=0))
    bridge._apply_slice_setup.assert_not_called()


def test_h2_valid_restored_progress_passthrough_and_key_text():
    bridge = _build_bridge()
    bridge._apply_slice_setup = MagicMock()
    bridge.setupSliceMode(
        **_slice_kwargs(restored_progress='{"current_slice": 2, "total_slices": 5}')
    )
    apply = bridge._apply_slice_setup
    apply.assert_called_once()
    args = apply.call_args.args
    assert args[0] == "测试文本"
    assert args[1] == 100
    # ADR-699：恢复 JSON 经信封清洗后透传（补全落盘形状）
    assert args[12]["current_slice"] == 2
    assert args[12]["total_slices"] == 5
    assert args[12]["shuffle_seed"] is None
    assert bridge._progress_key_text == "测试文本"


def test_h3_invalid_restored_progress_becomes_none():
    bridge = _build_bridge()
    bridge._apply_slice_setup = MagicMock()
    bridge.setupSliceMode(**_slice_kwargs(restored_progress='{"bad json'))
    apply = bridge._apply_slice_setup
    apply.assert_called_once()
    assert apply.call_args.args[12] is None


def test_h4_full_shuffle_without_saved_seed_shuffles_and_records_seed(monkeypatch):
    bridge = _build_bridge()
    bridge._apply_slice_setup = MagicMock()
    bridge._coordinator.pending_slice_params["full_shuffle"] = True
    text = "甲乙丙丁戊己庚辛壬癸子丑寅卯"
    monkeypatch.setattr("random.randint", lambda a, b: 42)
    chars = list(text)
    random.Random(42).shuffle(chars)
    expected = "".join(chars)
    bridge.setupSliceMode(
        **_slice_kwargs(text=text, restored_progress='{"current_slice": 1}')
    )
    apply = bridge._apply_slice_setup
    apply.assert_called_once()
    args = apply.call_args.args
    assert args[0] == expected
    assert sorted(args[0]) == sorted(text)
    assert len(args[0]) == len(text)
    assert bridge._current_shuffle_seed == 42
    assert args[12]["current_slice"] == 1
    assert args[12]["shuffle_seed"] == 42
    assert bridge._progress_key_text == text


def test_h5_full_shuffle_saved_seed_reproduces_same_order():
    bridge = _build_bridge()
    bridge._apply_slice_setup = MagicMock()
    bridge._coordinator.pending_slice_params["full_shuffle"] = True
    restored = '{"current_slice": 1, "total_slices": 3, "shuffle_seed": 12345}'
    bridge.setupSliceMode(
        **_slice_kwargs(text="甲乙丙丁戊己庚辛壬癸子丑寅卯", restored_progress=restored)
    )
    first = bridge._apply_slice_setup.call_args.args
    bridge.setupSliceMode(
        **_slice_kwargs(text="甲乙丙丁戊己庚辛壬癸子丑寅卯", restored_progress=restored)
    )
    second = bridge._apply_slice_setup.call_args.args
    assert first[0] == second[0]
    assert first[12]["shuffle_seed"] == 12345
    assert second[12]["shuffle_seed"] == 12345
    assert bridge._current_shuffle_seed == 12345


def test_h6_full_shuffle_without_restored_progress_skips_seed_writeback(
    monkeypatch,
):
    bridge = _build_bridge()
    bridge._apply_slice_setup = MagicMock()
    bridge._coordinator.pending_slice_params["full_shuffle"] = True
    text = "甲乙丙丁戊己庚辛壬癸子丑寅卯"
    monkeypatch.setattr("random.randint", lambda a, b: 42)
    chars = list(text)
    random.Random(42).shuffle(chars)
    expected = "".join(chars)
    bridge.setupSliceMode(**_slice_kwargs(text=text, restored_progress=""))
    apply = bridge._apply_slice_setup
    apply.assert_called_once()
    args = apply.call_args.args
    assert args[0] == expected
    assert args[12] is None
    assert bridge._current_shuffle_seed == 42
