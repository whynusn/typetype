"""ADR-580：bridge.py 分段八本地 / 联邦载文 Slot 段
（行 2391–2600）剩余单点盲区目标测试。

范围：requestLocalTextContents / queueTextSession /
loadFederatedEntrySegment / loadFederatedInlineEntry。缺口来源：全量
coverage（ADR-579 轮，hidden_files/coverage_adr579_src.txt）：
bridge.py 74%（2423 句 / 513 缺失 / 59 未走完弧），本段缺失 2393、
2398–2412、2432–2511、2533、2536–2537、2543–2546、2548–2549、
2552–2553、2563、2591–2600。

夹具：Bridge.__new__ + QObject.__init__ 补 C++ 初始化（同
test_adr573/574/575/576/577/578/579_src_gaps.py）；adapters 一律
MagicMock，行为属性逐则显式赋值（MagicMock 默认返回值 truthy，不可
依赖；_typing_adapter.is_slice_mode 缺省 False）；信号用 connect 抓
取，只断言状态 / 信号 / 行为，不断言文案；queueTextSession 的
loadLocalArticleSegment / loadTrainerSegment 与
loadFederatedInlineEntry 的 setupSliceMode 用实例属性 MagicMock 替
换，只锁分发契约，不执行真实载文链路。
"""

import types
from unittest.mock import MagicMock

from PySide6.QtCore import QObject

from src.backend.models.dto.text_session import TextKind
from src.backend.presentation.bridge import (
    Bridge,
    _compute_progress_key,
    _FederationSegmentAdapter,
)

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


def _capture(bridge):
    loaded: list[tuple] = []
    failures: list[str] = []
    titles: list[int] = []
    slices: list[int] = []
    bridge.textLoaded.connect(lambda c, i, t: loaded.append((c, i, t)))
    bridge.textLoadFailed.connect(failures.append)
    bridge.windowTitleChanged.connect(lambda: titles.append(1))
    bridge.sliceModeChanged.connect(lambda: slices.append(1))
    return loaded, failures, titles, slices


def _queue_bridge():
    bridge = _build_bridge()
    bridge.loadLocalArticleSegment = MagicMock()
    bridge.loadTrainerSegment = MagicMock()
    return bridge


def _federated_bridge(**overrides):
    bridge = _build_bridge()
    federation = MagicMock()
    registry = MagicMock()
    registry._federation = federation
    registry.catalog = MagicMock()
    registry.catalog.load_entry.return_value = {
        "content": "全文",
        "title": "条目标题",
    }
    federation.get_entry.return_value = None
    bridge._registry_adapter = registry
    factory = MagicMock()
    provider = MagicMock()
    factory.create.return_value = provider
    bridge._ott_segment_provider_factory = factory
    bridge._text_adapter.buildProviderTextSession.return_value = (
        MagicMock(),
        types.SimpleNamespace(index=2, total=5, content="联邦正文"),
    )
    for key, value in overrides.items():
        setattr(bridge, key, value)
    return bridge, federation, registry, factory, provider


class TestRequestLocalTextContents:
    def test_dispatches_with_keys(self):
        bridge = _build_bridge()

        bridge.requestLocalTextContents(["a", "b"])

        bridge._text_adapter.requestLocalTextContents.assert_called_once_with(
            ["a", "b"]
        )

    def test_dispatches_empty_list(self):
        bridge = _build_bridge()

        bridge.requestLocalTextContents([])

        bridge._text_adapter.requestLocalTextContents.assert_called_once_with([])


