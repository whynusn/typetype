"""ADR-581：bridge.py 分段九本地长文 / 练单器 Slot 段
（行 2602–2969）剩余单点盲区目标测试。

范围：_make_ott_segment_provider / loadOttCurrentSessionSegment /
_on_ott_current_session_segment_loaded / loadLocalArticles /
loadLocalArticlePreview / deleteLocalArticle / renameLocalArticle /
loadLocalArticleSegment（含 build_session 闭包）/
_on_local_file_session_built / _on_local_file_session_failed /
loadTrainers / loadTrainerPreview / loadTrainerSegment /
loadCurrentTrainerSegment / loadNextTrainerSegment /
loadPreviousTrainerSegment / shuffleCurrentTrainerGroup /
_prepare_for_trainer_load。缺口来源：全量 coverage（ADR-580 轮，
hidden_files/coverage_adr580_src.txt）：bridge.py 77%（2423 句 /
438 缺失 / 52 未走完弧），本段缺失 2643、2650–2670、2675→exit、
2681–2682、2687–2688、2693–2694、2705、2709–2712、2719、
2724–2730、2754、2757–2758、2760–2761、2795–2797、2801–2804、
2811→2817、2849–2853、2858→exit、2864–2865、2876、2880–2883、
2895–2904、2917、2918→2920、2931、2932→2934、2948、2949→2951、
2962、2963→2965。

夹具：Bridge.__new__ + QObject.__init__ 补 C++ 初始化（同
test_adr573/574/575/576/577/578/579/580_src_gaps.py）；adapters 一律
MagicMock，行为属性逐则显式赋值（MagicMock 默认返回值 truthy，不可
依赖；_typing_adapter.is_slice_mode 缺省 False）；信号用 connect 抓
取，只断言状态 / 信号 / 行为，不断言文案；_submit_to_thread_pool 用
实例属性 MagicMock 替换，只锁提交契约，不执行真实线程池，捕获的
fn/on_result/on_error 直接调用，覆盖 build_session 与两个回调。
"""

import types
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QObject

from src.backend.models.dto.text_session import TextKind
from src.backend.presentation.bridge import (
    Bridge,
    _compute_progress_key,
)
from src.backend.presentation.text_load_coordinator import TextSessionRequest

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
    bridge._coordinator.source_slice_title = "标题"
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
    local_failures: list[str] = []
    titles: list[int] = []
    slices: list[int] = []
    bridge.textLoaded.connect(lambda c, i, t: loaded.append((c, i, t)))
    bridge.textLoadFailed.connect(failures.append)
    bridge.localArticleSegmentLoadFailed.connect(local_failures.append)
    bridge.windowTitleChanged.connect(lambda: titles.append(1))
    bridge.sliceModeChanged.connect(lambda: slices.append(1))
    return loaded, failures, local_failures, titles, slices


def _request(segment_index=2, segment_size=100):
    return TextSessionRequest(
        generation=1,
        source="local",
        identifier="a1",
        segment_index=segment_index,
        segment_size=segment_size,
    )


def _article_bridge(**overrides):
    bridge = _build_bridge()
    adapter = MagicMock()
    bridge._local_article_adapter = adapter
    bridge._submit_to_thread_pool = MagicMock()
    for key, value in overrides.items():
        setattr(bridge, key, value)
    return bridge, adapter


def _trainer_bridge(**overrides):
    bridge = _build_bridge()
    adapter = MagicMock()
    adapter.trainer_loading = False
    bridge._trainer_adapter = adapter
    for key, value in overrides.items():
        setattr(bridge, key, value)
    return bridge, adapter


# ============================================================
# A _make_ott_segment_provider ×3
# ============================================================


def test_a1_factory_none_returns_none():
    bridge = _build_bridge()
    assert bridge._make_ott_segment_provider(MagicMock(), "e1", "r1", 1234, 500) is None


