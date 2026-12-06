"""ADR-583：bridge.py 分段十一（行 3178–3600）剩余盲区目标测试。

范围：_apply_slice_setup / _load_current_slice / collectSliceResult /
isLastSlice / _save_current_slice_if_needed / _update_progress_current_slice /
loadNextSlice / loadRandomSlice / _load_random_slice / loadPrevSlice /
shouldRetype / handleSliceRetype / handleSliceRetypeNoDecrease /
checkSliceResult / getOnFailAction / _compute_resume_slice / _find_progress /
hasSliceProgress / getSliceProgressInfo / getProgressKey /
getRestoredSliceSettings / clearPendingRestore / applySliceProgressRestore /
prepareSliceProgressRestore / _reload_current_slice / _cache_current_content /
shuffleCurrentSlice / buildAggregateScore / copyAggregateScore / exitSliceMode
（exitSliceMode 3593-3599 已有覆盖，不补；setSliceCriteria 起于 3600，属分段十二）。
缺口来源：全量 coverage（ADR-582 轮，
hidden_files/coverage_adr583_src.txt）：bridge.py 84%（2423 句 /
319 缺失），本段缺失 3202->3206, 3275, 3281-3296, 3308, 3313, 3340-3343,
3346-3348, 3353-3355, 3360, 3366-3367, 3373, 3378, 3383, 3402, 3408-3409,
3414-3441, 3446, 3455-3479, 3484-3485, 3507, 3509->3511, 3524->exit,
3531-3551, 3556->3558, 3558->exit, 3562, 3565, 3575-3579, 3584-3590。

夹具：Bridge.__new__ + QObject.__init__ 补 C++ 初始化（同
test_adr582_src_gaps.py）；adapters 一律 MagicMock，行为属性逐则显式赋值
（MagicMock 默认返回值 truthy，不可依赖；_typing_adapter.is_slice_mode
缺省 False）；信号用 connect 抓取，只断言状态 / 信号 / 行为，不断言文案。
"""

import json
from unittest.mock import MagicMock

from PySide6.QtCore import QObject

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
    bridge._pending_restore_key = ""
    bridge._slice_progress_usecase = None
    bridge._ott_segment_provider_factory = None
    for key, value in attrs.items():
        setattr(bridge, key, value)
    return bridge


def _apply_kwargs(**overrides):
    kwargs = {
        "text": "测试文本",
        "slice_size": 100,
        "start_slice": 1,
        "key_stroke_min": 100.0,
        "speed_min": 60,
        "accuracy_min": 95,
        "pass_count_min": 2,
        "on_fail_action": "retry",
        "auto_decrease_enabled": True,
        "key_stroke_decrease": 5.0,
        "speed_decrease": 3,
        "accuracy_decrease": 2,
        "restored_progress": None,
        "title": "",
    }
    kwargs.update(overrides)
    return kwargs


def _capture_slice_mode(bridge):
    emitted: list[int] = []
    bridge.sliceModeChanged.connect(lambda: emitted.append(1))
    return emitted


def _capture_window_title(bridge):
    emitted: list[int] = []
    bridge.windowTitleChanged.connect(lambda: emitted.append(1))
    return emitted


# ============================================================
# A _apply_slice_setup ×6
# ============================================================


def test_a1_total_zero_early_returns_before_restore_and_load():
    bridge = _build_bridge()
    bridge._typing_adapter.setup_slice_mode.return_value = 0
    bridge._load_current_slice = MagicMock()
    mode = _capture_slice_mode(bridge)
    bridge._apply_slice_setup(
        **_apply_kwargs(restored_progress={"current_slice": 2, "total_slices": 5})
    )
    bridge._typing_adapter.setup_slice_mode.assert_called_once()
    assert bridge._typing_adapter.setup_slice_mode.call_args.kwargs["start_slice"] == 2
    bridge._typing_adapter.restore_slice_progress.assert_not_called()
    bridge._load_current_slice.assert_not_called()
    assert mode == []
    assert bridge._coordinator.pending_slice_params == _PENDING


