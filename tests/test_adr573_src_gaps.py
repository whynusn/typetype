"""ADR-573：bridge.py 分段一（行 52–507）剩余单点盲区目标测试。

范围：_FederationSegmentAdapter + _on_char_num_changed +
_on_history_record + _on_typing_ended + _build_current_score_plain_text +
_current_score_segment_prefix + _safe_record_char_count。

夹具：Bridge.__new__ + QObject.__init__ 补 C++ 初始化（同
test_bridge_registry_signals.py；只 __new__ 不初始化时信号连接报
"Signal source has been deleted"）；adapters 一律 MagicMock，行为属性
逐则显式赋值（MagicMock 默认返回值 truthy，不可依赖）。
"""

from types import SimpleNamespace
from unittest.mock import MagicMock

from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge, _FederationSegmentAdapter


def _build_bridge(**attrs):
    bridge = Bridge.__new__(Bridge)
    QObject.__init__(bridge)
    bridge._typing_adapter = MagicMock()
    bridge._typing_adapter.is_slice_mode.return_value = False
    bridge._typing_adapter.slice_index = 0
    bridge._typing_adapter.slice_total = 0
    bridge._typing_adapter.get_score_plain_text.return_value = ""
    bridge._text_adapter = MagicMock()
    bridge._text_adapter.segment_no = ""
    bridge._wenlai_adapter = None
    bridge._typing_totals_gateway = None
    bridge._typing_history_gateway = None
    bridge._pending_history_segment_label = ""
    bridge._pending_history_score_text = ""
    bridge._text_id = 0
    for key, value in attrs.items():
        setattr(bridge, key, value)
    return bridge


def _wenlai_adapter(active, mark="", sort_num=0, progress_text=""):
    adapter = MagicMock()
    adapter.is_active = active
    adapter.current_text = SimpleNamespace(
        mark=mark, sort_num=sort_num, progress_text=progress_text
    )
    return adapter


class TestFederationSegmentAdapter:
    def test_init_stores_federation_and_authority(self):
        fed = object()
        adapter = _FederationSegmentAdapter(fed, "hub-a")
        assert adapter._federation is fed
        assert adapter.authority == "hub-a"

    def test_fetch_returns_none_when_data_none_and_default_size(self):
        fed = MagicMock()
        fed.get_segment.return_value = None
        adapter = _FederationSegmentAdapter(fed, "hub-a")

        assert adapter.fetch_ott_segment("e1", "r1", 2) is None
        fed.get_segment.assert_called_once_with("hub-a", "e1", "r1", 2, 1000)

    def test_fetch_returns_none_when_content_not_str(self):
        fed = MagicMock()
        fed.get_segment.return_value = {"content": 123}
        adapter = _FederationSegmentAdapter(fed, "hub-a")

        # 段号 1 起（OttSegmentProvider first = start // size + 1）；
        # 用合法段号 1，确保 None 来自 content 非 str 而非段号被拒。
        assert adapter.fetch_ott_segment("e1", "r1", 1) is None

    def test_fetch_normalizes_full_data(self):
        fed = MagicMock()
        fed.get_segment.return_value = {
            "entry_id": "e9",
            "revision_id": "r9",
            "index": 3,
            "start_char": 10,
            "end_char": 20,
            "char_count": 10,
            "content_hash": "abc",
            "content": "0123456789",
        }
        adapter = _FederationSegmentAdapter(fed, "hub-a")

        assert adapter.fetch_ott_segment("e1", "r1", 3) == {
            "entry_id": "e9",
            "revision_id": "r9",
            "index": 3,
            "start_char": 10,
            "end_char": 20,
            "char_count": 10,
            "content_hash": "abc",
            "content": "0123456789",
        }

    def test_fetch_uses_defaults_for_missing_keys(self):
        fed = MagicMock()
        fed.get_segment.return_value = {"content": "abcd"}
        adapter = _FederationSegmentAdapter(fed, "hub-a")

        assert adapter.fetch_ott_segment("e1", "r1", 7) == {
            "entry_id": "e1",
            "revision_id": "r1",
            "index": 7,
            "start_char": 0,
            "end_char": 4,
            "char_count": 4,
            "content_hash": "",
            "content": "abcd",
        }

    def test_fetch_passes_explicit_size(self):
        fed = MagicMock()
        fed.get_segment.return_value = None
        adapter = _FederationSegmentAdapter(fed, "hub-a")

        # ADR-722：段号只认正整数（生产链 1 起），0 拒绝不派发。
        adapter.fetch_ott_segment("e1", "r1", 1, 500)
        fed.get_segment.assert_called_once_with("hub-a", "e1", "r1", 1, 500)

    def test_fetch_empty_content_still_normalizes(self):
        fed = MagicMock()
        fed.get_segment.return_value = {"content": ""}
        adapter = _FederationSegmentAdapter(fed, "hub-a")

        assert adapter.fetch_ott_segment("e1", "r1", 1) == {
            "entry_id": "e1",
            "revision_id": "r1",
            "index": 1,
            "start_char": 0,
            "end_char": 0,
            "char_count": 0,
            "content_hash": "",
            "content": "",
        }


