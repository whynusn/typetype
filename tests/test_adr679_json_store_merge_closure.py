"""ADR-679：JSON store 跨进程 lost-update 收口。

探针（改前）：两实例同载快照各写一笔，后写整份覆盖先写——
历史记录 b 丢失、总字数 110 回退 105、展开组 g2 丢失、
分片进度 k2 丢失。config 已在 ADR-678 用旁路锁 + 三方合并
收口，其余 store 仍裸奔。本文件锁死推广后的口径：

- 锁与三方合并下沉 utils.file_lock 单点，config 共用；
- 历史记录级三方合并（多重集）、总字数增量合并、展开状态/
  偏好/分片进度逐键三方合并，baseline 为加载/上次保存快照；
- 无 baseline 直接 save 保持整份覆盖旧口径；
- 练单器/本地文章进度与源状态读-改-写全程持旁路锁。
"""

from __future__ import annotations

import json
from pathlib import Path

from src.backend.integration.file_local_article_repository import (
    FileLocalArticleRepository,
)
from src.backend.integration.file_trainer_repository import FileTrainerRepository
from src.backend.integration.json_typing_history_store import JsonTypingHistoryStore
from src.backend.integration.json_typing_totals_store import JsonTypingTotalsStore
from src.backend.integration.open_library_view_state_store import (
    OpenLibraryViewStateStore,
)
from src.backend.integration.slice_metrics_prefs_store import SliceMetricsPrefsStore
from src.backend.integration.source_status_store import SourceStatusStore
from src.backend.integration.text_slice_progress_store import TextSliceProgressStore
from src.backend.utils.file_lock import merge_changed, sidecar_lock


def test_history_concurrent_append_keeps_both(tmp_path: Path) -> None:
    path = tmp_path / "h.json"
    h1, h2 = JsonTypingHistoryStore(path), JsonTypingHistoryStore(path)
    h1.save({"records": [{"date": "a"}]})
    d1, d2 = h1.load(), h2.load()
    d1["records"].insert(0, {"date": "b"})
    h1.save(d1)
    d2["records"].insert(0, {"date": "c"})
    h2.save(d2)
    assert [r["date"] for r in h1.load()["records"]] == ["c", "a", "b"]


def test_history_delete_not_resurrected_and_duplicates_kept(tmp_path: Path) -> None:
    path = tmp_path / "h.json"
    h1, h2 = JsonTypingHistoryStore(path), JsonTypingHistoryStore(path)
    h1.save({"records": [{"date": "a"}, {"date": "a"}, {"date": "b"}]})
    d1, d2 = h1.load(), h2.load()
    d1["records"] = [{"date": "a"}, {"date": "a"}]  # 删 b
    h1.save(d1)
    d2["records"].insert(0, {"date": "c"})
    h2.save(d2)
    assert [r["date"] for r in h1.load()["records"]] == ["c", "a", "a"]


def test_history_save_without_baseline_overwrites(tmp_path: Path) -> None:
    path = tmp_path / "h.json"
    JsonTypingHistoryStore(path).save({"records": [{"date": "old"}]})
    JsonTypingHistoryStore(path).save({"records": [{"date": "new"}]})
    assert JsonTypingHistoryStore(path).load()["records"] == [{"date": "new"}]


def test_history_corrupt_existing_writes_own_records(tmp_path: Path) -> None:
    path = tmp_path / "h.json"
    h = JsonTypingHistoryStore(path)
    h.save({"records": [{"date": "a"}]})
    data = h.load()
    path.write_text("{broken", encoding="utf-8")
    data["records"].insert(0, {"date": "b"})
    h.save(data)
    assert [r["date"] for r in h.load()["records"]] == ["b", "a"]
    assert list(tmp_path.glob("h.json.corrupt-*"))  # 原件隔离保留


def test_totals_delta_merge(tmp_path: Path) -> None:
    path = tmp_path / "t.json"
    t1, t2 = JsonTypingTotalsStore(path), JsonTypingTotalsStore(path)
    t1.save({"total_chars": 100, "daily": {"2026-12-10": 100}})
    a, b = t1.load(), t2.load()
    a["total_chars"] += 10
    a["daily"]["2026-12-10"] += 10
    a["daily"]["2026-12-11"] = 3
    t1.save(a)
    b["total_chars"] += 5
    b["daily"]["2026-12-10"] += 5
    t2.save(b)
    assert t1.load() == {
        "total_chars": 115,
        "daily": {"2026-12-10": 115, "2026-12-11": 3},
    }


