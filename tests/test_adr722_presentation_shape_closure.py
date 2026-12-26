"""ADR-722: presentation 层直达面形状收口。

探针实证：coordinator 全线未收口（强转毒化驻留、NaN/generator
裸崩且崩前 generation 已推进、setter 裸赋值、getter 别名、
payload 非 dict 裸崩、巨数 total 全量物化）；bridge 残余 Slot
（联邦载文零校验先清状态、假 bool 派发落盘、容器 str() 垃圾化、
回包别名/NaN 进 Property）；typing_adapter 先写字段再派发、
直写 session 私有字段绕清洗、别名返回；收尾小节别名/假 bool。
"""

from __future__ import annotations

import math
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QObject

from src.backend.presentation.adapters.font_adapter import FontAdapter
from src.backend.presentation.adapters.local_article_adapter import (
    LocalArticleAdapter,
)
from src.backend.presentation.adapters.registry_adapter import RegistryAdapter
from src.backend.presentation.adapters.text_adapter import TextAdapter
from src.backend.presentation.adapters.typing_adapter import TypingAdapter
from src.backend.presentation.adapters.wenlai_adapter import WenlaiAdapter
from src.backend.presentation.bridge import Bridge, _FederationSegmentAdapter
from src.backend.presentation.models.open_library_model import OpenLibraryListModel
from src.backend.presentation.text_load_coordinator import (
    TextLoadCoordinator,
    TextSessionRequest,
)
from src.backend.utils.safe_numbers import MAX_QT_INT
from src.backend.utils.slice_snapshot import clean_pending_slice_params

HUGE = "x" * 100_000
NAN = float("nan")
INF = float("inf")


def _coord():
    typing = MagicMock()
    typing.slice_index = 1
    typing.slice_total = 5
    typing.get_current_slice_text.return_value = "测试文本"
    typing.get_shuffled_slice_text.return_value = "本文试测"
    coord = TextLoadCoordinator(
        typing_adapter=typing,
        text_adapter=MagicMock(),
        wenlai_adapter=MagicMock(),
        local_article_adapter=MagicMock(),
        trainer_adapter=MagicMock(),
    )
    return coord, typing


def _bridge(real_coord=False):
    br = Bridge.__new__(Bridge)
    QObject.__init__(br)
    for attr in (
        "_typing_adapter",
        "_text_adapter",
        "_registry_adapter",
        "_coordinator",
        "_char_stats_adapter",
        "_upload_text_adapter",
        "_local_article_adapter",
        "_trainer_adapter",
        "_wenlai_adapter",
        "_ai_text_adapter",
        "_font_adapter",
        "_ziti_adapter",
        "_update_adapter",
        "_key_listener",
        "_slice_progress_usecase",
        "_slice_metrics_prefs_usecase",
        "_typing_history_gateway",
        "_ott_segment_provider_factory",
        "_typing_totals_gateway",
    ):
        setattr(br, attr, MagicMock())
    if real_coord:
        br._coordinator = TextLoadCoordinator(
            MagicMock(), MagicMock(), MagicMock(), MagicMock(), MagicMock()
        )
    br._text_id = 0
    br._lower_pane_focused = False
    br._trend_period = "day"
    br._pending_restored_progress = None
    br._progress_key_text = ""
    br._progress_key_override = ""
    br._current_shuffle_seed = None
    br._reader_font_path = ""
    br._cached_devices = None
    br._refreshing_devices = False
    br._typing_adapter.is_slice_mode.return_value = False
    return br


# --- pending 清洗单点 ---


def test_clean_pending_slice_params_poison_and_legal():
    cleaned = clean_pending_slice_params(
        {
            "key_stroke_min": NAN,
            "speed_min": "false",
            "pass_count_min": 10**30,
            "on_fail_action": ["retype"],
            "advance_mode": {"a": 1},
            "full_shuffle": "false",
            "auto_decrease_enabled": "false",
            "unknown_key": HUGE,
        }
    )
    assert cleaned["key_stroke_min"] == 0.0
    assert cleaned["speed_min"] == 0
    assert cleaned["pass_count_min"] == 9999
    assert cleaned["on_fail_action"] == "retype"
    assert cleaned["advance_mode"] == "sequential"
    assert cleaned["full_shuffle"] is False
    assert cleaned["auto_decrease_enabled"] is False
    assert "unknown_key" not in cleaned
    legal = clean_pending_slice_params(
        {"advance_mode": "random", "full_shuffle": True, "speed_min": 100}
    )
    assert legal["advance_mode"] == "random"
    assert legal["full_shuffle"] is True
    assert legal["speed_min"] == 100
    assert clean_pending_slice_params(None)["pass_count_min"] == 1
    assert clean_pending_slice_params("abc")["on_fail_action"] == "retype"


