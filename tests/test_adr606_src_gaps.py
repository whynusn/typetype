"""ADR-606: wenlai_gateway.py 剩余单点盲区目标测试收口。

覆盖 ADR-605 轮全量报告中 wenlai_gateway.py 的 17 行缺失
（55% -> 100%）：config 属性 / is_logged_in 四路 / login 整方法 /
logout 成功与删 token 失败两路 / update_config 整方法 /
fetch_random_text 与 fetch_adjacent_text 转发 / get_difficulties /
get_categories。全部以 MagicMock 替身驱动三端口（RuntimeConfig /
WenlaiProvider / TokenStore），无真实网络、无文件写盘（RuntimeConfig
本身也是替身，update_wenlai_* 不触 _save_to_file）。
"""

from unittest.mock import MagicMock

import pytest

from src.backend.application.gateways import wenlai_gateway as gateway_module
from src.backend.application.gateways.wenlai_gateway import WenlaiGateway
from src.backend.config.runtime_config import WenlaiConfig
from src.backend.models.dto.wenlai_dto import (
    WenlaiCategory,
    WenlaiDifficulty,
    WenlaiLoginResult,
    WenlaiText,
)
from src.backend.ports.wenlai_provider import WenlaiServiceError


def _gateway(*, token="tok-1", username="user"):
    runtime_config = MagicMock()
    runtime_config.wenlai = WenlaiConfig(username=username)
    provider = MagicMock()
    token_store = MagicMock()
    token_store.get_token.return_value = token
    gateway = WenlaiGateway(runtime_config, provider, token_store)
    return gateway, runtime_config, provider, token_store


# A. config 属性


def test_a1_config_returns_runtime_config_wenlai():
    gateway, runtime_config, _, _ = _gateway()

    assert gateway.config is runtime_config.wenlai


# B. is_logged_in


def test_b1_logged_in_when_token_and_username_present():
    gateway, _, _, token_store = _gateway()
    # _gateway() 默认 token="tok-1"、username="user"，双真值。
    assert gateway.is_logged_in() is True
    token_store.get_token.assert_called_once_with(WenlaiGateway.TOKEN_KEY)


def test_b2_not_logged_in_when_token_missing():
    gateway, _, _, _ = _gateway(token=None)

    assert gateway.is_logged_in() is False


def test_b3_not_logged_in_when_token_empty_string():
    gateway, _, _, _ = _gateway(token="")

    assert gateway.is_logged_in() is False


def test_b4_not_logged_in_when_username_empty():
    gateway, _, _, _ = _gateway(username="")

    assert gateway.is_logged_in() is False


# C. login


def test_c1_login_saves_token_updates_user_and_returns_result():
    gateway, runtime_config, provider, token_store = _gateway()
    result = WenlaiLoginResult(token="tok-9", user_id=7, username="u", display_name="d")
    provider.login.return_value = result

    returned = gateway.login("u", "pw")

    # ADR-719：回包清洗后返回等值副本，不再透传原对象。
    assert returned == result
    provider.login.assert_called_once_with("u", "pw")
    token_store.save_token.assert_called_once_with(WenlaiGateway.TOKEN_KEY, "tok-9")
    runtime_config.update_wenlai_user.assert_called_once_with(
        username="u", display_name="d", user_id=7
    )


def test_c2_login_failure_propagates_without_saving_token_or_user():
    gateway, runtime_config, provider, token_store = _gateway()
    provider.login.side_effect = WenlaiServiceError("bad creds")

    with pytest.raises(WenlaiServiceError, match="bad creds"):
        gateway.login("u", "pw")

    token_store.save_token.assert_not_called()
    runtime_config.update_wenlai_user.assert_not_called()


# D. logout


def test_d1_logout_deletes_token_and_clears_user():
    gateway, runtime_config, _, token_store = _gateway()

    gateway.logout()

    token_store.delete_token.assert_called_once_with(WenlaiGateway.TOKEN_KEY)
    runtime_config.clear_wenlai_user.assert_called_once_with()


def test_d2_logout_delete_failure_warns_but_still_clears_user(monkeypatch):
    gateway, runtime_config, _, token_store = _gateway()
    token_store.delete_token.side_effect = RuntimeError("store gone")
    calls = []
    monkeypatch.setattr(gateway_module, "log_warning", lambda msg: calls.append(msg))

    gateway.logout()

    assert len(calls) == 1
    assert "store gone" in calls[0]
    runtime_config.clear_wenlai_user.assert_called_once_with()


# E. update_config


def test_e1_update_config_forwards_all_kwargs_and_refreshes_provider_url():
    gateway, runtime_config, provider, _ = _gateway()

    gateway.update_config(
        base_url="https://new.test/",
        length=300,
        difficulty_level=4,
        category="wangwen",
        segment_mode="auto",
        strict_length=True,
    )

    runtime_config.update_wenlai_config.assert_called_once_with(
        base_url="https://new.test/",
        length=300,
        difficulty_level=4,
        category="wangwen",
        segment_mode="auto",
        strict_length=True,
    )
    provider.update_base_url.assert_called_once_with(runtime_config.wenlai.base_url)


def test_e2_update_config_defaults_forward_none_and_still_refreshes_url():
    gateway, runtime_config, provider, _ = _gateway()

    gateway.update_config()

    runtime_config.update_wenlai_config.assert_called_once_with(
        base_url=None,
        length=None,
        difficulty_level=None,
        category=None,
        segment_mode=None,
        strict_length=None,
    )
    provider.update_base_url.assert_called_once_with(runtime_config.wenlai.base_url)


# F. fetch_random_text


def test_f1_fetch_random_text_forwards_kwargs_and_returns_provider_text():
    gateway, _, provider, _ = _gateway()
    text = WenlaiText(title="书", content="正文")
    provider.fetch_random_text.return_value = text

    returned = gateway.fetch_random_text(
        difficulty_level=4, length=300, strict_length=True, category="wangwen"
    )

    assert returned is text
    provider.fetch_random_text.assert_called_once_with(
        difficulty_level=4, length=300, strict_length=True, category="wangwen"
    )


# G. fetch_adjacent_text


def test_g1_fetch_adjacent_text_forwards_kwargs_and_returns_provider_text():
    gateway, _, provider, _ = _gateway()
    text = WenlaiText(title="书", content="下一段")
    provider.fetch_adjacent_text.return_value = text

    returned = gateway.fetch_adjacent_text(
        book_id=1,
        sort_num=5,
        direction="next",
        category="wangwen",
        end_sort_num=6,
        end_chars="尾",
        start_chars="头",
        length=200,
        strict_length=False,
    )

    assert returned is text
    provider.fetch_adjacent_text.assert_called_once_with(
        book_id=1,
        sort_num=5,
        direction="next",
        category="wangwen",
        end_sort_num=6,
        end_chars="尾",
        start_chars="头",
        length=200,
        strict_length=False,
    )


# H. 列表转发


def test_h1_get_difficulties_returns_provider_list():
    gateway, _, provider, _ = _gateway()
    difficulties = [WenlaiDifficulty(id=1, name="易", count=3)]
    provider.get_difficulties.return_value = difficulties

    assert gateway.get_difficulties() is difficulties
    provider.get_difficulties.assert_called_once_with()


def test_h2_get_categories_returns_provider_list():
    gateway, _, provider, _ = _gateway()
    categories = [WenlaiCategory(code="wangwen", name="网文")]
    provider.get_categories.return_value = categories

    assert gateway.get_categories() is categories
    provider.get_categories.assert_called_once_with()
