from PySide6.QtCore import QObject, Signal, Slot

from ...application.exception_handler import GlobalExceptionHandler
from ...application.gateways.font_gateway import FontGateway
from ...models.dto.font_entry import FontEntry
from ...utils.safe_numbers import clean_identity_text

# ADR-718：直达面有界口径。字体 path 身份 ≤4096、name/fileName
# 身份 ≤512（整串拒绝不截断，截断即指向另一字体）；回包条目
# 身份非法丢弃、isBundled 只认真 True、列表封顶；失败文案不
# 回显未校验的十万字 name。
_MAX_PATH_CHARS = 4096
_MAX_NAME_CHARS = 512
_MAX_FONTS = 1000
# ADR-844：单次批量添加上限——拖放/多选可一次带入上千文件，
# 每个字体同步复制入库（上限 64MiB），无界批量会长时间冻住
# 界面；超出部分计入失败汇总，不静默丢弃。
_MAX_BATCH_FONTS = 100


def _valid_identity(value: object, max_len: int) -> bool:
    return (
        isinstance(value, str)
        and bool(value)
        and "\x00" not in value
        and clean_identity_text(value, max_len) == value
    )


class FontAdapter(QObject):
    """字体资源 Qt 适配层。

    字体注册由 QML FontLoader 在 QML 层完成（线程安全），
    本类仅负责文件扫描、添加、删除，以及将文件信息传递给 QML。

    所有操作在主线程同步执行：字体文件操作（rename/copy/scan）
    均为本地微秒级 I/O，无需 worker 线程。worker 模式引入的
    QThreadPool + lambda 闭包生命周期问题曾导致 ``free(): invalid size``。
    """

    fontsLoaded = Signal(list)
    fontsLoadFailed = Signal(str)
    fontAdded = Signal(bool, str)  # (success, message)
    fontRemoved = Signal(bool, str)  # (success, message)

    def __init__(self, gateway: FontGateway) -> None:
        super().__init__()
        self._gateway = gateway

    def list_fonts(self) -> list[FontEntry]:
        """字体条目清洗拷贝（ADR-722）。

        网关回包非 list/抛错回空；条目逐条重建 FontEntry
        （name/file_path/file_name 身份整串拒绝、is_bundled
        只认真 True、封顶）——返回列表与条目均与网关持有
        对象断别名，mutate 不污染网关；合法条目逐字不变
        （dataclass 相等）。仅供 Bridge 删当前字体回退查找。
        """
        try:
            entries = self._gateway.list_fonts()
        except Exception:
            return []
        if not isinstance(entries, list):
            return []
        cleaned: list[FontEntry] = []
        for entry in entries[:_MAX_FONTS]:
            name = getattr(entry, "name", None)
            file_path = getattr(entry, "file_path", None)
            file_name = getattr(entry, "file_name", None)
            if not (
                _valid_identity(name, _MAX_NAME_CHARS)
                and _valid_identity(file_path, _MAX_PATH_CHARS)
                and _valid_identity(file_name, _MAX_NAME_CHARS)
            ):
                continue
            cleaned.append(
                FontEntry(
                    name=name,
                    file_path=file_path,
                    file_name=file_name,
                    is_bundled=getattr(entry, "is_bundled", None) is True,
                )
            )
        return cleaned

    def _on_fonts_scoped(self, entries: list[FontEntry]) -> None:
        """将文件条目直接传递给 QML，不调用 QFontDatabase。"""
        if not isinstance(entries, list):
            self.fontsLoadFailed.emit("加载字体失败：回包无效")
            return
        result = [
            {
                # 必须与 FileFontRepository.remove_font 的匹配键一致：path.stem
                "name": e.name,
                "filePath": e.file_path,
                "fileName": e.file_name,
                "isBundled": e.is_bundled is True,
            }
            for e in entries[:_MAX_FONTS]
            if _valid_identity(getattr(e, "name", None), _MAX_NAME_CHARS)
            and _valid_identity(getattr(e, "file_path", None), _MAX_PATH_CHARS)
            and _valid_identity(getattr(e, "file_name", None), _MAX_NAME_CHARS)
        ]
        self.fontsLoaded.emit(result)

    @Slot()
    def loadFonts(self) -> None:
        try:
            entries = self._gateway.list_fonts()
            self._on_fonts_scoped(entries)
        except Exception as e:
            self.fontsLoadFailed.emit(GlobalExceptionHandler.handle(e))

    @Slot(str)
    def addFont(self, file_path: str) -> None:
        if not _valid_identity(file_path, _MAX_PATH_CHARS):
            self.fontAdded.emit(False, "字体路径无效")
            return
        try:
            self._gateway.add_font(file_path)
            self.fontAdded.emit(True, "字体添加成功")
            self.loadFonts()
        except Exception as e:
            self.fontAdded.emit(False, GlobalExceptionHandler.handle(e))

    def addFonts(self, file_paths: list) -> None:
        """批量添加字体（ADR-844）：逐个入库、只发一次汇总。

        逐个调 addFont 的问题：fontAdded 成功清错误行、失败
        写错误行，批量里先失败后成功会把失败抹掉，用户只
        看见少了字体却不知道为什么。故批量路径收集全部
        结果后发一条汇总 fontAdded：全成功 success=True；
        有失败 success=False 且文案带成功/失败计数与每个
        失败文件的主干名+原因（错误行承接，列表同时显示
        已添加的）。重复路径去重（同一文件拖入两次只算
        一次）；非法路径计失败；超出 _MAX_BATCH_FONTS 的
        部分计失败并在文案注明。任一成功后 loadFonts 一次
        （与单加成功刷新口径一致，失败不刷新）。
        """
        if not isinstance(file_paths, (list, tuple)):
            self.fontAdded.emit(False, "字体路径无效")
            return
        seen: set[str] = set()
        paths: list[str] = []
        for value in file_paths:
            if isinstance(value, str) and value in seen:
                continue
            if isinstance(value, str):
                seen.add(value)
            paths.append(value)
        overflow = max(0, len(paths) - _MAX_BATCH_FONTS)
        paths = paths[:_MAX_BATCH_FONTS]
        added = 0
        failures: list[str] = []
        for value in paths:
            if not _valid_identity(value, _MAX_PATH_CHARS):
                failures.append("（无效路径）")
                continue
            try:
                self._gateway.add_font(value)
                added += 1
            except Exception as e:
                name = value.replace(chr(92), "/").rsplit("/", 1)[-1]
                failures.append(f"{name}：{GlobalExceptionHandler.handle(e)}")
        failed = len(failures) + overflow
        if failed == 0:
            message = f"已添加 {added} 个字体"
        else:
            detail = "；".join(failures)
            if overflow:
                detail = (detail + "；" if detail else "") + (
                    f"另有 {overflow} 个超出单次上限 {_MAX_BATCH_FONTS}"
                )
            message = f"已添加 {added} 个，{failed} 个失败：{detail}"
            if len(message) > 1000:
                message = message[:999] + "…"
        self.fontAdded.emit(failed == 0, message)
        if added:
            self.loadFonts()

    @Slot(str)
    def removeFont(self, name: str) -> None:
        if not _valid_identity(name, _MAX_NAME_CHARS):
            self.fontRemoved.emit(False, "字体名称不能为空")
            return
        try:
            ok = self._gateway.remove_font(name)
            # ADR-722：只认真 True（"false" 不冒充删除成功）。
            if ok is True:
                self.fontRemoved.emit(True, f"已删除字体: {name}")
                self.loadFonts()
            else:
                self.fontRemoved.emit(False, f"字体不存在: {name}")
        except Exception as e:
            self.fontRemoved.emit(False, GlobalExceptionHandler.handle(e))