# --- coordinator 请求身份 ---


@pytest.mark.parametrize(
    "args",
    [
        (None, "id", 1, 100),
        (["local"], "id", 1, 100),
        (HUGE, "id", 1, 100),
        ("local", {"a": 1}, 1, 100),
        ("local", HUGE, 1, 100),
        ("local", "id", NAN, 100),
        ("local", "id", INF, 100),
        ("local", "id", (x for x in [1]), 100),
        ("local", "id", True, 100),
        ("local", "id", "1", 100),
        ("local", "id", 1, None),
    ],
)
def test_begin_request_poison_no_generation_advance(args):
    coord, _ = _coord()
    good = coord.begin_request("local", "id1", 2, 500)
    coord.begin_request(*args)
    assert coord.active_request is good
    assert coord.request_state == "active"
    assert coord._request_generation == good.generation


def test_begin_request_legal_and_clamped():
    coord, _ = _coord()
    req = coord.begin_request("trainer", "t1", 10**30, 500)
    assert req.segment_index == MAX_QT_INT
    assert coord.is_current_request("trainer", "t1", MAX_QT_INT, 500)


@pytest.mark.parametrize(
    "args",
    [
        (None, ["x"], NAN, None),
        ("local", "id1", True, "500"),
        ("local", "id1", 2.0, 500.5),
        (["local"], "id1", 2, 500),
    ],
)
def test_is_current_request_fake_match_rejected(args):
    coord, _ = _coord()
    coord.begin_request("local", "id1", 2, 500)
    assert coord.is_current_request(*args) is False


def test_is_active_request_and_direct_construction_poison():
    coord, _ = _coord()
    req = coord.begin_request("local", "id1", 2, 500)
    assert coord.is_active_request(req)
    for bad in ("str", None, ["x"], 123):
        assert coord.is_active_request(bad) is False
    poisoned = TextSessionRequest(
        generation=NAN, source=["a"], identifier=None, segment_index="x"
    )
    assert poisoned.generation == 0
    assert poisoned.source == ""
    assert coord.is_active_request(poisoned) is False


# --- coordinator property setter / getter ---


def test_coordinator_setters_clean_and_getter_copy():
    coord, _ = _coord()
    coord.pending_slice_params = None
    assert coord.pending_slice_params["on_fail_action"] == "retype"
    coord.pending_slice_params = "abc"
    assert coord.pending_slice_params["pass_count_min"] == 1
    alias = coord.pending_slice_params
    alias["full_shuffle"] = True
    assert coord.pending_slice_params["full_shuffle"] is False
    coord.update_pending_slice_params({"full_shuffle": True})
    assert coord.pending_slice_params["full_shuffle"] is True
    coord.pending_wenlai_score_text = HUGE
    assert len(coord.pending_wenlai_score_text) == 4096
    coord.pending_wenlai_score_text = ["x"]
    assert len(coord.pending_wenlai_score_text) == 4096
    coord.source_slice_segment_size = "false"
    assert coord.source_slice_segment_size == 0
    coord.source_slice_group_size = NAN
    assert coord.source_slice_group_size == 0
    coord.source_slice_backend = ["trainer"]
    assert coord.source_slice_backend is None
    coord.source_slice_backend = "trainer"
    assert coord.source_slice_backend == "trainer"
    coord.source_slice_article_id = None
    assert coord.source_slice_article_id == ""
    coord.source_slice_title = HUGE
    assert len(coord.source_slice_title) == 512


# --- coordinator payload 回包 ---


@pytest.mark.parametrize("payload", [None, "str", ["x"], 123, (x for x in [])])
def test_segment_payload_non_dict_no_write(payload):
    coord, typing = _coord()
    bridge = MagicMock()
    coord.on_trainer_segment_loaded(payload, bridge)
    coord.on_local_article_segment_loaded(payload, bridge)
    typing.setTextTitle.assert_not_called()
    bridge.textLoaded.emit.assert_not_called()


