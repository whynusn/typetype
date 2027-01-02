"""ADR-724: ott_sdk http_body/json_guard/limits/url 直达面形状收口。

探针实证（改前）：sdk 内联副本落后 utils ADR-723——
resolve_deadline_s("5") 强转、10**30 不钳界；FetchDeadline
clock NaN 时 remaining=NaN/expired=False 绕守卫、clock 非
可调用/返回串裸崩；read_limited max_bytes=inf/NaN 无界、
"5"/None 裸崩、chunk str/int 裸崩、list[int] 强转、None
假空成功、deadline 毒化裸崩、read 内部 TypeError 被误当
签名不符重读；resolve_redirect 入参 int 裸崩、十万字/
空白控制字符/孤立代理放行；strip headers 非 dict 裸崩；
urlopen 超长/端口非法/timeout 毒化先派发。json_guard：
limit=NaN 绕深检、"5" 裸崩、10**30 无界、bytes 输入
裸崩、钩子毒化深处裸崩、钩子注入孤立代理驻留。limits：
max_chars NaN/串裸崩、负数反向切片、bool 冒充 1、
replace max=NaN 绕膨胀守卫、capped_tags 巨表全量扫、
孤立代理驻留。url：超长/内部空白/孤立代理放行、host
带空格判 domain、dns_results 整串逐字迭代判 True、
int/bytes 条目被 ip_address 强转、build_pinned 把
"evil.com"/"not-an-ip"/整串首字钉进 URL、ftp 被 pin、
dataclass 毒化字段冒充。口径与 ADR-719~723 一致：bool
只认真 bool、数字串不冒充、身份字段整串拒绝不截断、
展示字段截断、计数钳界、NaN/inf/巨数不绕守卫、校验在
派发之前、毒化不驻留、合法语义逐字保留。
"""

from __future__ import annotations

import json

import pytest

from src.backend.ott_sdk import http_body as hb
from src.backend.ott_sdk import json_guard as jg
from src.backend.ott_sdk import limits as lm
from src.backend.ott_sdk import url as sdk_url
from src.backend.ott_sdk.url import (
    PinOutcome,
    PinPlan,
    UrlSyntax,
    build_pinned_url,
    classify_url,
    dns_failure_host,
    dns_results_allowed,
    prepare_pin,
)

HUGE = "x" * 100_000
NAN = float("nan")
INF = float("inf")


# --- http_body: deadline / max_bytes（同步 utils ADR-723） ---


@pytest.mark.parametrize("value", ["5", NAN, INF, True, None, [5], 0, -1, 10**30 * 1.0])
def test_resolve_deadline_poison_falls_back_or_clamps(value) -> None:
    result = hb.resolve_deadline_s(value)
    assert result == (3600.0 if value == 10**30 * 1.0 else 30.0)


def test_resolve_deadline_legal_preserved_and_clamped() -> None:
    assert hb.resolve_deadline_s(5) == 5.0
    assert hb.resolve_deadline_s(5.5) == 5.5
    assert hb.resolve_deadline_s(10**30) == 3600.0


@pytest.mark.parametrize("value", ["5", NAN, INF, True, None, [5], 2.5, 0, -5])
def test_resolve_max_bytes_poison_falls_back(value) -> None:
    assert hb.resolve_max_bytes(value) == hb.DEFAULT_MAX_RESPONSE_BYTES


def test_resolve_max_bytes_legal_and_clamped() -> None:
    assert hb.resolve_max_bytes(10) == 10
    assert hb.resolve_max_bytes(10.0) == 10
    assert hb.resolve_max_bytes(10**30) == 64 * 1024 * 1024


@pytest.mark.parametrize(
    "clock",
    [
        lambda: NAN,
        lambda: INF,
        lambda: "5",
        lambda: True,
        lambda: 10**30,
        lambda: 1 / 0,
        None,
        5,
    ],
)
def test_fetch_deadline_poison_clock_fail_closed(clock) -> None:
    deadline = hb.FetchDeadline(5, clock=clock)
    if clock in (None, 5):
        # 非可调用回落 monotonic，预算正常
        assert 0 < deadline.remaining() <= 5
        assert deadline.expired is False
    else:
        assert deadline.remaining() == 0.0
        assert deadline.expired is True


def test_fetch_deadline_legal_and_mutated_end() -> None:
    now = [100.0]
    deadline = hb.FetchDeadline(5, clock=lambda: now[0])
    assert deadline.remaining() == 5.0
    now[0] = 106.0
    assert deadline.expired is True
    deadline = hb.FetchDeadline(5)
    deadline._end = NAN  # noqa: SLF001 - 事后毒化
    assert deadline.remaining() == 0.0
    assert deadline.expired is True


