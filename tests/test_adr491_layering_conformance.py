"""ADR-491：架构分层规则自动化门禁。

收口 ADR-478–490 逐轮建立的分层不变量，并清掉最后两条跨层边：
``workers/update_worker.py`` 以 ``TYPE_CHECKING`` 导入 integration 层
的 ``UpdateInfo``（纯数据类，现已移入 ``models/dto/update_info.py``，
``update_checker.py`` 重导出）；``integration/refresh_scheduler.py``
以 ``TYPE_CHECKING`` 导入 application 层的 ``SnapshotCatalogService``
（只用 ``scheduled_tick`` 一个方法，现依赖新 Port
``ports/scheduled_refresh_sink.py`` 的 ``ScheduledRefreshSink`` 协议）。

静态契约在改前 HEAD 上必红：旧 ``update_worker.py`` 含
``from ..integration.update_checker import UpdateInfo``；
旧 ``refresh_scheduler.py`` 含
``from ..application.services.snapshot_catalog_service import
SnapshotCatalogService``；旧 ``update_checker.py`` 内定义
``class UpdateInfo``。本文件以源码文本断言锁死这三条。
"""

from __future__ import annotations

import importlib.util
import inspect
import subprocess
import sys
import textwrap
from pathlib import Path

from src.backend.application.services.snapshot_catalog_service import (
    SnapshotCatalogService,
)
from src.backend.integration.refresh_scheduler import RefreshScheduler
from src.backend.integration.update_checker import UpdateInfo
from src.backend.models.dto.update_info import UpdateInfo as UpdateInfoDto
from src.backend.ports.scheduled_refresh_sink import ScheduledRefreshSink

_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_layering.py"
_spec = importlib.util.spec_from_file_location("check_layering", _SCRIPT)
assert _spec is not None and _spec.loader is not None
_mod = importlib.util.module_from_spec(_spec)
sys.modules["check_layering"] = _mod  # dataclasses 要经 sys.modules 解析字段类型
_spec.loader.exec_module(_mod)
check_tree = _mod.check_tree

_REPO_ROOT = Path(__file__).resolve().parents[1]
_WORKER = _REPO_ROOT / "src/backend/workers/update_worker.py"
_SCHEDULER = _REPO_ROOT / "src/backend/integration/refresh_scheduler.py"
_CHECKER = _REPO_ROOT / "src/backend/integration/update_checker.py"
_DTO = _REPO_ROOT / "src/backend/models/dto/update_info.py"


def _write_tree(root: Path, files: dict[str, str]) -> Path:
    backend = root / "src" / "backend"
    for rel, text in files.items():
        path = backend / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(textwrap.dedent(text), encoding="utf-8")
    return root


def test_update_info_moved_to_models_dto() -> None:
    """UpdateInfo 的唯一定义在 models/dto；update_checker 只是重导出同一对象。"""
    assert UpdateInfo is UpdateInfoDto
    assert "class UpdateInfo" in _DTO.read_text(encoding="utf-8")
    assert "class UpdateInfo" not in _CHECKER.read_text(encoding="utf-8")
    assert "from ..models.dto.update_info import UpdateInfo" in _CHECKER.read_text(
        encoding="utf-8"
    )
    info = UpdateInfo(version="1.2.3", assets=[], source="manifest")
    assert info.version == "1.2.3" and info.release_notes == ""


def test_update_worker_no_longer_imports_integration() -> None:
    """静态契约：update_worker 不再有任何 integration 导入。"""
    text = _WORKER.read_text(encoding="utf-8")
    assert "integration" not in text
    assert "from ..models.dto.update_info import UpdateInfo" in text


def test_refresh_scheduler_depends_on_port_not_service() -> None:
    """静态契约：调度器依赖 ScheduledRefreshSink 协议，不再直引应用服务。"""
    text = _SCHEDULER.read_text(encoding="utf-8")
    assert "SnapshotCatalogService" not in text
    assert "application.services" not in text
    assert "from ..ports.scheduled_refresh_sink import ScheduledRefreshSink" in text
    assert 'service: "ScheduledRefreshSink"' in text


def test_snapshot_catalog_service_satisfies_sink_protocol() -> None:
    """服务实现的方法签名与协议一致（结构化类型，装配点不用改）。"""
    assert hasattr(SnapshotCatalogService, "scheduled_tick")
    params = list(
        inspect.signature(SnapshotCatalogService.scheduled_tick).parameters.values()
    )
    assert [p.name for p in params] == ["self", "now"]
    assert params[1].default is None
    proto_params = list(
        inspect.signature(ScheduledRefreshSink.scheduled_tick).parameters.values()
    )
    assert [p.name for p in proto_params] == ["self", "now"]
    assert proto_params[1].default is None


def test_refresh_scheduler_tick_forwards_to_sink_stub() -> None:
    """调度器接受任何实现 scheduled_tick 的接收端，不必是具体服务类。"""

    class _StubSink:
        def __init__(self) -> None:
            self.calls: list[float | None] = []

        def scheduled_tick(self, now: float | None = None) -> None:
            self.calls.append(now)

    sink = _StubSink()
    RefreshScheduler(sink).tick()
    assert sink.calls == [None]


def test_real_tree_has_no_layering_violations() -> None:
    """全量断言：真实 src/backend 树零违规（TYPE_CHECKING 导入同样计入）。"""
    assert check_tree(_REPO_ROOT) == []