def test_a2_factory_create_passthrough():
    bridge = _build_bridge()
    factory = MagicMock()
    provider = MagicMock()
    factory.create.return_value = provider
    bridge._ott_segment_provider_factory = factory
    adapter = MagicMock()
    assert bridge._make_ott_segment_provider(adapter, "e1", "r1", 1234, 500) is provider
    factory.create.assert_called_once_with(adapter, "e1", "r1", 1234, 500)


def test_a3_factory_create_none_passthrough():
    bridge = _build_bridge()
    factory = MagicMock()
    factory.create.return_value = None
    bridge._ott_segment_provider_factory = factory
    assert bridge._make_ott_segment_provider(MagicMock(), "e1", "r1", 0, 0) is None


# ============================================================
# B loadOttCurrentSessionSegment ×3
# ============================================================


def _ott_session_bridge():
    bridge = _build_bridge()
    bridge._submit_to_thread_pool = MagicMock()
    return bridge


def test_b1_submit_wires_fn_and_callbacks():
    bridge = _ott_session_bridge()
    bridge.loadOttCurrentSessionSegment(3)
    submit = bridge._submit_to_thread_pool
    submit.assert_called_once()
    kwargs = submit.call_args.kwargs
    fn, on_result, on_error = kwargs["fn"], kwargs["on_result"], kwargs["on_error"]
    assert callable(fn)
    assert on_result == bridge._on_ott_current_session_segment_loaded
    assert callable(on_error)


def test_b2_submitted_fn_calls_get_text_session_segment():
    bridge = _ott_session_bridge()
    expected = types.SimpleNamespace(index=1, total=1, content="段")
    bridge._text_adapter.get_text_session_segment.return_value = expected
    bridge.loadOttCurrentSessionSegment(2)
    fn = bridge._submit_to_thread_pool.call_args.kwargs["fn"]
    assert fn() is expected
    bridge._text_adapter.get_text_session_segment.assert_called_once_with(2)


def test_b3_submitted_on_error_emits_text_load_failed_once():
    bridge = _ott_session_bridge()
    _, failures, _, _, _ = _capture(bridge)
    bridge.loadOttCurrentSessionSegment(1)
    on_error = bridge._submit_to_thread_pool.call_args.kwargs["on_error"]
    on_error("boom")
    assert len(failures) == 1


# ============================================================
# C _on_ott_current_session_segment_loaded ×3
# ============================================================


def test_c1_none_result_emits_failure_once():
    bridge = _build_bridge()
    _, failures, _, titles, slices = _capture(bridge)
    bridge._on_ott_current_session_segment_loaded(None)
    assert len(failures) == 1
    assert titles == []
    assert slices == []
    bridge._typing_adapter.setTextTitle.assert_not_called()


def test_c2_full_path_title_index_total_and_signals():
    bridge = _build_bridge()
    loaded, failures, _, titles, slices = _capture(bridge)
    result = types.SimpleNamespace(index=2, total=5, content="OTT 正文")
    bridge._on_ott_current_session_segment_loaded(result)
    assert failures == []
    assert loaded == [("OTT 正文", -1, "标题 2/5")]
    assert titles == [1]
    assert slices == [1]
    bridge._typing_adapter.setTextTitle.assert_called_once_with("标题 2/5")
    bridge._coordinator._cache_current_content.assert_called_once_with("OTT 正文")
    bridge._typing_adapter.reset_slice_pass_count.assert_called_once_with(2)
    bridge._typing_adapter.set_slice_index.assert_called_once_with(2)
    bridge._typing_adapter.restore_slice_metrics.assert_called_once_with(2)
    bridge._typing_adapter.set_session_slice_size.assert_called_once_with(500)


