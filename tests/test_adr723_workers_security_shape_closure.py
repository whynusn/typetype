"""ADR-723: workers + security 直达面形状收口。

探针实证：error_prefix 容器 str() 冒充 / 十万字回显；release 抛错
跳过 deleteLater、双重 release 重复回调；retain/start 先登记后崩
泄漏驻留；UpdateWorker interval 毒化裸崩 / 强转、force="false"
绕节流、version 十万字回显；弱字 worker 参数毒化派发、weights
别名；TextLoadWorker success="false" 冒充成功；AiTextWorker 非
str chunk 进信号；SecureStorage 身份 / token 零校验直达 keyring、
回包非 str 透传、坏输入误标 unavailable、十万字异常驻留。
"""

from __future__ import annotations

import math
import time
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QObject
from PySide6.QtWidgets import QApplication

from src.backend.security import secure_storage as ss_module
from src.backend.security.secure_storage import SecureStorage
from src.backend.workers.ai_text_worker import AiTextWorker
from src.backend.workers.base_worker import (
    BaseWorker,
    WorkerReleaseProxy,
    _worker_lifetime_manager,
    retain_worker,
    start_worker,
)
from src.backend.workers.text_load_worker import TextLoadWorker
from src.backend.workers.update_worker import UpdateWorker
from src.backend.workers.weak_chars_query_worker import WeakCharsQueryWorker
from src.backend.workers.weak_practice_worker import WeakPracticeWorker
from src.backend.workers.ziti_worker import ZitiWorker

HUGE = "x" * 100_000


@pytest.fixture(scope="module", autouse=True)
def _app():
    return QApplication.instance() or QApplication([])


def _run(worker):
    out: dict[str, list] = {}
    for name in ("succeeded", "failed", "finished"):
        if hasattr(worker.signals, name):
            getattr(worker.signals, name).connect(
                lambda *a, n=name: out.setdefault(n, []).append(a)
            )
    worker.run()
    return out


# ---------------------------------------------------------------- base


@pytest.mark.parametrize("prefix", [{"a": 1}, None, 123, "", "   ", ["x"]])
def test_base_worker_poison_prefix_falls_back(prefix):
    out = _run(BaseWorker(lambda: 1 / 0, error_prefix=prefix))
    assert out["failed"][0][0].startswith("任务执行失败：")
    assert "finished" in out


def test_base_worker_huge_prefix_truncated():
    out = _run(BaseWorker(lambda: 1 / 0, error_prefix=HUGE))
    assert len(out["failed"][0][0]) <= 512 + 32


def test_base_worker_non_callable_task_fails_not_crashes():
    out = _run(BaseWorker(None))
    assert "failed" in out and "succeeded" not in out
    assert "finished" in out


def test_ziti_worker_poison_prefix_own_default():
    out = _run(ZitiWorker(task=lambda: 1 / 0, error_prefix={"a": 1}))
    assert out["failed"][0][0].startswith("字提示任务失败：")


def test_release_proxy_idempotent_and_error_safe():
    owner = QObject()
    calls = []
    proxy = WorkerReleaseProxy(owner, "W", lambda w: calls.append(w))
    proxy.release()
    proxy.release()
    assert calls == ["W"]

    def boom(_w):
        raise RuntimeError("boom")

    proxy2 = WorkerReleaseProxy(owner, "W", boom)
    proxy2.release()  # 不抛、不跳过 deleteLater（幂等标记已置）
    proxy2.release()
    assert proxy2._released is True


def test_release_proxy_poison_owner_and_release():
    proxy = WorkerReleaseProxy({"not": "qobject"}, "W", None)
    proxy.release()
    proxy.release()


@pytest.mark.parametrize("bad", [None, {}, [], "w", 123])
def test_retain_worker_poison_not_resident(bad):
    manager = _worker_lifetime_manager()
    before = (len(manager._workers_by_id), len(manager._proxies_by_id))
    assert retain_worker(bad) is False
    assert (len(manager._workers_by_id), len(manager._proxies_by_id)) == before


def test_retain_worker_duplicate_single_proxy():
    manager = _worker_lifetime_manager()
    worker = BaseWorker(lambda: 1)
    try:
        assert retain_worker(worker) is True
        proxy = manager._proxies_by_id[id(worker)]
        assert retain_worker(worker) is True
        assert manager._proxies_by_id[id(worker)] is proxy
    finally:
        manager.release_from_main_thread(worker)


