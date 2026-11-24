"""ADR-459（I15a）：字符统计同步入口走 worker。

- 适配器 30 个同步入口经 QThreadPool：GUI 线程只做无服务守卫与
  派发，服务调用 + 文件读写在 worker 线程；成功 / 失败信号在主
  线程发出，QML 的 busy 标志由信号清。
- 同名方法在飞时新调用直接发失败信号，不排队、不并发。
- 服务层缓存读写加 RLock：GUI 线程 accumulate 与 worker 线程
  flush 并发不再撕裂缓存、不抛 RuntimeError。
- 桥接 16 个对话框槽返回 bool：选中文件派发即 True，取消 /
  未选文件即 False，QML 据此决定 busy 标志由信号清还是立即清。
"""

import threading
import time
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QThreadPool
from PySide6.QtGui import QGuiApplication

from src.backend.application.gateways.score_gateway import ScoreGateway
from src.backend.application.session_context import TypingSessionContext
from src.backend.application.usecases.load_text_usecase import LoadTextUseCase
from src.backend.config.runtime_config import RuntimeConfig
from src.backend.domain.services.char_stats_service import CharStatsService
from src.backend.domain.services.typing_service import TypingService
from src.backend.integration.sqlite_char_stats_repository import (
    SqliteCharStatsRepository,
)
from src.backend.integration.noop_char_stats_repository import (
    NoopCharStatsRepository,
)
from src.backend.models.dto.fetched_text import FetchedText
from src.backend.presentation.adapters.char_stats_adapter import CharStatsAdapter
from src.backend.presentation.adapters.text_adapter import TextAdapter
from src.backend.presentation.adapters.typing_adapter import TypingAdapter
from src.backend.presentation.bridge import Bridge
from tests.sync_thread_pool import SyncThreadPool


def _ensure_app() -> QGuiApplication:
    # 必须是 QGuiApplication 而非 QCoreApplication：纯 QCoreApplication
    # 下 QGuiApplication.clipboard() 返回非空但 setText() 会段错误
    # （offscreen 平台无 core 应用的剪贴板集成），而本文件在全量中按
    # 字母序最先跑，会毒化后继测试的单例应用（实测 wenlai 剪贴板测试
    # 在本文件之后必崩）。已有实例时沿用（不重复创建）。
    app = QGuiApplication.instance()
    if app is None:
        app = QGuiApplication(["test"])
    return app


def _spin_event_loop(
    app: QGuiApplication,
    timeout_s: float = 5.0,
    done=None,
) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if done is not None and done():
            return
        app.processEvents()
        time.sleep(0.005)


def _service(tmp_path: Path, name: str) -> CharStatsService:
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / name))
    return CharStatsService(repository=repo)


def _seed(service: CharStatsService) -> None:
    service.accumulate("的", 300.0, False)
    service.accumulate("的", 200.0, False)
    service.accumulate("是", 400.0, True)
    service.flush()


def _blocking_export(
    service: CharStatsService,
    entered: threading.Event,
    release: threading.Event,
):
    """把 service.export_snapshot 换成可控阻塞版（测异步与在飞守卫）。"""
    orig = service.export_snapshot

    def _blocked():
        entered.set()
        assert release.wait(timeout=5.0), "worker 未在 5 秒内被放行"
        return orig()

    service.export_snapshot = _blocked  # type: ignore[method-assign]


def _real_pool_adapter(tmp_path: Path) -> tuple[CharStatsAdapter, QThreadPool]:
    """带真实隔离线程池的适配器（不用全局池，避免与别的测试互相干扰）。"""
    service = _service(tmp_path, "a.db")
    _seed(service)
    adapter = CharStatsAdapter(char_stats_service=service)
    pool = QThreadPool()
    adapter._thread_pool = pool
    return adapter, pool


