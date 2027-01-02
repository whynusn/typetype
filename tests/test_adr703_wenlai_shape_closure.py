"""ADR-703：ApiClient 返回形状 / 晴发文远端形状收口测试。"""

from unittest.mock import MagicMock

import httpx
import pytest

from src.backend.infrastructure.api_client import ApiClient
from src.backend.infrastructure.network_errors import NetworkDecodeError
from src.backend.integration.wenlai_provider import WenlaiProvider
from src.backend.ports.wenlai_provider import (
    WenlaiAuthRequiredError,
    WenlaiServiceError,
)


def _provider(response):
    api_client = MagicMock()
    api_client.request.return_value = response
    api_client.last_error = None
    return WenlaiProvider(api_client, "https://example.test", lambda: "token")


def _api_client(body: bytes) -> ApiClient:
    client = ApiClient.__new__(ApiClient)
    client._timeout = 20.0
    client._client = httpx.Client(
        transport=httpx.MockTransport(lambda request: httpx.Response(200, content=body))
    )
    client._last_error = None
    return client


@pytest.mark.parametrize("body", [b"[1, 2]", b'"hi"', b"42", b"true", b"null"])
def test_api_client_non_object_json_is_decode_failure(body):
    client = _api_client(body)
    assert client.request("GET", "https://e.invalid/") is None
    assert isinstance(client.last_error, NetworkDecodeError)


def test_api_client_object_json_unchanged():
    client = _api_client(b'{"code": 200, "data": []}')
    assert client.request("GET", "https://e.invalid/") == {"code": 200, "data": []}
    assert client.last_error is None


@pytest.mark.parametrize("response", [[1], "hi", 42, True])
def test_wenlai_non_dict_response_is_service_error(response):
    with pytest.raises(WenlaiServiceError):
        _provider(response).get_categories()


@pytest.mark.parametrize(
    ("code", "error"),
    [
        ("401", WenlaiAuthRequiredError),
        (401.0, WenlaiAuthRequiredError),
        (True, WenlaiServiceError),
        ([401], WenlaiServiceError),
        (10**400, WenlaiServiceError),
        ("9" * 5000, WenlaiServiceError),
    ],
)
def test_wenlai_code_shapes(code, error):
    with pytest.raises(error):
        _provider({"code": code, "data": []}).get_categories()


def test_wenlai_string_success_code_and_bounded_message():
    assert _provider({"code": "200", "data": []}).get_categories() == []
    with pytest.raises(WenlaiServiceError) as excinfo:
        _provider(
            {"code": 500, "msg": {"a": 1}, "message": "x" * 100_000}
        ).get_categories()
    assert len(str(excinfo.value)) == 512


@pytest.mark.parametrize(
    "count", ["abc", [1], {"a": 1}, float("nan"), float("inf"), -5]
)
def test_level_stats_poisoned_count_falls_back(count):
    provider = _provider({"code": 200, "data": {"levelStats": {"水": count}}})
    assert [(d.id, d.count) for d in provider.get_difficulties()] == [(2, 0)]


def test_level_stats_count_clamped_and_string_parsed():
    provider = _provider(
        {"code": 200, "data": {"levelStats": {"水": "12", "普": 10**400}}}
    )
    assert [(d.id, d.count) for d in provider.get_difficulties()] == [
        (2, 12),
        (4, 10**15),
    ]


def test_categories_bounded_deduped_and_inactive_shapes():
    items = [
        {"code": "a", "name": "A"},
        {"code": "a", "name": "dup"},
        {"code": "b", "isActive": 0},
        {"code": "c", "isActive": "false"},
        {"code": "d", "isActive": "0"},
        {"code": "e", "name": "n" * 100_000},
    ] + [{"code": f"c{i}"} for i in range(5000)]
    categories = _provider({"code": 200, "data": items}).get_categories()
    assert [c.code for c in categories[:2]] == ["a", "e"]
    assert len(categories) == 1000 - 4  # 前 1000 条内 4 条被过滤/去重
    assert len(categories[1].name) == 256


def test_difficulty_list_bounded_deduped_clamped():
    items = [
        {"id": -1, "name": "a", "count": -9},
        {"id": 0, "name": "dup-zero"},
        {"id": 10**400, "name": "b", "count": 10**400},
    ] + [{"id": i + 10} for i in range(5000)]
    difficulties = _provider({"code": 200, "data": items}).get_difficulties()
    assert difficulties[0].id == 0 and difficulties[0].count == 0
    assert difficulties[-1].id == 10**15
    assert len(difficulties) == 999


def test_text_huge_content_rejected_short_fields_bounded():
    base = {
        "bookName": "t" * 100_000,
        "content": "正文",
        "bookId": 10**400,
        "sortNum": -3,
        "difficultyScore": 1e308,
    }
    text = _provider({"code": 200, "data": base}).fetch_random_text(
        difficulty_level=0, length=0, strict_length=False, category=""
    )
    assert len(text.title) == 4096
    assert text.book_id == 10**15 and text.sort_num == 0
    assert text.difficulty_score == 10.0**12

    huge = dict(base, content="c" * 1_000_001)
    with pytest.raises(WenlaiServiceError, match="过长"):
        _provider({"code": 200, "data": huge}).fetch_random_text(
            difficulty_level=0, length=0, strict_length=False, category=""
        )


def test_login_huge_token_rejected_names_bounded():
    ok = {
        "code": 200,
        "data": {
            "token": "t" * 100,
            "username": "u" * 100_000,
            "displayName": "d" * 100_000,
            "userId": 10**400,
        },
    }
    result = _provider(ok).login("u", "pw")
    assert len(result.username) == 256 and len(result.display_name) == 256
    assert result.user_id == 10**15

    bad = {"code": 200, "data": {"token": "t" * 100_000}}
    with pytest.raises(WenlaiServiceError):
        _provider(bad).login("u", "pw")