def test_view_state_merge(tmp_path: Path) -> None:
    path = tmp_path / "v.json"
    v1, v2 = OpenLibraryViewStateStore(path), OpenLibraryViewStateStore(path)
    v1.save_expanded({"g1": True})
    x, y = v1.load_expanded(), v2.load_expanded()
    x["g2"] = False
    v1.save_expanded(x)
    y["g3"] = True
    y["g1"] = False  # 本实例改过的组以后写为准
    v2.save_expanded(y)
    assert v1.load_expanded() == {"g1": False, "g2": False, "g3": True}


def test_slice_prefs_field_merge(tmp_path: Path) -> None:
    path = tmp_path / "p.json"
    p1, p2 = SliceMetricsPrefsStore(path), SliceMetricsPrefsStore(path)
    p1.save({**SliceMetricsPrefsStore._DEFAULTS, "speed_min": 100})
    a, b = p1.load(), p2.load()
    a["speed_min"] = 120
    p1.save(a)
    b["accuracy_min"] = 90
    p2.save(b)
    loaded = p1.load()
    assert loaded["speed_min"] == 120
    assert loaded["accuracy_min"] == 90


def test_slice_progress_merge_and_delete(tmp_path: Path) -> None:
    path = tmp_path / "s.json"
    s1, s2 = TextSliceProgressStore(path), TextSliceProgressStore(path)
    s1.save({"k1": {"v": 1}})
    stale = s2.load()
    s1.save_progress("text2", "t2", {"current_slice": 2})
    stale["k3"] = {"v": 3}
    s2.save(stale)
    keys = set(s1.load())
    assert "k1" in keys and "k3" in keys and len(keys) == 3
    s1.delete_by_hash_key("k3")
    assert "k3" not in s1.load()


def test_trainer_and_article_progress_lock_files(tmp_path: Path) -> None:
    trainer_dir = tmp_path / "trainer"
    trainer_dir.mkdir()
    (trainer_dir / "a.txt").write_text("甲\n乙\n", encoding="utf-8")
    repo = FileTrainerRepository(trainer_dir)
    repo.save_current_segment("a", 1)
    assert (trainer_dir / ".typetype_trainer_progress.json.lock").exists()
    assert repo.load_current_segment("a") == 1

    article_dir = tmp_path / "articles"
    article_dir.mkdir()
    (article_dir / "x.txt").write_text("正文", encoding="utf-8")
    arepo = FileLocalArticleRepository(article_dir)
    article_id = arepo.make_article_id(Path("x.txt"))
    arepo.save_current_segment(article_id, 2)
    assert (article_dir / ".typetype_progress.json.lock").exists()
    assert arepo.load_current_segment(article_id) == 2
    assert arepo.rename_article(article_id, "y") is True
    new_id = arepo.make_article_id(Path("y.txt"))
    assert arepo.load_current_segment(new_id) == 2
    assert arepo.delete_article(new_id) is True
    assert arepo.load_current_segment(new_id) is None


def test_source_status_update_serialized_and_remove(tmp_path: Path) -> None:
    store = SourceStatusStore(tmp_path)
    store.update("auth-a", state="failed", message="boom")
    store.update("auth-a", state="failed", message="boom2")
    status = store.get("auth-a")
    assert status["consecutive_failures"] == 2
    assert list((tmp_path / "source_status").glob("*.json.lock"))
    store.remove("auth-a")
    assert store.get("auth-a")["state"] == "unknown"
    store.update("", state="ok")  # 空 authority 不落盘不抛


def test_sidecar_lock_resolves_symlink(tmp_path: Path) -> None:
    real = tmp_path / "real.json"
    real.write_text("{}", encoding="utf-8")
    link = tmp_path / "link.json"
    try:
        link.symlink_to(real)
    except OSError:
        return  # Windows 无权限建 symlink（ADR-650 口径）
    with sidecar_lock(link) as resolved:
        assert resolved == real
    assert (tmp_path / "real.json.lock").exists()
    assert not (tmp_path / "link.json.lock").exists()


def test_merge_changed_shared_with_config() -> None:
    assert merge_changed({"a": 9}, {"a": 1}, {"a": 1}) == {"a": 9}
    assert merge_changed({"a": 9}, {"a": 1}, {"a": 2}) == {"a": 2}
    raw = json.dumps(
        merge_changed({"a": {"x": 1, "y": 2}}, {"a": {"x": 1}}, {"a": {"x": 5}})
    )
    assert json.loads(raw) == {"a": {"x": 5, "y": 2}}
