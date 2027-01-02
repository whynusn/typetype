"""ADR-556: 两处近失模块剩余单点盲区目标测试收口。

目标：
- ``src/backend/config/container.py`` 62%（216 句 / 78 缺失 / 10 未走完弧）
  → 100%。
- ``src/backend/config/font_setup.py`` 18%（53 句 / 40 缺失 / 0 未走完弧）
  → 100%。

生产代码与 QML 一字未动；本文件只加测试。
"""

from __future__ import annotations

import sys
import types
from pathlib import Path
from unittest.mock import MagicMock

import darkdetect
from PySide6.QtGui import QFont

import RinUI.core.theme as _rinui_theme
from src.backend.config import container, font_setup
from src.backend.config.container import (
    Gateways,
    Infra,
    Providers,
    Repos,
    create_adapters,
    create_gateways,
    create_infra,
    create_providers,
    create_repos,
    create_services,
    create_use_cases,
    ensure_app_initialized,
)
from src.backend.config.runtime_config import (
    AiConfig,
    OttConfig,
    RuntimeConfig,
    WenlaiConfig,
)
from tests.test_container_adapters import _mock_bundles


# ---------------------------------------------------------------------------
# 桩：container 工厂的协作者（只记录构造参数，不做真事）
# ---------------------------------------------------------------------------


class _FakeApiClient:
    """记录 timeout 的 ApiClient 替身。"""

    def __init__(self, timeout: float) -> None:
        self.timeout = timeout


class _FakeTokenStore:
    """按映射返回 token，并记录 get_token 调用键。"""

    def __init__(self, mapping: dict[str, str | None]) -> None:
        self.mapping = dict(mapping)
        self.calls: list[str] = []

    def get_token(self, key: str) -> str | None:
        self.calls.append(key)
        return self.mapping.get(key)


class _FakeWenlaiGateway:
    TOKEN_KEY = "wenlai_user"


class _FakeRepo:
    """记录构造参数的仓储替身。"""

    def __init__(self, *args, **kwargs) -> None:
        self.args = args
        self.kwargs = kwargs


class _FakeExecutor:
    pass


class _FakeRouter:
    def __init__(self, ott) -> None:
        self.ott = ott


class _FakeManifestCache:
    def __init__(self, **kwargs) -> None:
        self.kwargs = kwargs


class _FakeFederation:
    def __init__(self, **kwargs) -> None:
        self.kwargs = kwargs


class _FakeProvider:
    """记录构造参数的 provider 替身（wenlai / llm 共用）。"""

    def __init__(self, **kwargs) -> None:
        self.kwargs = kwargs


class _FakeHttpxClient:
    def __init__(self, **kwargs) -> None:
        self.kwargs = kwargs


class _FakeScheduler:
    """记录 start 调用的 RefreshScheduler 替身。"""

    def __init__(self, service) -> None:
        self.service = service
        self.start_calls = 0

    def start(self) -> None:
        self.start_calls += 1


class _FakeQCoreApplication:
    """instance() 返回哨兵的 QCoreApplication 替身。"""

    _instance = object()

    @staticmethod
    def instance():
        return _FakeQCoreApplication._instance


def _make_font_db(font_id: int, families: list[str]):
    """造一个记录 addApplicationFont 入参的 QFontDatabase 替身。"""

    calls: list[str] = []

    class _DB:
        class SystemFont:
            FixedFont = object()
            GeneralFont = object()

        @staticmethod
        def addApplicationFont(path: str) -> int:
            calls.append(path)
            return font_id

        @staticmethod
        def applicationFontFamilies(_font_id: int) -> list[str]:
            return list(families)

        @staticmethod
        def systemFont(_kind) -> QFont:
            return QFont("Stub Fixed")

        @staticmethod
        def families() -> list[str]:
            # ADR-890：解析族名须在字体库中才算数
            return ["Stub Fixed", *families]

        @staticmethod
        def isFixedPitch(_family: str) -> bool:
            return True

    _DB.calls = calls  # type: ignore[attr-defined]
    return _DB


def _make_quick_style():
    """造一个记录 setStyle 入参的 QQuickStyle 替身。"""

    calls: list[str] = []

    class _Style:
        @staticmethod
        def setStyle(style: str) -> None:
            calls.append(style)

    _Style.calls = calls  # type: ignore[attr-defined]
    return _Style


class _StubApp:
    """只记录 setFont 的 QApplication 替身。"""

    def __init__(self) -> None:
        self.fonts: list[QFont] = []

    def setFont(self, font: QFont) -> None:
        self.fonts.append(font)