def test_trainer_payload_poison_fields_and_alias():
    coord, typing = _coord()
    bridge = MagicMock()
    payload = {
        "title": HUGE,
        "content": "正文",
        "index": 10**30,
        "total": 10**30,
        "trainerId": ["t"],
        "groupSize": "false",
        "nested": {"x": 1},
    }
    coord.on_trainer_segment_loaded(payload, bridge)
    emitted = bridge.trainerSegmentLoaded.emit.call_args.args[0]
    assert emitted is not payload
    assert len(emitted["title"]) == 512
    assert emitted["index"] == MAX_QT_INT
    assert coord.source_slice_trainer_id == ""
    payload["nested"]["x"] = 99
    assert emitted.get("nested", {}).get("x") != 99


def test_segment_payload_content_container_rejected():
    coord, typing = _coord()
    bridge = MagicMock()
    coord.on_trainer_segment_loaded(
        {"title": HUGE, "content": ["abc"], "index": 1, "total": 2}, bridge
    )
    typing.setTextTitle.assert_not_called()
    bridge.textLoaded.emit.assert_not_called()


def test_standard_and_wenlai_loaded_poison():
    coord, typing = _coord()
    bridge = MagicMock()
    coord.on_standard_text_loaded("正文", None, ["label"], bridge)
    typing.setup_network_session.assert_not_called()
    emitted = bridge.textLoaded.emit.call_args.args
    assert emitted[1] == 0
    assert emitted[2] == ""
    coord.on_standard_text_loaded("正文", 10**30, HUGE, bridge)
    assert bridge.textLoaded.emit.call_args.args[1] == 0
    assert len(bridge.textLoaded.emit.call_args.args[2]) == 512
    coord.on_standard_text_loaded(["正文"], 5, "来源", bridge)
    # wenlai: title 容器不驻留、pending score 失败不丢
    coord.pending_wenlai_score_text = "成绩"
    coord._wenlai.current_text = SimpleNamespace(sender_content=["x"])
    coord.on_wenlai_text_loaded(["正文"], {"t": 1}, bridge)
    assert coord.pending_wenlai_score_text == "成绩"
    coord.on_wenlai_text_loaded("正文", HUGE, bridge)
    assert len(bridge.textLoaded.emit.call_args.args[2]) == 512
    assert coord.pending_wenlai_score_text == ""


def test_coordinator_bridge_none_no_write_before_crash():
    coord, typing = _coord()
    coord.begin_request("local", "id1")
    coord.clear_text_id(None)
    coord._text_adapter.clear_active.assert_not_called()
    coord.reset_session_for_standard_load(None)
    assert coord.request_state == "active"
    typing.reset_session_context.assert_not_called()


def test_load_next_slice_poison_pending_and_missing_keys():
    coord, typing = _coord()
    coord._pending_slice_params = {"advance_mode": ["random"]}
    bridge = MagicMock()
    coord.load_next_slice(bridge)
    assert coord.pending_slice_params["on_fail_action"] == "retype"
    coord._pending_slice_params = {}
    coord.load_next_slice(bridge)  # 缺键不再 KeyError


def test_load_random_slice_huge_total_no_materialize():
    coord, typing = _coord()
    typing.slice_total = 10**30
    typing.slice_index = 1
    coord._pending_slice_params = {"advance_mode": "random"}
    bridge = MagicMock()
    coord.load_random_slice(bridge)
    chosen = typing.set_slice_index.call_args.args[0]
    assert 1 <= chosen <= MAX_QT_INT
    typing.slice_total = "false"
    coord.load_random_slice(bridge)  # str 比较不裸崩


def test_load_next_slice_trainer_none_no_assert():
    coord, typing = _coord()
    coord._trainer = None
    coord.source_slice_backend = "trainer"
    coord.source_slice_trainer_id = "t1"
    coord.load_next_slice(MagicMock())
    coord.load_prev_slice(MagicMock())
    coord.handle_slice_retype(MagicMock())


# --- bridge 联邦载文 ---


def test_bridge_federated_entry_segment_poison_no_clear():
    br = _bridge()
    fails = []
    br.textLoadFailed.connect(fails.append)
    br.loadFederatedEntrySegment(None, ["e"], {"r": 1}, None, "x", NAN, True, HUGE)
    assert len(fails) == 1 and len(fails[0]) < 512
    br._typing_adapter.prepare_for_text_load.assert_not_called()
    br.loadFederatedEntrySegment("auth", "e", "r", 1, None, 100, 100, "t")
    assert len(fails) == 2
    br._text_adapter.attachTextSession.assert_not_called()