def test_a2_valid_restored_progress_rewrites_start_and_full_path():
    bridge = _build_bridge()
    bridge._typing_adapter.setup_slice_mode.return_value = 3
    bridge._wenlai_adapter = MagicMock()
    bridge._local_article_adapter = MagicMock()
    bridge._trainer_adapter = MagicMock()
    bridge._load_current_slice = MagicMock()
    mode = _capture_slice_mode(bridge)
    title = _capture_window_title(bridge)
    restored = {"current_slice": 2, "total_slices": 5}
    bridge._apply_slice_setup(
        **_apply_kwargs(
            key_stroke_min=55.0,
            speed_min=30,
            restored_progress=restored,
            title="标题",
        )
    )
    setup = bridge._typing_adapter.setup_slice_mode
    setup.assert_called_once()
    assert setup.call_args.kwargs["start_slice"] == 2
    assert setup.call_args.kwargs["key_stroke_min"] == 55.0
    bridge._typing_adapter.setTextTitle.assert_called_once_with("标题")
    assert title == [1]
    bridge._typing_adapter.restore_slice_progress.assert_called_once_with(restored)
    params = bridge._coordinator.pending_slice_params
    assert params["key_stroke_min"] == 55.0
    assert params["speed_min"] == 30
    assert params["accuracy_min"] == 95
    bridge._wenlai_adapter.clear_active.assert_called_once_with()
    bridge._local_article_adapter.clear_active.assert_called_once_with()
    bridge._trainer_adapter.clear_active.assert_called_once_with()
    bridge._coordinator._visited_slices.clear.assert_called_once_with()
    assert mode == [1]
    bridge._load_current_slice.assert_called_once_with()


def test_a3_saved_slice_one_keeps_original_start():
    bridge = _build_bridge()
    bridge._typing_adapter.setup_slice_mode.return_value = 3
    bridge._load_current_slice = MagicMock()
    bridge._apply_slice_setup(
        **_apply_kwargs(
            start_slice=1, restored_progress={"current_slice": 1, "total_slices": 5}
        )
    )
    assert bridge._typing_adapter.setup_slice_mode.call_args.kwargs["start_slice"] == 1


def test_a4_saved_slice_beyond_total_keeps_original_start():
    bridge = _build_bridge()
    bridge._typing_adapter.setup_slice_mode.return_value = 3
    bridge._load_current_slice = MagicMock()
    bridge._apply_slice_setup(
        **_apply_kwargs(
            start_slice=4, restored_progress={"current_slice": 9, "total_slices": 5}
        )
    )
    assert bridge._typing_adapter.setup_slice_mode.call_args.kwargs["start_slice"] == 4


def test_a5_no_restored_progress_skips_restore_but_continues():
    bridge = _build_bridge()
    bridge._typing_adapter.setup_slice_mode.return_value = 2
    bridge._load_current_slice = MagicMock()
    mode = _capture_slice_mode(bridge)
    bridge._apply_slice_setup(**_apply_kwargs())
    bridge._typing_adapter.restore_slice_progress.assert_not_called()
    assert mode == [1]
    bridge._load_current_slice.assert_called_once_with()


def test_a6_empty_title_skips_set_title_and_window_signal():
    bridge = _build_bridge()
    bridge._typing_adapter.setup_slice_mode.return_value = 2
    bridge._load_current_slice = MagicMock()
    title = _capture_window_title(bridge)
    bridge._apply_slice_setup(**_apply_kwargs(title=""))
    bridge._typing_adapter.setTextTitle.assert_not_called()
    assert title == []
    assert bridge._coordinator._source_slice_title == ""


# ============================================================
# B collectSliceResult ×7
# ============================================================


def test_b1_stats_none_early_returns_with_zero_calls():
    bridge = _build_bridge()
    bridge._typing_adapter.get_last_slice_stats.return_value = None
    status: list[str] = []
    bridge.sliceStatusChanged.connect(status.append)
    bridge.collectSliceResult()
    bridge._typing_adapter.collect_slice_result.assert_not_called()
    assert status == []


def test_b2_stats_empty_dict_early_returns():
    bridge = _build_bridge()
    bridge._typing_adapter.get_last_slice_stats.return_value = {}
    bridge.collectSliceResult()
    bridge._typing_adapter.collect_slice_result.assert_not_called()


def test_b3_stats_without_usecase_collects_and_emits():
    bridge = _build_bridge()
    stats = {"speed": 60}
    bridge._typing_adapter.get_last_slice_stats.return_value = stats
    bridge._typing_adapter.get_slice_status.return_value = "status-x"
    status: list[str] = []
    bridge.sliceStatusChanged.connect(status.append)
    mode = _capture_slice_mode(bridge)
    bridge.collectSliceResult()
    bridge._typing_adapter.collect_slice_result.assert_called_once_with(stats)
    assert status == ["status-x"]
    assert mode == [1]


