"""ADR-675: 后台任务在途/失败真相收口。

探针（改前）：flush_async 先清脏后 submit，submit 抛错或任务
在途时击键永久丢失、导出漏行；entries 是 _cache 可变别名，
提交后击键改写已提交快照；_flush_daily 先 clear 后 add，
落库失败日行丢失而累计已写；刷新去重锁 release/pop 两步
非原子可被交错击穿，submit 失败锁登记残留毒化该 key；
scheduled_tick 无在途去重同源排队多份；source_status
update 无锁 RMW 并发互相覆盖；RefreshScheduler 建定时器
失败 _running 不回滚、start 永久 no-op。
"""

from __future__ import annotations

import threading
from datetime import datetime
from unittest.mock import MagicMock

import httpx
import pytest

from src.backend.application.services.snapshot_catalog_service import (
    SnapshotCatalogService,
)
from src.backend.config.runtime_config import OttConfig
from src.backend.domain.services.char_stats_service import CharStatsService
from src.backend.integration.ott_cached_fetcher import OttCachedFetcher
from src.backend.integration.refresh_scheduler import RefreshScheduler
from src.backend.integration.source_status_store import SourceStatusStore
from src.backend.integration.sqlite_char_stats_repository import (
    SqliteCharStatsRepository,
)
from src.backend.utils.inflight import InflightKeys


def _today() -> str:
    return datetime.now().strftime("%Y-%m-%d")


class _QueueExecutor:
    """只排队不执行的执行器（任务在途未跑）。"""

    def __init__(self):
        self.submitted: list = []

    def submit(self, fn):
        self.submitted.append(fn)

    def run_all(self):
        tasks, self.submitted = self.submitted, []
        for fn in tasks:
            fn()


class _BoomExecutor:
    def submit(self, fn):
        raise RuntimeError("pool dead")


def _service(tmp_path, executor=None) -> CharStatsService:
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / "stats.db"))
    return CharStatsService(repository=repo, async_executor=executor)


def _daily_count(service) -> int:
    rows = service._daily_repo.get_daily_range(_today(), _today())
    return rows[0].char_count if rows else 0


# A. CharStats 在途批次


def test_a1_submit_failure_restores_dirty_and_flush_persists(tmp_path):
    service = _service(tmp_path, executor=_BoomExecutor())
    service.accumulate("的", 100.0, False)
    service.flush_async()  # 不穿透，数据回脏
    assert service._repo.get("的") is None
    service.flush()  # 关机路径重试成功
    assert service._repo.get("的").char_count == 1
    assert _daily_count(service) == 1


def test_a2_queued_batch_export_does_not_miss_rows(tmp_path):
    executor = _QueueExecutor()
    service = _service(tmp_path, executor=executor)
    service.accumulate("的", 100.0, False)
    service.flush_async()
    snapshot = service.export_snapshot()  # 同步认领在途批次
    assert snapshot["entries"][0]["charCount"] == 1
    executor.run_all()  # 队列里的任务看到已认领，跳过
    assert _daily_count(service) == 1  # 日行加法只执行一次


def test_a3_snapshot_is_copy_not_alias(tmp_path):
    executor = _QueueExecutor()
    service = _service(tmp_path, executor=executor)
    service.accumulate("的", 100.0, False)
    service.accumulate("的", 100.0, False)
    service.flush_async()
    service.accumulate("的", 100.0, False)  # 提交后击键
    executor.run_all()
    assert service._repo.get("的").char_count == 2  # 提交时刻快照
    service.flush()
    assert service._repo.get("的").char_count == 3
    assert _daily_count(service) == 3


def test_a4_worker_daily_failure_restores_and_retries(tmp_path, monkeypatch):
    executor = _QueueExecutor()
    service = _service(tmp_path, executor=executor)
    service.accumulate("的", 100.0, False)
    service.flush_async()
    real_add = service._daily_repo.add_daily_batch
    monkeypatch.setattr(
        service._daily_repo,
        "add_daily_batch",
        MagicMock(side_effect=OSError("disk full")),
    )
    executor.run_all()  # 累计已写、日行失败回脏
    assert _daily_count(service) == 0
    monkeypatch.setattr(service._daily_repo, "add_daily_batch", real_add)
    service.flush()
    assert _daily_count(service) == 1
    assert service._repo.get("的").char_count == 1


def test_a5_sync_flush_daily_failure_keeps_pending(tmp_path, monkeypatch):
    service = _service(tmp_path)
    service.accumulate("的", 100.0, False)
    real_add = service._daily_repo.add_daily_batch
    monkeypatch.setattr(
        service._daily_repo,
        "add_daily_batch",
        MagicMock(side_effect=OSError("disk full")),
    )
    with pytest.raises(OSError):
        service.flush()
    assert service._daily_pending != {}
    monkeypatch.setattr(service._daily_repo, "add_daily_batch", real_add)
    service.flush()
    assert _daily_count(service) == 1