def test_bridge_federated_entry_segment_legal_title_truncated():
    br = _bridge(real_coord=True)
    res = MagicMock()
    res.index = 1
    res.total = 2
    res.content = "abc"
    br._text_adapter.buildProviderTextSession.return_value = (MagicMock(), res)
    br.loadFederatedEntrySegment("auth", "e", "r", 1, 10**30, 100, 100, HUGE)
    assert len(br._coordinator.source_slice_title) == 512
    kwargs = br._text_adapter.buildProviderTextSession.call_args.kwargs
    assert kwargs["slice_size"] == MAX_QT_INT


@pytest.mark.parametrize(
    "detail,opts",
    [
        (["x"], None),
        ({"content": ["abc"]}, None),
        ({"content": "abc"}, ["x"]),
        ({"content": "abc"}, {"slice_size": "false"}),
        ({"content": 123}, None),
        (None, None),
    ],
)
def test_bridge_federated_inline_poison(detail, opts):
    br = _bridge()
    br._registry_adapter.catalog.load_entry.return_value = detail
    fails = []
    br.textLoadFailed.connect(fails.append)
    br.loadFederatedInlineEntry("auth", "e", "r", HUGE, opts)
    assert len(fails) == 1
    br._typing_adapter.prepare_for_text_load.assert_not_called()


def test_federation_segment_adapter_poison():
    fed = MagicMock()
    fed.get_segment.return_value = {
        "content": "abc",
        "entry_id": ["e"],
        "revision_id": {"r": 1},
        "index": NAN,
        "content_hash": HUGE,
    }
    adapter = _FederationSegmentAdapter(fed, "auth")
    out = adapter.fetch_ott_segment("e", "r", 1, 100)
    assert out["entry_id"] == "e"
    assert out["revision_id"] == "r"
    assert out["index"] == 1
    assert out["content_hash"] == ""
    fed.get_segment.return_value = ["notdict"]
    assert adapter.fetch_ott_segment("e", "r", 1, 100) is None
    fed.reset_mock()
    assert adapter.fetch_ott_segment(None, ["r"], "x", NAN) is None
    fed.get_segment.assert_not_called()


# --- bridge criteria / 开关 / 设备 ---


def test_bridge_set_slice_criteria_cleaned():
    br = _bridge(real_coord=True)
    br.setSliceCriteria(
        NAN, "x", None, True, ["retype"], {"a": 1}, "false", "false", INF, 10**30, HUGE
    )
    params = br._coordinator.pending_slice_params
    assert params["on_fail_action"] == "retype"
    assert params["full_shuffle"] is False
    assert params["auto_decrease_enabled"] is False
    assert math.isfinite(params["key_stroke_min"])


def test_bridge_setup_slice_mode_poison_criteria():
    br = _bridge(real_coord=True)
    br._typing_adapter.setup_slice_mode.return_value = 2
    br.setupSliceMode(
        "abcdef",
        2,
        1,
        NAN,
        "x",
        None,
        True,
        ["retype"],
        "false",
        INF,
        10**30,
        HUGE,
        "",
        HUGE,
    )
    kwargs = br._typing_adapter.setup_slice_mode.call_args.kwargs
    assert kwargs["on_fail_action"] == "retype"
    assert kwargs["auto_decrease_enabled"] is False
    assert math.isfinite(kwargs["key_stroke_min"])
    assert len(br._coordinator.source_slice_title) == 512
    br2 = _bridge(real_coord=True)
    br2.setupSliceMode(
        "abcdef",
        10**30,
        1,
        NAN,
        "x",
        None,
        True,
        ["retype"],
        "false",
        INF,
        10**30,
        HUGE,
        ["x"],
        HUGE,
    )
    br2._typing_adapter.setup_slice_mode.assert_not_called()


@pytest.mark.parametrize(
    "method,signal",
    [
        ("setPenalizedSpeedEnabled", "penalizedSpeedChanged"),
        ("setChordModeEnabled", "chordModeChanged"),
        ("setScriptsEnabled", "scriptsEnabledChanged"),
    ],
)
def test_bridge_bool_setters_fake_bool(method, signal):
    br = _bridge()
    config = br._text_adapter.runtime_config
    config.typing.penalized_speed_enabled = False
    config.typing.chord_mode_enabled = False
    config.ott.scripts_enabled = False
    emitted = []
    getattr(br, signal).connect(lambda: emitted.append(1))
    getattr(br, method)("false")
    getattr(br, method)([1])
    assert len(emitted) == 2
    config.update_typing_config.assert_not_called()
    config.update_scripts_enabled.assert_not_called()