def test_b4_snapshot_empty_skips_usecase_collect():
    bridge = _build_bridge()
    usecase = MagicMock()
    bridge._slice_progress_usecase = usecase
    bridge._typing_adapter.is_slice_mode.return_value = True
    bridge._typing_adapter.get_last_slice_stats.return_value = {"speed": 60}
    bridge._typing_adapter.get_slice_progress_snapshot.return_value = {}
    bridge.collectSliceResult()
    usecase.collect.assert_not_called()


def test_b5_empty_resolved_key_early_returns():
    bridge = _build_bridge()
    usecase = MagicMock()
    bridge._slice_progress_usecase = usecase
    bridge._typing_adapter.is_slice_mode.return_value = True
    bridge._typing_adapter.get_last_slice_stats.return_value = {"speed": 60}
    bridge._typing_adapter.get_slice_progress_snapshot.return_value = {
        "slice_text": "片文本"
    }
    usecase.resolve_key.return_value = ""
    bridge.collectSliceResult()
    usecase.resolve_key.assert_called_once()
    assert usecase.resolve_key.call_args.kwargs["raw_text"] == "片文本"
    usecase.collect.assert_not_called()


def test_b6_resolved_key_collects_with_defaults():
    bridge = _build_bridge()
    usecase = MagicMock()
    bridge._slice_progress_usecase = usecase
    bridge._typing_adapter.is_slice_mode.return_value = True
    bridge._typing_adapter.get_last_slice_stats.return_value = {"speed": 60}
    bridge._typing_adapter.text_title = "标题"
    snapshot = {"slice_text": "片文本"}
    bridge._typing_adapter.get_slice_progress_snapshot.return_value = snapshot
    bridge._progress_key_text = "原文"
    usecase.resolve_key.return_value = "key-1"
    bridge.collectSliceResult()
    resolve = usecase.resolve_key
    resolve.assert_called_once()
    assert resolve.call_args.kwargs["raw_text"] == "原文"
    assert resolve.call_args.kwargs["backend"] == "trainer"
    usecase.collect.assert_called_once()
    args, kwargs = usecase.collect.call_args
    assert args[0] is snapshot
    assert kwargs["key"] == "key-1"
    assert kwargs["title"] == "标题"
    assert kwargs["advance_mode"] == "sequential"
    assert kwargs["shuffle_seed"] is None


def test_b7_explicit_advance_mode_and_seed_pass_through():
    bridge = _build_bridge()
    usecase = MagicMock()
    bridge._slice_progress_usecase = usecase
    bridge._typing_adapter.is_slice_mode.return_value = True
    bridge._typing_adapter.get_last_slice_stats.return_value = {"speed": 60}
    bridge._typing_adapter.get_slice_progress_snapshot.return_value = {
        "slice_text": "片文本"
    }
    bridge._progress_key_text = "原文"
    bridge._current_shuffle_seed = 7
    bridge._coordinator.pending_slice_params["advance_mode"] = "random"
    usecase.resolve_key.return_value = "key-2"
    bridge.collectSliceResult()
    _, kwargs = usecase.collect.call_args
    assert kwargs["advance_mode"] == "random"
    assert kwargs["shuffle_seed"] == 7


# ============================================================
# C isLastSlice / shouldRetype / checkSliceResult / getOnFailAction ×5
# ============================================================


def test_c1_is_last_slice_returns_true():
    bridge = _build_bridge()
    bridge._typing_adapter.is_last_slice.return_value = True
    assert bridge.isLastSlice() is True


def test_c2_is_last_slice_returns_false():
    bridge = _build_bridge()
    bridge._typing_adapter.is_last_slice.return_value = False
    assert bridge.isLastSlice() is False


def test_c3_should_retype_returns_adapter_value():
    bridge = _build_bridge()
    bridge._typing_adapter.should_retype.return_value = False
    assert bridge.shouldRetype() is False


def test_c4_check_slice_result_returns_adapter_value():
    bridge = _build_bridge()
    bridge._typing_adapter.check_slice_result.return_value = "advance"
    assert bridge.checkSliceResult() == "advance"


def test_c5_get_on_fail_action_reads_attribute_not_method():
    bridge = _build_bridge()
    bridge._typing_adapter.on_fail_action = "retry"
    assert bridge.getOnFailAction() == "retry"


# ============================================================
# D _save_current_slice_if_needed ×2
# ============================================================


