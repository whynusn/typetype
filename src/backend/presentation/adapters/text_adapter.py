from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, QThreadPool, Signal, Slot

from ...application.exception_handler import GlobalExceptionHandler
from ...application.usecases.load_text_usecase import (
    LoadTextResult,
    LoadTextUseCase,
    TextLoadPlan,
)
from ...application.usecases.text_session_usecase import TextSessionUseCase
from ...config.runtime_config import RuntimeConfig
from ...utils.safe_numbers import (
    MAX_QT_INT,
    clamp_count,
    clamp_integral,
    clean_bounded_text,
    clean_identity_text,
    clean_text_id,
)
from ...utils.text_normalize import prepare_typing_text
from ...models.dto.text_session import SegmentResult, TextHandle, TextKind
from ...workers.base_worker import BaseWorker, WorkerReleaseProxy, retain_worker
from ...workers.text_load_worker import TextLoadWorker

if TYPE_CHECKING:
    from ...ports.segment_provider_factory import SegmentProviderFactory


# ADR-717：直达面有界口径。source_key 是身份（≤512 与 Bridge
# 同界，整串拒绝不截断；空键此前经 get_text_source 回退冒充
# 默认源载文）；slice_size/start_slice/index 只认非 bool 正 int
# （此前 None/str/list 在 <= 比较裸崩、True/3.7/巨数直达会话）；
# 回包 text_id 钳 Qt 界、source_label/segment_no 展示截断、
# 失败消息截断 512（ADR-716 同口径）。
_MAX_SOURCE_KEY_CHARS = 512
_MAX_MESSAGE_CHARS = 512
_MAX_SOURCE_OPTIONS = 1000


def _valid_slice_size(value: object) -> bool:
    return (
        isinstance(value, int)
        and not isinstance(value, bool)
        and 1 <= value <= MAX_QT_INT
    )


def _is_text_session(value: object) -> bool:
    """会话对象鸭子校验（ADR-722）：驻留后唯一派发面是
    get_segment(index, slice_size)；非对象/缺方法/方法不可调用
    一律不驻留（list/str/dict 此前驻留后取段裸崩）。"""
    return callable(getattr(value, "get_segment", None))


def _provider_total_chars(provider: object) -> int:
    """provider 总字数钳界（ADR-722）：bool 不算计数。"""
    total = provider.get_total_chars()  # type: ignore[attr-defined]
    return 0 if isinstance(total, bool) else clamp_count(total)


def _is_segment_provider(value: object) -> bool:
    """provider 鸭子校验（ADR-722，TextSegmentProvider 协议）：
    get_segment + get_total_chars 均可调用才构建会话。"""
    return callable(getattr(value, "get_segment", None)) and callable(
        getattr(value, "get_total_chars", None)
    )