@pytest.mark.parametrize(
    "bad", [None, "abc", [None], [123], [["x"]], [HUGE], [True], ["/dev/a"] * 101]
)
def test_bridge_keyboard_devices_poison(bad):
    br = _bridge()
    fails = []
    br.keyboardDevicesChangeFailed.connect(fails.append)
    br.setKeyboardDevices(bad)
    assert len(fails) == 1
    br._key_listener.restart_with_selection.assert_not_called()


def test_bridge_trend_shuffle_clipboard_poison():
    br = _bridge()
    br._trend_period = "week"
    br.setTrendRange(["day"])
    assert br._trend_period == "day"
    br.setTrendRange(HUGE)
    assert br._trend_period == "day"
    assert br.shuffleText(None) == ""
    assert br.shuffleText(["a"]) == ""
    assert br.copyToClipboard(None) is False
    assert br.copyToClipboard(["a"]) is False


# --- bridge 进度恢复 / queue / weak / preview / override ---


def test_bridge_progress_restore_poison():
    br = _bridge()
    br._slice_progress_usecase.find.return_value = ({"text_title": HUGE}, "k1")
    assert br.applySliceProgressRestore("key", "false") == ""
    br._slice_progress_usecase.delete_by_hash_key.assert_not_called()
    br2 = _bridge()
    assert br2.prepareSliceProgressRestore(123, None) is None
    br2._slice_progress_usecase.find.assert_not_called()
    assert br2.getProgressKey(["x"], "id") == ""
    assert br2.getProgressKey("trainer", HUGE) == ""


def test_bridge_queue_text_session_poison():
    br = _bridge()
    fails = []
    br.textLoadFailed.connect(fails.append)
    br.queueTextSession(
        {
            "source": ["local"],
            "identifier": {"a": 1},
            "segmentIndex": "x",
            "segmentSize": 100,
        }
    )
    assert len(fails) == 1 and len(fails[0]) < 512
    br.queueTextSession({"source": HUGE, "identifier": "id", "segmentSize": 100})
    assert len(fails) == 2 and len(fails[1]) < 512


def test_bridge_weak_practice_poison_and_get_clean():
    br = _bridge()
    br.setWeakPracticeParams(
        "x", None, True, seed="false", weighted_repetitions="false"
    )
    br._text_adapter.runtime_config.update_weak_practice_config.assert_not_called()
    br.setWeakPracticeParams(10**30, 5, 20, seed=10**30, weighted_repetitions=True)
    kwargs = (
        br._text_adapter.runtime_config.update_weak_practice_config.call_args.kwargs
    )
    assert kwargs["char_count"] == 50
    assert kwargs["seed"] == 2**63 - 1
    wp = br._text_adapter.runtime_config.weak_practice
    wp.char_count = 10**30
    wp.repetitions_per_char = "x"
    wp.line_length = None
    wp.seed = "false"
    wp.weighted_repetitions = "false"
    assert br.getWeakPracticeParams() == {
        "charCount": 50,
        "repetitionsPerChar": 5,
        "lineLength": 20,
        "seed": -1,
        "weightedRepetitions": False,
    }


def test_bridge_preview_and_override_poison():
    br = _bridge()
    br._registry_adapter = None
    out = br.previewRepoManifest(HUGE)
    assert len(out["url"]) <= 4096 and out["error"]
    assert br.previewRepoManifest(["u"])["url"] == ""
    br2 = _bridge()
    rc = MagicMock()
    br2._registry_adapter._runtime_config = rc
    fails = []
    br2.sourceRefreshOverrideChangeFailed.connect(fails.append)
    br2.setSourceRefreshOverride(["a"], {"m": 1}, "false")
    br2.clearSourceRefreshOverride(["a"])
    br2.setSourceRefreshOverride(HUGE, "interval", 10**30)
    assert len(fails) == 3
    rc.set_source_refresh_override.assert_not_called()
    rc.clear_source_refresh_override.assert_not_called()
    br2.setSourceRefreshOverride("auth", "interval", 10**30)
    assert rc.set_source_refresh_override.call_args.args[2] == MAX_QT_INT