def test_d1_no_last_stats_skips_collect():
    bridge = _build_bridge()
    bridge._typing_adapter.get_last_slice_stats.return_value = None
    bridge.collectSliceResult = MagicMock()
    bridge._save_current_slice_if_needed()
    bridge.collectSliceResult.assert_not_called()


def test_d2_last_stats_present_collects():
    bridge = _build_bridge()
    bridge._typing_adapter.get_last_slice_stats.return_value = {"speed": 60}
    bridge.collectSliceResult = MagicMock()
    bridge._save_current_slice_if_needed()
    bridge.collectSliceResult.assert_called_once_with()


# ============================================================
# E _update_progress_current_slice ×4
# ============================================================


def test_e1_no_usecase_early_returns():
    bridge = _build_bridge()
    bridge._update_progress_current_slice()


def test_e2_not_slice_mode_early_returns():
    bridge = _build_bridge()
    usecase = MagicMock()
    bridge._slice_progress_usecase = usecase
    bridge._typing_adapter.is_slice_mode.return_value = False
    bridge._update_progress_current_slice()
    usecase.resolve_key.assert_not_called()
    usecase.update_current_slice.assert_not_called()


def test_e3_slice_mode_updates_with_key_and_index():
    bridge = _build_bridge()
    usecase = MagicMock()
    bridge._slice_progress_usecase = usecase
    bridge._typing_adapter.is_slice_mode.return_value = True
    bridge._typing_adapter.slice_index = 2
    bridge._progress_key_text = "原文"
    usecase.resolve_key.return_value = "key-1"
    bridge._update_progress_current_slice()
    assert usecase.resolve_key.call_args.kwargs["raw_text"] == "原文"
    usecase.update_current_slice.assert_called_once_with("key-1", 2)


def test_e4_empty_key_text_falls_back_to_slice_text():
    bridge = _build_bridge()
    usecase = MagicMock()
    bridge._slice_progress_usecase = usecase
    bridge._typing_adapter.is_slice_mode.return_value = True
    bridge._typing_adapter.slice_index = 1
    bridge._typing_adapter.slice_text = "片文本"
    bridge._progress_key_text = ""
    usecase.resolve_key.return_value = "key-2"
    bridge._update_progress_current_slice()
    assert usecase.resolve_key.call_args.kwargs["raw_text"] == "片文本"
    usecase.update_current_slice.assert_called_once_with("key-2", 1)


# ============================================================
# F loadNextSlice / loadPrevSlice / loadRandomSlice / _load_random_slice ×5
# ============================================================


def test_f1_load_next_slice_calls_save_coordinator_update():
    bridge = _build_bridge()
    bridge._save_current_slice_if_needed = MagicMock()
    bridge._update_progress_current_slice = MagicMock()
    bridge.loadNextSlice()
    bridge._save_current_slice_if_needed.assert_called_once_with()
    bridge._coordinator.load_next_slice.assert_called_once_with(bridge)
    bridge._update_progress_current_slice.assert_called_once_with()


def test_f2_load_prev_slice_calls_save_coordinator_update():
    bridge = _build_bridge()
    bridge._save_current_slice_if_needed = MagicMock()
    bridge._update_progress_current_slice = MagicMock()
    bridge.loadPrevSlice()
    bridge._save_current_slice_if_needed.assert_called_once_with()
    bridge._coordinator.load_prev_slice.assert_called_once_with(bridge)
    bridge._update_progress_current_slice.assert_called_once_with()


def test_f3_load_random_slice_not_slice_mode_calls_nothing():
    bridge = _build_bridge()
    bridge._typing_adapter.is_slice_mode.return_value = False
    bridge._save_current_slice_if_needed = MagicMock()
    bridge._update_progress_current_slice = MagicMock()
    bridge.loadRandomSlice()
    bridge._save_current_slice_if_needed.assert_not_called()
    bridge._coordinator.load_random_slice.assert_not_called()
    bridge._update_progress_current_slice.assert_not_called()


def test_f4_load_random_slice_slice_mode_calls_all_three():
    bridge = _build_bridge()
    bridge._typing_adapter.is_slice_mode.return_value = True
    bridge._save_current_slice_if_needed = MagicMock()
    bridge._update_progress_current_slice = MagicMock()
    bridge.loadRandomSlice()
    bridge._save_current_slice_if_needed.assert_called_once_with()
    bridge._coordinator.load_random_slice.assert_called_once_with(bridge)
    bridge._update_progress_current_slice.assert_called_once_with()


