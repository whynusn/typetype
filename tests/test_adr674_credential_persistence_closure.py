"""ADR-674: 凭据持久化真相收口。

探针（改前）：save_token/delete_token 丢弃 SecureStorage 的
bool 返回、无条件写会话缓存——密钥环写失败时 updateApiKey
假报「已保存」、重启即丢；删除失败时会话假装已清除、旧
token 重启复活；get_token 把失败/不存在的 None 永久缓存，
启动期一次失败毒化整个会话；save_encrypted_data 固定盐 +
load_encrypted_data 桩为无调用方死面。另：一次瞬时故障把
_unavailable_reason 永久毒化，is_available() 永假。
"""

from unittest.mock import MagicMock

import keyring.errors
import pytest

from src.backend.application.gateways import wenlai_gateway as gateway_module
from src.backend.application.gateways.wenlai_gateway import WenlaiGateway
from src.backend.integration import secure_token_store as store_module
from src.backend.integration.secure_token_store import SecureTokenStore
from src.backend.models.dto.wenlai_dto import WenlaiLoginResult
from src.backend.ports.token_store import TokenStore
from src.backend.presentation.adapters.ai_text_adapter import AiTextAdapter
from src.backend.security.secure_storage import SecureStorage


@pytest.fixture(autouse=True)
def _reset_probe_state():
    SecureStorage._probed = False
    SecureStorage._unavailable_reason = None
    yield
    SecureStorage._probed = False
    SecureStorage._unavailable_reason = None


def _patch_store(monkeypatch, *, save=True, delete=True, get=None):
    monkeypatch.setattr(
        store_module.SecureStorage, "save_jwt", staticmethod(lambda k, v: save)
    )
    monkeypatch.setattr(
        store_module.SecureStorage, "delete_jwt", staticmethod(lambda k: delete)
    )
    if get is not None:
        monkeypatch.setattr(store_module.SecureStorage, "get_jwt", staticmethod(get))


# A. save/delete 返回持久化真相，会话缓存保留降级语义


def test_a1_save_failure_returns_false_but_session_keeps_value(monkeypatch):
    _patch_store(monkeypatch, save=False)
    store = SecureTokenStore()

    assert store.save_token("ai_api_key", "secret") is False
    # 会话内仍可用（登录态降级语义），但真相已报给调用方
    assert store.get_token("ai_api_key") == "secret"


def test_a2_save_success_returns_true(monkeypatch):
    _patch_store(monkeypatch, save=True)
    store = SecureTokenStore()

    assert store.save_token("k", "v") is True
    assert store.get_token("k") == "v"


def test_a3_delete_failure_returns_false_and_old_value_resurrects(monkeypatch):
    _patch_store(monkeypatch, delete=False, get=lambda k: "still-there")
    store = SecureTokenStore()
    assert store.get_token("k") == "still-there"

    assert store.delete_token("k") is False
    assert store.get_token("k") is None  # 会话内已登出
    # 新会话（重启）从密钥环读回未清掉的旧值——正是要报的真相
    assert SecureTokenStore().get_token("k") == "still-there"


def test_a4_delete_success_returns_true(monkeypatch):
    _patch_store(monkeypatch, delete=True, get=lambda k: "v")
    store = SecureTokenStore()
    store.get_token("k")

    assert store.delete_token("k") is True
    assert store.get_token("k") is None


# B. 空读不缓存：不存在与暂时读不到同为 None，不得毒化会话


def test_b1_none_read_not_cached_retry_sees_later_value(monkeypatch):
    values = iter([None, "appeared"])
    _patch_store(monkeypatch, get=lambda k: next(values))
    store = SecureTokenStore()

    assert store.get_token("k") is None
    assert store.get_token("k") == "appeared"


def test_b2_empty_string_normalized_to_none_and_not_cached(monkeypatch):
    values = iter(["", "real"])
    _patch_store(monkeypatch, get=lambda k: next(values))
    store = SecureTokenStore()

    assert store.get_token("k") is None
    assert store.get_token("k") == "real"


