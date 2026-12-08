"""ADR-585：bridge.py 分段十二下（行 3891–4370，文件末尾）剩余盲区目标测试。

范围：loginWenlai / logoutWenlai / loadNextWenlaiSegment（早退）/
loadPrevWenlaiSegment / refreshWenlaiDifficulties / refreshWenlaiCategories /
updateWenlaiConfig / requestAiText / AI 属性组（aiTextLoading / aiBaseUrl /
aiModel / aiApiFormat / aiMaxChars / hasAiApiKey）/ updateAiApiKey /
updateAiBaseUrl / updateAiModel / updateAiApiFormat / updateAiMaxChars /
readerFontPath / setReaderFontPath / loadFonts / addFont / removeFont /
openFontFileDialog / openTextFileDialog / _apply_device_markers（无监听器 /
手动模式）/ hasManualKeyboardDevices / setKeyboardDevices /
resetKeyboardAutoDetect / loadTypingHistory / setTrendRange / 打字历史属性组
（typingHistoryCount / AverageSpeed / MaxSpeed / AverageKeyAccuracy /
TotalChars / TotalTimeSeconds / TotalErrorChars / TotalCorrectChars /
MaxPeakSpeed / AverageAccuracy / AveragePeakSpeed / Records / DailyTrend /
MaxRecords）/ setTypingHistoryMaxRecords / _save_reader_font_path。
（loadRandomWenlaiText、loadNextWenlaiSegmentWithScore、_prepare_for_wenlai_load、
listAvailableInputDevices、refreshInputDevices、_on_input_devices_refreshed /
_failed、_load_reader_font_path 已有覆盖，不补。）
缺口来源：全量 coverage（ADR-584 轮，
hidden_files/coverage_adr584_src.txt）：bridge.py 91%（2423 句 /
170 缺失、3 未走完弧），本段缺失 3893-3894, 3898-3899, 3911, 3927-3930,
3937-3938, 3942-3943, 3955-3956, 3972-3974, 3978, 3982, 3986, 3990, 3996,
4000, 4004-4006, 4010-4011, 4015-4016, 4020-4021, 4025-4026, 4035,
4039-4047, 4051-4052, 4056-4057, 4061-4074, 4079-4088, 4093-4131, 4190,
4197, 4206-4208, 4213-4217, 4222-4225, 4236-4237, 4242-4245, 4249-4251,
4255-4257, 4261-4263, 4267-4269, 4273-4275, 4280-4282, 4287-4289,
4294-4296, 4301-4303, 4308-4310, 4315-4317, 4321-4323, 4327-4329,
4333-4335, 4340-4355, 4370。

夹具：Bridge.__new__ + QObject.__init__ 补 C++ 初始化（同
test_adr584_src_gaps.py）；adapters 一律 MagicMock，行为属性逐则显式赋值
（MagicMock 默认返回值 truthy，不可依赖；_wenlai_adapter /
_ai_text_adapter / _font_adapter / _key_listener /
_typing_history_gateway 缺省 None）；信号用 connect 抓取，只断言
状态 / 信号 / 行为，不断言文案。QFileDialog 用手写假类经 monkeypatch
替换（不实例化真实对话框）；openTextFileDialog 的真实文件读经 tmp_path。
"""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge


def _build_bridge(**attrs):
    bridge = Bridge.__new__(Bridge)
    QObject.__init__(bridge)
    bridge._typing_adapter = MagicMock()
    bridge._typing_adapter.is_slice_mode.return_value = False
    bridge._text_adapter = MagicMock()
    rc = MagicMock()
    rc.typing = SimpleNamespace(penalized_speed_enabled=False, chord_mode_enabled=False)
    rc.ott = SimpleNamespace(scripts_enabled=False)
    rc.typing_history_max_records = 2000
    bridge._text_adapter.runtime_config = rc
    bridge._char_stats_adapter = MagicMock()
    bridge._coordinator = MagicMock()
    bridge._upload_text_adapter = None
    bridge._registry_adapter = None
    bridge._wenlai_adapter = None
    bridge._local_article_adapter = None
    bridge._trainer_adapter = None
    bridge._ziti_adapter = None
    bridge._ai_text_adapter = None
    bridge._font_adapter = None
    bridge._key_listener = None
    bridge._typing_history_gateway = None
    bridge._typing_totals_gateway = None
    bridge._is_special_platform = False
    bridge._text_id = 0
    bridge._lower_pane_focused = False
    bridge._progress_key_text = ""
    bridge._progress_key_override = ""
    bridge._current_shuffle_seed = None
    bridge._pending_restored_progress = None
    bridge._pending_restore_key = ""
    bridge._slice_progress_usecase = None
    bridge._slice_metrics_prefs_usecase = None
    bridge._ott_segment_provider_factory = None
    bridge._reader_font_path = ""
    bridge._cached_devices = None
    bridge._refreshing_devices = False
    bridge._trend_period = "day"
    for key, value in attrs.items():
        setattr(bridge, key, value)
    return bridge