def test_f5_load_random_slice_helper_has_no_guard():
    bridge = _build_bridge()
    bridge._typing_adapter.is_slice_mode.return_value = False
    bridge._save_current_slice_if_needed = MagicMock()
    bridge._update_progress_current_slice = MagicMock()
    bridge._load_random_slice()
    bridge._save_current_slice_if_needed.assert_called_once_with()
    bridge._coordinator.load_random_slice.assert_called_once_with(bridge)
    bridge._update_progress_current_slice.assert_called_once_with()


# ============================================================
# G handleSliceRetype / handleSliceRetypeNoDecrease ×3
# ============================================================


def test_g1_retype_with_auto_decrease_decreases_and_emits():
    bridge = _build_bridge()
    bridge._typing_adapter.auto_decrease_enabled = True
    mode = _capture_slice_mode(bridge)
    bridge.handleSliceRetype()
    bridge._typing_adapter.decrease_metrics_on_fail.assert_called_once_with()
    assert mode == [1]
    bridge._coordinator.handle_slice_retype.assert_called_once_with(bridge)


def test_g2_retype_without_auto_decrease_skips_decrease():
    bridge = _build_bridge()
    bridge._typing_adapter.auto_decrease_enabled = False
    mode = _capture_slice_mode(bridge)
    bridge.handleSliceRetype()
    bridge._typing_adapter.decrease_metrics_on_fail.assert_not_called()
    assert mode == []
    bridge._coordinator.handle_slice_retype.assert_called_once_with(bridge)


def test_g3_retype_no_decrease_never_decreases():
    bridge = _build_bridge()
    bridge._typing_adapter.auto_decrease_enabled = True
    bridge.handleSliceRetypeNoDecrease()
    bridge._typing_adapter.decrease_metrics_on_fail.assert_not_called()
    bridge._coordinator.handle_slice_retype.assert_called_once_with(bridge)


# ============================================================
# H _compute_resume_slice ×3
# ============================================================
# 无 @staticmethod、无 self：只能经类调用（Bridge._compute_resume_slice），
# 经实例调用会把实例绑成第一个参数。


def test_h1_first_unpassed_index_returned():
    assert Bridge._compute_resume_slice([2, 0, 1], 2, 9) == 2


def test_h2_all_passed_falls_back_to_fallback():
    assert Bridge._compute_resume_slice([2, 2, 2], 2, 5) == 5


def test_h3_empty_list_falls_back_to_fallback():
    assert Bridge._compute_resume_slice([], 1, 3) == 3


# ============================================================
# I _find_progress / hasSliceProgress ×4
# ============================================================


def test_i1_find_progress_no_usecase_returns_empty():
    bridge = _build_bridge()
    assert bridge._find_progress("key-1", "标题") == (None, "")


def test_i2_find_progress_forwards_and_returns_value():
    bridge = _build_bridge()
    usecase = MagicMock()
    bridge._slice_progress_usecase = usecase
    usecase.find.return_value = ({"a": 1}, "hash-1")
    assert bridge._find_progress("key-1", "标题") == ({"a": 1}, "hash-1")
    usecase.find.assert_called_once_with("key-1", "标题")


def test_i3_has_slice_progress_none_returns_false():
    bridge = _build_bridge()
    bridge._find_progress = MagicMock(return_value=(None, ""))
    assert bridge.hasSliceProgress("key-1", "标题") is False


def test_i4_has_slice_progress_entry_returns_true():
    bridge = _build_bridge()
    bridge._find_progress = MagicMock(return_value=({"a": 1}, "hash-1"))
    assert bridge.hasSliceProgress("key-1", "标题") is True


# ============================================================
# J getSliceProgressInfo ×4
# ============================================================


def _progress_usecase(progress):
    usecase = MagicMock()
    usecase.find.return_value = (progress, "hash-1")
    return usecase


def test_j1_no_progress_returns_empty():
    bridge = _build_bridge()
    bridge._slice_progress_usecase = _progress_usecase(None)
    assert bridge.getSliceProgressInfo("key-1", "标题") == ""


def test_j2_full_progress_fields_asserted():
    bridge = _build_bridge()
    progress = {
        "current_slice": 2,
        "total_slices": 5,
        "text_title": "标题",
        "slice_size": 100,
        "advance_mode": "random",
        "last_accessed": "2026-12-06",
        "slice_pass_counts": [1, 2, 3],
        "metrics": {
            "pass_count_min": 2,
            "key_stroke_min": 100.0,
            "speed_min": 60,
            "accuracy_min": 95,
            "on_fail_action": "retry",
        },
    }
    bridge._slice_progress_usecase = _progress_usecase(progress)
    info = json.loads(bridge.getSliceProgressInfo("key-1", "标题"))
    assert info == {
        "saved_slice": 2,
        "saved_total": 5,
        "saved_title": "标题",
        "slice_size": 100,
        "advance_mode": "random",
        "last_accessed": "2026-12-06",
        "current_pass_count": 2,
        "saved_pass_count_min": 2,
        "saved_ks": 100.0,
        "saved_spd": 60,
        "saved_acc": 95,
        "saved_onfail": "retry",
    }