def test_bridge_alias_returns_and_history_and_devices():
    br = _bridge()
    br._registry_adapter.getRepos.return_value = [{"url": "u", "nested": {"x": 1}}]
    repos = br.getRepos()
    repos[0]["nested"]["x"] = 99
    assert br._registry_adapter.getRepos.return_value[0]["nested"]["x"] == 1
    br._registry_adapter.getRepos.return_value = {"not": "list"}
    assert br.getRepos() == []
    br._registry_adapter.getRegistryIndex.return_value = {"a": {"nested": [1]}}
    index = br.getRegistryIndex()
    index["a"]["nested"].append(99)
    assert br._registry_adapter.getRegistryIndex.return_value == {"a": {"nested": [1]}}
    br._slice_metrics_prefs_usecase.load_prefs.return_value = {"a": {"b": 1}}
    prefs = br.loadSliceMetricsPrefs()
    prefs["a"]["b"] = 99
    assert br._slice_metrics_prefs_usecase.load_prefs.return_value == {"a": {"b": 1}}
    br._registry_adapter.source_statuses = {"a": {"nested": 1}}
    statuses = br.getFederatedSourceStatuses()
    statuses["a"]["nested"] = 99
    assert br._registry_adapter.source_statuses == {"a": {"nested": 1}}
    # typingHistory
    br._typing_history_gateway.get_summary.return_value = {"average_speed": NAN}
    assert br.typingHistoryAverageSpeed == 0.0
    assert br.typingHistoryMaxSpeed == 0.0
    br._typing_history_gateway.get_summary.return_value = ["x"]
    assert br.typingHistoryAverageSpeed == 0.0
    assert br.typingHistoryTotalErrorChars == 0
    br._typing_history_gateway.get_records.return_value = [
        {"speed": NAN, "title": HUGE},
        "str",
    ]
    records = br.typingHistoryRecords
    assert len(records) == 1
    assert records[0]["speed"] == 0.0
    assert len(records[0]["title"]) == 512
    br.setTypingHistoryMaxRecords("false")
    br._text_adapter.runtime_config.update_typing_history_max_records.assert_not_called()
    br.setTypingHistoryMaxRecords(10**30)
    args = (
        br._text_adapter.runtime_config.update_typing_history_max_records.call_args.args
    )
    assert args[0] == 100000
    # input devices
    br._cached_devices = [
        {"path": "/dev/a", "name": HUGE, "type": "keyboard", "is_keyboard": "false"},
        "str",
        None,
        {"nope": 1},
    ]
    rows = br.listAvailableInputDevices()
    assert len(rows) == 1
    assert len(rows[0]["name"]) == 512
    assert rows[0]["is_keyboard"] is False
    rows[0]["path"] = "POISON"
    assert br._cached_devices[0]["path"] == "/dev/a"
    br._key_listener.has_selected_devices.return_value = "false"
    assert br.hasManualKeyboardDevices is False


# --- typing_adapter ---


def _typing():
    adapter = TypingAdapter.__new__(TypingAdapter)
    QObject.__init__(adapter)
    adapter._session_context = MagicMock()
    adapter._typing_service = MagicMock()
    adapter._score_gateway = MagicMock()
    adapter._slice_index = 1
    adapter._last_slice_stats = None
    return adapter


def test_typing_set_slice_index_poison_keeps_old():
    adapter = _typing()
    for bad in (NAN, INF, "2", True, ["x"], 2.5):
        adapter.set_slice_index(bad)
        assert adapter._slice_index == 1
    adapter._session_context.set_slice_index.assert_not_called()
    adapter.set_slice_index(10**30)
    assert adapter._slice_index == MAX_QT_INT


def test_typing_setup_sourced_slice_mode_poison_criteria():
    adapter = _typing()
    adapter.setup_sourced_slice_mode(
        1,
        NAN,
        slice_size=100,
        on_fail_action=["retype"],
        key_stroke_min=NAN,
        speed_min="x",
        accuracy_min=None,
        pass_count_min=True,
        auto_decrease_enabled="false",
    )
    adapter._session_context.setup_sourced_slice_mode.assert_not_called()
    adapter.setup_sourced_slice_mode(
        1,
        5,
        slice_size=100,
        on_fail_action="bogus",
        key_stroke_min=NAN,
        speed_min="x",
        accuracy_min=None,
        pass_count_min=True,
        auto_decrease_enabled="false",
    )
    kwargs = adapter._session_context.setup_sourced_slice_mode.call_args.kwargs
    assert kwargs["on_fail_action"] == "none"
    assert kwargs["auto_decrease_enabled"] is False
    assert math.isfinite(kwargs["key_stroke_min"])