class TextAdapter(QObject):
    """文本加载 Qt 适配层。

    职责：
    - Qt 信号管理
    - 线程协调（所有加载均走后台 Worker，避免主线程阻塞）
    - 错误回传
    - UI 配置展示（来源选项、默认来源）

    不负责：
    - 业务路由决策（由 LoadTextUseCase + TextSourceGateway 负责）
    """

    # 信号定义
    textLoaded = Signal(str, int, str)  # (text_content, text_id, source_label)
    textLoadFailed = Signal(str)

    def __init__(
        self,
        runtime_config: RuntimeConfig,
        load_text_usecase: LoadTextUseCase,
        segment_provider_factory: "SegmentProviderFactory | None" = None,
    ):
        super().__init__()
        self._runtime_config = runtime_config
        self._load_text_usecase = load_text_usecase
        # 由 container.py 装配注入的工厂（Adapter 只依赖 Port 协议，具体
        # provider 由工厂创建；None 时 buildFileTextSession 返回 None——
        # ADR-484：懒加载默认实现兜底已删除，直接构造不再自动获得默认实现）
        self._segment_provider_factory = segment_provider_factory
        self._text_loading = False
        self._segment_no = ""
        self._thread_pool = QThreadPool.globalInstance()
        self._load_generation = 0
        self._active_workers: set[BaseWorker] = set()
        self._release_proxies: dict[int, WorkerReleaseProxy] = {}

    def _set_text_loading(self, loading: bool) -> None:
        self._text_loading = loading

    def clear_active(self) -> None:
        """失效当前普通载文 worker。"""
        self._load_generation += 1
        self._segment_no = ""
        self._set_text_loading(False)

    def _next_load_generation(self) -> int:
        self._load_generation += 1
        return self._load_generation

    def _on_text_loaded(self, result: LoadTextResult) -> None:
        """处理文本加载成功。

        Args:
            result: LoadTextResult 对象
        """

        text = getattr(result, "text", None)
        if not isinstance(text, str):
            self.textLoadFailed.emit("加载文本失败：返回数据格式错误")
            return
        self._segment_no = clean_bounded_text(getattr(result, "segment_no", ""), 128)
        self.textLoaded.emit(
            prepare_typing_text(text),
            clean_text_id(getattr(result, "text_id", None)) or -1,
            clean_bounded_text(getattr(result, "source_label", ""), 512),
        )

    def _on_text_load_failed(self, message: str) -> None:
        self.textLoadFailed.emit(
            clean_bounded_text(message, _MAX_MESSAGE_CHARS) or "加载文本失败"
        )

    def _on_text_load_finished(self) -> None:
        self._set_text_loading(False)

    @Slot(str)
    def requestLoadText(self, source_key: str) -> None:
        """请求加载文本。

        所有加载均走后台 Worker，包括本地文件加载。
        """
        if self._text_loading:
            return
        if (
            not source_key
            or clean_identity_text(source_key, _MAX_SOURCE_KEY_CHARS) != source_key
        ):
            self._on_text_load_failed("加载文本失败：文本来源非法")
            return

        try:
            plan = self._load_text_usecase.plan_load(source_key)
        except Exception as e:
            self._on_text_load_failed(
                f"加载文本失败：{GlobalExceptionHandler.handle(e)}"
            )
            return

        self._load_async(plan)

    def _load_async(self, plan: TextLoadPlan) -> None:
        """异步执行文本加载（后台 Worker）。"""
        self._set_text_loading(True)
        load_generation = self._next_load_generation()
        worker = TextLoadWorker(
            load_text_usecase=self._load_text_usecase,
            plan=plan,
        )
        worker.signals.succeeded.connect(
            lambda result, gen=load_generation: self._on_text_loaded_for_request(
                gen, result
            )
        )
        worker.signals.failed.connect(
            lambda message, gen=load_generation: self._on_text_load_failed_for_request(
                gen, message
            )
        )
        worker.signals.finished.connect(
            lambda gen=load_generation: self._on_text_load_finished_for_request(gen)
        )
        self._start_worker(worker)

    def _start_worker(self, worker: BaseWorker) -> None:
        """持有 worker 到 finished，确保跨线程信号不会因 GC 丢失。"""
        worker.setAutoDelete(False)
        self._active_workers.add(worker)
        proxy = WorkerReleaseProxy(self, worker, self._release_worker)
        self._release_proxies[id(worker)] = proxy
        worker.signals.finished.connect(proxy.release)
        # Adapter 可能在 worker 完成前被页面销毁；全局 manager 保证
        # WorkerSignals 在 queued signal 交付前仍然有效。
        retain_worker(worker)
        self._thread_pool.start(worker)

    def _release_worker(self, worker: BaseWorker) -> None:
        self._active_workers.discard(worker)
        self._release_proxies.pop(id(worker), None)

    def _on_text_loaded_for_request(
        self, load_generation: int, result: LoadTextResult
    ) -> None:
        if load_generation != self._load_generation:
            return
        self._on_text_loaded(result)

    def _on_text_load_failed_for_request(
        self, load_generation: int, message: str
    ) -> None:
        if load_generation != self._load_generation:
            return
        self._on_text_load_failed(message)

    def _on_text_load_finished_for_request(self, load_generation: int) -> None:
        if load_generation != self._load_generation:
            return
        self._on_text_load_finished()

    @Slot()
    def loadTextFromClipboard(self) -> None:
        """从剪贴板加载文本。"""
        self._load_text_sync(self._load_text_usecase.load_from_clipboard)

    def clipboard_import_files(self) -> tuple[str, list[str]]:
        """剪贴板文件导入分类首组（ADR-852），只分类不读文件。"""
        return self._load_text_usecase.clipboard_import_files()

    def clipboard_import_groups(self) -> list[tuple[str, list[str]]]:
        """剪贴板文件导入分组分类（ADR-857），只分类不读文件。"""
        return self._load_text_usecase.clipboard_import_groups()

    def classify_import_urls(self, urls: object) -> list[tuple[str, list[str]]]:
        """拖放 file: URL 分组分类（ADR-858，文件夹展开）。"""
        return self._load_text_usecase.classify_import_urls(urls)

    def clipboard_repo_url(self) -> str:
        """剪贴板仓库订阅地址判定（ADR-853），只判定不联网。"""
        return self._load_text_usecase.clipboard_repo_url()

    def clipboard_repo_urls(self) -> list[str]:
        """剪贴板多行仓库订阅地址判定（ADR-864），只判定不联网。"""
        return self._load_text_usecase.clipboard_repo_urls()

    @Slot(str)
    def loadTextFromDroppedText(self, text: str) -> None:
        """从拖入窗口的纯文本加载（ADR-846，与剪贴板同路）。"""
        self._load_text_sync(
            lambda: self._load_text_usecase.load_from_dropped_text(text)
        )

    def _load_text_sync(self, loader) -> None:
        if self._text_loading:
            self.clear_active()

        self._set_text_loading(True)
        try:
            result = loader()
            # ADR-722：success 只认真 True（"false" 不冒充成功）。
            if getattr(result, "success", None) is True:
                self._on_text_loaded(result)
            else:
                self._on_text_load_failed(
                    f"加载文本失败：{GlobalExceptionHandler.sanitize_message(getattr(result, 'error_message', ''))}"
                )
        except Exception as e:
            self._on_text_load_failed(
                f"加载文本失败：{GlobalExceptionHandler.handle(e)}"
            )
        finally:
            self._set_text_loading(False)

    @property
    def text_loading(self) -> bool:
        # ADR-722：只认真 bool，驻留毒化不回显假 bool。
        return getattr(self, "_text_loading", False) is True

    @property
    def segment_no(self) -> str:
        return clean_bounded_text(getattr(self, "_segment_no", ""), 128)

    def _source_entries(self) -> list[object]:
        """来源条目原始列表（ADR-722）：sources 非 dict 回空，
        不在 .values() 上裸崩。"""
        config = getattr(self._runtime_config, "text_source_config", None)
        sources = getattr(config, "sources", None)
        if not isinstance(sources, dict):
            return []
        return list(sources.values())[:_MAX_SOURCE_OPTIONS]

    def get_source_options(self) -> list[dict[str, str | bool]]:
        """获取 UI 可选的来源列表（全部来源，用于载文下拉框）。

        ADR-722：条目清洗拷贝——key 身份整串拒绝（容器/十万字
        不回显）、label 展示截断 512、isLocal 只认真 True、
        列表封顶；sources 非 dict 回空。合法条目逐字不变。
        """
        options: list[dict[str, str | bool]] = []
        for source in self._source_entries():
            key = getattr(source, "key", None)
            if (
                not isinstance(key, str)
                or not key
                or "\x00" in key
                or clean_identity_text(key, _MAX_SOURCE_KEY_CHARS) != key
            ):
                continue
            options.append(
                {
                    "key": key,
                    "label": clean_bounded_text(getattr(source, "label", ""), 512),
                    "isLocal": getattr(source, "is_local", None) is True,
                }
            )
        return options

    def get_default_source_key(self) -> str:
        config = getattr(self._runtime_config, "text_source_config", None)
        # ADR-722：身份整串拒绝，毒化 default_key 回空串。
        return clean_identity_text(
            getattr(config, "default_key", ""), _MAX_SOURCE_KEY_CHARS
        )

    def get_startup_source_key(self) -> str:
        """启动自动载文优先选本地来源，避免远程默认源不可用时开屏报错。"""
        default_key = self.get_default_source_key()
        options = self.get_source_options()
        for option in options:
            if option["key"] == default_key and option["isLocal"] is True:
                return default_key
        for option in options:
            if option["isLocal"] is True:
                return str(option["key"])
        return default_key

    def get_default_source_label(self) -> str:
        """获取默认文本来源的 label。"""
        default_key = self.get_default_source_key()
        for option in self.get_source_options():
            if option["key"] == default_key:
                return str(option["label"])
        return ""

    def refresh_runtime_config(self) -> None:
        self._runtime_config.reload()

    @property
    def runtime_config(self) -> RuntimeConfig:
        """公共只读访问器：Bridge 等外部层经此读取配置，禁止直接触碰私有字段。"""
        return self._runtime_config

    def startFileTextSession(
        self,
        file_path: str,
        kind: TextKind,
        identifier: str,
        title: str,
        version: str,
        slice_size: int,
        start_slice: int = 1,
    ) -> "SegmentResult | None":
        """同步启动文件会话，供非 UI 工作线程或兼容入口使用。"""
        built = self.buildFileTextSession(
            file_path=file_path,
            kind=kind,
            identifier=identifier,
            title=title,
            version=version,
            slice_size=slice_size,
            start_slice=start_slice,
        )
        if built is None:
            return None
        usecase, result = built
        self.attachTextSession(usecase, slice_size)
        return result

    def buildFileTextSession(
        self,
        file_path: str,
        kind: TextKind,
        identifier: str,
        title: str,
        version: str,
        slice_size: int,
        start_slice: int = 1,
    ) -> "tuple[TextSessionUseCase, SegmentResult] | None":
        """构建文件会话但不替换当前会话，供 Worker 使用。"""
        if (
            not file_path
            or clean_identity_text(file_path, 4096) != file_path
            or "\x00" in file_path
            or not _valid_slice_size(slice_size)
            or not _valid_slice_size(start_slice)
            or not isinstance(kind, TextKind)
            or clean_identity_text(identifier, 4096) != identifier
            or clean_identity_text(version, 128) != version
        ):
            return None
        title = clean_bounded_text(title, 512)

        small_threshold = self._runtime_config.text_session.small_file_threshold
        factory = self._segment_provider_factory
        if not callable(getattr(factory, "create_file", None)):
            # 未注入工厂：返回 None（既有失败路径，调用方已处理 built is None）；
            # 不再懒加载默认实现（ADR-484）。ADR-722：工厂形状非法同路。
            return None
        provider = factory.create_file(file_path, small_file_threshold=small_threshold)
        if not _is_segment_provider(provider):
            return None
        total_chars = _provider_total_chars(provider)

        handle = TextHandle(
            kind=kind,
            identifier=identifier,
            title=title,
            char_count=total_chars,
            version=version,
        )
        usecase = TextSessionUseCase(
            provider,
            handle,
            full_shuffle_threshold=self._runtime_config.text_session.full_shuffle_threshold,
            segment_provider_factory=factory,
        )
        return usecase, usecase.get_segment(start_slice, slice_size)

    def startProviderTextSession(
        self,
        provider,
        kind: TextKind,
        identifier: str,
        title: str,
        version: str,
        slice_size: int,
        start_slice: int = 1,
        source_key: str = "",
    ) -> "SegmentResult | None":
        """启动统一载文会话（任意 TextSegmentProvider）。"""
        built = self.buildProviderTextSession(
            provider=provider,
            kind=kind,
            identifier=identifier,
            title=title,
            version=version,
            slice_size=slice_size,
            start_slice=start_slice,
            source_key=source_key,
        )
        if built is None:
            return None
        usecase, result = built
        self.attachTextSession(usecase, slice_size)
        return result

    def buildProviderTextSession(
        self,
        provider,
        kind: TextKind,
        identifier: str,
        title: str,
        version: str,
        slice_size: int,
        start_slice: int = 1,
        source_key: str = "",
    ) -> "tuple[TextSessionUseCase, SegmentResult] | None":
        """构建任意 TextSegmentProvider 会话，不修改当前活动会话。"""
        if (
            not _is_segment_provider(provider)
            or not _valid_slice_size(slice_size)
            or not _valid_slice_size(start_slice)
            or not isinstance(kind, TextKind)
            or clean_identity_text(identifier, 4096) != identifier
            or clean_identity_text(version, 128) != version
            or not (
                source_key == ""
                or clean_identity_text(source_key, _MAX_SOURCE_KEY_CHARS) == source_key
            )
        ):
            return None
        title = clean_bounded_text(title, 512)
        total_chars = _provider_total_chars(provider)
        handle = TextHandle(
            kind=kind,
            identifier=identifier,
            title=title,
            char_count=total_chars,
            version=version,
            source_key=source_key,
        )
        usecase = TextSessionUseCase(
            provider,
            handle,
            full_shuffle_threshold=self._runtime_config.text_session.full_shuffle_threshold,
            segment_provider_factory=self._segment_provider_factory,
        )
        result = usecase.get_segment(start_slice, slice_size)
        return usecase, result

    def attachTextSession(self, usecase: TextSessionUseCase, slice_size: int) -> None:
        """把已构建的文本会话设为当前活动会话。

        ADR-722：校验在写状态之前——非会话对象（list/str/dict/
        缺 get_segment）不驻留、不覆盖既有会话。
        """
        if not _is_text_session(usecase) or not _valid_slice_size(slice_size):
            return
        self._text_session_usecase = usecase
        self._session_slice_size = slice_size

    @property
    def text_session_usecase(self) -> TextSessionUseCase | None:
        return getattr(self, "_text_session_usecase", None)

    def get_text_session_segment(self, index: int) -> "SegmentResult | None":
        """从当前 TextSessionUseCase 按 1-based 索引取段。

        ADR-722：驻留对象/段大小再校验后才派发；回包清洗拷贝
        （content 只认 str 不设限、index/total 计数钳 Qt 界、
        bool 不算计数），非对象回包回 None 不裸崩下游。
        """
        usecase = self.text_session_usecase
        slice_size = getattr(self, "_session_slice_size", None)
        if (
            not _is_text_session(usecase)
            or not _valid_slice_size(index)
            or not _valid_slice_size(slice_size)
        ):
            return None
        result = usecase.get_segment(index, slice_size)
        content = getattr(result, "content", None)
        if not isinstance(content, str):
            return None
        return SegmentResult(
            content=content,
            index=clamp_integral(getattr(result, "index", None), 1, MAX_QT_INT, 1),
            total=clamp_integral(getattr(result, "total", None), 1, MAX_QT_INT, 1),
        )
