"""LLM 文本生成适配。

支持三种 API 格式（均支持流式）：
- openai_chat: OpenAI / DeepSeek / 通义千问等 Chat Completions 兼容接口
- openai_response: OpenAI Responses API
- anthropic: Anthropic Messages API
"""

import json as _json
from collections.abc import Callable, Generator
from typing import TYPE_CHECKING, Any

from ..utils.safe_json import bounded_json_loads

if TYPE_CHECKING:
    from ..infrastructure.api_client import ApiClient


class AiServiceError(Exception):
    """AI 服务错误。"""


def _chat_content(obj: object) -> str:
    """OpenAI Chat 流式帧取正文增量（ADR-702）。

    远端 JSON 形状不可信：任一层不是预期容器、content 不是
    str 时返回空串跳过该帧，绝不把 list/int 增量 yield 给
    用例的 join / QML 回调，也不在 delta 为容器时抛
    AttributeError 中断整条流。
    """
    if not isinstance(obj, dict):
        return ""
    choices = obj.get("choices")
    if not isinstance(choices, list) or not choices:
        return ""
    first = choices[0]
    if not isinstance(first, dict):
        return ""
    delta = first.get("delta")
    if not isinstance(delta, dict):
        return ""
    content = delta.get("content")
    return content if isinstance(content, str) else ""


def _response_content(obj: object) -> str:
    """OpenAI Responses 流式帧取正文增量（ADR-702，同上）。"""
    if not isinstance(obj, dict):
        return ""
    if obj.get("type") != "response.output_text.delta":
        return ""
    delta = obj.get("delta")
    return delta if isinstance(delta, str) else ""


def _anthropic_content(obj: object) -> str:
    """Anthropic 流式帧取正文增量（ADR-702，同上）。"""
    if not isinstance(obj, dict):
        return ""
    if obj.get("type") != "content_block_delta":
        return ""
    delta = obj.get("delta")
    if not isinstance(delta, dict) or delta.get("type") != "text_delta":
        return ""
    text = delta.get("text")
    return text if isinstance(text, str) else ""


_SYSTEM_PROMPT = (
    "你是打字练习文本生成器。直接输出中文文本，不要任何解释、标题或标记。"
    "严格控制字数，不得超出要求范围。"
)

_USER_PROMPT_TEMPLATE = (
    "用以下汉字写一段中文短文。要求：\n"
    "1. 字数严格控制在{min_chars}到{max_chars}字之间\n"
    "2. 自然流畅，像真实文章片段\n"
    "3. 每个字至少出现一次\n"
    "4. 直接输出正文，不要标题\n\n"
    "汉字：{chars}"
)