class TestOnCharNumChanged:
    def test_emits_both_signals(self):
        bridge = _build_bridge()
        char_nums: list[None] = []
        titles: list[None] = []
        bridge.charNumChanged.connect(lambda: char_nums.append(None))
        bridge.windowTitleChanged.connect(lambda: titles.append(None))

        bridge._on_char_num_changed()

        assert len(char_nums) == 1
        assert len(titles) == 1


class TestOnHistoryRecord:
    def test_plain_record_passes_through_without_pending_or_gateways(self):
        bridge = _build_bridge()
        received: list[dict] = []
        bridge.historyRecordUpdated.connect(received.append)

        bridge._on_history_record({"charNum": 5})

        assert received == [{"charNum": 5}]
        assert bridge._pending_history_segment_label == ""
        assert bridge._pending_history_score_text == ""

    def test_pending_label_only_sets_segment_no(self):
        bridge = _build_bridge(_pending_history_segment_label="2/5")
        received: list[dict] = []
        bridge.historyRecordUpdated.connect(received.append)

        bridge._on_history_record({"charNum": 5})

        assert received == [{"charNum": 5, "segmentNo": "2/5"}]
        assert bridge._pending_history_segment_label == ""
        assert bridge._pending_history_score_text == ""

    def test_pending_score_only_sets_score_text(self):
        bridge = _build_bridge(_pending_history_score_text="第2/5段 60字/分")
        received: list[dict] = []
        bridge.historyRecordUpdated.connect(received.append)

        bridge._on_history_record({"charNum": 5})

        assert received == [{"charNum": 5, "scoreText": "第2/5段 60字/分"}]
        assert bridge._pending_history_segment_label == ""
        assert bridge._pending_history_score_text == ""

    def test_both_pending_set_and_cleared(self):
        bridge = _build_bridge(
            _pending_history_segment_label="2/5",
            _pending_history_score_text="第2/5段 60字/分",
        )
        received: list[dict] = []
        bridge.historyRecordUpdated.connect(received.append)

        bridge._on_history_record({"charNum": 5})

        assert received == [
            {"charNum": 5, "segmentNo": "2/5", "scoreText": "第2/5段 60字/分"}
        ]
        assert bridge._pending_history_segment_label == ""
        assert bridge._pending_history_score_text == ""

    def test_totals_gateway_records_session_and_emits(self):
        gateway = MagicMock()
        bridge = _build_bridge(_typing_totals_gateway=gateway)
        totals: list[None] = []
        bridge.typingTotalsChanged.connect(lambda: totals.append(None))

        bridge._on_history_record({"charNum": 12})

        gateway.record_session.assert_called_once_with(12)
        assert len(totals) == 1

    def test_totals_gateway_records_zero_for_bad_char_num(self):
        gateway = MagicMock()
        bridge = _build_bridge(_typing_totals_gateway=gateway)

        bridge._on_history_record({"charNum": "bad"})

        gateway.record_session.assert_called_once_with(0)

    def test_history_gateway_appends_and_emits_both_signals(self):
        gateway = MagicMock()
        bridge = _build_bridge(_typing_history_gateway=gateway)
        histories: list[None] = []
        summaries: list[None] = []
        bridge.typingHistoryChanged.connect(lambda: histories.append(None))
        bridge.typingHistorySummaryChanged.connect(lambda: summaries.append(None))

        bridge._on_history_record({"charNum": 5})

        gateway.append_record.assert_called_once_with({"charNum": 5})
        assert len(histories) == 1
        assert len(summaries) == 1

    def test_original_record_not_mutated_by_pending_fill(self):
        bridge = _build_bridge(
            _pending_history_segment_label="2/5",
            _pending_history_score_text="第2/5段 60字/分",
        )
        received: list[dict] = []
        bridge.historyRecordUpdated.connect(received.append)
        original = {"charNum": 5}

        bridge._on_history_record(original)

        assert original == {"charNum": 5}
        assert received == [
            {"charNum": 5, "segmentNo": "2/5", "scoreText": "第2/5段 60字/分"}
        ]


