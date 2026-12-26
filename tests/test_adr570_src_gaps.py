"""ADR-570：ott_script_runner.py 凭据/配置解析与网络门控段剩余单点盲区目标测试收口（Part 4）。

范围：_SandboxSecrets.get_secret 关闭失败分支 / _parse_runner_config
整段 / _NetworkGate.__init__ 非字符串条目分支 / _install_dns_pin /
_make_gated_client_cls（_GatedClient.__init__ / send /
_send_single_request）/ _make_module_fn / _make_request_fn /
_make_stream_fn；QML 一字未动。

Part 4 至此收口：ott_script_runner.py 剩余 84 缺失句中落在凭据/配置
解析与网络门控段的 43 句（ADR-569 轮全量报告
coverage_adr569_src.txt：712-713、723-745、816、873-875、909-915、
920-923、932-934、942-944、955-961）。

夹具：get_secret 关闭失败经 os.close 假注入隔离（作用域仅限本则
测试，事后用保存的真 close 关 fd）；_parse_runner_config 是纯函数
直接调用；_install_dns_pin 经记录桩 getaddrinfo 隔离，事后恢复原
函数；_GatedClient.send 经 httpx.MockTransport 隔离，绝不真实联网；
_make_module_fn/_make_request_fn/_make_stream_fn 经自造假 Client 类
隔离，绝不真实建 httpx.Client；字面值断言纪律（ADR-567 B5 教训：
自引用恒成立）——期望值一律用字面值。

附带生产修复（本轮测试暴露）：_GatedClient.send 注释声称“重定向
递归（_send_handling_redirects → self.send）每个跳转 hop 都重新
校验”，实测 httpx 0.28.1 的 _send_handling_redirects 直接调
_send_single_request，不经过 self.send——follow_redirects=True 时
白名单外 Location 会被跟随，白名单可被重定向绕过。修复：在
_GatedClient 上覆盖 _send_single_request（每一次真实发包的必经点，
含重定向/auth 重试的每一跳），先 gate.check 再发包；send 的卡保留
作快失败。E7 为该绕过的回归测试。
"""

from __future__ import annotations

import json
import os
import socket

import httpx
import pytest

from src.backend.integration import ott_script_runner as runner


# ── A. _SandboxSecrets.get_secret 关闭失败分支 ────────────────────────


def test_a1_close_failure_is_swallowed(monkeypatch) -> None:
    """fd 关闭抛 OSError 时仍返回凭据值、不向外抛错（712-713）。"""
    r, w = os.pipe()
    real_close = os.close
    try:
        os.write(w, b"api-token-123")
        real_close(w)

        def _raising_close(_fd: int) -> None:
            raise OSError("close failed")

        monkeypatch.setattr(os, "close", _raising_close)
        helper = runner._SandboxSecrets({"k": r})
        assert helper.get_secret("k") == "api-token-123"
    finally:
        try:
            real_close(r)
        except OSError:
            pass


# ── B. _parse_runner_config ───────────────────────────────────────────


def test_b1_empty_or_blank_raw_returns_empty() -> None:
    """空串 / 纯空白 → 空凭据、空白名单（725-726）。"""
    assert runner._parse_runner_config("") == ({}, [])
    assert runner._parse_runner_config("   \n\t ") == ({}, [])


def test_b2_invalid_json_returns_empty() -> None:
    """非法 JSON → 空凭据、空白名单，不抛错（728-730）。"""
    assert runner._parse_runner_config("{not json") == ({}, [])
    assert runner._parse_runner_config('{"secrets": ') == ({}, [])


def test_b3_non_dict_json_returns_empty() -> None:
    """JSON 非对象（数组/数字/字符串）→ 空凭据、空白名单（731-732）。"""
    assert runner._parse_runner_config("[1, 2]") == ({}, [])
    assert runner._parse_runner_config("5") == ({}, [])
    assert runner._parse_runner_config('"x"') == ({}, [])


def test_b4_valid_secrets_mapping_parsed() -> None:
    """合法 secrets 映射逐项落袋（733-741）。"""
    raw = json.dumps({"secrets": {"k": {"fd": 7}, "j": {"fd": 3}}})
    secrets, allowlist = runner._parse_runner_config(raw)
    assert secrets == {"k": 7, "j": 3}
    assert allowlist == []


