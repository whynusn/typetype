from dataclasses import dataclass
import re

from ...config.text_source_config import TextSourceEntry
from ...ports.clipboard import ClipboardReader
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

    def load_from_clipboard(self) -> LoadTextResult:
        """从剪贴板加载文本。"""
        raw = self._clipboard_reader.text()
        return self._load_from_raw_text(
            raw if isinstance(raw, str) else "",
            source_label="剪贴板",
            empty_message="当前剪贴板无文本内容",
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
