from PySide6.QtCore import QObject, QThreadPool, Signal, Slot

from ...application.gateways.ziti_gateway import ZitiGateway
from ...models.dto.ziti import ZitiScheme, ZitiSchemeData
from ...utils.safe_numbers import (
    MAX_QT_INT,
    clean_bounded_text,
    clean_identity_text,
    finite_int,
)
from ...workers.base_worker import start_worker
from ...workers.ziti_worker import ZitiWorker

# ADR-718：直达面有界口径。方案名是身份（≤512 整串拒绝不截断，
# 截断即冒充另一方案）；导入 path 身份 ≤4096；enabled 只认真
# bool（"false" 字符串此前驻留为真值）；回包列表封顶、计数钳
# Qt 界、hints 只认单字键 dict，失败不写当前方案/提示状态。
_MAX_NAME_CHARS = 512
_MAX_PATH_CHARS = 4096
_MAX_MESSAGE_CHARS = 512
_MAX_SCHEMES = 1000
_MAX_HINTS = 200_000


def _valid_identity(value: object, max_len: int) -> bool:
    return (
        isinstance(value, str)
        and bool(value)
        and "\x00" not in value
        and clean_identity_text(value, max_len) == value
    )


def _clamp_count(value: object) -> int:
    return min(max(finite_int(value, 0), 0), MAX_QT_INT)


def _clean_scheme_dict(item: object) -> dict | None:
    if not isinstance(item, dict):
        return None
    name = item.get("name")
    if not _valid_identity(name, _MAX_NAME_CHARS):
        return None
    return {"name": name, "entryCount": _clamp_count(item.get("entryCount"))}


class ZitiAdapter(QObject):
    """字提示 Qt 适配层。"""

    schemesLoaded = Signal(list)
    schemesLoadFailed = Signal(str)
    schemeLoaded = Signal(str, int)
    schemeLoadFailed = Signal(str)
    schemeImportFailed = Signal(str)
    zitiStateChanged = Signal()

    def __init__(self, gateway: ZitiGateway) -> None:
        super().__init__()
        self._gateway = gateway
        self._thread_pool = QThreadPool.globalInstance()
        self._enabled = False
        self._current_scheme = ""
        self._hints: dict[str, str] = {}

    @property
    def enabled(self) -> bool:
        return self._enabled

    @property
    def current_scheme(self) -> str:
        return self._current_scheme

    @property
    def loaded_count(self) -> int:
        return len(self._hints)

    def _scheme_to_dict(self, scheme: ZitiScheme) -> dict | None:
        name = getattr(scheme, "name", None)
        if not _valid_identity(name, _MAX_NAME_CHARS):
            return None
        return {
            "name": name,
            "entryCount": _clamp_count(getattr(scheme, "entry_count", 0)),
        }

    def _list_schemes(self) -> list[dict]:
        schemes = self._gateway.list_schemes()
        if not isinstance(schemes, list):
            raise ValueError("字提示方案列表无效")
        cleaned = [self._scheme_to_dict(scheme) for scheme in schemes[:_MAX_SCHEMES]]
        return [item for item in cleaned if item is not None]

    def _load_scheme(self, name: str) -> ZitiSchemeData:
        return self._gateway.load_scheme(name)

    def _import_scheme(self, source_path: str) -> str:
        return self._gateway.import_scheme(source_path)

    def _on_schemes_loaded(self, schemes: list[dict]) -> None:
        if not isinstance(schemes, list):
            self.schemesLoadFailed.emit("加载字提示方案失败：回包无效")
            return
        cleaned = [_clean_scheme_dict(item) for item in schemes[:_MAX_SCHEMES]]
        self.schemesLoaded.emit([item for item in cleaned if item is not None])

    def _on_scheme_imported(self, name: str) -> None:
        if not _valid_identity(name, _MAX_NAME_CHARS):
            self.schemeImportFailed.emit("导入字提示方案失败：方案名无效")
            return
        # ADR-640：导入成功不另发信号——loadSchemes/loadScheme 的回包
        # （zitiSchemesLoaded/zitiSchemeLoaded）即界面反馈。
        self.loadSchemes()
        self.loadScheme(name)

    def _on_scheme_loaded(self, data: ZitiSchemeData) -> None:
        scheme = getattr(data, "scheme", None)
        name = getattr(scheme, "name", None)
        hints = getattr(data, "hints", None)
        if not _valid_identity(name, _MAX_NAME_CHARS) or not isinstance(hints, dict):
            self.schemeLoadFailed.emit("加载字提示失败：回包无效")
            return
        cleaned = {
            key: clean_bounded_text(value, _MAX_MESSAGE_CHARS)
            for key, value in list(hints.items())[:_MAX_HINTS]
            if isinstance(key, str) and len(key) == 1 and isinstance(value, str)
        }
        self._current_scheme = name
        self._hints = cleaned
        self.zitiStateChanged.emit()
        self.schemeLoaded.emit(name, len(self._hints))

    @Slot()
    def loadSchemes(self) -> None:
        worker = ZitiWorker(task=self._list_schemes, error_prefix="加载字提示方案失败")
        worker.signals.succeeded.connect(self._on_schemes_loaded)
        worker.signals.failed.connect(self.schemesLoadFailed.emit)
        start_worker(self._thread_pool, worker)

    @Slot(str)
    def loadScheme(self, name: str) -> None:
        if not _valid_identity(name, _MAX_NAME_CHARS):
            self.schemeLoadFailed.emit("加载字提示失败：方案名无效")
            return
        worker = ZitiWorker(
            task=lambda: self._load_scheme(name),
            error_prefix="加载字提示失败",
        )
        worker.signals.succeeded.connect(self._on_scheme_loaded)
        worker.signals.failed.connect(self.schemeLoadFailed.emit)
        start_worker(self._thread_pool, worker)

    @Slot(str)
    def importScheme(self, source_path: str) -> None:
        if not _valid_identity(source_path, _MAX_PATH_CHARS):
            self.schemeImportFailed.emit("导入字提示方案失败：路径无效")
            return
        worker = ZitiWorker(
            task=lambda: self._import_scheme(source_path),
            error_prefix="导入字提示方案失败",
        )
        worker.signals.succeeded.connect(self._on_scheme_imported)
        worker.signals.failed.connect(self.schemeImportFailed.emit)
        start_worker(self._thread_pool, worker)

    @Slot(bool)
    def setEnabled(self, enabled: bool) -> None:
        if not isinstance(enabled, bool):
            self.zitiStateChanged.emit()  # 回滚开关到实际值
            return
        if self._enabled == enabled:
            return
        self._enabled = enabled
        self.zitiStateChanged.emit()

    @Slot(str, result=str)
    def get_hint(self, char: str) -> str:
        if not isinstance(char, str) or not char:
            return ""
        hint = self._hints.get(char[0], "")
        return hint if isinstance(hint, str) else ""
