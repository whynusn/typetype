"""ADR-548：integration/ott_rule_interpreter.py 剩余单点盲区目标测试收口。

缺口来源：全量 coverage（ADR-547 轮，hidden_files/coverage_adr547_src.txt）
显示该模块 87%（188 句 / 19 缺失 / 76 分支 / 12 未走完），缺失行全部
集中在三处语义：命名正则提取的守卫分支、CSS 提取的导入失败分支、
list_entries 分页循环与 _pin_url/_fetch 的失败分支。

生产代码一字未动；另有三处不可达分支见 ADR-548 文档“不可达定性”节。
"""

from __future__ import annotations

import json
import socket
import sys
from unittest.mock import MagicMock

import httpx
import pytest

from src.backend.integration import ott_rule_interpreter as interp_mod
from src.backend.integration.ott_rule_interpreter import (
    MAX_TOTAL_ENTRIES,
    OttRuleInterpreter,
    _extract_css_selector,
    _extract_regex,
)


@pytest.fixture(autouse=True)
def _mock_dns(monkeypatch):
    """域名解析固定为公网 IP，保证全部测试离线且确定。"""
    monkeypatch.setattr(
        "src.backend.integration.ott_rule_interpreter.socket.getaddrinfo",
        lambda _host, _port: [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))
        ],
    )


class _MockResponse:
    def __init__(self, text, status_code=200):
        self._text = text
        self.status_code = status_code
        self.headers = {"content-length": str(len(text))}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError("err", request=MagicMock(), response=self)

    @property
    def text(self):
        return self._text

    def iter_text(self, chunk_size: int = 1):
        yield self._text


def _mock_client(json_data=None, text="", status_code=200):
    client = MagicMock(spec=httpx.Client)
    if json_data is not None:
        text = json.dumps(json_data)
    client.get.return_value = _MockResponse(text, status_code)
    client.post.return_value = _MockResponse(text, status_code)
    return client


def _rule(url="https://example.com/api", extract=None, pagination=None):
    return {
        "request": {"url": url, "method": "GET"},
        "extract": extract or {"title": "$.title", "content": "$.content"},
        "transform": [],
        "pagination": pagination or {},
    }


# ---------------------------------------------------------------------------
# _extract_regex 守卫分支（145 / 147 / 149 / 152 / 156-159 行）
# ---------------------------------------------------------------------------


class TestExtractRegexGuards:
    def test_empty_pattern_returns_empty(self) -> None:
        assert _extract_regex("some text", "") == {}

    def test_empty_text_returns_empty(self) -> None:
        assert _extract_regex("", "(?P<a>x)") == {}

    def test_text_over_limit_is_truncated_before_worker(self, monkeypatch) -> None:
        seen: dict[str, str] = {}

        def _fake_run_regex(payload):
            seen["text"] = payload["text"]
            return {"groups": {"a": "y"}}

        monkeypatch.setattr(interp_mod, "_run_regex", _fake_run_regex)
        result = _extract_regex("x" * 10_001, "(?P<a>x)")
        assert result == {"a": "y"}
        assert len(seen["text"]) == 10_000

    def test_nested_quantifier_returns_empty_without_worker(self, monkeypatch) -> None:
        def _must_not_run(_payload):
            raise AssertionError("_run_regex 不应在嵌套量词时被调用")

        monkeypatch.setattr(interp_mod, "_run_regex", _must_not_run)
        assert _extract_regex("aaaaaaaa", "(a+)+") == {}

    def test_worker_returns_none_returns_empty(self, monkeypatch) -> None:
        monkeypatch.setattr(interp_mod, "_run_regex", lambda _p: None)
        assert _extract_regex("abc", "(?P<a>x)") == {}

    def test_content_branch_returns_content_dict(self, monkeypatch) -> None:
        monkeypatch.setattr(interp_mod, "_run_regex", lambda _p: {"content": "hello"})
        assert _extract_regex("abc", "(?P<a>x)") == {"content": "hello"}

    def test_content_branch_non_string_returns_empty(self, monkeypatch) -> None:
        monkeypatch.setattr(
            interp_mod, "_run_regex", lambda _p: {"groups": "nope", "content": 42}
        )
        assert _extract_regex("abc", "(?P<a>x)") == {}