def test_start_worker_pool_none_no_leak():
    manager = _worker_lifetime_manager()
    worker = BaseWorker(lambda: 1)
    assert start_worker(None, worker) is False
    assert id(worker) not in manager._workers_by_id


def test_start_worker_start_raises_rolls_back():
    manager = _worker_lifetime_manager()
    worker = BaseWorker(lambda: 1)

    class Pool:
        def start(self, _w):
            raise RuntimeError("pool down")

    assert start_worker(Pool(), worker) is False
    assert id(worker) not in manager._workers_by_id
    assert id(worker) not in manager._proxies_by_id


def test_start_worker_poison_worker_rejected():
    started = []

    class Pool:
        def start(self, w):
            started.append(w)

    assert start_worker(Pool(), None) is False
    assert started == []


def test_start_worker_happy_path_retains():
    manager = _worker_lifetime_manager()
    worker = BaseWorker(lambda: 1)
    started = []

    class Pool:
        def start(self, w):
            started.append(w)

    try:
        assert start_worker(Pool(), worker) is True
        assert started == [worker]
        assert id(worker) in manager._workers_by_id
    finally:
        manager.release_from_main_thread(worker)


def test_manager_defer_unregistered_and_poison_id():
    manager = _worker_lifetime_manager()
    manager.defer_release(None)
    assert id(None) not in manager._pending_releases
    manager.release_pending(["unhashable"])  # 不裸崩
    manager.release_pending(True)


# ---------------------------------------------------------------- ai


@pytest.mark.parametrize("chunk", [{"a": 1}, None, 123, ["x"], b"bytes", ""])
def test_ai_worker_non_str_chunk_dropped(chunk):
    worker = AiTextWorker(lambda on_chunk: None)
    got = []
    worker.signals.chunk.connect(got.append)
    worker._on_chunk(chunk)
    assert got == []


def test_ai_worker_chunk_bounded_and_prefix_cleaned():
    worker = AiTextWorker(lambda on_chunk: None, error_prefix=HUGE)
    got = []
    worker.signals.chunk.connect(got.append)
    worker._on_chunk(HUGE + "y")
    assert len(got[0]) == 100_000
    assert len(worker._error_prefix) == 512


def test_ai_worker_non_callable_task_fails():
    worker = AiTextWorker(None, error_prefix={"a": 1})
    out = _run(worker)
    assert out["failed"][0][0].startswith("AI 生成文本失败：")


# ---------------------------------------------------------------- update


class _Checker:
    def __init__(self, info=None, exc=None):
        self.info, self.exc, self.calls = info, exc, 0

    def check_for_update(self):
        self.calls += 1
        if self.exc:
            raise self.exc
        return self.info


@pytest.fixture(autouse=True)
def _reset_throttle():
    UpdateWorker.last_check_at = 0.0
    yield
    UpdateWorker.last_check_at = 0.0


@pytest.mark.parametrize(
    "value,expected",
    [
        ("abc", 24),
        ("5", 24),
        (math.nan, 24),
        (math.inf, 24),
        ({}, 24),
        (None, 24),
        (True, 24),
        (2.5, 24),
        (10**30, 24 * 366),
        (0, 24),
        (-3, 24),
        (1, 1),
        (48, 48),
        (48.0, 48),
    ],
)
def test_update_interval_cleaned(value, expected):
    assert (
        UpdateWorker(_Checker(), check_interval_hours=value)._check_interval_hours
        == expected
    )


def test_update_force_false_string_no_bypass_no_error():
    UpdateWorker.last_check_at = time.monotonic()
    checker = _Checker(exc=RuntimeError("net down"))
    worker = UpdateWorker(checker, force="false")
    assert worker._force is False
    out = []
    worker.signals.checkFinished.connect(lambda *a: out.append(a))
    worker.run()
    assert checker.calls == 0  # 节流跳过
    assert out == [(False, "", "")]


def test_update_failed_check_does_not_stamp():
    UpdateWorker.last_check_at = time.monotonic() - 25 * 3600
    before = UpdateWorker.last_check_at
    worker = UpdateWorker(_Checker(exc=RuntimeError("net down")))
    worker.run()
    assert UpdateWorker.last_check_at == before
    # 下次自动检查仍真查（不被失败节流）
    checker2 = _Checker(info=None)
    UpdateWorker(checker2).run()
    assert checker2.calls == 1
    assert UpdateWorker.last_check_at > before


