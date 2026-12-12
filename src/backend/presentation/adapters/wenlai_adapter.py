from PySide6.QtCore import QObject, QThreadPool, QTimer, Signal, Slot

from ...application.gateways.wenlai_gateway import WenlaiGateway
from ...application.usecases.load_wenlai_text_usecase import (
    LoadWenlaiTextUseCase,
    WenlaiLoadResult,
)
from ...models.dto.wenlai_dto import WenlaiText
from ...ports.wenlai_provider import WenlaiAuthRequiredError
from ...utils.safe_numbers import (
    MAX_QT_INT,
    clean_bounded_text,
    clean_identity_text,
    finite_int,
)
from ...utils.text_normalize import prepare_typing_text
from ...workers.base_worker import BaseWorker, WorkerReleaseProxy, retain_worker

# ADR-718：直达面有界口径。base_url 身份 ≤4096（config
# _MAX_URL_CHARS）、category ≤512（_MAX_LABEL_CHARS）、length
# 0–1000000 / difficulty 0–1000（config 值域）、segment_mode
# 只认枚举、strict_length 只认真 bool；任一毒化整动作拒绝、
# 不落盘，只发 configChanged 回滚。login 凭据形状先校验再
# 派发 worker。回包列表封顶、身份拒绝、计数钳 Qt 界、展示
# 截断；载文回包 content 只认 str，失败不写当前文本状态。
_MAX_URL_CHARS = 4096
_MAX_LABEL_CHARS = 512
_MAX_PASSWORD_CHARS = 4096
_MAX_MESSAGE_CHARS = 512
_MAX_OPTIONS = 1000
_SEGMENT_MODES = frozenset({"manual", "auto"})


def _valid_identity(value: object, max_len: int) -> bool:
    return (
        isinstance(value, str)
        and bool(value)
        and "\x00" not in value
        and clean_identity_text(value, max_len) == value
    )


def _valid_int(value: object, low: int, high: int) -> bool:
    return (
        isinstance(value, int) and not isinstance(value, bool) and low <= value <= high
    )


def _clamp_count(value: object) -> int:
    return min(max(finite_int(value, 0), 0), MAX_QT_INT)


def _bounded_message(message: object, fallback: str) -> str:
    if not isinstance(message, str) or not message:
        return fallback
    return message[:_MAX_MESSAGE_CHARS]


