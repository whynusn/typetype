"""依赖装配工厂。

提供 dataclass 包和工厂函数，将 main.py 中的手动依赖创建逻辑集中管理。
main.py 是唯一调用方；此模块不应被其他模块导入。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from .app_paths import (
    char_stats_db_path,
    ensure_user_fonts_seeded,
    ensure_user_texts_seeded,
    ensure_user_trainer_seeded,
    ensure_user_ziti_seeded,
    load_common_chars,
    typing_history_path,
    typing_totals_path,
    user_fonts_dir,
    user_texts_dir,
    user_trainer_dir,
    user_ziti_dir,
)
from .runtime_config import RuntimeConfig
from ..utils.logger import log_error, log_info
from ..utils.packaging import resource_path

if TYPE_CHECKING:
    from ..application.gateways.local_article_gateway import LocalArticleGateway
    from ..application.gateways.score_gateway import ScoreGateway
    from ..application.gateways.text_source_gateway import TextSourceGateway
    from ..application.gateways.trainer_gateway import TrainerGateway
    from ..application.gateways.typing_history_gateway import TypingHistoryGateway
    from ..application.gateways.typing_totals_gateway import TypingTotalsGateway
    from ..application.gateways.wenlai_gateway import WenlaiGateway
    from ..application.gateways.ziti_gateway import ZitiGateway
    from ..application.usecases.load_local_article_segment_usecase import (
        LoadLocalArticleSegmentUseCase,
    )
    from ..application.usecases.load_text_usecase import LoadTextUseCase
    from ..application.usecases.load_trainer_segment_usecase import (
        LoadTrainerSegmentUseCase,
    )
    from ..application.usecases.load_wenlai_text_usecase import LoadWenlaiTextUseCase
    from ..application.usecases.generate_ai_text_usecase import GenerateAiTextUseCase
    from ..domain.services.char_stats_service import CharStatsService
    from ..domain.services.typing_service import TypingService
    from ..infrastructure.api_client import ApiClient
    from ..integration.file_local_article_repository import FileLocalArticleRepository
    from ..integration.file_trainer_repository import FileTrainerRepository
    from ..integration.file_ziti_repository import FileZitiRepository
    from ..integration.qt_local_text_loader import QtLocalTextLoader
    from ..integration.ott_repo_manifest import RepoManifestCache
    from ..integration.ott_federation_provider import OttFederationProvider
    from ..integration.smart_router import SmartRouteSelector
    from ..integration.secure_token_store import SecureTokenStore
    from ..integration.refresh_scheduler import RefreshScheduler
    from ..integration.wenlai_provider import WenlaiProvider
    from ..integration.llm_text_provider import LlmTextProvider
    from ..ports.key_listener import KeyListener
    from ..ports.ott_segment_provider_factory import OttSegmentProviderFactory
    from ..presentation.adapters.char_stats_adapter import CharStatsAdapter
    from ..presentation.adapters.font_adapter import FontAdapter
    from ..presentation.adapters.local_article_adapter import LocalArticleAdapter
    from ..presentation.adapters.text_adapter import TextAdapter
    from ..presentation.adapters.trainer_adapter import TrainerAdapter
    from ..presentation.adapters.typing_adapter import TypingAdapter
    from ..presentation.adapters.upload_text_adapter import UploadTextAdapter
    from ..presentation.adapters.wenlai_adapter import WenlaiAdapter
    from ..presentation.adapters.registry_adapter import RegistryAdapter
    from ..presentation.adapters.ai_text_adapter import AiTextAdapter
    from ..presentation.adapters.update_adapter import UpdateAdapter
    from ..presentation.adapters.ziti_adapter import ZitiAdapter


# ---------------------------------------------------------------------------
# Dataclass bundles
# ---------------------------------------------------------------------------


@dataclass
class Infra:
    wenlai_api_client: ApiClient
    local_text_loader: QtLocalTextLoader
    token_store: SecureTokenStore


@dataclass
class Repos:
    local_article: FileLocalArticleRepository
    ziti: FileZitiRepository
    trainer: FileTrainerRepository


@dataclass
class Providers:
    manifest_cache: RepoManifestCache
    federation: OttFederationProvider
    wenlai: WenlaiProvider
    llm: LlmTextProvider
    # OTT 与 OTA 共用一份实时路由统计，避免两个网络子系统各自冷启动。
    router: "SmartRouteSelector | None" = None


@dataclass
class Gateways:
    score: ScoreGateway
    text_source: TextSourceGateway
    wenlai: WenlaiGateway
    local_article: LocalArticleGateway
    ziti: ZitiGateway
    trainer: TrainerGateway
    typing_totals: TypingTotalsGateway
    typing_history: TypingHistoryGateway


@dataclass
class UseCases:
    load_text: LoadTextUseCase
    load_wenlai_text: LoadWenlaiTextUseCase
    load_local_article_segment: LoadLocalArticleSegmentUseCase
    load_trainer_segment: LoadTrainerSegmentUseCase
    generate_ai_text: GenerateAiTextUseCase


@dataclass
class Services:
    char_stats: CharStatsService
    typing: TypingService


@dataclass
class Adapters:
    typing: TypingAdapter
    text: TextAdapter
    char_stats: CharStatsAdapter
    wenlai: WenlaiAdapter
    ai_text: AiTextAdapter
    local_article: LocalArticleAdapter
    ziti: ZitiAdapter
    trainer: TrainerAdapter
    font: FontAdapter
    registry: RegistryAdapter
    upload_text: UploadTextAdapter
    key_listener: KeyListener | None
    # OttSegmentProvider 工厂（Bridge 分片会话用），container 装配一次、复用同一实现
    ott_segment_provider_factory: "OttSegmentProviderFactory | None" = None
    # OTA 更新适配层（ADR-014）；并行 lane 未提供 update_checker 时为空
    update: "UpdateAdapter | None" = None
    # 常驻到期调度器（生命周期跟随 container，防 GC 后自动刷新失效）
    scheduler: "RefreshScheduler | None" = None


# ---------------------------------------------------------------------------
# Factory functions
# ---------------------------------------------------------------------------

# 晴发文 client 超时（秒）。原 server `api_timeout` 配置已随 typetype-server 耦合移除，
# 晴发文/AI 分别使用各自独立 client 的默认超时。
_WENLAI_HTTP_TIMEOUT = 20.0


def create_infra(runtime_config: RuntimeConfig) -> Infra:
    from ..infrastructure.api_client import ApiClient
    from ..integration.qt_local_text_loader import QtLocalTextLoader
    from ..integration.secure_token_store import SecureTokenStore
    from ..application.gateways.wenlai_gateway import WenlaiGateway

    wenlai_api_client = ApiClient(timeout=_WENLAI_HTTP_TIMEOUT)
    local_text_loader = QtLocalTextLoader()
    token_store = SecureTokenStore()
    # 预读 token 到缓存
    token_store.get_token("current_user")
    token_store.get_token(WenlaiGateway.TOKEN_KEY)
    return Infra(
        wenlai_api_client=wenlai_api_client,
        local_text_loader=local_text_loader,
        token_store=token_store,
    )


def create_repos() -> Repos:
    from ..integration.file_local_article_repository import FileLocalArticleRepository
    from ..integration.file_ziti_repository import FileZitiRepository
    from ..integration.file_trainer_repository import FileTrainerRepository

    bundled_texts_dir = resource_path("resources", "texts")
    return Repos(
        local_article=FileLocalArticleRepository(
            user_texts_dir(), bundled_source_dir=bundled_texts_dir
        ),
        ziti=FileZitiRepository(user_ziti_dir()),
        trainer=FileTrainerRepository(user_trainer_dir()),
    )


def create_providers(runtime_config: RuntimeConfig, infra: Infra) -> Providers:
    from ..infrastructure.api_client import ApiClient
    from ..integration.ott_repo_manifest import RepoManifestCache
    from ..integration.ott_federation_provider import OttFederationProvider
    from ..integration.wenlai_provider import WenlaiProvider
    from ..integration.llm_text_provider import LlmTextProvider
    from ..application.gateways.wenlai_gateway import WenlaiGateway
    from ..integration.qt_async_executor import QtAsyncExecutor
    from .app_paths import registry_cache_dir
    import httpx

    def _get_wenlai_token() -> str:
        return infra.token_store.get_token(WenlaiGateway.TOKEN_KEY) or ""

    def _get_ai_api_key() -> str:
        return infra.token_store.get_token("ai_api_key") or ""

    # AI 使用独立 client，超时不同于晴发文 client（LLM 生成较慢）
    ai_api_client = ApiClient(timeout=runtime_config.ai.timeout)

    # OTT Repo 控制面：manifest 缓存 + 联邦聚合层
    manifest_async_executor = QtAsyncExecutor()
    # 智能路由：按实时延迟/连通性在原始地址 / jsDelivr CDN / 配置的镜像前缀
    # / manifest mirrors 间选路（刷新系统防超时核心）
    from ..integration.smart_router import SmartRouteSelector

    smart_router = SmartRouteSelector(runtime_config.ott)
    manifest_cache = RepoManifestCache(
        cache_dir=registry_cache_dir() / "repos",
        http_client=httpx.Client(timeout=10.0, trust_env=False, follow_redirects=False),
        async_executor=manifest_async_executor,
        runtime_config=runtime_config,
        router=smart_router,
    )
    federation = OttFederationProvider(
        runtime_config=runtime_config,
        manifest_cache=manifest_cache,
        max_content_bytes=runtime_config.ott.max_content_bytes,
        async_executor=manifest_async_executor,
        router=smart_router,
    )

    return Providers(
        manifest_cache=manifest_cache,
        federation=federation,
        router=smart_router,
        wenlai=WenlaiProvider(
            api_client=infra.wenlai_api_client,
            base_url=runtime_config.wenlai.base_url,
            token_provider=_get_wenlai_token,
        ),
        llm=LlmTextProvider(
            api_client=ai_api_client,
            api_key_provider=_get_ai_api_key,
            base_url=runtime_config.ai.base_url,
            model=runtime_config.ai.model,
            api_format=runtime_config.ai.api_format,
            max_chars=runtime_config.ai.max_chars,
        ),
    )


def create_gateways(
    runtime_config: RuntimeConfig,
    providers: Providers,
    infra: Infra,
    repos: Repos,
    clipboard: Any,
) -> Gateways:
    from ..application.gateways.score_gateway import ScoreGateway
    from ..application.gateways.text_source_gateway import TextSourceGateway
    from ..application.gateways.wenlai_gateway import WenlaiGateway
    from ..application.gateways.local_article_gateway import LocalArticleGateway
    from ..application.gateways.ziti_gateway import ZitiGateway
    from ..application.gateways.trainer_gateway import TrainerGateway
    from ..application.gateways.typing_history_gateway import TypingHistoryGateway
    from ..application.gateways.typing_totals_gateway import TypingTotalsGateway
    from ..integration.json_typing_history_store import JsonTypingHistoryStore
    from ..integration.json_typing_totals_store import JsonTypingTotalsStore

    return Gateways(
        score=ScoreGateway(clipboard=clipboard, runtime_config=runtime_config),
        text_source=TextSourceGateway(
            runtime_config=runtime_config,
            local_text_loader=infra.local_text_loader,
        ),
        wenlai=WenlaiGateway(
            runtime_config=runtime_config,
            provider=providers.wenlai,
            token_store=infra.token_store,
        ),
        local_article=LocalArticleGateway(repository=repos.local_article),
        ziti=ZitiGateway(repository=repos.ziti),
        trainer=TrainerGateway(repository=repos.trainer),
        typing_totals=TypingTotalsGateway(
            store=JsonTypingTotalsStore(typing_totals_path())
        ),
        typing_history=TypingHistoryGateway(
            store=JsonTypingHistoryStore(typing_history_path()),
            max_records=runtime_config.typing_history_max_records,
        ),
    )


def create_use_cases(
    gateways: Gateways,
    repos: Repos,
    providers: Providers,
    clipboard: Any,
) -> UseCases:
    from ..application.usecases.load_text_usecase import LoadTextUseCase
    from ..application.usecases.load_wenlai_text_usecase import LoadWenlaiTextUseCase
    from ..application.usecases.load_local_article_segment_usecase import (
        LoadLocalArticleSegmentUseCase,
    )
    from ..application.usecases.load_trainer_segment_usecase import (
        LoadTrainerSegmentUseCase,
    )
    from ..application.usecases.generate_ai_text_usecase import GenerateAiTextUseCase
    from ..domain.services.trainer_service import TrainerService
    from ..integration.sqlite_char_stats_repository import SqliteCharStatsRepository
    from .app_paths import char_stats_db_path

    trainer_service = TrainerService(repository=repos.trainer)
    char_stats_repo = SqliteCharStatsRepository(db_path=str(char_stats_db_path()))
    return UseCases(
        load_text=LoadTextUseCase(
            text_gateway=gateways.text_source,
            clipboard_reader=clipboard,
        ),
        load_wenlai_text=LoadWenlaiTextUseCase(gateway=gateways.wenlai),
        load_local_article_segment=LoadLocalArticleSegmentUseCase(
            gateway=gateways.local_article,
        ),
        load_trainer_segment=LoadTrainerSegmentUseCase(service=trainer_service),
        generate_ai_text=GenerateAiTextUseCase(
            llm_provider=providers.llm,
            char_stats_repo=char_stats_repo,
        ),
    )


def create_services(infra: Infra, runtime_config: RuntimeConfig) -> Services:
    from ..domain.services.char_stats_service import CharStatsService
    from ..domain.services.typing_service import TypingService
    from ..integration.qt_async_executor import QtAsyncExecutor
    from ..integration.sqlite_char_stats_repository import SqliteCharStatsRepository

    # CharStats
    async_executor = QtAsyncExecutor()
    char_stats_repo = SqliteCharStatsRepository(db_path=str(char_stats_db_path()))
    char_stats_service = CharStatsService(
        repository=char_stats_repo,
        async_executor=async_executor,
    )
    common_chars = load_common_chars()
    if common_chars:
        char_stats_service.warm_chars(common_chars)

    typing_service = TypingService(
        char_stats_service=char_stats_service,
        penalized_speed_provider=lambda: bool(
            runtime_config.typing.penalized_speed_enabled
        ),
    )

    return Services(
        char_stats=char_stats_service,
        typing=typing_service,
    )


def _build_registry_index_fetcher(runtime_config, providers):
    """发现页注册表索引的缓存抓取器（D1-part2）。

    走 OttCachedFetcher 缓存层（命中直接返回、过期先给旧值、force 才绕过
    缓存读），缓存目录与订阅 manifest 缓存并列在 registry_cache_dir() 下；
    路由复用 OTT 与 OTA 共用的 SmartRouteSelector（原始 → jsDelivr 等）。
    """
    from ..integration.ott_cached_fetcher import OttCachedFetcher
    from .app_paths import registry_cache_dir
    import httpx

    return OttCachedFetcher(
        config=runtime_config.ott,
        cache_dir=registry_cache_dir() / "registry-index",
        http_client=httpx.Client(timeout=10.0, trust_env=False, follow_redirects=False),
        async_executor=None,
        router=providers.router,
    )


def create_adapters(
    services: Services,
    gateways: Gateways,
    use_cases: UseCases,
    providers: Providers,
    infra: Infra,
    runtime_config: RuntimeConfig,
) -> Adapters:
    from ..application.session_context import TypingSessionContext
    from ..integration.file_font_repository import FileFontRepository
    from ..integration.ott_segment_provider_factory import OttSegmentProviderFactory
    from ..integration.segment_provider_factory import SegmentProviderFactory
    from ..integration.system_identifier import SystemIdentifier
    from ..integration.key_listener_factory import create_key_listener
    from ..integration.global_key_listener import GlobalKeyListener
    from ..integration.mac_key_listener import MacKeyListener
    from ..presentation.adapters.typing_adapter import TypingAdapter
    from ..presentation.adapters.text_adapter import TextAdapter
    from ..presentation.adapters.char_stats_adapter import CharStatsAdapter
    from ..presentation.adapters.wenlai_adapter import WenlaiAdapter
    from ..presentation.adapters.ai_text_adapter import AiTextAdapter
    from ..presentation.adapters.local_article_adapter import LocalArticleAdapter
    from ..presentation.adapters.ziti_adapter import ZitiAdapter
    from ..presentation.adapters.trainer_adapter import TrainerAdapter
    from ..presentation.adapters.font_adapter import FontAdapter
    from ..presentation.adapters.registry_adapter import RegistryAdapter
    from ..presentation.adapters.upload_text_adapter import UploadTextAdapter
    from ..presentation.adapters.update_adapter import UpdateAdapter
    from ..application.gateways.font_gateway import FontGateway
    from ..integration.qt_async_executor import QtAsyncExecutor
    from ..integration.entry_snapshot_store import EntrySnapshotStore
    from ..integration.refresh_scheduler import RefreshScheduler
    from ..integration.source_status_store import SourceStatusStore
    from ..application.services.snapshot_catalog_service import SnapshotCatalogService
    from .app_paths import registry_cache_dir

    # Session context
    session_context = TypingSessionContext()

    # Adapters
    typing_adapter = TypingAdapter(
        typing_service=services.typing,
        score_gateway=gateways.score,
        session_context=session_context,
        runtime_config=runtime_config,
    )
    text_adapter = TextAdapter(
        runtime_config=runtime_config,
        load_text_usecase=use_cases.load_text,
        # TextSessionUseCase 只依赖 Port 协议，具体 provider 由工厂创建
        segment_provider_factory=SegmentProviderFactory(),
    )
    char_stats_adapter = CharStatsAdapter(char_stats_service=services.char_stats)
    wenlai_adapter = WenlaiAdapter(
        gateway=gateways.wenlai,
        load_usecase=use_cases.load_wenlai_text,
    )
    ai_text_adapter = AiTextAdapter(
        usecase=use_cases.generate_ai_text,
        llm_provider=providers.llm,
        runtime_config=runtime_config,
        token_store=infra.token_store,
    )
    local_article_adapter = LocalArticleAdapter(
        gateway=gateways.local_article,
        load_segment_usecase=use_cases.load_local_article_segment,
    )
    ziti_adapter = ZitiAdapter(gateway=gateways.ziti)
    trainer_adapter = TrainerAdapter(
        gateway=gateways.trainer,
        load_segment_usecase=use_cases.load_trainer_segment,
    )

    # Font management
    bundled_fonts_dir = str(resource_path("resources", "fonts"))
    font_repository = FileFontRepository(
        user_dir=str(user_fonts_dir()),
        bundled_dir=bundled_fonts_dir,
    )
    font_gateway = FontGateway(repository=font_repository)
    font_adapter = FontAdapter(gateway=font_gateway)

    # OTT Repo 联邦目录适配层（订阅配置直接注入，不穿透 federation 私有字段）
    # 动态源快照目录：物化落盘 + 快照优先载入 + 用户 per-source 覆盖 + 常驻调度
    snapshot_store = EntrySnapshotStore(
        cache_dir=registry_cache_dir(), max_per_source=5
    )
    source_status_store = SourceStatusStore(cache_dir=registry_cache_dir())
    snapshot_async_executor = QtAsyncExecutor()
    snapshot_service = SnapshotCatalogService(
        federation=providers.federation,
        store=snapshot_store,
        runtime_config=runtime_config,
        async_executor=snapshot_async_executor,
        status_store=source_status_store,
    )
    refresh_scheduler = RefreshScheduler(snapshot_service)
    # 无 Qt 事件循环的 CLI/测试环境自动降级为无操作（RefreshScheduler 已容错）
    from PySide6.QtCore import QCoreApplication

    if QCoreApplication.instance() is not None:
        refresh_scheduler.start()

    registry_adapter = RegistryAdapter(
        federation=providers.federation,
        manifest_cache=providers.manifest_cache,
        runtime_config=runtime_config,
        catalog=snapshot_service,
        registry_fetcher=_build_registry_index_fetcher(runtime_config, providers),
    )

    # Upload text
    upload_text_adapter = UploadTextAdapter(
        runtime_config=runtime_config,
    )

    # Platform detection + key listener
    system_identifier = SystemIdentifier()
    os_type, display_server = system_identifier.get_system_info()
    log_info(f"系统: {os_type} 平台: {display_server}")

    key_listener = create_key_listener(
        os_type=os_type,
        display_server=display_server,
        linux_listener_factory=GlobalKeyListener,
        macos_listener_factory=MacKeyListener,
    )
    if key_listener:
        log_info("因系统平台特殊性，全局监听器已启动")

    # OTA 更新检查（ADR-014）：UpdateChecker 由并行 lane（update_checker.py）提供。
    # 若该 lane 尚未完成，update_adapter 保持 None，启动/设置页自动降级隐藏更新能力。
    update_adapter: UpdateAdapter | None = None
    try:
        from ..integration.update_checker import UpdateChecker

        update_checker = UpdateChecker(
            download_mirrors=runtime_config.update.mirrors or None,
            router=providers.router,
        )
        update_adapter = UpdateAdapter(
            update_checker=update_checker,
            runtime_config=runtime_config,
        )
    except ImportError:
        log_info("更新检查模块（update_checker.py）未就绪，更新功能暂不可用")

    return Adapters(
        typing=typing_adapter,
        text=text_adapter,
        char_stats=char_stats_adapter,
        wenlai=wenlai_adapter,
        ai_text=ai_text_adapter,
        local_article=local_article_adapter,
        ziti=ziti_adapter,
        trainer=trainer_adapter,
        font=font_adapter,
        registry=registry_adapter,
        upload_text=upload_text_adapter,
        key_listener=key_listener,
        ott_segment_provider_factory=OttSegmentProviderFactory(),
        update=update_adapter,
        scheduler=refresh_scheduler,
    )


def ensure_app_initialized() -> None:
    """确保用户可写配置文件和种子数据存在。"""
    config_path = RuntimeConfig.ensure_user_config_exists()
    log_info(f"[main] 用户配置文件: {config_path}")
    for label, seeder in [
        ("本地文库文本", ensure_user_texts_seeded),
        ("字提示方案", ensure_user_ziti_seeded),
        ("练单器词库", ensure_user_trainer_seeded),
        ("字体文件", ensure_user_fonts_seeded),
    ]:
        # ADR-749：数据根不可写时播种失败不得拖崩启动——跳过
        # 本类种子（内置文本仍可经资源路径读），下次启动重试；
        # 已播种文件永不覆盖，半途失败不留半截文件（原子复制）。
        try:
            copied = seeder()
        except OSError as exc:
            log_error(f"[main] {label}播种失败，跳过: {exc}")
            continue
        if copied:
            log_info(f"[main] 已初始化{label}: {copied} 个文件")
