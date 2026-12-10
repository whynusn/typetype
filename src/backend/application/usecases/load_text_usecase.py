from dataclasses import dataclass
import re

from ...config.text_source_config import TextSourceEntry
from ...ports.clipboard import ClipboardReader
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
    _INVISIBLE_CHAR_PATTERN = re.compile(r"[\u200b-\u200f\ufeff\u2060\u00ad]")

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
        success, fetched, error_message = self._text_gateway.load_from_plan(
            plan.source_entry
        )
        if not success or fetched is None:
            return LoadTextResult(success=False, text="", error_message=error_message)

        # 如果远程加载返回了具体标题，使用具体标题；否则使用来源标签
        result_title = fetched.title if fetched.title else plan.source_entry.label

        return LoadTextResult(
            success=True,
            text=fetched.content,
            text_id=fetched.text_id,
            source_label=result_title,
            source_key=plan.source_entry.key,
        )

    def load_from_clipboard(self) -> LoadTextResult:
        """从剪贴板加载文本。"""
        text, segment_no = self._extract_clipboard_text(self._clipboard_reader.text())
        if not text:
            return LoadTextResult(
                success=False, text="", error_message="当前剪贴板无文本内容"
            )
        # 剪贴板文本不参与排行榜，text_id 为 None
        return LoadTextResult(
            success=True,
            text=text,
            text_id=None,
            source_label="剪贴板",
            source_key="",
            segment_no=segment_no,
        )

    @classmethod
    def _extract_clipboard_text(cls, raw_text: str) -> tuple[str, str]:
        if raw_text == "":
            return "", ""

        lines = re.split(r"[\n\r]", raw_text)
        lines = [line for line in lines if line]
        marker_index, segment_no = cls._find_segment_marker(lines)

        if marker_index >= 0:
            text = cls._extract_sender_body(lines, marker_index)
        else:
            text = raw_text.replace("\n", "").replace("\r", "").replace("\t", "")

        return cls._INVISIBLE_CHAR_PATTERN.sub("", text), segment_no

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