def test_c3_empty_title_label_falls_back_to_ott():
    bridge = _build_bridge()
    bridge._coordinator._source_slice_title = ""
    bridge._coordinator.source_slice_title = ""
    loaded, failures, _, _, _ = _capture(bridge)
    result = types.SimpleNamespace(index=3, total=4, content="正文")
    bridge._on_ott_current_session_segment_loaded(result)
    assert failures == []
    assert loaded == [("正文", -1, "OTT 3/4")]
    bridge._typing_adapter.setTextTitle.assert_called_once_with("OTT 3/4")


# ============================================================
# D 本地长文简单 Slot 透传 ×8
# ============================================================


def test_d1_load_local_articles_adapter_none_is_noop():
    bridge = _build_bridge()
    bridge.loadLocalArticles()
    bridge._coordinator.prepare_for_local_article_load.assert_not_called()


def test_d2_load_local_articles_forwards_to_adapter():
    bridge, adapter = _article_bridge()
    bridge.loadLocalArticles()
    adapter.loadLocalArticles.assert_called_once_with()


def test_d3_load_local_article_preview_adapter_none_is_noop():
    bridge = _build_bridge()
    bridge.loadLocalArticlePreview("a1")


def test_d4_load_local_article_preview_forwards_to_adapter():
    bridge, adapter = _article_bridge()
    bridge.loadLocalArticlePreview("a1")
    adapter.loadLocalArticlePreview.assert_called_once_with("a1")


def test_d5_delete_local_article_adapter_none_is_noop():
    bridge = _build_bridge()
    bridge.deleteLocalArticle("a1")


def test_d6_delete_local_article_forwards_to_adapter():
    bridge, adapter = _article_bridge()
    bridge.deleteLocalArticle("a1")
    adapter.deleteArticle.assert_called_once_with("a1")


def test_d7_rename_local_article_adapter_none_is_noop():
    bridge = _build_bridge()
    bridge.renameLocalArticle("a1", "新标题")


def test_d8_rename_local_article_forwards_to_adapter():
    bridge, adapter = _article_bridge()
    bridge.renameLocalArticle("a1", "新标题")
    adapter.renameArticle.assert_called_once_with("a1", "新标题")


# ============================================================
# E loadLocalArticleSegment 分发 ×6
# ============================================================


def test_e1_adapter_none_returns_without_coordinator():
    bridge = _build_bridge()
    bridge._submit_to_thread_pool = MagicMock()
    bridge.loadLocalArticleSegment("a1", 1, 100)
    bridge._coordinator.prepare_for_local_article_load.assert_not_called()
    bridge._coordinator.begin_request.assert_not_called()
    bridge._submit_to_thread_pool.assert_not_called()


def test_e2_pending_valid_slice_overrides_segment_index():
    bridge, _ = _article_bridge()
    bridge._pending_restored_progress = {"current_slice": 2, "total_slices": 5}
    bridge.loadLocalArticleSegment("a1", 1, 100)
    bridge._coordinator.begin_request.assert_called_once_with("local", "a1", 2, 100)


def test_e3_pending_slice_out_of_range_keeps_requested_index():
    bridge, _ = _article_bridge()
    bridge._pending_restored_progress = {"current_slice": 9, "total_slices": 5}
    bridge.loadLocalArticleSegment("a1", 1, 100)
    bridge._coordinator.begin_request.assert_called_once_with("local", "a1", 1, 100)


def test_e4_pending_slice_zero_keeps_requested_index():
    bridge, _ = _article_bridge()
    bridge._pending_restored_progress = {"current_slice": 0, "total_slices": 5}
    bridge.loadLocalArticleSegment("a1", 3, 100)
    bridge._coordinator.begin_request.assert_called_once_with("local", "a1", 3, 100)


def test_e5_active_request_none_returns_without_submit():
    bridge, _ = _article_bridge()
    bridge._coordinator.active_request = None
    bridge.loadLocalArticleSegment("a1", 1, 100)
    bridge._coordinator.begin_request.assert_called_once_with("local", "a1", 1, 100)
    bridge._submit_to_thread_pool.assert_not_called()