# --- http_body: read_limited ---


class _Resp:
    def __init__(self, data: bytes = b"hello world") -> None:
        self.data = data
        self.pos = 0
        self.reads: list[int] = []

    def read(self, n: int = -1) -> bytes:
        self.reads.append(n)
        if n is None or n < 0:
            chunk, self.pos = self.data[self.pos :], len(self.data)
        else:
            chunk = self.data[self.pos : self.pos + n]
            self.pos += len(chunk)
        return chunk


@pytest.mark.parametrize("max_bytes", [INF, NAN, True, "5", 2.5, None, [5], -5, 0])
def test_read_limited_poison_max_falls_back_bounded(max_bytes) -> None:
    resp = _Resp()
    assert hb.read_limited(resp, max_bytes) == b"hello world"
    assert resp.reads[0] <= 64 * 1024


def test_read_limited_legal_limit_and_exact() -> None:
    assert hb.read_limited(_Resp(b"x" * 10), 10) == b"x" * 10
    assert hb.read_limited(_Resp(b"x" * 11), 10) is None
    assert hb.read_limited(_Resp(), 10**30) == b"hello world"


@pytest.mark.parametrize("chunk", ["hello", 5, [104, 105], None, {"a": 1}])
def test_read_limited_poison_chunk_rejected_not_coerced(chunk) -> None:
    class Resp:
        def read(self, n: int = -1):  # noqa: ANN202
            return chunk

    assert hb.read_limited(Resp(), 10) is None


def test_read_limited_bytes_like_chunks_legal() -> None:
    for make in (bytearray, memoryview):
        state = {"done": False}

        class Resp:
            def read(self, n: int = -1, _make=make, _state=state):  # noqa: ANN202
                if _state["done"]:
                    return b""
                _state["done"] = True
                return _make(b"hi")

        assert hb.read_limited(Resp(), 10) == b"hi"


def test_read_limited_poison_response_and_deadline() -> None:
    assert hb.read_limited(None, 10) is None
    assert hb.read_limited("x", 10) is None
    assert hb.read_limited(object(), 10) is None
    assert hb.read_limited(_Resp(), 10, deadline="x") is None  # type: ignore[arg-type]

    class BadExpired:
        expired = "false"

        def remaining(self) -> float:
            return 5.0

    class BadRemaining:
        expired = False

        def remaining(self) -> float:
            return NAN

    class Raising:
        @property
        def expired(self) -> bool:
            raise ZeroDivisionError

        def remaining(self) -> float:
            return 5.0

    for deadline in (BadExpired(), BadRemaining(), Raising()):
        assert hb.read_limited(_Resp(), 10, deadline=deadline) is None  # type: ignore[arg-type]


def test_read_limited_no_arg_fake_and_inner_type_error() -> None:
    class FakeResp:
        def read(self) -> bytes:
            return b"hello"

    assert hb.read_limited(FakeResp(), 10) == b"hello"
    assert hb.read_limited(FakeResp(), 3) is None

    class FakeStr:
        def read(self) -> str:
            return "hello"

    assert hb.read_limited(FakeStr(), 10) is None

    calls = {"n": 0}

    class InnerBug:
        def read(self, n: int = -1) -> bytes:
            calls["n"] += 1
            raise TypeError("inner bug")

    with pytest.raises(TypeError, match="inner bug"):
        hb.read_limited(InnerBug(), 10)
    assert calls["n"] == 1  # 不误当签名不符重读


def test_read_limited_greedy_chunk_not_copied_or_accepted() -> None:
    class Greedy:
        def read(self, n: int = -1) -> bytes:
            return b"x" * 1_000_000

    assert hb.read_limited(Greedy(), 10) is None


# --- http_body: redirect / headers / urlopen ---


@pytest.mark.parametrize(
    "args",
    [
        (123, "/x", "https://a.com/"),
        ("https://a.com/", 123, "https://a.com/"),
        ("https://a.com/", "/x", None),
        ("https://a.com/", "/" + HUGE, "https://a.com/"),
        ("https://a.com/" + HUGE, "/y", "https://a.com/"),
        ("https://a.com/", "/x y", "https://a.com/"),
        ("https://a.com/", "/x\nSet-Cookie: a", "https://a.com/"),
        ("https://a.com/", "https://b.com/\x7f", "https://a.com/"),
        ("https://a.com/", "https://b.com/\ud800", "https://a.com/"),
        ("https://a.com/\ud800", "/x", "https://a.com/"),
    ],
)
def test_resolve_redirect_poison_rejected(args) -> None:
    with pytest.raises(hb.RedirectPolicyError):
        hb.resolve_redirect(*args)