def test_b5_malformed_secret_specs_dropped() -> None:
    """fd 非 int / spec 非 dict / 缺 fd 的条目丢弃，合法条目保留。"""
    raw = json.dumps(
        {
            "secrets": {
                "ok": {"fd": 5},
                "str_fd": {"fd": "5"},
                "float_fd": {"fd": 5.0},
                "no_fd": {},
                "not_dict": 7,
                "none_spec": None,
            }
        }
    )
    secrets, _allowlist = runner._parse_runner_config(raw)
    assert secrets == {"ok": 5}


def test_b6_secrets_not_a_dict_ignored() -> None:
    """secrets 非 dict → 整段忽略（734 直通 742）。"""
    raw = json.dumps({"secrets": ["k"]})
    assert runner._parse_runner_config(raw) == ({}, [])
    raw = json.dumps({"secrets": "k"})
    assert runner._parse_runner_config(raw) == ({}, [])


def test_b7_network_allowlist_filters_blank_and_non_str() -> None:
    """allowlist 只保留非空字符串条目，原样保留（742-744）。"""
    raw = json.dumps(
        {
            "network_allowlist": [
                "example.com",
                "  ",
                123,
                "",
                "api.other.org",
                None,
                "UPPER.ORG ",
            ]
        }
    )
    _secrets, allowlist = runner._parse_runner_config(raw)
    assert allowlist == ["example.com", "api.other.org", "UPPER.ORG "]


def test_b8_network_allowlist_not_a_list_ignored() -> None:
    """network_allowlist 非 list → 忽略（743 直通 745）。"""
    raw = json.dumps({"network_allowlist": "example.com"})
    assert runner._parse_runner_config(raw) == ({}, [])
    raw = json.dumps({"network_allowlist": {"a": 1}})
    assert runner._parse_runner_config(raw) == ({}, [])


def test_b9_secrets_and_allowlist_parsed_together() -> None:
    """两段同在时同时解析；两键缺失时返回双空。"""
    raw = json.dumps(
        {"secrets": {"k": {"fd": 9}}, "network_allowlist": ["example.com"]}
    )
    assert runner._parse_runner_config(raw) == ({"k": 9}, ["example.com"])
    assert runner._parse_runner_config("{}") == ({}, [])


# ── C. _NetworkGate.__init__ 非字符串条目 ────────────────────────────


def test_c1_non_str_entries_skipped() -> None:
    """非字符串条目跳过不入白名单，其余条目照常生效（816）。"""
    gate = runner._NetworkGate([123, None, True, "example.com"])
    assert gate._entries == ["example.com"]
    assert gate.allows("https://example.com/x") is True
    assert gate.allows("https://other.example/x") is False


# ── D. _install_dns_pin ───────────────────────────────────────────────


def test_d1_install_wraps_getaddrinfo_and_filters_private(monkeypatch) -> None:
    """安装后 getaddrinfo 被包装：委托原函数、私网结果被剔除（873-875）。"""
    calls: list[tuple] = []

    def _fake_getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):
        calls.append((host, port, family, type, proto, flags))
        return [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 80)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 80)),
        ]

    original = socket.getaddrinfo
    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo)
    try:
        runner._install_dns_pin()
        assert socket.getaddrinfo is not _fake_getaddrinfo
        results = socket.getaddrinfo("example.com", 80)
        assert results == [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 80))
        ]
        assert calls == [("example.com", 80, 0, 0, 0, 0)]
    finally:
        socket.getaddrinfo = original


def test_d2_install_replaces_real_getaddrinfo() -> None:
    """对真实 socket.getaddrinfo 安装即替换（不真实解析），事后恢复。"""
    original = socket.getaddrinfo
    try:
        runner._install_dns_pin()
        assert socket.getaddrinfo is not original
        assert callable(socket.getaddrinfo)
    finally:
        socket.getaddrinfo = original


# ── E. _make_gated_client_cls / _GatedClient ──────────────────────────


def _ok_handler(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, text="ok")


def test_e1_proxy_kwarg_rejected() -> None:
    """proxy 构造参数被拒（909-910 前半）。"""
    gate = runner._NetworkGate(["example.com"])
    cls = runner._make_gated_client_cls(gate)
    with pytest.raises(ValueError, match="沙箱禁止自定义代理/挂载"):
        cls(proxy="http://127.0.0.1:8080")


def test_e2_mounts_kwarg_rejected() -> None:
    """mounts 构造参数被拒（909-910 后半）。"""
    gate = runner._NetworkGate(["example.com"])
    cls = runner._make_gated_client_cls(gate)
    with pytest.raises(ValueError, match="沙箱禁止自定义代理/挂载"):
        cls(mounts={"https://": httpx.HTTPTransport()})