class TestOnTypingEnded:
    def test_slice_mode_uses_index_total(self):
        bridge = _build_bridge()
        bridge._typing_adapter.is_slice_mode.return_value = True
        bridge._typing_adapter.slice_index = 2
        bridge._typing_adapter.slice_total = 5
        bridge._typing_adapter.get_score_plain_text.return_value = "60字/分"
        ended: list[None] = []
        bridge.typingEnded.connect(lambda: ended.append(None))

        bridge._on_typing_ended()

        assert bridge._pending_history_segment_label == "2/5"
        assert bridge._pending_history_score_text == "第2/5段 60字/分"
        assert len(ended) == 1

    def test_wenlai_active_uses_wenlai_segment_label(self):
        bridge = _build_bridge(_wenlai_adapter=_wenlai_adapter(True, progress_text="3"))
        bridge._typing_adapter.get_score_plain_text.return_value = "60字/分"

        bridge._on_typing_ended()

        assert bridge._pending_history_segment_label == "3"
        assert bridge._pending_history_score_text == "段3 60字/分"

    def test_clipboard_segment_no_takes_priority(self):
        bridge = _build_bridge(_text_id=9)
        bridge._text_adapter.segment_no = "7"

        bridge._on_typing_ended()

        assert bridge._pending_history_segment_label == "7"

    def test_text_id_fallback_when_no_segment_no(self):
        bridge = _build_bridge(_text_id=9)
        bridge._text_adapter.segment_no = ""

        bridge._on_typing_ended()

        assert bridge._pending_history_segment_label == "9"

    def test_one_fallback_when_no_segment_no_nor_text_id(self):
        bridge = _build_bridge(_text_id=0)
        bridge._text_adapter.segment_no = ""

        bridge._on_typing_ended()

        assert bridge._pending_history_segment_label == "1"

    def test_typing_ended_emitted_and_score_prefixed(self):
        bridge = _build_bridge(_text_id=4)
        bridge._text_adapter.segment_no = ""
        bridge._typing_adapter.get_score_plain_text.return_value = "60字/分"
        ended: list[None] = []
        bridge.typingEnded.connect(lambda: ended.append(None))

        bridge._on_typing_ended()

        assert bridge._pending_history_segment_label == "4"
        assert bridge._pending_history_score_text == "第4段 60字/分"
        assert len(ended) == 1


class TestBuildCurrentScorePlainText:
    def test_empty_score_returns_empty(self):
        bridge = _build_bridge()
        bridge._typing_adapter.get_score_plain_text.return_value = ""

        assert bridge._build_current_score_plain_text() == ""

    def test_empty_prefix_returns_score_as_is(self):
        bridge = _build_bridge()
        bridge._typing_adapter.get_score_plain_text.return_value = "60字/分"
        bridge._current_score_segment_prefix = lambda: ""

        assert bridge._build_current_score_plain_text() == "60字/分"

    def test_already_prefixed_score_returned_as_is(self):
        bridge = _build_bridge(_text_id=4)
        bridge._typing_adapter.get_score_plain_text.return_value = "第4段 60字/分"

        assert bridge._build_current_score_plain_text() == "第4段 60字/分"

    def test_prefix_prepended_when_missing(self):
        bridge = _build_bridge(_text_id=4)
        bridge._typing_adapter.get_score_plain_text.return_value = "60字/分"

        assert bridge._build_current_score_plain_text() == "第4段 60字/分"