def test_e6_submit_once_with_build_session_and_callbacks():
    bridge, _ = _article_bridge()
    bridge.loadLocalArticleSegment("a1", 1, 100)
    bridge._coordinator.prepare_for_local_article_load.assert_called_once_with(bridge)
    submit = bridge._submit_to_thread_pool
    submit.assert_called_once()
    fn, on_result, on_error = submit.call_args.args
    assert callable(fn)
    assert callable(on_result)
    assert callable(on_error)


# ============================================================
# F build_session 闭包 ×6
# ============================================================


def _capture_build_session(bridge):
    bridge.loadLocalArticleSegment("a1", 1, 100)
    return bridge._submit_to_thread_pool.call_args.args[0]


def test_f1_unresolved_path_returns_legacy():
    bridge, adapter = _article_bridge()
    adapter.resolve_article_path.return_value = None
    fn = _capture_build_session(bridge)
    assert fn() == ("legacy", None, None, "", None)


def test_f2_file_success_builds_session(tmp_path):
    bridge, adapter = _article_bridge()
    article = tmp_path / "a.txt"
    article.write_text("全文", encoding="utf-8")
    adapter.resolve_article_path.return_value = str(article)
    adapter.get_article_title.return_value = "长文标题"
    usecase = MagicMock()
    result = types.SimpleNamespace(index=1, total=1, content="全文")
    bridge._text_adapter.buildFileTextSession.return_value = (usecase, result)
    fn = _capture_build_session(bridge)
    assert fn() == ("file", usecase, result, "长文标题", None)
    kwargs = bridge._text_adapter.buildFileTextSession.call_args.kwargs
    assert kwargs["file_path"] == str(article)
    assert kwargs["kind"] is TextKind.LOCAL_ARTICLE
    assert kwargs["identifier"] == "a1"
    assert kwargs["title"] == "长文标题"
    assert ":" in kwargs["version"]
    assert kwargs["slice_size"] == 100
    assert kwargs["start_slice"] == 1


def test_f3_build_none_returns_failed():
    bridge, adapter = _article_bridge()
    adapter.resolve_article_path.return_value = "/tmp/a.txt"
    adapter.get_article_title.return_value = "标题"
    bridge._text_adapter.buildFileTextSession.return_value = None
    fn = _capture_build_session(bridge)
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(
            "pathlib.Path.stat",
            lambda self: types.SimpleNamespace(st_size=10, st_mtime=123.0),
        )
        assert fn() == ("failed", None, None, "", None)


def test_f4_missing_file_raises_os_error(tmp_path):
    bridge, adapter = _article_bridge()
    adapter.resolve_article_path.return_value = str(tmp_path / "missing.txt")
    fn = _capture_build_session(bridge)
    with pytest.raises(FileNotFoundError):
        fn()


def test_f5_full_shuffle_saved_seed_uses_saved_seed(tmp_path):
    bridge, adapter = _article_bridge()
    article = tmp_path / "a.txt"
    article.write_text("全文", encoding="utf-8")
    adapter.resolve_article_path.return_value = str(article)
    adapter.get_article_title.return_value = "标题"
    usecase = MagicMock()
    shuffled = MagicMock()
    seg = types.SimpleNamespace(index=1, total=3, content="洗后")
    usecase.shuffle_all_virtual.return_value = shuffled
    shuffled.get_segment.return_value = seg
    bridge._text_adapter.buildFileTextSession.return_value = (
        usecase,
        types.SimpleNamespace(index=1, total=3, content="全文"),
    )
    bridge._coordinator.pending_slice_params["full_shuffle"] = True
    bridge._pending_restored_progress = {
        "current_slice": 1,
        "total_slices": 3,
        "shuffle_seed": 77,
    }
    fn = _capture_build_session(bridge)
    assert fn() == ("file", shuffled, seg, "标题", 77)
    usecase.shuffle_all_virtual.assert_called_once_with(77)
    shuffled.get_segment.assert_called_once_with(1, 100)


