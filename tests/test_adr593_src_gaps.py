"""ADR-593: trainer_adapter.py 剩余单点盲区目标测试收口。

生产代码零改动；只锁 trainer_adapter.py 的剩余分支。
缺口来源：ADR-592 轮全量覆盖报告（trainer_adapter.py 61%，162 句 /
53 缺失 / 5 未走完弧）。分组：A _set_loading 无变化分支、B 加载中守卫、
C 过期代际守卫（catalog loaded/failed、segment failed）、D 当前/上一段落槽、
E 预览加载（缓存命中/两路拼接/异常回空/断开旧 worker）、F 预览加载完成
（过期/写缓存/驱逐/空 id）、G 预览失败（过期/新鲜）、H 设置段落/乱序槽、
I 断开旧 worker 的 TypeError 容错。
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

from PySide6.QtCore import QMetaMethod

from src.backend.models.dto.trainer import TrainerSegment
from src.backend.presentation.adapters.trainer_adapter import TrainerAdapter


class DummyThreadPool:
    def __init__(self) -> None:
        self.started_workers = []

    def start(self, worker) -> None:
        self.started_workers.append(worker)


def _build_adapter() -> tuple[TrainerAdapter, MagicMock, MagicMock, DummyThreadPool]:
    gateway = MagicMock()
    usecase = MagicMock()
    adapter = TrainerAdapter(gateway=gateway, load_segment_usecase=usecase)
    pool = DummyThreadPool()
    adapter._thread_pool = pool
    return adapter, gateway, usecase, pool


def _segment(**overrides) -> TrainerSegment:
    base = {
        "trainer_id": "words",
        "title": "词库",
        "content": "三四",
        "items": ("三", "四"),
        "index": 2,
        "total": 3,
        "mode": "fixed",
        "group_size": 2,
    }
    base.update(overrides)
    return TrainerSegment(**base)


# A _set_loading 无变化分支（54->exit）


def test_adr593_a1_clear_active_when_not_loading_emits_nothing() -> None:
    adapter, _, _, _ = _build_adapter()
    changed: list[bool] = []
    adapter.trainerLoadingChanged.connect(
        lambda: changed.append(adapter.trainer_loading)
    )

    adapter.clear_active()

    assert adapter.trainer_loading is False
    assert changed == []


def test_adr593_a2_set_loading_twice_emits_once() -> None:
    adapter, _, _, _ = _build_adapter()
    changed: list[bool] = []
    adapter.trainerLoadingChanged.connect(
        lambda: changed.append(adapter.trainer_loading)
    )

    adapter._set_loading(True)
    adapter._set_loading(True)
    adapter._set_loading(False)
    adapter._set_loading(False)

    assert changed == [True, False]


# B 加载中守卫（109、140）


def test_adr593_b1_load_trainers_while_loading_starts_no_second_worker() -> None:
    adapter, _, _, pool = _build_adapter()

    adapter.loadTrainers()
    adapter.loadTrainers()
    adapter.loadTrainerSegment("words", 1, 2)

    assert len(pool.started_workers) == 1
    assert adapter.trainer_loading is True


def test_adr593_b2_load_segment_while_loading_starts_no_second_worker() -> None:
    adapter, _, usecase, pool = _build_adapter()
    usecase.load_segment.return_value = _segment()

    adapter.loadTrainerSegment("words", 1, 2)
    adapter.loadCurrentTrainerSegment()
    adapter.loadNextTrainerSegment()

    assert len(pool.started_workers) == 1
    pool.started_workers[0].run()
    assert usecase.load_segment.call_count == 1
    assert usecase.current_segment.call_count == 0
    assert usecase.next_segment.call_count == 0


# C 过期代际守卫（168、173、182-184）


def test_adr593_c1_stale_catalog_loaded_emits_nothing() -> None:
    adapter, gateway, _, pool = _build_adapter()
    gateway.list_trainers.return_value = []
    loaded: list[list[dict]] = []
    adapter.trainersLoaded.connect(loaded.append)

    adapter.loadTrainers()
    adapter.clear_active()
    pool.started_workers[0].run()

    assert loaded == []
    assert adapter.trainer_loading is False


def test_adr593_c2_stale_catalog_failed_emits_nothing() -> None:
    adapter, gateway, _, pool = _build_adapter()
    gateway.list_trainers.side_effect = RuntimeError("boom")
    failures: list[str] = []
    adapter.trainersLoadFailed.connect(failures.append)

    adapter.loadTrainers()
    adapter.clear_active()
    pool.started_workers[0].run()

    assert failures == []
    assert adapter.trainer_loading is False


def test_adr593_c3_fresh_segment_failed_emits_failure() -> None:
    adapter, _, usecase, pool = _build_adapter()
    usecase.load_segment.side_effect = RuntimeError("boom")
    failures: list[str] = []
    adapter.trainerSegmentLoadFailed.connect(failures.append)

    adapter.loadTrainerSegment("words", 1, 2)
    pool.started_workers[0].run()

    assert failures == ["加载练单器段落失败：操作未完成，请稍后重试"]  # ADR-638
    assert adapter.trainer_loading is False


def test_adr593_c4_stale_segment_failed_emits_nothing() -> None:
    adapter, _, usecase, pool = _build_adapter()
    usecase.load_segment.side_effect = RuntimeError("boom")
    failures: list[str] = []
    adapter.trainerSegmentLoadFailed.connect(failures.append)

    adapter.loadTrainerSegment("words", 1, 2)
    adapter.clear_active()
    pool.started_workers[0].run()

    assert failures == []
    assert adapter.trainer_loading is False


def test_adr593_c5_stale_worker_finished_leaves_loading_untouched() -> None:
    adapter, _, _, _ = _build_adapter()
    adapter._trainer_loading = True
    adapter._request_generation = 2
    adapter._active_worker = "sentinel"
    changed: list[bool] = []
    adapter.trainerLoadingChanged.connect(
        lambda: changed.append(adapter.trainer_loading)
    )

    adapter._on_worker_finished(1)

    assert adapter.trainer_loading is True
    assert adapter._active_worker == "sentinel"
    assert changed == []

    adapter._on_worker_finished(2)
    assert adapter.trainer_loading is False
    assert adapter._active_worker is None
    assert changed == [False]


# D 当前/上一段落槽（214、232）


def test_adr593_d1_load_current_segment_emits_payload() -> None:
    adapter, _, usecase, pool = _build_adapter()
    usecase.current_segment.return_value = _segment(content="当前段")
    loaded: list[dict] = []
    adapter.trainerSegmentLoaded.connect(loaded.append)

    adapter.loadCurrentTrainerSegment()
    pool.started_workers[0].run()

    assert usecase.current_segment.call_count == 1
    assert loaded[-1]["content"] == "当前段"
    assert adapter.trainer_loading is False


def test_adr593_d2_load_previous_segment_emits_payload() -> None:
    adapter, _, usecase, pool = _build_adapter()
    usecase.previous_segment.return_value = _segment(content="上一段")
    loaded: list[dict] = []
    adapter.trainerSegmentLoaded.connect(loaded.append)

    adapter.loadPreviousTrainerSegment()
    pool.started_workers[0].run()

    assert usecase.previous_segment.call_count == 1
    assert loaded[-1]["content"] == "上一段"
    assert adapter.trainer_loading is False


# E 预览加载（247-289）


def test_adr593_e1_preview_cache_hit_emits_without_worker() -> None:
    adapter, _, _, pool = _build_adapter()
    adapter._preview_cache["t1"] = "缓存文本"
    adapter._preview_cache["t2"] = "另一条"
    previews: list[str] = []
    adapter.trainerPreviewLoaded.connect(previews.append)

    adapter.loadTrainerPreview("t1")

    assert previews == ["缓存文本"]
    assert len(pool.started_workers) == 0
    # 命中条目被移到队尾（最近使用）
    assert list(adapter._preview_cache.keys()) == ["t2", "t1"]


def test_adr593_e2_preview_variable_mode_joins_groups() -> None:
    adapter, gateway, _, pool = _build_adapter()
    gateway.load_lexicon.return_value = SimpleNamespace(
        mode="variable", groups=[["a", "b"], ["c"]]
    )
    previews: list[str] = []
    adapter.trainerPreviewLoaded.connect(previews.append)

    adapter.loadTrainerPreview("t1")
    pool.started_workers[0].run()

    assert previews == ["ab\nc"]
    gateway.load_lexicon.assert_called_once_with("t1", group_size=1)


def test_adr593_e3_preview_fixed_mode_joins_items() -> None:
    adapter, gateway, _, pool = _build_adapter()
    gateway.load_lexicon.return_value = SimpleNamespace(
        mode="fixed", groups=[["a", "b"], ["c", "d"]]
    )
    previews: list[str] = []
    adapter.trainerPreviewLoaded.connect(previews.append)

    adapter.loadTrainerPreview("t1")
    pool.started_workers[0].run()

    assert previews == ["a\nb\nc\nd"]


def test_adr593_e4_preview_lexicon_error_emits_failure() -> None:  # ADR-634
    adapter, gateway, _, pool = _build_adapter()
    gateway.load_lexicon.side_effect = RuntimeError("no such lexicon")
    previews: list[str] = []
    failed: list[str] = []
    adapter.trainerPreviewLoaded.connect(previews.append)
    adapter.trainerPreviewFailed.connect(failed.append)

    adapter.loadTrainerPreview("t1")
    pool.started_workers[0].run()

    assert previews == []
    assert len(failed) == 1 and failed[0] != ""
    assert "t1" not in adapter._preview_cache  # ADR-634 失败不写缓存


def test_adr593_e5_second_preview_disconnects_first_worker() -> None:
    adapter, gateway, _, pool = _build_adapter()
    gateway.load_lexicon.side_effect = lambda tid, group_size=1: SimpleNamespace(
        mode="fixed", groups=[[tid]]
    )
    previews: list[str] = []
    adapter.trainerPreviewLoaded.connect(previews.append)

    adapter.loadTrainerPreview("t1")
    first_worker = pool.started_workers[0]
    adapter.loadTrainerPreview("t2")
    assert len(pool.started_workers) == 2
    assert adapter._preview_active_worker is pool.started_workers[1]
    # 旧 worker 的两个信号确实已断开（不只是代际守卫兜底）
    assert (
        first_worker.signals.isSignalConnected(
            QMetaMethod.fromSignal(first_worker.signals.succeeded)
        )
        is False
    )
    assert (
        first_worker.signals.isSignalConnected(
            QMetaMethod.fromSignal(first_worker.signals.failed)
        )
        is False
    )

    # 旧 worker 已断开信号：跑它不产生任何预览
    first_worker.run()
    assert previews == []

    pool.started_workers[1].run()
    assert previews == ["t2"]
    assert adapter._preview_cache["t2"] == "t2"
    assert "t1" not in adapter._preview_cache


# F 预览加载完成（292-301）


def test_adr593_f1_stale_preview_loaded_emits_nothing() -> None:
    adapter, _, _, _ = _build_adapter()
    adapter._preview_request_generation = 5
    adapter._current_preview_trainer_id = "t1"
    previews: list[str] = []
    adapter.trainerPreviewLoaded.connect(previews.append)

    adapter._on_preview_loaded(4, "x")

    assert previews == []
    assert "t1" not in adapter._preview_cache


def test_adr593_f2_preview_loaded_writes_cache_and_emits() -> None:
    adapter, _, _, _ = _build_adapter()
    adapter._current_preview_trainer_id = "t1"
    previews: list[str] = []
    adapter.trainerPreviewLoaded.connect(previews.append)

    adapter._on_preview_loaded(0, "hello")

    assert previews == ["hello"]
    assert adapter._preview_cache["t1"] == "hello"


def test_adr593_f3_preview_loaded_evicts_oldest_beyond_cap() -> None:
    adapter, _, _, _ = _build_adapter()
    for i in range(50):
        adapter._preview_cache[f"k{i:02d}"] = f"v{i}"
    adapter._current_preview_trainer_id = "new"
    previews: list[str] = []
    adapter.trainerPreviewLoaded.connect(previews.append)

    adapter._on_preview_loaded(0, "new-content")

    assert len(adapter._preview_cache) == 50
    assert "k00" not in adapter._preview_cache
    assert adapter._preview_cache["new"] == "new-content"
    assert previews == ["new-content"]


def test_adr593_f4_preview_loaded_moves_existing_key_to_end() -> None:
    adapter, _, _, _ = _build_adapter()
    adapter._preview_cache["a"] = "old-a"
    adapter._preview_cache["b"] = "b"
    adapter._current_preview_trainer_id = "a"
    previews: list[str] = []
    adapter.trainerPreviewLoaded.connect(previews.append)

    adapter._on_preview_loaded(0, "new-a")

    assert list(adapter._preview_cache.keys()) == ["b", "a"]
    assert adapter._preview_cache["a"] == "new-a"
    assert previews == ["new-a"]


def test_adr593_f5_preview_loaded_without_trainer_id_skips_cache() -> None:
    adapter, _, _, _ = _build_adapter()
    adapter._current_preview_trainer_id = ""
    previews: list[str] = []
    adapter.trainerPreviewLoaded.connect(previews.append)

    adapter._on_preview_loaded(0, "x")

    assert previews == ["x"]
    assert adapter._preview_cache == {}


# G 预览失败（304-306）


def test_adr593_g1_stale_preview_failed_emits_nothing() -> None:
    adapter, _, _, _ = _build_adapter()
    adapter._preview_request_generation = 3
    previews: list[str] = []
    adapter.trainerPreviewLoaded.connect(previews.append)

    adapter._on_preview_failed(2, "boom")

    assert previews == []


def test_adr593_g2_fresh_preview_failed_emits_failure() -> None:  # ADR-634
    adapter, _, _, _ = _build_adapter()
    previews: list[str] = []
    failed: list[str] = []
    adapter.trainerPreviewLoaded.connect(previews.append)
    adapter.trainerPreviewFailed.connect(failed.append)

    adapter._on_preview_failed(0, "boom")

    assert previews == []
    assert failed == ["boom"]


# H 设置段落/乱序槽（311、320）


def test_adr593_h1_set_trainer_segment_emits_payload() -> None:
    adapter, _, usecase, pool = _build_adapter()
    usecase.set_segment.return_value = _segment(index=5, content="第五段")
    loaded: list[dict] = []
    adapter.trainerSegmentLoaded.connect(loaded.append)

    adapter.setTrainerSegment(5)
    pool.started_workers[0].run()

    assert usecase.set_segment.call_count == 1
    assert usecase.set_segment.call_args.args == (5,)
    assert loaded[-1]["index"] == 5
    assert loaded[-1]["content"] == "第五段"


def test_adr593_h2_shuffle_current_group_emits_payload() -> None:
    adapter, _, usecase, pool = _build_adapter()
    usecase.shuffle_current_group.return_value = _segment(content="乱序组")
    loaded: list[dict] = []
    adapter.trainerSegmentLoaded.connect(loaded.append)

    adapter.shuffleCurrentTrainerGroup()
    pool.started_workers[0].run()

    assert usecase.shuffle_current_group.call_count == 1
    assert loaded[-1]["content"] == "乱序组"


# I 断开旧 worker 的 TypeError 容错（260-261、264-265）


class _RaisingSignals:
    def __init__(self) -> None:
        self.succeeded = _RaisingSignal()
        self.failed = _RaisingSignal()


class _RaisingSignal:
    def disconnect(self) -> None:
        raise TypeError("no connections to disconnect")


class _RaisingWorker:
    def __init__(self) -> None:
        self.signals = _RaisingSignals()


def test_adr593_i1_preview_disconnect_type_error_is_swallowed() -> None:
    adapter, gateway, _, pool = _build_adapter()
    gateway.load_lexicon.return_value = SimpleNamespace(mode="fixed", groups=[["x"]])
    previews: list[str] = []
    adapter.trainerPreviewLoaded.connect(previews.append)
    adapter._preview_active_worker = _RaisingWorker()

    # 旧 worker 的 disconnect 抛 TypeError：不得中断新预览
    adapter.loadTrainerPreview("t1")

    assert len(pool.started_workers) == 1
    pool.started_workers[0].run()
    assert previews == ["x"]