class WenlaiAdapter(QObject):
    """晴发文 Qt 适配层。"""

    TEXT_REQUEST_TIMEOUT_MS = 30_000

    textLoaded = Signal(str, str)  # content, title
    loadFailed = Signal(str)
    loadingChanged = Signal()
    loginResult = Signal(bool, str)
    loginStateChanged = Signal()
    configChanged = Signal()
    difficultiesLoaded = Signal(list)
    categoriesLoaded = Signal(list)
    # ADR-633：难度/分类刷新失败单独路由到设置页，不再冒充载文失败
    # （kind: "difficulties" / "categories"，供 QML 分别清/显错误行）。
    optionsLoadFailed = Signal(str, str)

    def __init__(
        self,
        gateway: WenlaiGateway,
        load_usecase: LoadWenlaiTextUseCase,
    ):
        super().__init__()
        self._gateway = gateway
        self._load_usecase = load_usecase
        self._thread_pool = QThreadPool.globalInstance()
        self._loading = False
        self._active_worker_count = 0
        self._active_workers: set[BaseWorker] = set()
        self._release_proxies: dict[int, WorkerReleaseProxy] = {}
        self._text_loading = False
        self._current_text: WenlaiText | None = None
        self._is_active = False
        self._text_request_generation = 0

    @property
    def loading(self) -> bool:
        return self._loading

    @property
    def text_loading(self) -> bool:
        return self._text_loading

    @property
    def logged_in(self) -> bool:
        return self._gateway.is_logged_in()

    @property
    def current_user(self) -> str:
        config = self._gateway.config
        return clean_bounded_text(
            config.display_name or config.username, _MAX_LABEL_CHARS
        )

    @property
    def is_active(self) -> bool:
        return self._is_active

    @property
    def current_text(self) -> WenlaiText | None:
        return self._current_text

    def _next_text_request_generation(self) -> int:
        self._text_request_generation += 1
        return self._text_request_generation

    def _is_current_text_request(self, request_generation: int) -> bool:
        return request_generation == self._text_request_generation

    def clear_active(self) -> None:
        self._next_text_request_generation()
        self._set_text_loading(False)
        if self._current_text is None and not self._is_active:
            return
        self._current_text = None
        self._is_active = False
        self.configChanged.emit()

    @property
    def base_url(self) -> str:
        return clean_bounded_text(self._gateway.config.base_url, _MAX_URL_CHARS)

    @property
    def length(self) -> int:
        return _clamp_count(self._gateway.config.length)

    @property
    def difficulty_level(self) -> int:
        return _clamp_count(self._gateway.config.difficulty_level)

    @property
    def category(self) -> str:
        return clean_bounded_text(self._gateway.config.category, _MAX_LABEL_CHARS)

    @property
    def segment_mode(self) -> str:
        mode = self._gateway.config.segment_mode
        return mode if isinstance(mode, str) and mode in _SEGMENT_MODES else "manual"

    @property
    def strict_length(self) -> bool:
        return self._gateway.config.strict_length is True

    def _set_loading(self, loading: bool) -> None:
        if self._loading != loading:
            self._loading = loading
            self.loadingChanged.emit()

    def _set_text_loading(self, loading: bool) -> None:
        if self._text_loading != loading:
            self._text_loading = loading
            self.loadingChanged.emit()

    def _begin_worker(self) -> None:
        self._active_worker_count += 1
        self._set_loading(True)

    def _finish_worker(self) -> None:
        self._active_worker_count = max(0, self._active_worker_count - 1)
        self._set_loading(self._active_worker_count > 0)

    def _run_worker(self, task, error_prefix: str) -> BaseWorker:
        # ADR-633：失败信号一律由调用方按来源接（登录/选项/载文分流），
        # 本函数不再默认接 _on_failed——此前默认接线正是双发与串报的根源。
        self._begin_worker()
        worker = BaseWorker(task=task, error_prefix=error_prefix)
        self._track_worker(worker)
        worker.signals.finished.connect(self._finish_worker)
        self._thread_pool.start(worker)
        return worker

    def _track_worker(self, worker: BaseWorker) -> None:
        worker.setAutoDelete(False)
        self._active_workers.add(worker)
        proxy = WorkerReleaseProxy(self, worker, self._release_worker)
        self._release_proxies[id(worker)] = proxy
        worker.signals.finished.connect(proxy.release)
        retain_worker(worker)

    def _release_worker(self, worker: BaseWorker) -> None:
        self._active_workers.discard(worker)
        self._release_proxies.pop(id(worker), None)

    def _run_text_worker(self, task, error_prefix: str) -> BaseWorker | None:
        if self._text_loading:
            return None
        request_generation = self._next_text_request_generation()
        self._set_text_loading(True)
        QTimer.singleShot(
            self.TEXT_REQUEST_TIMEOUT_MS,
            lambda generation=request_generation: self._on_text_request_timeout(
                generation
            ),
        )
        worker = self._run_worker(task, error_prefix)
        worker.signals.succeeded.connect(
            lambda result, generation=request_generation: (
                self._on_text_loaded_for_request(generation, result)
            )
        )
        worker.signals.failed.connect(
            lambda message, generation=request_generation: (
                self._on_text_failed_for_request(generation, message)
            )
        )
        worker.signals.finished.connect(
            lambda generation=request_generation: self._finish_text_request(generation)
        )
        return worker

    def _finish_text_request(self, request_generation: int) -> None:
        if self._is_current_text_request(request_generation):
            self._set_text_loading(False)

    def _on_text_request_timeout(self, request_generation: int) -> None:
        if (
            not self._is_current_text_request(request_generation)
            or not self._text_loading
        ):
            return
        self._next_text_request_generation()
        self._set_text_loading(False)
        self.loadFailed.emit("晴发文请求超时，请稍后重试")

    def _on_failed(self, message: str) -> None:
        message = _bounded_message(message, "晴发文载文失败")
        if self._is_auth_required_failure(message):
            self._handle_auth_required_failure()
        self.loadFailed.emit(message)

    def _is_auth_required_failure(self, message: str) -> bool:
        if not isinstance(message, str):
            return False
        auth_markers = (
            "请先在设置页登录晴发文",
            "登录已过期",
            "认证失效",
            "未登录",
            "token",
            "401",
            WenlaiAuthRequiredError.__name__,
        )
        return any(marker in message for marker in auth_markers)

    def _handle_auth_required_failure(self) -> None:
        self._next_text_request_generation()
        self._set_text_loading(False)
        self._gateway.logout()
        self._current_text = None
        self._is_active = False
        self.loginStateChanged.emit()
        self.configChanged.emit()

    def _on_text_loaded(self, result: WenlaiLoadResult) -> None:
        text = getattr(result, "text", None)
        content = getattr(text, "content", None)
        if not isinstance(content, str):
            # 失败不写状态：当前文本/is_active 保持原样。
            self.loadFailed.emit("晴发文载文失败：回包无效")
            return
        self._current_text = text
        self._is_active = True
        self.configChanged.emit()
        self.textLoaded.emit(
            prepare_typing_text(content),
            clean_bounded_text(getattr(text, "display_title", ""), _MAX_LABEL_CHARS),
        )

    def _on_text_loaded_for_request(
        self,
        request_generation: int,
        result: WenlaiLoadResult,
    ) -> None:
        if not self._is_current_text_request(request_generation):
            return
        self._set_text_loading(False)
        self._on_text_loaded(result)

    def _on_text_failed_for_request(
        self,
        request_generation: int,
        message: str,
    ) -> None:
        if not self._is_current_text_request(request_generation):
            if self._is_auth_required_failure(message):
                self._handle_auth_required_failure()
            return
        self._set_text_loading(False)
        self._on_failed(message)

    @Slot(str, str)
    def login(self, username: str, password: str) -> None:
        # ADR-633：登录失败只走 loginResult（对话框内错误行）。此前还
        # 会发 loadFailed——打字页/载文中心误报载文失败，且失败文案含
        # 401/token 等标记时会误登出既有会话、清当前文本。
        # ADR-718：凭据形状先校验，毒化不派发 worker。
        if not _valid_identity(username, _MAX_LABEL_CHARS) or not _valid_identity(
            password, _MAX_PASSWORD_CHARS
        ):
            self.loginResult.emit(False, "晴发文登录失败：用户名或密码无效")
            return
        worker = self._run_worker(
            lambda: self._gateway.login(username, password),
            "晴发文登录失败",
        )
        worker.signals.succeeded.connect(self._on_login_succeeded)
        worker.signals.failed.connect(
            lambda message: self.loginResult.emit(
                False, _bounded_message(message, "晴发文登录失败")
            )
        )

    def _on_login_succeeded(self, _result) -> None:
        self.loginStateChanged.emit()
        self.loginResult.emit(True, "晴发文登录成功")
        self.refreshDifficulties()
        self.refreshCategories()

    @Slot()
    def logout(self) -> None:
        self._next_text_request_generation()
        self._set_text_loading(False)
        self._gateway.logout()
        self._current_text = None
        self._is_active = False
        self.configChanged.emit()
        self.loginStateChanged.emit()

    @Slot()
    def loadRandomText(self) -> None:
        self._run_text_worker(
            self._load_usecase.load_random,
            "晴发文载文失败",
        )

    @Slot()
    def loadNextSegment(self) -> None:
        self._load_adjacent("next")

    @Slot()
    def loadPrevSegment(self) -> None:
        self._load_adjacent("prev")

    def _load_adjacent(self, direction: str) -> None:
        if self._text_loading:
            return
        if self._current_text is None:
            self.loadFailed.emit("请先加载晴发文文本")
            return
        current_text = self._current_text
        self._run_text_worker(
            lambda: self._load_usecase.load_adjacent(current_text, direction),
            "晴发文换段失败",
        )

    def _on_options_failed(self, kind: str, message: str) -> None:
        # ADR-633：选项刷新失败进设置页错误行；认证失效仍登出清态。
        message = _bounded_message(message, "晴发文选项加载失败")
        if self._is_auth_required_failure(message):
            self._handle_auth_required_failure()
        self.optionsLoadFailed.emit(kind, message)

    @Slot()
    def refreshDifficulties(self) -> None:
        worker = self._run_worker(self._gateway.get_difficulties, "晴发文难度加载失败")
        worker.signals.succeeded.connect(self._on_difficulties_loaded)
        worker.signals.failed.connect(
            lambda message: self._on_options_failed("difficulties", message)
        )

    def _on_difficulties_loaded(self, items) -> None:
        if not isinstance(items, list):
            self._on_options_failed("difficulties", "晴发文难度加载失败：回包无效")
            return
        self.difficultiesLoaded.emit(
            [
                {
                    "id": item.id,
                    "name": clean_bounded_text(item.name, _MAX_LABEL_CHARS),
                    "count": _clamp_count(item.count),
                }
                for item in items[:_MAX_OPTIONS]
                if _valid_int(getattr(item, "id", None), 0, MAX_QT_INT)
            ]
        )

    @Slot()
    def refreshCategories(self) -> None:
        worker = self._run_worker(self._gateway.get_categories, "晴发文分类加载失败")
        worker.signals.succeeded.connect(self._on_categories_loaded)
        worker.signals.failed.connect(
            lambda message: self._on_options_failed("categories", message)
        )

    def _on_categories_loaded(self, items) -> None:
        if not isinstance(items, list):
            self._on_options_failed("categories", "晴发文分类加载失败：回包无效")
            return
        self.categoriesLoaded.emit(
            [
                {
                    "code": item.code,
                    "name": clean_bounded_text(item.name, _MAX_LABEL_CHARS),
                }
                for item in items[:_MAX_OPTIONS]
                if _valid_identity(getattr(item, "code", None), _MAX_LABEL_CHARS)
            ]
        )

    @Slot(str, int, int, str, str, bool)
    def updateConfig(
        self,
        base_url: str,
        length: int,
        difficulty_level: int,
        category: str,
        segment_mode: str,
        strict_length: bool,
    ) -> None:
        if (
            not _valid_identity(base_url, _MAX_URL_CHARS)
            or not _valid_int(length, 0, 1_000_000)
            or not _valid_int(difficulty_level, 0, 1000)
            or not (
                isinstance(category, str)
                and "\x00" not in category
                and len(category) <= _MAX_LABEL_CHARS
            )
            or not (isinstance(segment_mode, str) and segment_mode in _SEGMENT_MODES)
            or not isinstance(strict_length, bool)
        ):
            self.configChanged.emit()  # 回滚控件到实际值，不落盘
            return
        self._gateway.update_config(
            base_url=base_url,
            length=length,
            difficulty_level=difficulty_level,
            category=category,
            segment_mode=segment_mode,
            strict_length=strict_length,
        )
        self.configChanged.emit()