def test_b3_present_value_still_cached(monkeypatch):
    calls = []
    _patch_store(monkeypatch, get=lambda k: calls.append(k) or "v")
    store = SecureTokenStore()

    assert store.get_token("k") == "v"
    assert store.get_token("k") == "v"
    assert calls == ["k"]


# C. 成功读写清掉瞬时故障的不可用标记


def test_c1_successful_get_clears_unavailable(monkeypatch):
    SecureStorage._probed = True
    SecureStorage._unavailable_reason = "RuntimeError: locked"
    monkeypatch.setattr(
        "src.backend.security.secure_storage.keyring.get_password",
        lambda *a: None,
    )

    assert SecureStorage.get_jwt("k") is None
    assert SecureStorage.is_available() is True


def test_c2_successful_save_clears_unavailable(monkeypatch):
    SecureStorage._probed = True
    SecureStorage._unavailable_reason = "RuntimeError: locked"
    monkeypatch.setattr(
        "src.backend.security.secure_storage.keyring.set_password",
        lambda *a: None,
    )

    assert SecureStorage.save_jwt("k", "v") is True
    assert SecureStorage.is_available() is True


def test_c3_delete_missing_entry_clears_unavailable(monkeypatch):
    SecureStorage._probed = True
    SecureStorage._unavailable_reason = "RuntimeError: locked"

    def boom(*_args):
        raise keyring.errors.PasswordDeleteError("not found")

    monkeypatch.setattr(
        "src.backend.security.secure_storage.keyring.delete_password", boom
    )

    assert SecureStorage.delete_jwt("k") is True
    assert SecureStorage.is_available() is True


# D. 调用方承接真相


def test_d1_update_api_key_reports_not_persisted(monkeypatch):
    _patch_store(monkeypatch, save=False)
    adapter = AiTextAdapter.__new__(AiTextAdapter)
    # 绕过 QObject 构造：只驱动 updateApiKey 触及的成员
    from PySide6.QtCore import QObject

    QObject.__init__(adapter)
    adapter._token_store = SecureTokenStore()
    emitted = []
    adapter.configChanged.connect(lambda: emitted.append(True))

    assert adapter.updateApiKey("new-key") is False
    assert emitted == [True]  # 会话内已配置，界面需刷新
    assert adapter.has_api_key is True


def _gateway(token_store):
    runtime_config = MagicMock()
    provider = MagicMock()
    return WenlaiGateway(runtime_config, provider, token_store), provider


def test_d2_wenlai_login_warns_when_token_not_persisted(monkeypatch):
    token_store = MagicMock()
    token_store.save_token.return_value = False
    gateway, provider = _gateway(token_store)
    provider.login.return_value = WenlaiLoginResult(
        token="tok", user_id=1, username="u", display_name="d"
    )
    calls = []
    monkeypatch.setattr(gateway_module, "log_warning", calls.append)

    gateway.login("u", "pw")

    assert len(calls) == 1
    assert "未持久化" in calls[0] or "未能持久化" in calls[0]


def test_d3_wenlai_logout_warns_when_token_not_cleared(monkeypatch):
    token_store = MagicMock()
    token_store.delete_token.return_value = False
    gateway, _ = _gateway(token_store)
    calls = []
    monkeypatch.setattr(gateway_module, "log_warning", calls.append)

    gateway.logout()

    assert len(calls) == 1
    assert "未能清除" in calls[0]
    gateway._runtime_config.clear_wenlai_user.assert_called_once_with()


# E. 死面删除与端口口径


def test_e1_encrypted_data_dead_pair_removed():
    assert not hasattr(SecureStorage, "save_encrypted_data")
    assert not hasattr(SecureStorage, "load_encrypted_data")


def test_e2_port_save_delete_return_bool():
    assert TokenStore.save_token.__annotations__["return"] is bool
    assert TokenStore.delete_token.__annotations__["return"] is bool