class TestQueueTextSession:
    def test_non_dict_returns_silently(self):
        bridge = _queue_bridge()
        loaded, failures, _, _ = _capture(bridge)

        bridge.queueTextSession("not-a-dict")

        assert failures == []
        assert loaded == []
        bridge.loadLocalArticleSegment.assert_not_called()
        bridge.loadTrainerSegment.assert_not_called()

    def test_none_returns_silently(self):
        bridge = _queue_bridge()
        _, failures, _, _ = _capture(bridge)

        bridge.queueTextSession(None)

        assert failures == []
        bridge.loadLocalArticleSegment.assert_not_called()
        bridge.loadTrainerSegment.assert_not_called()

    def test_missing_identifier_fails_without_dispatch(self):
        bridge = _queue_bridge()
        _, failures, _, _ = _capture(bridge)

        bridge.queueTextSession({"source": "local", "segmentSize": 100})

        assert len(failures) == 1
        bridge.loadLocalArticleSegment.assert_not_called()
        bridge.loadTrainerSegment.assert_not_called()

    def test_empty_identifier_fails_without_dispatch(self):
        bridge = _queue_bridge()
        _, failures, _, _ = _capture(bridge)

        bridge.queueTextSession(
            {"source": "local", "identifier": "", "segmentSize": 100}
        )

        assert len(failures) == 1
        bridge.loadLocalArticleSegment.assert_not_called()
        bridge.loadTrainerSegment.assert_not_called()

    def test_zero_segment_size_fails_without_dispatch(self):
        bridge = _queue_bridge()
        _, failures, _, _ = _capture(bridge)

        bridge.queueTextSession(
            {"source": "local", "identifier": "a1", "segmentSize": 0}
        )

        assert len(failures) == 1
        bridge.loadLocalArticleSegment.assert_not_called()
        bridge.loadTrainerSegment.assert_not_called()

    def test_negative_segment_size_fails_without_dispatch(self):
        bridge = _queue_bridge()
        _, failures, _, _ = _capture(bridge)

        bridge.queueTextSession(
            {"source": "trainer", "identifier": "t1", "segmentSize": -5}
        )

        assert len(failures) == 1
        bridge.loadLocalArticleSegment.assert_not_called()
        bridge.loadTrainerSegment.assert_not_called()

    def test_missing_segment_size_fails_without_dispatch(self):
        bridge = _queue_bridge()
        _, failures, _, _ = _capture(bridge)

        bridge.queueTextSession({"source": "local", "identifier": "a1"})

        assert len(failures) == 1
        bridge.loadLocalArticleSegment.assert_not_called()
        bridge.loadTrainerSegment.assert_not_called()

    def test_local_dispatch_defaults_segment_index_one(self):
        bridge = _queue_bridge()

        bridge.queueTextSession(
            {"source": "local", "identifier": "a1", "segmentSize": 100}
        )

        bridge.loadLocalArticleSegment.assert_called_once_with("a1", 1, 100)
        bridge.loadTrainerSegment.assert_not_called()

    def test_local_dispatch_custom_index_and_size(self):
        bridge = _queue_bridge()

        bridge.queueTextSession(
            {
                "source": "local",
                "identifier": "a1",
                "segmentIndex": 3,
                "segmentSize": 250,
            }
        )

        bridge.loadLocalArticleSegment.assert_called_once_with("a1", 3, 250)

    def test_zero_segment_index_coerced_to_one(self):
        bridge = _queue_bridge()

        bridge.queueTextSession(
            {
                "source": "local",
                "identifier": "a1",
                "segmentIndex": 0,
                "segmentSize": 100,
            }
        )

        bridge.loadLocalArticleSegment.assert_called_once_with("a1", 1, 100)

    def test_trainer_dispatch(self):
        bridge = _queue_bridge()

        bridge.queueTextSession(
            {
                "source": "trainer",
                "identifier": "t1",
                "segmentIndex": 2,
                "segmentSize": 200,
            }
        )

        bridge.loadTrainerSegment.assert_called_once_with("t1", 2, 200)
        bridge.loadLocalArticleSegment.assert_not_called()

    def test_unknown_source_fails_without_dispatch(self):
        bridge = _queue_bridge()
        _, failures, _, _ = _capture(bridge)

        bridge.queueTextSession(
            {"source": "wenlai", "identifier": "w1", "segmentSize": 100}
        )

        assert len(failures) == 1
        bridge.loadLocalArticleSegment.assert_not_called()
        bridge.loadTrainerSegment.assert_not_called()

    def test_string_segment_size_coerced(self):
        bridge = _queue_bridge()

        bridge.queueTextSession(
            {"source": "local", "identifier": "a1", "segmentSize": "100"}
        )

        bridge.loadLocalArticleSegment.assert_called_once_with("a1", 1, 100)