def _capture(bridge, signal_name):
    emitted: list[int] = []
    getattr(bridge, signal_name).connect(lambda: emitted.append(1))
    return emitted


def _capture_str(bridge, signal_name):
    emitted: list[str] = []
    getattr(bridge, signal_name).connect(lambda v: emitted.append(v))
    return emitted


def _wenlai_bridge(**attrs):
    bridge = _build_bridge()
    adapter = MagicMock()
    adapter.text_loading = False
    bridge._wenlai_adapter = adapter
    for key, value in attrs.items():
        setattr(adapter, key, value)
    return bridge, adapter


def _ai_bridge(**attrs):
    bridge = _build_bridge()
    adapter = MagicMock()
    bridge._ai_text_adapter = adapter
    for key, value in attrs.items():
        setattr(adapter, key, value)
    return bridge, adapter


def _summary_gateway():
    gateway = MagicMock()
    gateway.get_count.return_value = 7
    gateway.get_summary.return_value = {
        "average_speed": 12.3,
        "max_speed": 45.6,
        "average_key_accuracy": 0.98,
        "total_chars": 100,
        "total_time_seconds": 60.5,
        "total_error_chars": 3,
        "total_correct_chars": 97,
        "max_peak_speed": 50.0,
        "average_accuracy": 0.95,
        "average_peak_speed": 48.2,
    }
    gateway.get_records.return_value = [{"speed": 10}]
    gateway.get_trend.return_value = [{"day": "2026-12-06"}]
    return gateway


class _FakeFileDialog:
    """openFontFileDialog / openTextFileDialog 用的假对话框：不碰真实 GUI。"""

    exec_value = True
    files_value: list[str] = []
    delete_before_return = False

    class FileMode:
        ExistingFile = 0

    def __init__(self, *args, **kwargs):
        pass

    def setFileMode(self, mode):
        pass

    def setNameFilter(self, name_filter):
        pass

    def setWindowTitle(self, title):
        pass

    def exec(self):
        return _FakeFileDialog.exec_value

    def selectedFiles(self):
        files = list(_FakeFileDialog.files_value)
        if _FakeFileDialog.delete_before_return:
            for p in files:
                Path(p).unlink(missing_ok=True)
        return files


@pytest.fixture(autouse=True)
def _reset_fake_dialog():
    _FakeFileDialog.exec_value = True
    _FakeFileDialog.files_value = []
    _FakeFileDialog.delete_before_return = False
    yield
    _FakeFileDialog.exec_value = True
    _FakeFileDialog.files_value = []
    _FakeFileDialog.delete_before_return = False


def _patch_dialog(monkeypatch):
    monkeypatch.setattr("PySide6.QtWidgets.QFileDialog", _FakeFileDialog)


# ============================================================
# A loginWenlai ×2
# ============================================================


def test_a1_login_wenlai_adapter_none_noop():
    bridge = _build_bridge()
    bridge.loginWenlai("u", "p")  # 无异常即通过


def test_a2_login_wenlai_delegates():
    bridge, adapter = _wenlai_bridge()
    bridge.loginWenlai("u", "p")
    adapter.login.assert_called_once_with("u", "p")


# ============================================================
# B logoutWenlai ×2
# ============================================================


def test_b1_logout_wenlai_adapter_none_noop():
    bridge = _build_bridge()
    bridge.logoutWenlai()


def test_b2_logout_wenlai_delegates():
    bridge, adapter = _wenlai_bridge()
    bridge.logoutWenlai()
    adapter.logout.assert_called_once_with()


# ============================================================
# C loadNextWenlaiSegment 早退 ×2（只补 3911）
# ============================================================


def test_c1_next_segment_adapter_none_early_return():
    bridge = _build_bridge()
    bridge.loadNextWenlaiSegment()
    bridge._coordinator.prepare_for_wenlai_load.assert_not_called()


def test_c2_next_segment_loading_early_return():
    bridge, adapter = _wenlai_bridge(text_loading=True)
    bridge.loadNextWenlaiSegment()
    bridge._coordinator.prepare_for_wenlai_load.assert_not_called()
    adapter.loadNextSegment.assert_not_called()


# ============================================================
# D loadPrevWenlaiSegment ×3
# ============================================================


def test_d1_prev_segment_adapter_none_early_return():
    bridge = _build_bridge()
    bridge.loadPrevWenlaiSegment()
    bridge._coordinator.prepare_for_wenlai_load.assert_not_called()