@pytest.mark.parametrize("version", [HUGE, {"v": 1}, None, "", 123])
def test_update_poison_version_rejected_no_info_no_stamp(version):
    UpdateWorker.last_check_at = time.monotonic() - 25 * 3600
    before = UpdateWorker.last_check_at
    worker = UpdateWorker(_Checker(info=SimpleNamespace(version=version)), force=True)
    finished, infos = [], []
    worker.signals.checkFinished.connect(lambda *a: finished.append(a))
    worker.signals.infoReady.connect(infos.append)
    worker.run()
    assert finished[0][0] is False
    assert len(finished[0][1]) <= 128
    assert infos == []
    assert UpdateWorker.last_check_at == before


def test_update_valid_version_emitted():
    worker = UpdateWorker(_Checker(info=SimpleNamespace(version="2.0.1")), force=True)
    finished = []
    worker.signals.checkFinished.connect(lambda *a: finished.append(a))
    worker.run()
    assert finished == [(True, "2.0.1", "")]


def test_update_poison_checker_and_stamp():
    UpdateWorker.last_check_at = "poison"
    worker = UpdateWorker(None, force=False)
    finished = []
    worker.signals.checkFinished.connect(lambda *a: finished.append(a))
    worker.run()  # 不裸崩，自动失败静默
    assert finished == [(False, "", "")]


# ---------------------------------------------------------------- weak


def test_weak_chars_params_cleaned_and_weights_copied():
    seen = {}

    class Svc:
        def get_weakest_chars(self, n, mode, weights):
            seen.update(n=n, mode=mode, weights=weights)
            return [SimpleNamespace(to_dict=lambda: {"char": "甲"})]

    weights = {"error_rate": 1, "bad": "x", "huge": HUGE, 1: 2}
    worker = WeakCharsQueryWorker(Svc(), n="5", sort_mode=None, weights=weights)
    weights["error_rate"] = 99
    weights["new"] = 1
    out = _run(worker)
    assert seen == {"n": 10, "mode": "error_rate", "weights": {"error_rate": 1.0}}
    assert out["succeeded"][0][0] == [{"char": "甲"}]


@pytest.mark.parametrize("stats", [{"a": 1}, "abc", None, 123])
def test_weak_chars_poison_result_fails(stats):
    svc = SimpleNamespace(get_weakest_chars=lambda *a: stats)
    out = _run(WeakCharsQueryWorker(svc))
    assert "failed" in out and "succeeded" not in out


def test_weak_chars_poison_row_fails():
    svc = SimpleNamespace(
        get_weakest_chars=lambda *a: [SimpleNamespace(to_dict=lambda: "nope")]
    )
    out = _run(WeakCharsQueryWorker(svc))
    assert "failed" in out


def test_weak_practice_params_cleaned_and_weights_copied():
    seen = {}

    class UseCase:
        def generate(self, **kwargs):
            seen.update(kwargs)
            return SimpleNamespace(to_dict=lambda: {"text": "甲"})

    weights = {"error_rate": 2}
    worker = WeakPracticeWorker(
        UseCase(),
        n=True,
        sort_mode=["x"],
        weights=weights,
        repetitions_per_char="5",
        line_length=10**30,
        seed={"s": 1},
        weighted_repetitions="false",
    )
    weights["error_rate"] = 99
    out = _run(worker)
    assert seen == {
        "n": 10,
        "sort_mode": "error_rate",
        "weights": {"error_rate": 2.0},
        "repetitions_per_char": 5,
        "line_length": 10_000,
        "seed": None,
        "weighted_repetitions": False,
    }
    assert out["succeeded"][0][0] == {"text": "甲"}


def test_weak_practice_poison_result_fails():
    usecase = SimpleNamespace(
        generate=lambda **kw: SimpleNamespace(to_dict=lambda: ["nope"])
    )
    out = _run(WeakPracticeWorker(usecase))
    assert "failed" in out and "succeeded" not in out


# ---------------------------------------------------------------- text load


@pytest.mark.parametrize("success", ["false", "true", 1, [], {"ok": 1}])
def test_text_load_fake_success_rejected(success):
    result = SimpleNamespace(success=success, error_message="源不可用")
    usecase = SimpleNamespace(load=lambda plan: result)
    out = _run(TextLoadWorker(usecase, plan=None))
    assert "failed" in out and "succeeded" not in out