class TestCurrentScoreSegmentPrefix:
    def test_wenlai_mark(self):
        bridge = _build_bridge(
            _wenlai_adapter=_wenlai_adapter(True, mark="A1", sort_num=3)
        )
        assert bridge._current_score_segment_prefix() == "段A1"

    def test_wenlai_sort_num(self):
        bridge = _build_bridge(
            _wenlai_adapter=_wenlai_adapter(True, mark="", sort_num=3)
        )
        assert bridge._current_score_segment_prefix() == "第3段"

    def test_wenlai_progress_text(self):
        bridge = _build_bridge(
            _wenlai_adapter=_wenlai_adapter(
                True, mark="", sort_num=0, progress_text="5"
            )
        )
        assert bridge._current_score_segment_prefix() == "段5"

    def test_wenlai_no_mark_sort_or_progress_returns_empty(self):
        bridge = _build_bridge(
            _wenlai_adapter=_wenlai_adapter(True, mark="", sort_num=0, progress_text="")
        )
        assert bridge._current_score_segment_prefix() == ""

    def test_wenlai_current_text_none_falls_through_to_slice(self):
        adapter = MagicMock()
        adapter.is_active = True
        adapter.current_text = None
        bridge = _build_bridge(_wenlai_adapter=adapter)
        bridge._typing_adapter.is_slice_mode.return_value = True
        bridge._typing_adapter.slice_index = 1
        bridge._typing_adapter.slice_total = 4

        assert bridge._current_score_segment_prefix() == "第1/4段"

    def test_slice_index_zero_falls_through_to_segment_no(self):
        bridge = _build_bridge()
        bridge._typing_adapter.is_slice_mode.return_value = True
        bridge._typing_adapter.slice_index = 0
        bridge._typing_adapter.slice_total = 5
        bridge._text_adapter.segment_no = "7"

        assert bridge._current_score_segment_prefix() == "第7段"

    def test_clipboard_segment_no(self):
        bridge = _build_bridge()
        bridge._text_adapter.segment_no = "7"

        assert bridge._current_score_segment_prefix() == "第7段"

    def test_text_id(self):
        bridge = _build_bridge(_text_id=9)
        bridge._text_adapter.segment_no = ""

        assert bridge._current_score_segment_prefix() == "第9段"

    def test_fallback_first_segment(self):
        bridge = _build_bridge(_text_id=0)
        bridge._text_adapter.segment_no = ""

        assert bridge._current_score_segment_prefix() == "第1段"

    def test_wenlai_inactive_falls_through_to_slice(self):
        bridge = _build_bridge(
            _wenlai_adapter=_wenlai_adapter(False, mark="A1", sort_num=3)
        )
        bridge._typing_adapter.is_slice_mode.return_value = True
        bridge._typing_adapter.slice_index = 2
        bridge._typing_adapter.slice_total = 5

        assert bridge._current_score_segment_prefix() == "第2/5段"


class TestSafeRecordCharCount:
    def test_normal_int(self):
        assert Bridge._safe_record_char_count({"charNum": 12}) == 12

    def test_missing_key_is_zero(self):
        assert Bridge._safe_record_char_count({}) == 0

    def test_none_is_zero(self):
        assert Bridge._safe_record_char_count({"charNum": None}) == 0

    def test_negative_clamped_to_zero(self):
        assert Bridge._safe_record_char_count({"charNum": -5}) == 0

    def test_bad_string_is_zero(self):
        assert Bridge._safe_record_char_count({"charNum": "bad"}) == 0

    def test_unconvertible_type_is_zero(self):
        assert Bridge._safe_record_char_count({"charNum": [1]}) == 0

    def test_numeric_string_not_counted(self):
        # ADR-719/722 计数口径：只认真 int / 整数值 float，
        # 字符串数字 "42" 不冒充计数（与 clamp_integral 一致）。
        assert Bridge._safe_record_char_count({"charNum": "42"}) == 0
