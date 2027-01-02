"""ADR-632：更新检查手动/自动竞速与无适配器失败反馈。

自动检查在飞时点「检查更新」此前被静默丢弃，自动回包（失败静默 /
节流跳过，均与“无新版”同形）被 QML 当成手动结果误显「已是最新
版本」；无更新适配器时手动检查/下载静默返回，QML 转圈永久停留。
断言状态不断言文案（R5），兜底文案只断言非空。
"""

import time
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QObject

from src.backend.presentation.adapters.update_adapter import UpdateAdapter
from src.backend.presentation.bridge import Bridge
from src.backend.workers.update_worker import UpdateWorker


class _DummyThreadPool:
    def __init__(self):
        self.started_workers = []

    def start(self, worker):
        self.started_workers.append(worker)


@pytest.fixture(autouse=True)
def _reset_throttle():
    UpdateWorker.last_check_at = 0.0
    yield
    UpdateWorker.last_check_at = 0.0


def _build_adapter():
    checker = MagicMock()
    config = MagicMock()
    config.update.mirrors = []
    config.update.check_interval_hours = 24
    adapter = UpdateAdapter(update_checker=checker, runtime_config=config)
    adapter._thread_pool = _DummyThreadPool()
    results = []
    adapter.checkFinished.connect(
        lambda available, version, error: results.append((available, version, error))
    )
    return adapter, checker, results


def test_manual_during_auto_failure_rechecks_and_reports_error():
    adapter, checker, results = _build_adapter()
    checker.check_for_update.side_effect = RuntimeError("网络不可用")

    adapter.start_auto_check()
    adapter.check_now()  # 自动在飞时手动点击：排队，不丢弃
    assert len(adapter._thread_pool.started_workers) == 1

    adapter._thread_pool.started_workers[0].run()  # 自动回包被抑制、补跑强制检查
    assert results == []
    assert len(adapter._thread_pool.started_workers) == 2
    assert adapter._thread_pool.started_workers[1]._force is True

    adapter._thread_pool.started_workers[1].run()
    assert results == [(False, "", "网络不可用")]
    assert adapter._checking is False


def test_manual_during_throttled_auto_still_really_checks():
    adapter, checker, results = _build_adapter()
    checker.check_for_update.return_value = None
    UpdateWorker.last_check_at = time.monotonic()  # 自动检查将被节流跳过

    adapter.start_auto_check()
    adapter.check_now()
    adapter._thread_pool.started_workers[0].run()
    checker.check_for_update.assert_not_called()
    assert results == []  # 节流跳过不冒充「已是最新」

    adapter._thread_pool.started_workers[1].run()  # 强制复查真查
    checker.check_for_update.assert_called_once_with()
    assert results == [(False, "", "")]


def test_manual_during_manual_is_ignored():
    adapter, checker, results = _build_adapter()
    checker.check_for_update.return_value = None

    adapter.check_now()
    adapter.check_now()
    assert adapter._pending_manual_recheck is False
    assert len(adapter._thread_pool.started_workers) == 1

    adapter._thread_pool.started_workers[0].run()
    assert results == [(False, "", "")]
    assert len(adapter._thread_pool.started_workers) == 1


def test_auto_without_manual_click_unchanged():
    adapter, checker, results = _build_adapter()
    checker.check_for_update.side_effect = RuntimeError("网络不可用")

    adapter.start_auto_check()
    adapter._thread_pool.started_workers[0].run()

    assert results == [(False, "", "")]  # 自动失败仍静默
    assert len(adapter._thread_pool.started_workers) == 1


def test_manual_empty_exception_message_falls_back():
    adapter, checker, results = _build_adapter()
    checker.check_for_update.side_effect = RuntimeError()  # str(exc) 为空

    adapter.check_now()
    adapter._thread_pool.started_workers[0].run()

    assert len(results) == 1
    assert results[0][0] is False
    assert results[0][2] != ""  # 空 error 与无新版同形，必须兜底


def _build_bridge():
    bridge = Bridge.__new__(Bridge)
    QObject.__init__(bridge)
    bridge._update_adapter = None
    bridge._update_available = False
    bridge._update_version = ""
    return bridge


def test_bridge_check_without_adapter_reports_failure():
    bridge = _build_bridge()
    received = []
    bridge.updateCheckFinished.connect(lambda a, v, e: received.append((a, v, e)))

    bridge.checkForUpdate()

    assert len(received) == 1
    assert received[0][0] is False
    assert received[0][2] != ""  # QML 据此清转圈、显错误行


def test_bridge_download_without_adapter_reports_failure():
    bridge = _build_bridge()
    received = []
    bridge.updateStatusChanged.connect(received.append)

    bridge.downloadAndInstallUpdate("1.2.3")

    assert len(received) == 1
    assert received[0].startswith("error:")
    assert received[0][len("error:") :] != ""


def test_qml_download_error_empty_message_fallback():
    qml = (
        Path(__file__).resolve().parents[1]
        / "src"
        / "qml"
        / "settings"
        / "UpdateSection.qml"
    ).read_text(encoding="utf-8")
    assert "downloadError.length > 0" in qml
    assert "updateErrorText = status.substring(6)" not in qml