def test_f6_full_shuffle_no_saved_seed_uses_random_seed(tmp_path, monkeypatch):
    bridge, adapter = _article_bridge()
    article = tmp_path / "a.txt"
    article.write_text("全文", encoding="utf-8")
    adapter.resolve_article_path.return_value = str(article)
    adapter.get_article_title.return_value = "标题"
    usecase = MagicMock()
    shuffled = MagicMock()
    seg = types.SimpleNamespace(index=1, total=3, content="洗后")
    usecase.shuffle_all_virtual.return_value = shuffled
    shuffled.get_segment.return_value = seg
    bridge._text_adapter.buildFileTextSession.return_value = (
        usecase,
        types.SimpleNamespace(index=1, total=3, content="全文"),
    )
    bridge._coordinator.pending_slice_params["full_shuffle"] = True
    bridge._pending_restored_progress = {"current_slice": 1, "total_slices": 3}
    monkeypatch.setattr("random.randint", lambda a, b: 999)
    fn = _capture_build_session(bridge)
    assert fn() == ("file", shuffled, seg, "标题", 999)
    usecase.shuffle_all_virtual.assert_called_once_with(999)


# ============================================================
# G _on_local_file_session_built ×7
# ============================================================


def _built_bridge(**overrides):
    bridge, adapter = _article_bridge()
    bridge._coordinator.is_active_request.return_value = True
    for key, value in overrides.items():
        setattr(bridge, key, value)
    return bridge, adapter


def test_g1_inactive_request_returns_silently():
    bridge, adapter = _built_bridge()
    bridge._coordinator.is_active_request.return_value = False
    loaded, failures, _, _, _ = _capture(bridge)
    bridge._on_local_file_session_built(
        _request(), "a1", 100, ("file", MagicMock(), None, "标题", None)
    )
    assert loaded == []
    assert failures == []
    bridge._text_adapter.attachTextSession.assert_not_called()


def test_g2_legacy_mode_uses_adapter_segment_load():
    bridge, adapter = _built_bridge()
    bridge._on_local_file_session_built(
        _request(), "a1", 100, ("legacy", None, None, "", None)
    )
    bridge._typing_adapter.setup_local_article_session.assert_called_once_with()
    assert bridge._coordinator.source_slice_backend is None
    assert bridge._coordinator.source_slice_article_id == "a1"
    assert bridge._coordinator.source_slice_segment_size == 100
    adapter.loadLocalArticleSegment.assert_called_once_with("a1", 2, 100)


def test_g3_failed_mode_fails_request_and_emits_once():
    bridge, _ = _built_bridge()
    _, failures, _, _, _ = _capture(bridge)
    bridge._on_local_file_session_built(
        _request(), "a1", 100, ("failed", None, None, "", None)
    )
    bridge._coordinator.fail_request.assert_called_once_with()
    assert len(failures) == 1
    bridge._text_adapter.attachTextSession.assert_not_called()


