"""ADR-461：快照三卡失败信号按卡拆分（收口 ADR-459 已知局限）。

- 适配器：导出 / 导入 / 恢复各走专用失败信号
  （charStatsSyncExportFailed / ImportFailed / RestoreFailed），
  不再共用 charStatsSyncFailed；其一失败不再提前清掉另一在飞卡
  的 busy 标志（此前导出与导入可同时在飞，共用信号时其一失败会
  清掉另一卡标志，按钮恢复可点）。预览与真实恢复共用
  RestoreFailed：两步同属恢复卡同一确认流程。
- 桥接：三路失败信号各转各的，不串卡。
- QML 侧每处理器只清本卡标志由静态契约测试
  tests/test_qml_no_labels_pass3_char_stats.py（HANDLER_FLAGS）
  锁死，本文件只锁适配器与桥接侧的信号隔离。
"""

import threading
import time
from pathlib import Path
from unittest.mock import MagicMock

from PySide6.QtCore import QThreadPool
from PySide6.QtGui import QGuiApplication

from src.backend.application.gateways.score_gateway import ScoreGateway
from src.backend.application.session_context import TypingSessionContext
from src.backend.application.usecases.load_text_usecase import LoadTextUseCase
from src.backend.config.runtime_config import RuntimeConfig
from src.backend.domain.services.char_stats_service import CharStatsService
from src.backend.domain.services.typing_service import TypingService
from src.backend.integration.noop_char_stats_repository import (
    NoopCharStatsRepository,
)
from src.backend.integration.sqlite_char_stats_repository import (
    SqliteCharStatsRepository,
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
    # 字母序最先跑，会毒化后继测试的单例应用（见 ADR-459）。
    # 已有实例时沿用（不重复创建）。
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
    """把 service.export_snapshot 换成可控阻塞版（ADR-459 同款）。"""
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
    pool.setMaxThreadCount(4)
    adapter._thread_pool = pool
    return adapter, pool


def _capture_failed(adapter) -> dict[str, list]:
    captured: dict[str, list] = {
        "export": [],
        "import": [],
        "restore": [],
    }
    adapter.charStatsSyncExportFailed.connect(captured["export"].append)
    adapter.charStatsSyncImportFailed.connect(captured["import"].append)
    adapter.charStatsSyncRestoreFailed.connect(captured["restore"].append)
    return captured


def test_import_failure_while_export_inflight_emits_only_import_failed(
    tmp_path: Path,
) -> None:
    """导出在飞时导入失败：只发 ImportFailed，不碰导出 / 恢复卡的信号。

    复现 ADR-459 已知局限的角落：旧共用信号下导入失败会清掉导出卡
    的 busy 标志（导出仍在跑，按钮却恢复可点）。
    """
    app = _ensure_app()
    adapter, pool = _real_pool_adapter(tmp_path)
    service = adapter._char_stats_service
    assert service is not None
    entered = threading.Event()
    release = threading.Event()
    _blocking_export(service, entered, release)

    exported: list[dict] = []
    failed = _capture_failed(adapter)
    adapter.charStatsSyncExported.connect(exported.append)
    out = tmp_path / "snapshot.json"
    adapter.exportSnapshot(str(out))
    assert entered.wait(timeout=5.0), "worker 未在 5 秒内开始执行"
    assert exported == []

    adapter.importSnapshot(str(tmp_path / "missing.json"))
    _spin_event_loop(app, done=lambda: len(failed["import"]) == 1)
    assert len(failed["import"]) == 1
    assert "无法读取快照文件" in failed["import"][0]
    assert failed["export"] == []
    assert failed["restore"] == []
    assert exported == []

    release.set()
    _spin_event_loop(app, done=lambda: len(exported) == 1)
    pool.waitForDone()
    app.processEvents()

    assert len(exported) == 1
    assert out.exists()
    assert len(failed["import"]) == 1
    assert failed["export"] == []
    assert failed["restore"] == []
    assert adapter._inflight_methods == set()


def test_restore_preview_failure_while_export_inflight_emits_only_restore_failed(
    tmp_path: Path,
) -> None:
    """导出在飞时恢复预览失败：只发 RestoreFailed，不碰导出 / 导入卡。"""
    app = _ensure_app()
    adapter, pool = _real_pool_adapter(tmp_path)
    service = adapter._char_stats_service
    assert service is not None
    entered = threading.Event()
    release = threading.Event()
    _blocking_export(service, entered, release)

    exported: list[dict] = []
    failed = _capture_failed(adapter)
    adapter.charStatsSyncExported.connect(exported.append)
    out = tmp_path / "snapshot.json"
    adapter.exportSnapshot(str(out))
    assert entered.wait(timeout=5.0), "worker 未在 5 秒内开始执行"

    adapter.previewRestoreSnapshot(str(tmp_path / "missing.json"))
    _spin_event_loop(app, done=lambda: len(failed["restore"]) == 1)
    assert len(failed["restore"]) == 1
    assert "无法读取快照文件" in failed["restore"][0]
    assert failed["export"] == []
    assert failed["import"] == []
    assert exported == []

    release.set()
    _spin_event_loop(app, done=lambda: len(exported) == 1)
    pool.waitForDone()
    app.processEvents()

    assert len(exported) == 1
    assert len(failed["restore"]) == 1
    assert failed["export"] == []
    assert failed["import"] == []
    assert adapter._inflight_methods == set()


def test_no_service_methods_emit_only_own_card_failed(tmp_path: Path) -> None:
    """无服务时四入口各走本卡失败信号：导出 1 条、导入 1 条、恢复 2 条。"""
    _ensure_app()
    adapter = CharStatsAdapter(char_stats_service=None)
    adapter._thread_pool = SyncThreadPool()
    assert not hasattr(adapter, "charStatsSyncFailed")
    failed = _capture_failed(adapter)

    adapter.exportSnapshot(str(tmp_path / "x.json"))
    adapter.importSnapshot(str(tmp_path / "x.json"))
    adapter.previewRestoreSnapshot(str(tmp_path / "x.json"))
    adapter.restoreSnapshot(str(tmp_path / "x.json"))

    assert failed["export"] == ["字符统计服务不可用，无法导出快照"]
    assert failed["import"] == ["字符统计服务不可用，无法导入快照"]
    assert failed["restore"] == [
        "字符统计服务不可用，无法预览恢复",
        "字符统计服务不可用，无法恢复快照",
    ]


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


def test_bridge_forwards_each_failed_signal_to_own_signal_only(
    tmp_path: Path,
) -> None:
    """桥接三路失败信号各转各的：导入失败只到桥接 ImportFailed，余者为零。"""
    _ensure_app()
    bridge = _make_bridge(tmp_path)
    assert not hasattr(bridge, "charStatsSyncFailed")
    failed = _capture_failed(bridge)

    bridge._char_stats_adapter.importSnapshot(str(tmp_path / "missing.json"))
    assert len(failed["import"]) == 1
    assert "无法读取快照文件" in failed["import"][0]
    assert failed["export"] == []
    assert failed["restore"] == []

    bridge._char_stats_adapter.exportSnapshot(str(tmp_path / "no-such-dir" / "x.json"))
    assert len(failed["export"]) == 1
    assert "导出快照失败" in failed["export"][0]
    assert len(failed["import"]) == 1
    assert failed["restore"] == []

    bridge._char_stats_adapter.previewRestoreSnapshot(str(tmp_path / "missing.json"))
    assert len(failed["restore"]) == 1
    assert "无法读取快照文件" in failed["restore"][0]
    assert len(failed["export"]) == 1
    assert len(failed["import"]) == 1
