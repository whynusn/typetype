"""ADR-490：ScriptSandbox 凭据存储缺省装配收口。

收口 ADR-489 已知遗留：``ott_script_client.py:408-410`` 在 integration
内部懒构造具体类 ``SecureTokenStore()``（未注入 token store 时的缺省
装配）。本轮删除该回退：未注入时声明凭据即整体失败（fail-closed，
与凭据缺失同一结局）；缺省装配只在 container.py 组合根做。

静态契约在改前 HEAD 上必红：旧 ``ott_script_client.py`` 含
``from .secure_token_store import SecureTokenStore`` 与
``store = SecureTokenStore()`` 两行；旧 integration 层含一处函数体内
懒导入具体 integration 模块（本文件最后一则全层扫描）。
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

from src.backend.integration.ott_script_client import ScriptSandbox

_REPO_ROOT = Path(__file__).resolve().parents[1]
_CLIENT = _REPO_ROOT / "src/backend/integration/ott_script_client.py"
_CONTAINER = _REPO_ROOT / "src/backend/config/container.py"
_FEDERATION = _REPO_ROOT / "src/backend/integration/ott_federation_provider.py"
_INTEGRATION_DIR = _REPO_ROOT / "src/backend/integration"


class _FakeTokenStore:
    """测试用内存 token store（只实现 ScriptSandbox 实际使用的成员）。"""

    def __init__(self, tokens: dict[str, str] | None = None) -> None:
        self._tokens = dict(tokens or {})

    def get_token(self, key: str) -> str | None:
        return self._tokens.get(key)


def test_no_concrete_token_store_reference_in_script_client() -> None:
    """ott_script_client.py 不再导入/构造 SecureTokenStore（改前 HEAD 必红）。

    文档串里仍可提及该类名（说明删了什么）；禁的是模块导入与构造调用。
    """
    source = _CLIENT.read_text(encoding="utf-8")
    assert "secure_token_store" not in source
    assert "import SecureTokenStore" not in source
    assert "SecureTokenStore(" not in source


def test_no_lazy_concrete_import_anywhere_in_integration() -> None:
    """integration 层再无函数体内懒导入具体 integration 模块（改前 HEAD 必红）。"""
    offenders: list[str] = []
    for path in sorted(_INTEGRATION_DIR.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for sub in ast.walk(node):
                    if isinstance(sub, ast.ImportFrom) and sub.level == 1:
                        offenders.append(f"{path.name}:{sub.lineno} in {node.name}")
    assert offenders == []


def test_resolve_secrets_without_store_fails_closed() -> None:
    """未注入 token store 时声明凭据 → 整体失败（不构造、不静默继续）。"""
    sandbox = ScriptSandbox()
    assert sandbox._resolve_secrets(["k"]) is None


def test_execute_strict_without_store_returns_none() -> None:
    """未注入时 execute_strict 返回 None（执行层失败，联邦计入刷新失败）。"""
    source = "def fetch_entries():\n    return []\n"
    sandbox = ScriptSandbox()
    assert sandbox.execute_strict(source, "test://script", secret_names=["k"]) is None


def test_execute_without_store_folds_to_empty() -> None:
    """未注入时 execute 折叠为空列表（保持既有调用方契约）。"""
    source = "def fetch_entries():\n    return []\n"
    sandbox = ScriptSandbox()
    assert sandbox.execute(source, "test://script", secret_names=["k"]) == []


def test_resolve_secrets_without_names_needs_no_store() -> None:
    """未声明凭据时不碰 token store（无凭据脚本路径一字未动）。"""
    sandbox = ScriptSandbox()
    assert sandbox._resolve_secrets(None) == {}
    assert sandbox._resolve_secrets([]) == {}


def test_injected_store_still_resolves_secrets(monkeypatch) -> None:
    """注入的 store 仍被采用（正向对照：改动只删回退，不动注入路径）。

    凭据 fd 注入在 Windows 恒拒绝（产品门控），钉 linux 真走
    解析路（ADR-893）。
    """
    monkeypatch.setattr(sys, "platform", "linux")
    store = _FakeTokenStore({"k": "v"})
    sandbox = ScriptSandbox(token_store=store)
    assert sandbox._token_store is store
    assert sandbox._resolve_secrets(["k"]) == {"k": "v"}


def test_container_still_assembles_real_token_store() -> None:
    """组合根仍装配真实 store：container 构造一次，联邦透传给沙箱。"""
    container = _CONTAINER.read_text(encoding="utf-8")
    assert "SecureTokenStore()" in container
    assert "token_store=infra.token_store" in container
    federation = _FEDERATION.read_text(encoding="utf-8")
    assert "token_store=self._token_store" in federation