def test_g4_file_mode_multi_slice_title_and_full_setup():
    bridge, _ = _built_bridge()
    loaded, failures, _, titles, slices = _capture(bridge)
    usecase = MagicMock()
    result = types.SimpleNamespace(index=2, total=5, content="正文")
    bridge._on_local_file_session_built(
        _request(), "a1", 100, ("file", usecase, result, "标题", None)
    )
    assert failures == []
    assert loaded == [("正文", -1, "标题 2/5")]
    assert titles == [1]
    assert slices == [1]
    bridge._text_adapter.attachTextSession.assert_called_once_with(usecase, 100)
    bridge._typing_adapter.setTextTitle.assert_called_once_with("标题 2/5")
    bridge._coordinator._cache_current_content.assert_called_once_with("正文")
    assert bridge._coordinator.source_slice_backend == "local_article"
    assert bridge._coordinator.source_slice_article_id == "a1"
    assert bridge._coordinator.source_slice_segment_size == 100
    setup = bridge._typing_adapter.setup_sourced_slice_mode
    setup.assert_called_once()
    assert setup.call_args.args == (2, 5)
    assert setup.call_args.kwargs["slice_size"] == 100
    assert setup.call_args.kwargs["on_fail_action"] == "retype"
    assert setup.call_args.kwargs["key_stroke_min"] == 100.0
    assert setup.call_args.kwargs["speed_min"] == 60
    assert setup.call_args.kwargs["accuracy_min"] == 95
    assert setup.call_args.kwargs["pass_count_min"] == 2
    assert setup.call_args.kwargs["reset_counts"] is True
    assert setup.call_args.kwargs["auto_decrease_enabled"] is True
    assert setup.call_args.kwargs["key_stroke_decrease"] == 5.0
    assert setup.call_args.kwargs["speed_decrease"] == 3
    assert setup.call_args.kwargs["accuracy_decrease"] == 2
    bridge._coordinator.complete_request.assert_called_once_with()


def test_g5_file_mode_single_slice_keeps_plain_title():
    bridge, _ = _built_bridge()
    loaded, _, _, _, _ = _capture(bridge)
    usecase = MagicMock()
    result = types.SimpleNamespace(index=1, total=1, content="正文")
    bridge._on_local_file_session_built(
        _request(segment_index=1), "a1", 100, ("file", usecase, result, "标题", None)
    )
    assert loaded == [("正文", -1, "标题")]
    bridge._typing_adapter.setTextTitle.assert_called_once_with("标题")


def test_g6_file_mode_shuffle_seed_records_seed_and_key():
    bridge, _ = _built_bridge()
    saved = {"current_slice": 1, "total_slices": 1}
    bridge._pending_restored_progress = saved
    usecase = MagicMock()
    result = types.SimpleNamespace(index=1, total=1, content="正文")
    bridge._on_local_file_session_built(
        _request(segment_index=1), "a1", 100, ("file", usecase, result, "标题", 777)
    )
    assert bridge._current_shuffle_seed == 777
    assert saved["shuffle_seed"] == 777
    assert bridge._progress_key_override == _compute_progress_key("local_article", "a1")
    bridge._typing_adapter.restore_slice_progress.assert_called_once_with(saved)


def test_g7_file_mode_shuffle_seed_without_saved_progress():
    bridge, _ = _built_bridge()
    bridge._pending_restored_progress = None
    usecase = MagicMock()
    result = types.SimpleNamespace(index=1, total=1, content="正文")
    bridge._on_local_file_session_built(
        _request(segment_index=1), "a1", 100, ("file", usecase, result, "标题", 777)
    )
    assert bridge._current_shuffle_seed == 777
    assert bridge._progress_key_override == _compute_progress_key("local_article", "a1")
    bridge._typing_adapter.restore_slice_progress.assert_not_called()


# ============================================================
# H _on_local_file_session_failed ×2
# ============================================================


def test_h1_inactive_request_returns_silently():
    bridge, _ = _built_bridge()
    bridge._coordinator.is_active_request.return_value = False
    _, _, local_failures, _, _ = _capture(bridge)
    bridge._on_local_file_session_failed(_request(), "boom")
    assert local_failures == []
    bridge._coordinator.fail_request.assert_not_called()


def test_h2_active_request_fails_and_emits_once():
    bridge, _ = _built_bridge()
    bridge._pending_restored_progress = {"current_slice": 1}
    _, _, local_failures, _, _ = _capture(bridge)
    bridge._on_local_file_session_failed(_request(), "boom")
    bridge._coordinator.fail_request.assert_called_once_with()
    assert bridge._pending_restored_progress is None
    assert len(local_failures) == 1


# ============================================================
# I loadTrainers / loadTrainerPreview ×4
# ============================================================