def test_text_load_poison_error_message_bounded():
    result = SimpleNamespace(success=False, error_message=HUGE)
    usecase = SimpleNamespace(load=lambda plan: result)
    out = _run(TextLoadWorker(usecase, plan=None))
    assert len(out["failed"][0][0]) <= 512 + 32


def test_text_load_non_object_result_fails():
    usecase = SimpleNamespace(load=lambda plan: None)
    out = _run(TextLoadWorker(usecase, plan=None))
    assert "failed" in out


# ---------------------------------------------------------------- security


@pytest.fixture(autouse=True)
def _reset_storage():
    SecureStorage._probed = True
    SecureStorage._unavailable_reason = None
    yield
    SecureStorage._probed = False
    SecureStorage._unavailable_reason = None


def _patch_keyring(monkeypatch, **funcs):
    calls = []
    for name, fn in funcs.items():

        def wrap(*args, _fn=fn, _name=name):
            calls.append((_name, args))
            return _fn(*args)

        monkeypatch.setattr(ss_module.keyring, name, wrap)
    return calls


@pytest.mark.parametrize(
    "user_id,token",
    [
        ({"u": 1}, "tok"),
        (None, "tok"),
        ("", "tok"),
        (["u"], "tok"),
        ("u" * 513, "tok"),
        ("u\x00x", "tok"),
        ("u", {"t": 1}),
        ("u", None),
        ("u", ""),
        ("u", HUGE),
        ("u", "t\x00x"),
    ],
)
def test_save_jwt_poison_never_reaches_keyring(monkeypatch, user_id, token):
    calls = _patch_keyring(monkeypatch, set_password=lambda *a: None)
    assert SecureStorage.save_jwt(user_id, token) is False
    assert calls == []
    assert SecureStorage.is_available() is True  # 不误标不可用


@pytest.mark.parametrize("user_id", [{"u": 1}, None, "", ["u"], HUGE])
def test_get_delete_jwt_poison_never_reaches_keyring(monkeypatch, user_id):
    calls = _patch_keyring(
        monkeypatch,
        get_password=lambda *a: "tok",
        delete_password=lambda *a: None,
    )
    assert SecureStorage.get_jwt(user_id) is None
    assert SecureStorage.delete_jwt(user_id) is False
    assert calls == []
    assert SecureStorage.is_available() is True


@pytest.mark.parametrize("value", [{"not": "str"}, 123, "", HUGE, ["t"]])
def test_get_jwt_poison_backend_return_not_passed(monkeypatch, value):
    _patch_keyring(monkeypatch, get_password=lambda *a: value)
    assert SecureStorage.get_jwt("u") is None


def test_get_jwt_valid_and_missing(monkeypatch):
    _patch_keyring(monkeypatch, get_password=lambda *a: "tok-1")
    assert SecureStorage.get_jwt("u") == "tok-1"
    _patch_keyring(monkeypatch, get_password=lambda *a: None)
    assert SecureStorage.get_jwt("u") is None


def test_backend_type_error_not_marked_unavailable(monkeypatch):
    def boom(*_a):
        raise TypeError(HUGE)

    _patch_keyring(monkeypatch, set_password=boom)
    assert SecureStorage.save_jwt("u", "tok") is False
    assert SecureStorage.is_available() is True
    assert SecureStorage.unavailable_reason() is None


def test_backend_error_reason_bounded(monkeypatch):
    def boom(*_a):
        raise RuntimeError(HUGE)

    _patch_keyring(monkeypatch, set_password=boom)
    assert SecureStorage.save_jwt("u", "tok") is False
    assert SecureStorage.is_available() is False
    assert len(SecureStorage.unavailable_reason()) <= 512


def test_probe_error_reason_bounded(monkeypatch):
    SecureStorage._probed = False

    def boom():
        raise RuntimeError(HUGE)

    monkeypatch.setattr(ss_module.keyring, "get_keyring", boom)
    assert SecureStorage.is_available() is False
    assert len(SecureStorage.unavailable_reason()) <= 512


def test_poison_resident_reason_self_heals():
    SecureStorage._unavailable_reason = HUGE
    assert len(SecureStorage.unavailable_reason()) <= 512
    SecureStorage._unavailable_reason = {"poison": 1}
    assert SecureStorage.is_available() is True
    assert SecureStorage.unavailable_reason() is None