def test_a6_flush_waits_for_running_batch(tmp_path, monkeypatch):
    service = _service(tmp_path, executor=_QueueExecutor())
    service.accumulate("的", 100.0, False)
    service.flush_async()
    batch = service._inflight_batches[0]
    started = threading.Event()
    release = threading.Event()
    real_save = service._repo.save_batch

    def blocking_save(entries):
        started.set()
        assert release.wait(timeout=5)
        real_save(entries)

    monkeypatch.setattr(service._repo, "save_batch", blocking_save)
    worker = threading.Thread(target=service._execute_batch, args=(batch,))
    worker.start()
    assert started.wait(timeout=5)
    result: list = []
    flusher = threading.Thread(target=lambda: result.append(service.export_snapshot()))
    flusher.start()
    flusher.join(timeout=0.3)
    assert flusher.is_alive()  # 在等 running 批次，不漏行返回
    release.set()
    worker.join(timeout=5)
    flusher.join(timeout=5)
    assert result[0]["entries"][0]["charCount"] == 1
    assert _daily_count(service) == 1


# B. InflightKeys 与刷新去重


def test_b1_inflight_keys_single_holder_under_contention():
    keys = InflightKeys()
    wins: list[int] = []
    barrier = threading.Barrier(20)

    def contend(i: int):
        barrier.wait(timeout=5)
        if keys.try_acquire("k"):
            wins.append(i)

    threads = [threading.Thread(target=contend, args=(i,)) for i in range(20)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=5)
    assert len(wins) == 1
    keys.release("k")
    assert keys.try_acquire("k") is True
    keys.release("never-held")  # 重复/未知 release 不抛错


def test_b2_fetcher_submit_failure_returns_stale_and_unpoisons(tmp_path):
    fetcher = OttCachedFetcher(
        OttConfig(cache_ttl_seconds=0),
        tmp_path / "cache",
        MagicMock(spec=httpx.Client),
        _BoomExecutor(),
    )
    fetcher.write_cache("k", {"v": 1})
    # stale 命中触发后台刷新，submit 抛错不得穿透到读路径
    assert fetcher.fetch_json_with_cache("k", "https://example.com/x.json") == {"v": 1}
    # 登记已摘除：该 key 本会话仍可再刷新
    assert "k" not in fetcher._refresh_inflight


# C. 调度在途去重与状态存储并发


def test_c1_scheduled_tick_dedupes_inflight_authority(tmp_path):
    executor = _QueueExecutor()
    store = MagicMock()
    store.due_for_refresh.return_value = [("auth", "e1")]
    federation = MagicMock()
    svc = SnapshotCatalogService(federation, store, None, async_executor=executor)
    svc.scheduled_tick(now=1000.0)
    svc.scheduled_tick(now=1060.0)  # 上一轮还在途，不重复排队
    svc.scheduled_tick(now=1120.0)
    assert len(executor.submitted) == 1
    executor.run_all()
    svc.scheduled_tick(now=1180.0)  # 完成后可再调度
    assert len(executor.submitted) == 1


def test_c2_scheduled_tick_submit_failure_unpoisons(tmp_path):
    store = MagicMock()
    store.due_for_refresh.return_value = [("auth", "e1")]
    svc = SnapshotCatalogService(
        MagicMock(), store, None, async_executor=_BoomExecutor()
    )
    svc.scheduled_tick(now=1000.0)  # 不穿透 tick
    assert "auth" not in svc._scheduled_inflight


def test_c3_source_status_concurrent_failures_all_counted(tmp_path):
    store = SourceStatusStore(tmp_path)
    barrier = threading.Barrier(20)

    def fail():
        barrier.wait(timeout=5)
        store.update("auth", state="failed", message="boom")

    threads = [threading.Thread(target=fail) for _ in range(20)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=10)
    assert store.get("auth")["consecutive_failures"] == 20


# D. RefreshScheduler _running 回滚


def test_d1_scheduler_start_failure_rolls_back_running(monkeypatch):
    scheduler = RefreshScheduler(MagicMock())
    monkeypatch.setitem(
        __import__("sys").modules,
        "PySide6.QtCore",
        MagicMock(side_effect=RuntimeError("no qt")),
    )
    # QTimer 构造抛错时降级手动 tick，且 _running 回滚可重试
    import sys

    fake = MagicMock()
    fake.QTimer.side_effect = RuntimeError("no qt")
    monkeypatch.setitem(sys.modules, "PySide6.QtCore", fake)
    scheduler.start()
    assert scheduler._running is False
    assert scheduler._timer is None