def test_i1_load_trainers_adapter_none_is_noop():
    bridge = _build_bridge()
    bridge.loadTrainers()


def test_i2_load_trainers_forwards_to_adapter():
    bridge, adapter = _trainer_bridge()
    bridge.loadTrainers()
    adapter.loadTrainers.assert_called_once_with()


def test_i3_load_trainer_preview_adapter_none_is_noop():
    bridge = _build_bridge()
    bridge.loadTrainerPreview("t1")


def test_i4_load_trainer_preview_forwards_to_adapter():
    bridge, adapter = _trainer_bridge()
    bridge.loadTrainerPreview("t1")
    adapter.loadTrainerPreview.assert_called_once_with("t1")


# ============================================================
# J loadTrainerSegment ×5
# ============================================================


def test_j1_adapter_none_returns_without_coordinator():
    bridge = _build_bridge()
    bridge.loadTrainerSegment("t1", 1, 100)
    bridge._coordinator.begin_request.assert_not_called()


def test_j2_pending_valid_slice_overrides_group_index():
    bridge, adapter = _trainer_bridge()
    bridge._pending_restored_progress = {"current_slice": 3, "total_slices": 4}
    bridge.loadTrainerSegment("t1", 1, 100)
    bridge._coordinator.begin_request.assert_called_once_with("trainer", "t1", 3, 100)
    adapter.loadTrainerSegment.assert_called_once_with(
        "t1", 3, 100, full_shuffle=False, seed=None
    )


def test_j3_no_shuffle_calls_adapter_with_none_seed():
    bridge, adapter = _trainer_bridge()
    bridge.loadTrainerSegment("t1", 2, 50)
    assert bridge._current_shuffle_seed is None
    adapter.loadTrainerSegment.assert_called_once_with(
        "t1", 2, 50, full_shuffle=False, seed=None
    )


def test_j4_full_shuffle_saved_seed_uses_saved_seed():
    bridge, adapter = _trainer_bridge()
    bridge._coordinator.pending_slice_params["full_shuffle"] = True
    bridge._pending_restored_progress = {"shuffle_seed": 42}
    bridge.loadTrainerSegment("t1", 1, 100)
    assert bridge._current_shuffle_seed == 42
    adapter.loadTrainerSegment.assert_called_once_with(
        "t1", 1, 100, full_shuffle=True, seed=42
    )


def test_j5_full_shuffle_no_saved_seed_uses_random_seed(monkeypatch):
    bridge, adapter = _trainer_bridge()
    bridge._coordinator.pending_slice_params["full_shuffle"] = True
    monkeypatch.setattr("random.randint", lambda a, b: 12345)
    bridge.loadTrainerSegment("t1", 1, 100)
    assert bridge._current_shuffle_seed == 12345
    adapter.loadTrainerSegment.assert_called_once_with(
        "t1", 1, 100, full_shuffle=True, seed=12345
    )


# ============================================================
# K loadCurrent / loadNext / loadPreviousTrainerSegment ×11
# ============================================================


def test_k1_current_adapter_none_is_noop():
    bridge = _build_bridge()
    bridge.loadCurrentTrainerSegment()
    bridge._coordinator.begin_request.assert_not_called()


def test_k2_current_loading_adapter_is_noop():
    bridge, adapter = _trainer_bridge()
    adapter.trainer_loading = True
    bridge.loadCurrentTrainerSegment()
    bridge._coordinator.begin_request.assert_not_called()


def test_k3_current_trainer_backend_skips_prepare():
    bridge, adapter = _trainer_bridge()
    bridge._typing_adapter.slice_index = 2
    bridge._coordinator.source_slice_backend = "trainer"
    bridge.loadCurrentTrainerSegment()
    bridge._coordinator.prepare_for_trainer_load.assert_not_called()
    bridge._coordinator.begin_request.assert_called_once_with("trainer", "t1", 2, 100)
    adapter.loadCurrentTrainerSegment.assert_called_once_with()