def test_resolve_redirect_legal_preserved() -> None:
    assert hb.resolve_redirect("https://a.com/x", "  /ok  ", "https://a.com/") == (
        "https://a.com/ok"
    )
    assert (
        hb.resolve_redirect(
            "http://192.168.1.10/x", "http://192.168.1.11/y", "http://192.168.1.10/x"
        )
        == "http://192.168.1.11/y"
    )
    with pytest.raises(hb.RedirectPolicyError):
        hb.resolve_redirect("https://a.com/", "//127.0.0.1/x", "https://a.com/")


def test_strip_headers_poison_fail_safe() -> None:
    headers = {"Authorization": "s", "X": "1"}
    assert hb.strip_sensitive_headers(headers, 123, None) == {"X": "1"}  # type: ignore[arg-type]
    assert hb.strip_sensitive_headers("nope", "https://a.com/", "https://b.com/") == {}  # type: ignore[arg-type]
    assert hb.strip_sensitive_headers(None, "https://a.com/", "https://b.com/") == {}  # type: ignore[arg-type]
    mixed = {1: "v", "Authorization": "s", "X": 2, "Y": "2"}
    assert hb.strip_sensitive_headers(mixed, "https://a.com/", "https://a.com/") == {
        "Authorization": "s",
        "Y": "2",
    }
    same = hb.strip_sensitive_headers(headers, "https://a.com/", "https://a.com/y")
    assert same == headers
    same["X"] = "mutated"
    assert headers["X"] == "1"  # 别名拷贝断开


@pytest.mark.parametrize(
    "args",
    [
        (123,),
        ("https://a.com/" + HUGE,),
        ("https://a.com/\n",),
        ("https://a.com/\ud800",),
        ("https://a.com:99999/",),
        ("file:///etc/passwd",),
        ("https:///api",),
    ],
)
def test_urlopen_poison_url_rejected_before_dispatch(args) -> None:
    with pytest.raises(ValueError, match="URL|http"):
        hb.urlopen_with_redirect_policy(*args, timeout=0.01)


@pytest.mark.parametrize("timeout", ["5", NAN, INF, True, -1, 0, None, [5]])
def test_urlopen_poison_timeout_rejected_before_dispatch(timeout) -> None:
    with pytest.raises(ValueError, match="timeout"):
        hb.urlopen_with_redirect_policy("https://a.com/", timeout=timeout)


# --- json_guard（同步 utils.safe_json ADR-723） ---


@pytest.mark.parametrize("limit", [NAN, "5", True, 2.5, None, [5]])
def test_json_depth_poison_limit_guard_still_works(limit) -> None:
    assert jg.json_depth_exceeds("[" * 300, limit) is True
    assert jg.json_depth_exceeds("[]", limit) is False


def test_json_depth_huge_limit_clamped_not_unbounded() -> None:
    assert jg.json_depth_exceeds("[" * 5000, 10**30) is True


def test_json_depth_legal_and_bytes_input() -> None:
    assert jg.json_depth_exceeds("[" * 256, 256) is False
    assert jg.json_depth_exceeds("[" * 257, 256) is True
    assert jg.json_depth_exceeds("[]", 0) is True
    assert jg.json_depth_exceeds(b"[" * 300) is True
    assert jg.json_depth_exceeds(bytearray(b"[]")) is False
    assert jg.json_depth_exceeds(b"\xff\xfe[") is True


@pytest.mark.parametrize("text", [123, None, ["["], {"a": 1}])
def test_json_depth_poison_text_rejected(text) -> None:
    assert jg.json_depth_exceeds(text) is True  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "kwargs",
    [
        {"parse_int": "x"},
        {"object_hook": 5},
        {"unknown": 1},
        {"cls": int},
        {"cls": "x"},
    ],
)
def test_bounded_loads_poison_hooks_rejected_before_parse(kwargs) -> None:
    with pytest.raises(TypeError):
        jg.bounded_json_loads('{"a": 1}', **kwargs)


def test_bounded_loads_hook_surrogate_not_resident() -> None:
    assert jg.bounded_json_loads('{"a": 1}', object_hook=lambda d: {"x": "\ud800"}) == {
        "x": "\ufffd"
    }
    assert jg.bounded_json_loads('{"a": 1}', object_hook=lambda d: {"\ud800": 1}) == {
        "\ufffd": 1
    }
    assert jg.bounded_json_loads('{"a": 1}', parse_int=lambda s: "\ud800") == {
        "a": "\ufffd"
    }
    assert jg.bounded_json_loads('{"a": 1.5}', parse_float=lambda s: {"\ud800"}) == {
        "a": {"\ufffd"}
    }