def test_e3_trust_env_forced_false_and_gate_attached() -> None:
    """trust_env=True 也被强制 False，且 _sandbox_gate 挂上 gate（913-915）。"""
    gate = runner._NetworkGate(["example.com"])
    cls = runner._make_gated_client_cls(gate)
    client = cls(transport=httpx.MockTransport(_ok_handler), trust_env=True)
    try:
        assert client._trust_env is False
        assert client._sandbox_gate is gate
    finally:
        client.close()


def test_e4_default_trust_env_is_false() -> None:
    """不传 trust_env 时默认即 False（913-915 直通）。"""
    gate = runner._NetworkGate(["example.com"])
    cls = runner._make_gated_client_cls(gate)
    client = cls(transport=httpx.MockTransport(_ok_handler))
    try:
        assert client._trust_env is False
    finally:
        client.close()


def test_e5_send_allowed_url_returns_response() -> None:
    """白名单内 URL 经 send 放行，返回 MockTransport 响应（920-923）。"""
    gate = runner._NetworkGate(["example.com"])
    cls = runner._make_gated_client_cls(gate)
    seen: list[str] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return httpx.Response(200, text="ok")

    client = cls(transport=httpx.MockTransport(_handler))
    try:
        resp = client.send(httpx.Request("GET", "https://example.com/x"))
        assert resp.status_code == 200
        assert resp.text == "ok"
        assert seen == ["https://example.com/x"]
    finally:
        client.close()


def test_e6_send_denied_url_raises_before_transport() -> None:
    """白名单外 URL 经 send 拒绝，transport 一次也不被调用（920 直通）。"""
    gate = runner._NetworkGate(["example.com"])
    cls = runner._make_gated_client_cls(gate)
    seen: list[str] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return httpx.Response(200, text="ok")

    client = cls(transport=httpx.MockTransport(_handler))
    try:
        with pytest.raises(runner._NetworkDeniedError, match="不在网络白名单内"):
            client.send(httpx.Request("GET", "https://evil.example/x"))
        assert seen == []
    finally:
        client.close()


def test_e7_redirect_hop_to_denied_host_is_blocked() -> None:
    """重定向 hop 到白名单外域名同样被拒（_send_single_request 设卡）。

    回归：httpx 0.28.1 的 _send_handling_redirects 直接调
    _send_single_request，不经过 send；只在 send 设卡时本则会拿到
    200 而非 _NetworkDeniedError。
    """
    gate = runner._NetworkGate(["example.com"])
    cls = runner._make_gated_client_cls(gate)

    def _handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/r":
            return httpx.Response(302, headers={"location": "https://evil.example/x"})
        return httpx.Response(200, text="ok")

    client = cls(transport=httpx.MockTransport(_handler), follow_redirects=True)
    try:
        with pytest.raises(runner._NetworkDeniedError, match="不在网络白名单内"):
            client.get("https://example.com/r")
    finally:
        client.close()


def test_e8_redirect_hop_to_allowed_host_is_followed() -> None:
    """重定向 hop 到白名单内域名照常跟随（同域跳转不断链）。"""
    gate = runner._NetworkGate(["example.com"])
    cls = runner._make_gated_client_cls(gate)

    def _handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/r":
            return httpx.Response(
                302, headers={"location": "https://api.example.com/x"}
            )
        return httpx.Response(200, text="ok")

    client = cls(transport=httpx.MockTransport(_handler), follow_redirects=True)
    try:
        resp = client.get("https://example.com/r")
        assert resp.status_code == 200
        assert resp.text == "ok"
    finally:
        client.close()


# ── F/G/H. 模块级函数包装 ─────────────────────────────────────────────


class _FakeStreamContext:
    """假流式上下文：记录进出，yield 固定响应。"""

    def __init__(self) -> None:
        self.entered = False
        self.exited = False

    def __enter__(self) -> str:
        self.entered = True
        return "fake-response"

    def __exit__(self, *exc: object) -> bool:
        self.exited = True
        return False