def test_k4_current_other_backend_prepares_first():
    bridge, adapter = _trainer_bridge()
    bridge._typing_adapter.slice_index = 2
    bridge._coordinator.source_slice_backend = "local_article"
    bridge.loadCurrentTrainerSegment()
    bridge._coordinator.prepare_for_trainer_load.assert_called_once_with(bridge)
    adapter.loadCurrentTrainerSegment.assert_called_once_with()


def test_k5_next_advances_index():
    bridge, adapter = _trainer_bridge()
    bridge._typing_adapter.slice_index = 2
    bridge._typing_adapter.slice_total = 5
    bridge.loadNextTrainerSegment()
    bridge._coordinator.begin_request.assert_called_once_with("trainer", "t1", 3, 100)
    adapter.loadNextTrainerSegment.assert_called_once_with()


def test_k6_next_wraps_at_total():
    bridge, adapter = _trainer_bridge()
    bridge._typing_adapter.slice_index = 5
    bridge._typing_adapter.slice_total = 5
    bridge.loadNextTrainerSegment()
    bridge._coordinator.begin_request.assert_called_once_with("trainer", "t1", 1, 100)


def test_k7_next_zero_total_falls_back_to_one():
    bridge, adapter = _trainer_bridge()
    bridge._typing_adapter.slice_index = 1
    bridge._typing_adapter.slice_total = 0
    bridge.loadNextTrainerSegment()
    bridge._coordinator.begin_request.assert_called_once_with("trainer", "t1", 1, 100)


def test_k8_previous_decrements_index():
    bridge, adapter = _trainer_bridge()
    bridge._typing_adapter.slice_index = 3
    bridge.loadPreviousTrainerSegment()
    bridge._coordinator.begin_request.assert_called_once_with("trainer", "t1", 2, 100)
    adapter.loadPreviousTrainerSegment.assert_called_once_with()


def test_k9_previous_floors_at_one():
    bridge, adapter = _trainer_bridge()
    bridge._typing_adapter.slice_index = 1
    bridge.loadPreviousTrainerSegment()
    bridge._coordinator.begin_request.assert_called_once_with("trainer", "t1", 1, 100)


def test_k10_next_adapter_none_is_noop():
    bridge = _build_bridge()
    bridge.loadNextTrainerSegment()
    bridge._coordinator.begin_request.assert_not_called()


def test_k11_previous_loading_adapter_is_noop():
    bridge, adapter = _trainer_bridge()
    adapter.trainer_loading = True
    bridge.loadPreviousTrainerSegment()
    bridge._coordinator.begin_request.assert_not_called()


# ============================================================
# L shuffleCurrentTrainerGroup ×4
# ============================================================


def test_l1_shuffle_adapter_none_is_noop():
    bridge = _build_bridge()
    bridge.shuffleCurrentTrainerGroup()


def test_l2_shuffle_loading_adapter_is_noop():
    bridge, adapter = _trainer_bridge()
    adapter.trainer_loading = True
    bridge.shuffleCurrentTrainerGroup()
    adapter.shuffleCurrentTrainerGroup.assert_not_called()


def test_l3_shuffle_trainer_backend_calls_adapter_directly():
    bridge, adapter = _trainer_bridge()
    bridge._coordinator.source_slice_backend = "trainer"
    bridge.shuffleCurrentTrainerGroup()
    bridge._coordinator.prepare_for_trainer_load.assert_not_called()
    adapter.shuffleCurrentTrainerGroup.assert_called_once_with()


def test_l4_shuffle_other_backend_prepares_first():
    bridge, adapter = _trainer_bridge()
    bridge._coordinator.source_slice_backend = "local_article"
    bridge.shuffleCurrentTrainerGroup()
    bridge._coordinator.prepare_for_trainer_load.assert_called_once_with(bridge)
    adapter.shuffleCurrentTrainerGroup.assert_called_once_with()
