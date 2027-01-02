"""ADR-460：UpdateChecker 自建 httpx.Client 必须忽略环境代理。

回归：no_proxy/NO_PROXY 含方括号 IPv6 条目（如 [::1]）时，httpx 0.28.1
在 Client 构造期解析环境代理即抛 InvalidURL；UpdateChecker 是生产代码
里唯一自建 Client 时未传 trust_env=False 的位置，容器 build_adapters
只捕获 ImportError，于是畸形代理环境直接炸掉应用启动（ADR-457 实测：
app 场景须连 no_proxy/NO_PROXY 一并清掉才能 bootstrap）。
"""

import httpx

from src.backend.integration.update_checker import UpdateChecker

POISONED_NO_PROXY = "localhost,127.0.0.1,[::1],[fd8b:1234::1]"


def test_self_built_client_ignores_environment_proxy(monkeypatch):
    """自建 Client 必须传 trust_env=False（与全仓其他生产 Client 一致）。"""
    created: list[dict] = []

    class CapturingClient:
        def __init__(self, **kwargs):
            created.append(kwargs)

    monkeypatch.setattr(httpx, "Client", CapturingClient)
    UpdateChecker()
    assert created
    assert created[0]["trust_env"] is False


def test_construction_survives_poisoned_proxy_env(monkeypatch):
    """畸形 no_proxy 下 UpdateChecker() 构造不抛错，检查仍可走注入路径。"""
    monkeypatch.setenv("no_proxy", POISONED_NO_PROXY)
    monkeypatch.setenv("NO_PROXY", POISONED_NO_PROXY)
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:9")
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:9")
    checker = UpdateChecker(fetch_json=lambda url: None)
    try:
        assert checker.check_for_update() is None
    finally:
        checker._client.close()


def test_injected_client_is_not_rebuilt(monkeypatch):
    """传入 client 时不自建 Client（trust_env 断言不误伤注入路径）。"""
    created: list[dict] = []

    class CapturingClient:
        def __init__(self, **kwargs):
            created.append(kwargs)

    monkeypatch.setattr(httpx, "Client", CapturingClient)
    injected = object()
    checker = UpdateChecker(client=injected)  # type: ignore[arg-type]
    assert created == []
    assert checker._client is injected
