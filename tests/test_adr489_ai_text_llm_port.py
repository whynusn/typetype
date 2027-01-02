"""ADR-489：AiTextAdapter / GenerateAiTextUseCase 的 LLM 依赖下沉到 Port。

- 用例与适配器只依赖 ports.LlmTextProvider 协议：内存假实现即可驱动
  流式生成、超长截断、配置同步全路径，不碰真实 integration LLM 类
- 适配器 token 存储只依赖 ports.TokenStore 协议（SecureTokenStore
  显式实现它，wenlai_gateway 同款用法）
- 静态契约：两文件不再导入 integration LLM / token 存储类；container
  仍装配真实 integration 类（配置层装配，不改）
- 实现类一字未改：协议方法签名与实现类逐字对齐，靠结构化类型
"""

from __future__ import annotations

import inspect
from pathlib import Path
from unittest.mock import MagicMock

from src.backend.application.usecases.generate_ai_text_usecase import (
    GenerateAiTextUseCase,
)
from src.backend.integration.llm_text_provider import (
    LlmTextProvider as RealLlm,
)
from src.backend.integration.secure_token_store import (
    SecureTokenStore as RealTokenStore,
)
from src.backend.ports.llm_text_provider import LlmTextProvider as LlmPort
from src.backend.ports.token_store import TokenStore as TokenPort
from src.backend.presentation.adapters.ai_text_adapter import AiTextAdapter
from tests.test_ai_text_adapter import DummyThreadPool

REPO_ROOT = Path(__file__).resolve().parents[1]


class _FakeLlm:
    """内存 LLM：只实现 ports.LlmTextProvider 协议 3 成员。"""

    def __init__(self, chunks=("你好", "世界"), max_chars=200):
        self._chunks = list(chunks)
        self._max_chars = max_chars
        self.updated: list[dict] = []
        self.streamed_chars: list[list[str]] = []

    @property
    def max_chars(self) -> int:
        return self._max_chars

    def update_config(
        self,
        *,
        base_url=None,
        model=None,
        api_format=None,
        max_chars=None,
    ):
        self.updated.append(
            {
                "base_url": base_url,
                "model": model,
                "api_format": api_format,
                "max_chars": max_chars,
            }
        )
        if base_url is not None:
            self._base_url = base_url
        if model is not None:
            self._model = model
        if api_format is not None:
            self._api_format = api_format
        if max_chars is not None:
            self._max_chars = max_chars

    def generate_text_stream(self, weak_chars):
        self.streamed_chars.append(list(weak_chars))
        yield from self._chunks


class _FakeTokenStore:
    """内存 token 存储：只实现 ports.TokenStore 协议 3 方法。"""

    def __init__(self, tokens=None):
        self._tokens = dict(tokens or {})
        self.saved: list[tuple] = []

    def get_token(self, key):
        return self._tokens.get(key)

    def save_token(self, key, token):
        self.saved.append((key, token))
        self._tokens[key] = token
        return True

    def delete_token(self, key):
        self._tokens.pop(key, None)
        return True


def _fake_repo(char_count=20):
    stats = []
    for i in range(char_count):
        s = MagicMock()
        s.char = chr(0x4E00 + i)
        stats.append(s)
    repo = MagicMock()
    repo.get_chars_by_sort.return_value = stats
    return repo


def _params(fn) -> list[tuple]:
    """方法签名（去 self）：参数名 + 缺省值 + kind，与实现类逐项对齐用。"""
    return [
        (p.name, p.default, p.kind)
        for p in list(inspect.signature(fn).parameters.values())[1:]
    ]


def _port_members(port) -> set[str]:
    return {
        name
        for name, member in vars(port).items()
        if (callable(member) or isinstance(member, property))
        and not name.startswith("_")
    }


def test_real_llm_satisfies_port_protocol():
    """真实实现类结构上满足协议 3 成员（未继承协议，靠结构化类型）。"""
    assert _port_members(LlmPort) == {
        "max_chars",
        "update_config",
        "generate_text_stream",
    }
    assert isinstance(inspect.getattr_static(RealLlm, "max_chars"), property)
    assert isinstance(inspect.getattr_static(LlmPort, "max_chars"), property)
    for name in ("update_config", "generate_text_stream"):
        assert callable(getattr(RealLlm, name, None)), f"LlmTextProvider 缺 {name}"
        assert _params(getattr(LlmPort, name)) == _params(getattr(RealLlm, name)), (
            f"{name} 签名与实现类不一致"
        )


def test_real_token_store_satisfies_port_protocol():
    """真实 token 存储满足 TokenStore 协议 3 方法（显式继承协议）。"""
    assert _port_members(TokenPort) == {"get_token", "save_token", "delete_token"}
    # 显式继承协议（TokenStore 非 @runtime_checkable，不能用 issubclass 判，
    # 改查 MRO 是否含协议基类）。
    assert TokenPort in getattr(RealTokenStore, "__mro__", ())
    for name in ("get_token", "save_token", "delete_token"):
        assert _params(getattr(TokenPort, name)) == _params(
            getattr(RealTokenStore, name)
        ), f"{name} 签名与实现类不一致"


def _runtime_source_without_type_checking(rel: str) -> str:
    """去掉 TYPE_CHECKING 块后的模块源码（运行期导入判定用）。"""
    lines = (REPO_ROOT / rel).read_text(encoding="utf-8").splitlines()
    kept: list[str] = []
    in_tc = False
    for line in lines:
        if line.startswith("if TYPE_CHECKING:"):
            in_tc = True
            continue
        if in_tc:
            if line.startswith((" ", "\t")) or not line.strip():
                continue
            in_tc = False
        kept.append(line)
    return "\n".join(kept)