def test_export_snapshot_runs_on_worker_thread_and_signals_on_main(
    tmp_path: Path,
) -> None:
    """导出在 worker 线程跑：调用返回时 worker 仍被挡住，信号未发、文件未写。"""
    app = _ensure_app()
    adapter, pool = _real_pool_adapter(tmp_path)
    service = adapter._char_stats_service
    assert service is not None
    entered = threading.Event()
    release = threading.Event()
    _blocking_export(service, entered, release)
    worker_threads: list[int] = []
    orig_run = service.export_snapshot
    # 记录真正执行导出的线程（_blocking_export 包装后再包一层）。
    service.export_snapshot = lambda: (  # type: ignore[method-assign]
        worker_threads.append(threading.get_ident()),
        orig_run(),
    )[1]

    exported: list[dict] = []
    adapter.charStatsSyncExported.connect(exported.append)
    out = tmp_path / "snapshot.json"
    adapter.exportSnapshot(str(out))
    assert entered.wait(timeout=5.0), "worker 未在 5 秒内开始执行"
    assert exported == []
    assert not out.exists()

    release.set()
    _spin_event_loop(app, done=lambda: len(exported) == 1)
    pool.waitForDone()
    app.processEvents()

    assert len(exported) == 1
    assert exported[0]["kind"] == "full"
    assert exported[0]["path"] == str(out)
    assert out.exists()
    assert worker_threads
    assert worker_threads[0] != threading.get_ident()


def test_second_same_method_call_fails_immediately_while_inflight(
    tmp_path: Path,
) -> None:
    """同名方法在飞时新调用直接发失败，不排队；第一单完成后守卫清零。"""
    app = _ensure_app()
    adapter, pool = _real_pool_adapter(tmp_path)
    service = adapter._char_stats_service
    assert service is not None
    entered = threading.Event()
    release = threading.Event()
    _blocking_export(service, entered, release)

    exported: list[dict] = []
    failed: list[str] = []
    adapter.charStatsSyncExported.connect(exported.append)
    adapter.charStatsSyncExportFailed.connect(failed.append)
    out = tmp_path / "snapshot.json"
    adapter.exportSnapshot(str(out))
    assert entered.wait(timeout=5.0), "worker 未在 5 秒内开始执行"
    adapter.exportSnapshot(str(out))
    # 第二次同名调用在派发处直接发失败，不等 worker。
    assert failed == ["已有相同操作进行中，请稍候"]
    assert exported == []

    release.set()
    _spin_event_loop(app, done=lambda: len(exported) == 1)
    pool.waitForDone()
    app.processEvents()

    assert len(exported) == 1
    assert failed == ["已有相同操作进行中，请稍候"]
    assert adapter._inflight_methods == set()


def test_service_lock_accumulate_vs_flush_race(tmp_path: Path) -> None:
    """GUI 线程 accumulate 与 worker 线程 flush 并发：不撕裂缓存、不抛错。"""
    service = _service(tmp_path, "c.db")
    chars = ["的", "是", "我", "你"]
    rounds = 50
    errors: list[BaseException] = []

    def _accumulate(char: str) -> None:
        try:
            for _ in range(rounds):
                service.accumulate(char, 100.0, False)
        except BaseException as exc:  # noqa: BLE001 - 跨线程收错后主线程断言
            errors.append(exc)

    def _flush() -> None:
        try:
            for _ in range(rounds):
                service.flush()
        except BaseException as exc:  # noqa: BLE001 - 跨线程收错后主线程断言
            errors.append(exc)

    threads = [threading.Thread(target=_accumulate, args=(c,)) for c in chars]
    threads.append(threading.Thread(target=_flush))
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    assert not errors

    service.flush()
    rows = service.get_all()
    for char in chars:
        assert rows[char].char_count == rounds
        assert rows[char].total_ms == rounds * 100.0


class _FakeFileDialog:
    """替代 QFileDialog：exec 返回值与选文件由类属性控制。"""

    accepted = True
    files: list[str] = []
    selected: list[str] = []

    class AcceptMode:
        AcceptSave = 0

    class FileMode:
        ExistingFile = 0
        ExistingFiles = 1

    def setAcceptMode(self, *_args) -> None:
        pass

    def setDefaultSuffix(self, *_args) -> None:
        pass

    def setNameFilter(self, *_args) -> None:
        pass

    def setWindowTitle(self, *_args) -> None:
        pass

    def selectFile(self, *_args) -> None:
        pass

    def setFileMode(self, *_args) -> None:
        pass

    def exec(self) -> int:
        return 1 if type(self).accepted else 0

    def selectedFiles(self) -> list[str]:
        return list(type(self).files)