def _fake_client_cls():
    """造一个记录型假 Client 类：每次调用返回新类，各测隔离。"""

    class FakeClient:
        instances: list[FakeClient] = []

        def __init__(self, **kwargs: object) -> None:
            self.ctor_kwargs = kwargs
            self.calls: list[tuple] = []
            self.stream_ctx = _FakeStreamContext()
            FakeClient.instances.append(self)

        def __enter__(self) -> FakeClient:
            return self

        def __exit__(self, *exc: object) -> bool:
            return False

        def get(self, url: str, *args: object, **kwargs: object) -> tuple:
            self.calls.append(("get", url, args, kwargs))
            return ("get-ok", url)

        def request(
            self, method: str, url: str, *args: object, **kwargs: object
        ) -> tuple:
            self.calls.append(("request", method, url, args, kwargs))
            return ("request-ok", method, url)

        def stream(
            self, method: str, url: str, *args: object, **kwargs: object
        ) -> _FakeStreamContext:
            self.calls.append(("stream", method, url, args, kwargs))
            return self.stream_ctx

        def close(self) -> None:
            self.calls.append(("close",))

    return FakeClient


def test_f1_module_fn_splits_ctor_kwargs() -> None:
    """模块级 get：verify 等构造参数进 Client，请求参数留给 get（932-934）。"""
    gate = runner._NetworkGate(["example.com"])
    cls = _fake_client_cls()
    fn = runner._make_module_fn(gate, "get", cls)
    assert fn.__name__ == "get"
    result = fn("https://example.com/x", headers={"A": "b"}, verify=False)
    assert result == ("get-ok", "https://example.com/x")
    assert len(cls.instances) == 1
    client = cls.instances[0]
    assert client.ctor_kwargs == {"verify": False}
    assert client.calls == [
        ("get", "https://example.com/x", (), {"headers": {"A": "b"}})
    ]


def test_f2_module_fn_splits_all_ctor_only_kwargs() -> None:
    """四个构造参数（verify/cert/proxy/trust_env）全进 Client（932）。"""
    gate = runner._NetworkGate(["example.com"])
    cls = _fake_client_cls()
    fn = runner._make_module_fn(gate, "get", cls)
    fn(
        "https://example.com/x",
        verify=False,
        cert="c",
        proxy="p",
        trust_env=True,
        timeout=5,
    )
    client = cls.instances[0]
    assert client.ctor_kwargs == {
        "verify": False,
        "cert": "c",
        "proxy": "p",
        "trust_env": True,
    }
    assert client.calls == [("get", "https://example.com/x", (), {"timeout": 5})]


def test_g1_request_fn_forwards_method_and_kwargs() -> None:
    """模块级 request：方法与 URL 透传，构造参数剥离（942-944）。"""
    gate = runner._NetworkGate(["example.com"])
    cls = _fake_client_cls()
    fn = runner._make_request_fn(gate, cls)
    assert fn.__name__ == "request"
    result = fn("POST", "https://example.com/x", json={"a": 1}, verify=True)
    assert result == ("request-ok", "POST", "https://example.com/x")
    client = cls.instances[0]
    assert client.ctor_kwargs == {"verify": True}
    assert client.calls == [
        ("request", "POST", "https://example.com/x", (), {"json": {"a": 1}})
    ]


def test_g2_request_fn_without_ctor_kwargs() -> None:
    """无构造参数时 Client 空参构造，请求参数全透传。"""
    gate = runner._NetworkGate(["example.com"])
    cls = _fake_client_cls()
    fn = runner._make_request_fn(gate, cls)
    fn("GET", "https://example.com/x", timeout=5)
    client = cls.instances[0]
    assert client.ctor_kwargs == {}
    assert client.calls == [
        ("request", "GET", "https://example.com/x", (), {"timeout": 5})
    ]


def test_h1_stream_fn_yields_response_and_closes() -> None:
    """模块级 stream：yield 流响应，退出时关 Client（955-961）。"""
    gate = runner._NetworkGate(["example.com"])
    cls = _fake_client_cls()
    fn = runner._make_stream_fn(gate, cls)
    assert fn.__name__ == "stream"
    with fn("GET", "https://example.com/x", verify=False) as resp:
        assert resp == "fake-response"
    client = cls.instances[0]
    assert client.ctor_kwargs == {"verify": False}
    assert client.stream_ctx.entered is True
    assert client.stream_ctx.exited is True
    assert client.calls == [
        ("stream", "GET", "https://example.com/x", (), {}),
        ("close",),
    ]


def test_h2_stream_fn_closes_on_body_error() -> None:
    """with 体内抛错时 finally 仍关 Client（957-961）。"""
    gate = runner._NetworkGate(["example.com"])
    cls = _fake_client_cls()
    fn = runner._make_stream_fn(gate, cls)
    with pytest.raises(RuntimeError, match="boom"):
        with fn("GET", "https://example.com/x") as resp:
            assert resp == "fake-response"
            raise RuntimeError("boom")
    client = cls.instances[0]
    assert client.stream_ctx.exited is True
    assert ("close",) in client.calls