def test_bounded_loads_hook_deep_nest_is_parse_failure() -> None:
    def deep_hook(_d):  # noqa: ANN202
        value = 1
        for _ in range(5000):
            value = [value]
        return value

    with pytest.raises(json.JSONDecodeError):
        jg.bounded_json_loads('{"a": 1}', object_hook=deep_hook)


def test_bounded_loads_legal_preserved() -> None:
    assert jg.bounded_json_loads('{"a": [1, 2]}') == {"a": [1, 2]}
    assert jg.bounded_json_loads(b'{"a": 1}') == {"a": 1}
    assert jg.bounded_json_loads('{"a": 1}', parse_int=None) == {"a": 1}
    assert jg.bounded_json_loads('{"a": 1}', cls=json.JSONDecoder) == {"a": 1}
    assert jg.bounded_json_loads('"\\ud800"') == "\ufffd"
    with pytest.raises(TypeError):
        jg.bounded_json_loads(123)  # type: ignore[arg-type]


# --- limits ---


@pytest.mark.parametrize("max_chars", [NAN, "3", True, 2.5, None, [3]])
def test_truncate_poison_max_fail_closed(max_chars) -> None:
    assert lm.truncate_text("hello", max_chars) == ""


def test_truncate_legal_and_poison_value() -> None:
    assert lm.truncate_text("abc", 3) == "abc"
    assert lm.truncate_text("abcd", 3) == "abc"
    assert lm.truncate_text("hello", -1) == ""
    assert lm.truncate_text("hello", 3.0) == "hel"
    assert lm.truncate_text("hello", 10**30) == "hello"
    for value in (123, None, b"hello", ["hello"]):
        assert lm.truncate_text(value, 3) == ""  # type: ignore[arg-type]
    assert lm.truncate_text("\ud800hello", 3) == "\ufffdhe"


@pytest.mark.parametrize("max_chars", [NAN, "5", True, None])
def test_replace_bounded_poison_max_guard_still_works(max_chars) -> None:
    # 回落默认上限：小膨胀放行，指数膨胀仍被默认界拦住
    assert lm.replace_bounded("aaa", "a", "aa", max_chars) == "aaaaaa"
    assert lm.replace_bounded("a" * 3000, "a", "a" * 1000, max_chars) == "a" * 3000


def test_replace_bounded_legal_and_poison_args() -> None:
    assert lm.replace_bounded("a" * 10, "a", "aa", 20) == "a" * 20
    assert lm.replace_bounded("a" * 11, "a", "aa", 20) == "a" * 11
    assert lm.replace_bounded("ab", "", "-", 5) == "-a-b-"
    assert lm.replace_bounded("a" * 100, "aa", "b", 10) == "b" * 50
    assert lm.replace_bounded(123, "a", "b", 10) == ""  # type: ignore[arg-type]
    assert lm.replace_bounded("aaa", 1, "b", 10) == "aaa"  # type: ignore[arg-type]
    assert lm.replace_bounded("aaa", "a", 2, 10) == "aaa"  # type: ignore[arg-type]
    assert lm.replace_bounded("\ud800a", "a", "b", 10) == "\ufffdb"


def test_capped_tags_legal_preserved() -> None:
    assert lm.capped_tags([" a ", "", 1, None, "b"]) == [" a ", "b"]
    assert (
        len(lm.capped_tags([f"t{i}" for i in range(lm.MAX_TAGS + 50)])) == lm.MAX_TAGS
    )
    assert len(lm.capped_tags(["x" * 500])[0]) == 128


@pytest.mark.parametrize("value", ["abc", ("a", "b"), {"a": 1}, 123, None])
def test_capped_tags_non_list_rejected(value) -> None:
    assert lm.capped_tags(value) == []


def test_capped_tags_bounded_scan_and_surrogate() -> None:
    assert lm.capped_tags([1] * 5000 + ["late"]) == []
    assert lm.capped_tags(["\ud800tag", "ok"]) == ["\ufffdtag", "ok"]
    source = ["a", "b"]
    result = lm.capped_tags(source)
    result.append("c")
    assert source == ["a", "b"]


# --- url ---