def test_d2_prev_segment_loading_early_return():
    bridge, adapter = _wenlai_bridge(text_loading=True)
    bridge.loadPrevWenlaiSegment()
    bridge._coordinator.prepare_for_wenlai_load.assert_not_called()
    adapter.loadPrevSegment.assert_not_called()


def test_d3_prev_segment_success():
    bridge, adapter = _wenlai_bridge()
    bridge.loadPrevWenlaiSegment()
    bridge._coordinator.prepare_for_wenlai_load.assert_called_once_with(bridge)
    adapter.loadPrevSegment.assert_called_once_with()


# ============================================================
# E refreshWenlaiDifficulties ×2
# ============================================================


def test_e1_refresh_difficulties_adapter_none_noop():
    bridge = _build_bridge()
    bridge.refreshWenlaiDifficulties()


def test_e2_refresh_difficulties_delegates():
    bridge, adapter = _wenlai_bridge()
    bridge.refreshWenlaiDifficulties()
    adapter.refreshDifficulties.assert_called_once_with()


# ============================================================
# F refreshWenlaiCategories ×2
# ============================================================


def test_f1_refresh_categories_adapter_none_noop():
    bridge = _build_bridge()
    bridge.refreshWenlaiCategories()


def test_f2_refresh_categories_delegates():
    bridge, adapter = _wenlai_bridge()
    bridge.refreshWenlaiCategories()
    adapter.refreshCategories.assert_called_once_with()


# ============================================================
# G updateWenlaiConfig ×2
# ============================================================


def test_g1_update_wenlai_config_adapter_none_noop():
    bridge = _build_bridge()
    bridge.updateWenlaiConfig("https://x", 100, 2, "cat", "seg", True)


def test_g2_update_wenlai_config_delegates_all_args():
    bridge, adapter = _wenlai_bridge()
    bridge.updateWenlaiConfig("https://x", 100, 2, "cat", "seg", True)
    adapter.updateConfig.assert_called_once_with(
        "https://x", 100, 2, "cat", "seg", True
    )


# ============================================================
# H requestAiText ×2
# ============================================================


def test_h1_request_ai_text_adapter_none_noop():
    bridge = _build_bridge()
    bridge.requestAiText()
    bridge._typing_adapter.prepare_for_text_load.assert_not_called()


def test_h2_request_ai_text_prepares_and_delegates():
    bridge, adapter = _ai_bridge()
    bridge.requestAiText()
    bridge._typing_adapter.prepare_for_text_load.assert_called_once_with()
    adapter.requestAiText.assert_called_once_with()


# ============================================================
# I AI 属性组 ×12（6 属性 × 缺省 / 在值）
# ============================================================


def test_i1_ai_text_loading_default_false():
    assert _build_bridge().aiTextLoading is False


def test_i2_ai_text_loading_passthrough():
    bridge, adapter = _ai_bridge(loading=True)
    assert bridge.aiTextLoading is True


def test_i3_ai_base_url_default_empty():
    assert _build_bridge().aiBaseUrl == ""


def test_i4_ai_base_url_passthrough():
    bridge, adapter = _ai_bridge(base_url="https://ai.example")
    assert bridge.aiBaseUrl == "https://ai.example"


def test_i5_ai_model_default_empty():
    assert _build_bridge().aiModel == ""


def test_i6_ai_model_passthrough():
    bridge, adapter = _ai_bridge(model="m1")
    assert bridge.aiModel == "m1"


def test_i7_ai_api_format_default_openai_chat():
    assert _build_bridge().aiApiFormat == "openai_chat"


def test_i8_ai_api_format_passthrough():
    bridge, adapter = _ai_bridge(api_format="anthropic")
    assert bridge.aiApiFormat == "anthropic"


def test_i9_ai_max_chars_default_300():
    assert _build_bridge().aiMaxChars == 300


def test_i10_ai_max_chars_passthrough():
    bridge, adapter = _ai_bridge(max_chars=500)
    assert bridge.aiMaxChars == 500


def test_i11_has_ai_api_key_default_false():
    assert _build_bridge().hasAiApiKey is False


def test_i12_has_ai_api_key_passthrough():
    bridge, adapter = _ai_bridge(has_api_key=True)
    assert bridge.hasAiApiKey is True


# ============================================================
# J updateAiApiKey ×3
# ============================================================


def test_j1_update_ai_api_key_adapter_none_returns_false():
    assert _build_bridge().updateAiApiKey("k") is False


def test_j2_update_ai_api_key_returns_true():
    bridge, adapter = _ai_bridge()
    adapter.updateApiKey.return_value = True
    assert bridge.updateAiApiKey("k") is True
    adapter.updateApiKey.assert_called_once_with("k")