class _FakeCompletedProcess:
    """BoundedResult 替身（ADR-669 后 font_setup 走 run_bounded）。"""

    def __init__(self, returncode: int, stdout: str, timed_out: bool = False) -> None:
        self.returncode = returncode
        self.stdout = stdout.encode("utf-8")
        self.stderr = b""
        self.stdout_overflow = False
        self.stderr_overflow = False
        self.timed_out = timed_out


def _fake_run(result=None, error=None):
    """造一个记录调用并返回指定结果 / 抛指定异常的 run_bounded 替身。"""

    calls: list[tuple] = []

    def _run(cmd, **kwargs):
        calls.append((cmd, kwargs))
        if error is not None:
            raise error
        return result

    _run.calls = calls  # type: ignore[attr-defined]
    return _run


def _fake_reconfigure_stream(error=None):
    """造一个记录 reconfigure 入参的 stdio 流替身。"""

    calls: list[dict] = []

    class _Stream:
        def reconfigure(self, **kwargs) -> None:
            calls.append(kwargs)
            if error is not None:
                raise error

    stream = _Stream()
    stream.calls = calls  # type: ignore[attr-defined]
    return stream


class _NoReconfigureStream:
    """没有 reconfigure 方法的流（ensure_utf8_stdio 应跳过）。"""


# ---------------------------------------------------------------------------
# container.create_infra
# ---------------------------------------------------------------------------


def test_create_infra_wires_clients_and_pretokens(monkeypatch) -> None:
    token_store = _FakeTokenStore({"current_user": "CUR", "wenlai_user": "WL"})
    monkeypatch.setattr(
        "src.backend.infrastructure.api_client.ApiClient", _FakeApiClient
    )
    monkeypatch.setattr(
        "src.backend.integration.qt_local_text_loader.QtLocalTextLoader",
        _FakeRepo,
    )
    monkeypatch.setattr(
        "src.backend.integration.secure_token_store.SecureTokenStore",
        lambda: token_store,
    )
    monkeypatch.setattr(
        "src.backend.application.gateways.wenlai_gateway.WenlaiGateway",
        _FakeWenlaiGateway,
    )

    infra = create_infra(RuntimeConfig())

    assert infra.wenlai_api_client.timeout == 20.0
    assert isinstance(infra.local_text_loader, _FakeRepo)
    assert infra.token_store is token_store
    assert token_store.calls == ["current_user", "wenlai_user"]


def test_create_infra_token_key_literal() -> None:
    """WenlaiGateway.TOKEN_KEY 字面量钉死为 wenlai_user。"""

    from src.backend.application.gateways.wenlai_gateway import (
        WenlaiGateway as RealWenlaiGateway,
    )

    assert RealWenlaiGateway.TOKEN_KEY == "wenlai_user"


# ---------------------------------------------------------------------------
# container.create_repos
# ---------------------------------------------------------------------------


