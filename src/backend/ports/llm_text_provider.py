"""LLM 文本生成端口（ADR-489，治 Presentation/Application 直持 LLM 实现类）。

GenerateAiTextUseCase 与 AiTextAdapter 不再直接持有
integration.llm_text_provider.LlmTextProvider，流式生成 / 配置更新 /
字数上限收敛到本端口，调用方只调协议方法。
实现类：integration.llm_text_provider.LlmTextProvider
（结构化类型，不必继承本协议；与 ADR-488 的 RepoManifestCache 同款
“协议与实现类同名、不同模块”命名惯例）。

方法集 = 两处消费方实际使用的成员：
- generate_text_stream / max_chars：用例路径（薄弱字 → 流式文本，
  超长截断用 max_chars）。
- update_config：适配器路径（设置页改 base_url / model / api_format /
  max_chars 时同步 LLM 配置）。
三路流式实现（_stream_openai_chat / _stream_openai_response /
_stream_anthropic）与 _build_prompt / _auth_headers 是实现类内部，
不在协议内。

token 存储不进本端口：适配器只用 get_token / save_token，已有
ports/token_store.py 的 TokenStore 协议（SecureTokenStore 显式实现它，
wenlai_gateway 同款用法），本轮直接改持该协议。
"""

from __future__ import annotations

from collections.abc import Generator
from typing import Protocol


class LlmTextProvider(Protocol):
    """LLM 文本生成协议（用例 + 适配器视角：流式生成 + 配置同步）。"""

    @property
    def max_chars(self) -> int:
        """单次生成字数上限（用例超长截断口径）。"""
        ...

    def update_config(
        self,
        *,
        base_url: str | None = None,
        model: str | None = None,
        api_format: str | None = None,
        max_chars: int | None = None,
    ) -> None:
        """同步 LLM 配置（None 的项保持原值）。"""
        ...

    def generate_text_stream(self, weak_chars: list[str]) -> Generator[str, None, None]:
        """按薄弱字流式生成文本，逐块 yield（无 API Key 时 raise AiServiceError）。"""
        ...