def test_j3_update_ai_api_key_returns_false():
    bridge, adapter = _ai_bridge()
    adapter.updateApiKey.return_value = False
    assert bridge.updateAiApiKey("k") is False


# ============================================================
# K updateAi* 设置 ×8（4 设置 × 缺省 / 在值）
# ============================================================


def test_k1_update_ai_base_url_adapter_none_noop():
    _build_bridge().updateAiBaseUrl("https://x")


def test_k2_update_ai_base_url_delegates():
    bridge, adapter = _ai_bridge()
    bridge.updateAiBaseUrl("https://x")
    adapter.updateBaseUrl.assert_called_once_with("https://x")


def test_k3_update_ai_model_adapter_none_noop():
    _build_bridge().updateAiModel("m1")


def test_k4_update_ai_model_delegates():
    bridge, adapter = _ai_bridge()
    bridge.updateAiModel("m1")
    adapter.updateModel.assert_called_once_with("m1")


def test_k5_update_ai_api_format_adapter_none_noop():
    _build_bridge().updateAiApiFormat("anthropic")


def test_k6_update_ai_api_format_delegates():
    bridge, adapter = _ai_bridge()
    bridge.updateAiApiFormat("anthropic")
    adapter.updateApiFormat.assert_called_once_with("anthropic")


def test_k7_update_ai_max_chars_adapter_none_noop():
    _build_bridge().updateAiMaxChars(500)


def test_k8_update_ai_max_chars_delegates():
    bridge, adapter = _ai_bridge()
    bridge.updateAiMaxChars(500)
    adapter.updateMaxChars.assert_called_once_with(500)


# ============================================================
# L readerFontPath ×1
# ============================================================


def test_l1_reader_font_path_returns_state():
    bridge = _build_bridge(_reader_font_path="/a/b.ttf")
    assert bridge.readerFontPath == "/a/b.ttf"


# ============================================================
# M setReaderFontPath ×4（含 _save_reader_font_path 4370 的调用链）
# ============================================================


def test_m1_set_reader_font_path_same_value_early_return():
    bridge = _build_bridge(_reader_font_path="/a/b.ttf")
    changed = _capture(bridge, "readerFontPathChanged")
    url_changed = _capture_str(bridge, "readerFontUrlChanged")
    bridge.setReaderFontPath("/a/b.ttf")
    assert bridge._reader_font_path == "/a/b.ttf"
    bridge._text_adapter.runtime_config.update_ui_config.assert_not_called()
    assert changed == []
    assert url_changed == []


def test_m2_set_reader_font_path_new_value_saves_and_emits():
    bridge = _build_bridge(_reader_font_path="")
    changed = _capture(bridge, "readerFontPathChanged")
    url_changed = _capture_str(bridge, "readerFontUrlChanged")
    bridge.setReaderFontPath("/a/b.ttf")
    assert bridge._reader_font_path == "/a/b.ttf"
    bridge._text_adapter.runtime_config.update_ui_config.assert_called_once_with(
        reader_font_path="/a/b.ttf"
    )
    assert len(changed) == 1
    assert url_changed == ["file:///a/b.ttf"]


def test_m3_set_reader_font_path_empty_url_empty():
    bridge = _build_bridge(_reader_font_path="/old.ttf")
    url_changed = _capture_str(bridge, "readerFontUrlChanged")
    bridge.setReaderFontPath("")
    assert bridge._reader_font_path == ""
    bridge._text_adapter.runtime_config.update_ui_config.assert_called_once_with(
        reader_font_path=""
    )
    assert url_changed == [""]


def test_m4_set_reader_font_path_same_empty_early_return():
    bridge = _build_bridge(_reader_font_path="")
    changed = _capture(bridge, "readerFontPathChanged")
    bridge.setReaderFontPath("")
    bridge._text_adapter.runtime_config.update_ui_config.assert_not_called()
    assert changed == []


# ============================================================
# N loadFonts / addFont ×4
# ============================================================


def test_n1_load_fonts_adapter_none_noop():
    _build_bridge().loadFonts()


def test_n2_load_fonts_delegates():
    bridge = _build_bridge()
    adapter = MagicMock()
    bridge._font_adapter = adapter
    bridge.loadFonts()
    adapter.loadFonts.assert_called_once_with()


def test_n3_add_font_adapter_none_noop():
    _build_bridge().addFont("/a/b.ttf")


def test_n4_add_font_delegates():
    bridge = _build_bridge()
    adapter = MagicMock()
    bridge._font_adapter = adapter
    bridge.addFont("/a/b.ttf")
    adapter.addFont.assert_called_once_with("/a/b.ttf")


