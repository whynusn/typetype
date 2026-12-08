"""ADR-597: wenlai_provider.py 剩余单点盲区目标测试收口。

覆盖 ADR-596 轮全量报告中 wenlai_provider.py 的 32 行缺失
（73% -> 100%）：update_base_url / _url 无前导斜杠 / 空 token 鉴权头 /
_data 无 last_error 与非 200 码 / _safe_int 转换失败 / login 整方法 /
get_difficulties 列表分支与 _parse_difficulty_list / get_categories 非列表
与脏条目 / _parse_text 非 dict 与空标题空内容。全部以 ApiClient MagicMock
替身驱动，无真实网络。
"""

from unittest.mock import MagicMock

import pytest

from src.backend.integration.wenlai_provider import (
    WenlaiAuthRequiredError,
    WenlaiProvider,
    WenlaiServiceError,
)


def _provider(response=None, *, token="token", last_error=None):
    api_client = MagicMock()
    api_client.request.return_value = response
    api_client.last_error = last_error
    return WenlaiProvider(
        api_client, "https://example.test/", lambda: token
    ), api_client


def _random_data(**overrides):
    data = {"bookName": "书", "content": "正文"}
    data.update(overrides)
    return {"code": 200, "data": data}


# A. URL 与鉴权头


def test_a1_update_base_url_strips_trailing_slashes_and_applies():
    provider, api_client = _provider(_random_data())
    provider.update_base_url("https://new.test///")

    provider.fetch_random_text(
        difficulty_level=0, length=0, strict_length=False, category=""
    )

    _, url = api_client.request.call_args.args
    assert url == "https://new.test/api/texts/random"


def test_a2_url_adds_leading_slash_for_bare_path():
    provider, _ = _provider()
    assert provider._url("api/texts/random") == "https://example.test/api/texts/random"
    assert provider._url("/api/texts/random") == "https://example.test/api/texts/random"


def test_a3_empty_token_sends_no_auth_header():
    provider, api_client = _provider(_random_data(), token="")
    provider.fetch_random_text(
        difficulty_level=0, length=0, strict_length=False, category=""
    )
    assert api_client.request.call_args.kwargs["headers"] == {}


def test_a4_none_token_sends_no_auth_header():
    provider, api_client = _provider(_random_data(), token=None)
    provider.fetch_random_text(
        difficulty_level=0, length=0, strict_length=False, category=""
    )
    assert api_client.request.call_args.kwargs["headers"] == {}


# B. _data 错误分支


def test_b1_none_response_without_last_error_raises_service_error():
    provider, _ = _provider(None, last_error=None)
    with pytest.raises(WenlaiServiceError, match="晴发文服务请求失败"):
        provider.fetch_random_text(
            difficulty_level=0, length=0, strict_length=False, category=""
        )


def test_b2_non_200_uses_msg():
    provider, _ = _provider({"code": 500, "msg": "服务端炸了"})
    with pytest.raises(WenlaiServiceError, match="服务端炸了"):
        provider.fetch_random_text(
            difficulty_level=0, length=0, strict_length=False, category=""
        )


def test_b3_non_200_falls_back_to_message_key():
    provider, _ = _provider({"code": 503, "message": "稍后再试"})
    with pytest.raises(WenlaiServiceError, match="稍后再试"):
        provider.fetch_random_text(
            difficulty_level=0, length=0, strict_length=False, category=""
        )


def test_b4_non_200_without_msg_or_message_uses_default():
    provider, _ = _provider({"code": 500})
    with pytest.raises(WenlaiServiceError, match="晴发文服务请求失败"):
        provider.fetch_random_text(
            difficulty_level=0, length=0, strict_length=False, category=""
        )


def test_b5_non_200_empty_msg_falls_through_to_message():
    provider, _ = _provider({"code": 500, "msg": "", "message": "兜底文案"})
    with pytest.raises(WenlaiServiceError, match="兜底文案"):
        provider.fetch_random_text(
            difficulty_level=0, length=0, strict_length=False, category=""
        )