def test_typing_network_session_and_collect_poison():
    adapter = _typing()
    adapter.setup_network_session(None, ["key"])
    adapter.setup_network_session(10**30, HUGE)
    adapter._session_context.setup_network_session.assert_not_called()
    adapter.setup_network_session(5, "local")
    adapter._session_context.setup_network_session.assert_called_once()
    for bad in ("str", ["x"], 123, NAN):
        adapter.collect_slice_result(bad)
    adapter._session_context.collect_slice_result.assert_not_called()
    stats = {"speed": NAN, "char_count": "x", "slowChars": [{"char": "的"}]}
    adapter.collect_slice_result(stats)
    dispatched = adapter._session_context.collect_slice_result.call_args.args[0]
    assert dispatched is not stats
    assert dispatched["speed"] == 0.0


def test_typing_content_size_handle_record_poison():
    adapter = _typing()
    adapter.set_current_slice_content(["abc"])
    adapter.set_session_slice_size("false")
    adapter.set_session_slice_size(NAN)
    # session 私有字段未被毒化直写
    assert adapter._session_context._slice_size != "false"
    adapter.handleLoadedText(["doc"], "正文")
    adapter.handleLoadedText(MagicMock(), ["正文"])
    for bad in ("x", None, True, NAN, 10**30, ["k"]):
        adapter.recordPunctKey(bad)
    adapter._typing_service.record_punct_key.assert_not_called()
    adapter._typing_service.state.is_started = True
    adapter.recordPunctKey(65)
    adapter._typing_service.record_punct_key.assert_called_once()


def test_typing_criteria_text_and_alias_getters():
    adapter = _typing()
    adapter._session_context.get_slice_metrics.return_value = {
        "key_stroke_min": NAN,
        "speed_min": "x",
        "accuracy_min": None,
        "pass_count_min": True,
        "on_fail_action": ["retype"],
    }
    adapter._session_context.is_slice_mode.return_value = True
    text = adapter.get_slice_criteria_text()
    assert isinstance(text, str) and "nan" not in text.lower()
    adapter._last_slice_stats = {"speed": 10.0, "slowChars": [{"char": "的"}]}
    stats = adapter.get_last_slice_stats()
    stats["slowChars"].append({"char": "毒"})
    assert len(adapter._last_slice_stats["slowChars"]) == 1
    adapter._typing_service.score_data = {"nested": {"x": 1}}
    data = adapter.score_data
    data["nested"]["x"] = 99
    assert adapter._typing_service.score_data["nested"]["x"] == 1
    adapter._score_gateway.get_score_text_options.return_value = [
        {"key": "a", "label": HUGE},
        "str",
        {"key": ["k"], "label": "L"},
    ]
    options = adapter.get_score_text_options()
    assert len(options) == 1
    assert len(options[0]["label"]) == 512


# --- 收尾小节 ---


def test_open_library_model_alias_and_ctor_store():
    store = MagicMock()
    store.load_expanded.return_value = {"g1": True}
    captured = {}
    store.save_expanded.side_effect = lambda d: captured.__setitem__("d", d) or True
    model = OpenLibraryListModel(state_store=store)
    entry = {
        "authority": "g1",
        "source_label": "S",
        "entry_id": "e1",
        "title": "T",
        "raw": {"nested": {"x": 1}},
        "tags": ["a"],
    }
    model.set_entries([entry])
    entry["raw"]["nested"]["POISON"] = 1
    role = [r for r, n in model.roleNames().items() if n == b"entry"][0]
    data = model.data(model.index(1), role)
    assert "POISON" not in str(data)
    data["raw"]["nested"]["POISON"] = 1
    data["tags"].append("POISON")
    assert "POISON" not in str(model.data(model.index(1), role))
    model.toggleGroup("g1")
    captured["d"]["POISON"] = True
    assert "POISON" not in model._explicit
    model.toggleGroup(["x"])  # unhashable 不崩
    bad_store = MagicMock()
    bad_store.load_expanded.side_effect = RuntimeError("boom")
    assert OpenLibraryListModel(state_store=bad_store).rowCount() == 0


