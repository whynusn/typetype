"""AI 智能推荐文本生成用例（LLM 依赖只走 ports/llm_text_provider.py 协议，ADR-489）。"""

import random
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from ...utils.safe_numbers import clamp_integral

if TYPE_CHECKING:
    from ...ports.char_stats_repository import CharStatsRepository
    from ...ports.llm_text_provider import LlmTextProvider


@dataclass(frozen=True)
class AiTextResult:
    success: bool
    text: str = ""
    title: str = ""
    error_message: str = ""


class GenerateAiTextUseCase:
    """根据用户薄弱字调用 LLM 生成针对性练习文本。"""

    def __init__(
        self,
        llm_provider: "LlmTextProvider",
        char_stats_repo: "CharStatsRepository",
    ) -> None:
        self._llm = llm_provider
        self._char_stats_repo = char_stats_repo

    def execute(
        self,
        weak_char_limit: int = 20,
        on_chunk: Callable[[str], None] | None = None,
    ) -> AiTextResult:
        """生成 AI 推荐文本。

        Args:
            on_chunk: 流式回调，每收到一块文本时调用。
        """
        # ADR-719：limit 只认整数钳界，毒化不裸崩/不巨数派发仓储；
        # on_chunk 非 callable 不在流式中途裸崩。
        weak_chars = self._get_weak_chars(clamp_integral(weak_char_limit, 0, 1000, 20))
        if not weak_chars:
            return AiTextResult(
                success=False,
                error_message="没有足够的打字数据，请先练习一些文本",
            )

        stream = self._llm.generate_text_stream(weak_chars)
        if stream is None or isinstance(stream, (str, bytes)):
            return AiTextResult(success=False, error_message="AI 返回内容为空")
        chunks: list[str] = []
        for chunk in stream:
            if not isinstance(chunk, str):
                continue
            chunks.append(chunk)
            if callable(on_chunk):
                on_chunk(chunk)

        text = "".join(chunks)
        # max_chars 与 AiConfig 值域对齐（≤100000），毒化不裸崩。
        text = self._trim_to_length(
            text,
            clamp_integral(getattr(self._llm, "max_chars", None), 0, 100_000, 100_000),
        )
        if not text.strip():
            return AiTextResult(
                success=False,
                error_message="AI 返回内容为空",
            )
        return AiTextResult(success=True, text=text, title="AI 智能推荐")

    @staticmethod
    def _trim_to_length(text: str, max_chars: int) -> str:
        """超长时在句末标点处截断。"""
        if len(text) <= max_chars:
            return text
        # 在 max_chars 范围内找最后一个句末标点
        cut = -1
        for i in range(min(max_chars, len(text)) - 1, -1, -1):
            if text[i] in "。！？…\n.!?":
                cut = i + 1
                break
        if cut > 0:
            return text[:cut]
        return text[:max_chars]

    def _get_weak_chars(self, limit: int) -> list[str]:
        # 优先取近 7 天的薄弱字，不足时回退到全历史
        stats = self._char_stats_repo.get_chars_by_sort(
            sort_mode="error_rate", n=limit * 3, recent_days=7
        )
        if not isinstance(stats, list):
            stats = []
        if len(stats) < limit:
            stats = self._char_stats_repo.get_chars_by_sort(
                sort_mode="error_rate", n=limit * 3
            )
        if not isinstance(stats, list):
            stats = []
        chars = [
            char
            for s in stats
            if isinstance((char := getattr(s, "char", None)), str)
            and 0 < len(char) <= 16
        ]
        random.shuffle(chars)
        return chars[:limit]