def test_b6_missing_code_returns_data_without_raising():
    provider, _ = _provider({"data": {"bookName": "书", "content": "正文"}})
    text = provider.fetch_random_text(
        difficulty_level=0, length=0, strict_length=False, category=""
    )
    assert text.title == "书"
    assert text.content == "正文"


# C. 安全转换守卫


def test_c1_safe_int_bad_string_returns_zero():
    provider, _ = _provider(_random_data(bookId="bad"))
    text = provider.fetch_random_text(
        difficulty_level=0, length=0, strict_length=False, category=""
    )
    assert text.book_id == 0


def test_c2_safe_int_none_first_key_falls_to_second_key():
    provider, _ = _provider(_random_data(bookId=None, book_id=7))
    text = provider.fetch_random_text(
        difficulty_level=0, length=0, strict_length=False, category=""
    )
    assert text.book_id == 7


def test_c3_safe_float_bad_string_returns_zero():
    provider, _ = _provider(_random_data(difficultyScore="bad"))
    text = provider.fetch_random_text(
        difficulty_level=0, length=0, strict_length=False, category=""
    )
    assert text.difficulty_score == 0.0


def test_c4_safe_str_non_string_title_falls_back_to_name():
    provider, _ = _provider(_random_data(bookName=123, name="名#后缀"))
    text = provider.fetch_random_text(
        difficulty_level=0, length=0, strict_length=False, category=""
    )
    assert text.title == "名"


def test_c5_safe_float_none_returns_zero():
    provider, _ = _provider(_random_data(difficultyScore=None))
    text = provider.fetch_random_text(
        difficulty_level=0, length=0, strict_length=False, category=""
    )
    assert text.difficulty_score == 0.0


# D. login 整方法


def test_d1_login_success_parses_all_fields():
    provider, api_client = _provider(
        {
            "code": 200,
            "data": {
                "token": "tok-1",
                "userId": 9,
                "username": "alice",
                "displayName": "艾丽丝",
            },
        }
    )
    result = provider.login("alice", "secret")

    assert result.token == "tok-1"
    assert result.user_id == 9
    assert result.username == "alice"
    assert result.display_name == "艾丽丝"
    method, url = api_client.request.call_args.args
    assert method == "POST"
    assert url == "https://example.test/api/auth/login"
    assert api_client.request.call_args.kwargs["json"] == {
        "username": "alice",
        "password": "secret",
    }


def test_d2_login_falls_back_to_access_token():
    provider, _ = _provider({"code": 200, "data": {"accessToken": "tok-2", "id": 4}})
    result = provider.login("bob", "secret")
    assert result.token == "tok-2"
    assert result.user_id == 4


def test_d3_login_non_dict_data_raises_format_error():
    provider, _ = _provider({"code": 200, "data": ["not", "a", "dict"]})
    with pytest.raises(WenlaiServiceError, match="登录响应格式错误"):
        provider.login("alice", "secret")


def test_d4_login_missing_token_raises():
    provider, _ = _provider({"code": 200, "data": {"userId": 1}})
    with pytest.raises(WenlaiServiceError, match="登录响应缺少 token"):
        provider.login("alice", "secret")


def test_d5_login_username_falls_back_to_argument_and_display_name_empty():
    provider, _ = _provider({"code": 200, "data": {"token": "tok-3"}})
    result = provider.login("carol", "secret")
    assert result.username == "carol"
    assert result.display_name == ""
    assert result.user_id == 0


def test_d6_login_401_raises_auth_required():
    provider, _ = _provider({"code": 401, "msg": "未登录"})
    with pytest.raises(WenlaiAuthRequiredError):
        provider.login("alice", "secret")


# E. get_difficulties 列表分支与 _parse_difficulty_list


def test_e1_difficulties_from_list_parses_skips_non_dict_and_sorts():
    provider, _ = _provider(
        {
            "code": 200,
            "data": [
                {"id": 2, "name": "水", "count": 5},
                "junk",
                {"id": 1, "name": "淼", "count": 1},
                {"id": 3, "name": "易"},
            ],
        }
    )
    difficulties = provider.get_difficulties()
    assert [(d.id, d.name, d.count) for d in difficulties] == [
        (1, "淼", 1),
        (2, "水", 5),
        (3, "易", 0),
    ]