def _patch_repo_dirs(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(
        "src.backend.config.container.user_texts_dir",
        lambda: tmp_path / "texts",
    )
    monkeypatch.setattr(
        "src.backend.config.container.user_ziti_dir",
        lambda: tmp_path / "ziti",
    )
    monkeypatch.setattr(
        "src.backend.config.container.user_trainer_dir",
        lambda: tmp_path / "trainer",
    )


def test_create_repos_wires_dirs_and_bundled_source(
    monkeypatch, tmp_path: Path
) -> None:
    _patch_repo_dirs(monkeypatch, tmp_path)
    monkeypatch.setattr(
        "src.backend.integration.file_local_article_repository."
        "FileLocalArticleRepository",
        _FakeRepo,
    )
    monkeypatch.setattr(
        "src.backend.integration.file_ziti_repository.FileZitiRepository",
        _FakeRepo,
    )
    monkeypatch.setattr(
        "src.backend.integration.file_trainer_repository.FileTrainerRepository",
        _FakeRepo,
    )

    repos = create_repos()

    assert repos.local_article.args == (tmp_path / "texts",)
    assert repos.local_article.kwargs == {
        "bundled_source_dir": container.resource_path("resources", "texts"),
    }
    assert repos.ziti.args == (tmp_path / "ziti",)
    assert repos.ziti.kwargs == {}
    assert repos.trainer.args == (tmp_path / "trainer",)
    assert repos.trainer.kwargs == {}


def test_create_repos_bundled_source_dir_literal() -> None:
    """bundled 文本源目录字面量钉死为 <仓根>/resources/texts。"""

    assert container.resource_path("resources", "texts").parts[-2:] == (
        "resources",
        "texts",
    )


def test_create_repos_real_repositories_resolve_dirs(
    monkeypatch, tmp_path: Path
) -> None:
    _patch_repo_dirs(monkeypatch, tmp_path)

    repos = create_repos()

    assert repos.local_article._article_dir == (tmp_path / "texts").resolve()
    assert repos.local_article._bundled_names  # 真实 resources/texts 有种子
    assert repos.ziti._scheme_dir == (tmp_path / "ziti").resolve()
    assert repos.trainer._trainer_dir == (tmp_path / "trainer").resolve()


# ---------------------------------------------------------------------------
# container.create_providers
# ---------------------------------------------------------------------------


def _patch_providers(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(
        "src.backend.infrastructure.api_client.ApiClient", _FakeApiClient
    )
    monkeypatch.setattr(
        "src.backend.integration.qt_async_executor.QtAsyncExecutor",
        _FakeExecutor,
    )
    monkeypatch.setattr(
        "src.backend.integration.smart_router.SmartRouteSelector",
        _FakeRouter,
    )
    monkeypatch.setattr(
        "src.backend.integration.ott_repo_manifest.RepoManifestCache",
        _FakeManifestCache,
    )
    monkeypatch.setattr(
        "src.backend.integration.ott_federation_provider.OttFederationProvider",
        _FakeFederation,
    )
    monkeypatch.setattr(
        "src.backend.integration.wenlai_provider.WenlaiProvider",
        _FakeProvider,
    )
    monkeypatch.setattr(
        "src.backend.integration.llm_text_provider.LlmTextProvider",
        _FakeProvider,
    )
    monkeypatch.setattr("httpx.Client", _FakeHttpxClient)
    monkeypatch.setattr(
        "src.backend.config.app_paths.registry_cache_dir",
        lambda: tmp_path / "registry",
    )


def _providers_infra() -> Infra:
    return Infra(
        wenlai_api_client=MagicMock(),
        local_text_loader=MagicMock(),
        token_store=_FakeTokenStore({"wenlai_user": "WL", "ai_api_key": "AI"}),
    )


def test_create_providers_wires_all_providers(monkeypatch, tmp_path: Path) -> None:
    _patch_providers(monkeypatch, tmp_path)
    config = RuntimeConfig()
    infra = _providers_infra()

    providers = create_providers(config, infra)

    router = providers.router
    assert isinstance(router, _FakeRouter)
    assert router.ott is config.ott
    cache = providers.manifest_cache
    assert isinstance(cache, _FakeManifestCache)
    assert cache.kwargs["cache_dir"] == tmp_path / "registry" / "repos"
    assert (
        cache.kwargs["async_executor"] is providers.federation.kwargs["async_executor"]
    )
    assert cache.kwargs["runtime_config"] is config
    assert cache.kwargs["router"] is router
    http_client = cache.kwargs["http_client"]
    assert isinstance(http_client, _FakeHttpxClient)
    assert http_client.kwargs == {
        "timeout": 10.0,
        "trust_env": False,
        "follow_redirects": False,
    }
    federation = providers.federation
    assert isinstance(federation, _FakeFederation)
    assert federation.kwargs["runtime_config"] is config
    assert federation.kwargs["manifest_cache"] is cache
    assert federation.kwargs["max_content_bytes"] == config.ott.max_content_bytes
    assert federation.kwargs["router"] is router
    wenlai = providers.wenlai
    assert isinstance(wenlai, _FakeProvider)
    assert wenlai.kwargs["api_client"] is infra.wenlai_api_client
    assert wenlai.kwargs["base_url"] == config.wenlai.base_url
    assert wenlai.kwargs["token_provider"]() == "WL"
    llm = providers.llm
    assert isinstance(llm, _FakeProvider)
    assert llm.kwargs["api_client"].timeout == config.ai.timeout
    assert llm.kwargs["api_key_provider"]() == "AI"
    assert llm.kwargs["base_url"] == config.ai.base_url
    assert llm.kwargs["model"] == config.ai.model
    assert llm.kwargs["api_format"] == config.ai.api_format
    assert llm.kwargs["max_chars"] == config.ai.max_chars


def test_create_providers_token_closures_empty_when_no_token(
    monkeypatch, tmp_path: Path
) -> None:
    _patch_providers(monkeypatch, tmp_path)
    config = RuntimeConfig()
    infra = Infra(
        wenlai_api_client=MagicMock(),
        local_text_loader=MagicMock(),
        token_store=_FakeTokenStore({}),
    )

    providers = create_providers(config, infra)

    assert providers.wenlai.kwargs["token_provider"]() == ""
    assert providers.llm.kwargs["api_key_provider"]() == ""


def test_create_providers_values_come_from_config(monkeypatch, tmp_path: Path) -> None:
    _patch_providers(monkeypatch, tmp_path)
    config = RuntimeConfig(
        ai=AiConfig(
            timeout=12.0,
            base_url="https://ai.example",
            model="m1",
            api_format="anthropic",
            max_chars=111,
        ),
        wenlai=WenlaiConfig(base_url="https://wl.example"),
        ott=OttConfig(max_content_bytes=12345),
    )
    infra = _providers_infra()

    providers = create_providers(config, infra)

    assert providers.llm.kwargs["api_client"].timeout == 12.0
    assert providers.llm.kwargs["base_url"] == "https://ai.example"
    assert providers.llm.kwargs["model"] == "m1"
    assert providers.llm.kwargs["api_format"] == "anthropic"
    assert providers.llm.kwargs["max_chars"] == 111
    assert providers.wenlai.kwargs["base_url"] == "https://wl.example"
    assert providers.federation.kwargs["max_content_bytes"] == 12345


# ---------------------------------------------------------------------------
# container.create_gateways
# ---------------------------------------------------------------------------


def _gateways_bundles() -> tuple[Providers, Infra, Repos]:
    providers = Providers(
        manifest_cache=MagicMock(),
        federation=MagicMock(),
        wenlai=MagicMock(),
        llm=MagicMock(),
    )
    infra = Infra(
        wenlai_api_client=MagicMock(),
        local_text_loader=MagicMock(),
        token_store=MagicMock(),
    )
    repos = Repos(local_article=MagicMock(), ziti=MagicMock(), trainer=MagicMock())
    return providers, infra, repos


def test_create_gateways_wires_all_gateways(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(
        "src.backend.config.container.typing_totals_path",
        lambda: tmp_path / "totals.json",
    )
    monkeypatch.setattr(
        "src.backend.config.container.typing_history_path",
        lambda: tmp_path / "history.json",
    )
    config = RuntimeConfig()
    providers, infra, repos = _gateways_bundles()
    clipboard = MagicMock()

    gateways = create_gateways(config, providers, infra, repos, clipboard)

    assert gateways.score._clipboard is clipboard
    assert gateways.score._runtime_config is config
    assert gateways.text_source._runtime_config is config
    assert gateways.text_source._local_text_loader is infra.local_text_loader
    assert gateways.wenlai._runtime_config is config
    assert gateways.wenlai._provider is providers.wenlai
    assert gateways.wenlai._token_store is infra.token_store
    assert gateways.local_article._repository is repos.local_article
    assert gateways.ziti._repository is repos.ziti
    assert gateways.trainer._repository is repos.trainer
    assert gateways.typing_totals._store._path == tmp_path / "totals.json"
    assert gateways.typing_history._store._path == tmp_path / "history.json"
    assert gateways.typing_history._max_records == 2000


def test_create_gateways_history_max_records_from_config(
    monkeypatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(
        "src.backend.config.container.typing_totals_path",
        lambda: tmp_path / "totals.json",
    )
    monkeypatch.setattr(
        "src.backend.config.container.typing_history_path",
        lambda: tmp_path / "history.json",
    )
    config = RuntimeConfig(typing_history_max_records=7)
    providers, infra, repos = _gateways_bundles()

    gateways = create_gateways(config, providers, infra, repos, MagicMock())

    assert gateways.typing_history._max_records == 7


# ---------------------------------------------------------------------------
# container.create_use_cases
# ---------------------------------------------------------------------------


def test_create_use_cases_wires_all_use_cases(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(
        "src.backend.config.app_paths.char_stats_db_path",
        lambda: tmp_path / "stats.db",
    )
    providers, infra, repos = _gateways_bundles()
    gateways = Gateways(
        score=MagicMock(),
        text_source=MagicMock(),
        wenlai=MagicMock(),
        local_article=MagicMock(),
        ziti=MagicMock(),
        trainer=MagicMock(),
        typing_totals=MagicMock(),
        typing_history=MagicMock(),
    )
    clipboard = MagicMock()

    use_cases = create_use_cases(gateways, repos, providers, clipboard)

    assert use_cases.load_text._text_gateway is gateways.text_source
    assert use_cases.load_text._clipboard_reader is clipboard
    assert use_cases.load_wenlai_text._gateway is gateways.wenlai
    assert use_cases.load_local_article_segment._gateway is gateways.local_article
    assert use_cases.load_trainer_segment._service._repository is (repos.trainer)
    assert use_cases.generate_ai_text._llm is providers.llm
    assert use_cases.generate_ai_text._char_stats_repo._db_path == str(
        tmp_path / "stats.db"
    )


# ---------------------------------------------------------------------------
# container.create_services
# ---------------------------------------------------------------------------


def _patch_services(monkeypatch, tmp_path: Path, common_chars) -> list:
    # char_stats_db_path 是 container 模块顶层导入，须打补丁到 container 命名空间
    monkeypatch.setattr(
        "src.backend.config.container.char_stats_db_path",
        lambda: tmp_path / "stats.db",
    )
    monkeypatch.setattr(
        "src.backend.config.container.load_common_chars",
        lambda: list(common_chars),
    )
    warm_calls: list[list[str]] = []

    def _record_warm(self, chars) -> None:
        warm_calls.append(list(chars))

    monkeypatch.setattr(
        "src.backend.domain.services.char_stats_service.CharStatsService.warm_chars",
        _record_warm,
    )
    return warm_calls


def test_create_services_wires_services_and_warms_chars(
    monkeypatch, tmp_path: Path
) -> None:
    warm_calls = _patch_services(monkeypatch, tmp_path, ["的", "是"])
    config = RuntimeConfig()

    services = create_services(
        Infra(
            wenlai_api_client=MagicMock(),
            local_text_loader=MagicMock(),
            token_store=MagicMock(),
        ),
        config,
    )

    assert warm_calls == [["的", "是"]]
    assert services.char_stats._repo._db_path == str(tmp_path / "stats.db")
    assert services.typing._char_stats_service is services.char_stats
    assert services.typing._penalized_speed_provider() is False


def test_create_services_skips_warm_when_no_common_chars(
    monkeypatch, tmp_path: Path
) -> None:
    warm_calls = _patch_services(monkeypatch, tmp_path, [])
    config = RuntimeConfig()

    services = create_services(
        Infra(
            wenlai_api_client=MagicMock(),
            local_text_loader=MagicMock(),
            token_store=MagicMock(),
        ),
        config,
    )

    assert warm_calls == []
    assert services.char_stats is not None
    assert services.typing is not None


def test_create_services_penalized_speed_provider_follows_config(
    monkeypatch, tmp_path: Path
) -> None:
    _patch_services(monkeypatch, tmp_path, [])
    config = RuntimeConfig()
    services = create_services(
        Infra(
            wenlai_api_client=MagicMock(),
            local_text_loader=MagicMock(),
            token_store=MagicMock(),
        ),
        config,
    )

    provider = services.typing._penalized_speed_provider
    assert provider() is False
    config.typing.penalized_speed_enabled = True
    assert provider() is True
    config.typing.penalized_speed_enabled = False
    assert provider() is False


# ---------------------------------------------------------------------------
# container.create_adapters 剩余分支
# ---------------------------------------------------------------------------


class _FakeQCoreApplicationNone:
    @staticmethod
    def instance():
        return None


def _build_adapters(monkeypatch, runtime_config=None):
    monkeypatch.setattr(
        "src.backend.integration.key_listener_factory.create_key_listener",
        lambda *a, **k: None,
    )
    runtime_config = runtime_config or RuntimeConfig()
    infra, repos, providers, gateways, use_cases, services = _mock_bundles(
        runtime_config
    )
    return create_adapters(
        services, gateways, use_cases, providers, infra, runtime_config
    )


def test_create_adapters_starts_scheduler_when_app_instance_present(
    monkeypatch,
) -> None:
    monkeypatch.setattr("PySide6.QtCore.QCoreApplication", _FakeQCoreApplication)
    monkeypatch.setattr(
        "src.backend.integration.refresh_scheduler.RefreshScheduler",
        _FakeScheduler,
    )
    adapters = _build_adapters(monkeypatch)

    assert adapters.scheduler.start_calls == 1


def test_create_adapters_skips_scheduler_start_without_app_instance(
    monkeypatch,
) -> None:
    monkeypatch.setattr("PySide6.QtCore.QCoreApplication", _FakeQCoreApplicationNone)
    adapters = _build_adapters(monkeypatch)

    assert adapters.scheduler._running is False


def test_create_adapters_logs_when_key_listener_started(
    monkeypatch,
) -> None:
    logs: list[str] = []
    monkeypatch.setattr("src.backend.config.container.log_info", logs.append)
    listener = MagicMock()
    monkeypatch.setattr(
        "src.backend.integration.key_listener_factory.create_key_listener",
        lambda *a, **k: listener,
    )
    runtime_config = RuntimeConfig()
    infra, repos, providers, gateways, use_cases, services = _mock_bundles(
        runtime_config
    )

    adapters = create_adapters(
        services, gateways, use_cases, providers, infra, runtime_config
    )

    assert adapters.key_listener is listener
    assert any("全局监听器已启动" in msg for msg in logs)


def test_create_adapters_update_none_when_update_checker_missing(
    monkeypatch,
) -> None:
    logs: list[str] = []
    monkeypatch.setattr("src.backend.config.container.log_info", logs.append)
    stub = types.ModuleType("src.backend.integration.update_checker")
    monkeypatch.setitem(sys.modules, "src.backend.integration.update_checker", stub)
    adapters = _build_adapters(monkeypatch)

    assert adapters.update is None
    assert any("更新检查模块" in msg for msg in logs)


def test_create_adapters_builds_update_adapter_when_checker_present(
    monkeypatch,
) -> None:
    from src.backend.presentation.adapters.update_adapter import (
        UpdateAdapter,
    )

    adapters = _build_adapters(monkeypatch)

    assert isinstance(adapters.update, UpdateAdapter)


# ---------------------------------------------------------------------------
# container.ensure_app_initialized
# ---------------------------------------------------------------------------


def _patch_ensure_app(monkeypatch, tmp_path: Path, counts, order=None):
    monkeypatch.setattr(
        RuntimeConfig,
        "ensure_user_config_exists",
        classmethod(lambda cls: str(tmp_path / "config.json")),
    )
    logs: list[str] = []
    monkeypatch.setattr("src.backend.config.container.log_info", logs.append)
    seeders = {
        "ensure_user_texts_seeded": counts[0],
        "ensure_user_ziti_seeded": counts[1],
        "ensure_user_trainer_seeded": counts[2],
        "ensure_user_fonts_seeded": counts[3],
    }
    for name, count in seeders.items():

        def _seeder(c=count, n=name):
            if order is not None:
                order.append(n)
            return c

        monkeypatch.setattr(f"src.backend.config.container.{name}", _seeder)
    return logs


def test_ensure_app_initialized_seeds_all_and_logs_counts(
    monkeypatch, tmp_path: Path
) -> None:
    logs = _patch_ensure_app(monkeypatch, tmp_path, (3, 0, 2, 1))

    ensure_app_initialized()

    assert logs == [
        f"[main] 用户配置文件: {tmp_path / 'config.json'}",
        "[main] 已初始化本地文库文本: 3 个文件",
        "[main] 已初始化练单器词库: 2 个文件",
        "[main] 已初始化字体文件: 1 个文件",
    ]


def test_ensure_app_initialized_no_logs_when_nothing_copied(
    monkeypatch, tmp_path: Path
) -> None:
    logs = _patch_ensure_app(monkeypatch, tmp_path, (0, 0, 0, 0))

    ensure_app_initialized()

    assert logs == [f"[main] 用户配置文件: {tmp_path / 'config.json'}"]


def test_ensure_app_initialized_seeder_order(monkeypatch, tmp_path: Path) -> None:
    order: list[str] = []
    _patch_ensure_app(monkeypatch, tmp_path, (1, 1, 1, 1), order)

    ensure_app_initialized()

    assert order == [
        "ensure_user_texts_seeded",
        "ensure_user_ziti_seeded",
        "ensure_user_trainer_seeded",
        "ensure_user_fonts_seeded",
    ]


# ---------------------------------------------------------------------------
# font_setup._check_darkdetect_support / install_rinui_darkdetect_patch
# ---------------------------------------------------------------------------


def test_check_darkdetect_support_true_when_theme(monkeypatch) -> None:
    monkeypatch.setattr(darkdetect, "theme", lambda: "Dark")

    assert font_setup._check_darkdetect_support() is True


def test_check_darkdetect_support_false_when_no_theme(
    monkeypatch,
) -> None:
    monkeypatch.setattr(darkdetect, "theme", lambda: None)

    assert font_setup._check_darkdetect_support() is False


def test_check_darkdetect_support_false_when_theme_raises(
    monkeypatch,
) -> None:
    def _boom():
        raise RuntimeError("no dbus")

    monkeypatch.setattr(darkdetect, "theme", _boom)

    assert font_setup._check_darkdetect_support() is False


def test_install_rinui_darkdetect_patch_replaces_checker() -> None:
    original = _rinui_theme.check_darkdetect_support
    try:
        font_setup.install_rinui_darkdetect_patch()

        assert (
            _rinui_theme.check_darkdetect_support
            is font_setup._check_darkdetect_support
        )
        assert isinstance(_rinui_theme.check_darkdetect_support(), bool)
    finally:
        _rinui_theme.check_darkdetect_support = original


# ---------------------------------------------------------------------------
# font_setup.find_system_cjk_font
# ---------------------------------------------------------------------------


def test_find_system_cjk_font_windows_returns_none(monkeypatch) -> None:
    monkeypatch.setattr(sys, "platform", "win32")

    assert font_setup.find_system_cjk_font() is None


def test_find_system_cjk_font_darwin_returns_none(monkeypatch) -> None:
    monkeypatch.setattr(sys, "platform", "darwin")

    assert font_setup.find_system_cjk_font() is None


def test_find_system_cjk_font_prefers_first_in_preferred_order(
    monkeypatch,
) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    run = _fake_run(_FakeCompletedProcess(0, "Noto Sans CJK SC\nHarmonyOS Sans SC\n"))
    monkeypatch.setattr(font_setup, "run_bounded", run)

    assert font_setup.find_system_cjk_font() == "HarmonyOS Sans SC"
    assert run.calls[0][0] == ["fc-list", ":lang=zh", "family"]
    assert run.calls[0][1] == {
        "timeout": 5,
        "stdout_limit": 8 * 1024 * 1024,
        "stderr_limit": 64 * 1024,
    }


def test_find_system_cjk_font_returns_preferred_match(
    monkeypatch,
) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(
        font_setup,
        "run_bounded",
        _fake_run(_FakeCompletedProcess(0, "LXGW WenKai\nDejaVu Sans\n")),
    )

    assert font_setup.find_system_cjk_font() == "LXGW WenKai"


def test_find_system_cjk_font_falls_back_to_any_available(
    monkeypatch,
) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(
        font_setup,
        "run_bounded",
        _fake_run(_FakeCompletedProcess(0, "Some CJK Font\n")),
    )

    assert font_setup.find_system_cjk_font() == "Some CJK Font"


def test_find_system_cjk_font_empty_output_returns_empty_string(
    monkeypatch,
) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(
        font_setup, "run_bounded", _fake_run(_FakeCompletedProcess(0, ""))
    )

    # "".strip().split("\n") 得 [""],兜底 next(iter({""}), None) 为 ""。
    assert font_setup.find_system_cjk_font() == ""


def test_find_system_cjk_font_none_when_fc_list_fails(
    monkeypatch,
) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(
        font_setup,
        "run_bounded",
        _fake_run(_FakeCompletedProcess(1, "Noto Sans CJK SC\n")),
    )

    assert font_setup.find_system_cjk_font() is None


def test_find_system_cjk_font_none_when_fc_list_missing(
    monkeypatch,
) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(
        font_setup, "run_bounded", _fake_run(error=OSError("no fc-list"))
    )

    assert font_setup.find_system_cjk_font() is None


def test_find_system_cjk_font_none_when_fc_list_times_out(
    monkeypatch,
) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(
        font_setup,
        "run_bounded",
        _fake_run(_FakeCompletedProcess(-9, "", timed_out=True)),
    )

    assert font_setup.find_system_cjk_font() is None


# ---------------------------------------------------------------------------
# font_setup.setup_app_font
# ---------------------------------------------------------------------------


def _patch_font_db(monkeypatch, font_id, families):
    db = _make_font_db(font_id, families)
    monkeypatch.setattr("PySide6.QtGui.QFontDatabase", db)

    # ADR-785：monospace 替身登记走 QFont.insertSubstitution，
    # 记录入参不断言真 Qt 全局状态
    substitutions: list[tuple[str, str]] = []

    class _RecordingFont(QFont):
        @staticmethod
        def insertSubstitution(name: str, substitute: str) -> None:
            substitutions.append((name, substitute))

    monkeypatch.setattr("PySide6.QtGui.QFont", _RecordingFont)
    db.substitutions = substitutions
    return db


def test_setup_app_font_uses_system_cjk_font(monkeypatch) -> None:
    monkeypatch.setattr(
        "src.backend.config.font_setup.find_system_cjk_font",
        lambda: "Noto Sans CJK SC",
    )
    db = _patch_font_db(monkeypatch, 3, ["HarmonyOS Sans SC"])
    app = _StubApp()

    font_setup.setup_app_font(app)

    assert len(app.fonts) == 1
    assert isinstance(app.fonts[0], QFont)
    assert app.fonts[0].family() == "Noto Sans CJK SC"
    assert Path(db.calls[0]).parts[-3:] == (
        "resources",
        "fonts",
        "HarmonyOS_Sans_SC_Regular-subset.ttf",
    )
    assert db.substitutions == [
        ("monospace", "Stub Fixed"),
        ("Monospace", "Stub Fixed"),
    ]


def test_setup_app_font_falls_back_to_subset_when_no_system_font(
    monkeypatch,
) -> None:
    monkeypatch.setattr(
        "src.backend.config.font_setup.find_system_cjk_font",
        lambda: None,
    )
    _patch_font_db(monkeypatch, 7, ["HarmonyOS Sans SC"])
    app = _StubApp()

    font_setup.setup_app_font(app)

    assert len(app.fonts) == 1
    assert app.fonts[0].family() == "HarmonyOS Sans SC"


def test_setup_app_font_no_font_when_subset_register_fails(
    monkeypatch,
) -> None:
    monkeypatch.setattr(
        "src.backend.config.font_setup.find_system_cjk_font",
        lambda: None,
    )
    _patch_font_db(monkeypatch, -1, [])
    app = _StubApp()

    font_setup.setup_app_font(app)

    assert app.fonts == []


def test_setup_app_font_no_font_when_no_families(monkeypatch) -> None:
    monkeypatch.setattr(
        "src.backend.config.font_setup.find_system_cjk_font",
        lambda: None,
    )
    _patch_font_db(monkeypatch, 7, [])
    app = _StubApp()

    font_setup.setup_app_font(app)

    assert app.fonts == []


# ---------------------------------------------------------------------------
# font_setup.system_fixed_font_family（ADR-890）
# ---------------------------------------------------------------------------


def _patch_fixed_font_db(monkeypatch, fixed, general, families, fixed_pitch):
    class _DB:
        class SystemFont:
            FixedFont = "fixed"
            GeneralFont = "general"

        @staticmethod
        def systemFont(kind) -> QFont:
            return QFont(fixed if kind == "fixed" else general)

        @staticmethod
        def families() -> list[str]:
            return list(families)

        @staticmethod
        def isFixedPitch(family: str) -> bool:
            return family in fixed_pitch

    monkeypatch.setattr("PySide6.QtGui.QFontDatabase", _DB)


def test_fixed_font_family_keeps_resolved_family_in_database(
    monkeypatch,
) -> None:
    _patch_fixed_font_db(
        monkeypatch, "monospace", "Sans Serif", ["Monospace"], {"Monospace"}
    )
    assert font_setup.system_fixed_font_family() == "monospace"


def test_fixed_font_family_replaces_missing_generic_name(monkeypatch) -> None:
    # macOS 实测形态：FixedFont 解析为通用名 Monospace，
    # 字体库无此族——须换成真实存在的等宽族（Menlo 优先）
    _patch_fixed_font_db(
        monkeypatch,
        "Monospace",
        ".AppleSystemUIFont",
        [".AppleSystemUIFont", "Courier New", "Menlo", "Helvetica"],
        {"Courier New", "Menlo"},
    )
    assert font_setup.system_fixed_font_family() == "Menlo"


def test_fixed_font_family_falls_back_to_any_fixed_pitch(monkeypatch) -> None:
    _patch_fixed_font_db(
        monkeypatch,
        "Monospace",
        "Sans Serif",
        ["Aardvark Mono", "Sans Serif"],
        {"Aardvark Mono"},
    )
    assert font_setup.system_fixed_font_family() == "Aardvark Mono"


def test_fixed_font_family_falls_back_to_general_font(monkeypatch) -> None:
    _patch_fixed_font_db(monkeypatch, "Monospace", "Helvetica", ["Helvetica"], set())
    assert font_setup.system_fixed_font_family() == "Helvetica"


def test_fixed_font_family_last_resort_generic_name(monkeypatch) -> None:
    _patch_fixed_font_db(monkeypatch, "", "", [], set())
    assert font_setup.system_fixed_font_family() == "monospace"


# ---------------------------------------------------------------------------
# font_setup.ensure_utf8_stdio
# ---------------------------------------------------------------------------


def test_ensure_utf8_stdio_reconfigures_both_streams(
    monkeypatch,
) -> None:
    out = _fake_reconfigure_stream()
    err = _fake_reconfigure_stream()
    monkeypatch.setattr(sys, "stdout", out)
    monkeypatch.setattr(sys, "stderr", err)

    font_setup.ensure_utf8_stdio()

    assert out.calls == [{"encoding": "utf-8", "errors": "replace"}]
    assert err.calls == [{"encoding": "utf-8", "errors": "replace"}]


def test_ensure_utf8_stdio_skips_streams_without_reconfigure(
    monkeypatch,
) -> None:
    monkeypatch.setattr(sys, "stdout", _NoReconfigureStream())
    monkeypatch.setattr(sys, "stderr", _NoReconfigureStream())

    font_setup.ensure_utf8_stdio()  # 不抛错即通过


def test_ensure_utf8_stdio_ignores_reconfigure_errors(
    monkeypatch,
) -> None:
    monkeypatch.setattr(sys, "stdout", _fake_reconfigure_stream(ValueError("closed")))
    monkeypatch.setattr(sys, "stderr", _fake_reconfigure_stream(OSError("closed")))

    font_setup.ensure_utf8_stdio()  # 不抛错即通过


# ---------------------------------------------------------------------------
# font_setup.setup_quick_controls_style
# ---------------------------------------------------------------------------


def test_setup_quick_controls_style_sets_fusion_when_unset(
    monkeypatch,
) -> None:
    monkeypatch.delenv("QT_QUICK_CONTROLS_STYLE", raising=False)
    style = _make_quick_style()
    monkeypatch.setattr("PySide6.QtQuickControls2.QQuickStyle", style)

    font_setup.setup_quick_controls_style()

    assert style.calls == ["Fusion"]


def test_setup_quick_controls_style_respects_existing_env(
    monkeypatch,
) -> None:
    monkeypatch.setenv("QT_QUICK_CONTROLS_STYLE", "Material")
    style = _make_quick_style()
    monkeypatch.setattr("PySide6.QtQuickControls2.QQuickStyle", style)

    font_setup.setup_quick_controls_style()

    assert style.calls == []