def test_j3_missing_metrics_and_advance_mode_use_defaults():
    bridge = _build_bridge()
    progress = {"current_slice": 1, "total_slices": 3}
    bridge._slice_progress_usecase = _progress_usecase(progress)
    info = json.loads(bridge.getSliceProgressInfo("key-1", "标题"))
    assert info == {
        "saved_slice": 1,
        "saved_total": 3,
        "saved_title": "",
        "slice_size": 0,
        "advance_mode": "sequential",
        "last_accessed": "",
        "current_pass_count": 0,
        "saved_pass_count_min": 1,
        "saved_ks": 0,
        "saved_spd": 0,
        "saved_acc": 0,
        "saved_onfail": "retype",
    }


def test_j4_pass_count_index_out_of_range_returns_zero():
    bridge = _build_bridge()
    progress = {"current_slice": 9, "total_slices": 9, "slice_pass_counts": [1, 2]}
    bridge._slice_progress_usecase = _progress_usecase(progress)
    info = json.loads(bridge.getSliceProgressInfo("key-1", "标题"))
    assert info["current_pass_count"] == 0
    assert info["saved_slice"] == 9


# ============================================================
# K getProgressKey ×2
# ============================================================


def test_k1_get_progress_key_forwards_to_module_function(monkeypatch):
    bridge = _build_bridge()
    monkeypatch.setattr(
        "src.backend.presentation.bridge._compute_progress_key",
        lambda key_type, identifier: "key-x",
    )
    assert bridge.getProgressKey("ott", "id-1") == "key-x"


def test_k2_get_progress_key_real_values():
    bridge = _build_bridge()
    assert bridge.getProgressKey("local_article", "a1") == "__local_article__:a1"
    assert bridge.getProgressKey("trainer", "t1") == "__trainer__:t1"
    assert bridge.getProgressKey("ott", "r1") == "ott:r1"
    assert bridge.getProgressKey("custom_text", "abc").startswith("__custom_text__:")


# ============================================================
# L getRestoredSliceSettings ×5
# ============================================================


def test_l1_no_pending_progress_returns_empty_json():
    bridge = _build_bridge()
    assert bridge.getRestoredSliceSettings() == "{}"