# ---------------------------------------------------------------------------
# _extract_css_selector（169 / 172-173 行）
# ---------------------------------------------------------------------------


class TestExtractCssSelector:
    def test_empty_html_returns_empty(self) -> None:
        assert _extract_css_selector("", "p") == ""

    def test_empty_selector_returns_empty(self) -> None:
        assert _extract_css_selector("<p>x</p>", "") == ""

    def test_bs4_missing_returns_empty(self, monkeypatch) -> None:
        monkeypatch.setitem(sys.modules, "bs4", None)
        assert _extract_css_selector("<p>x</p>", "p") == ""


# ---------------------------------------------------------------------------
# list_entries：DNS 失败（294 行）与分页 URL 失效（337-339 行）
# ---------------------------------------------------------------------------


class TestListEntriesFailureBranches:
    def test_dns_failed_url_returns_none(self, monkeypatch) -> None:
        def _raise_gaierror(_host, _port):
            raise socket.gaierror("Name or service not known")

        monkeypatch.setattr(
            "src.backend.integration.ott_rule_interpreter.socket.getaddrinfo",
            _raise_gaierror,
        )
        client = _mock_client([{"title": "T", "content": "C"}])
        interp = OttRuleInterpreter(client)
        assert interp.list_entries(_rule(), "r1") is None
        assert client.get.call_count == 0

    def _paged_setup(self):
        page1 = [{"title": "P1", "content": "page1"}]
        client = MagicMock(spec=httpx.Client)
        client.get.side_effect = [_MockResponse(json.dumps(page1))]
        rule = _rule(
            url="https://example.com/api?page={page}",
            pagination={"param": "page", "start": 1, "step": 1, "max_pages": 5},
        )
        return client, rule

    def test_page2_url_invalid_dns_failed_returns_partial(self, monkeypatch) -> None:
        client, rule = self._paged_setup()
        monkeypatch.setattr(
            interp_mod,
            "validate_url",
            lambda url: url != "https://example.com/api?page=2",
        )
        monkeypatch.setattr(interp_mod, "_url_dns_failed", lambda _url: True)
        interp = OttRuleInterpreter(client)
        entries = interp.list_entries(rule, "r1")
        assert len(entries) == 1
        assert entries[0]["title"] == "P1"
        assert client.get.call_count == 1

    def test_page2_url_invalid_dns_ok_breaks_with_partial(self, monkeypatch) -> None:
        client, rule = self._paged_setup()
        monkeypatch.setattr(
            interp_mod,
            "validate_url",
            lambda url: url != "https://example.com/api?page=2",
        )
        monkeypatch.setattr(interp_mod, "_url_dns_failed", lambda _url: False)
        interp = OttRuleInterpreter(client)
        entries = interp.list_entries(rule, "r1")
        assert len(entries) == 1
        assert entries[0]["title"] == "P1"
        assert client.get.call_count == 1

    def test_single_page_over_cap_breaks_at_max_total(self) -> None:
        big = [{"title": f"T{i}", "content": f"C{i}"} for i in range(1001)]
        client = _mock_client(big)
        interp = OttRuleInterpreter(client)
        entries = interp.list_entries(_rule(), "r1", max_pages=1)
        assert len(entries) == MAX_TOTAL_ENTRIES == 1000


# ---------------------------------------------------------------------------
# _pin_url / _fetch（389 / 426 行）
# ---------------------------------------------------------------------------


class TestPinUrlAndFetch:
    def test_pin_url_rejected_empty_url(self) -> None:
        interp = OttRuleInterpreter(_mock_client([]))
        assert interp._pin_url("", {}) == (None, {})

    def test_pin_url_rejected_unparseable_url(self) -> None:
        interp = OttRuleInterpreter(_mock_client([]))
        assert interp._pin_url("http://[::1", {}) == (None, {})

    def test_fetch_returns_none_when_pin_rejected(self, monkeypatch) -> None:
        client = _mock_client([])
        interp = OttRuleInterpreter(client)
        monkeypatch.setattr(interp, "_pin_url", lambda _url, _headers: (None, {}))
        assert interp._fetch("https://example.com/api", "GET", {}) is None
        assert client.get.call_count == 0