@pytest.mark.parametrize(
    "bad_url",
    [
        "http://example.com/" + HUGE,
        "http://example.com/x\ny",
        "http://exa mple.com/",
        "http://example.com/\ud800",
        "http://" + "a" * 300 + ".com/",
    ],
)
def test_classify_poison_url_rejected(bad_url) -> None:
    assert classify_url(bad_url).kind == "rejected"
    assert prepare_pin(bad_url).kind == "rejected"
    assert dns_failure_host(bad_url) is None


def test_classify_legal_preserved() -> None:
    assert classify_url("  https://api.example.com/api  ") == UrlSyntax(
        kind="domain", hostname="api.example.com"
    )
    assert classify_url("http://4294967296/api") == UrlSyntax(
        kind="domain", hostname="4294967296"
    )
    assert classify_url("http://127.0.0.1/api").allowed is False
    assert classify_url("http://93.184.216.34/api").allowed is True


@pytest.mark.parametrize(
    "resolved",
    [
        "10.0.0.1",
        "93.184.216.34",
        None,
        123,
        {"a": 1},
        [2130706433],
        [b"93.184.216.34"],
        [None],
        ["93.184.216.34"] * 2000,
    ],
)
def test_dns_results_poison_shape_fail_closed(resolved) -> None:
    assert dns_results_allowed(resolved) is False  # type: ignore[arg-type]


def test_dns_results_legal_preserved() -> None:
    assert dns_results_allowed(["93.184.216.34"]) is True
    assert dns_results_allowed(["not-an-ip", "93.184.216.34"]) is True
    assert dns_results_allowed([]) is True
    assert dns_results_allowed(["127.0.0.1"]) is False
    assert dns_results_allowed(("93.184.216.34",)) is True  # type: ignore[arg-type]


def test_prepare_pin_poison_and_legal() -> None:
    assert prepare_pin("ftp://example.com/") == PinPlan(kind="rejected")
    assert prepare_pin("//example.com/api") == PinPlan(kind="rejected")
    assert prepare_pin("https://example.com/api") == PinPlan(kind="unchanged")
    assert prepare_pin("http:///api") == PinPlan(kind="unchanged")
    assert prepare_pin("http://2130706433/api") == PinPlan(
        kind="resolve", hostname="2130706433"
    )


@pytest.mark.parametrize(
    "resolved",
    [
        "93.184.216.34",
        None,
        [123],
        ["evil.com"],
        ["999.999.999.999"],
        ["93.184.216.34:80@evil.com"],
        ["fe80::1%eth0"],
        [],
    ],
)
def test_build_pinned_poison_resolved_rejected(resolved) -> None:
    outcome = build_pinned_url("http://example.com/", resolved)  # type: ignore[arg-type]
    assert outcome == PinOutcome(kind="rejected")


def test_build_pinned_legal_and_first_valid_target() -> None:
    outcome = build_pinned_url("http://example.com/api", ["not-an-ip", "93.184.216.34"])
    assert outcome == PinOutcome(
        kind="pinned",
        pinned_url="http://93.184.216.34:80/api",
        host_header="example.com",
    )
    outcome = build_pinned_url("http://example.com:8080/api", ["2606:4700:4700::1111"])
    assert outcome.pinned_url == "http://[2606:4700:4700::1111]:8080/api"
    assert outcome.host_header == "example.com:8080"
    assert build_pinned_url("ftp://example.com/", ["93.184.216.34"]) == PinOutcome(
        kind="rejected"
    )
    assert build_pinned_url("https://example.com/api", ["93.184.216.34"]) == (
        PinOutcome(kind="unchanged", pinned_url="https://example.com/api")
    )


def test_url_dataclass_poison_construction_normalized() -> None:
    assert UrlSyntax(kind="domain", allowed="false", hostname=123).kind == "rejected"  # type: ignore[arg-type]
    assert UrlSyntax(kind="literal", allowed="false").allowed is False  # type: ignore[arg-type]
    assert UrlSyntax(kind="bogus").kind == "rejected"  # type: ignore[arg-type]
    assert PinPlan(kind="resolve", hostname=123).kind == "rejected"  # type: ignore[arg-type]
    assert PinPlan(kind="bogus", hostname="example.com") == PinPlan(kind="rejected")  # type: ignore[arg-type]
    assert (
        PinOutcome(kind="pinned", pinned_url=123, host_header=None).kind == "rejected"
    )  # type: ignore[arg-type]
    assert PinOutcome(kind="rejected", pinned_url="http://a.com/") == PinOutcome(
        kind="rejected"
    )
    assert sdk_url.classify_url("http://example.com/").kind == "domain"