def test_e2_difficulties_non_dict_non_list_returns_empty():
    provider, _ = _provider({"code": 200, "data": "oops"})
    assert provider.get_difficulties() == []


def test_e3_difficulties_dict_without_level_stats_returns_empty():
    provider, _ = _provider({"code": 200, "data": {"other": 1}})
    assert provider.get_difficulties() == []


def test_e4_difficulties_unknown_label_filtered_and_none_count_zero():
    provider, _ = _provider(
        {"code": 200, "data": {"levelStats": {"淼": 1, "未知标签": 9, "普": None}}}
    )
    difficulties = provider.get_difficulties()
    assert [(d.id, d.name, d.count) for d in difficulties] == [
        (1, "淼", 1),
        (4, "普", 0),
    ]


def test_e5_difficulties_empty_level_stats_returns_empty():
    provider, _ = _provider({"code": 200, "data": {"levelStats": {}}})
    assert provider.get_difficulties() == []


# F. get_categories 脏条目


def test_f1_categories_non_list_returns_empty():
    provider, _ = _provider({"code": 200, "data": {"code": "wangwen"}})
    assert provider.get_categories() == []


def test_f2_categories_skips_non_dict_items():
    provider, _ = _provider(
        {"code": 200, "data": ["junk", {"code": "wangwen", "name": "网文"}]}
    )
    categories = provider.get_categories()
    assert [(c.code, c.name) for c in categories] == [("wangwen", "网文")]


def test_f3_categories_skips_items_without_code():
    provider, _ = _provider(
        {
            "code": 200,
            "data": [
                {"name": "无码"},
                {"code": "", "name": "空码"},
                {"code": "wangwen", "name": "网文"},
            ],
        }
    )
    categories = provider.get_categories()
    assert [(c.code, c.name) for c in categories] == [("wangwen", "网文")]


def test_f4_categories_name_defaults_to_code():
    provider, _ = _provider({"code": 200, "data": [{"code": "wangwen"}]})
    categories = provider.get_categories()
    assert [(c.code, c.name) for c in categories] == [("wangwen", "wangwen")]


# G. _parse_text 标题与内容守卫


def test_g1_parse_text_non_dict_raises_format_error():
    provider, _ = _provider({"code": 200, "data": ["not", "a", "dict"]})
    with pytest.raises(WenlaiServiceError, match="返回的数据格式错误"):
        provider.fetch_random_text(
            difficulty_level=0, length=0, strict_length=False, category=""
        )


def test_g2_parse_text_without_title_uses_unknown_title():
    provider, _ = _provider({"code": 200, "data": {"content": "正文"}})
    text = provider.fetch_random_text(
        difficulty_level=0, length=0, strict_length=False, category=""
    )
    assert text.title == "未知标题"


def test_g3_parse_text_name_fallback_strips_hash_suffix():
    provider, _ = _provider(
        {"code": 200, "data": {"name": "名#后缀", "content": "正文"}}
    )
    text = provider.fetch_random_text(
        difficulty_level=0, length=0, strict_length=False, category=""
    )
    assert text.title == "名"


def test_g4_parse_text_empty_content_raises():
    provider, _ = _provider(_random_data(content=""))
    with pytest.raises(WenlaiServiceError, match="文章内容为空"):
        provider.fetch_random_text(
            difficulty_level=0, length=0, strict_length=False, category=""
        )


def test_g5_parse_text_non_string_content_raises():
    provider, _ = _provider(_random_data(content=123))
    with pytest.raises(WenlaiServiceError, match="文章内容为空"):
        provider.fetch_random_text(
            difficulty_level=0, length=0, strict_length=False, category=""
        )


# H. fetch_adjacent_text 参数默认


def test_h1_adjacent_empty_category_defaults_to_wangwen():
    provider, api_client = _provider(_random_data())
    provider.fetch_adjacent_text(
        book_id=1,
        sort_num=1,
        direction="next",
        category="",
        end_sort_num=0,
        end_chars="",
        start_chars="",
        length=0,
        strict_length=False,
    )
    assert api_client.request.call_args.kwargs["params"]["category"] == "wangwen"