# ============================================================
# O removeFont ×4
# ============================================================


def _font_bridge(entries, reader_font_path=""):
    bridge = _build_bridge(_reader_font_path=reader_font_path)
    adapter = MagicMock()
    adapter.list_fonts.return_value = entries
    bridge._font_adapter = adapter
    bridge.setReaderFontPath = MagicMock()
    return bridge, adapter


def test_o1_remove_font_adapter_none_noop():
    _build_bridge().removeFont("某字体")


def test_o2_remove_font_target_missing_removes_only():
    entries = [SimpleNamespace(name="甲", file_path="/fonts/a.ttf")]
    bridge, adapter = _font_bridge(entries)
    bridge.removeFont("乙")
    bridge.setReaderFontPath.assert_not_called()
    adapter.removeFont.assert_called_once_with("乙")


def test_o3_remove_font_current_with_fallback_switches_first():
    entries = [
        SimpleNamespace(name="当前", file_path="/fonts/cur.ttf"),
        SimpleNamespace(name="备用", file_path="/fonts/alt.ttf"),
    ]
    bridge, adapter = _font_bridge(entries, reader_font_path="/fonts/cur.ttf")
    bridge.removeFont("当前")
    bridge.setReaderFontPath.assert_called_once_with("/fonts/alt.ttf")
    adapter.removeFont.assert_called_once_with("当前")


def test_o4_remove_font_current_without_fallback_removes_only():
    entries = [SimpleNamespace(name="唯一", file_path="/fonts/only.ttf")]
    bridge, adapter = _font_bridge(entries, reader_font_path="/fonts/only.ttf")
    bridge.removeFont("唯一")
    bridge.setReaderFontPath.assert_not_called()
    adapter.removeFont.assert_called_once_with("唯一")


# ============================================================
# P openFontFileDialog ×3
# ============================================================


def test_p1_open_font_dialog_cancelled_no_add(monkeypatch):
    _patch_dialog(monkeypatch)
    _FakeFileDialog.exec_value = False
    bridge = _build_bridge(_font_adapter=MagicMock())  # ADR-635
    bridge.addFont = MagicMock()
    bridge.openFontFileDialog()
    bridge.addFont.assert_not_called()


def test_p2_open_font_dialog_no_files_no_add(monkeypatch):
    _patch_dialog(monkeypatch)
    _FakeFileDialog.exec_value = True
    _FakeFileDialog.files_value = []
    bridge = _build_bridge(_font_adapter=MagicMock())  # ADR-635
    bridge.addFont = MagicMock()
    bridge.openFontFileDialog()
    bridge.addFont.assert_not_called()


def test_p3_open_font_dialog_selected_adds_first(monkeypatch):
    _patch_dialog(monkeypatch)
    _FakeFileDialog.exec_value = True
    _FakeFileDialog.files_value = ["/x/y.ttf", "/x/z.ttf"]
    # ADR-635：无适配器时对话框不开、直接报失败，故此处给适配器替身
    bridge = _build_bridge(_font_adapter=MagicMock())
    bridge.addFont = MagicMock()
    bridge.openFontFileDialog()
    bridge.addFont.assert_called_once_with("/x/y.ttf")


# ============================================================
# Q openTextFileDialog ×7
# ============================================================


def test_q1_open_text_dialog_cancelled_no_emit(monkeypatch):
    _patch_dialog(monkeypatch)
    _FakeFileDialog.exec_value = False
    bridge = _build_bridge()
    loaded = _capture_str(bridge, "textFileLoaded")
    path_loaded = _capture_str(bridge, "textFilePathLoaded")
    bridge.openTextFileDialog()
    assert loaded == []
    assert path_loaded == []


def test_q2_open_text_dialog_no_files_no_emit(monkeypatch):
    _patch_dialog(monkeypatch)
    _FakeFileDialog.exec_value = True
    _FakeFileDialog.files_value = []
    bridge = _build_bridge()
    loaded = _capture_str(bridge, "textFileLoaded")
    path_loaded = _capture_str(bridge, "textFilePathLoaded")
    bridge.openTextFileDialog()
    assert loaded == []
    assert path_loaded == []


def test_q3_open_text_dialog_small_file_preview(monkeypatch, tmp_path):
    _patch_dialog(monkeypatch)
    target = tmp_path / "a.txt"
    target.write_text("第一行\r\n第二行\n第三行\n", encoding="utf-8")
    _FakeFileDialog.exec_value = True
    _FakeFileDialog.files_value = [str(target)]
    bridge = _build_bridge()
    loaded = _capture_str(bridge, "textFileLoaded")
    path_loaded = _capture_str(bridge, "textFilePathLoaded")
    bridge.openTextFileDialog()
    assert loaded == ["第一行\n第二行\n第三行"]
    assert path_loaded == [str(target)]