def test_l2_full_pending_progress_fields_asserted():
    bridge = _build_bridge()
    bridge._pending_restored_progress = {
        "slice_size": 100,
        "advance_mode": "random",
        "shuffle_seed": 42,
        "metrics": {
            "key_stroke_min": 100.0,
            "speed_min": 60,
            "accuracy_min": 95,
            "pass_count_min": 2,
            "on_fail_action": "retry",
            "auto_decrease_enabled": True,
            "key_stroke_decrease": 5.0,
            "speed_decrease": 3,
            "accuracy_decrease": 2,
        },
    }
    settings = json.loads(bridge.getRestoredSliceSettings())
    assert settings == {
        "slice_size": 100,
        "advance_mode": "random",
        "full_shuffle": True,
        "condition_on": True,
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


def test_l3_all_zero_metrics_and_none_onfail_condition_off():
    bridge = _build_bridge()
    bridge._pending_restored_progress = {
        "slice_size": 100,
        "metrics": {
            "key_stroke_min": 0,
            "speed_min": 0,
            "accuracy_min": 0,
            "on_fail_action": "none",
        },
    }
    settings = json.loads(bridge.getRestoredSliceSettings())
    assert settings["condition_on"] is False
    assert settings["full_shuffle"] is False
    assert settings["advance_mode"] == "sequential"


def test_l4_only_onfail_action_non_none_condition_on():
    bridge = _build_bridge()
    bridge._pending_restored_progress = {
        "metrics": {"on_fail_action": "retry"},
    }
    settings = json.loads(bridge.getRestoredSliceSettings())
    assert settings["condition_on"] is True
    assert settings["key_stroke_min"] == 0
    assert settings["speed_min"] == 0
    assert settings["accuracy_min"] == 0


def test_l5_missing_metrics_use_defaults():
    bridge = _build_bridge()
    bridge._pending_restored_progress = {"slice_size": 50}
    settings = json.loads(bridge.getRestoredSliceSettings())
    assert settings == {
        "slice_size": 50,
        "advance_mode": "sequential",
        "full_shuffle": False,
        "condition_on": False,
        "key_stroke_min": 0,
        "speed_min": 0,
        "accuracy_min": 0,
        "pass_count_min": 1,
        "on_fail_action": "none",
        "auto_decrease_enabled": False,
        "key_stroke_decrease": 0.0,
        "speed_decrease": 0,
        "accuracy_decrease": 0,
    }


# ============================================================
# M clearPendingRestore ×1
# ============================================================


def test_m1_clear_pending_restore_resets_both():
    bridge = _build_bridge()
    bridge._pending_restored_progress = {"current_slice": 2}
    bridge._pending_restore_key = "key-1"
    bridge.clearPendingRestore()
    assert bridge._pending_restored_progress is None
    assert bridge._pending_restore_key == ""


# ============================================================
# N applySliceProgressRestore ×4
# ============================================================


def test_n1_restore_true_with_progress_returns_progress_json():
    bridge = _build_bridge()
    progress = {"current_slice": 2, "total_slices": 5, "text_title": "标题"}
    bridge._find_progress = MagicMock(return_value=(progress, "hash-1"))
    result = bridge.applySliceProgressRestore("key-1", True, "标题")
    assert json.loads(result) == progress


def test_n2_restore_true_without_progress_returns_empty():
    bridge = _build_bridge()
    bridge._find_progress = MagicMock(return_value=(None, ""))
    assert bridge.applySliceProgressRestore("key-1", True, "标题") == ""


def test_n3_restore_false_with_key_deletes_by_hash_key():
    bridge = _build_bridge()
    usecase = MagicMock()
    bridge._slice_progress_usecase = usecase
    progress = {"current_slice": 2}
    bridge._find_progress = MagicMock(return_value=(progress, "hash-1"))
    assert bridge.applySliceProgressRestore("key-1", False, "标题") == ""
    usecase.delete_by_hash_key.assert_called_once_with("hash-1")


def test_n4_restore_false_without_key_deletes_nothing():
    bridge = _build_bridge()
    usecase = MagicMock()
    bridge._slice_progress_usecase = usecase
    bridge._find_progress = MagicMock(return_value=(None, ""))
    assert bridge.applySliceProgressRestore("key-1", False, "标题") == ""
    usecase.delete_by_hash_key.assert_not_called()


# ============================================================
# O prepareSliceProgressRestore ×4
# ============================================================


def test_o1_no_progress_leaves_pending_unchanged():
    bridge = _build_bridge()
    bridge._find_progress = MagicMock(return_value=(None, ""))
    bridge.prepareSliceProgressRestore("key-1", "标题")
    assert bridge._pending_restored_progress is None
    assert bridge._pending_restore_key == ""
    assert bridge._coordinator.pending_slice_params == _PENDING


def test_o2_full_progress_sets_pending_and_overrides_params():
    bridge = _build_bridge()
    progress = {
        "current_slice": 2,
        "total_slices": 5,
        "advance_mode": "random",
        "shuffle_seed": 7,
        "metrics": {
            "key_stroke_min": 50.0,
            "speed_min": 30,
            "accuracy_min": 90,
            "pass_count_min": 3,
            "on_fail_action": "retype",
            "auto_decrease_enabled": False,
            "key_stroke_decrease": 2.0,
            "speed_decrease": 1,
            "accuracy_decrease": 1,
        },
    }
    bridge._find_progress = MagicMock(return_value=(progress, "hash-2"))
    bridge.prepareSliceProgressRestore("key-1", "标题")
    assert bridge._pending_restored_progress is progress
    assert bridge._pending_restore_key == "hash-2"
    params = bridge._coordinator.pending_slice_params
    assert params["key_stroke_min"] == 50.0
    assert params["speed_min"] == 30
    assert params["accuracy_min"] == 90
    assert params["pass_count_min"] == 3
    assert params["on_fail_action"] == "retype"
    assert params["auto_decrease_enabled"] is False
    assert params["key_stroke_decrease"] == 2.0
    assert params["speed_decrease"] == 1
    assert params["accuracy_decrease"] == 1
    assert params["advance_mode"] == "random"
    assert params["full_shuffle"] is True


def test_o3_empty_saved_metrics_skips_override_and_no_seed_no_shuffle():
    bridge = _build_bridge()
    progress = {"advance_mode": "random", "metrics": {}}
    bridge._find_progress = MagicMock(return_value=(progress, "hash-3"))
    bridge.prepareSliceProgressRestore("key-1", "标题")
    assert bridge._pending_restored_progress is progress
    params = bridge._coordinator.pending_slice_params
    assert params["key_stroke_min"] == 100.0
    assert params["speed_min"] == 60
    assert params["advance_mode"] == "random"
    assert "full_shuffle" not in params


def test_o4_partial_metrics_override_only_present_keys():
    bridge = _build_bridge()
    progress = {"metrics": {"key_stroke_min": 50.0}}
    bridge._find_progress = MagicMock(return_value=(progress, "hash-4"))
    bridge.prepareSliceProgressRestore("key-1", "标题")
    params = bridge._coordinator.pending_slice_params
    assert params["key_stroke_min"] == 50.0
    assert params["speed_min"] == 60
    assert params["accuracy_min"] == 95
    assert params["pass_count_min"] == 2
    assert "advance_mode" not in params
    assert "full_shuffle" not in params


# ============================================================
# P _reload_current_slice / _cache_current_content / shuffleCurrentSlice /
# _load_current_slice ×4
# ============================================================


def test_p1_reload_current_slice_forwards_to_coordinator():
    bridge = _build_bridge()
    bridge._reload_current_slice()
    bridge._coordinator.load_current_slice.assert_called_once_with(bridge)


def test_p2_cache_current_content_forwards_to_adapter():
    bridge = _build_bridge()
    bridge._cache_current_content("片内容")
    bridge._typing_adapter.set_current_slice_content.assert_called_once_with("片内容")


def test_p3_shuffle_current_slice_forwards_to_coordinator():
    bridge = _build_bridge()
    bridge.shuffleCurrentSlice()
    bridge._coordinator.shuffle_current_slice.assert_called_once_with(bridge)


def test_p4_load_current_slice_forwards_to_coordinator():
    bridge = _build_bridge()
    bridge._load_current_slice()
    bridge._coordinator.load_current_slice.assert_called_once_with(bridge)


# ============================================================
# Q buildAggregateScore / copyAggregateScore ×6
# ============================================================


def test_q1_build_aggregate_score_none_data_returns_empty():
    bridge = _build_bridge()
    bridge._typing_adapter.get_aggregate_data.return_value = None
    assert bridge.buildAggregateScore() == ""


def test_q2_build_aggregate_score_empty_tuple_returns_empty():
    bridge = _build_bridge()
    bridge._typing_adapter.get_aggregate_data.return_value = ()
    assert bridge.buildAggregateScore() == ""


def test_q3_build_aggregate_score_forwards_and_returns_value():
    bridge = _build_bridge()
    stats = {"speed": 60}
    bridge._typing_adapter.get_aggregate_data.return_value = (stats, 3)
    bridge._typing_adapter.build_aggregate_score.return_value = "<b>聚合</b>"
    assert bridge.buildAggregateScore() == "<b>聚合</b>"
    bridge._typing_adapter.build_aggregate_score.assert_called_once_with(stats, 3)


def test_q4_copy_aggregate_score_none_data_skips_clipboard():
    bridge = _build_bridge()
    bridge._typing_adapter.get_aggregate_data.return_value = None
    bridge.copyToClipboard = MagicMock()
    bridge.copyAggregateScore()
    bridge.copyToClipboard.assert_not_called()


def test_q5_copy_aggregate_score_empty_text_skips_clipboard():
    bridge = _build_bridge()
    bridge._typing_adapter.get_aggregate_data.return_value = ({"speed": 60}, 3)
    bridge._typing_adapter.copy_aggregate_score.return_value = ""
    bridge.copyToClipboard = MagicMock()
    bridge.copyAggregateScore()
    bridge.copyToClipboard.assert_not_called()


def test_q6_copy_aggregate_score_copies_text():
    bridge = _build_bridge()
    stats = {"speed": 60}
    bridge._typing_adapter.get_aggregate_data.return_value = (stats, 3)
    bridge._typing_adapter.copy_aggregate_score.return_value = "聚合文本"
    bridge.copyToClipboard = MagicMock()
    bridge.copyAggregateScore()
    bridge._typing_adapter.copy_aggregate_score.assert_called_once_with(stats, 3)
    bridge.copyToClipboard.assert_called_once_with("聚合文本")