class TestLoadFederatedEntrySegment:
    def test_success_full_path(self):
        bridge, federation, _registry, factory, provider = _federated_bridge()
        loaded, failures, titles, slices = _capture(bridge)

        bridge.loadFederatedEntrySegment("auth", "e1", "r1", 2, 500, 10000, 0, "标题")

        assert failures == []
        assert loaded == [("联邦正文", -1, "标题 2/5")]
        assert titles == [1]
        assert slices == [1]
        factory.create.assert_called_once()
        adapter_arg, entry_arg, rev_arg, total_arg, size_arg = (
            factory.create.call_args.args
        )
        assert isinstance(adapter_arg, _FederationSegmentAdapter)
        assert adapter_arg.authority == "auth"
        assert adapter_arg._federation is federation
        assert (entry_arg, rev_arg, total_arg, size_arg) == ("e1", "r1", 10000, 500)
        usecase, _result = bridge._text_adapter.buildProviderTextSession.return_value
        bridge._text_adapter.buildProviderTextSession.assert_called_once_with(
            provider=provider,
            kind=TextKind.OTT,
            identifier="e1@r1",
            title="标题",
            version="r1",
            slice_size=500,
            start_slice=2,
            source_key="ott",
        )
        bridge._text_adapter.attachTextSession.assert_called_once_with(usecase, 500)
        bridge._typing_adapter.setTextTitle.assert_called_once_with("标题 2/5")
        bridge._coordinator._cache_current_content.assert_called_once_with("联邦正文")
        assert bridge._coordinator.source_slice_backend == "ott"
        assert bridge._coordinator.source_slice_segment_size == 500
        assert bridge._coordinator._source_slice_title == "标题"
        assert bridge._progress_key_override == _compute_progress_key(
            "ott", "auth:e1@r1"
        )
        bridge._typing_adapter.setup_sourced_slice_mode.assert_called_once_with(
            2,
            5,
            slice_size=500,
            on_fail_action="retry",
            key_stroke_min=100.0,
            speed_min=60,
            accuracy_min=95,
            pass_count_min=2,
            reset_counts=True,
            auto_decrease_enabled=True,
            key_stroke_decrease=5.0,
            speed_decrease=3,
            accuracy_decrease=2,
        )
        bridge._typing_adapter.prepare_for_text_load.assert_called_once_with()
        bridge._coordinator._visited_slices.clear.assert_called_once_with()

    def test_source_segment_size_zero_falls_back_to_segment_size(self):
        bridge, _federation, _registry, factory, _provider = _federated_bridge()

        bridge.loadFederatedEntrySegment("auth", "e1", "r1", 1, 500, 10000, 0, "标题")

        assert factory.create.call_args.args[4] == 500

    def test_both_sizes_zero_falls_back_to_1000(self):
        bridge, _federation, _registry, factory, _provider = _federated_bridge()

        bridge.loadFederatedEntrySegment("auth", "e1", "r1", 1, 0, 10000, 0, "标题")

        assert factory.create.call_args.args[4] == 1000

    def test_explicit_source_segment_size_wins(self):
        bridge, _federation, _registry, factory, _provider = _federated_bridge()

        bridge.loadFederatedEntrySegment("auth", "e1", "r1", 1, 500, 10000, 800, "标题")

        assert factory.create.call_args.args[4] == 800

    def test_single_slice_title_has_no_index_suffix(self):
        bridge, _federation, _registry, _factory, _provider = _federated_bridge()
        bridge._text_adapter.buildProviderTextSession.return_value = (
            MagicMock(),
            types.SimpleNamespace(index=1, total=1, content="联邦正文"),
        )
        loaded, failures, _, _ = _capture(bridge)

        bridge.loadFederatedEntrySegment("auth", "e1", "r1", 1, 500, 10000, 0, "标题")

        assert failures == []
        assert loaded == [("联邦正文", -1, "标题")]
        bridge._typing_adapter.setTextTitle.assert_called_once_with("标题")

    def test_empty_title_multi_slice_label_is_index_only(self):
        bridge, _federation, _registry, _factory, _provider = _federated_bridge()
        loaded, failures, _, _ = _capture(bridge)

        bridge.loadFederatedEntrySegment("auth", "e1", "r1", 1, 500, 10000, 0, "")

        assert failures == []
        assert loaded == [("联邦正文", -1, "2/5")]
        bridge._typing_adapter.setTextTitle.assert_called_once_with("2/5")

    def test_empty_title_single_slice_label_is_empty(self):
        bridge, _federation, _registry, _factory, _provider = _federated_bridge()
        bridge._text_adapter.buildProviderTextSession.return_value = (
            MagicMock(),
            types.SimpleNamespace(index=1, total=1, content="联邦正文"),
        )
        loaded, failures, _, _ = _capture(bridge)

        bridge.loadFederatedEntrySegment("auth", "e1", "r1", 1, 500, 10000, 0, "")

        assert failures == []
        assert loaded == [("联邦正文", -1, "")]
        bridge._typing_adapter.setTextTitle.assert_called_once_with("")

    def test_no_registry_adapter_returns_silently(self):
        # ADR-636：无适配器回失败信号（不再静默），其余状态不动。
        bridge = _build_bridge()
        loaded, failures, titles, slices = _capture(bridge)

        bridge.loadFederatedEntrySegment("auth", "e1", "r1", 1, 500, 10000, 0, "标题")

        assert len(failures) == 1 and failures[0] != ""
        assert loaded == []
        assert titles == []
        assert slices == []

    def test_no_text_adapter_returns_silently(self):
        # ADR-636：同上，文本适配器缺失也回失败信号。
        bridge, _federation, _registry, factory, _provider = _federated_bridge()
        bridge._text_adapter = None
        loaded, failures, _, _ = _capture(bridge)

        bridge.loadFederatedEntrySegment("auth", "e1", "r1", 1, 500, 10000, 0, "标题")

        assert len(failures) == 1 and failures[0] != ""
        assert loaded == []
        factory.create.assert_not_called()

    def test_no_federation_fails(self):
        bridge, _federation, registry, factory, _provider = _federated_bridge()
        registry._federation = None
        loaded, failures, _, _ = _capture(bridge)

        bridge.loadFederatedEntrySegment("auth", "e1", "r1", 1, 500, 10000, 0, "标题")

        assert len(failures) == 1
        assert loaded == []
        factory.create.assert_not_called()

    def test_build_returns_none_fails_without_attach(self):
        bridge, _federation, _registry, factory, _provider = _federated_bridge()
        bridge._text_adapter.buildProviderTextSession.return_value = None
        loaded, failures, _, slices = _capture(bridge)

        bridge.loadFederatedEntrySegment("auth", "e1", "r1", 1, 500, 10000, 0, "标题")

        assert len(failures) == 1
        assert loaded == []
        assert slices == []
        factory.create.assert_called_once()
        bridge._text_adapter.attachTextSession.assert_not_called()

    def test_slice_mode_exits_before_load(self):
        bridge, _federation, _registry, _factory, _provider = _federated_bridge()
        bridge._typing_adapter.is_slice_mode.return_value = True
        loaded, failures, _, _ = _capture(bridge)

        bridge.loadFederatedEntrySegment("auth", "e1", "r1", 1, 500, 10000, 0, "标题")

        assert failures == []
        assert loaded == [("联邦正文", -1, "标题 2/5")]
        bridge._coordinator.exit_slice_mode.assert_called_once_with(bridge)