def test_checker_flags_workers_importing_integration(tmp_path: Path) -> None:
    """复现本轮修复前的 workers→integration 边（TYPE_CHECKING 形式也抓）。"""
    root = _write_tree(
        tmp_path,
        {
            "workers/update_worker.py": """
                from __future__ import annotations
                from typing import TYPE_CHECKING
                if TYPE_CHECKING:
                    from ..integration.update_checker import UpdateInfo
                def _check(self) -> "UpdateInfo | None": ...
                """,
            "integration/update_checker.py": """
                from dataclasses import dataclass
                @dataclass
                class UpdateInfo:
                    version: str
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "workers -> integration" in str(violations[0])
    assert "update_worker.py" in str(violations[0])


def test_checker_flags_integration_importing_application(tmp_path: Path) -> None:
    """复现本轮修复前的 integration→application 边。"""
    root = _write_tree(
        tmp_path,
        {
            "integration/refresh_scheduler.py": """
                from __future__ import annotations
                from typing import TYPE_CHECKING
                if TYPE_CHECKING:
                    from ..application.services.snapshot_catalog_service import (
                        SnapshotCatalogService,
                    )
                class RefreshScheduler:
                    def __init__(self, service: "SnapshotCatalogService") -> None: ...
                """,
            "application/services/snapshot_catalog_service.py": """
                class SnapshotCatalogService:
                    def scheduled_tick(self, now=None) -> None: ...
                """,
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "integration -> application" in str(violations[0])


def test_checker_allows_legal_edges(tmp_path: Path) -> None:
    """合法边全过：Port、DTO、叶子配置、组合根、入口。"""
    root = _write_tree(
        tmp_path,
        {
            "application/services/snapshot_catalog_service.py": """
                from __future__ import annotations
                from typing import TYPE_CHECKING
                from ...ports.entry_snapshot_store import EntrySnapshotStore
                from ...config.runtime_config import RuntimeConfig
                from ..exception_handler import GlobalExceptionHandler
                if TYPE_CHECKING:
                    from ...ports.scheduled_refresh_sink import ScheduledRefreshSink
                """,
            "ports/entry_snapshot_store.py": """
                from typing import Protocol
                class EntrySnapshotStore(Protocol): ...
                """,
            "ports/scheduled_refresh_sink.py": """
                from typing import Protocol
                class ScheduledRefreshSink(Protocol):
                    def scheduled_tick(self, now=None) -> None: ...
                """,
            "config/runtime_config.py": """
                from dataclasses import dataclass
                @dataclass
                class RuntimeConfig:
                    pass
                """,
            "application/exception_handler.py": """
                from ..infrastructure.network_errors import NetworkError
                """,
            "infrastructure/network_errors.py": """
                class NetworkError(Exception): ...
                """,
            "config/container.py": """
                from ..integration.refresh_scheduler import RefreshScheduler
                from ..application.services.snapshot_catalog_service import (
                    SnapshotCatalogService,
                )
                """,
            "integration/refresh_scheduler.py": """
                from __future__ import annotations
                from typing import TYPE_CHECKING
                if TYPE_CHECKING:
                    from ..ports.scheduled_refresh_sink import ScheduledRefreshSink
                """,
        },
    )
    (tmp_path / "main.py").write_text(
        "from src.backend.config.container import build\n", encoding="utf-8"
    )
    assert check_tree(root) == []


def test_checker_forbids_container_import_outside_entry(tmp_path: Path) -> None:
    """组合根只允许 main.py 导入；适配器直引即违规。"""
    root = _write_tree(
        tmp_path,
        {
            "presentation/adapters/text_adapter.py": """
                from ...config.container import build_container
                """,
            "config/container.py": "pass\n",
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "config.container" in str(violations[0])
    assert "只允许 main.py 导入" in str(violations[0])


def test_checker_forbids_ott_sdk_importing_backend(tmp_path: Path) -> None:
    """纯核心不得反向依赖任何 backend 层。"""
    root = _write_tree(
        tmp_path,
        {
            "ott_sdk/normalize.py": """
                from ..models.dto.score_dto import SCORE_TEXT_OPTIONAL_KEYS
                """,
            "models/dto/score_dto.py": "SCORE_TEXT_OPTIONAL_KEYS = ()\n",
        },
    )
    violations = check_tree(root)
    assert len(violations) == 1
    assert "ott_sdk -> models" in str(violations[0])


def test_checker_cli_exit_codes(tmp_path: Path) -> None:
    """脚本入口：干净树 exit 0，违规树 exit 1。"""
    clean = _write_tree(
        tmp_path / "clean",
        {"application/x.py": "from ..domain.y import Y\n", "domain/y.py": "Y = 1\n"},
    )
    dirty = _write_tree(
        tmp_path / "dirty",
        {
            "presentation/adapters/a.py": "from ...integration.b import B\n",
            "integration/b.py": "B = 1\n",
        },
    )
    script = _REPO_ROOT / "scripts" / "check_layering.py"
    ok = subprocess.run(
        [sys.executable, str(script), "--root", str(clean)],
        capture_output=True,
        text=True,
        check=False,
        encoding="utf-8",
        errors="replace",
    )
    assert ok.returncode == 0, ok.stdout
    bad = subprocess.run(
        [sys.executable, str(script), "--root", str(dirty)],
        capture_output=True,
        text=True,
        check=False,
        encoding="utf-8",
        errors="replace",
    )
    assert bad.returncode == 1
    assert "presentation -> integration" in bad.stdout
