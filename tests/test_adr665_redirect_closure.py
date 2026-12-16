"""ADR-665 受控重定向收口测试。

此前三面口径分裂：httpx 生产 Client ``follow_redirects=False``
一律不跟随（文本抓取把 302 正文当内容、JSON/脚本/规则抓取
直接失败），urllib SDK 默认 opener 无条件跟随（探针实测
https 可降级 http、可跳 127.0.0.1/169.254.169.254、甚至
file:///etc/passwd 且 fetch_text 把本地文件当正文返回），
update_checker 自建 Client ``follow_redirects=True`` 无条件
跟随。本文件锁死单点策略（utils.http_body + ott_sdk.http_body
同口径）与各迁移面。
"""

from __future__ import annotations

import ast
import hashlib
import http.server
import threading
import urllib.error
import urllib.request
from pathlib import Path

import httpx
import pytest

from src.backend.ott_sdk import http_body as sdk_http_body
from src.backend.utils import http_body as utils_http_body
from src.backend.utils.http_body import (
    LimitedResponse,
    RedirectPolicyError,
    fetch_limited,
)

ROOT = Path(__file__).resolve().parents[1]


def _client(handler, **kwargs) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler), **kwargs)


class TestPolicyParity:
    """utils 与 ott_sdk 内联策略必须同口径（ADR-663 先例）。"""

    CASES = [
        # (current, location, initial, ok)
        ("https://a.com/x", "/y", "https://a.com/x", True),
        ("https://a.com/x", "https://b.com/y", "https://a.com/x", True),
        ("http://a.com/x", "https://a.com/y", "http://a.com/x", True),
        ("https://a.com/x", "http://a.com/y", "https://a.com/x", False),
        ("https://a.com/x", "file:///etc/passwd", "https://a.com/x", False),
        ("https://a.com/x", "ftp://b.com/y", "https://a.com/x", False),
        ("https://a.com/x", "https://127.0.0.1/y", "https://a.com/x", False),
        ("https://a.com/x", "https://[::1]/y", "https://a.com/x", False),
        ("https://a.com/x", "https://[::ffff:127.0.0.1]/y", "https://a.com/x", False),
        ("https://a.com/x", "https://2130706433/y", "https://a.com/x", False),
        ("https://a.com/x", "https://0x7f000001/y", "https://a.com/x", False),
        ("https://a.com/x", "https://169.254.169.254/", "https://a.com/x", False),
        ("https://a.com/x", "https://10.0.0.5/y", "https://a.com/x", False),
        ("https://a.com/x", "https://100.64.0.1/y", "https://a.com/x", False),
        ("https://a.com/x", "https://localhost/y", "https://a.com/x", False),
        ("https://a.com/x", "https://foo.localhost/y", "https://a.com/x", False),
        ("https://a.com/x", "https://user:pass@b.com/y", "https://a.com/x", False),
        ("https://a.com/x", "", "https://a.com/x", False),
        # 起始即私网字面量（用户自建 LAN 源）：私网跳转放行
        ("http://192.168.1.10/x", "/y", "http://192.168.1.10/x", True),
        (
            "http://192.168.1.10/x",
            "http://192.168.1.11/y",
            "http://192.168.1.10/x",
            True,
        ),
        ("http://127.0.0.1:8000/x", "/y", "http://127.0.0.1:8000/x", True),
    ]

    @pytest.mark.parametrize("current,location,initial,ok", CASES)
    def test_resolve_redirect_parity(self, current, location, initial, ok) -> None:
        results = []
        for module in (utils_http_body, sdk_http_body):
            try:
                results.append(module.resolve_redirect(current, location, initial))
            except module.RedirectPolicyError:
                results.append(None)
        assert results[0] == results[1]
        assert (results[0] is not None) is ok

    def test_strip_sensitive_headers_parity(self) -> None:
        headers = {
            "Authorization": "Bearer x",
            "Cookie": "a=b",
            "If-None-Match": '"etag"',
            "User-Agent": "typetype",
            "Accept": "application/json",
        }
        for module in (utils_http_body, sdk_http_body):
            same = module.strip_sensitive_headers(
                headers, "https://a.com/x", "https://a.com/y"
            )
            assert same == headers
            cross = module.strip_sensitive_headers(
                headers, "https://a.com/x", "https://b.com/y"
            )
            assert cross == {
                "User-Agent": "typetype",
                "Accept": "application/json",
            }