def _make_bridge(tmp_path: Path) -> Bridge:
    """最小真实 Bridge：打字 / 文本适配器真实，字符统计走同步池。"""
    runtime_config = RuntimeConfig(_config_path=str(tmp_path / "config.json"))
    char_stats_service = CharStatsService(repository=NoopCharStatsRepository())
    typing_service = TypingService(char_stats_service=char_stats_service)
    typing_adapter = TypingAdapter(
        typing_service=typing_service,
        score_gateway=MagicMock(spec=ScoreGateway),
        session_context=TypingSessionContext(),
    )
    text_gateway = MagicMock()
    text_gateway.plan_load.return_value = None
    text_gateway.load_from_plan.return_value = (
        True,
        FetchedText(content="", text_id=0, title=""),
        "",
    )
    text_adapter = TextAdapter(
        runtime_config=runtime_config,
        load_text_usecase=LoadTextUseCase(
            text_gateway=text_gateway,
            clipboard_reader=MagicMock(),
        ),
        local_text_loader=MagicMock(),
    )
    char_stats_adapter = CharStatsAdapter(char_stats_service=char_stats_service)
    char_stats_adapter._thread_pool = SyncThreadPool()
    return Bridge(
        typing_adapter=typing_adapter,
        text_adapter=text_adapter,
        char_stats_adapter=char_stats_adapter,
        key_listener=None,
    )


@pytest.fixture(autouse=True)
def _fake_dialog(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr("PySide6.QtWidgets.QFileDialog", _FakeFileDialog)
    _FakeFileDialog.accepted = True
    _FakeFileDialog.files = []
    yield
    _FakeFileDialog.accepted = True
    _FakeFileDialog.files = []


def test_bridge_dialog_slot_returns_true_when_dispatched(
    tmp_path: Path,
) -> None:
    """对话框确认选文件：槽返回 True，且适配器已派发（同步池内即完成）。"""
    _ensure_app()
    bridge = _make_bridge(tmp_path)
    out = tmp_path / "snapshot.json"
    _FakeFileDialog.accepted = True
    _FakeFileDialog.files = [str(out)]
    exported: list[dict] = []
    bridge._char_stats_adapter.charStatsSyncExported.connect(exported.append)
    assert bridge.exportCharStatsSnapshot(False) is True
    assert out.exists()
    assert len(exported) == 1


def test_bridge_dialog_slot_returns_false_when_cancelled(
    tmp_path: Path,
) -> None:
    """对话框取消：槽返回 False，不调适配器、不发信号、不写文件。"""
    _ensure_app()
    bridge = _make_bridge(tmp_path)
    out = tmp_path / "snapshot.json"
    _FakeFileDialog.accepted = False
    _FakeFileDialog.files = [str(out)]
    exported: list[dict] = []
    failed: list[str] = []
    bridge._char_stats_adapter.charStatsSyncExported.connect(exported.append)
    bridge._char_stats_adapter.charStatsSyncExportFailed.connect(failed.append)
    assert bridge.exportCharStatsSnapshot(False) is False
    assert not out.exists()
    assert exported == []
    assert failed == []


def test_bridge_dialog_slot_returns_false_when_no_file_selected(
    tmp_path: Path,
) -> None:
    """对话框确认但未选文件：槽返回 False，不调适配器。"""
    _ensure_app()
    bridge = _make_bridge(tmp_path)
    _FakeFileDialog.accepted = True
    _FakeFileDialog.files = []
    exported: list[dict] = []
    bridge._char_stats_adapter.charStatsSyncExported.connect(exported.append)
    assert bridge.exportCharStatsSnapshot(False) is False
    assert exported == []