class LlmTextProvider:
    """LLM 文本生成适配，支持流式输出。"""

    def __init__(
        self,
        api_client: "ApiClient",
        api_key_provider: Callable[[], str],
        base_url: str,
        model: str,
        api_format: str = "openai_chat",
        max_chars: int = 300,
    ) -> None:
        self._api_client = api_client
        self._api_key_provider = api_key_provider
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._api_format = api_format
        self._max_chars = max_chars

    @property
    def max_chars(self) -> int:
        return self._max_chars

    def update_config(
        self,
        *,
        base_url: str | None = None,
        model: str | None = None,
        api_format: str | None = None,
        max_chars: int | None = None,
    ) -> None:
        if base_url is not None:
            self._base_url = base_url.rstrip("/")
        if model is not None:
            self._model = model
        if api_format is not None:
            self._api_format = api_format
        if max_chars is not None:
            self._max_chars = max_chars

    def generate_text_stream(self, weak_chars: list[str]) -> Generator[str, None, None]:
        """流式生成文本，逐块 yield。"""
        api_key = self._api_key_provider()
        if not api_key:
            raise AiServiceError("请先在设置中配置 AI API Key")

        if self._api_format == "anthropic":
            yield from self._stream_anthropic(api_key, weak_chars)
        elif self._api_format == "openai_response":
            yield from self._stream_openai_response(api_key, weak_chars)
        else:
            yield from self._stream_openai_chat(api_key, weak_chars)

    # --- OpenAI Chat Completions 流式 ---

    def _stream_openai_chat(
        self, api_key: str, weak_chars: list[str]
    ) -> Generator[str, None, None]:
        prompt = self._build_prompt(weak_chars)
        body: dict[str, Any] = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.8,
            "max_tokens": int(self._max_chars * 1.5),
            "stream": True,
        }
        if "deepseek" in self._model.lower():
            body["thinking"] = {"type": "disabled"}

        url = f"{self._base_url}/chat/completions"
        headers = self._auth_headers(api_key)
        yield from self._bounded(
            self._extract_stream(url, body, headers, _chat_content)
        )

    # --- OpenAI Responses API 流式 ---

    def _stream_openai_response(
        self, api_key: str, weak_chars: list[str]
    ) -> Generator[str, None, None]:
        prompt = self._build_prompt(weak_chars)
        body: dict[str, Any] = {
            "model": self._model,
            "input": f"{_SYSTEM_PROMPT}\n\n{prompt}",
            "temperature": 0.8,
            "max_output_tokens": self._max_chars * 2,
            "stream": True,
        }
        url = f"{self._base_url}/responses"
        headers = self._auth_headers(api_key)
        yield from self._bounded(
            self._extract_stream(url, body, headers, _response_content)
        )

    # --- Anthropic Messages API 流式 ---

    def _stream_anthropic(
        self, api_key: str, weak_chars: list[str]
    ) -> Generator[str, None, None]:
        prompt = self._build_prompt(weak_chars)
        body: dict[str, Any] = {
            "model": self._model,
            "max_tokens": int(self._max_chars * 1.5),
            "system": _SYSTEM_PROMPT,
            "messages": [{"role": "user", "content": prompt}],
            "stream": True,
        }
        headers = {
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        url = f"{self._base_url}/v1/messages"
        yield from self._bounded(
            self._extract_stream(url, body, headers, _anthropic_content)
        )

    def _extract_stream(
        self,
        url: str,
        body: dict[str, Any],
        headers: dict[str, str],
        extract: Callable[[object], str],
    ) -> Generator[str, None, None]:
        """逐帧解析 SSE JSON 并提取正文增量（ADR-702）。

        坏 JSON / 非 dict 帧 / 形状不符的帧一律跳过继续读
        下一帧；网络层异常（AiStreamError）不在此吸收。
        """
        for raw in self._api_client.stream(url, json=body, headers=headers):
            try:
                obj = bounded_json_loads(raw)
            except (_json.JSONDecodeError, TypeError, ValueError):
                continue
            content = extract(obj)
            if content:
                yield content

    def _stream_budget(self) -> int:
        """单次生成 yield 总量预算（ADR-702）。

        用例最终把正文截到 max_chars，超出数倍的增量只会
        撑大内存与 QML 流式回调；预算取 4 倍 + 1024，
        正常超写不受影响。max_chars 形状异常时按默认 300。
        """
        value = self._max_chars
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            value = 300
        return value * 4 + 1024

    def _bounded(
        self, contents: Generator[str, None, None]
    ) -> Generator[str, None, None]:
        """按预算截断增量流：超预算的尾巴丢弃并停读上游。"""
        remaining = self._stream_budget()
        for content in contents:
            if not content:
                continue
            if len(content) >= remaining:
                yield content[:remaining]
                return
            yield content
            remaining -= len(content)

    # --- helpers ---

    def _auth_headers(self, api_key: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {api_key}"}

    def _build_prompt(self, weak_chars: list[str]) -> str:
        chars = "、".join(weak_chars)
        min_chars = max(int(self._max_chars * 0.8), 50)
        return _USER_PROMPT_TEMPLATE.format(
            chars=chars, min_chars=min_chars, max_chars=self._max_chars
        )