class TestFetchLimitedRedirects:
    def test_follows_relative_and_cross_origin(self) -> None:
        seen: list[tuple[str, dict]] = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append((str(request.url), dict(request.headers)))
            if request.url.host == "a.com":
                return httpx.Response(302, headers={"location": "https://b.com/new"})
            return httpx.Response(200, text="real content")

        resp = fetch_limited(
            _client(handler),
            "GET",
            "https://a.com/old",
            0,
            headers={
                "Authorization": "Bearer secret",
                "If-None-Match": '"etag"',
                "User-Agent": "typetype-test",
            },
        )
        assert resp.status_code == 200
        assert resp.text == "real content"
        # 跨 origin 剥离凭据与条件头，保留 UA
        second_headers = seen[1][1]
        assert "authorization" not in second_headers
        assert "if-none-match" not in second_headers
        assert second_headers.get("user-agent") == "typetype-test"

    @pytest.mark.parametrize(
        "location",
        [
            "http://a.com/downgrade",
            "file:///etc/passwd",
            "https://127.0.0.1/admin",
            "https://169.254.169.254/latest/meta-data/",
            "https://user:pass@b.com/",
        ],
    )
    def test_blocked_redirect_targets(self, location: str) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(302, headers={"location": location})

        with pytest.raises(RedirectPolicyError):
            fetch_limited(_client(handler), "GET", "https://a.com/old", 0)

    def test_client_follow_redirects_true_cannot_bypass_policy(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(302, headers={"location": "http://a.com/downgrade"})

        with pytest.raises(RedirectPolicyError):
            fetch_limited(
                _client(handler, follow_redirects=True),
                "GET",
                "https://a.com/old",
                0,
            )

    def test_redirect_loop_and_hop_cap(self) -> None:
        def loop_handler(request: httpx.Request) -> httpx.Response:
            target = "/b" if request.url.path == "/a" else "/a"
            return httpx.Response(302, headers={"location": target})

        with pytest.raises(RedirectPolicyError):
            fetch_limited(_client(loop_handler), "GET", "https://a.com/a", 0)

        def chain_handler(request: httpx.Request) -> httpx.Response:
            n = int(request.url.path.lstrip("/"))
            return httpx.Response(302, headers={"location": f"/{n + 1}"})

        with pytest.raises(RedirectPolicyError):
            fetch_limited(_client(chain_handler), "GET", "https://a.com/0", 0)

    def test_post_not_followed_and_3xx_is_failure(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                302, headers={"location": "https://b.com/"}, text="moved"
            )

        resp = fetch_limited(
            _client(handler), "POST", "https://a.com/api", 0, json={"x": 1}
        )
        assert resp.status_code == 302
        with pytest.raises(httpx.HTTPStatusError):
            resp.raise_for_status()

    def test_raise_for_status_304_still_ok(self) -> None:
        LimitedResponse(status_code=304, headers={}, content=b"").raise_for_status()
        with pytest.raises(httpx.HTTPStatusError):
            LimitedResponse(status_code=300, headers={}, content=b"").raise_for_status()

    def test_lan_initial_allows_private_redirect(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/old":
                return httpx.Response(301, headers={"location": "/new"})
            return httpx.Response(200, text="lan")

        resp = fetch_limited(_client(handler), "GET", "http://192.168.1.10/old", 0)
        assert resp.text == "lan"

    def test_fake_client_redirect_followed_with_same_policy(self) -> None:
        class FakeResponse:
            def __init__(self, status, headers, content):
                self.status_code = status
                self.headers = headers
                self.content = content
                self.text = content.decode()

        class FakeClient:
            def __init__(self):
                self.calls = []

            def get(self, url, **kwargs):
                self.calls.append(url)
                if url.endswith("/old"):
                    return FakeResponse(
                        302, {"Location": "https://b.com/new"}, b"moved"
                    )
                return FakeResponse(200, {}, b"real")

        fake = FakeClient()
        resp = fetch_limited(fake, "GET", "https://a.com/old", 0)
        assert resp.text == "real"
        assert fake.calls == ["https://a.com/old", "https://b.com/new"]


class TestUrllibRedirectPolicy:
    def test_initial_scheme_must_be_http(self) -> None:
        for url in ("file:///etc/passwd", "ftp://a.com/x", "gopher://a.com/"):
            with pytest.raises(ValueError):
                sdk_http_body.urlopen_with_redirect_policy(url, timeout=1)

    def test_handler_blocks_dangerous_targets(self) -> None:
        handler = sdk_http_body._PolicyRedirectHandler("https://a.com/x")
        req = urllib.request.Request("https://a.com/x")
        for location in (
            "http://a.com/downgrade",
            "file:///etc/passwd",
            "https://127.0.0.1/admin",
            "https://169.254.169.254/",
        ):
            assert (
                handler.redirect_request(req, None, 302, "Found", {}, location) is None
            )
        ok = handler.redirect_request(req, None, 302, "Found", {}, "https://b.com/y")
        assert ok is not None and ok.full_url == "https://b.com/y"

    def test_opener_follows_local_redirect(self) -> None:
        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                if self.path == "/old":
                    self.send_response(302)
                    self.send_header("Location", "/new")
                    self.end_headers()
                else:
                    body = b"local-real"
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)

            def log_message(self, *args):  # noqa: ANN002
                pass

        server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            url = f"http://127.0.0.1:{server.server_port}/old"
            with sdk_http_body.urlopen_with_redirect_policy(url, timeout=5) as response:
                assert response.read() == b"local-real"
        finally:
            server.shutdown()
            thread.join(timeout=5)

    def test_file_initial_url_is_explicit_local_read(self, tmp_path) -> None:
        """file:// 起始 URL（本地静态实例既有形态）显式本地有界读；
        服务器跳转 file:// 仍被策略拒绝（见 handler 测试）。"""
        from src.backend.ott_sdk.hub_client import (
            default_fetch_json,
            default_fetch_text,
        )

        entries = tmp_path / "entries.json"
        entries.write_text('{"entries": []}', encoding="utf-8")
        assert default_fetch_json()(entries.as_uri()) == {"entries": []}
        assert default_fetch_text()(entries.as_uri()) == '{"entries": []}'
        assert default_fetch_json(max_content_bytes=4)(entries.as_uri()) is None


class TestMigratedSurfaces:
    def test_script_download_follows_redirect(self, tmp_path) -> None:
        from src.backend.integration.ott_script_client import ScriptCache

        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/old.py":
                return httpx.Response(302, headers={"location": "https://cdn.com/s.py"})
            return httpx.Response(200, text="def fetch_entries():\n    return []\n")

        cache = ScriptCache.__new__(ScriptCache)
        cache._client = _client(handler)
        cache._router = None
        source = cache._download_once("https://a.com/old.py", 1024 * 1024)
        assert "fetch_entries" in source

    def test_update_download_follows_redirect(self, tmp_path) -> None:
        from src.backend.integration.update_checker import UpdateChecker

        payload = b"archive-bytes"

        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.host == "github.com":
                return httpx.Response(
                    302,
                    headers={"location": "https://objects.example.com/a.zip"},
                )
            return httpx.Response(200, content=payload)

        checker = UpdateChecker.__new__(UpdateChecker)
        checker._client = _client(handler, follow_redirects=True)
        dest = tmp_path / "a.part"
        digest = checker._stream_download("https://github.com/a.zip", dest)
        assert digest == hashlib.sha256(payload).hexdigest()
        assert dest.read_bytes() == payload

    def test_update_download_downgrade_blocked(self, tmp_path) -> None:
        from src.backend.integration.update_checker import UpdateChecker

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                302, headers={"location": "http://objects.example.com/a.zip"}
            )

        checker = UpdateChecker.__new__(UpdateChecker)
        checker._client = _client(handler, follow_redirects=True)
        with pytest.raises(RedirectPolicyError):
            checker._stream_download("https://github.com/a.zip", tmp_path / "a.part")

    def test_rule_fetch_redirect_repins_each_hop(self) -> None:
        from src.backend.integration.ott_rule_interpreter import OttRuleInterpreter

        pinned: list[str] = []

        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/old":
                return httpx.Response(302, headers={"location": "https://b.com/new"})
            return httpx.Response(200, text='[{"title": "t"}]')

        interp = OttRuleInterpreter.__new__(OttRuleInterpreter)
        interp._client = _client(handler)
        interp._max_bytes = 1024 * 1024

        def fake_pin(url, headers):
            pinned.append(url)
            return url, dict(headers)

        interp._pin_url = fake_pin
        result = interp._fetch("https://a.com/old", "GET", {})
        assert result == '[{"title": "t"}]'
        assert pinned == ["https://a.com/old", "https://b.com/new"]

    def test_rule_fetch_redirect_to_private_blocked(self) -> None:
        from src.backend.integration.ott_rule_interpreter import OttRuleInterpreter

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(302, headers={"location": "https://127.0.0.1/admin"})

        interp = OttRuleInterpreter.__new__(OttRuleInterpreter)
        interp._client = _client(handler)
        interp._max_bytes = 1024
        interp._pin_url = lambda url, headers: (url, dict(headers))
        assert interp._fetch("https://a.com/old", "GET", {}) is None


class TestInventory:
    """AST 盘点：src 内不得再有无条件跟随/裸 urlopen 回潮。"""

    def test_no_bare_urlopen_or_follow_redirects_true(self) -> None:
        offenders: list[str] = []
        for path in (ROOT / "src").rglob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call):
                    func = node.func
                    if isinstance(func, ast.Attribute) and func.attr == "urlopen":
                        offenders.append(f"{path.name}:{node.lineno} urlopen")
                    for keyword in node.keywords:
                        if (
                            keyword.arg == "follow_redirects"
                            and isinstance(keyword.value, ast.Constant)
                            and keyword.value.value is True
                        ):
                            offenders.append(
                                f"{path.name}:{node.lineno} follow_redirects=True"
                            )
        assert offenders == []