def test_q4_open_text_dialog_25_lines_truncated(monkeypatch, tmp_path):
    _patch_dialog(monkeypatch)
    target = tmp_path / "long.txt"
    target.write_text("".join(f"第{i}行\n" for i in range(1, 26)), encoding="utf-8")
    _FakeFileDialog.exec_value = True
    _FakeFileDialog.files_value = [str(target)]
    bridge = _build_bridge()
    loaded = _capture_str(bridge, "textFileLoaded")
    bridge.openTextFileDialog()
    expected = (
        "\n".join(f"第{i}行" for i in range(1, 21)) + "\n... [仅显示前 20 行预览]"
    )
    assert loaded == [expected]


def test_q5_open_text_dialog_long_line_byte_truncated(monkeypatch, tmp_path):
    _patch_dialog(monkeypatch)
    target = tmp_path / "wide.txt"
    target.write_text("a" * 5000 + "\n", encoding="utf-8")
    _FakeFileDialog.exec_value = True
    _FakeFileDialog.files_value = [str(target)]
    bridge = _build_bridge()
    loaded = _capture_str(bridge, "textFileLoaded")
    bridge.openTextFileDialog()
    assert loaded == ["... [预览截断，上传时传输完整文件]"]


def test_q6_open_text_dialog_missing_file_emits_empty(monkeypatch, tmp_path):
    _patch_dialog(monkeypatch)
    target = tmp_path / "gone.txt"
    target.write_text("内容\n", encoding="utf-8")
    _FakeFileDialog.exec_value = True
    _FakeFileDialog.files_value = [str(target)]
    _FakeFileDialog.delete_before_return = True
    bridge = _build_bridge()
    loaded = _capture_str(bridge, "textFileLoaded")
    path_loaded = _capture_str(bridge, "textFilePathLoaded")
    bridge.openTextFileDialog()
    assert loaded == [""]
    assert path_loaded == [""]


def test_q7_open_text_dialog_21_lines_includes_marker_only(monkeypatch, tmp_path):
    _patch_dialog(monkeypatch)
    target = tmp_path / "edge.txt"
    target.write_text("".join(f"行{i}\n" for i in range(1, 22)), encoding="utf-8")
    _FakeFileDialog.exec_value = True
    _FakeFileDialog.files_value = [str(target)]
    bridge = _build_bridge()
    loaded = _capture_str(bridge, "textFileLoaded")
    bridge.openTextFileDialog()
    expected = "\n".join(f"行{i}" for i in range(1, 21)) + "\n... [仅显示前 20 行预览]"
    assert loaded == [expected]


# ============================================================
# R _apply_device_markers ×3（只补 4190 与 4197）
# ============================================================


def test_r1_apply_markers_no_listener_returns_same():
    bridge = _build_bridge()
    devices = [{"path": "/dev/input/event0"}]
    assert bridge._apply_device_markers(devices) is devices
    assert devices == [{"path": "/dev/input/event0"}]


def test_r2_apply_markers_auto_mode_selected_equals_active():
    bridge = _build_bridge()
    listener = MagicMock()
    listener.get_selected_device_paths.return_value = ["/dev/input/event0"]
    listener.get_active_device_paths.return_value = ["/dev/input/event0"]
    listener.has_selected_devices.return_value = False
    bridge._key_listener = listener
    devices = [
        {"path": "/dev/input/event0"},
        {"path": "/dev/input/event1"},
    ]
    out = bridge._apply_device_markers(devices)
    assert out[0] == {
        "path": "/dev/input/event0",
        "active": True,
        "selected": True,
    }
    assert out[1] == {
        "path": "/dev/input/event1",
        "active": False,
        "selected": False,
    }


def test_r3_apply_markers_manual_mode_selected_from_selection():
    bridge = _build_bridge()
    listener = MagicMock()
    listener.get_selected_device_paths.return_value = ["/dev/input/event1"]
    listener.get_active_device_paths.return_value = ["/dev/input/event0"]
    listener.has_selected_devices.return_value = True
    bridge._key_listener = listener
    devices = [
        {"path": "/dev/input/event0"},
        {"path": "/dev/input/event1"},
    ]
    out = bridge._apply_device_markers(devices)
    assert out[0] == {
        "path": "/dev/input/event0",
        "active": True,
        "selected": False,
    }
    assert out[1] == {
        "path": "/dev/input/event1",
        "active": False,
        "selected": True,
    }


# ============================================================
# S hasManualKeyboardDevices ×2
# ============================================================


def test_s1_has_manual_devices_no_listener_false():
    assert _build_bridge().hasManualKeyboardDevices is False


