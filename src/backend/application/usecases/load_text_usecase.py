from dataclasses import dataclass
import re

from ...config.text_source_config import TextSourceEntry
from ...ott_sdk.normalize import classify_repo_subscription_url
from ...ports.clipboard import ClipboardReader
from ...utils.file_read import (
    MAX_LOCAL_TEXT_BYTES,
    FileTooLargeError,
    decode_local_text,
    read_bytes_limited,
)
from ...utils.import_expand import classify_import_urls, file_url_to_path
from ...utils.safe_numbers import clean_bounded_text, clean_text_id
from ...utils.text_normalize import prepare_typing_text
from ..gateways.text_source_gateway import TextSourceGateway


@dataclass(frozen=True)
class TextLoadPlan:
    """文本加载计划，持有已查找好的来源条目，避免重复查询。"""

    source_entry: TextSourceEntry


@dataclass
class LoadTextResult:
    success: bool
    text: str
    text_id: int | None = None
    source_label: str = ""
    source_key: str = ""
    error_message: str = ""
    segment_no: str = ""


class LoadTextUseCase:
    """文本加载用例 - 业务流程编排。

    职责：
    - 文本加载的业务编排入口
    - 剪贴板加载逻辑

    不负责：
    - 配置查询与路由决策（由 TextSourceGateway 负责）
    - Qt 信号、UI 状态
    """

    # 发文标记前缀（ADR-676）：不用正则 `-----第(.+?)段`——单行
    # 多个前缀且其后无「段」时，每个前缀都惰性扩张扫到行尾，
    # 二次方回溯（48K 字符实测 UI 线程冻结 ~4s）。线性 find
    # 与正则逐字等价：正则从最左前缀尝试、取其后第一个「段」；
    # 最左前缀后无「段」则更右前缀后同样无，整行必失败。
    _SEGMENT_MARK_PREFIX = "-----第"

    def __init__(
        self,
        text_gateway: TextSourceGateway,
        clipboard_reader: ClipboardReader,
    ):
        self._text_gateway = text_gateway
        self._clipboard_reader = clipboard_reader

    def plan_load(self, source_key: str) -> TextLoadPlan:
        """返回文本加载的执行计划。"""
        source_entry = self._text_gateway.plan_load(source_key)
        return TextLoadPlan(source_entry=source_entry)

    def load(self, plan: TextLoadPlan) -> LoadTextResult:
        """根据执行计划加载文本。

        Args:
            plan: 预生成的加载计划

        Returns:
            LoadTextResult: 加载结果
        """
        # ADR-719：plan/回包形状校验——success 只认真 True（"false"
        # 不冒充载文成功），内容只认 str，text_id 钳 Qt 界，标签/
        # 错误展示截断，source_key 身份整串拒绝回空。
        source_entry = getattr(plan, "source_entry", None)
        if source_entry is None:
            return LoadTextResult(success=False, text="", error_message="文本来源非法")
        result = self._text_gateway.load_from_plan(source_entry)
        if not isinstance(result, tuple) or len(result) != 3:
            return LoadTextResult(
                success=False, text="", error_message="无法读取本地文件"
            )
        success, fetched, error_message = result
        content = getattr(fetched, "content", None)
        if success is not True or not isinstance(content, str):
            return LoadTextResult(
                success=False,
                text="",
                error_message=clean_bounded_text(error_message, 512)
                or "无法读取本地文件",
            )

        # 如果远程加载返回了具体标题，使用具体标题；否则使用来源标签
        fetched_title = getattr(fetched, "title", "")
        result_title = (
            fetched_title
            if isinstance(fetched_title, str) and fetched_title
            else getattr(source_entry, "label", "")
        )
        source_key = getattr(source_entry, "key", "")

        return LoadTextResult(
            success=True,
            text=content,
            text_id=clean_text_id(getattr(fetched, "text_id", None)) or None,
            source_label=clean_bounded_text(result_title, 512),
            source_key=(
                source_key
                if isinstance(source_key, str) and len(source_key) <= 512
                else ""
            ),
        )

    # 剪贴板文件载文认的扩展名（ADR-849）：与导入对话框/
    # 拖放文本同口径（ADR-847）。
    _CLIPBOARD_TEXT_SUFFIXES = (".txt", ".md", ".markdown")

    def classify_import_urls(self, urls: object) -> list[tuple[str, list[str]]]:
        """拖放 file: URL 分组分类（ADR-858）：[(kind, urls)]。

        口径单点在 utils.import_expand：目录判定先于后缀、
        文件夹递归展开（深度/预算/隐藏/符号链接口径见
        该模块），与直拖文件合并统一封顶。供桥接
        classifyImportUrls 在拖入 entered 时同步判定，
        覆盖层角标报展开后实际收下的个数。
        """
        return classify_import_urls(urls)

    def clipboard_import_groups(self) -> list[tuple[str, list[str]]]:
        """剪贴板文件导入分组分类（ADR-857/858）：[(kind, urls)]。

        与拖放同口径（utils.import_expand 单点）：只认
        file: URL，可认文件按类型全部分组收下，复制的
        文件夹递归展开（此前文件夹粘贴静默无动作/明说
        拒绝）；组序按各类型首次出现序，组内保持用户
        排列序，封顶文本 20/字体 100/快照 20（ADR-860）。无可认
        文件回 []。只分类不读文件内容——路由与成败
        承接在 QML/桥接既有拖放路上。
        """
        return classify_import_urls(self._clipboard_urls())

    def clipboard_import_files(self) -> tuple[str, list[str]]:
        """剪贴板文件导入分类首组（ADR-852 旧口径）。

        ADR-857 起全部分组见 clipboard_import_groups；本
        方法保留首组形态供旧调用方，无可认文件回 ("", [])。
        """
        groups = self.clipboard_import_groups()
        return groups[0] if groups else ("", [])

    def clipboard_repo_urls(self) -> list[str]:
        """剪贴板文本是不是仓库订阅地址（ADR-853，ADR-864 扩多行）。

        复制的每一非空行都是可订阅的仓库主页/clone/blob/
        tree 或 manifest 地址时回规范形列表（去重、至多
        20 个），供 Ctrl+V 分流进添加订阅对话框逐个预填
        预览（不自动订阅）；混有普通文字行则整串仍是
        正文、回 []，载文路逐字不变。剪贴板含 file://
        （文件管理器复制）时文件优先、回 []——那时
        text/plain 往往是路径串，不与文件导入抢。只判定
        不联网。
        """
        if any(url.lower().startswith("file:") for url in self._clipboard_urls()):
            return []
        try:
            raw = self._clipboard_reader.text()
        except Exception:
            return []
        if not isinstance(raw, str):
            return []
        urls: list[str] = []
        for line in raw.splitlines():
            line = line.strip()
            if not line:
                continue
            normalized = classify_repo_subscription_url(line)
            if not normalized:
                return []
            if normalized not in urls:
                urls.append(normalized)
        return urls[:20]

    def clipboard_repo_url(self) -> str:
        """剪贴板首个仓库订阅地址（ADR-853 旧口径，ADR-864 起取多行首个）。"""
        urls = self.clipboard_repo_urls()
        return urls[0] if urls else ""

    def load_from_clipboard(self) -> LoadTextResult:
        """从剪贴板加载文本。

        剪贴板里是文件管理器复制的本地文件（text/uri-list
        含 file://）时按文件载文（ADR-849）：第一个可认
        文本文件（.txt/.md/.markdown）读内容载入，来源标签
        记文件名；只有不可认文件时明说拒绝——文件复制的
        text/plain 往往是路径串，绝不把路径当正文打。
        无 file://（纯文本/链接复制）走原文本路不变。
        """
        file_urls = [
            url for url in self._clipboard_urls() if url.lower().startswith("file:")
        ]
        if file_urls:
            # ADR-858：复制的文件夹展开后取第一个文本载入
            # （分类说单文本、载文也认同一展开结果，不留
            # 「分类认、载文拒」的断头）；直贴文本文件与
            # 此前同路。
            for kind, urls in self.clipboard_import_groups():
                if kind != "text":
                    continue
                path = self._clipboard_file_path(urls[0])
                if path:
                    return self._load_from_clipboard_file(path)
            return LoadTextResult(
                success=False,
                text="",
                error_message="剪贴板中的文件不是可载入的文本文件",
            )
        raw = self._clipboard_reader.text()
        return self._load_from_raw_text(
            raw if isinstance(raw, str) else "",
            source_label="剪贴板",
            empty_message="当前剪贴板无文本内容",
        )

    def _clipboard_urls(self) -> list[str]:
        """读剪贴板 URL 列表；旧 reader/毒化回包一律回空。"""
        urls_fn = getattr(self._clipboard_reader, "urls", None)
        if not callable(urls_fn):
            return []
        try:
            urls = urls_fn()
        except Exception:
            return []
        if not isinstance(urls, (list, tuple)):
            return []
        return [url for url in urls[:192] if isinstance(url, str) and url]

    @classmethod
    def _clipboard_file_path(cls, url: str) -> str:
        """file:// URL → 本地文本文件路径；不认回空串。

        解析口径单点在 utils.import_expand.file_url_to_path
        （unquote 还原、Windows 盘符/UNC），这里只加文本
        后缀判定（大小写不敏感）。
        """
        file_path = file_url_to_path(url)
        if not file_path.lower().endswith(cls._CLIPBOARD_TEXT_SUFFIXES):
            return ""
        return file_path

    def _load_from_clipboard_file(self, path: str) -> LoadTextResult:
        """读剪贴板文本文件内容载文（有界读 + 本地编码口径）。"""
        import os

        name = os.path.basename(path) or "剪贴板"
        try:
            raw = decode_local_text(read_bytes_limited(path, MAX_LOCAL_TEXT_BYTES))
        except FileTooLargeError:
            return LoadTextResult(
                success=False, text="", error_message="剪贴板中的文本文件过大"
            )
        except (OSError, ValueError):
            return LoadTextResult(
                success=False,
                text="",
                error_message="无法读取剪贴板中的文本文件",
            )
        return self._load_from_raw_text(
            raw,
            source_label=name,
            empty_message="剪贴板中的文本文件为空",
        )

    def load_from_dropped_text(self, raw: object) -> LoadTextResult:
        """从拖入窗口的纯文本加载（ADR-846）。

        与剪贴板同路：发文标记解析、不可打字符剥离、段号
        提取全部共用——从浏览器/QQ 拖一段发文进来与复制
        粘贴结果一致。来源标签记「拖放」，与剪贴板区分。
        """
        return self._load_from_raw_text(
            raw if isinstance(raw, str) else "",
            source_label="拖放",
            empty_message="拖入的文本为空",
        )

    def _load_from_raw_text(
        self, raw: str, *, source_label: str, empty_message: str
    ) -> LoadTextResult:
        text, segment_no = self._extract_clipboard_text(raw)
        if not text:
            return LoadTextResult(success=False, text="", error_message=empty_message)
        # 剪贴板/拖放文本不参与排行榜，text_id 为 None
        return LoadTextResult(
            success=True,
            text=text,
            text_id=None,
            source_label=source_label,
            source_key="",
            segment_no=segment_no,
        )

    @classmethod
    def _extract_clipboard_text(cls, raw_text: str) -> tuple[str, str]:
        if not isinstance(raw_text, str) or raw_text == "":
            return "", ""

        lines = re.split(r"[\n\r]", raw_text)
        lines = [line for line in lines if line]
        marker_index, segment_no = cls._find_segment_marker(lines)

        if marker_index >= 0:
            text = cls._extract_sender_body(lines, marker_index)
        else:
            text = raw_text

        # ADR-693：不可打字符剥离归单点（旧剪贴板正则连 ZWJ/ZWNJ
        # 一起剥、发文正文漏 tab，与其他载文面口径不一致）
        return prepare_typing_text(text), clean_bounded_text(segment_no, 64)

    @classmethod
    def _find_segment_marker(cls, lines: list[str]) -> tuple[int, str]:
        """一次线性扫描找首个发文标记行，返回 (行号, 段号)。

        段号捕获至少 1 字符且可含「段」本身（`-----第段-----第1段`
        段号为 `段-----第1`），故从前缀后第 2 个字符起找「段」；
        `-----第段` 单独出现不算标记。与旧正则语义逐字等价。
        """
        prefix = cls._SEGMENT_MARK_PREFIX
        for index, line in enumerate(lines):
            pos = line.find(prefix)
            if pos < 0:
                continue
            end = line.find("段", pos + len(prefix) + 1)
            if end < 0:
                continue
            return index, line[pos + len(prefix) : end]
        return -1, ""

    @classmethod
    def _extract_sender_body(cls, lines: list[str], marker_index: int) -> str:
        if marker_index < 2:
            return ""

        head = lines[0]
        text = "".join(lines[1:marker_index])
        if head.startswith("皇叔 "):
            return cls._unicode_bias(text)
        return text

    @staticmethod
    def _unicode_bias(text: str) -> str:
        chars = []
        for char in text:
            code_point = ord(char)
            if code_point <= 0:
                chars.append(char)
                continue
            chars.append(chr(code_point - 1))
        return "".join(chars)
