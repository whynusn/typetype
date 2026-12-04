"""ADR-540: src/ 六处 90%+ 叶模块剩余单点盲区目标测试收口。

缺口来源：全量 coverage --branch --source=src（ADR-539 轮，
hidden_files/coverage_adr539_src.txt）。六处均为 90%+ 近失模块，
各剩 1-2 处行缺失或未走完弧：

- typing_totals_gateway.py 95%：_safe_int 的 except 分支（53-54 行）。
- json_typing_totals_store.py 91%：load 的 except 分支（18-19 行）。
- open_library_view_state_store.py 92%：expanded 非 dict 的 return {}（27 行）。
- slice_metrics_prefs_store.py 93%：顶层非 dict 的 return 默认值（45 行）。
- ott_segment_provider.py 96%：服务端分段短于声明大小的 log_warning（76 行）。
- system_identifier.py 96%：两条未走完弧（22->26 非三类系统直落、
  60->65 loginctl 会话类型既非 wayland 也非 x11）。

生产代码一字未动，只加测试锁定上述防卫/回退语义。
"""

import json
import logging
from datetime import date
from types import SimpleNamespace

from src.backend.application.gateways.typing_totals_gateway import (
    TypingTotalsGateway,
)
from src.backend.integration.json_typing_totals_store import JsonTypingTotalsStore
from src.backend.integration.open_library_view_state_store import (
    OpenLibraryViewStateStore,
)
from src.backend.integration.ott_segment_provider import OttSegmentProvider
from src.backend.integration.slice_metrics_prefs_store import SliceMetricsPrefsStore
from src.backend.integration.system_identifier import SystemIdentifier


# ---------------------------------------------------------------- typing_totals_gateway


class _InMemoryTypingTotalsStore:
    """与 test_typing_totals_gateway.py 同款内存 store（本文件自包含）。"""

    def __init__(self, data=None):
        self.data = data or {"total_chars": 0, "daily": {}}

    def load(self):
        return {
            "total_chars": self.data.get("total_chars", 0),
            "daily": dict(self.data.get("daily", {})),
        }

    def save(self, data):
        self.data = data


def test_safe_int_value_error_total_chars_falls_back_to_zero():
    gateway = TypingTotalsGateway(
        _InMemoryTypingTotalsStore({"total_chars": "abc", "daily": {}}),
        today_provider=lambda: date(2026, 4, 26),
    )

    assert gateway.total_chars == 0


def test_safe_int_type_error_total_chars_falls_back_to_zero():
    gateway = TypingTotalsGateway(
        _InMemoryTypingTotalsStore({"total_chars": {"bad": 1}, "daily": {}}),
        today_provider=lambda: date(2026, 4, 26),
    )

    assert gateway.total_chars == 0


def test_safe_int_value_error_daily_value_falls_back_to_zero():
    gateway = TypingTotalsGateway(
        _InMemoryTypingTotalsStore({"total_chars": 10, "daily": {"2026-04-26": "bad"}}),
        today_provider=lambda: date(2026, 4, 26),
    )

    assert gateway.today_chars == 0
    assert gateway.total_chars == 10


# ---------------------------------------------------------------- json_typing_totals_store


def test_json_totals_store_corrupt_json_returns_default(tmp_path):
    path = tmp_path / "typing_totals.json"
    path.write_text("{not json", encoding="utf-8")

    assert JsonTypingTotalsStore(path).load() == {"total_chars": 0, "daily": {}}


def test_json_totals_store_directory_path_returns_default(tmp_path):
    assert JsonTypingTotalsStore(tmp_path).load() == {
        "total_chars": 0,
        "daily": {},
    }


# ---------------------------------------------------------------- open_library_view_state_store


def test_view_state_expanded_non_dict_returns_empty(tmp_path):
    path = tmp_path / "state.json"
    path.write_text(json.dumps({"expanded": "not-a-dict"}), encoding="utf-8")

    assert OpenLibraryViewStateStore(path).load_expanded() == {}


def test_view_state_top_level_non_dict_returns_empty(tmp_path):
    path = tmp_path / "state.json"
    path.write_text(json.dumps([1, 2]), encoding="utf-8")

    assert OpenLibraryViewStateStore(path).load_expanded() == {}


# ---------------------------------------------------------------- slice_metrics_prefs_store


def test_slice_prefs_top_level_non_dict_returns_defaults(tmp_path):
    path = tmp_path / "slice_metrics_prefs.json"
    path.write_text(json.dumps([1, 2]), encoding="utf-8")

    assert SliceMetricsPrefsStore(path).load() == SliceMetricsPrefsStore._DEFAULTS


# ---------------------------------------------------------------- ott_segment_provider


class _FakeSegmentSource:
    """与 test_ott_text_provider_segments.py 同款模拟源（本文件自包含）。"""

    def __init__(self, segments: dict) -> None:
        self._segments = segments

    def fetch_ott_segment(
        self, entry_id, revision_id, segment_index, source_segment_size=1000
    ):
        return self._segments.get(segment_index)


def test_ott_segment_short_content_warns_but_still_reads(caplog):
    source = _FakeSegmentSource({1: {"content": "AB", "index": 1}})
    provider = OttSegmentProvider(
        source, "ent_1", "rev_1", total_chars=4, source_segment_size=4
    )

    with caplog.at_level(logging.WARNING, logger="src.backend.utils.logger"):
        assert provider.get_segment(0, 2) == "AB"

    assert "短于声明大小" in caplog.text


def test_ott_segment_exact_size_content_no_warning(caplog):
    source = _FakeSegmentSource({1: {"content": "ABCD", "index": 1}})
    provider = OttSegmentProvider(
        source, "ent_1", "rev_1", total_chars=4, source_segment_size=4
    )

    with caplog.at_level(logging.WARNING, logger="src.backend.utils.logger"):
        assert provider.get_segment(0, 4) == "ABCD"

    assert "短于声明大小" not in caplog.text


# ---------------------------------------------------------------- system_identifier


def test_unknown_os_falls_through_to_display_detection(monkeypatch):
    monkeypatch.setattr(
        "src.backend.integration.system_identifier.platform.system",
        lambda: "FreeBSD",
    )
    monkeypatch.setattr(
        "src.backend.integration.system_identifier.os.environ",
        {"XDG_SESSION_ID": "9"},
    )
    monkeypatch.setattr(
        "src.backend.integration.system_identifier.subprocess.run",
        lambda *args, **kwargs: SimpleNamespace(returncode=0, stdout="Type=wayland\n"),
    )

    assert SystemIdentifier().get_system_info() == ("FreeBSD", "Wayland")


def test_loginctl_unknown_session_type_stays_unknown(monkeypatch):
    monkeypatch.setattr(
        "src.backend.integration.system_identifier.platform.system",
        lambda: "Linux",
    )
    monkeypatch.setattr(
        "src.backend.integration.system_identifier.os.environ",
        {"XDG_SESSION_ID": "9"},
    )
    monkeypatch.setattr(
        "src.backend.integration.system_identifier.subprocess.run",
        lambda *args, **kwargs: SimpleNamespace(returncode=0, stdout="Type=tty\n"),
    )

    assert SystemIdentifier().get_system_info() == ("Linux", "Unknown")