def test_text_adapter_attach_and_source_options():
    adapter = TextAdapter.__new__(TextAdapter)
    QObject.__init__(adapter)
    adapter._text_session_usecase = None
    adapter._session_slice_size = 0
    for bad in (["u"], "str", {"a": 1}, 123, SimpleNamespace()):
        adapter.attachTextSession(bad, 100)
        assert adapter.text_session_usecase is None
    good = SimpleNamespace(
        get_segment=lambda i, s: SimpleNamespace(
            content="abc", index=True, total=10**30
        )
    )
    adapter.attachTextSession(good, 100)
    segment = adapter.get_text_session_segment(1)
    assert segment.content == "abc"
    assert segment.total == MAX_QT_INT
    adapter.attachTextSession(["evil"], 100)
    assert adapter.text_session_usecase is good
    adapter._runtime_config = MagicMock()
    adapter._runtime_config.text_source_config.sources = {
        "a": SimpleNamespace(key=HUGE, label=["l"], is_local="false"),
        "b": SimpleNamespace(key="b", label=HUGE, is_local="false"),
        "c": SimpleNamespace(key="c", label="C", is_local=True),
        "d": None,
    }
    options = adapter.get_source_options()
    keys = [o["key"] for o in options]
    assert "a" not in keys
    by_key = {o["key"]: o for o in options}
    assert len(by_key["b"]["label"]) == 512
    assert by_key["b"]["isLocal"] is False
    assert by_key["c"]["isLocal"] is True


def test_registry_source_statuses_alias():
    adapter = RegistryAdapter.__new__(RegistryAdapter)
    QObject.__init__(adapter)
    adapter._catalog = MagicMock()
    adapter._catalog.list_source_statuses.return_value = {
        "a": {"nested": {"x": 1}, "message": HUGE}
    }
    statuses = adapter.source_statuses
    statuses["a"]["nested"]["x"] = 99
    stored = adapter._catalog.list_source_statuses.return_value
    assert stored["a"]["nested"]["x"] == 1
    assert len(statuses["a"]["message"]) == 512


def test_local_article_flush_fake_bool():
    adapter = LocalArticleAdapter.__new__(LocalArticleAdapter)
    QObject.__init__(adapter)
    adapter._gateway = MagicMock()
    adapter._gateway.flush_pending.return_value = "false"
    assert adapter.flush_pending_progress() is False
    adapter._gateway.flush_pending.return_value = True
    assert adapter.flush_pending_progress() is True
    adapter._gateway.flush_pending.side_effect = RuntimeError("boom")
    assert adapter.flush_pending_progress() is False


def test_wenlai_current_text_alias_and_logged_in():
    adapter = WenlaiAdapter.__new__(WenlaiAdapter)
    QObject.__init__(adapter)
    from src.backend.models.dto.wenlai_dto import WenlaiText

    adapter._current_text = WenlaiText(content="正文", title=HUGE, category="cat")
    current = adapter.current_text
    assert len(current.title) == 512
    assert current.sender_content
    object.__setattr__(current, "title", "POISON")
    assert adapter.current_text.title != "POISON"
    adapter._current_text = {"content": "x"}
    assert adapter.current_text is None
    adapter._gateway = MagicMock()
    adapter._gateway.is_logged_in.return_value = "false"
    assert adapter.logged_in is False
    adapter._gateway.is_logged_in.return_value = True
    assert adapter.logged_in is True


def test_font_list_fonts_alias():
    adapter = FontAdapter.__new__(FontAdapter)
    QObject.__init__(adapter)
    from src.backend.presentation.adapters.font_adapter import FontEntry

    entry = FontEntry(
        name="F", file_path="/tmp/f.ttf", file_name="f.ttf", is_bundled=True
    )
    adapter._gateway = MagicMock()
    adapter._gateway.list_fonts.return_value = [
        entry,
        {"name": "dict"},
        FontEntry(
            name=HUGE, file_path="/tmp/g.ttf", file_name="g.ttf", is_bundled="false"
        ),
    ]
    fonts = adapter.list_fonts()
    # ADR-723: FontEntry 构造即清洗（name 截断、is_bundled 只认真 bool），
    # 毒化条目清洗后为合法条目保留；非 FontEntry 的 dict 仍丢弃。
    assert len(fonts) == 2
    assert fonts[0] == entry
    assert fonts[0] is not entry
    assert len(fonts[1].name) <= 512
    assert fonts[1].is_bundled is False
    adapter._gateway.list_fonts.return_value = "notlist"
    assert adapter.list_fonts() == []
