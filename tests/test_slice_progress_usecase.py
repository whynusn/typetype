"""分片进度用例测试（Phase 3a）：key 解析、collect 组装、查找回退语义
均收敛在 UseCase，Bridge 不再直持存储。"""

from src.backend.application.usecases.slice_progress_usecase import (
    SliceProgressUseCase,
    compute_progress_key,
)


class FakeStore:
    """内存版存储端口：save_progress 按 key 的 SHA-256 hex 落盘形态模拟。"""

    def __init__(self) -> None:
        self.data: dict[str, dict] = {}

    def load(self) -> dict:
        return dict(self.data)

    def save_progress(self, text: str, title: str, progress: dict) -> None:
        import hashlib

        key = hashlib.sha256(text.encode("utf-8")).hexdigest()
        self.data[key] = {"text_title": title, **progress}

    def get_progress(self, text: str) -> dict | None:
        import hashlib

        entry = self.data.get(hashlib.sha256(text.encode("utf-8")).hexdigest())
        return entry if isinstance(entry, dict) else None

    def delete_by_hash_key(self, hash_key: str) -> None:
        self.data.pop(hash_key, None)


def _snapshot(**overrides) -> dict:
    base = {
        "slice_index": 2,
        "slice_total": 5,
        "slice_size": 100,
        "slice_pass_counts": [1, 0, 0, 0, 0],
        "slice_stats": {"speed": 80.0},
        "metrics": {"speed_min": 60},
        "slice_metrics": {},
    }
    base.update(overrides)
    return base


def test_compute_progress_key_formats():
    assert compute_progress_key("local_article", "a1") == "__local_article__:a1"
    assert compute_progress_key("trainer", "t1") == "__trainer__:t1"
    assert compute_progress_key("ott", "auth:e@r") == "ott:auth:e@r"
    assert compute_progress_key("custom_text", "hello").startswith("__custom_text__:")


def test_resolve_key_branches():
    uc = SliceProgressUseCase(FakeStore())
    assert (
        uc.resolve_key(
            backend=None,
            article_id=None,
            trainer_id=None,
            key_override="ott:x",
            raw_text="hello",
        )
        == "ott:x"
    )
    assert (
        uc.resolve_key(
            backend="local_article",
            article_id="a1",
            trainer_id=None,
            key_override=None,
            raw_text="hello",
        )
        == "__local_article__:a1"
    )
    assert (
        uc.resolve_key(
            backend="trainer",
            article_id=None,
            trainer_id="t9",
            key_override=None,
            raw_text="hello",
        )
        == "__trainer__:t9"
    )
    assert uc.resolve_key(
        backend=None,
        article_id=None,
        trainer_id=None,
        key_override=None,
        raw_text="hello",
    ) == compute_progress_key("custom_text", "hello")


def test_collect_saves_next_slice_and_wraps():
    store = FakeStore()
    uc = SliceProgressUseCase(store)
    uc.collect(
        _snapshot(),
        key="__local_article__:a1",
        title="长文",
        advance_mode="sequential",
        shuffle_seed=42,
    )
    entry, _ = uc.find("__local_article__:a1")
    assert entry is not None
    assert entry["current_slice"] == 3  # 下一片，非刚完成的第 2 片
    assert entry["total_slices"] == 5
    assert entry["advance_mode"] == "sequential"
    assert entry["shuffle_seed"] == 42


def test_collect_wraps_at_last_slice_and_zero_total():
    store = FakeStore()
    uc = SliceProgressUseCase(store)
    uc.collect(
        _snapshot(slice_index=5, slice_total=5),
        key="k",
        title="t",
        advance_mode="sequential",
        shuffle_seed=None,
    )
    entry, _ = uc.find("k")
    assert entry is not None and entry["current_slice"] == 1
    uc.collect(
        _snapshot(slice_index=3, slice_total=0),
        key="k2",
        title="t",
        advance_mode="sequential",
        shuffle_seed=None,
    )
    entry, _ = uc.find("k2")
    assert entry is not None and entry["current_slice"] == 3


def test_update_current_slice_patches_saved_entry():
    store = FakeStore()
    uc = SliceProgressUseCase(store)
    uc.collect(
        _snapshot(),
        key="__local_article__:a1",
        title="长文",
        advance_mode="sequential",
        shuffle_seed=None,
    )
    uc.update_current_slice("__local_article__:a1", 4)
    entry, _ = uc.find("__local_article__:a1")
    assert entry is not None and entry["current_slice"] == 4
    # 无保存条目时静默无操作
    uc.update_current_slice("missing", 2)


def test_find_hash_hit_and_title_fallback_and_miss():
    store = FakeStore()
    uc = SliceProgressUseCase(store)
    uc.collect(
        _snapshot(),
        key="__local_article__:a1",
        title="长文标题",
        advance_mode="sequential",
        shuffle_seed=None,
    )
    entry, hash_key = uc.find("__local_article__:a1")
    assert entry is not None and hash_key
    # 旧格式 key 查不到时按标题前缀回退
    entry2, _ = uc.find("old-format-key", "长文")
    assert entry2 is not None
    assert uc.find("old-format-key", "不存在") == (None, "")
    assert uc.find("nothing") == (None, "")


def test_delete_and_get_passthrough():
    store = FakeStore()
    uc = SliceProgressUseCase(store)
    uc.save_progress("k", "t", {"current_slice": 1})
    assert uc.get_progress("k") is not None
    _, hash_key = uc.find("k")
    uc.delete_by_hash_key(hash_key)
    assert uc.get_progress("k") is None
