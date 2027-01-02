"""ADR-683：其余 JSON store 落盘失败降级——保存失败不等于状态丢失。

探针背景：展开状态/分片进度/指标偏好三 store 保存抛 OSError
（磁盘满/只读目录）即抛穿调用方（分片进度 collect 与偏好保存
直达 Qt 槽），且无任何暂存：读回是旧值/默认值，腾出磁盘也
补不回。展开状态虽有调用方 try/except 吞错，同样无重试状态。
"""

import json
from pathlib import Path
from unittest import mock

import pytest

import src.backend.integration.open_library_view_state_store as view_mod
import src.backend.integration.slice_metrics_prefs_store as prefs_mod
import src.backend.integration.text_slice_progress_store as progress_mod
from src.backend.integration.open_library_view_state_store import (
    OpenLibraryViewStateStore,
)
from src.backend.integration.slice_metrics_prefs_store import SliceMetricsPrefsStore
from src.backend.integration.text_slice_progress_store import TextSliceProgressStore

REPO_ROOT = Path(__file__).resolve().parents[1]
_NO_SPACE = OSError(28, "No space left on device")


def _fail_writes(module):
    return mock.patch.object(module, "atomic_write_text", side_effect=_NO_SPACE)


def test_progress_failure_pending_visible_accumulates_and_merges(tmp_path):
    path = tmp_path / "progress.json"
    store = TextSliceProgressStore(path)
    assert store.save_progress("text-a", "A", {"current_slice": 1}) is True
    with _fail_writes(progress_mod):
        assert store.save_progress("text-b", "B", {"current_slice": 2}) is False
        # 读含暂存，进度不因落盘失败消失；再写在暂存上累积。
        assert store.get_progress("text-b")["current_slice"] == 2
        assert store.save_progress("text-b", "B", {"current_slice": 3}) is False
    assert json.loads(path.read_text(encoding="utf-8")) != {}
    # 他方期间写入的进度，重试三方合并时保留（baseline 未被
    # 暂存推进，否则暂存改动会被误判为「没改过」而丢弃）。
    other = TextSliceProgressStore(path)
    assert other.save_progress("text-c", "C", {"current_slice": 4}) is True
    assert store.flush_pending() is True
    titles = {e["text_title"] for e in store.load().values()}
    assert titles == {"A", "B", "C"}
    assert store.get_progress("text-b")["current_slice"] == 3
    # 再次 flush 不重复、不回退。
    assert store.flush_pending() is True
    assert {e["text_title"] for e in store.load().values()} == {"A", "B", "C"}


def test_progress_delete_of_pending_only_entry(tmp_path):
    store = TextSliceProgressStore(tmp_path / "progress.json")
    with _fail_writes(progress_mod):
        assert store.save_progress("text-a", "A", {"current_slice": 1}) is False
    (hash_key,) = store.load().keys()
    assert store.delete_by_hash_key(hash_key) is True
    assert store.load() == {}
    assert TextSliceProgressStore(tmp_path / "progress.json").load() == {}


def test_prefs_failure_pending_visible_and_merges(tmp_path):
    path = tmp_path / "prefs.json"
    store = SliceMetricsPrefsStore(path)
    prefs = store.load()
    prefs["speed_min"] = 42
    with _fail_writes(prefs_mod):
        assert store.save(prefs) is False
        assert store.load()["speed_min"] == 42
    other = SliceMetricsPrefsStore(path)
    other_prefs = other.load()
    other_prefs["accuracy_min"] = 90
    assert other.save(other_prefs) is True
    assert store.flush_pending() is True
    loaded = SliceMetricsPrefsStore(path).load()
    assert loaded["speed_min"] == 42
    assert loaded["accuracy_min"] == 90


def test_view_state_failure_pending_visible_and_merges(tmp_path):
    path = tmp_path / "view.json"
    store = OpenLibraryViewStateStore(path)
    assert store.load_expanded() == {}
    with _fail_writes(view_mod):
        assert store.save_expanded({"g1": True}) is False
        assert store.load_expanded() == {"g1": True}
    other = OpenLibraryViewStateStore(path)
    assert other.load_expanded() == {}
    assert other.save_expanded({"g2": False}) is True
    assert store.flush_pending() is True
    assert OpenLibraryViewStateStore(path).load_expanded() == {
        "g1": True,
        "g2": False,
    }


def test_parent_path_blocked_is_degraded_not_raised(tmp_path):
    blocker = tmp_path / "blocker"
    blocker.write_text("not a dir", encoding="utf-8")
    store = TextSliceProgressStore(blocker / "progress.json")
    assert store.save_progress("text-a", "A", {"current_slice": 1}) is False
    assert store.get_progress("text-a")["current_slice"] == 1
    assert store.flush_pending() is False


def test_non_oserror_still_raises_and_keeps_no_pending(tmp_path):
    store = TextSliceProgressStore(tmp_path / "progress.json")
    with pytest.raises(TypeError):
        store.save({"bad": object()})
    assert store.flush_pending() is True
    assert store.load() == {}


def test_exit_flush_covers_all_three_stores():
    bridge = (REPO_ROOT / "src/backend/presentation/bridge.py").read_text(
        encoding="utf-8"
    )
    start = bridge.index("def flush_pending_session_data")
    body = bridge[start : bridge.index("def _on_typing_ended", start)]
    assert "self._slice_progress_usecase.flush_pending()" in body
    assert "self._slice_metrics_prefs_usecase.flush_pending()" in body
    assert "self._open_library_model.flush_pending_expanded()" in body
    # 展开状态不再靠调用方吞 OSError 降级，store 内暂存重试。
    model = (
        REPO_ROOT / "src/backend/presentation/models/open_library_model.py"
    ).read_text(encoding="utf-8")
    assert "except OSError" not in model