def test_s2_has_manual_devices_passthrough():
    bridge = _build_bridge()
    listener = MagicMock()
    listener.has_selected_devices.return_value = True
    bridge._key_listener = listener
    assert bridge.hasManualKeyboardDevices is True


# ============================================================
# T setKeyboardDevices ×2
# ============================================================


def test_t1_set_keyboard_devices_no_listener_noop():
    _build_bridge().setKeyboardDevices(["/dev/input/event0"])


def test_t2_set_keyboard_devices_restarts_and_emits():
    bridge = _build_bridge()
    listener = MagicMock()
    bridge._key_listener = listener
    changed = _capture(bridge, "keyboardDevicesChanged")
    bridge.setKeyboardDevices(["/dev/input/event0", 42])
    listener.restart_with_selection.assert_called_once_with(["/dev/input/event0", "42"])
    assert len(changed) == 1


# ============================================================
# U resetKeyboardAutoDetect ×2
# ============================================================


def test_u1_reset_auto_detect_no_listener_noop():
    _build_bridge().resetKeyboardAutoDetect()


def test_u2_reset_auto_detect_restarts_and_emits():
    bridge = _build_bridge()
    listener = MagicMock()
    bridge._key_listener = listener
    changed = _capture(bridge, "keyboardDevicesChanged")
    bridge.resetKeyboardAutoDetect()
    listener.restart_auto_detect.assert_called_once_with()
    assert len(changed) == 1


# ============================================================
# V loadTypingHistory ×1
# ============================================================


def test_v1_load_typing_history_emits_both():
    bridge = _build_bridge()
    changed = _capture(bridge, "typingHistoryChanged")
    summary = _capture(bridge, "typingHistorySummaryChanged")
    bridge.loadTypingHistory()
    assert len(changed) == 1
    assert len(summary) == 1


# ============================================================
# W setTrendRange ×3
# ============================================================


def test_w1_set_trend_range_valid():
    bridge = _build_bridge()
    summary = _capture(bridge, "typingHistorySummaryChanged")
    bridge.setTrendRange("week")
    assert bridge._trend_period == "week"
    assert len(summary) == 1


def test_w2_set_trend_range_invalid_falls_back_to_day():
    bridge = _build_bridge(_trend_period="week")
    bridge.setTrendRange("bogus")
    assert bridge._trend_period == "day"


def test_w3_set_trend_range_hour():
    bridge = _build_bridge()
    bridge.setTrendRange("hour")
    assert bridge._trend_period == "hour"


# ============================================================
# X 打字历史属性组 ×14（每属性：缺省 / 在值）
# ============================================================


def test_x01_typing_history_count():
    assert _build_bridge().typingHistoryCount == 0
    bridge = _build_bridge()
    bridge._typing_history_gateway = _summary_gateway()
    assert bridge.typingHistoryCount == 7


def test_x02_typing_history_average_speed():
    assert _build_bridge().typingHistoryAverageSpeed == 0.0
    bridge = _build_bridge()
    bridge._typing_history_gateway = _summary_gateway()
    assert bridge.typingHistoryAverageSpeed == 12.3


def test_x03_typing_history_max_speed():
    assert _build_bridge().typingHistoryMaxSpeed == 0.0
    bridge = _build_bridge()
    bridge._typing_history_gateway = _summary_gateway()
    assert bridge.typingHistoryMaxSpeed == 45.6


def test_x04_typing_history_average_key_accuracy():
    assert _build_bridge().typingHistoryAverageKeyAccuracy == 0.0
    bridge = _build_bridge()
    bridge._typing_history_gateway = _summary_gateway()
    assert bridge.typingHistoryAverageKeyAccuracy == 0.98


def test_x05_typing_history_total_chars():
    assert _build_bridge().typingHistoryTotalChars == 0
    bridge = _build_bridge()
    bridge._typing_history_gateway = _summary_gateway()
    assert bridge.typingHistoryTotalChars == 100


def test_x06_typing_history_total_time_seconds():
    assert _build_bridge().typingHistoryTotalTimeSeconds == 0.0
    bridge = _build_bridge()
    bridge._typing_history_gateway = _summary_gateway()
    assert bridge.typingHistoryTotalTimeSeconds == 60.5


def test_x07_typing_history_total_error_chars():
    assert _build_bridge().typingHistoryTotalErrorChars == 0
    bridge = _build_bridge()
    bridge._typing_history_gateway = _summary_gateway()
    assert bridge.typingHistoryTotalErrorChars == 3


def test_x08_typing_history_total_correct_chars():
    assert _build_bridge().typingHistoryTotalCorrectChars == 0
    bridge = _build_bridge()
    bridge._typing_history_gateway = _summary_gateway()
    assert bridge.typingHistoryTotalCorrectChars == 97


