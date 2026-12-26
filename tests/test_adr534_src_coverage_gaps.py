"""ADR-534：`src/` 三处 99% 模块剩余分支盲区目标测试收口。

收口对象（ADR-533 实测表 `hidden_files/coverage_adr533_src.txt` 遗留的三处 99%）：
- `src/backend/ott_sdk/pipeline.py` 152-153 行：`normalize_request_body`
  的 `json.dumps` 抛 `TypeError` / `ValueError` 后 `return None` 从未走过；
- `src/backend/domain/services/char_stats_sync.py` 164 行：
  `snapshot_from_dict` 里 `errorCharCount` 非法（非 int / 负数）校验从未触发；
- `src/backend/workers/base_worker.py` 112->exit 分支：
  `_WorkerLifetimeManager.release_pending` 收到未登记 worker_id 时
  `worker is None` 直接返回的弧从未走过。

生产代码一字未动，QML 一字未动；只加测试锁定既有口径。
"""

import json
import time

import pytest
from PySide6.QtCore import QCoreApplication

from src.backend.domain.services.char_stats_sync import (
    snapshot_from_dict,
    snapshot_to_dict,
)
from src.backend.models.entity.char_stat import CharStat
from src.backend.ott_sdk.pipeline import normalize_request_body
from src.backend.workers.base_worker import BaseWorker, _WorkerLifetimeManager


# ---------------------------------------------------------------------------
# pipeline.normalize_request_body：json.dumps 抛错分支（152-153 行）
# ---------------------------------------------------------------------------


def test_body_dict_with_unserializable_value_returns_none():
    # dict 形态进 json.dumps 分支，值含 object() 抛 TypeError → None。
    assert normalize_request_body({"a": object()}) is None


def test_body_list_with_unserializable_value_returns_none():
    assert normalize_request_body([object()]) is None


def test_body_circular_dict_returns_none():
    # 循环引用抛 ValueError（Circular reference detected）→ None。
    circular: dict = {}
    circular["self"] = circular
    assert normalize_request_body(circular) is None


def test_body_serializable_dict_still_dumps():
    # 对照：可序列化 dict 仍走正常 dumps 路径，不受 except 分支影响。
    assert normalize_request_body({"a": 1}) == json.dumps({"a": 1}, ensure_ascii=False)


# ---------------------------------------------------------------------------
# char_stats_sync.snapshot_from_dict：errorCharCount 非法（164 行）
# ---------------------------------------------------------------------------


def _valid_payload() -> dict:
    stat = CharStat(
        char="的",
        char_count=10,
        error_char_count=2,
        total_ms=5000.0,
        min_ms=100.0,
        max_ms=900.0,
        last_seen="2026-10-31 20:00:00",
    )
    return snapshot_to_dict([stat])


@pytest.mark.parametrize(
    "bad_value",
    [-1, True, "2", 2.5],
)
def test_invalid_error_char_count_rejected(bad_value):
    # charCount=10 合法，唯 errorCharCount 非法 → 164 行 ValueError。
    # -1 走 `error_count < 0`；True / "2" / 2.5 走 `not _is_int(...)`。
    payload = _valid_payload()
    payload["entries"][0]["errorCharCount"] = bad_value
    with pytest.raises(ValueError, match="invalid errorCharCount"):
        snapshot_from_dict(payload)


def test_error_char_count_equal_to_char_count_accepted():
    # 对照：errorCharCount == charCount 合法（不超过），不触发 164/167 行。
    payload = _valid_payload()
    payload["entries"][0]["errorCharCount"] = 10
    assert snapshot_from_dict(payload)[0].error_char_count == 10


# ---------------------------------------------------------------------------
# base_worker._WorkerLifetimeManager.release_pending：未知 id（112->exit）
# ---------------------------------------------------------------------------


def _ensure_app() -> QCoreApplication:
    app = QCoreApplication.instance()
    if app is None:
        app = QCoreApplication(["test"])
    return app


def test_release_pending_unknown_id_is_noop():
    # 未登记 id：pop 得 None，`if worker is not None` 走 False 弧直接返回；
    # release_from_main_thread 绝不被调用（spy 锁定，删守卫即被抓）。
    _ensure_app()
    manager = _WorkerLifetimeManager()
    calls: list = []
    manager.release_from_main_thread = calls.append
    manager.release_pending(987654321)
    assert calls == []
    assert manager._pending_releases == {}


def test_release_pending_known_id_calls_release_once():
    # 已登记 id：pop 得 worker，走 True 弧调 release_from_main_thread 一次。
    _ensure_app()
    manager = _WorkerLifetimeManager()
    worker = BaseWorker(lambda: None)
    manager._pending_releases[id(worker)] = worker
    calls: list = []
    manager.release_from_main_thread = calls.append
    manager.release_pending(id(worker))
    assert calls == [worker]
    assert manager._pending_releases == {}


def test_defer_release_end_to_end_releases_worker():
    # 正向端到端：retain → defer_release → 事件循环触发 QTimer →
    # release_pending → worker 从管理表中移除。
    app = _ensure_app()
    manager = _WorkerLifetimeManager()
    worker = BaseWorker(lambda: None)
    manager.retain(worker)
    assert id(worker) in manager._workers_by_id
    manager.defer_release(worker)
    assert id(worker) in manager._pending_releases
    deadline = time.monotonic() + 5.0
    while id(worker) in manager._pending_releases and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.005)
    assert id(worker) not in manager._pending_releases
    assert id(worker) not in manager._workers_by_id
    assert id(worker) not in manager._proxies_by_id