def test_no_integration_import_in_ai_text_adapter():
    rel = "src/backend/presentation/adapters/ai_text_adapter.py"
    src = (REPO_ROOT / rel).read_text(encoding="utf-8")
    runtime_src = _runtime_source_without_type_checking(rel)
    assert "integration" not in runtime_src
    assert "from ...integration.llm_text_provider import" not in src
    assert "from ...integration.secure_token_store import" not in src
    assert "SecureTokenStore" not in src
    assert "from ...ports.llm_text_provider import LlmTextProvider" in src
    assert "from ...ports.token_store import TokenStore" in src


def test_no_integration_import_in_generate_ai_text_usecase():
    rel = "src/backend/application/usecases/generate_ai_text_usecase.py"
    src = (REPO_ROOT / rel).read_text(encoding="utf-8")
    runtime_src = _runtime_source_without_type_checking(rel)
    assert "integration" not in runtime_src
    assert "from ...integration.llm_text_provider import" not in src
    assert "from ...ports.llm_text_provider import LlmTextProvider" in src


def test_usecase_streams_via_port_and_trims_to_max_chars():
    """用例经 Port 流式生成：超长在句末标点处截断到 max_chars。"""
    llm = _FakeLlm(chunks=["你好世界。这是一段很长很长的文本内容"], max_chars=10)
    usecase = GenerateAiTextUseCase(llm_provider=llm, char_stats_repo=_fake_repo())

    result = usecase.execute()

    assert result.success is True
    assert result.text == "你好世界。"
    assert result.title == "AI 智能推荐"
    assert len(llm.streamed_chars[0]) == 20


def test_usecase_empty_stream_via_port_is_error():
    """用例经 Port：流式返回空 → 错误结果，不抛异常。"""
    llm = _FakeLlm(chunks=[])
    usecase = GenerateAiTextUseCase(llm_provider=llm, char_stats_repo=_fake_repo())

    result = usecase.execute()

    assert result.success is False
    assert "为空" in result.error_message


def test_adapter_config_updates_propagate_to_llm_port():
    """适配器四路配置更新：runtime_config 与 LLM Port 各收一份。"""
    llm = _FakeLlm()
    config = MagicMock()
    adapter = AiTextAdapter(
        usecase=MagicMock(),
        llm_provider=llm,
        runtime_config=config,
        token_store=_FakeTokenStore(),
    )

    adapter.updateBaseUrl("https://api.example.com")
    adapter.updateModel("gpt-x")
    adapter.updateApiFormat("anthropic")
    adapter.updateMaxChars(150)

    assert llm.updated == [
        {
            "base_url": "https://api.example.com",
            "model": None,
            "api_format": None,
            "max_chars": None,
        },
        {"base_url": None, "model": "gpt-x", "api_format": None, "max_chars": None},
        {"base_url": None, "model": None, "api_format": "anthropic", "max_chars": None},
        {"base_url": None, "model": None, "api_format": None, "max_chars": 150},
    ]
    assert llm.max_chars == 150
    assert config.update_ai_config.call_count == 4


def test_adapter_api_key_goes_through_token_store_port():
    """适配器 API Key：有无 key 与保存都走 TokenStore Port。"""
    store = _FakeTokenStore(tokens={AiTextAdapter.AI_API_KEY: "k1"})
    adapter = AiTextAdapter(
        usecase=MagicMock(),
        llm_provider=_FakeLlm(),
        runtime_config=MagicMock(),
        token_store=store,
    )
    assert adapter.has_api_key is True

    changed: list = []
    adapter.configChanged.connect(lambda: changed.append(1))
    assert adapter.updateApiKey("k2") is True
    assert store.saved == [(AiTextAdapter.AI_API_KEY, "k2")]
    assert len(changed) == 1

    empty = AiTextAdapter(
        usecase=MagicMock(),
        llm_provider=_FakeLlm(),
        runtime_config=MagicMock(),
        token_store=_FakeTokenStore(),
    )
    assert empty.has_api_key is False


def test_adapter_request_flows_through_real_usecase_and_fake_llm():
    """端到端：真实用例 + 假 LLM（只实现 Port）驱动 requestAiText 全路径。"""
    llm = _FakeLlm(chunks=["你好", "世界"])
    usecase = GenerateAiTextUseCase(llm_provider=llm, char_stats_repo=_fake_repo())
    adapter = AiTextAdapter(
        usecase=usecase,
        llm_provider=llm,
        runtime_config=MagicMock(),
        token_store=_FakeTokenStore(),
    )
    pool = DummyThreadPool()
    adapter._thread_pool = pool
    generated: list[tuple] = []
    adapter.textGenerated.connect(lambda t, title: generated.append((t, title)))
    chunks: list[str] = []
    adapter.textChunk.connect(chunks.append)

    adapter.requestAiText()
    assert len(pool.started_workers) == 1
    pool.started_workers[0].run()

    assert chunks == ["你好", "世界"]
    assert generated == [("你好世界", "AI 智能推荐")]
    assert adapter.loading is False


def test_container_still_wires_real_llm_and_token_store():
    """container 仍装配真实 integration 类（配置层装配，不改）。"""
    src = (REPO_ROOT / "src/backend/config/container.py").read_text(encoding="utf-8")
    assert "llm=LlmTextProvider(" in src
    assert "token_store = SecureTokenStore()" in src
    assert "from ..integration.llm_text_provider import LlmTextProvider" in src
    assert "from ..integration.secure_token_store import SecureTokenStore" in src