def test_x09_typing_history_max_peak_speed():
    assert _build_bridge().typingHistoryMaxPeakSpeed == 0.0
    bridge = _build_bridge()
    bridge._typing_history_gateway = _summary_gateway()
    assert bridge.typingHistoryMaxPeakSpeed == 50.0


def test_x10_typing_history_average_accuracy():
    assert _build_bridge().typingHistoryAverageAccuracy == 0.0
    bridge = _build_bridge()
    bridge._typing_history_gateway = _summary_gateway()
    assert bridge.typingHistoryAverageAccuracy == 0.95


def test_x11_typing_history_average_peak_speed():
    assert _build_bridge().typingHistoryAveragePeakSpeed == 0.0
    bridge = _build_bridge()
    bridge._typing_history_gateway = _summary_gateway()
    assert bridge.typingHistoryAveragePeakSpeed == 48.2


def test_x12_typing_history_records():
    assert _build_bridge().typingHistoryRecords == []
    bridge = _build_bridge()
    gateway = _summary_gateway()
    bridge._typing_history_gateway = gateway
    assert bridge.typingHistoryRecords == [{"speed": 10}]
    gateway.get_records.assert_called_with(50)


def test_x13_typing_history_daily_trend_uses_period():
    assert _build_bridge().typingHistoryDailyTrend == []
    bridge = _build_bridge(_trend_period="week")
    gateway = _summary_gateway()
    bridge._typing_history_gateway = gateway
    assert bridge.typingHistoryDailyTrend == [{"day": "2026-12-06"}]
    gateway.get_trend.assert_called_with("week")


def test_x14_typing_history_max_records():
    bridge = _build_bridge()
    bridge._text_adapter = None
    assert bridge.typingHistoryMaxRecords == 2000
    bridge = _build_bridge()
    bridge._text_adapter.runtime_config = None
    assert bridge.typingHistoryMaxRecords == 2000
    bridge = _build_bridge()
    bridge._text_adapter.runtime_config.typing_history_max_records = 123
    assert bridge.typingHistoryMaxRecords == 123


# ============================================================
# Y setTypingHistoryMaxRecords ×5
# ============================================================


def test_y1_set_max_records_text_adapter_none_noop():
    bridge = _build_bridge()
    bridge._text_adapter = None
    changed = _capture(bridge, "typingHistoryChanged")
    bridge.setTypingHistoryMaxRecords(100)
    assert changed == []


def test_y2_set_max_records_runtime_config_none_noop():
    bridge = _build_bridge()
    bridge._text_adapter.runtime_config = None
    changed = _capture(bridge, "typingHistoryChanged")
    bridge.setTypingHistoryMaxRecords(100)
    assert changed == []


def test_y3_set_max_records_no_gateway_updates_and_emits():
    bridge = _build_bridge()
    changed = _capture(bridge, "typingHistoryChanged")
    bridge.setTypingHistoryMaxRecords(100)
    bridge._text_adapter.runtime_config.update_typing_history_max_records.assert_called_once_with(
        100
    )
    assert len(changed) == 1


def test_y4_set_max_records_gateway_under_limit_no_truncate():
    bridge = _build_bridge()
    gateway = MagicMock()
    gateway._load_normalized.return_value = {"records": [1, 2]}
    bridge._typing_history_gateway = gateway
    bridge._text_adapter.runtime_config.typing_history_max_records = 3
    changed = _capture(bridge, "typingHistoryChanged")
    bridge.setTypingHistoryMaxRecords(3)
    assert gateway._max_records == 3
    gateway._store.save.assert_not_called()
    assert len(changed) == 1


def test_y5_set_max_records_gateway_over_limit_truncates():
    bridge = _build_bridge()
    gateway = MagicMock()
    data = {"records": [1, 2, 3, 4, 5]}
    gateway._load_normalized.return_value = data
    bridge._typing_history_gateway = gateway
    bridge._text_adapter.runtime_config.typing_history_max_records = 3
    changed = _capture(bridge, "typingHistoryChanged")
    bridge.setTypingHistoryMaxRecords(3)
    assert gateway._max_records == 3
    assert data["records"] == [1, 2, 3]
    gateway._store.save.assert_called_once_with(data)
    assert len(changed) == 1


# ============================================================
# Z _save_reader_font_path ×1（直锁 4370）
# ============================================================


def test_z1_save_reader_font_path_delegates():
    bridge = _build_bridge()
    bridge._save_reader_font_path("/z.ttf")
    bridge._text_adapter.runtime_config.update_ui_config.assert_called_once_with(
        reader_font_path="/z.ttf"
    )