class TestLoadFederatedInlineEntry:
    def _inline_bridge(self, **overrides):
        bridge, federation, registry, _factory, _provider = _federated_bridge()
        bridge.setupSliceMode = MagicMock()
        for key, value in overrides.items():
            setattr(bridge, key, value)
        return bridge, federation, registry

    def test_no_registry_adapter_returns_silently(self):
        bridge = _build_bridge()
        loaded, failures, _, _ = _capture(bridge)

        bridge.loadFederatedInlineEntry("auth", "e1", "r1", "标题")

        # ADR-636：无适配器回失败信号（不再静默）
        assert len(failures) == 1 and failures[0] != ""
        assert loaded == []

    def test_no_federation_fails(self):
        bridge, _federation, registry = self._inline_bridge()
        registry._federation = None
        loaded, failures, _, _ = _capture(bridge)

        bridge.loadFederatedInlineEntry("auth", "e1", "r1", "标题")

        assert len(failures) == 1
        assert loaded == []

    def test_catalog_branch_full_text(self):
        bridge, _federation, registry = self._inline_bridge()
        loaded, failures, titles, _ = _capture(bridge)

        bridge.loadFederatedInlineEntry("auth", "e1", "r1", "")

        assert failures == []
        assert loaded == [("全文", -1, "条目标题")]
        assert titles == [1]
        registry.catalog.load_entry.assert_called_once_with("auth", "e1")
        _federation.get_entry.assert_not_called()
        bridge._typing_adapter.setup_custom_session.assert_called_once_with("federated")
        bridge._typing_adapter.setTextTitle.assert_called_once_with("条目标题")
        bridge.setupSliceMode.assert_not_called()

    def test_given_title_overrides_detail_title(self):
        bridge, _federation, _registry = self._inline_bridge()
        loaded, failures, _, _ = _capture(bridge)

        bridge.loadFederatedInlineEntry("auth", "e1", "r1", "指定标题")

        assert failures == []
        assert loaded == [("全文", -1, "指定标题")]

    def test_no_title_anywhere_falls_back_to_default_label(self):
        bridge, _federation, registry = self._inline_bridge()
        registry.catalog.load_entry.return_value = {"content": "全文", "title": ""}
        loaded, failures, _, _ = _capture(bridge)

        bridge.loadFederatedInlineEntry("auth", "e1", "r1", "")

        assert failures == []
        assert loaded == [("全文", -1, "联邦文本")]

    def test_federation_branch_when_catalog_is_none(self):
        bridge, federation, registry = self._inline_bridge()
        registry.catalog = None
        federation.get_entry.return_value = {"content": "联邦全文", "title": "联邦标题"}
        loaded, failures, _, _ = _capture(bridge)

        bridge.loadFederatedInlineEntry("auth", "e1", "r1", "")

        assert failures == []
        assert loaded == [("联邦全文", -1, "联邦标题")]
        federation.get_entry.assert_called_once_with("auth", "e1")

    def test_catalog_load_entry_raises_fails(self):
        bridge, _federation, registry = self._inline_bridge()
        registry.catalog.load_entry.side_effect = RuntimeError("boom")
        loaded, failures, _, _ = _capture(bridge)

        bridge.loadFederatedInlineEntry("auth", "e1", "r1", "标题")

        assert len(failures) == 1
        assert loaded == []

    def test_federation_get_entry_raises_fails(self):
        bridge, federation, registry = self._inline_bridge()
        registry.catalog = None
        federation.get_entry.side_effect = RuntimeError("boom")
        loaded, failures, _, _ = _capture(bridge)

        bridge.loadFederatedInlineEntry("auth", "e1", "r1", "标题")

        assert len(failures) == 1
        assert loaded == []

    def test_detail_none_fails(self):
        bridge, _federation, registry = self._inline_bridge()
        registry.catalog.load_entry.return_value = None
        loaded, failures, _, _ = _capture(bridge)

        bridge.loadFederatedInlineEntry("auth", "e1", "r1", "标题")

        assert len(failures) == 1
        assert loaded == []

    def test_empty_content_fails(self):
        bridge, _federation, registry = self._inline_bridge()
        registry.catalog.load_entry.return_value = {"content": "", "title": "标题"}
        loaded, failures, _, _ = _capture(bridge)

        bridge.loadFederatedInlineEntry("auth", "e1", "r1", "标题")

        assert len(failures) == 1
        assert loaded == []

    def test_missing_content_key_fails(self):
        bridge, _federation, registry = self._inline_bridge()
        registry.catalog.load_entry.return_value = {"title": "标题"}
        loaded, failures, _, _ = _capture(bridge)

        bridge.loadFederatedInlineEntry("auth", "e1", "r1", "标题")

        assert len(failures) == 1
        assert loaded == []

    def test_slice_path_calls_setup_slice_mode_with_pending_params(self):
        bridge, _federation, _registry = self._inline_bridge()
        loaded, failures, _, _ = _capture(bridge)

        bridge.loadFederatedInlineEntry("auth", "e1", "r1", "标题", {"slice_size": 500})

        assert failures == []
        assert loaded == []
        bridge.setupSliceMode.assert_called_once_with(
            "全文",
            500,
            1,
            100.0,
            60,
            95,
            2,
            "retry",
            True,
            5.0,
            3,
            2,
            "",
            "标题",
        )
        bridge._typing_adapter.setup_custom_session.assert_not_called()
        assert bridge._progress_key_override == _compute_progress_key(
            "ott", "auth:e1@r1"
        )

    def test_slice_path_custom_start_slice(self):
        bridge, _federation, _registry = self._inline_bridge()

        bridge.loadFederatedInlineEntry(
            "auth", "e1", "r1", "标题", {"slice_size": 500, "start_slice": 3}
        )

        assert bridge.setupSliceMode.call_args.args[2] == 3

    def test_slice_path_zero_start_slice_clamped_to_one(self):
        bridge, _federation, _registry = self._inline_bridge()

        bridge.loadFederatedInlineEntry(
            "auth", "e1", "r1", "标题", {"slice_size": 500, "start_slice": 0}
        )

        assert bridge.setupSliceMode.call_args.args[2] == 1

    def test_slice_path_restored_progress_passthrough(self):
        bridge, _federation, _registry = self._inline_bridge()

        bridge.loadFederatedInlineEntry(
            "auth",
            "e1",
            "r1",
            "标题",
            {"slice_size": 500, "restored_progress": "rp1"},
        )

        assert bridge.setupSliceMode.call_args.args[12] == "rp1"

    def test_slice_path_pending_defaults_when_params_missing(self):
        bridge, _federation, _registry = self._inline_bridge()
        bridge._coordinator.pending_slice_params = {}

        bridge.loadFederatedInlineEntry("auth", "e1", "r1", "标题", {"slice_size": 500})

        bridge.setupSliceMode.assert_called_once_with(
            "全文",
            500,
            1,
            0.0,
            0,
            0,
            1,
            "none",
            False,
            0.0,
            0,
            0,
            "",
            "标题",
        )

    def test_slice_path_exits_slice_mode_first(self):
        bridge, _federation, _registry = self._inline_bridge()
        bridge._typing_adapter.is_slice_mode.return_value = True

        bridge.loadFederatedInlineEntry("auth", "e1", "r1", "标题", {"slice_size": 500})

        bridge._coordinator.exit_slice_mode.assert_called_once_with(bridge)
        bridge.setupSliceMode.assert_called_once()

    def test_full_text_path_exits_slice_mode_first(self):
        bridge, _federation, _registry = self._inline_bridge()
        bridge._typing_adapter.is_slice_mode.return_value = True
        loaded, failures, _, _ = _capture(bridge)

        bridge.loadFederatedInlineEntry("auth", "e1", "r1", "标题")

        assert failures == []
        assert loaded == [("全文", -1, "标题")]
        bridge._coordinator.exit_slice_mode.assert_called_once_with(bridge)

    def test_empty_slice_options_takes_full_text_path(self):
        bridge, _federation, _registry = self._inline_bridge()
        loaded, failures, _, _ = _capture(bridge)

        bridge.loadFederatedInlineEntry("auth", "e1", "r1", "标题", {})

        assert failures == []
        assert loaded == [("全文", -1, "标题")]
        bridge.setupSliceMode.assert_not_called()

    def test_zero_slice_size_takes_full_text_path(self):
        bridge, _federation, _registry = self._inline_bridge()
        loaded, failures, _, _ = _capture(bridge)

        bridge.loadFederatedInlineEntry("auth", "e1", "r1", "标题", {"slice_size": 0})

        assert failures == []
        assert loaded == [("全文", -1, "标题")]
        bridge.setupSliceMode.assert_not_called()
